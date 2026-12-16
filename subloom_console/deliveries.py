"""生成订阅：把节点来源、策略方案和基础配置组合成完整 Mihomo YAML。"""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import yaml

from . import base_configs, db, policies, subscriptions


class DeliveryError(RuntimeError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


YAML_HEADER = (
    "# 由 Subloom 生成\n"
    "# 包含节点凭据，请妥善保管，不要公开分享。\n\n"
)


def _as_text(
    value: Any,
    label: str,
    *,
    default: Optional[str] = None,
    required: bool = False,
    max_length: int = 80,
) -> str:
    if value is None:
        value = default
    if value is None:
        if required:
            raise DeliveryError(f"{label}不能为空")
        return ""
    if not isinstance(value, str):
        raise DeliveryError(f"{label}必须是字符串")
    value = value.strip()
    if not value and required:
        raise DeliveryError(f"{label}不能为空")
    if len(value) > max_length:
        raise DeliveryError(f"{label}不能超过 {max_length} 个字符")
    return value


def _as_int_id(value: Any, label: str) -> int:
    if isinstance(value, bool):
        raise DeliveryError(f"{label}必须是整数")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise DeliveryError(f"{label}必须是整数") from None
    if number <= 0:
        raise DeliveryError(f"{label}必须是正整数")
    return number


def _public(row: sqlite3.Row) -> Dict[str, Any]:
    try:
        subscription_ids = json.loads(row["subscription_ids_json"])
    except (TypeError, ValueError):
        subscription_ids = []
    if not isinstance(subscription_ids, list):
        subscription_ids = []
    token = row["token"]
    return {
        "id": int(row["id"]),
        "name": row["name"],
        "description": row["description"],
        "subscription_ids": [int(item) for item in subscription_ids],
        "policy_id": int(row["policy_id"]),
        "base_config_id": int(row["base_config_id"]),
        "token": token,
        "path": f"/sub/{token}",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_deliveries(db_path: Path) -> List[Dict[str, Any]]:
    connection = db.connect(db_path)
    try:
        rows = connection.execute(
            "SELECT * FROM delivery_profiles ORDER BY id ASC"
        ).fetchall()
        return [_public(row) for row in rows]
    finally:
        connection.close()


def get_delivery(db_path: Path, delivery_id: int) -> Dict[str, Any]:
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM delivery_profiles WHERE id = ?", (delivery_id,)
        ).fetchone()
        if row is None:
            raise DeliveryError("生成订阅条目不存在", 404)
        return _public(row)
    finally:
        connection.close()


def _validate_payload(
    connection: sqlite3.Connection,
    payload: Mapping[str, Any],
    old: Optional[sqlite3.Row] = None,
) -> Tuple[str, str, List[int], int, int]:
    if not isinstance(payload, Mapping):
        raise DeliveryError("请求体必须是 JSON 对象")
    old_ids: List[int] = []
    if old is not None:
        try:
            old_ids = [int(item) for item in json.loads(old["subscription_ids_json"])]
        except (TypeError, ValueError):
            old_ids = []
    name = _as_text(
        payload.get("name", old["name"] if old is not None else None),
        "订阅名称",
        required=True,
        max_length=80,
    )
    if any(ord(character) < 32 for character in name):
        raise DeliveryError("订阅名称不能包含控制字符")
    description = _as_text(
        payload.get("description", old["description"] if old is not None else ""),
        "说明",
        default="",
        max_length=500,
    )
    raw_ids = payload.get("subscription_ids", old_ids)
    if not isinstance(raw_ids, list) or not raw_ids:
        raise DeliveryError("至少选择一个订阅来源")
    subscription_ids: List[int] = []
    for raw in raw_ids:
        value = _as_int_id(raw, "订阅来源 ID")
        if value not in subscription_ids:
            subscription_ids.append(value)
    placeholders = ",".join("?" for _ in subscription_ids)
    existing = {
        int(item["id"])
        for item in connection.execute(
            f"SELECT id FROM subscriptions WHERE id IN ({placeholders})",
            subscription_ids,
        ).fetchall()
    }
    missing = [str(item) for item in subscription_ids if item not in existing]
    if missing:
        raise DeliveryError(f"订阅来源不存在：{', '.join(missing)}")
    policy_id = _as_int_id(
        payload.get("policy_id", old["policy_id"] if old is not None else None),
        "策略方案 ID",
    )
    if (
        connection.execute(
            "SELECT 1 FROM policy_profiles WHERE id = ?", (policy_id,)
        ).fetchone()
        is None
    ):
        raise DeliveryError("策略方案不存在", 404)
    base_config_id = _as_int_id(
        payload.get(
            "base_config_id", old["base_config_id"] if old is not None else None
        ),
        "基础配置 ID",
    )
    if (
        connection.execute(
            "SELECT 1 FROM base_configs WHERE id = ?", (base_config_id,)
        ).fetchone()
        is None
    ):
        raise DeliveryError("基础配置不存在", 404)
    return name, description, subscription_ids, policy_id, base_config_id


def _unique_token(connection: sqlite3.Connection) -> str:
    for _ in range(10):
        token = secrets.token_urlsafe(24)
        if (
            connection.execute(
                "SELECT 1 FROM delivery_profiles WHERE token = ?", (token,)
            ).fetchone()
            is None
        ):
            return token
    raise DeliveryError("无法生成唯一的订阅 token", 500)


def create_delivery(db_path: Path, payload: Mapping[str, Any]) -> Dict[str, Any]:
    connection = db.connect(db_path)
    try:
        name, description, subscription_ids, policy_id, base_config_id = (
            _validate_payload(connection, payload)
        )
        token = _unique_token(connection)
        now = db.utc_now()
        try:
            cursor = connection.execute(
                """
                INSERT INTO delivery_profiles (
                    name, description, subscription_ids_json, policy_id,
                    base_config_id, token, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    description,
                    json.dumps(subscription_ids, separators=(",", ":")),
                    policy_id,
                    base_config_id,
                    token,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            raise DeliveryError(f"订阅名称「{name}」已存在", 409) from None
        connection.commit()
        row = connection.execute(
            "SELECT * FROM delivery_profiles WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return _public(row)
    finally:
        connection.close()


def update_delivery(
    db_path: Path, delivery_id: int, payload: Mapping[str, Any]
) -> Dict[str, Any]:
    connection = db.connect(db_path)
    try:
        old = connection.execute(
            "SELECT * FROM delivery_profiles WHERE id = ?", (delivery_id,)
        ).fetchone()
        if old is None:
            raise DeliveryError("生成订阅条目不存在", 404)
        name, description, subscription_ids, policy_id, base_config_id = (
            _validate_payload(connection, payload, old)
        )
        now = db.utc_now()
        try:
            connection.execute(
                """
                UPDATE delivery_profiles SET
                    name = ?, description = ?, subscription_ids_json = ?,
                    policy_id = ?, base_config_id = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    name,
                    description,
                    json.dumps(subscription_ids, separators=(",", ":")),
                    policy_id,
                    base_config_id,
                    now,
                    delivery_id,
                ),
            )
        except sqlite3.IntegrityError:
            raise DeliveryError(f"订阅名称「{name}」已存在", 409) from None
        connection.commit()
        row = connection.execute(
            "SELECT * FROM delivery_profiles WHERE id = ?", (delivery_id,)
        ).fetchone()
        return _public(row)
    finally:
        connection.close()


def delete_delivery(db_path: Path, delivery_id: int) -> None:
    connection = db.connect(db_path)
    try:
        cursor = connection.execute(
            "DELETE FROM delivery_profiles WHERE id = ?", (delivery_id,)
        )
        if cursor.rowcount == 0:
            raise DeliveryError("生成订阅条目不存在", 404)
        connection.commit()
    finally:
        connection.close()


def _merge_dns_policy(
    manual: Mapping[str, Sequence[str]],
    sources: Sequence[Mapping[str, Any]],
) -> Dict[str, List[str]]:
    merged: Dict[str, List[str]] = {
        str(key): [str(item) for item in values] for key, values in manual.items()
    }
    origins: Dict[str, str] = {str(key).lower(): "基础配置" for key in manual}
    for source in sources:
        label = str(source["name"])
        try:
            raw_policy = json.loads(source["dns_policy_json"] or "{}")
        except (TypeError, ValueError):
            raise DeliveryError(f"订阅「{label}」的 DNS 例外数据已损坏") from None
        if not isinstance(raw_policy, Mapping):
            raise DeliveryError(f"订阅「{label}」的 DNS 例外数据格式无效")
        for raw_domain, raw_resolvers in raw_policy.items():
            domain = str(raw_domain).strip()
            if not domain:
                continue
            resolvers = raw_resolvers if isinstance(raw_resolvers, list) else [raw_resolvers]
            values = [str(item).strip() for item in resolvers if str(item).strip()]
            if not values:
                continue
            normalized_domain = domain.lower()
            if normalized_domain in origins:
                current = merged.get(domain)
                if current is None:
                    # 大小写不同的同名 key 已存在于另一个来源，统一按 lower 比较。
                    existing_key = next(
                        (
                            key
                            for key in merged
                            if key.lower() == normalized_domain
                        ),
                        None,
                    )
                    current = merged.get(existing_key) if existing_key else None
                if current is None or sorted(current) != sorted(values):
                    raise DeliveryError(
                        f"DNS 例外冲突：{domain} 在「{origins[normalized_domain]}」中解析器不同，"
                        f"订阅「{label}」提供了另一组 DNS"
                    )
                continue
            merged[domain] = values
            origins[normalized_domain] = label
    return merged


def _build_yaml(
    db_path: Path,
    delivery: Mapping[str, Any],
) -> Dict[str, Any]:
    subscription_ids = [int(item) for item in delivery["subscription_ids"]]
    connection = db.connect(db_path)
    try:
        placeholders = ",".join("?" for _ in subscription_ids)
        subscription_rows = connection.execute(
            f"SELECT * FROM subscriptions WHERE id IN ({placeholders})",
            subscription_ids,
        ).fetchall()
    finally:
        connection.close()
    by_id = {int(row["id"]): row for row in subscription_rows}
    selected_subscriptions = [
        by_id[item] for item in subscription_ids if item in by_id
    ]

    selected_nodes = [
        node
        for node in subscriptions.list_nodes(db_path)
        if int(node["subscription_id"]) in set(subscription_ids)
    ]
    if not selected_nodes:
        raise DeliveryError("所选订阅来源没有节点，无法生成配置")
    names: List[str] = [str(node["name"]) for node in selected_nodes]
    duplicates = sorted(
        {name for name in names if names.count(name) > 1}
    )
    if duplicates:
        raise DeliveryError(
            "所选节点存在重名，无法生成唯一的 proxies："
            + "、".join(duplicates[:5])
        )

    connection = db.connect(db_path)
    try:
        raw_rows = connection.execute(
            f"SELECT id, raw_json FROM nodes WHERE subscription_id IN ({placeholders})",
            subscription_ids,
        ).fetchall()
    finally:
        connection.close()
    raw_by_id = {int(row["id"]): row["raw_json"] for row in raw_rows}
    proxies: List[Dict[str, Any]] = []
    for node in selected_nodes:
        raw_json = raw_by_id.get(int(node["id"]))
        if raw_json is None:
            raise DeliveryError(f"节点「{node['name']}」的原始数据不存在")
        try:
            proxy = json.loads(raw_json)
        except (TypeError, ValueError):
            raise DeliveryError(f"节点「{node['name']}」的原始数据无法解析") from None
        if not isinstance(proxy, dict):
            raise DeliveryError(f"节点「{node['name']}」的原始数据格式无效")
        proxy = dict(proxy)
        proxy["name"] = node["name"]
        proxies.append(proxy)

    policy_detail = policies.get_policy_detail(
        db_path, int(delivery["policy_id"])
    )
    policy = policy_detail["policy"]
    policy_config = {
        "groups": policy["groups"],
        "rules": policy["rules"],
        "match_target": policy["match_target"],
    }
    rule_sets = {
        int(item["id"]): item for item in policies.list_rule_sets(db_path)
    }
    preview = policies.build_preview(policy_config, rule_sets, selected_nodes)
    if preview["errors"]:
        raise DeliveryError(
            "策略与分流配置不适用于所选节点："
            + "；".join(preview["errors"])
        )
    fragment = yaml.safe_load(preview["yaml"]) or {}
    if not isinstance(fragment, Mapping):
        raise DeliveryError("策略与分流片段无法解析")

    base = base_configs.get_base_config(db_path, int(delivery["base_config_id"]))
    base_config = base_configs.normalize_config(base["config"])
    base_config["dns"]["proxy_server_nameserver_policy"] = _merge_dns_policy(
        base_config["dns"]["proxy_server_nameserver_policy"],
        selected_subscriptions,
    )
    full_config = base_configs.to_mihomo_config(base_config)
    full_config["proxies"] = proxies
    full_config["proxy-groups"] = fragment.get("proxy-groups", [])
    full_config["rule-providers"] = fragment.get("rule-providers", {})
    full_config["rules"] = fragment.get("rules", [])

    yaml_text = YAML_HEADER + yaml.safe_dump(
        full_config,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=1000,
    )
    stats = {
        "node_count": len(proxies),
        "subscription_count": len(selected_subscriptions),
        "group_count": len(full_config["proxy-groups"]),
        "rule_count": len(full_config["rules"]),
        "provider_count": len(full_config["rule-providers"]),
        "dns_policy_count": len(
            base_config["dns"]["proxy_server_nameserver_policy"]
        ),
    }
    return {
        "yaml": yaml_text,
        "warnings": preview["warnings"],
        "stats": stats,
    }


def preview_delivery(db_path: Path, delivery_id: int) -> Dict[str, Any]:
    delivery = get_delivery(db_path, delivery_id)
    return {"delivery": delivery, **_build_yaml(db_path, delivery)}


def get_delivery_by_token(db_path: Path, token: str) -> Optional[Dict[str, Any]]:
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM delivery_profiles WHERE token = ?", (token,)
        ).fetchone()
        return _public(row) if row is not None else None
    finally:
        connection.close()


def generate_delivery_by_token(db_path: Path, token: str) -> Dict[str, Any]:
    delivery = get_delivery_by_token(db_path, token)
    if delivery is None:
        raise DeliveryError("订阅不存在", 404)
    return _build_yaml(db_path, delivery)
