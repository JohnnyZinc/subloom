"""订阅节点的过滤、重命名和地区识别。"""

from __future__ import annotations

import hashlib
import json
import ipaddress
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


DEFAULT_RENAME_TEMPLATE = "{airport} · {flag}{region}"
ALLOWED_PLACEHOLDERS = {
    "airport",
    "name",
    "protocol",
    "flag",
    "region",
    "region_en",
    "region_code",
}

_PLACEHOLDER_RE = re.compile(r"\{([^{}]*)\}")

# 仅根据节点名称识别信息/推广条目，不根据 server 或端口猜测，
# 避免误删用户自建的本地节点。
_PROMO_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"剩余\s*流量",
        r"距离下次重置",
        r"下次重置",
        r"重置(?:剩余|还有|时间|日期)",
        r"套餐到期",
        r"到期(?:时间|日期|提醒)?[:：]?",
        r"过期(?:时间|日期)?[:：]?",
        r"有效期(?:限|至|到)?[:：]?",
        r"(?:官方)?官网|官方网站|官方网址|最新网址|最新地址|发布页|防失联",
        r"客服|工单|售后|续费|充值|购买|邀请|推广|广告|福利|公告|群组|频道",
        r"流量\s*[:：]",
        r"^\s*(?:traffic|remaining|expire|expires|expiry|expiration|reset|website|official|inquiry|subscription|plan)\b",
        r"\b(?:traffic|expire\s*date|expires?\s*on|next\s*reset|remaining\s*traffic|official\s*website)\b",
    )
]

REGION_METADATA = {
    "香港": {"flag": "🇭🇰", "en": "Hongkong", "code": "HK"},
    "台湾": {"flag": "🇹🇼", "en": "Taiwan", "code": "TW"},
    "日本": {"flag": "🇯🇵", "en": "Japan", "code": "JP"},
    "韩国": {"flag": "🇰🇷", "en": "South Korea", "code": "KR"},
    "新加坡": {"flag": "🇸🇬", "en": "Singapore", "code": "SG"},
    "美国": {"flag": "🇺🇸", "en": "United States", "code": "US"},
    "英国": {"flag": "🇬🇧", "en": "United Kingdom", "code": "UK"},
    "法国": {"flag": "🇫🇷", "en": "France", "code": "FR"},
    "德国": {"flag": "🇩🇪", "en": "Germany", "code": "DE"},
    "荷兰": {"flag": "🇳🇱", "en": "Netherlands", "code": "NL"},
    "加拿大": {"flag": "🇨🇦", "en": "Canada", "code": "CA"},
    "澳大利亚": {"flag": "🇦🇺", "en": "Australia", "code": "AU"},
    "俄罗斯": {"flag": "🇷🇺", "en": "Russia", "code": "RU"},
    "土耳其": {"flag": "🇹🇷", "en": "Turkey", "code": "TR"},
    "印度": {"flag": "🇮🇳", "en": "India", "code": "IN"},
    "印度尼西亚": {"flag": "🇮🇩", "en": "Indonesia", "code": "ID"},
    "马来西亚": {"flag": "🇲🇾", "en": "Malaysia", "code": "MY"},
    "泰国": {"flag": "🇹🇭", "en": "Thailand", "code": "TH"},
    "越南": {"flag": "🇻🇳", "en": "Vietnam", "code": "VN"},
    "菲律宾": {"flag": "🇵🇭", "en": "Philippines", "code": "PH"},
    "哈萨克斯坦": {"flag": "🇰🇿", "en": "Kazakhstan", "code": "KZ"},
    "巴西": {"flag": "🇧🇷", "en": "Brazil", "code": "BR"},
    "意大利": {"flag": "🇮🇹", "en": "Italy", "code": "IT"},
    "瑞士": {"flag": "🇨🇭", "en": "Switzerland", "code": "CH"},
    "乌克兰": {"flag": "🇺🇦", "en": "Ukraine", "code": "UA"},
    "阿联酋": {"flag": "🇦🇪", "en": "United Arab Emirates", "code": "AE"},
    "其他": {"flag": "🏳️", "en": "Other", "code": "OT"},
}

_FLAGS = {region: info["flag"] for region, info in REGION_METADATA.items()}

# (地区, 中文/英文名称子串, 短英文代码)
_REGION_RULES: List[Tuple[str, Tuple[str, ...], Tuple[str, ...]]] = [
    ("香港", ("香港", "hongkong", "hong kong"), ("hk",)),
    ("台湾", ("台湾", "台灣", "taiwan", "台北", "高雄"), ("tw",)),
    ("日本", ("日本", "japan", "东京", "東京", "大阪", "名古屋"), ("jp",)),
    ("韩国", ("韩国", "韓國", "korea", "首尔", "首爾"), ("kr",)),
    ("新加坡", ("新加坡", "狮城", "獅城", "singapore"), ("sg",)),
    ("美国", ("美国", "美國", "united states", "america", "洛杉矶", "洛杉磯", "圣何塞", "聖何塞", "纽约", "西雅图"), ("us", "usa")),
    ("英国", ("英国", "英國", "united kingdom", "kingdom", "伦敦", "倫敦"), ("uk", "gb")),
    ("法国", ("法国", "法國", "france", "巴黎"), ("fr",)),
    ("德国", ("德国", "德國", "germany", "法兰克福"), ("de",)),
    ("荷兰", ("荷兰", "荷蘭", "netherlands", "阿姆斯特丹"), ("nl",)),
    ("加拿大", ("加拿大", "canada", "多伦多", "温哥华"), ("ca",)),
    ("澳大利亚", ("澳大利亚", "澳洲", "australia", "悉尼"), ("au",)),
    ("俄罗斯", ("俄罗斯", "俄羅斯", "russia", "莫斯科"), ("ru",)),
    ("土耳其", ("土耳其", "turkey", "türkiye", "伊斯坦布尔"), ("tr",)),
    ("印度尼西亚", ("印度尼西亚", "印尼", "indonesia", "雅加达"), ("id",)),
    ("印度", ("印度", "india", "孟买"), ("in",)),
    ("马来西亚", ("马来西亚", "馬來西亞", "malaysia", "吉隆坡"), ("my",)),
    ("泰国", ("泰国", "泰國", "thailand", "曼谷"), ("th",)),
    ("越南", ("越南", "vietnam", "胡志明"), ("vn",)),
    ("菲律宾", ("菲律宾", "菲律賓", "philippines", "马尼拉"), ("ph",)),
    ("哈萨克斯坦", ("哈萨克斯坦", "哈薩克", "kazakhstan"), ("kz",)),
    ("巴西", ("巴西", "brazil"), ("br",)),
    ("意大利", ("意大利", "italy", "米兰"), ("it",)),
    ("瑞士", ("瑞士", "switzerland", "苏黎世"), ("ch",)),
    ("乌克兰", ("乌克兰", "烏克蘭", "ukraine"), ("ua",)),
    ("阿联酋", ("阿联酋", "uae", "emirates", "迪拜"), ("ae",)),
]


def is_promo_name(name: Any) -> bool:
    """返回节点名是否像订阅内的信息/推广条目。"""

    text = str(name or "").strip()
    if not text:
        return False
    return any(pattern.search(text) for pattern in _PROMO_PATTERNS)


def detect_region(name: Any) -> str:
    """从节点名中识别常见地区；无法识别时返回“其他”。"""

    text = str(name or "").casefold()
    if not text:
        return "其他"
    for region, words, codes in _REGION_RULES:
        if _FLAGS.get(region) and _FLAGS[region] in text:
            return region
        if any(word in text for word in words):
            return region
        for code in codes:
            if re.search(rf"(?<![a-z]){re.escape(code)}(?![a-z])", text):
                return region
    return "其他"


def validate_rename_template(template: Any) -> Optional[str]:
    """校验重命名模板，返回错误消息；合法时返回 None。"""

    if not isinstance(template, str):
        return "重命名模板必须是字符串"
    if not template.strip():
        return "重命名模板不能为空"
    if len(template) > 120:
        return "重命名模板不能超过 120 个字符"

    tokens = _PLACEHOLDER_RE.findall(template)
    unknown = sorted(set(tokens) - ALLOWED_PLACEHOLDERS)
    if unknown:
        allowed = "、".join(f"{{{name}}}" for name in sorted(ALLOWED_PLACEHOLDERS))
        return f"不支持的重命名占位符：{', '.join(unknown)}；可用占位符：{allowed}"
    without_tokens = _PLACEHOLDER_RE.sub("", template)
    if "{" in without_tokens or "}" in without_tokens:
        return "重命名模板包含不配对的花括号"
    return None


def render_node_name(
    template: str,
    *,
    airport: str,
    name: str,
    protocol: str,
    region: str,
) -> str:
    info = REGION_METADATA.get(region, REGION_METADATA["其他"])
    values = {
        "airport": airport,
        "name": name,
        "protocol": protocol,
        "flag": info["flag"],
        "region": region if region in REGION_METADATA else "其他",
        "region_en": info["en"],
        "region_code": info["code"],
    }
    rendered = _PLACEHOLDER_RE.sub(lambda match: values[match.group(1)], template)
    return rendered.strip() or name


@dataclass
class NodeProcessingPlan:
    structurally_invalid: set
    fake_promo: set
    promo_duplicate: set
    redundant_real: set
    real_duplicate_group_count: int


@dataclass
class ProcessedNodes:
    nodes: List[Dict[str, Any]]
    source_count: int
    removed_invalid_count: int
    removed_duplicate_count: int
    real_duplicate_group_count: int
    renamed_count: int


def _is_loopback_or_unspecified(server: str) -> bool:
    host = server.strip()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    host = host.split("%", 1)[0].lower().rstrip(".")
    if host in ("localhost", "localhost.localdomain") or host.endswith(
        ".localhost"
    ):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified


def _is_ascii(value: Any) -> bool:
    if value is None:
        return True
    try:
        str(value).encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def _valid_port(value: Any) -> Optional[int]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        port = value
    elif isinstance(value, str) and value.strip().isdigit():
        port = int(value.strip())
    else:
        return None
    return port if 1 <= port <= 65535 else None


def _transport_hosts(proxy: Mapping[str, Any]) -> List[str]:
    network = str(proxy.get("network") or "").strip()
    if not network:
        return []
    opts = proxy.get(f"{network}-opts")
    if not isinstance(opts, Mapping):
        return []
    headers = opts.get("headers")
    if not isinstance(headers, Mapping):
        return []
    hosts: List[str] = []
    for key, value in headers.items():
        if str(key).lower() != "host":
            continue
        if isinstance(value, (list, tuple)):
            hosts.extend(str(item) for item in value if item is not None)
        elif value is not None:
            hosts.append(str(value))
    return hosts


def structural_invalid_reason(proxy: Mapping[str, Any]) -> Optional[str]:
    """类似 SubStore Useless Filter 的节点层检查，另补本机/未指定地址判断。"""

    if not str(proxy.get("type") or "").strip():
        return "缺少代理协议"
    server = str(proxy.get("server") or "").strip()
    if not server:
        return "缺少服务器地址"
    if _is_loopback_or_unspecified(server):
        return "服务器指向本机或未指定地址"
    if _valid_port(proxy.get("port")) is None:
        return "端口缺失或超出 1-65535"
    if proxy.get("cipher") is not None and not _is_ascii(proxy.get("cipher")):
        return "cipher 含非 ASCII 字符"
    if proxy.get("password") is not None and not _is_ascii(proxy.get("password")):
        return "password 含非 ASCII 字符"
    if any(not _is_ascii(host) for host in _transport_hosts(proxy)):
        return "传输层 Host 头含非 ASCII 字符"
    return None


def connection_fingerprint(proxy: Mapping[str, Any]) -> str:
    """节点连接指纹：排除展示名，只比较连接/认证/传输参数。"""

    payload = {
        key: value
        for key, value in proxy.items()
        if key not in ("name", "icon")
    }
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def stable_node_key(
    subscription_id: int, original_name: str, proxy: Mapping[str, Any]
) -> str:
    """跨同步稳定的节点引用键：订阅 + 原名 + 连接指纹。"""

    payload = (
        f"{subscription_id}\x00{original_name}\x00{connection_fingerprint(proxy)}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def plan_node_processing(proxies: Sequence[Mapping[str, Any]]) -> NodeProcessingPlan:
    """为每个节点计算：结构性非法、假推广、推广重复、真实重复组。"""

    inspected = []
    for index, proxy in enumerate(proxies):
        if not isinstance(proxy, Mapping):
            continue
        promo = is_promo_name(proxy.get("name"))
        fingerprint = connection_fingerprint(proxy)
        invalid = structural_invalid_reason(proxy)
        inspected.append((index, promo, fingerprint, invalid))

    valid_real_fingerprints = {
        fingerprint
        for _, promo, fingerprint, invalid in inspected
        if not promo and invalid is None
    }
    fingerprint_counts = Counter(fingerprint for _, _, fingerprint, _ in inspected)
    real_fingerprint_counts = Counter(
        fingerprint
        for _, promo, fingerprint, invalid in inspected
        if not promo and invalid is None
    )

    structurally_invalid = set()
    fake_promo = set()
    promo_duplicate = set()
    for index, promo, fingerprint, invalid in inspected:
        if invalid is not None:
            structurally_invalid.add(index)
        if not promo:
            continue
        if fingerprint in valid_real_fingerprints:
            # 复制自真实节点，留给“节点去重”处理。
            promo_duplicate.add(index)
        else:
            # 单独的推广信息，或只有推广条目互相重复，没有真实节点支撑。
            fake_promo.add(index)
            if fingerprint_counts[fingerprint] >= 2:
                promo_duplicate.add(index)

    redundant_real = set()
    kept_real_fingerprints = set()
    for index, promo, fingerprint, invalid in inspected:
        if promo or invalid is not None:
            continue
        if fingerprint in kept_real_fingerprints:
            redundant_real.add(index)
        else:
            kept_real_fingerprints.add(fingerprint)

    return NodeProcessingPlan(
        structurally_invalid=structurally_invalid,
        fake_promo=fake_promo,
        promo_duplicate=promo_duplicate,
        redundant_real=redundant_real,
        real_duplicate_group_count=sum(
            1 for count in real_fingerprint_counts.values() if count > 1
        ),
    )


def _auto_number_names(bases: Sequence[str]) -> List[str]:
    """同名结果自动追加 01、02…；不重名的保持模板原样。"""

    counts = Counter(bases)
    positions = Counter()
    used = set()
    resolved: List[str] = []
    for base in bases:
        total = counts[base]
        if total > 1:
            positions[base] += 1
            width = max(2, len(str(total)))
            candidate = f"{base} {positions[base]:0{width}d}"
        else:
            candidate = base
        if candidate in used:
            # 极少数情况下，自动编号会与另一条模板结果撞名；继续做兜底。
            suffix = 2
            while f"{candidate} ({suffix})" in used:
                suffix += 1
            candidate = f"{candidate} ({suffix})"
        used.add(candidate)
        resolved.append(candidate)
    return resolved


def process_proxies(
    proxies: Sequence[Mapping[str, Any]],
    *,
    airport: str,
    filter_invalid: bool = True,
    dedupe_enabled: bool = False,
    rename_enabled: bool = True,
    rename_template: str = DEFAULT_RENAME_TEMPLATE,
) -> ProcessedNodes:
    """按订阅设置处理原始节点，返回可入库的节点元数据和原始 JSON。"""

    if rename_enabled:
        error = validate_rename_template(rename_template)
        if error:
            raise ValueError(error)

    kept: List[Dict[str, Any]] = []
    removed_invalid = 0
    removed_duplicate = 0
    plan = plan_node_processing(proxies)

    for source_index, proxy in enumerate(proxies):
        if not isinstance(proxy, Mapping):
            continue
        if filter_invalid and (
            source_index in plan.structurally_invalid
            or source_index in plan.fake_promo
        ):
            removed_invalid += 1
            continue
        if dedupe_enabled and (
            source_index in plan.promo_duplicate
            or source_index in plan.redundant_real
        ):
            removed_duplicate += 1
            continue
        original_name = str(proxy.get("name") or "").strip()
        original_display = original_name or f"未命名节点 {len(kept) + 1}"
        protocol = str(proxy.get("type") or "unknown").strip().lower() or "unknown"

        port_value = proxy.get("port")
        try:
            port = int(port_value) if port_value is not None else None
        except (TypeError, ValueError):
            port = None

        kept.append(
            {
                "original_name": original_display,
                "protocol": protocol,
                "server": str(proxy.get("server") or "").strip(),
                "port": port,
                "region": detect_region(original_display),
                "udp": bool(proxy.get("udp", False)),
                "raw_json": json.dumps(
                    dict(proxy), ensure_ascii=False, separators=(",", ":")
                ),
            }
        )

    if rename_enabled:
        bases = [
            render_node_name(
                rename_template,
                airport=airport,
                name=item["original_name"],
                protocol=item["protocol"],
                region=item["region"],
            )
            for item in kept
        ]
        resolved_names = _auto_number_names(bases)
    else:
        resolved_names = [item["original_name"] for item in kept]

    processed = [
        {
            **item,
            "name": name,
            "sort_index": sort_index,
        }
        for sort_index, (item, name) in enumerate(zip(kept, resolved_names), 1)
    ]
    renamed = sum(
        1 for item in processed if item["name"] != item["original_name"]
    )

    return ProcessedNodes(
        nodes=processed,
        source_count=len(proxies),
        removed_invalid_count=removed_invalid,
        removed_duplicate_count=removed_duplicate,
        real_duplicate_group_count=plan.real_duplicate_group_count,
        renamed_count=renamed,
    )


def region_summary(processsed: Iterable[Mapping[str, Any]]) -> List[Tuple[str, int]]:
    counts = Counter(str(item.get("region") or "其他") for item in processsed)
    return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
