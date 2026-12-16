"""策略方案、策略组、分流规则和规则集的业务逻辑。"""

from __future__ import annotations

import json
import ipaddress
import re
import sqlite3
import urllib.parse
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

import regex as regex_engine
import yaml

from . import db
from .policy_catalog import (
    DEFAULT_HEALTH_URL,
    TEMPLATE_INFO,
    TEMPLATE_INFO_BY_KEY,
    build_template_config,
)


GROUP_TYPES = {"select", "url-test", "fallback", "load-balance"}
LOAD_BALANCE_STRATEGIES = {
    "consistent-hashing",
    "round-robin",
    "sticky-sessions",
}
BUILTIN_TARGETS = {
    "DIRECT",
    "REJECT",
    "REJECT-DROP",
    "COMPATIBLE",
    "PASS",
    "PASS-RULE",
}
GROUP_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
RULE_SET_BEHAVIORS = {"domain", "ipcidr", "classical"}
RULE_SET_FORMATS = {"mrs", "yaml", "text"}
CUSTOM_RULE_TYPES = {
    "DOMAIN": "domain",
    "DOMAIN-SUFFIX": "domain_suffix",
    "DOMAIN-KEYWORD": "domain_keyword",
    "DOMAIN-WILDCARD": "domain_wildcard",
    "DOMAIN-REGEX": "regex",
    "IP-CIDR": "cidr",
    "IP-CIDR6": "cidr",
    "IP-SUFFIX": "cidr",
    "IP-ASN": "asn",
    "GEOIP": "geoip",
    "SRC-GEOIP": "geoip",
    "SRC-IP-ASN": "asn",
    "SRC-IP-CIDR": "cidr",
    "SRC-IP-SUFFIX": "cidr",
    "DST-PORT": "port",
    "SRC-PORT": "port",
    "IN-PORT": "port",
    "IN-TYPE": "text",
    "IN-USER": "text",
    "IN-NAME": "text",
    "PROCESS-NAME": "text",
    "PROCESS-NAME-WILDCARD": "text",
    "PROCESS-NAME-REGEX": "regex",
    "PROCESS-PATH": "text",
    "PROCESS-PATH-WILDCARD": "text",
    "PROCESS-PATH-REGEX": "regex",
    "UID": "uid",
    "NETWORK": "network",
    "DSCP": "dscp",
    "GEOSITE": "geosite",
}


class PolicyServiceError(RuntimeError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def _as_bool(value: Any, label: str, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise PolicyServiceError(f"{label} 必须是布尔值")


def _as_text(
    value: Any,
    label: str,
    *,
    default: Optional[str] = None,
    required: bool = False,
    max_length: int = 1000,
) -> str:
    if value is None:
        value = default
    if value is None:
        if required:
            raise PolicyServiceError(f"{label}不能为空")
        return ""
    if not isinstance(value, str):
        raise PolicyServiceError(f"{label}必须是字符串")
    value = value.strip()
    if not value and required:
        raise PolicyServiceError(f"{label}不能为空")
    if len(value) > max_length:
        raise PolicyServiceError(f"{label}不能超过 {max_length} 个字符")
    return value


def _as_int(value: Any, label: str, default: int, minimum: int, maximum: int) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise PolicyServiceError(f"{label}必须是整数")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise PolicyServiceError(f"{label}必须是整数") from None
    if number < minimum or number > maximum:
        raise PolicyServiceError(f"{label}必须在 {minimum}–{maximum} 之间")
    return number


def _split_patterns(value: str) -> List[str]:
    return [part.strip() for part in value.split("`") if part.strip()]


def _compile_filter_patterns(value: str, label: str) -> List[Any]:
    compiled = []
    for pattern in _split_patterns(value):
        try:
            compiled.append(regex_engine.compile(pattern))
        except Exception as exc:  # regex.error has several subclasses in practice.
            raise PolicyServiceError(
                f"{label} 正则无效：{str(exc).splitlines()[0]}"
            ) from None
    return compiled


def _validate_url(url: str, label: str) -> str:
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        raise PolicyServiceError(f"{label}格式无效") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise PolicyServiceError(f"{label}必须是 http 或 https URL")
    if any(character.isspace() for character in url):
        raise PolicyServiceError(f"{label}不能包含空白字符")
    return url


def list_policy_templates() -> List[Dict[str, str]]:
    return [dict(item) for item in TEMPLATE_INFO]


def _rule_set_public(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": int(row["id"]),
        "key": row["key"],
        "name": row["name"],
        "description": row["description"],
        "category": row["category"],
        "behavior": row["behavior"],
        "format": row["format"],
        "url": row["url"],
        "interval": int(row["interval"]),
        "source": row["source"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_rule_sets(db_path: Path) -> List[Dict[str, Any]]:
    connection = db.connect(db_path)
    try:
        rows = connection.execute(
            "SELECT * FROM rule_sets ORDER BY CASE source WHEN 'builtin' THEN 0 ELSE 1 END, id ASC"
        ).fetchall()
        referenced: Counter = Counter()
        for row in connection.execute(
            "SELECT config_json FROM policy_profiles"
        ).fetchall():
            try:
                config = json.loads(row["config_json"])
            except (TypeError, ValueError):
                continue
            for rule in config.get("rules", []):
                if not isinstance(rule, Mapping):
                    continue
                try:
                    referenced[int(rule.get("rule_set_id"))] += 1
                except (TypeError, ValueError):
                    continue
        result = []
        for row in rows:
            item = _rule_set_public(row)
            item["referenced_count"] = referenced.get(item["id"], 0)
            result.append(item)
        return result
    finally:
        connection.close()


def create_rule_set(db_path: Path, payload: Mapping[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise PolicyServiceError("请求体必须是 JSON 对象")
    key = _as_text(payload.get("key"), "规则集 key", required=True, max_length=64)
    if not GROUP_KEY_RE.fullmatch(key):
        raise PolicyServiceError("规则集 key 只能包含字母、数字、下划线和连字符，且需以字母或数字开头")
    name = _as_text(payload.get("name"), "规则集名称", required=True, max_length=80)
    description = _as_text(
        payload.get("description"), "规则集说明", default="", max_length=300
    )
    behavior = _as_text(payload.get("behavior"), "behavior", required=True)
    if behavior not in RULE_SET_BEHAVIORS:
        raise PolicyServiceError("behavior 必须是 domain、ipcidr 或 classical")
    format_ = _as_text(payload.get("format"), "format", required=True)
    if format_ not in RULE_SET_FORMATS:
        raise PolicyServiceError("format 必须是 mrs、yaml 或 text")
    url = _as_text(payload.get("url"), "规则集 URL", required=True, max_length=2000)
    _validate_url(url, "规则集 URL")
    interval = _as_int(
        payload.get("interval"), "更新间隔", 86400, 60, 2592000
    )
    category = _as_text(payload.get("category"), "分类", default="自定义", max_length=40) or "自定义"
    now = db.utc_now()
    connection = db.connect(db_path)
    try:
        try:
            cursor = connection.execute(
                """
                INSERT INTO rule_sets (
                    key, name, description, category, behavior, format, url,
                    interval, source, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'custom', ?, ?)
                """,
                (key, name, description, category, behavior, format_, url, interval, now, now),
            )
        except sqlite3.IntegrityError:
            raise PolicyServiceError(f"规则集 key「{key}」已存在", 409) from None
        connection.commit()
        row = connection.execute(
            "SELECT * FROM rule_sets WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        item = _rule_set_public(row)
        item["referenced_count"] = 0
        return item
    finally:
        connection.close()


def delete_rule_set(db_path: Path, rule_set_id: int) -> None:
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM rule_sets WHERE id = ?", (rule_set_id,)
        ).fetchone()
        if row is None:
            raise PolicyServiceError("规则集不存在", 404)
        if row["source"] != "custom":
            raise PolicyServiceError("内置规则集不能删除")
        referenced = 0
        for policy_row in connection.execute(
            "SELECT config_json FROM policy_profiles"
        ).fetchall():
            try:
                config = json.loads(policy_row["config_json"])
            except (TypeError, ValueError):
                continue
            for rule in config.get("rules", []):
                if isinstance(rule, Mapping) and rule.get("rule_set_id") == rule_set_id:
                    referenced += 1
        if referenced:
            raise PolicyServiceError(
                f"该规则集仍被 {referenced} 条分流规则引用，请先移除这些规则", 409
            )
        connection.execute("DELETE FROM rule_sets WHERE id = ?", (rule_set_id,))
        connection.commit()
    finally:
        connection.close()


def _load_rule_sets(connection: sqlite3.Connection) -> Dict[int, sqlite3.Row]:
    return {
        int(row["id"]): row
        for row in connection.execute("SELECT * FROM rule_sets").fetchall()
    }


def _nodes_snapshot(connection: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT n.node_key, n.name, n.original_name, n.protocol, n.region,
               n.subscription_id, n.sort_index, s.name AS airport
        FROM nodes n JOIN subscriptions s ON s.id = n.subscription_id
        ORDER BY n.subscription_id ASC, n.sort_index ASC
        """
    ).fetchall()
    return [
        {
            "key": row["node_key"],
            "name": row["name"],
            "original_name": row["original_name"],
            "protocol": row["protocol"],
            "region": row["region"],
            "airport": row["airport"],
            "subscription_id": int(row["subscription_id"]),
        }
        for row in rows
    ]


def _available_regions(connection: sqlite3.Connection) -> List[str]:
    return [
        row["region"]
        for row in connection.execute(
            "SELECT DISTINCT region FROM nodes ORDER BY region"
        ).fetchall()
    ]


def _normalize_target_ref(
    value: Any, groups_by_key: Mapping[str, Mapping[str, Any]], label: str
) -> Dict[str, str]:
    if not isinstance(value, Mapping):
        raise PolicyServiceError(f"{label}格式无效")
    kind = value.get("kind")
    if kind == "group":
        key = str(value.get("key") or "").strip()
        if key not in groups_by_key:
            raise PolicyServiceError(f"{label}引用了不存在的策略组：{key or '（空）'}")
        return {"kind": "group", "key": key}
    if kind == "builtin":
        name = str(value.get("name") or "").strip().upper()
        if name not in BUILTIN_TARGETS:
            raise PolicyServiceError(f"{label}引用了不支持的内置目标：{name or '（空）'}")
        return {"kind": "builtin", "name": name}
    raise PolicyServiceError(f"{label}必须是策略组或内置目标")


def _normalize_group(
    raw: Any,
    index: int,
    *,
    groups_by_key: Mapping[str, Mapping[str, Any]],
    node_names: Set[str],
) -> Dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise PolicyServiceError(f"第 {index} 个策略组格式无效")
    key = str(raw.get("key") or "").strip()
    if not GROUP_KEY_RE.fullmatch(key):
        raise PolicyServiceError(
            f"第 {index} 个策略组 key 无效；只能使用字母、数字、下划线和连字符"
        )
    if key in groups_by_key:
        raise PolicyServiceError(f"策略组 key 重复：{key}")
    name = _as_text(raw.get("name"), f"策略组「{key}」名称", required=True, max_length=80)
    if any(ord(character) < 32 for character in name):
        raise PolicyServiceError(f"策略组「{key}」名称不能包含控制字符")
    group_type = _as_text(raw.get("type"), f"策略组「{key}」类型", required=True)
    if group_type not in GROUP_TYPES:
        raise PolicyServiceError(
            f"策略组「{name}」类型必须是 select、url-test、fallback 或 load-balance"
        )
    include_all = _as_bool(raw.get("include_all", False), f"策略组「{name}」include-all")
    filter_text = _as_text(
        raw.get("filter"), f"策略组「{name}」filter", default="", max_length=1200
    )
    exclude_filter = _as_text(
        raw.get("exclude_filter"),
        f"策略组「{name}」exclude-filter",
        default="",
        max_length=1200,
    )
    exclude_type = _as_text(
        raw.get("exclude_type"),
        f"策略组「{name}」exclude-type",
        default="",
        max_length=300,
    )
    _compile_filter_patterns(filter_text, f"策略组「{name}」filter")
    _compile_filter_patterns(exclude_filter, f"策略组「{name}」exclude-filter")

    raw_members = raw.get("members", [])
    if raw_members is None:
        raw_members = []
    if not isinstance(raw_members, list):
        raise PolicyServiceError(f"策略组「{name}」成员必须是列表")
    members: List[Dict[str, str]] = []
    seen_members: Set[Tuple[str, str]] = set()
    for raw_member in raw_members:
        if not isinstance(raw_member, Mapping):
            raise PolicyServiceError(f"策略组「{name}」成员格式无效")
        kind = raw_member.get("kind")
        if kind == "group":
            member_key = str(raw_member.get("key") or "").strip()
            if not member_key:
                raise PolicyServiceError(f"策略组「{name}」存在空的策略组引用")
            if member_key == key:
                raise PolicyServiceError(f"策略组「{name}」不能引用自己")
            identity = ("group", member_key)
            member = {"kind": "group", "key": member_key}
        elif kind == "builtin":
            builtin_name = str(raw_member.get("name") or "").strip().upper()
            if builtin_name not in BUILTIN_TARGETS:
                raise PolicyServiceError(
                    f"策略组「{name}」引用了不支持的内置目标：{builtin_name or '（空）'}"
                )
            identity = ("builtin", builtin_name)
            member = {"kind": "builtin", "name": builtin_name}
        else:
            raise PolicyServiceError(
                f"策略组「{name}」只能包含嵌套策略组或内置目标，不支持指定节点成员"
            )
        if identity in seen_members:
            continue
        seen_members.add(identity)
        members.append(member)

    url = _as_text(raw.get("url"), f"策略组「{name}」url", default="", max_length=500)
    interval = _as_int(raw.get("interval"), f"策略组「{name}」interval", 0, 0, 86400)
    tolerance = _as_int(raw.get("tolerance"), f"策略组「{name}」tolerance", 0, 0, 60000)
    strategy = _as_text(raw.get("strategy"), f"策略组「{name}」strategy", default="", max_length=40)
    if group_type in {"url-test", "fallback", "load-balance"}:
        url = url or DEFAULT_HEALTH_URL
        _validate_url(url, f"策略组「{name}」url")
        interval = interval or 300
    else:
        url = ""
        interval = 0
        tolerance = 0
        strategy = ""
    if group_type == "url-test":
        tolerance = tolerance if tolerance else 20
    else:
        tolerance = 0
    if group_type == "load-balance":
        strategy = strategy or "consistent-hashing"
        if strategy not in LOAD_BALANCE_STRATEGIES:
            raise PolicyServiceError(
                f"策略组「{name}」负载均衡策略不支持：{strategy}"
            )
    else:
        strategy = ""

    if name in BUILTIN_TARGETS:
        raise PolicyServiceError(f"策略组名称不能使用内置目标名：{name}")
    if name in node_names:
        raise PolicyServiceError(f"策略组名称与节点名冲突：{name}")

    return {
        "key": key,
        "name": name,
        "type": group_type,
        "include_all": include_all,
        "filter": filter_text,
        "exclude_filter": exclude_filter,
        "exclude_type": exclude_type,
        "members": members,
        "url": url,
        "interval": interval,
        "tolerance": tolerance,
        "strategy": strategy,
    }


def _has_cycle(groups: Mapping[str, Mapping[str, Any]]) -> Optional[str]:
    visiting: Set[str] = set()
    visited: Set[str] = set()

    def visit(key: str) -> Optional[str]:
        if key in visited:
            return None
        if key in visiting:
            return key
        visiting.add(key)
        group = groups.get(key)
        if group:
            for member in group["members"]:
                if member["kind"] == "group":
                    circular = visit(member["key"])
                    if circular:
                        return circular
        visiting.remove(key)
        visited.add(key)
        return None

    for key in groups:
        circular = visit(key)
        if circular:
            return circular
    return None


def _validate_port_expression(value: str, index: int) -> str:
    compact = re.sub(r"\s+", "", value)
    parts = re.split(r"[/,]", compact)
    for part in parts:
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not match:
            raise PolicyServiceError(
                f"第 {index} 条规则的端口格式无效；可写单个端口、端口范围，或使用 /、, 分隔多个"
            )
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if not 1 <= start <= 65535 or not 1 <= end <= 65535 or start > end:
            raise PolicyServiceError(f"第 {index} 条规则的端口范围无效")
    return compact


def _normalize_custom_rule_value(rule_type: str, raw_value: Any, index: int) -> str:
    value = _as_text(
        raw_value,
        f"第 {index} 条规则匹配内容",
        required=True,
        max_length=1200,
    )
    family = CUSTOM_RULE_TYPES.get(rule_type)
    if family is None:
        raise PolicyServiceError(f"第 {index} 条规则类型不受支持：{rule_type}")
    if (
        (family != "port" and "," in value)
        or "\r" in value
        or "\n" in value
        or any(ord(character) < 32 for character in value)
    ):
        raise PolicyServiceError(f"第 {index} 条规则的匹配内容不能包含逗号、换行或控制字符")
    if family in {"domain", "domain_suffix", "domain_keyword", "domain_wildcard"}:
        value = value.lower().rstrip(".")
        if family == "domain_suffix":
            value = value.lstrip(".")
        if family in {"domain", "domain_suffix"}:
            if any(character.isspace() for character in value) or any(
                character in value for character in "/*?:"
            ):
                raise PolicyServiceError(
                    f"第 {index} 条规则的域名格式无效；通配符或多个域名请使用对应规则类型"
                )
        elif family == "domain_keyword":
            if any(character.isspace() for character in value):
                raise PolicyServiceError(f"第 {index} 条规则的域名关键词不能包含空白")
        else:
            if any(character.isspace() for character in value) or any(
                character in value for character in "/:"
            ):
                raise PolicyServiceError(f"第 {index} 条规则的域名通配符格式无效")
        if not value:
            raise PolicyServiceError(f"第 {index} 条规则的匹配内容不能为空")
        return value
    if family == "regex":
        try:
            regex_engine.compile(value)
        except Exception as exc:
            raise PolicyServiceError(
                f"第 {index} 条规则的正则无效：{str(exc).splitlines()[0]}"
            ) from None
        return value
    if family == "cidr":
        try:
            ipaddress.ip_network(value, strict=False)
        except ValueError:
            raise PolicyServiceError(
                f"第 {index} 条规则的 IP 段格式无效（示例：203.0.113.0/24 或 2001:db8::/32）"
            ) from None
        return value
    if family == "asn":
        normalized = value.upper()
        if normalized.startswith("AS"):
            normalized = normalized[2:]
        if not normalized.isdigit():
            raise PolicyServiceError(f"第 {index} 条规则的 ASN 必须是数字，例如 13335")
        return normalized
    if family == "geoip":
        if not re.fullmatch(r"[A-Za-z]{2}", value):
            raise PolicyServiceError(
                f"第 {index} 条规则的国家/地区代码必须是两位字母，例如 CN"
            )
        return value.upper()
    if family == "geosite":
        if not re.fullmatch(r"[A-Za-z0-9_.!@-]+", value):
            raise PolicyServiceError(f"第 {index} 条规则的 GeoSite 分类格式无效")
        return value
    if family == "port":
        return _validate_port_expression(value, index)
    if family == "uid":
        if not value.isdigit():
            raise PolicyServiceError(f"第 {index} 条规则的 UID 必须是数字")
        return value
    if family == "network":
        normalized = value.lower()
        if normalized not in {"tcp", "udp"}:
            raise PolicyServiceError(f"第 {index} 条规则的 NETWORK 只能是 tcp 或 udp")
        return normalized
    if family == "dscp":
        if not value.isdigit() or not 0 <= int(value) <= 63:
            raise PolicyServiceError(f"第 {index} 条规则的 DSCP 必须是 0–63 的整数")
        return str(int(value))
    return value


def normalize_policy_config(
    config: Any, rule_sets_by_id: Mapping[int, sqlite3.Row], nodes: Sequence[Mapping[str, Any]]
) -> Dict[str, Any]:
    if not isinstance(config, Mapping):
        raise PolicyServiceError("策略方案配置必须是 JSON 对象")
    if not isinstance(config.get("groups"), list):
        raise PolicyServiceError("策略组列表必须是数组")
    if not isinstance(config.get("rules"), list):
        raise PolicyServiceError("分流规则列表必须是数组")
    if not config["groups"]:
        raise PolicyServiceError("至少需要保留一个策略组")

    node_names = {str(node.get("name") or "") for node in nodes}

    groups_by_key: Dict[str, Dict[str, Any]] = {}
    names: Set[str] = set()
    declared_keys = {
        str(raw.get("key") or "")
        for raw in config["groups"]
        if isinstance(raw, Mapping)
    }
    for index, raw in enumerate(config["groups"], 1):
        group = _normalize_group(
            raw,
            index,
            groups_by_key=groups_by_key,
            node_names=node_names,
        )
        if group["name"] in names:
            raise PolicyServiceError(f"策略组名称重复：{group['name']}")
        names.add(group["name"])
        for member in group["members"]:
            if member["kind"] == "group" and member["key"] not in declared_keys:
                raise PolicyServiceError(
                    f"策略组「{group['name']}」引用了不存在的策略组：{member['key']}"
                )
        groups_by_key[group["key"]] = group

    circular = _has_cycle(groups_by_key)
    if circular:
        raise PolicyServiceError(f"策略组引用存在循环：{circular}")

    normalized_rules: List[Dict[str, Any]] = []
    for index, raw_rule in enumerate(config["rules"], 1):
        if not isinstance(raw_rule, Mapping):
            raise PolicyServiceError(f"第 {index} 条分流规则格式无效")
        target = _normalize_target_ref(
            raw_rule.get("target"), groups_by_key, f"第 {index} 条规则目标"
        )
        common = {
            "target": target,
            "no_resolve": _as_bool(
                raw_rule.get("no_resolve", False),
                f"第 {index} 条规则 no-resolve",
            ),
            "enabled": _as_bool(
                raw_rule.get("enabled", True), f"第 {index} 条规则 enabled"
            ),
        }
        if raw_rule.get("rule_set_id") is not None:
            try:
                rule_set_id = int(raw_rule.get("rule_set_id"))
            except (TypeError, ValueError):
                raise PolicyServiceError(f"第 {index} 条规则缺少有效的规则集") from None
            if rule_set_id not in rule_sets_by_id:
                raise PolicyServiceError(
                    f"第 {index} 条规则引用了不存在的规则集：{rule_set_id}"
                )
            normalized_rules.append({"rule_set_id": rule_set_id, **common})
            continue
        raw_type = _as_text(
            raw_rule.get("type"),
            f"第 {index} 条规则类型",
            required=True,
            max_length=40,
        )
        rule_type = raw_type.upper()
        if rule_type not in CUSTOM_RULE_TYPES:
            raise PolicyServiceError(
                f"第 {index} 条规则类型不受支持：{rule_type}"
            )
        value = _normalize_custom_rule_value(
            rule_type, raw_rule.get("value"), index
        )
        normalized_rules.append(
            {"type": rule_type, "value": value, **common}
        )

    if "match_target" not in config:
        raise PolicyServiceError("缺少兜底规则 MATCH 的目标")
    match_target = _normalize_target_ref(
        config.get("match_target"), groups_by_key, "兜底规则 MATCH 目标"
    )
    return {
        "groups": list(groups_by_key.values()),
        "rules": normalized_rules,
        "match_target": match_target,
    }


def _policy_public(row: sqlite3.Row, config: Mapping[str, Any], *, summary: bool = False) -> Dict[str, Any]:
    policy: Dict[str, Any] = {
        "id": int(row["id"]),
        "name": row["name"],
        "description": row["description"],
        "template": row["template"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if summary:
        policy["group_count"] = len(config.get("groups", []))
        policy["rule_count"] = len(config.get("rules", []))
    else:
        policy["groups"] = config.get("groups", [])
        policy["rules"] = config.get("rules", [])
        policy["match_target"] = config.get("match_target")
    return policy


def list_policies(db_path: Path) -> List[Dict[str, Any]]:
    connection = db.connect(db_path)
    try:
        rows = connection.execute(
            "SELECT * FROM policy_profiles ORDER BY id ASC"
        ).fetchall()
        policies = []
        for row in rows:
            try:
                config = json.loads(row["config_json"])
            except (TypeError, ValueError):
                config = {"groups": [], "rules": []}
            policies.append(_policy_public(row, config, summary=True))
        return policies
    finally:
        connection.close()


def _get_policy_row(connection: sqlite3.Connection, policy_id: int) -> sqlite3.Row:
    row = connection.execute(
        "SELECT * FROM policy_profiles WHERE id = ?", (policy_id,)
    ).fetchone()
    if row is None:
        raise PolicyServiceError("策略方案不存在", 404)
    return row


def _load_config(row: sqlite3.Row) -> Dict[str, Any]:
    try:
        value = json.loads(row["config_json"])
    except (TypeError, ValueError):
        raise PolicyServiceError("策略方案配置已损坏", 500) from None
    if not isinstance(value, Mapping):
        raise PolicyServiceError("策略方案配置已损坏", 500)
    return dict(value)


def _target_name(target: Mapping[str, Any], groups_by_key: Mapping[str, Mapping[str, Any]]) -> Optional[str]:
    if target.get("kind") == "builtin":
        return target.get("name")
    group = groups_by_key.get(str(target.get("key") or ""))
    return group["name"] if group else None


def _filtered_nodes(
    group: Mapping[str, Any],
    nodes: Sequence[Mapping[str, Any]],
    *,
    errors: Optional[List[str]] = None,
) -> List[Mapping[str, Any]]:
    if not group.get("include_all"):
        return []
    try:
        includes = _compile_filter_patterns(group.get("filter", ""), f"策略组「{group['name']}」filter")
        excludes = _compile_filter_patterns(
            group.get("exclude_filter", ""), f"策略组「{group['name']}」exclude-filter"
        )
    except PolicyServiceError as exc:
        if errors is not None:
            errors.append(exc.message)
        else:
            raise
        return []
    excluded_types = {
        item.strip().lower()
        for item in str(group.get("exclude_type") or "").split("|")
        if item.strip()
    }
    selected = []
    for node in nodes:
        name = str(node.get("name") or "")
        if includes and not any(pattern.search(name) for pattern in includes):
            continue
        if excludes and any(pattern.search(name) for pattern in excludes):
            continue
        if excluded_types and str(node.get("protocol") or "").lower() in excluded_types:
            continue
        selected.append(node)
    return selected


def build_preview(
    config: Mapping[str, Any],
    rule_sets_by_id: Mapping[int, sqlite3.Row],
    nodes: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    """解析节点、校验引用并生成 YAML 片段；对节点库变化保持容错。"""

    errors: List[str] = []
    warnings: List[Dict[str, str]] = []
    raw_groups = config.get("groups", [])
    groups = [group for group in raw_groups if isinstance(group, Mapping)]
    groups_by_key = {str(group.get("key")): group for group in groups}

    names_by_key = {key: group["name"] for key, group in groups_by_key.items()}
    group_rows: List[Dict[str, Any]] = []
    for group in groups:
        key = str(group.get("key"))
        name = str(group.get("name"))
        include_all = bool(group.get("include_all"))
        own_auto = _filtered_nodes(group, nodes, errors=errors)
        auto_names = [str(node["name"]) for node in own_auto]
        group_member_keys: List[str] = []
        builtin_members: List[str] = []
        proxies: List[str] = []
        for member in group.get("members", []):
            if not isinstance(member, Mapping):
                continue
            kind = member.get("kind")
            if kind == "group":
                member_key = str(member.get("key") or "")
                if member_key in names_by_key:
                    group_member_keys.append(member_key)
                    proxies.append(names_by_key[member_key])
                else:
                    errors.append(f"策略组「{name}」引用了不存在的策略组：{member_key}")
            elif kind == "builtin":
                builtin_members.append(str(member.get("name") or ""))
                proxies.append(str(member.get("name") or ""))
        # include-all 的节点由 Mihomo 自动追加；预览中统计并展示命中情况。
        deduped_proxies = list(dict.fromkeys(item for item in proxies if item))
        direct_names = list(dict.fromkeys(auto_names))
        group_rows.append(
            {
                "key": key,
                "name": name,
                "type": group.get("type"),
                "include_all": include_all,
                "auto_node_count": len(auto_names),
                "matched_node_names": direct_names[:20],
                "direct_node_count": len(direct_names),
                "group_member_keys": group_member_keys,
                "group_member_names": [names_by_key[item] for item in group_member_keys],
                "builtin_members": builtin_members,
                "proxies_for_yaml": deduped_proxies,
                "filter": str(group.get("filter") or ""),
                "_own_has_nodes": len(direct_names) > 0,
            }
        )

    by_key_summary = {item["key"]: item for item in group_rows}
    memo: Dict[str, bool] = {}

    def has_nodes(key: str, visiting: Set[str]) -> bool:
        if key in memo:
            return memo[key]
        if key in visiting:
            return False
        summary = by_key_summary.get(key)
        if summary is None:
            return False
        visiting.add(key)
        answer = bool(summary["_own_has_nodes"]) or any(
            has_nodes(member_key, visiting)
            for member_key in summary["group_member_keys"]
        )
        visiting.remove(key)
        memo[key] = answer
        return answer

    for item in group_rows:
        item["empty"] = not has_nodes(item["key"], set())
        if item["empty"]:
            warnings.append(
                {
                    "code": "empty_group",
                    "group_key": item["key"],
                    "message": f"策略组「{item['name']}」当前没有匹配到任何节点或非空子组",
                }
            )
        if item["include_all"] and nodes and item["auto_node_count"] == 0:
            warnings.append(
                {
                    "code": "filter_no_match",
                    "group_key": item["key"],
                    "message": f"策略组「{item['name']}」的 include-all 筛选没有命中任何节点",
                }
            )
        if not item["include_all"] and item["filter"]:
            warnings.append(
                {
                    "code": "filter_ignored",
                    "group_key": item["key"],
                    "message": f"策略组「{item['name']}」的 filter 未生效：未开启 include-all",
                }
            )
        # 移除内部字段，避免外泄到 API。
        item.pop("_own_has_nodes", None)
        item.pop("filter", None)

    yaml_groups: List[Dict[str, Any]] = []
    for item in group_rows:
        group = groups_by_key[item["key"]]
        output: Dict[str, Any] = {
            "name": group["name"],
            "type": group["type"],
        }
        if group.get("include_all"):
            output["include-all"] = True
        if group.get("filter"):
            output["filter"] = group["filter"]
        if group.get("exclude_filter"):
            output["exclude-filter"] = group["exclude_filter"]
        if group.get("exclude_type"):
            output["exclude-type"] = group["exclude_type"]
        if item["proxies_for_yaml"]:
            output["proxies"] = item["proxies_for_yaml"]
        if group["type"] in {"url-test", "fallback", "load-balance"}:
            output["url"] = group["url"]
            output["interval"] = group["interval"]
            if group["type"] == "url-test" and group.get("tolerance"):
                output["tolerance"] = group["tolerance"]
            if group["type"] == "load-balance" and group.get("strategy"):
                output["strategy"] = group["strategy"]
        yaml_groups.append(output)

    providers: Dict[str, Dict[str, Any]] = {}
    yaml_rules: List[str] = []
    rule_set_ids: Set[int] = set()
    enabled_rule_count = 0
    for rule in config.get("rules", []):
        if not isinstance(rule, Mapping) or not rule.get("enabled", True):
            continue
        target_name = _target_name(rule.get("target", {}), groups_by_key)
        if not target_name:
            errors.append("分流规则引用了不存在的策略组")
            continue
        if rule.get("rule_set_id") is not None:
            try:
                rule_set_id = int(rule.get("rule_set_id"))
            except (TypeError, ValueError):
                errors.append("分流规则缺少有效的规则集")
                continue
            rule_set = rule_sets_by_id.get(rule_set_id)
            if rule_set is None:
                errors.append(f"分流规则引用了不存在的规则集：{rule_set_id}")
                continue
            enabled_rule_count += 1
            rule_set_ids.add(rule_set_id)
            suffix = ",no-resolve" if rule.get("no_resolve") else ""
            yaml_rules.append(f"RULE-SET,{rule_set['key']},{target_name}{suffix}")
            providers[rule_set["key"]] = {
                "type": "http",
                "behavior": rule_set["behavior"],
                "format": rule_set["format"],
                "url": rule_set["url"],
                "path": f"./ruleset/{str(rule_set['key']).replace('/', '_')}.{_rule_set_extension(rule_set['format'])}",
                "interval": int(rule_set["interval"]),
            }
            continue
        rule_type = str(rule.get("type") or "").upper()
        value = str(rule.get("value") or "").strip()
        if rule_type not in CUSTOM_RULE_TYPES:
            errors.append(f"分流规则类型不受支持：{rule_type or '（空）'}")
            continue
        if not value:
            errors.append("分流规则缺少匹配内容")
            continue
        enabled_rule_count += 1
        suffix = ",no-resolve" if rule.get("no_resolve") else ""
        yaml_rules.append(f"{rule_type},{value},{target_name}{suffix}")
    match_name = _target_name(config.get("match_target", {}), groups_by_key)
    if match_name:
        yaml_rules.append(f"MATCH,{match_name}")
    else:
        errors.append("兜底规则 MATCH 引用了不存在的策略组")

    yaml_document = yaml.safe_dump(
        {
            "proxy-groups": yaml_groups,
            "rule-providers": providers,
            "rules": yaml_rules,
        },
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=1000,
    )
    errors = list(dict.fromkeys(errors))
    return {
        "yaml": yaml_document,
        "errors": errors,
        "warnings": warnings,
        "groups": group_rows,
        "rule_count": enabled_rule_count,
        "provider_count": len(providers),
    }


def _rule_set_extension(format_: str) -> str:
    return {"mrs": "mrs", "yaml": "yaml", "text": "txt"}.get(format_, "mrs")


def _detail_from_row(
    connection: sqlite3.Connection, row: sqlite3.Row, *, include_preview: bool = True
) -> Dict[str, Any]:
    config = _load_config(row)
    policy = _policy_public(row, config)
    if not include_preview:
        return {"policy": policy}
    rule_sets = _load_rule_sets(connection)
    nodes = _nodes_snapshot(connection)
    return {
        "policy": policy,
        "preview": build_preview(config, rule_sets, nodes),
    }


def get_policy_detail(db_path: Path, policy_id: int) -> Dict[str, Any]:
    connection = db.connect(db_path)
    try:
        row = _get_policy_row(connection, policy_id)
        return _detail_from_row(connection, row)
    finally:
        connection.close()


def _template_config_for_db(
    connection: sqlite3.Connection, template_key: str
) -> Dict[str, Any]:
    try:
        config = build_template_config(
            template_key, _available_regions(connection)
        )
    except ValueError as exc:
        raise PolicyServiceError(str(exc)) from None
    rule_sets = {
        row["key"]: int(row["id"])
        for row in connection.execute("SELECT id, key FROM rule_sets").fetchall()
    }
    converted_rules = []
    for rule in config["rules"]:
        key = rule["rule_set_key"]
        if key not in rule_sets:
            raise PolicyServiceError(f"内置规则集缺失：{key}", 500)
        converted_rules.append(
            {
                "rule_set_id": rule_sets[key],
                "target": rule["target"],
                "no_resolve": bool(rule["no_resolve"]),
                "enabled": bool(rule["enabled"]),
            }
        )
    return {
        "groups": config["groups"],
        "rules": converted_rules,
        "match_target": config["match_target"],
    }


def create_policy(db_path: Path, payload: Mapping[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise PolicyServiceError("请求体必须是 JSON 对象")
    name = _as_text(payload.get("name"), "方案名称", required=True, max_length=80)
    template_key = _as_text(
        payload.get("template"), "模板", default="standard", max_length=20
    ) or "standard"
    if template_key not in TEMPLATE_INFO_BY_KEY:
        raise PolicyServiceError(f"未知的策略模板：{template_key}")
    description = _as_text(
        payload.get("description"),
        "方案说明",
        default=TEMPLATE_INFO_BY_KEY[template_key]["description"],
        max_length=600,
    ) or TEMPLATE_INFO_BY_KEY[template_key]["description"]
    now = db.utc_now()
    connection = db.connect(db_path)
    try:
        config = _template_config_for_db(connection, template_key)
        rule_sets = _load_rule_sets(connection)
        nodes = _nodes_snapshot(connection)
        normalized = normalize_policy_config(config, rule_sets, nodes)
        try:
            cursor = connection.execute(
                """
                INSERT INTO policy_profiles
                    (name, description, template, config_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    description,
                    template_key,
                    json.dumps(normalized, ensure_ascii=False, separators=(",", ":")),
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            raise PolicyServiceError(f"已存在同名策略方案：{name}", 409) from None
        connection.commit()
        return _detail_from_row(connection, _get_policy_row(connection, int(cursor.lastrowid)))
    finally:
        connection.close()


def update_policy(
    db_path: Path, policy_id: int, payload: Mapping[str, Any]
) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise PolicyServiceError("请求体必须是 JSON 对象")
    connection = db.connect(db_path)
    try:
        row = _get_policy_row(connection, policy_id)
        old_config = _load_config(row)
        name = _as_text(
            payload.get("name", row["name"]), "方案名称", required=True, max_length=80
        )
        description = _as_text(
            payload.get("description", row["description"]),
            "方案说明",
            default=row["description"],
            max_length=600,
        )
        candidate = {
            "groups": payload.get("groups", old_config.get("groups", [])),
            "rules": payload.get("rules", old_config.get("rules", [])),
            "match_target": payload.get("match_target", old_config.get("match_target")),
        }
        normalized = normalize_policy_config(
            candidate, _load_rule_sets(connection), _nodes_snapshot(connection)
        )
        try:
            connection.execute(
                """
                UPDATE policy_profiles
                SET name = ?, description = ?, config_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    name,
                    description,
                    json.dumps(normalized, ensure_ascii=False, separators=(",", ":")),
                    db.utc_now(),
                    policy_id,
                ),
            )
        except sqlite3.IntegrityError:
            raise PolicyServiceError(f"已存在同名策略方案：{name}", 409) from None
        connection.commit()
        return _detail_from_row(connection, _get_policy_row(connection, policy_id))
    finally:
        connection.close()


def delete_policy(db_path: Path, policy_id: int) -> None:
    connection = db.connect(db_path)
    try:
        _get_policy_row(connection, policy_id)
        references = connection.execute(
            "SELECT name FROM delivery_profiles WHERE policy_id = ? ORDER BY id",
            (policy_id,),
        ).fetchall()
        if references:
            names = "、".join(row["name"] for row in references[:3])
            raise PolicyServiceError(
                f"策略方案仍被生成订阅引用：{names}。请先修改或删除这些生成订阅",
                409,
            )
        connection.execute(
            "DELETE FROM policy_profiles WHERE id = ?", (policy_id,)
        )
        connection.commit()
    finally:
        connection.close()
