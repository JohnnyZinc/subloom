"""SQLite 存储与基础连接工具。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = 8

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    iterations INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    url TEXT NOT NULL,
    user_agent TEXT NOT NULL,
    use_proxy INTEGER NOT NULL DEFAULT 0,
    filter_invalid INTEGER NOT NULL DEFAULT 1,
    dedupe_enabled INTEGER NOT NULL DEFAULT 1,
    rename_enabled INTEGER NOT NULL DEFAULT 1,
    rename_template TEXT NOT NULL DEFAULT '{airport} · {flag}{region}',
    status TEXT NOT NULL DEFAULT 'pending',
    last_error TEXT,
    last_synced_at TEXT,
    total_count INTEGER NOT NULL DEFAULT 0,
    node_count INTEGER NOT NULL DEFAULT 0,
    removed_invalid_count INTEGER NOT NULL DEFAULT 0,
    removed_duplicate_count INTEGER NOT NULL DEFAULT 0,
    real_duplicate_group_count INTEGER NOT NULL DEFAULT 0,
    dns_policy_count INTEGER NOT NULL DEFAULT 0,
    dns_policy_json TEXT NOT NULL DEFAULT '{}',
    traffic_upload INTEGER,
    traffic_download INTEGER,
    traffic_total INTEGER,
    traffic_expire INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subscription_id INTEGER NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    original_name TEXT NOT NULL,
    protocol TEXT NOT NULL,
    server TEXT NOT NULL,
    port INTEGER,
    region TEXT NOT NULL,
    udp INTEGER NOT NULL DEFAULT 0,
    node_key TEXT NOT NULL DEFAULT '',
    raw_json TEXT NOT NULL,
    sort_index INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_nodes_subscription
    ON nodes(subscription_id, sort_index);
CREATE INDEX IF NOT EXISTS idx_sessions_expires
    ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS rule_sets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    behavior TEXT NOT NULL,
    format TEXT NOT NULL,
    url TEXT NOT NULL,
    interval INTEGER NOT NULL DEFAULT 86400,
    source TEXT NOT NULL DEFAULT 'builtin',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS policy_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    template TEXT NOT NULL DEFAULT '',
    config_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rule_catalog_sync (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_attempt_at TEXT,
    last_success_at TEXT,
    tree_sha TEXT,
    file_count INTEGER,
    last_error TEXT
);

CREATE TABLE IF NOT EXISTS base_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    config_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    subscription_ids_json TEXT NOT NULL DEFAULT '[]',
    policy_id INTEGER NOT NULL,
    base_config_id INTEGER NOT NULL,
    token TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def connect(db_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(str(db_path), timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def initialize(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = connect(db_path)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        previous_version = connection.execute("PRAGMA user_version").fetchone()[0]
        connection.executescript(SCHEMA)
        _migrate_subscriptions(connection, previous_version)
        _migrate_nodes(connection, previous_version)
        _migrate_policy_region_groups(connection, previous_version)
        _migrate_rename_templates(connection, previous_version)
        _migrate_default_user_agent(connection, previous_version)
        _seed_rule_sets(connection)
        _seed_base_configs(connection, previous_version)
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        connection.commit()
    finally:
        connection.close()


def _migrate_subscriptions(
    connection: sqlite3.Connection, previous_version: int
) -> None:
    """把 v1 的 remove_promo 数据迁移到 v2 的非法过滤/用量字段。"""

    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(subscriptions)").fetchall()
    }
    additions = {
        "filter_invalid": "INTEGER NOT NULL DEFAULT 1",
        "dedupe_enabled": "INTEGER NOT NULL DEFAULT 1",
        "removed_invalid_count": "INTEGER NOT NULL DEFAULT 0",
        "removed_duplicate_count": "INTEGER NOT NULL DEFAULT 0",
        "real_duplicate_group_count": "INTEGER NOT NULL DEFAULT 0",
        "traffic_upload": "INTEGER",
        "traffic_download": "INTEGER",
        "traffic_total": "INTEGER",
        "traffic_expire": "INTEGER",
    }
    for name, definition in additions.items():
        if name not in columns:
            connection.execute(
                f"ALTER TABLE subscriptions ADD COLUMN {name} {definition}"
            )

    if previous_version < 2 and "remove_promo" in columns:
        connection.execute(
            """
            UPDATE subscriptions
            SET filter_invalid = CASE WHEN remove_promo = 0 THEN 0 ELSE 1 END,
                removed_duplicate_count = removed_promo_count
            """
        )


def _migrate_nodes(
    connection: sqlite3.Connection, previous_version: int
) -> None:
    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(nodes)").fetchall()
    }
    if "node_key" not in columns:
        connection.execute(
            "ALTER TABLE nodes ADD COLUMN node_key TEXT NOT NULL DEFAULT ''"
        )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_nodes_node_key ON nodes(node_key)"
    )
    if previous_version >= 3:
        return

    import json

    from .nodes import stable_node_key

    rows = connection.execute(
        "SELECT id, subscription_id, original_name, raw_json FROM nodes "
        "WHERE node_key IS NULL OR node_key = ''"
    ).fetchall()
    for row in rows:
        try:
            proxy = json.loads(row["raw_json"])
        except (TypeError, ValueError):
            continue
        if not isinstance(proxy, dict):
            continue
        key = stable_node_key(
            int(row["subscription_id"]), str(row["original_name"]), proxy
        )
        connection.execute(
            "UPDATE nodes SET node_key = ? WHERE id = ?", (key, row["id"])
        )


def _seed_rule_sets(connection: sqlite3.Connection) -> None:
    from .policy_catalog import RULE_SET_LIBRARY

    sync_builtin_rule_sets(connection, RULE_SET_LIBRARY)


def _migrate_rename_templates(
    connection: sqlite3.Connection, previous_version: int
) -> None:
    """v7：沿用旧默认模板的订阅改用带旗帜的新默认模板。"""

    if previous_version >= 7:
        return
    legacy = {"{airport} · {name}", "{airport} · {region}"}
    rows = connection.execute(
        "SELECT id, rename_template FROM subscriptions"
    ).fetchall()
    for row in rows:
        if str(row["rename_template"]).strip() in legacy:
            connection.execute(
                "UPDATE subscriptions SET rename_template = ? WHERE id = ?",
                ("{airport} · {flag}{region}", row["id"]),
            )


def _migrate_default_user_agent(
    connection: sqlite3.Connection, previous_version: int
) -> None:
    """v8：旧默认 UA 改为 SublinkPro 同款的版本无关默认值。"""

    if previous_version >= 8:
        return
    connection.execute(
        "UPDATE subscriptions SET user_agent = ? WHERE user_agent = ?",
        ("clash.meta", "clash.meta/1.19.35"),
    )


def _migrate_policy_region_groups(
    connection: sqlite3.Connection, previous_version: int
) -> None:
    """v6：完整版模板不再为六个常用地区之外单独建策略组。

    只整理已有完整版方案中的地区组引用，保留其它自定义组和规则。
    被移除地区组的规则出口改投「其他地区节点」，避免留下悬空引用。
    """

    if previous_version >= 6:
        return
    from .policy_catalog import (
        REGION_GROUP_FEATURED,
        REGION_OTHER_GROUP_KEY,
        TEMPLATE_INFO_BY_KEY,
        region_group_key,
    )

    old_full_description = (
        "标准版 + 全部常用服务组（Gemini、社交、流媒体、游戏、云服务、支付等），"
        "并按当前节点库生成全部地区组和其他地区汇总组。"
    )
    new_full_description = TEMPLATE_INFO_BY_KEY["full"]["description"]
    allowed = {region_group_key(region) for region in REGION_GROUP_FEATURED}
    allowed.add(REGION_OTHER_GROUP_KEY)
    rows = connection.execute(
        "SELECT id, description, config_json FROM policy_profiles WHERE template = 'full'"
    ).fetchall()
    for row in rows:
        try:
            config = json.loads(row["config_json"])
        except (TypeError, ValueError):
            continue
        if not isinstance(config, dict) or not isinstance(config.get("groups"), list):
            continue
        all_groups = [group for group in config["groups"] if isinstance(group, dict)]
        removed = {
            group.get("key")
            for group in all_groups
            if isinstance(group.get("key"), str)
            and group["key"].startswith("region_")
            and group["key"] not in allowed
        }
        description = row["description"]
        description_is_old_default = description == old_full_description
        if not removed and not description_is_old_default:
            continue
        fallback = REGION_OTHER_GROUP_KEY if any(
            group.get("key") == REGION_OTHER_GROUP_KEY for group in all_groups
        ) else "select"
        kept_groups = [group for group in all_groups if group.get("key") not in removed]
        for group in kept_groups:
            members = group.get("members")
            if isinstance(members, list):
                group["members"] = [
                    member
                    for member in members
                    if not (
                        isinstance(member, dict)
                        and member.get("kind") == "group"
                        and member.get("key") in removed
                    )
                ]
        for rule in config.get("rules", []):
            target = rule.get("target") if isinstance(rule, dict) else None
            if (
                isinstance(target, dict)
                and target.get("kind") == "group"
                and target.get("key") in removed
            ):
                target["key"] = fallback
        match_target = config.get("match_target")
        if (
            isinstance(match_target, dict)
            and match_target.get("kind") == "group"
            and match_target.get("key") in removed
        ):
            match_target["key"] = fallback
        config["groups"] = kept_groups
        if description_is_old_default:
            description = new_full_description
        connection.execute(
            "UPDATE policy_profiles SET description = ?, config_json = ?, updated_at = ? WHERE id = ?",
            (
                description,
                json.dumps(config, ensure_ascii=False, separators=(",", ":")),
                utc_now(),
                row["id"],
            ),
        )


def _seed_base_configs(
    connection: sqlite3.Connection, previous_version: int
) -> None:
    if previous_version >= 4:
        return
    count = connection.execute("SELECT COUNT(*) FROM base_configs").fetchone()[0]
    if count:
        return
    from .base_configs import DEFAULT_BASE_CONFIG

    now = utc_now()
    connection.execute(
        """
        INSERT INTO base_configs (name, description, config_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            "默认配置",
            "混合端口 + fake-ip DNS 的默认基础配置",
            json.dumps(DEFAULT_BASE_CONFIG, ensure_ascii=False, separators=(",", ":")),
            now,
            now,
        ),
    )


def sync_builtin_rule_sets(
    connection: sqlite3.Connection, entries: list
) -> dict:
    """同步内置规则集目录，保留已有 id（策略通过 rule_set_id 引用）。"""

    now = utc_now()
    inserted = 0
    updated = 0
    for item in entries:
        values = (
            item["name"],
            item["description"],
            item["category"],
            item["behavior"],
            item["format"],
            item["url"],
            int(item["interval"]),
            now,
        )
        existing = connection.execute(
            "SELECT id FROM rule_sets WHERE key = ? AND source = 'builtin'",
            (item["key"],),
        ).fetchone()
        if existing is not None:
            connection.execute(
                """
                UPDATE rule_sets SET
                    name = ?, description = ?, category = ?, behavior = ?,
                    format = ?, url = ?, interval = ?, updated_at = ?
                WHERE id = ?
                """,
                (*values, existing["id"]),
            )
            updated += 1
            continue

        # 内置规则集可能调整内部 key（例如改成与上游文件同名）。已有策略
        # 通过 rule_set_id 引用规则集，不依赖 key，因此可以安全同步。
        legacy = connection.execute(
            "SELECT id FROM rule_sets WHERE source = 'builtin' AND url = ? "
            "ORDER BY id LIMIT 1",
            (item["url"],),
        ).fetchone()
        if legacy is not None:
            connection.execute(
                """
                UPDATE rule_sets SET
                    key = ?, name = ?, description = ?, category = ?,
                    behavior = ?, format = ?, url = ?, interval = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (item["key"], *values, legacy["id"]),
            )
            updated += 1
            continue

        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO rule_sets (
                key, name, description, category, behavior, format, url, interval,
                source, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item["key"],
                item["name"],
                item["description"],
                item["category"],
                item["behavior"],
                item["format"],
                item["url"],
                int(item["interval"]),
                item["source"],
                now,
                now,
            ),
        )
        inserted += cursor.rowcount if cursor.rowcount > 0 else 0
    return {"inserted": inserted, "updated": updated}
