"""订阅的业务逻辑：校验、抓取、处理节点、SQLite 读写。"""

from __future__ import annotations

import json
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

import yaml

from extract_subscription import (
    SubscriptionError as ExtractorError,
    extract_from_document,
)

from . import db
from .fetcher import (
    DEFAULT_TIMEOUT,
    DEFAULT_USER_AGENT,
    SubscriptionFetchError,
    detect_system_proxy,
    fetch_subscription,
    parse_subscription_userinfo,
)
from .nodes import (
    DEFAULT_RENAME_TEMPLATE,
    process_proxies,
    stable_node_key,
    validate_rename_template,
)


class SubscriptionServiceError(RuntimeError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def _bool_field(data: Mapping[str, Any], key: str, default: bool) -> bool:
    value = data.get(key, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise SubscriptionServiceError(f"{key} 必须是布尔值")


def _text_field(
    data: Mapping[str, Any],
    key: str,
    *,
    default: Optional[str] = None,
    required: bool = False,
    label: Optional[str] = None,
) -> Optional[str]:
    label = label or key
    value = data.get(key, default)
    if value is None:
        if required:
            raise SubscriptionServiceError(f"{label}不能为空")
        return default
    if not isinstance(value, str):
        raise SubscriptionServiceError(f"{label}必须是字符串")
    value = value.strip()
    if not value:
        if required:
            raise SubscriptionServiceError(f"{label}不能为空")
        return default
    return value


def _validate_url(url: str) -> None:
    if len(url) > 4096:
        raise SubscriptionServiceError("订阅链接过长")
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port
    except ValueError:
        raise SubscriptionServiceError("订阅链接格式无效") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SubscriptionServiceError("订阅链接必须是 http 或 https URL")
    if parts.username is not None or parts.password is not None:
        raise SubscriptionServiceError("不支持在订阅链接中携带用户名和密码")


def _validate_common(payload: Mapping[str, Any], existing: Optional[sqlite3.Row]) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise SubscriptionServiceError("请求体必须是 JSON 对象")

    if existing is None:
        name = _text_field(payload, "name", required=True, label="机场名")
        raw_url = _text_field(payload, "url", required=True, label="订阅链接")
        url = raw_url or ""
        _validate_url(url)
    else:
        name = (
            _text_field(payload, "name", default=existing["name"], label="机场名")
            or existing["name"]
        )
        url = existing["url"]
        incoming_url = payload.get("url")
        if isinstance(incoming_url, str) and incoming_url.strip():
            url = incoming_url.strip()
            _validate_url(url)
        elif incoming_url not in (None, ""):
            raise SubscriptionServiceError("订阅链接必须是字符串")

    if name is None or len(name) > 48:
        raise SubscriptionServiceError("机场名不能超过 48 个字符")
    if any(ord(char) < 32 for char in name):
        raise SubscriptionServiceError("机场名不能包含控制字符或换行")

    user_agent = (
        _text_field(
            payload,
            "user_agent",
            default=existing["user_agent"] if existing is not None else DEFAULT_USER_AGENT,
            label="User-Agent",
        )
        or DEFAULT_USER_AGENT
    )
    if len(user_agent) > 300 or "\r" in user_agent or "\n" in user_agent:
        raise SubscriptionServiceError("User-Agent 无效或过长")

    use_proxy = _bool_field(
        payload,
        "use_proxy",
        bool(existing["use_proxy"]) if existing is not None else False,
    )
    filter_invalid = _bool_field(
        payload,
        "filter_invalid",
        bool(existing["filter_invalid"]) if existing is not None else True,
    )
    dedupe_enabled = _bool_field(
        payload,
        "dedupe_enabled",
        bool(existing["dedupe_enabled"]) if existing is not None else True,
    )
    rename_enabled = _bool_field(
        payload,
        "rename_enabled",
        bool(existing["rename_enabled"]) if existing is not None else True,
    )
    rename_template = (
        _text_field(
            payload,
            "rename_template",
            default=(
                existing["rename_template"]
                if existing is not None
                else DEFAULT_RENAME_TEMPLATE
            ),
            label="重命名模板",
        )
        or DEFAULT_RENAME_TEMPLATE
    )
    if rename_enabled or "rename_template" in payload:
        error = validate_rename_template(rename_template)
        if error:
            raise SubscriptionServiceError(error)

    return {
        "name": name,
        "url": url,
        "user_agent": user_agent,
        "use_proxy": int(use_proxy),
        "filter_invalid": int(filter_invalid),
        "dedupe_enabled": int(dedupe_enabled),
        "rename_enabled": int(rename_enabled),
        "rename_template": rename_template,
    }


def _link_host(url: str) -> str:
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
        if parts.port is not None:
            host = f"{host}:{parts.port}"
        return host
    except ValueError:
        return ""


def _traffic_public(row: sqlite3.Row) -> Optional[Dict[str, Any]]:
    values = (
        row["traffic_upload"],
        row["traffic_download"],
        row["traffic_total"],
        row["traffic_expire"],
    )
    if all(value is None for value in values):
        return None
    upload = int(row["traffic_upload"] or 0)
    download = int(row["traffic_download"] or 0)
    return {
        "upload": upload,
        "download": download,
        "used": upload + download,
        "total": (
            int(row["traffic_total"])
            if row["traffic_total"] is not None
            else None
        ),
        "expire_at": (
            int(row["traffic_expire"])
            if row["traffic_expire"] is not None
            else None
        ),
    }


def _row_to_public(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": int(row["id"]),
        "name": row["name"],
        "link_host": _link_host(row["url"]),
        "user_agent": row["user_agent"],
        "use_proxy": bool(row["use_proxy"]),
        "filter_invalid": bool(row["filter_invalid"]),
        "dedupe_enabled": bool(row["dedupe_enabled"]),
        "rename_enabled": bool(row["rename_enabled"]),
        "rename_template": row["rename_template"],
        "status": row["status"],
        "last_error": row["last_error"],
        "last_synced_at": row["last_synced_at"],
        "total_count": int(row["total_count"]),
        "node_count": int(row["node_count"]),
        "removed_invalid_count": int(row["removed_invalid_count"]),
        "removed_duplicate_count": int(row["removed_duplicate_count"]),
        "real_duplicate_group_count": int(row["real_duplicate_group_count"]),
        "dns_policy_count": int(row["dns_policy_count"]),
        "traffic": _traffic_public(row),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_subscriptions(db_path: Path) -> List[Dict[str, Any]]:
    connection = db.connect(db_path)
    try:
        rows = connection.execute(
            "SELECT * FROM subscriptions ORDER BY id DESC"
        ).fetchall()
        return [_row_to_public(row) for row in rows]
    finally:
        connection.close()


def _get_row(db_path: Path, subscription_id: int) -> sqlite3.Row:
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM subscriptions WHERE id = ?", (subscription_id,)
        ).fetchone()
        if row is None:
            raise SubscriptionServiceError("订阅不存在", 404)
        return row
    finally:
        connection.close()


def _parse_subscription_text(text: str) -> Tuple[Mapping[str, Any], Any]:
    try:
        document = yaml.safe_load(text.replace("\ufeff", ""))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"（第 {mark.line + 1} 行）" if mark is not None else ""
        raise SubscriptionFetchError(f"订阅响应不是有效的 YAML{where}") from None
    if not isinstance(document, Mapping):
        raise SubscriptionFetchError(
            "订阅响应不是 Clash/Mihomo YAML 对象（可能是 Base64、节点链接或 UA 不匹配）"
        )
    try:
        extracted = extract_from_document(document)
    except ExtractorError as exc:
        raise SubscriptionFetchError(str(exc)) from None
    return document, extracted


def sync_subscription(
    db_path: Path,
    subscription_id: int,
    *,
    fetch_proxy: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_private: bool = False,
) -> Dict[str, Any]:
    """同步单个订阅；失败时保留上次节点，只更新错误状态。"""

    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM subscriptions WHERE id = ?", (subscription_id,)
        ).fetchone()
        if row is None:
            raise SubscriptionServiceError("订阅不存在", 404)
        connection.execute(
            "UPDATE subscriptions SET status = 'syncing', last_error = NULL, updated_at = ? WHERE id = ?",
            (db.utc_now(), subscription_id),
        )
        connection.commit()
    finally:
        connection.close()

    try:
        proxy_url = fetch_proxy if row["use_proxy"] else None
        if row["use_proxy"] and not proxy_url:
            proxy_url = detect_system_proxy()
        if row["use_proxy"] and not proxy_url:
            raise SubscriptionFetchError(
                "已勾选经代理获取订阅，但未发现可用的出站代理；请先在设置页添加网络代理，或配置启动参数 --fetch-proxy / 系统代理"
            )
        fetched = fetch_subscription(
            row["url"],
            user_agent=row["user_agent"],
            proxy_url=proxy_url,
            timeout=timeout,
            allow_private=allow_private,
        )
        document, extracted = _parse_subscription_text(fetched.text)
        proxies = document.get("proxies")
        if not isinstance(proxies, list) or not proxies:
            raise SubscriptionFetchError("订阅响应中没有可用的 proxies 节点")
        processed = process_proxies(
            proxies,
            airport=row["name"],
            filter_invalid=bool(row["filter_invalid"]),
            dedupe_enabled=bool(row["dedupe_enabled"]),
            rename_enabled=bool(row["rename_enabled"]),
            rename_template=row["rename_template"],
        )
        traffic = parse_subscription_userinfo(fetched.subscription_userinfo)
        now = db.utc_now()
        policy = extracted.policy if isinstance(extracted.policy, Mapping) else {}
        policy_json = json.dumps(policy, ensure_ascii=False, separators=(",", ":"))

        connection = db.connect(db_path)
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "DELETE FROM nodes WHERE subscription_id = ?", (subscription_id,)
            )
            node_rows = []
            for node in processed.nodes:
                try:
                    raw_proxy = json.loads(node["raw_json"])
                except (TypeError, ValueError):
                    raw_proxy = {}
                node_rows.append(
                    (
                        subscription_id,
                        node["name"],
                        node["original_name"],
                        node["protocol"],
                        node["server"],
                        node["port"],
                        node["region"],
                        int(bool(node["udp"])),
                        stable_node_key(
                            subscription_id, node["original_name"], raw_proxy
                        ),
                        node["raw_json"],
                        node["sort_index"],
                        now,
                    )
                )
            connection.executemany(
                """
                INSERT INTO nodes (
                    subscription_id, name, original_name, protocol, server,
                    port, region, udp, node_key, raw_json, sort_index, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                node_rows,
            )
            connection.execute(
                """
                UPDATE subscriptions SET
                    status = 'ok',
                    last_error = NULL,
                    last_synced_at = ?,
                    total_count = ?,
                    node_count = ?,
                    removed_invalid_count = ?,
                    removed_duplicate_count = ?,
                    real_duplicate_group_count = ?,
                    dns_policy_count = ?,
                    dns_policy_json = ?,
                    traffic_upload = ?,
                    traffic_download = ?,
                    traffic_total = ?,
                    traffic_expire = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    now,
                    processed.source_count,
                    len(processed.nodes),
                    processed.removed_invalid_count,
                    processed.removed_duplicate_count,
                    processed.real_duplicate_group_count,
                    len(policy),
                    policy_json,
                    traffic["upload"] if traffic is not None else None,
                    traffic["download"] if traffic is not None else None,
                    traffic["total"] if traffic is not None else None,
                    traffic["expire"] if traffic is not None else None,
                    now,
                    subscription_id,
                ),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
    except SubscriptionFetchError as exc:
        message = exc.message if hasattr(exc, "message") else str(exc)
        _mark_sync_error(db_path, subscription_id, message)
    except Exception as exc:
        _mark_sync_error(db_path, subscription_id, f"同步内部错误：{type(exc).__name__}")

    return _row_to_public(_get_row(db_path, subscription_id))


def _mark_sync_error(db_path: Path, subscription_id: int, message: str) -> None:
    connection = db.connect(db_path)
    try:
        connection.execute(
            "UPDATE subscriptions SET status = 'error', last_error = ?, updated_at = ? WHERE id = ?",
            (message[:500], db.utc_now(), subscription_id),
        )
        connection.commit()
    finally:
        connection.close()


def create_subscription(
    db_path: Path,
    payload: Mapping[str, Any],
    *,
    fetch_proxy: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_private: bool = False,
) -> Dict[str, Any]:
    values = _validate_common(payload, None)
    now = db.utc_now()
    connection = db.connect(db_path)
    try:
        cursor = connection.execute(
            """
            INSERT INTO subscriptions (
                name, url, user_agent, use_proxy, filter_invalid, dedupe_enabled,
                rename_enabled, rename_template, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                values["name"],
                values["url"],
                values["user_agent"],
                values["use_proxy"],
                values["filter_invalid"],
                values["dedupe_enabled"],
                values["rename_enabled"],
                values["rename_template"],
                now,
                now,
            ),
        )
        subscription_id = int(cursor.lastrowid)
        connection.commit()
    except sqlite3.IntegrityError:
        connection.rollback()
        raise SubscriptionServiceError("机场名已存在，请换一个名称", 409) from None
    finally:
        connection.close()

    return sync_subscription(
        db_path,
        subscription_id,
        fetch_proxy=fetch_proxy,
        timeout=timeout,
        allow_private=allow_private,
    )


def update_subscription(
    db_path: Path,
    subscription_id: int,
    payload: Mapping[str, Any],
    *,
    fetch_proxy: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_private: bool = False,
) -> Dict[str, Any]:
    existing = _get_row(db_path, subscription_id)
    values = _validate_common(payload, existing)
    connection = db.connect(db_path)
    try:
        connection.execute(
            """
            UPDATE subscriptions SET
                name = ?, url = ?, user_agent = ?, use_proxy = ?,
                filter_invalid = ?, dedupe_enabled = ?,
                rename_enabled = ?, rename_template = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                values["name"],
                values["url"],
                values["user_agent"],
                values["use_proxy"],
                values["filter_invalid"],
                values["dedupe_enabled"],
                values["rename_enabled"],
                values["rename_template"],
                db.utc_now(),
                subscription_id,
            ),
        )
        connection.commit()
    except sqlite3.IntegrityError:
        connection.rollback()
        raise SubscriptionServiceError("机场名已存在，请换一个名称", 409) from None
    finally:
        connection.close()
    return sync_subscription(
        db_path,
        subscription_id,
        fetch_proxy=fetch_proxy,
        timeout=timeout,
        allow_private=allow_private,
    )


def delete_subscription(db_path: Path, subscription_id: int) -> None:
    connection = db.connect(db_path)
    try:
        cursor = connection.execute(
            "DELETE FROM subscriptions WHERE id = ?", (subscription_id,)
        )
        connection.commit()
        if cursor.rowcount == 0:
            raise SubscriptionServiceError("订阅不存在", 404)
    finally:
        connection.close()


def dedupe_subscription(
    db_path: Path,
    subscription_id: int,
    *,
    fetch_proxy: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_private: bool = False,
) -> Dict[str, Any]:
    """开启节点去重并立即重新抓取、清理推广重复项。"""

    existing = _get_row(db_path, subscription_id)
    connection = db.connect(db_path)
    try:
        connection.execute(
            "UPDATE subscriptions SET dedupe_enabled = 1, updated_at = ? WHERE id = ?",
            (db.utc_now(), existing["id"]),
        )
        connection.commit()
    finally:
        connection.close()
    return sync_subscription(
        db_path,
        subscription_id,
        fetch_proxy=fetch_proxy,
        timeout=timeout,
        allow_private=allow_private,
    )


def sync_all_subscriptions(
    db_path: Path,
    *,
    fetch_proxy: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_private: bool = False,
) -> List[Dict[str, Any]]:
    connection = db.connect(db_path)
    try:
        ids = [int(row["id"]) for row in connection.execute("SELECT id FROM subscriptions ORDER BY id").fetchall()]
    finally:
        connection.close()
    return [
        sync_subscription(
            db_path,
            sub_id,
            fetch_proxy=fetch_proxy,
            timeout=timeout,
            allow_private=allow_private,
        )
        for sub_id in ids
    ]


def list_nodes(db_path: Path) -> List[Dict[str, Any]]:
    """返回节点管理所需元数据；绝不返回 raw_json/密码等凭据。"""

    connection = db.connect(db_path)
    try:
        rows = connection.execute(
            """
            SELECT n.id, n.subscription_id, s.name AS airport, n.name,
                   n.original_name, n.protocol, n.server, n.port, n.region,
                   n.udp, n.node_key, n.sort_index
            FROM nodes n JOIN subscriptions s ON s.id = n.subscription_id
            ORDER BY n.subscription_id ASC, n.sort_index ASC
            """
        ).fetchall()
        return [
            {
                "id": int(row["id"]),
                "subscription_id": int(row["subscription_id"]),
                "airport": row["airport"],
                "name": row["name"],
                "original_name": row["original_name"],
                "protocol": row["protocol"],
                "server": row["server"],
                "port": row["port"],
                "region": row["region"],
                "udp": bool(row["udp"]),
                "key": row["node_key"],
            }
            for row in rows
        ]
    finally:
        connection.close()
