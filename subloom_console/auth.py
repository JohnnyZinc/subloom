"""管理员账号、密码哈希和会话令牌。"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path
from typing import Any, Dict, Optional

from . import db


PBKDF2_ITERATIONS = 310_000
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60


def _hash_password(password: str, salt: bytes, iterations: int) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    ).hex()


def validate_password_strength(password: str) -> Optional[str]:
    if not isinstance(password, str) or len(password) < 8:
        return "密码至少需要 8 个字符"
    if len(password) > 512:
        return "密码过长"
    return None


def create_user(connection: Any, username: str, password: str) -> int:
    username = username.strip()
    if not username:
        raise ValueError("用户名不能为空")
    error = validate_password_strength(password)
    if error:
        raise ValueError(error)
    salt = secrets.token_bytes(16)
    digest = _hash_password(password, salt, PBKDF2_ITERATIONS)
    cursor = connection.execute(
        """
        INSERT INTO users (username, password_hash, salt, iterations, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            username,
            digest,
            salt.hex(),
            PBKDF2_ITERATIONS,
            db.utc_now(),
        ),
    )
    return int(cursor.lastrowid)


def ensure_admin(
    db_path: Path,
    *,
    username: Optional[str] = None,
    password: Optional[str] = None,
    password_file: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """首次启动时创建管理员；已有用户时不做任何事。

    返回值仅在创建时存在，并包含明文初始密码供启动日志显示一次。
    数据库只保存 PBKDF2 哈希。
    """

    connection = db.connect(db_path)
    try:
        count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count:
            return None
        user = (
            username
            or os.environ.get("SUBLOOM_ADMIN_USER")
            or "admin"
        ).strip()
        generated = False
        initial_password = password or os.environ.get("SUBLOOM_ADMIN_PASSWORD")
        if not initial_password:
            initial_password = secrets.token_urlsafe(12)
            generated = True
        error = validate_password_strength(initial_password)
        if error:
            raise ValueError(error)
        create_user(connection, user, initial_password)
        connection.commit()
    finally:
        connection.close()

    if generated and password_file is not None:
        password_file.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(
            str(password_file),
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(
                f"username: {user}\n"
                f"password: {initial_password}\n"
                "请登录后妥善保管或更换此密码。\n"
            )
        os.chmod(str(password_file), 0o600)
    return {
        "username": user,
        "password": initial_password,
        "generated": generated,
    }


def verify_login(db_path: Path, username: str, password: str) -> Optional[Dict[str, Any]]:
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
        if row is None:
            # 做一次伪哈希，降低通过响应时间枚举用户名的价值。
            _hash_password(password, b"\0" * 16, PBKDF2_ITERATIONS)
            return None
        candidate = _hash_password(
            password, bytes.fromhex(row["salt"]), int(row["iterations"])
        )
        if not hmac.compare_digest(candidate, row["password_hash"]):
            return None
        return {"id": int(row["id"]), "username": row["username"]}
    finally:
        connection.close()


def create_session(db_path: Path, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    now = int(time.time())
    connection = db.connect(db_path)
    try:
        connection.execute(
            "DELETE FROM sessions WHERE expires_at <= ?", (now,)
        )
        connection.execute(
            """
            INSERT INTO sessions (token_hash, user_id, created_at, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (token_hash, user_id, now, now + SESSION_TTL_SECONDS),
        )
        connection.commit()
    finally:
        connection.close()
    return token


def session_user(db_path: Path, token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            """
            SELECT u.id, u.username
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ?
            """,
            (token_hash, int(time.time())),
        ).fetchone()
        if row is None:
            return None
        return {"id": int(row["id"]), "username": row["username"]}
    finally:
        connection.close()


def delete_session(db_path: Path, token: Optional[str]) -> None:
    if not token:
        return
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    connection = db.connect(db_path)
    try:
        connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        connection.commit()
    finally:
        connection.close()


def set_password(db_path: Path, username: str, new_password: str) -> bool:
    """命令行重置密码时使用。"""

    error = validate_password_strength(new_password)
    if error:
        raise ValueError(error)
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT id FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
        if row is None:
            return False
        salt = secrets.token_bytes(16)
        digest = _hash_password(new_password, salt, PBKDF2_ITERATIONS)
        connection.execute(
            """
            UPDATE users SET password_hash = ?, salt = ?, iterations = ?
            WHERE id = ?
            """,
            (digest, salt.hex(), PBKDF2_ITERATIONS, row["id"]),
        )
        connection.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        connection.commit()
        return True
    finally:
        connection.close()


def update_account(
    db_path: Path,
    user_id: int,
    *,
    username: str,
    new_password: Optional[str] = None,
) -> Dict[str, Any]:
    """页面内更新用户名和/或密码，并注销该账号的所有旧会话。"""

    if not isinstance(username, str):
        raise ValueError("用户名必须是字符串")
    username = username.strip()
    if not username:
        raise ValueError("用户名不能为空")
    if len(username) > 64:
        raise ValueError("用户名不能超过 64 个字符")
    if any(ord(character) < 32 for character in username):
        raise ValueError("用户名不能包含控制字符或换行")
    if new_password is not None and not isinstance(new_password, str):
        raise ValueError("新密码必须是字符串")
    if isinstance(new_password, str) and new_password == "":
        new_password = None
    if new_password is not None:
        error = validate_password_strength(new_password)
        if error:
            raise ValueError(error)

    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT id, username, password_hash, salt, iterations FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if row is None:
            raise ValueError("账号不存在")
        if row["username"] == username and new_password is None:
            raise ValueError("没有需要保存的账号更改")
        duplicate = connection.execute(
            "SELECT id FROM users WHERE username = ? AND id != ?",
            (username, int(user_id)),
        ).fetchone()
        if duplicate is not None:
            raise ValueError("用户名已被使用")
        if new_password is not None:
            salt = secrets.token_bytes(16)
            digest = _hash_password(new_password, salt, PBKDF2_ITERATIONS)
            connection.execute(
                """
                UPDATE users
                SET username = ?, password_hash = ?, salt = ?, iterations = ?
                WHERE id = ?
                """,
                (
                    username,
                    digest,
                    salt.hex(),
                    PBKDF2_ITERATIONS,
                    int(user_id),
                ),
            )
        else:
            connection.execute(
                "UPDATE users SET username = ? WHERE id = ?",
                (username, int(user_id)),
            )
        connection.execute(
            "DELETE FROM sessions WHERE user_id = ?", (int(user_id),)
        )
        connection.commit()
    finally:
        connection.close()
    return {"id": int(user_id), "username": username}
