"""持久化的服务设置与订阅定时更新状态。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from . import db


SYNC_INTERVAL_KEY = "subscription_sync_interval_hours"
SYNC_NEXT_RUN_KEY = "subscription_sync_next_run_at"
SYNC_LAST_ATTEMPT_KEY = "subscription_sync_last_attempt_at"
SYNC_LAST_SUCCESS_KEY = "subscription_sync_last_success_at"
SYNC_LAST_ERROR_KEY = "subscription_sync_last_error"
FETCH_PROXY_KEY = "fetch_proxy_url"

MAX_SYNC_INTERVAL_HOURS = 720  # 30 天


def _read(connection: Any, key: str) -> str:
    row = connection.execute(
        "SELECT value FROM app_settings WHERE key = ?", (key,)
    ).fetchone()
    return str(row["value"]) if row is not None else ""


def _write(connection: Any, key: str, value: str) -> None:
    connection.execute(
        """
        INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
        """,
        (key, value, db.utc_now()),
    )


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _format_time(value: datetime) -> str:
    return (
        value.astimezone(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _parse_time(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def get_fetch_proxy_url(db_path: Path) -> str:
    connection = db.connect(db_path)
    try:
        return _read(connection, FETCH_PROXY_KEY).strip()
    finally:
        connection.close()


def set_fetch_proxy_url(db_path: Path, value: Any) -> str:
    if value is None:
        normalized = ""
    elif not isinstance(value, str):
        raise ValueError("代理地址必须是字符串")
    else:
        normalized = value.strip()
    if normalized:
        from .fetcher import validate_proxy_url

        normalized = validate_proxy_url(normalized)
    connection = db.connect(db_path)
    try:
        _write(connection, FETCH_PROXY_KEY, normalized)
        connection.commit()
    finally:
        connection.close()
    return normalized


def resolve_fetch_proxy(
    db_path: Path, startup_proxy: Optional[str]
) -> Optional[str]:
    """页面保存的代理优先于启动参数；两者都为空时由抓取器尝试系统代理。"""

    cached = get_fetch_proxy_url(db_path)
    return cached or startup_proxy or None


def get_proxy_info(db_path: Path, startup_proxy: Optional[str]) -> Dict[str, Any]:
    saved = get_fetch_proxy_url(db_path)
    if saved:
        source = "saved"
        configured = True
    elif startup_proxy:
        source = "explicit"
        configured = True
    else:
        from .fetcher import detect_system_proxy

        system_proxy = detect_system_proxy()
        source = "system" if system_proxy else None
        configured = bool(system_proxy)
    return {
        "configured": configured,
        "source": source,
        "saved_url": saved,
        "startup_configured": bool(startup_proxy),
    }


def get_sync_interval_hours(db_path: Path) -> int:
    connection = db.connect(db_path)
    try:
        raw = _read(connection, SYNC_INTERVAL_KEY)
    finally:
        connection.close()
    try:
        value = int(raw) if raw else 0
    except ValueError:
        return 0
    return value if 0 <= value <= MAX_SYNC_INTERVAL_HOURS else 0


def set_sync_interval_hours(db_path: Path, value: Any) -> Dict[str, Any]:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("订阅定时更新间隔必须是整数小时")
    if value < 0 or value > MAX_SYNC_INTERVAL_HOURS:
        raise ValueError(f"订阅定时更新间隔必须在 0–{MAX_SYNC_INTERVAL_HOURS} 小时之间")
    previous = get_sync_interval_hours(db_path)
    connection = db.connect(db_path)
    try:
        _write(connection, SYNC_INTERVAL_KEY, str(value))
        if value == 0:
            _write(connection, SYNC_NEXT_RUN_KEY, "")
        elif value != previous or not _parse_time(_read(connection, SYNC_NEXT_RUN_KEY)):
            next_run = _now() + timedelta(hours=value)
            _write(connection, SYNC_NEXT_RUN_KEY, _format_time(next_run))
        connection.commit()
    finally:
        connection.close()
    return get_sync_state(db_path)


def get_sync_next_run_at(db_path: Path) -> Optional[datetime]:
    connection = db.connect(db_path)
    try:
        return _parse_time(_read(connection, SYNC_NEXT_RUN_KEY))
    finally:
        connection.close()


def ensure_sync_next_run(db_path: Path) -> Optional[datetime]:
    interval = get_sync_interval_hours(db_path)
    if interval <= 0:
        return None
    next_run = get_sync_next_run_at(db_path)
    if next_run is not None:
        return next_run
    next_run = _now() + timedelta(hours=interval)
    connection = db.connect(db_path)
    try:
        _write(connection, SYNC_NEXT_RUN_KEY, _format_time(next_run))
        connection.commit()
    finally:
        connection.close()
    return next_run


def record_sync_run(
    db_path: Path,
    *,
    attempted_at: datetime,
    interval_hours: int,
    success: bool,
    error: str = "",
) -> None:
    connection = db.connect(db_path)
    try:
        _write(connection, SYNC_LAST_ATTEMPT_KEY, _format_time(attempted_at))
        _write(
            connection,
            SYNC_NEXT_RUN_KEY,
            _format_time(attempted_at + timedelta(hours=max(0, interval_hours))),
        )
        if success:
            _write(connection, SYNC_LAST_SUCCESS_KEY, _format_time(attempted_at))
            _write(connection, SYNC_LAST_ERROR_KEY, "")
        else:
            _write(connection, SYNC_LAST_ERROR_KEY, error[:600])
        connection.commit()
    finally:
        connection.close()


def get_sync_state(db_path: Path) -> Dict[str, Any]:
    connection = db.connect(db_path)
    try:
        interval = 0
        raw = _read(connection, SYNC_INTERVAL_KEY)
        try:
            interval = int(raw) if raw else 0
        except ValueError:
            interval = 0
        if interval < 0 or interval > MAX_SYNC_INTERVAL_HOURS:
            interval = 0
        state = {
            "enabled": interval > 0,
            "interval_hours": interval,
            "next_run_at": _read(connection, SYNC_NEXT_RUN_KEY) or None,
            "last_attempt_at": _read(connection, SYNC_LAST_ATTEMPT_KEY) or None,
            "last_success_at": _read(connection, SYNC_LAST_SUCCESS_KEY) or None,
            "last_error": _read(connection, SYNC_LAST_ERROR_KEY) or None,
        }
    finally:
        connection.close()
    if interval > 0 and state["next_run_at"] is None:
        state["next_run_at"] = _format_time(ensure_sync_next_run(db_path))
    return state
