"""策略分流域名测试：按当前方案的规则顺序匹配域名，并推导策略组出口路径。"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from . import db
from .fetcher import SubscriptionFetchError, fetch_bytes
from .policies import (
    CUSTOM_RULE_TYPES,
    PolicyServiceError,
    _filtered_nodes,
    _load_rule_sets,
    _nodes_snapshot,
    _target_name,
    normalize_policy_config,
)
from .rule_matching import (
    DOMAIN_RULE_TYPES,
    DomainMatchError,
    DomainPatterns,
    match_domain_rule,
    normalize_test_domain,
    parse_domain_rule_set,
)


class DomainTestError(RuntimeError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


RULE_SET_CACHE_TTL_SECONDS = 6 * 60 * 60
RULE_SET_MEMORY_LIMIT = 128

_GROUP_TYPE_NOTES = {
    "url-test": "运行时按测速结果自动选择节点",
    "fallback": "运行时按成员顺序选择第一个可用节点",
    "load-balance": "运行时按负载均衡策略分发流量",
}

_memory_cache: "OrderedDict[str, Tuple[float, DomainPatterns]]" = OrderedDict()
_cache_lock = threading.Lock()


def clear_rule_set_cache() -> None:
    """清空当前进程内的规则集匹配器缓存（测试与调试用）。"""

    with _cache_lock:
        _memory_cache.clear()


def _rule_set_cache_key(rule_set: Mapping[str, Any]) -> str:
    fmt = str(rule_set.get("format") or "").lower()
    url = str(rule_set.get("url") or "")
    return hashlib.sha256(f"{fmt}\0{url}".encode("utf-8")).hexdigest()


def _disk_cache_path(db_path: Path, key: str) -> Path:
    return Path(db_path).parent / "rule-cache" / f"{key}.bin"


def _memory_get(key: str, now: float) -> Optional[DomainPatterns]:
    with _cache_lock:
        entry = _memory_cache.get(key)
        if entry is None:
            return None
        if now - entry[0] > RULE_SET_CACHE_TTL_SECONDS:
            _memory_cache.pop(key, None)
            return None
        _memory_cache.move_to_end(key)
        return entry[1]


def _memory_put(key: str, matcher: DomainPatterns, fetched_at: float) -> None:
    with _cache_lock:
        _memory_cache[key] = (fetched_at, matcher)
        _memory_cache.move_to_end(key)
        while len(_memory_cache) > RULE_SET_MEMORY_LIMIT:
            _memory_cache.popitem(last=False)


def _read_disk_cache(path: Path, now: float) -> Optional[bytes]:
    try:
        modified = path.stat().st_mtime
    except OSError:
        return None
    if now - modified > RULE_SET_CACHE_TTL_SECONDS:
        return None
    try:
        return path.read_bytes()
    except OSError:
        return None


def _write_disk_cache(path: Path, data: bytes) -> None:
    temp: Optional[Path] = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temp = path.with_name(
            f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        temp.write_bytes(data)
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    except OSError:
        if temp is not None:
            try:
                temp.unlink()
            except OSError:
                pass


def load_rule_set_matcher(
    db_path: Path,
    rule_set: Mapping[str, Any],
    *,
    proxy_url: Optional[str] = None,
    timeout: float = 12.0,
    allow_private: bool = False,
) -> DomainPatterns:
    """读取（必要时下载并缓存）一个 domain behavior 规则集的匹配器。"""

    fmt = str(rule_set.get("format") or "").lower()
    if fmt not in {"mrs", "yaml", "text"}:
        raise DomainTestError(f"不支持的规则集格式：{fmt or '（空）'}", 400)
    url = str(rule_set.get("url") or "").strip()
    if not url:
        raise DomainTestError("规则集缺少下载地址", 400)

    key = _rule_set_cache_key(rule_set)
    now = time.time()
    cached_matcher = _memory_get(key, now)
    if cached_matcher is not None:
        return cached_matcher

    disk_path = _disk_cache_path(db_path, key)
    cached_data = _read_disk_cache(disk_path, now)
    if cached_data is not None:
        try:
            matcher = parse_domain_rule_set(fmt, cached_data)
        except Exception:
            cached_data = None
        else:
            _memory_put(key, matcher, now)
            return matcher

    try:
        fetched = fetch_bytes(
            url,
            proxy_url=proxy_url,
            timeout=timeout,
            allow_private=allow_private,
        )
    except SubscriptionFetchError as exc:
        raise DomainTestError(f"下载规则集内容失败：{exc}", 502) from None

    try:
        matcher = parse_domain_rule_set(fmt, fetched.data)
    except Exception as exc:
        raise DomainTestError(f"解析规则集内容失败：{exc}", 502) from None

    _write_disk_cache(disk_path, fetched.data)
    _memory_put(key, matcher, time.time())
    return matcher


def _target_public(
    target: Mapping[str, Any], groups_by_key: Mapping[str, Mapping[str, Any]]
) -> Dict[str, Any]:
    if target.get("kind") == "builtin":
        return {"kind": "builtin", "name": str(target.get("name") or "").upper()}
    key = str(target.get("key") or "")
    group = groups_by_key.get(key)
    return {
        "kind": "group",
        "key": key,
        "name": str(group.get("name") if group else key),
    }


def _rule_expression(
    rule: Mapping[str, Any],
    rule_set: Optional[Mapping[str, Any]],
    target_name: str,
) -> str:
    suffix = ",no-resolve" if rule.get("no_resolve") else ""
    if rule_set is not None:
        return f"RULE-SET,{rule_set['key']},{target_name}{suffix}"
    return f"{rule.get('type')},{rule.get('value')},{target_name}{suffix}"


def _rule_set_undetermined_reason(behavior: str) -> str:
    if behavior == "ipcidr":
        return "规则集为 ipcidr 类型，需要目标 IP 地址"
    if behavior == "classical":
        return "经典规则集可能依赖 IP、端口等额外信息，无法仅凭域名判断"
    return "该规则集类型无法仅凭域名判断"


def _custom_rule_undetermined_reason(rule_type: str) -> str:
    family = CUSTOM_RULE_TYPES.get(rule_type)
    if family in {"cidr", "asn", "geoip"}:
        return "需要目标 IP 地址"
    if family == "port":
        return "需要端口信息"
    if family == "geosite":
        return "GEOSITE 依赖客户端 GeoSite 数据，暂不支持仅凭域名判断"
    if family in {"text", "regex"}:
        return "需要入站连接或进程等额外信息"
    if family == "uid":
        return "需要进程 UID"
    if family == "network":
        return "需要网络协议类型（TCP/UDP）"
    if family == "dscp":
        return "需要 DSCP 标记"
    return "无法仅凭域名判断"


def build_route_path(
    config: Mapping[str, Any],
    nodes: Sequence[Mapping[str, Any]],
    target: Mapping[str, Any],
) -> Dict[str, Any]:
    """按策略组默认成员顺序推导静态路径。

    select 组取第一个成员（Mihomo 默认选择）；url-test / fallback / load-balance
    由客户端运行时决定，路径在进入这类策略组时终止并标记为 dynamic。
    """

    groups_by_key = {str(group["key"]): group for group in config.get("groups", [])}
    steps: List[Dict[str, Any]] = []

    def append_builtin(name: str, via: str, note: str) -> None:
        steps.append({"kind": "builtin", "name": name.upper(), "via": via, "note": note})

    if target.get("kind") == "builtin":
        append_builtin(str(target.get("name") or ""), "target", "最终出口")
        return {"steps": steps, "terminal": "builtin"}

    key = str(target.get("key") or "")
    via = "target"
    seen = set()
    while True:
        group = groups_by_key.get(key)
        if group is None:
            steps.append(
                {
                    "kind": "unknown",
                    "name": key or "（未知策略组）",
                    "via": via,
                    "note": "策略组不存在",
                }
            )
            return {"steps": steps, "terminal": "missing"}
        if key in seen:
            steps.append(
                {
                    "kind": "group",
                    "key": key,
                    "name": str(group.get("name") or key),
                    "group_type": str(group.get("type") or ""),
                    "via": via,
                    "note": "策略组存在循环引用",
                }
            )
            return {"steps": steps, "terminal": "cycle"}
        seen.add(key)

        group_type = str(group.get("type") or "")
        members = [
            member
            for member in group.get("members", [])
            if isinstance(member, Mapping)
        ]
        auto_nodes = (
            _filtered_nodes(group, nodes) if group.get("include_all") else []
        )
        candidate_count = len(members) + len(auto_nodes)
        if group_type == "select":
            note = (
                "默认取第一个成员（客户端可手动切换）"
                if candidate_count
                else "没有可用成员"
            )
        else:
            note = _GROUP_TYPE_NOTES.get(group_type, "运行时决定最终节点")
        step: Dict[str, Any] = {
            "kind": "group",
            "key": key,
            "name": str(group.get("name") or key),
            "group_type": group_type,
            "via": via,
            "note": note,
        }
        if candidate_count:
            step["candidate_count"] = candidate_count
        steps.append(step)

        if group_type != "select":
            return {
                "steps": steps,
                "terminal": "dynamic" if group_type in _GROUP_TYPE_NOTES else "empty",
            }
        if members:
            first = members[0]
            if first.get("kind") == "group":
                key = str(first.get("key") or "")
                via = "first_member"
                continue
            if first.get("kind") == "builtin":
                append_builtin(
                    str(first.get("name") or ""), "first_member", "最终出口"
                )
                return {"steps": steps, "terminal": "builtin"}
            steps.append(
                {
                    "kind": "unknown",
                    "name": str(first.get("key") or ""),
                    "via": "first_member",
                    "note": "不支持的成员类型",
                }
            )
            return {"steps": steps, "terminal": "empty"}
        if auto_nodes:
            node = auto_nodes[0]
            steps.append(
                {
                    "kind": "node",
                    "name": str(node.get("name") or ""),
                    "via": "default_node",
                    "note": "默认首个节点（客户端可手动切换）",
                }
            )
            return {"steps": steps, "terminal": "node"}
        if group.get("include_all"):
            append_builtin(
                "COMPATIBLE", "empty_fallback", "没有匹配节点时的兜底"
            )
            return {"steps": steps, "terminal": "builtin"}
        return {"steps": steps, "terminal": "empty"}


def _evaluate_enabled_rules(
    *,
    db_path: Path,
    domain: str,
    config: Mapping[str, Any],
    rule_sets: Mapping[int, Mapping[str, Any]],
    groups_by_key: Mapping[str, Mapping[str, Any]],
    futures: Mapping[str, Any],
    proxy_url: Optional[str],
    timeout: float,
    allow_private: bool,
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], int]:
    """按顺序评估启用规则，返回命中项、未判断规则与已检查的域名规则数。"""

    rules = config["rules"]
    undetermined: List[Dict[str, Any]] = []
    matched: Optional[Dict[str, Any]] = None
    checked_domain_rules = 0
    for index, rule in enumerate(rules):
        if not rule.get("enabled", True):
            continue
        target = rule["target"]
        target_name = _target_name(target, groups_by_key) or "?"
        target_public = _target_public(target, groups_by_key)
        rule_number = index + 1

        if rule.get("rule_set_id") is not None:
            rule_set = rule_sets[int(rule["rule_set_id"])]
            expression = _rule_expression(rule, rule_set, target_name)
            behavior = str(rule_set["behavior"] or "")
            if behavior != "domain":
                undetermined.append(
                    {
                        "rule_index": index,
                        "rule_number": rule_number,
                        "expression": expression,
                        "reason": _rule_set_undetermined_reason(behavior),
                    }
                )
                continue
            checked_domain_rules += 1
            future = futures.get(_rule_set_cache_key(rule_set))
            try:
                if future is not None:
                    matcher = future.result()
                else:
                    matcher = load_rule_set_matcher(
                        db_path,
                        rule_set,
                        proxy_url=proxy_url,
                        timeout=timeout,
                        allow_private=allow_private,
                    )
            except DomainTestError as exc:
                raise DomainTestError(
                    f"无法加载第 {rule_number} 条规则引用的规则集「{rule_set['key']}」：{exc.message}",
                    exc.status,
                ) from None
            if matcher.matches(domain):
                matched = {
                    "kind": "rule_set",
                    "rule_index": index,
                    "rule_number": rule_number,
                    "expression": expression,
                    "no_resolve": bool(rule.get("no_resolve")),
                    "rule_set": {
                        "id": int(rule_set["id"]),
                        "key": str(rule_set["key"]),
                        "name": str(rule_set["name"]),
                        "behavior": behavior,
                        "format": str(rule_set["format"]),
                    },
                    "target": target_public,
                }
                break
            continue

        rule_type = str(rule.get("type") or "").upper()
        value = str(rule.get("value") or "")
        expression = _rule_expression(rule, None, target_name)
        if rule_type in DOMAIN_RULE_TYPES:
            try:
                hit = match_domain_rule(rule_type, value, domain)
            except DomainMatchError as exc:
                undetermined.append(
                    {
                        "rule_index": index,
                        "rule_number": rule_number,
                        "expression": expression,
                        "reason": str(exc),
                    }
                )
                continue
            checked_domain_rules += 1
            if hit:
                matched = {
                    "kind": "custom",
                    "rule_index": index,
                    "rule_number": rule_number,
                    "expression": expression,
                    "no_resolve": bool(rule.get("no_resolve")),
                    "type": rule_type,
                    "value": value,
                    "target": target_public,
                }
                break
            continue

        undetermined.append(
            {
                "rule_index": index,
                "rule_number": rule_number,
                "expression": expression,
                "reason": _custom_rule_undetermined_reason(rule_type),
            }
        )

    return matched, undetermined, checked_domain_rules


def test_policy_domain(
    db_path: Path,
    policy_config: Any,
    raw_domain: Any,
    *,
    proxy_url: Optional[str] = None,
    timeout: float = 12.0,
    allow_private: bool = False,
) -> Dict[str, Any]:
    """按当前（可不保存的）策略方案配置模拟一次域名匹配。"""

    try:
        domain = normalize_test_domain(raw_domain)
    except DomainMatchError as exc:
        raise DomainTestError(str(exc), 400) from None

    connection = db.connect(db_path)
    try:
        rule_sets = {
            int(rule_set_id): dict(row)
            for rule_set_id, row in _load_rule_sets(connection).items()
        }
        nodes = _nodes_snapshot(connection)
    finally:
        connection.close()

    try:
        config = normalize_policy_config(policy_config, rule_sets, nodes)
    except PolicyServiceError as exc:
        raise DomainTestError(exc.message, 400) from None

    groups_by_key = {str(group["key"]): group for group in config["groups"]}
    rules = config["rules"]
    enabled_rules = [rule for rule in rules if rule.get("enabled", True)]

    # 首次访问时按需并行预热规则集，后续请求命中内存/磁盘缓存。
    pending_rule_sets: List[Tuple[str, Mapping[str, Any]]] = []
    pending_keys = set()
    for rule in rules:
        if not rule.get("enabled", True) or rule.get("rule_set_id") is None:
            continue
        candidate = rule_sets[int(rule["rule_set_id"])]
        if str(candidate["behavior"] or "") != "domain":
            continue
        cache_key = _rule_set_cache_key(candidate)
        if cache_key in pending_keys:
            continue
        pending_keys.add(cache_key)
        pending_rule_sets.append((cache_key, candidate))

    executor: Optional[ThreadPoolExecutor] = None
    futures = {}
    if pending_rule_sets:
        executor = ThreadPoolExecutor(
            max_workers=min(8, len(pending_rule_sets)),
            thread_name_prefix="domain-test",
        )
        for cache_key, candidate in pending_rule_sets:
            futures[cache_key] = executor.submit(
                load_rule_set_matcher,
                db_path,
                candidate,
                proxy_url=proxy_url,
                timeout=timeout,
                allow_private=allow_private,
            )

    try:
        matched, undetermined, checked_domain_rules = _evaluate_enabled_rules(
            db_path=db_path,
            domain=domain,
            config=config,
            rule_sets=rule_sets,
            groups_by_key=groups_by_key,
            futures=futures,
            proxy_url=proxy_url,
            timeout=timeout,
            allow_private=allow_private,
        )
    finally:
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)

    if matched is None:
        match_target = config.get("match_target") or {}
        match_name = _target_name(match_target, groups_by_key) or "?"
        matched = {
            "kind": "match",
            "rule_index": None,
            "rule_number": None,
            "expression": f"MATCH,{match_name}",
            "no_resolve": False,
            "target": _target_public(match_target, groups_by_key),
        }

    route = build_route_path(config, nodes, matched["target"])
    return {
        "domain": domain,
        "matched": matched,
        "route": route,
        "undetermined": undetermined,
        "stats": {
            "total_rules": len(rules),
            "enabled_rules": len(enabled_rules),
            "disabled_rules": len(rules) - len(enabled_rules),
            "checked_domain_rules": checked_domain_rules,
            "undetermined_rules": len(undetermined),
        },
    }
