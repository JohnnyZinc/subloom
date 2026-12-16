"""可复用的 Mihomo 基础配置条目（运行参数、DNS、Tun）。"""

from __future__ import annotations

import copy
import ipaddress
import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from . import db


class BaseConfigError(RuntimeError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


DEFAULT_BASE_CONFIG: Dict[str, Any] = {
    "general": {
        "mixed_port": 7890,
        "port": 0,
        "socks_port": 0,
        "redir_port": 0,
        "tproxy_port": 0,
        "allow_lan": False,
        "bind_address": "",
        "authentication": [],
        "skip_auth_prefixes": [],
        "lan_allowed_ips": [],
        "lan_disallowed_ips": [],
        "mode": "rule",
        "log_level": "info",
        "ipv6": False,
        "unified_delay": True,
        "tcp_concurrent": True,
        "store_selected": True,
        "store_fake_ip": True,
        "interface_name": "",
        "routing_mark": 0,
        "find_process_mode": "strict",
        "keep_alive_idle": 0,
        "keep_alive_interval": 0,
        "disable_keep_alive": False,
        "inbound_tfo": False,
        "inbound_mptcp": False,
        "geo_auto_update": False,
        "geo_update_interval": 24,
        "geodata_mode": False,
        "geodata_loader": "memconservative",
        "geosite_matcher": "",
        "global_ua": "",
        "etag_support": True,
        "geox_url": {
            "geoip": "",
            "geosite": "",
            "mmdb": "",
            "asn": "",
        },
    },
    "dns": {
        "enable": True,
        "prefer_h3": False,
        "ipv6": False,
        "ipv6_timeout": 100,
        "use_hosts": True,
        "use_system_hosts": True,
        "respect_rules": False,
        "enhanced_mode": "fake-ip",
        "fake_ip_range": "198.18.0.1/16",
        "fake_ip_range6": "",
        "fake_ip_filter": [],
        "fake_ip_filter_mode": "blacklist",
        "fake_ip_disable_mapping": False,
        "fake_ip_ttl": 1,
        "default_nameserver": ["223.5.5.5", "119.29.29.29"],
        "nameserver": [
            "https://dns.alidns.com/dns-query",
            "https://doh.pub/dns-query",
        ],
        "fallback": [],
        "fallback_filter": {
            "geoip": True,
            "geoip_code": "CN",
            "ipcidr": [],
            "domain": [],
            "geosite": [],
        },
        "fallback_lazy_query": False,
        "listen": "",
        "listen_routing_mark": 0,
        "cache_algorithm": "",
        "cache_max_size": 0,
        "proxy_server_nameserver": [
            "https://dns.alidns.com/dns-query",
            "https://doh.pub/dns-query",
        ],
        "direct_nameserver": [],
        "direct_nameserver_follow_policy": False,
        "nameserver_policy": {},
        "proxy_server_nameserver_policy": {},
    },
    "tun": {
        "enable": False,
        "stack": "system",
        "device": "",
        "dns_mode": "",
        "dns_hijack": ["any:53"],
        "auto_route": True,
        "auto_detect_interface": True,
        "strict_route": False,
        "mtu": 9000,
        "gso": False,
        "gso_max_size": 0,
        "inet6_address": [],
        "auto_redirect": False,
        "auto_redirect_input_mark": 0,
        "auto_redirect_output_mark": 0,
        "auto_redirect_iproute2_fallback_rule_index": 0,
        "iproute2_table_index": 0,
        "iproute2_rule_index": 0,
        "loopback_address": [],
        "route_address": [],
        "route_exclude_address": [],
        "route_address_set": [],
        "route_exclude_address_set": [],
        "include_interface": [],
        "exclude_interface": [],
        "include_uid": [],
        "include_uid_range": [],
        "exclude_uid": [],
        "exclude_uid_range": [],
        "exclude_src_port": [],
        "exclude_src_port_range": [],
        "exclude_dst_port": [],
        "exclude_dst_port_range": [],
        "include_android_user": [],
        "include_package": [],
        "exclude_package": [],
        "include_mac_address": [],
        "exclude_mac_address": [],
        "endpoint_independent_nat": False,
        "udp_timeout": 0,
        "icmp_timeout": 0,
        "disable_icmp_forwarding": False,
        "congestion_controller": "",
        "file_descriptor": 0,
        "inet4_route_address": [],
        "inet6_route_address": [],
        "inet4_route_exclude_address": [],
        "inet6_route_exclude_address": [],
        "recvmsgx": False,
        "sendmsgx": False,
        "processors_per_channel": 0,
    },
    "sniffer": {
        "enable": False,
        "force_dns_mapping": True,
        "parse_pure_ip": True,
        "override_destination": True,
        "sniff_http": True,
        "http_ports": ["80", "8080-8880"],
        "http_override_destination": "",
        "sniff_tls": True,
        "tls_ports": ["443", "8443"],
        "tls_override_destination": "",
        "sniff_quic": True,
        "quic_ports": ["443", "8443"],
        "quic_override_destination": "",
        "skip_domain": [],
        "force_domain": [],
        "skip_src_address": [],
        "skip_dst_address": [],
        "sniffing": [],
        "port_whitelist": [],
    },
    "controller": {
        "external_controller": "",
        "secret": "",
        "external_controller_tls": "",
        "external_controller_unix": "",
        "external_controller_pipe": "",
        "external_controller_routing_mark": 0,
        "external_controller_cors": {
            "allow_origins": ["*"],
            "allow_private_network": True,
        },
        "external_ui": "",
        "external_ui_url": "",
        "external_ui_name": "",
        "external_doh_server": "",
    },
    "hosts": {},
    "ntp": {
        "enable": False,
        "server": "time.apple.com",
        "port": 123,
        "interval": 30,
        "dialer_proxy": "",
        "write_to_system": False,
    },
    "experimental": {
        "fingerprints": [],
        "quic_go_disable_gso": False,
        "quic_go_disable_ecn": True,
        "dialer_ip4p_convert": False,
    },
    "tls": {
        "certificate": "",
        "private_key": "",
        "client_auth_type": "",
        "client_auth_cert": "",
        "ech_key": "",
        "custom_trust_cert": [],
    },
    "iptables": {
        "enable": False,
        "inbound_interface": "lo",
        "bypass": [],
        "dns_redirect": True,
    },
    "advanced": {
        "ss_config": "",
        "vmess_config": "",
        "tuic_server": {},
        "listeners": [],
        "tunnels": [],
        "sub_rules": {},
        "clash_for_android": {
            "append_system_dns": False,
            "ui_subtitle_pattern": "",
        },
        "global_client_fingerprint": "",
    },
}


def default_config() -> Dict[str, Any]:
    return copy.deepcopy(DEFAULT_BASE_CONFIG)


def _as_text(
    value: Any,
    label: str,
    *,
    default: Optional[str] = None,
    required: bool = False,
    max_length: int = 500,
) -> str:
    if value is None:
        value = default
    if value is None:
        if required:
            raise BaseConfigError(f"{label}不能为空")
        return ""
    if not isinstance(value, str):
        raise BaseConfigError(f"{label}必须是字符串")
    value = value.strip()
    if not value and required:
        raise BaseConfigError(f"{label}不能为空")
    if len(value) > max_length:
        raise BaseConfigError(f"{label}不能超过 {max_length} 个字符")
    if any(character in value for character in ("\n", "\r", "\x00")):
        raise BaseConfigError(f"{label}不能包含换行或控制字符")
    return value


def _as_bool(value: Any, label: str, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise BaseConfigError(f"{label}必须是布尔值")


def _as_int(value: Any, label: str, default: int, minimum: int, maximum: int) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise BaseConfigError(f"{label}必须是整数")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise BaseConfigError(f"{label}必须是整数") from None
    if number < minimum or number > maximum:
        raise BaseConfigError(f"{label}必须在 {minimum}–{maximum} 之间")
    return number


def _choice(value: Any, label: str, choices: set, default: str) -> str:
    result = _as_text(value, label, default=default)
    if result not in choices:
        raise BaseConfigError(f"{label}必须是 {', '.join(sorted(choices))} 之一")
    return result


def _string_list(
    value: Any,
    label: str,
    *,
    default: Optional[List[str]] = None,
    max_items: int = 200,
) -> List[str]:
    if value is None:
        value = default or []
    if not isinstance(value, list):
        raise BaseConfigError(f"{label}必须是字符串数组")
    result: List[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise BaseConfigError(f"{label}必须是字符串数组")
        item = raw.strip()
        if not item:
            continue
        if "\n" in item or "\r" in item or "\x00" in item:
            raise BaseConfigError(f"{label}不能包含换行或控制字符")
        if len(item) > 500:
            raise BaseConfigError(f"{label}的单项不能超过 500 个字符")
        result.append(item)
    if len(result) > max_items:
        raise BaseConfigError(f"{label}最多保留 {max_items} 项")
    return result


def _validate_default_nameservers(value: Any) -> List[str]:
    servers = _string_list(
        value, "默认 DNS", default=DEFAULT_BASE_CONFIG["dns"]["default_nameserver"]
    )
    for server in servers:
        try:
            ipaddress.ip_address(server)
        except ValueError:
            raise BaseConfigError(
                "默认 DNS 只能填写纯 IP 地址（用于解析 DoH/DoT 服务器域名）"
            ) from None
    return servers


def _normalize_policy_map(value: Any, label: str) -> Dict[str, List[str]]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise BaseConfigError(f"{label}必须是对象")
    result: Dict[str, List[str]] = {}
    for raw_key, raw_servers in value.items():
        key = _as_text(str(raw_key), f"{label}的域名", required=True, max_length=300)
        if any(character.isspace() for character in key):
            raise BaseConfigError(f"{label}的域名不能包含空白")
        if isinstance(raw_servers, str):
            raw_servers = [raw_servers]
        servers = _string_list(raw_servers, f"{label}（{key}）", max_items=50)
        if not servers:
            raise BaseConfigError(f"{label}（{key}）至少需要一个 DNS 服务器")
        result[key] = servers
    return result


def _port_range_list(value: Any, label: str, default: List[str]) -> List[str]:
    tokens = _string_list(value, label, default=default, max_items=50)
    for token in tokens:
        for part in re.split(r"[,/]", token):
            match = re.fullmatch(r"(\d+)(?:-(\d+))?", part.strip())
            if not match:
                raise BaseConfigError(
                    f"{label}必须是端口或端口范围，多个用逗号分隔"
                )
            start = int(match.group(1))
            end = int(match.group(2) or start)
            if not 1 <= start <= 65535 or not 1 <= end <= 65535 or start > end:
                raise BaseConfigError(f"{label}的端口范围无效")
    return tokens


def _block_text(
    value: Any,
    label: str,
    *,
    default: str = "",
    max_length: int = 20000,
) -> str:
    if value is None:
        value = default
    if not isinstance(value, str):
        raise BaseConfigError(f"{label}必须是字符串")
    value = value.strip()
    if "\x00" in value:
        raise BaseConfigError(f"{label}不能包含控制字符")
    if len(value) > max_length:
        raise BaseConfigError(f"{label}不能超过 {max_length} 个字符")
    return value


def _http_url(value: Any, label: str, default: str = "") -> str:
    text = _as_text(value, label, default=default, max_length=2000)
    if text and not text.startswith(("http://", "https://")):
        raise BaseConfigError(f"{label}必须以 http:// 或 https:// 开头")
    return text


def _cidr_list(
    value: Any,
    label: str,
    *,
    default: Optional[List[str]] = None,
    max_items: int = 500,
    version: Optional[int] = None,
) -> List[str]:
    if value is None:
        value = default or []
    if not isinstance(value, list):
        raise BaseConfigError(f"{label}必须是 CIDR 字符串数组")
    result: List[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise BaseConfigError(f"{label}必须是 CIDR 字符串数组")
        text = raw.strip()
        if not text:
            continue
        try:
            network = ipaddress.ip_network(text, strict=False)
        except ValueError:
            raise BaseConfigError(f"{label}包含无效的 CIDR：{text}") from None
        if version is not None and network.version != version:
            family = "IPv4" if version == 4 else "IPv6"
            raise BaseConfigError(f"{label}只能填写 {family} CIDR：{text}")
        # 带前缀长度的 CIDR 保留原始地址写法（Tun inet6-address 等字段需要主机位）；
        # 仅有单个 IP 时补全为 /32 或 /128，保证 netip.Prefix 能解析。
        result.append(text if "/" in text else str(network))
    if len(result) > max_items:
        raise BaseConfigError(f"{label}最多保留 {max_items} 项")
    return result


def _ip_list(
    value: Any,
    label: str,
    *,
    default: Optional[List[str]] = None,
    max_items: int = 200,
    version: Optional[int] = None,
) -> List[str]:
    if value is None:
        value = default or []
    if not isinstance(value, list):
        raise BaseConfigError(f"{label}必须是 IP 地址字符串数组")
    result: List[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise BaseConfigError(f"{label}必须是 IP 地址字符串数组")
        text = raw.strip()
        if not text:
            continue
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            raise BaseConfigError(f"{label}包含无效的 IP 地址：{text}") from None
        if version is not None and address.version != version:
            family = "IPv4" if version == 4 else "IPv6"
            raise BaseConfigError(f"{label}只能填写 {family} 地址：{text}")
        result.append(str(address))
    if len(result) > max_items:
        raise BaseConfigError(f"{label}最多保留 {max_items} 项")
    return result


def _int_list(
    value: Any,
    label: str,
    *,
    default: Optional[List[int]] = None,
    minimum: int = 0,
    maximum: int = 4294967295,
    max_items: int = 200,
) -> List[int]:
    if value is None:
        value = default or []
    if not isinstance(value, list):
        raise BaseConfigError(f"{label}必须是整数数组")
    result: List[int] = []
    for raw in value:
        if isinstance(raw, bool):
            raise BaseConfigError(f"{label}必须是整数数组")
        if isinstance(raw, float) and not raw.is_integer():
            raise BaseConfigError(f"{label}必须是整数数组")
        try:
            number = int(raw)
        except (TypeError, ValueError):
            raise BaseConfigError(f"{label}必须是整数数组") from None
        if number < minimum or number > maximum:
            raise BaseConfigError(f"{label}必须在 {minimum}–{maximum} 之间")
        result.append(number)
    if len(result) > max_items:
        raise BaseConfigError(f"{label}最多保留 {max_items} 项")
    return result


def _range_list(
    value: Any,
    label: str,
    *,
    default: Optional[List[str]] = None,
    maximum: int = 4294967295,
    max_items: int = 200,
) -> List[str]:
    """校验形如 1000:2000 或 1000-2000 的范围字符串，保留用户输入写法。"""
    tokens = _string_list(value, label, default=default or [], max_items=max_items)
    for token in tokens:
        match = re.fullmatch(r"(\d+)\s*[:\-]\s*(\d+)", token)
        if not match:
            raise BaseConfigError(f"{label}必须是 start:end 形式的范围")
        start = int(match.group(1))
        end = int(match.group(2))
        if start > end or end > maximum:
            raise BaseConfigError(f"{label}的范围无效：{token}")
    return tokens


def _mac_list(
    value: Any,
    label: str,
    *,
    default: Optional[List[str]] = None,
    max_items: int = 200,
) -> List[str]:
    tokens = _string_list(value, label, default=default or [], max_items=max_items)
    for token in tokens:
        if not re.fullmatch(r"(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}", token):
            raise BaseConfigError(f"{label}包含无效的 MAC 地址：{token}")
    return tokens


def _tri_state(value: Any, label: str) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value in ("true", "false"):
        return value
    raise BaseConfigError(f"{label}只能留空、true 或 false（留空继承全局设置）")


def _plain_json_value(value: Any, label: str, depth: int = 0) -> Any:
    """Ensure an advanced YAML-backed section only contains JSON-safe values."""
    if depth > 20:
        raise BaseConfigError(f"{label}嵌套层级过深")
    if value is None or isinstance(value, (str, bool, int)):
        if isinstance(value, str) and "\x00" in value:
            raise BaseConfigError(f"{label}不能包含控制字符")
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise BaseConfigError(f"{label}不能包含非有限数字")
        return value
    if isinstance(value, list):
        if len(value) > 1000:
            raise BaseConfigError(f"{label}的条目过多")
        return [_plain_json_value(item, label, depth + 1) for item in value]
    if isinstance(value, Mapping):
        if len(value) > 1000:
            raise BaseConfigError(f"{label}的条目过多")
        result: Dict[str, Any] = {}
        for raw_key, item in value.items():
            if not isinstance(raw_key, str):
                raise BaseConfigError(f"{label}的键必须是字符串")
            if len(raw_key) > 500 or "\x00" in raw_key:
                raise BaseConfigError(f"{label}包含无效的键")
            result[raw_key] = _plain_json_value(item, label, depth + 1)
        return result
    raise BaseConfigError(f"{label}只能填写 YAML/JSON 支持的字符串、数字、布尔、数组或对象")


def _json_section(
    value: Any,
    label: str,
    expected: type,
    default: Any,
) -> Any:
    if value is None:
        return copy.deepcopy(default)
    if not isinstance(value, expected):
        kind = "对象" if expected is dict else "数组"
        raise BaseConfigError(f"{label}必须是 YAML/JSON {kind}")
    cleaned = _plain_json_value(value, label)
    try:
        encoded = json.dumps(cleaned, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        raise BaseConfigError(f"{label}只能包含 JSON 支持的值") from None
    if len(encoded) > 200000:
        raise BaseConfigError(f"{label}内容过长")
    return cleaned


def _prune_empty_values(value: Any) -> Any:
    """把空字符串、空数组、空对象视为未填写，不让空值覆盖内核默认值。

    布尔值 false 和数字 0 不是空值；它们是否输出仍由各字段的语义决定。
    高级 YAML 配置内部的用户自定义结构保持原样。
    """
    if not isinstance(value, Mapping):
        return value
    result: Dict[str, Any] = {}
    for key, item in value.items():
        if isinstance(item, Mapping):
            cleaned = _prune_empty_values(item)
            if cleaned:
                result[key] = cleaned
        elif isinstance(item, list):
            if item:
                result[key] = item
        elif isinstance(item, str):
            if item:
                result[key] = item
        elif item is None:
            continue
        else:
            result[key] = item
    return result


def _normalize_fallback_filter(value: Any) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["dns"]["fallback_filter"]
    raw = {} if value is None else value
    if not isinstance(raw, Mapping):
        raise BaseConfigError("fallback-filter 必须是对象")
    return {
        "geoip": _as_bool(raw.get("geoip"), "fallback-filter.geoip", default["geoip"]),
        "geoip_code": _as_text(
            raw.get("geoip_code"),
            "fallback-filter.geoip-code",
            default=default["geoip_code"],
            max_length=16,
        ),
        "ipcidr": _cidr_list(
            raw.get("ipcidr"), "fallback-filter.ipcidr", default=default["ipcidr"]
        ),
        "domain": _string_list(
            raw.get("domain"), "fallback-filter.domain", default=default["domain"]
        ),
        "geosite": _string_list(
            raw.get("geosite"), "fallback-filter.geosite", default=default["geosite"]
        ),
    }


def _normalize_hosts(value: Any) -> Dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise BaseConfigError("hosts 必须是对象")
    result: Dict[str, Any] = {}
    if len(value) > 500:
        raise BaseConfigError("hosts 最多保留 500 项")
    for raw_domain, raw_targets in value.items():
        domain = _as_text(str(raw_domain), "hosts 域名", required=True, max_length=300)
        if any(character.isspace() for character in domain):
            raise BaseConfigError("hosts 域名不能包含空白")
        if isinstance(raw_targets, str):
            raw_targets = [raw_targets]
        if not isinstance(raw_targets, list) or not raw_targets:
            raise BaseConfigError(f"hosts（{domain}）的值必须是字符串或非空字符串数组")
        targets: List[str] = []
        for target in raw_targets:
            if not isinstance(target, str):
                raise BaseConfigError(f"hosts（{domain}）的值必须是字符串或字符串数组")
            cleaned = target.strip()
            if not cleaned:
                raise BaseConfigError(f"hosts（{domain}）的目标不能为空")
            if len(cleaned) > 500 or "\x00" in cleaned:
                raise BaseConfigError(f"hosts（{domain}）的目标无效")
            targets.append(cleaned)
        result[domain] = targets[0] if len(targets) == 1 else targets
    return result


def _normalize_general(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["general"]
    geo_raw = raw.get("geox_url")
    if geo_raw is None:
        geo_raw = {}
    if not isinstance(geo_raw, Mapping):
        raise BaseConfigError("geox-url 必须是对象")
    geo_default = default["geox_url"]
    geox_url = {
        "geoip": _http_url(geo_raw.get("geoip"), "GEOIP 数据地址", geo_default["geoip"]),
        "geosite": _http_url(
            geo_raw.get("geosite"), "GEOSITE 数据地址", geo_default["geosite"]
        ),
        "mmdb": _http_url(geo_raw.get("mmdb"), "MMDB 数据地址", geo_default["mmdb"]),
        "asn": _http_url(geo_raw.get("asn"), "ASN 数据地址", geo_default["asn"]),
    }
    bind_address = _as_text(
        raw.get("bind_address"),
        "监听地址",
        default=default["bind_address"],
        max_length=80,
    )
    if any(character.isspace() for character in bind_address):
        raise BaseConfigError("监听地址不能包含空白")
    interface_name = _as_text(
        raw.get("interface_name"),
        "出站接口",
        default=default["interface_name"],
        max_length=200,
    )
    return {
        "mixed_port": _as_int(
            raw.get("mixed_port", default["mixed_port"]),
            "混合端口",
            default["mixed_port"],
            1,
            65535,
        ),
        "port": _as_int(
            raw.get("port"), "HTTP 端口", default["port"], 0, 65535
        ),
        "socks_port": _as_int(
            raw.get("socks_port"), "SOCKS 端口", default["socks_port"], 0, 65535
        ),
        "redir_port": _as_int(
            raw.get("redir_port"), "Redir 端口", default["redir_port"], 0, 65535
        ),
        "tproxy_port": _as_int(
            raw.get("tproxy_port"), "TProxy 端口", default["tproxy_port"], 0, 65535
        ),
        "allow_lan": _as_bool(
            raw.get("allow_lan"), "allow-lan", default["allow_lan"]
        ),
        "bind_address": bind_address,
        "authentication": _string_list(
            raw.get("authentication"),
            "代理认证",
            default=default["authentication"],
            max_items=100,
        ),
        "skip_auth_prefixes": _cidr_list(
            raw.get("skip_auth_prefixes"),
            "免认证 IP 段",
            default=default["skip_auth_prefixes"],
        ),
        "lan_allowed_ips": _cidr_list(
            raw.get("lan_allowed_ips"),
            "允许的 LAN 网段",
            default=default["lan_allowed_ips"],
        ),
        "lan_disallowed_ips": _cidr_list(
            raw.get("lan_disallowed_ips"),
            "禁止的 LAN 网段",
            default=default["lan_disallowed_ips"],
        ),
        "mode": _choice(
            raw.get("mode"),
            "模式",
            {"rule", "global", "direct"},
            default["mode"],
        ),
        "log_level": _choice(
            raw.get("log_level"),
            "日志级别",
            {"silent", "error", "warning", "info", "debug"},
            default["log_level"],
        ),
        "ipv6": _as_bool(raw.get("ipv6"), "IPv6", default["ipv6"]),
        "unified_delay": _as_bool(
            raw.get("unified_delay"), "统一延迟", default["unified_delay"]
        ),
        "tcp_concurrent": _as_bool(
            raw.get("tcp_concurrent"), "TCP 并发", default["tcp_concurrent"]
        ),
        "store_selected": _as_bool(
            raw.get("store_selected"), "记住已选节点", default["store_selected"]
        ),
        "store_fake_ip": _as_bool(
            raw.get("store_fake_ip"), "缓存 fake-ip 映射", default["store_fake_ip"]
        ),
        "interface_name": interface_name,
        "routing_mark": _as_int(
            raw.get("routing_mark"), "路由标记", default["routing_mark"], 0, 4294967295
        ),
        "find_process_mode": _choice(
            raw.get("find_process_mode"),
            "进程匹配模式",
            {"strict", "always", "off"},
            default["find_process_mode"],
        ),
        "keep_alive_idle": _as_int(
            raw.get("keep_alive_idle"),
            "TCP Keep Alive 空闲时间",
            default["keep_alive_idle"],
            0,
            86400,
        ),
        "keep_alive_interval": _as_int(
            raw.get("keep_alive_interval"),
            "TCP Keep Alive 间隔",
            default["keep_alive_interval"],
            0,
            86400,
        ),
        "disable_keep_alive": _as_bool(
            raw.get("disable_keep_alive"),
            "禁用 TCP Keep Alive",
            default["disable_keep_alive"],
        ),
        "inbound_tfo": _as_bool(
            raw.get("inbound_tfo"), "入站 TCP Fast Open", default["inbound_tfo"]
        ),
        "inbound_mptcp": _as_bool(
            raw.get("inbound_mptcp"), "入站 MPTCP", default["inbound_mptcp"]
        ),
        "geo_auto_update": _as_bool(
            raw.get("geo_auto_update"), "自动更新 GEO 数据", default["geo_auto_update"]
        ),
        "geo_update_interval": _as_int(
            raw.get("geo_update_interval"),
            "GEO 更新间隔",
            default["geo_update_interval"],
            1,
            8760,
        ),
        "geodata_mode": _as_bool(
            raw.get("geodata_mode"), "GEO 数据模式", default["geodata_mode"]
        ),
        "geodata_loader": _choice(
            raw.get("geodata_loader"),
            "GEO 加载器",
            {"memconservative", "standard"},
            default["geodata_loader"],
        ),
        "geosite_matcher": _as_text(
            raw.get("geosite_matcher"),
            "GeoSite 匹配器",
            default=default["geosite_matcher"],
            max_length=100,
        ),
        "global_ua": _as_text(
            raw.get("global_ua"),
            "全局下载 UA",
            default=default["global_ua"],
            max_length=200,
        ),
        "etag_support": _as_bool(
            raw.get("etag_support"), "ETag 支持", default["etag_support"]
        ),
        "geox_url": geox_url,
    }


def _normalize_dns(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["dns"]
    fake_ip_range = _as_text(
        raw.get("fake_ip_range"),
        "fake-ip 范围",
        default=default["fake_ip_range"],
        max_length=100,
    )
    try:
        fake_range_network = ipaddress.ip_network(fake_ip_range, strict=False)
    except ValueError:
        raise BaseConfigError(
            "fake-ip 范围必须是有效的 IPv4 CIDR，例如 198.18.0.0/16"
        ) from None
    if fake_range_network.version != 4:
        raise BaseConfigError("fake-ip 范围必须是 IPv4 CIDR")
    fake_ip_range6 = _as_text(
        raw.get("fake_ip_range6"),
        "fake-ip IPv6 范围",
        default=default["fake_ip_range6"],
        max_length=100,
    )
    if fake_ip_range6:
        try:
            fake_range6_network = ipaddress.ip_network(fake_ip_range6, strict=False)
        except ValueError:
            raise BaseConfigError(
                "fake-ip IPv6 范围必须是有效的 IPv6 CIDR，例如 fdfe:dcba:9876::1/64"
            ) from None
        if fake_range6_network.version != 6:
            raise BaseConfigError("fake-ip IPv6 范围必须是 IPv6 CIDR")
    listen = _as_text(
        raw.get("listen"), "DNS 监听地址", default=default["listen"], max_length=200
    )
    if listen and any(character.isspace() for character in listen):
        raise BaseConfigError("DNS 监听地址不能包含空白")
    return {
        "enable": _as_bool(raw.get("enable"), "DNS 启用", default["enable"]),
        "prefer_h3": _as_bool(
            raw.get("prefer_h3"), "DoH 优先使用 HTTP/3", default["prefer_h3"]
        ),
        "ipv6": _as_bool(raw.get("ipv6"), "DNS IPv6", default["ipv6"]),
        "ipv6_timeout": _as_int(
            raw.get("ipv6_timeout"), "DNS IPv6 超时", default["ipv6_timeout"], 0, 60000
        ),
        "use_hosts": _as_bool(raw.get("use_hosts"), "使用 hosts", default["use_hosts"]),
        "use_system_hosts": _as_bool(
            raw.get("use_system_hosts"),
            "使用系统 hosts",
            default["use_system_hosts"],
        ),
        "respect_rules": _as_bool(
            raw.get("respect_rules"), "DNS 连接遵守路由规则", default["respect_rules"]
        ),
        "enhanced_mode": _choice(
            raw.get("enhanced_mode"),
            "DNS 模式",
            {"fake-ip", "redir-host"},
            default["enhanced_mode"],
        ),
        "fake_ip_range": fake_ip_range,
        "fake_ip_range6": fake_ip_range6,
        "fake_ip_filter": _string_list(
            raw.get("fake_ip_filter"),
            "fake-ip-filter",
            default=default["fake_ip_filter"],
            max_items=1000,
        ),
        "fake_ip_filter_mode": _choice(
            raw.get("fake_ip_filter_mode"),
            "fake-ip 过滤模式",
            {"blacklist", "whitelist", "rule"},
            default["fake_ip_filter_mode"],
        ),
        "fake_ip_disable_mapping": _as_bool(
            raw.get("fake_ip_disable_mapping"),
            "禁用 fake-ip 映射",
            default["fake_ip_disable_mapping"],
        ),
        "fake_ip_ttl": _as_int(
            raw.get("fake_ip_ttl"), "fake-ip TTL", default["fake_ip_ttl"], 1, 86400
        ),
        "default_nameserver": _validate_default_nameservers(
            raw.get("default_nameserver", default["default_nameserver"])
        ),
        "nameserver": _string_list(
            raw.get("nameserver"),
            "上游 DNS",
            default=default["nameserver"],
            max_items=100,
        ),
        "fallback": _string_list(
            raw.get("fallback"), "备用 DNS", default=default["fallback"], max_items=100
        ),
        "fallback_filter": _normalize_fallback_filter(raw.get("fallback_filter")),
        "fallback_lazy_query": _as_bool(
            raw.get("fallback_lazy_query"),
            "fallback 延迟查询",
            default["fallback_lazy_query"],
        ),
        "listen": listen,
        "listen_routing_mark": _as_int(
            raw.get("listen_routing_mark"),
            "DNS 监听路由标记",
            default["listen_routing_mark"],
            0,
            4294967295,
        ),
        "cache_algorithm": _choice(
            raw.get("cache_algorithm"),
            "DNS 缓存算法",
            {"", "lru", "arc"},
            default["cache_algorithm"],
        ),
        "cache_max_size": _as_int(
            raw.get("cache_max_size"),
            "DNS 缓存最大条数",
            default["cache_max_size"],
            0,
            100000000,
        ),
        "proxy_server_nameserver": _string_list(
            raw.get("proxy_server_nameserver"),
            "代理节点域名 DNS",
            default=default["proxy_server_nameserver"],
            max_items=100,
        ),
        "direct_nameserver": _string_list(
            raw.get("direct_nameserver"),
            "直连域名 DNS",
            default=default["direct_nameserver"],
            max_items=100,
        ),
        "direct_nameserver_follow_policy": _as_bool(
            raw.get("direct_nameserver_follow_policy"),
            "直连 DNS 也遵循 nameserver-policy",
            default["direct_nameserver_follow_policy"],
        ),
        "nameserver_policy": _normalize_policy_map(
            raw.get("nameserver_policy"), "DNS 例外"
        ),
        "proxy_server_nameserver_policy": _normalize_policy_map(
            raw.get("proxy_server_nameserver_policy"), "代理节点 DNS 例外"
        ),
    }


def _normalize_tun(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["tun"]
    return {
        "enable": _as_bool(raw.get("enable"), "Tun 启用", default["enable"]),
        "stack": _choice(
            raw.get("stack"),
            "Tun 栈",
            {"system", "gvisor", "mixed", "mips"},
            default["stack"],
        ),
        "device": _as_text(
            raw.get("device"), "Tun 设备名", default=default["device"], max_length=100
        ),
        "dns_mode": _choice(
            raw.get("dns_mode"),
            "Tun DNS 模式",
            {"", "disabled", "native", "hijack"},
            default["dns_mode"],
        ),
        "dns_hijack": _string_list(
            raw.get("dns_hijack"),
            "DNS 劫持",
            default=default["dns_hijack"],
            max_items=20,
        ),
        "auto_route": _as_bool(
            raw.get("auto_route"), "Tun 自动路由", default["auto_route"]
        ),
        "auto_detect_interface": _as_bool(
            raw.get("auto_detect_interface"),
            "Tun 自动检测网卡",
            default["auto_detect_interface"],
        ),
        "strict_route": _as_bool(
            raw.get("strict_route"), "Tun 严格路由", default["strict_route"]
        ),
        "mtu": _as_int(raw.get("mtu"), "Tun MTU", default["mtu"], 576, 65535),
        "gso": _as_bool(raw.get("gso"), "Tun GSO", default["gso"]),
        "gso_max_size": _as_int(
            raw.get("gso_max_size"),
            "Tun GSO 最大分片",
            default["gso_max_size"],
            0,
            4294967295,
        ),
        "inet6_address": _cidr_list(
            raw.get("inet6_address"),
            "Tun IPv6 地址",
            default=default["inet6_address"],
            version=6,
            max_items=20,
        ),
        "auto_redirect": _as_bool(
            raw.get("auto_redirect"), "Tun 自动重定向", default["auto_redirect"]
        ),
        "auto_redirect_input_mark": _as_int(
            raw.get("auto_redirect_input_mark"),
            "自动重定向入站标记",
            default["auto_redirect_input_mark"],
            0,
            4294967295,
        ),
        "auto_redirect_output_mark": _as_int(
            raw.get("auto_redirect_output_mark"),
            "自动重定向出站标记",
            default["auto_redirect_output_mark"],
            0,
            4294967295,
        ),
        "auto_redirect_iproute2_fallback_rule_index": _as_int(
            raw.get("auto_redirect_iproute2_fallback_rule_index"),
            "自动重定向 iproute2 回退规则索引",
            default["auto_redirect_iproute2_fallback_rule_index"],
            0,
            2147483647,
        ),
        "iproute2_table_index": _as_int(
            raw.get("iproute2_table_index"),
            "iproute2 路由表索引",
            default["iproute2_table_index"],
            0,
            2147483647,
        ),
        "iproute2_rule_index": _as_int(
            raw.get("iproute2_rule_index"),
            "iproute2 规则索引",
            default["iproute2_rule_index"],
            0,
            2147483647,
        ),
        "loopback_address": _ip_list(
            raw.get("loopback_address"),
            "Tun 回环地址",
            default=default["loopback_address"],
            max_items=20,
        ),
        "route_address": _cidr_list(
            raw.get("route_address"),
            "自定义路由网段",
            default=default["route_address"],
            max_items=200,
        ),
        "route_exclude_address": _cidr_list(
            raw.get("route_exclude_address"),
            "排除路由网段",
            default=default["route_exclude_address"],
            max_items=200,
        ),
        "route_address_set": _string_list(
            raw.get("route_address_set"),
            "路由地址集合",
            default=default["route_address_set"],
            max_items=200,
        ),
        "route_exclude_address_set": _string_list(
            raw.get("route_exclude_address_set"),
            "排除路由地址集合",
            default=default["route_exclude_address_set"],
            max_items=200,
        ),
        "include_interface": _string_list(
            raw.get("include_interface"),
            "包含的接口",
            default=default["include_interface"],
            max_items=200,
        ),
        "exclude_interface": _string_list(
            raw.get("exclude_interface"),
            "排除的接口",
            default=default["exclude_interface"],
            max_items=200,
        ),
        "include_uid": _int_list(
            raw.get("include_uid"),
            "包含的 UID",
            default=default["include_uid"],
            maximum=4294967295,
        ),
        "include_uid_range": _range_list(
            raw.get("include_uid_range"),
            "包含的 UID 范围",
            default=default["include_uid_range"],
            maximum=4294967295,
        ),
        "exclude_uid": _int_list(
            raw.get("exclude_uid"),
            "排除的 UID",
            default=default["exclude_uid"],
            maximum=4294967295,
        ),
        "exclude_uid_range": _range_list(
            raw.get("exclude_uid_range"),
            "排除的 UID 范围",
            default=default["exclude_uid_range"],
            maximum=4294967295,
        ),
        "exclude_src_port": _int_list(
            raw.get("exclude_src_port"),
            "排除的源端口",
            default=default["exclude_src_port"],
            maximum=65535,
        ),
        "exclude_src_port_range": _range_list(
            raw.get("exclude_src_port_range"),
            "排除的源端口范围",
            default=default["exclude_src_port_range"],
            maximum=65535,
        ),
        "exclude_dst_port": _int_list(
            raw.get("exclude_dst_port"),
            "排除的目标端口",
            default=default["exclude_dst_port"],
            maximum=65535,
        ),
        "exclude_dst_port_range": _range_list(
            raw.get("exclude_dst_port_range"),
            "排除的目标端口范围",
            default=default["exclude_dst_port_range"],
            maximum=65535,
        ),
        "include_android_user": _int_list(
            raw.get("include_android_user"),
            "包含的 Android 用户",
            default=default["include_android_user"],
            maximum=2147483647,
        ),
        "include_package": _string_list(
            raw.get("include_package"),
            "包含的 Android 包名",
            default=default["include_package"],
            max_items=500,
        ),
        "exclude_package": _string_list(
            raw.get("exclude_package"),
            "排除的 Android 包名",
            default=default["exclude_package"],
            max_items=500,
        ),
        "include_mac_address": _mac_list(
            raw.get("include_mac_address"),
            "包含的 MAC 地址",
            default=default["include_mac_address"],
            max_items=500,
        ),
        "exclude_mac_address": _mac_list(
            raw.get("exclude_mac_address"),
            "排除的 MAC 地址",
            default=default["exclude_mac_address"],
            max_items=500,
        ),
        "endpoint_independent_nat": _as_bool(
            raw.get("endpoint_independent_nat"),
            "端点无关 NAT",
            default["endpoint_independent_nat"],
        ),
        "udp_timeout": _as_int(
            raw.get("udp_timeout"),
            "Tun UDP 超时",
            default["udp_timeout"],
            0,
            2147483647,
        ),
        "icmp_timeout": _as_int(
            raw.get("icmp_timeout"),
            "Tun ICMP 超时",
            default["icmp_timeout"],
            0,
            2147483647,
        ),
        "disable_icmp_forwarding": _as_bool(
            raw.get("disable_icmp_forwarding"),
            "禁用 ICMP 转发",
            default["disable_icmp_forwarding"],
        ),
        "congestion_controller": _choice(
            raw.get("congestion_controller"),
            "Tun 拥塞控制算法",
            {"", "cubic", "reno", "bbr", "bbr3"},
            default["congestion_controller"],
        ),
        "file_descriptor": _as_int(
            raw.get("file_descriptor"),
            "Tun 文件描述符",
            default["file_descriptor"],
            0,
            1048576,
        ),
        "inet4_route_address": _cidr_list(
            raw.get("inet4_route_address"),
            "旧版 IPv4 路由网段",
            default=default["inet4_route_address"],
            version=4,
            max_items=200,
        ),
        "inet6_route_address": _cidr_list(
            raw.get("inet6_route_address"),
            "旧版 IPv6 路由网段",
            default=default["inet6_route_address"],
            version=6,
            max_items=200,
        ),
        "inet4_route_exclude_address": _cidr_list(
            raw.get("inet4_route_exclude_address"),
            "旧版 IPv4 排除路由网段",
            default=default["inet4_route_exclude_address"],
            version=4,
            max_items=200,
        ),
        "inet6_route_exclude_address": _cidr_list(
            raw.get("inet6_route_exclude_address"),
            "旧版 IPv6 排除路由网段",
            default=default["inet6_route_exclude_address"],
            version=6,
            max_items=200,
        ),
        "recvmsgx": _as_bool(
            raw.get("recvmsgx"), "macOS recvmsgx", default["recvmsgx"]
        ),
        "sendmsgx": _as_bool(
            raw.get("sendmsgx"), "macOS sendmsgx", default["sendmsgx"]
        ),
        "processors_per_channel": _as_int(
            raw.get("processors_per_channel"),
            "Tun 每通道处理器数",
            default["processors_per_channel"],
            0,
            256,
        ),
    }


def _normalize_sniffer(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["sniffer"]
    return {
        "enable": _as_bool(raw.get("enable"), "Sniffer 启用", default["enable"]),
        "force_dns_mapping": _as_bool(
            raw.get("force_dns_mapping"),
            "Sniffer 强制 DNS 映射",
            default["force_dns_mapping"],
        ),
        "parse_pure_ip": _as_bool(
            raw.get("parse_pure_ip"),
            "Sniffer 解析纯 IP 流量",
            default["parse_pure_ip"],
        ),
        "override_destination": _as_bool(
            raw.get("override_destination"),
            "Sniffer 全局覆盖目标",
            default["override_destination"],
        ),
        "sniff_http": _as_bool(
            raw.get("sniff_http"), "Sniffer HTTP", default["sniff_http"]
        ),
        "http_ports": _port_range_list(
            raw.get("http_ports"),
            "Sniffer HTTP 端口",
            default["http_ports"],
        ),
        "http_override_destination": _tri_state(
            raw.get("http_override_destination"), "HTTP 协议的覆盖目标"
        ),
        "sniff_tls": _as_bool(
            raw.get("sniff_tls"), "Sniffer TLS", default["sniff_tls"]
        ),
        "tls_ports": _port_range_list(
            raw.get("tls_ports"),
            "Sniffer TLS 端口",
            default["tls_ports"],
        ),
        "tls_override_destination": _tri_state(
            raw.get("tls_override_destination"), "TLS 协议的覆盖目标"
        ),
        "sniff_quic": _as_bool(
            raw.get("sniff_quic"), "Sniffer QUIC", default["sniff_quic"]
        ),
        "quic_ports": _port_range_list(
            raw.get("quic_ports"),
            "Sniffer QUIC 端口",
            default["quic_ports"],
        ),
        "quic_override_destination": _tri_state(
            raw.get("quic_override_destination"), "QUIC 协议的覆盖目标"
        ),
        "skip_domain": _string_list(
            raw.get("skip_domain"),
            "Sniffer 跳过域名",
            default=default["skip_domain"],
            max_items=500,
        ),
        "force_domain": _string_list(
            raw.get("force_domain"),
            "Sniffer 强制嗅探域名",
            default=default["force_domain"],
            max_items=500,
        ),
        "skip_src_address": _cidr_list(
            raw.get("skip_src_address"),
            "Sniffer 跳过源地址",
            default=default["skip_src_address"],
        ),
        "skip_dst_address": _cidr_list(
            raw.get("skip_dst_address"),
            "Sniffer 跳过目标地址",
            default=default["skip_dst_address"],
        ),
        "sniffing": _string_list(
            raw.get("sniffing"),
            "Sniffer 旧版协议列表",
            default=default["sniffing"],
            max_items=20,
        ),
        "port_whitelist": _port_range_list(
            raw.get("port_whitelist"),
            "Sniffer 旧版端口白名单",
            default["port_whitelist"],
        ),
    }


def _normalize_controller(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["controller"]
    cors_raw = raw.get("external_controller_cors")
    if cors_raw is None:
        cors_raw = {}
    if not isinstance(cors_raw, Mapping):
        raise BaseConfigError("external-controller-cors 必须是对象")
    cors_default = default["external_controller_cors"]
    return {
        "external_controller": _as_text(
            raw.get("external_controller"),
            "external-controller",
            default=default["external_controller"],
            max_length=200,
        ),
        "secret": _as_text(
            raw.get("secret"), "API 密钥", default=default["secret"], max_length=500
        ),
        "external_controller_tls": _as_text(
            raw.get("external_controller_tls"),
            "external-controller-tls",
            default=default["external_controller_tls"],
            max_length=200,
        ),
        "external_controller_unix": _as_text(
            raw.get("external_controller_unix"),
            "external-controller-unix",
            default=default["external_controller_unix"],
            max_length=500,
        ),
        "external_controller_pipe": _as_text(
            raw.get("external_controller_pipe"),
            "external-controller-pipe",
            default=default["external_controller_pipe"],
            max_length=500,
        ),
        "external_controller_routing_mark": _as_int(
            raw.get("external_controller_routing_mark"),
            "控制器路由标记",
            default["external_controller_routing_mark"],
            0,
            4294967295,
        ),
        "external_controller_cors": {
            "allow_origins": _string_list(
                cors_raw.get("allow_origins"),
                "允许的 CORS 来源",
                default=cors_default["allow_origins"],
                max_items=100,
            ),
            "allow_private_network": _as_bool(
                cors_raw.get("allow_private_network"),
                "允许私有网络访问 API",
                cors_default["allow_private_network"],
            ),
        },
        "external_ui": _as_text(
            raw.get("external_ui"),
            "external-ui",
            default=default["external_ui"],
            max_length=500,
        ),
        "external_ui_url": _http_url(
            raw.get("external_ui_url"), "external-ui-url", default["external_ui_url"]
        ),
        "external_ui_name": _as_text(
            raw.get("external_ui_name"),
            "external-ui-name",
            default=default["external_ui_name"],
            max_length=100,
        ),
        "external_doh_server": _as_text(
            raw.get("external_doh_server"),
            "external-doh-server",
            default=default["external_doh_server"],
            max_length=500,
        ),
    }


def _normalize_ntp(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["ntp"]
    return {
        "enable": _as_bool(raw.get("enable"), "NTP 启用", default["enable"]),
        "server": _as_text(
            raw.get("server"), "NTP 服务器", default=default["server"], max_length=300
        ),
        "port": _as_int(raw.get("port"), "NTP 端口", default["port"], 1, 65535),
        "interval": _as_int(
            raw.get("interval"), "NTP 同步间隔", default["interval"], 1, 8760
        ),
        "dialer_proxy": _as_text(
            raw.get("dialer_proxy"),
            "NTP 指定代理",
            default=default["dialer_proxy"],
            max_length=200,
        ),
        "write_to_system": _as_bool(
            raw.get("write_to_system"),
            "NTP 写入系统时间",
            default["write_to_system"],
        ),
    }


def _normalize_experimental(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["experimental"]
    return {
        "fingerprints": _string_list(
            raw.get("fingerprints"),
            "全局 TLS 指纹列表",
            default=default["fingerprints"],
            max_items=100,
        ),
        "quic_go_disable_gso": _as_bool(
            raw.get("quic_go_disable_gso"),
            "QUIC 禁用 GSO",
            default["quic_go_disable_gso"],
        ),
        "quic_go_disable_ecn": _as_bool(
            raw.get("quic_go_disable_ecn"),
            "QUIC 禁用 ECN",
            default["quic_go_disable_ecn"],
        ),
        "dialer_ip4p_convert": _as_bool(
            raw.get("dialer_ip4p_convert"),
            "IP4P 地址转换",
            default["dialer_ip4p_convert"],
        ),
    }


def _normalize_tls(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["tls"]
    return {
        "certificate": _block_text(
            raw.get("certificate"),
            "TLS 证书",
            default=default["certificate"],
            max_length=20000,
        ),
        "private_key": _block_text(
            raw.get("private_key"),
            "TLS 私钥",
            default=default["private_key"],
            max_length=20000,
        ),
        "client_auth_type": _as_text(
            raw.get("client_auth_type"),
            "TLS 客户端认证类型",
            default=default["client_auth_type"],
            max_length=100,
        ),
        "client_auth_cert": _block_text(
            raw.get("client_auth_cert"),
            "TLS 客户端认证证书",
            default=default["client_auth_cert"],
            max_length=20000,
        ),
        "ech_key": _block_text(
            raw.get("ech_key"),
            "TLS ECH 密钥",
            default=default["ech_key"],
            max_length=20000,
        ),
        "custom_trust_cert": _string_list(
            raw.get("custom_trust_cert"),
            "TLS 自定义信任证书",
            default=default["custom_trust_cert"],
            max_items=100,
        ),
    }


def _normalize_iptables(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["iptables"]
    return {
        "enable": _as_bool(raw.get("enable"), "IPtables 启用", default["enable"]),
        "inbound_interface": _as_text(
            raw.get("inbound_interface"),
            "IPtables 入站接口",
            default=default["inbound_interface"],
            max_length=100,
        ),
        "bypass": _cidr_list(
            raw.get("bypass"),
            "IPtables 绕过网段",
            default=default["bypass"],
            max_items=500,
        ),
        "dns_redirect": _as_bool(
            raw.get("dns_redirect"),
            "IPtables DNS 重定向",
            default["dns_redirect"],
        ),
    }


def _normalize_advanced(raw: Mapping[str, Any]) -> Dict[str, Any]:
    default = DEFAULT_BASE_CONFIG["advanced"]
    cfa_raw = raw.get("clash_for_android")
    if cfa_raw is None:
        cfa_raw = {}
    if not isinstance(cfa_raw, Mapping):
        raise BaseConfigError("clash-for-android 必须是对象")
    cfa_default = default["clash_for_android"]
    return {
        "ss_config": _as_text(
            raw.get("ss_config"),
            "ss-config",
            default=default["ss_config"],
            max_length=500,
        ),
        "vmess_config": _as_text(
            raw.get("vmess_config"),
            "vmess-config",
            default=default["vmess_config"],
            max_length=500,
        ),
        "tuic_server": _json_section(
            raw.get("tuic_server"), "tuic-server", dict, default["tuic_server"]
        ),
        "listeners": _json_section(
            raw.get("listeners"), "listeners", list, default["listeners"]
        ),
        "tunnels": _json_section(
            raw.get("tunnels"), "tunnels", list, default["tunnels"]
        ),
        "sub_rules": _json_section(
            raw.get("sub_rules"), "sub-rules", dict, default["sub_rules"]
        ),
        "clash_for_android": {
            "append_system_dns": _as_bool(
                cfa_raw.get("append_system_dns"),
                "Android 追加系统 DNS",
                cfa_default["append_system_dns"],
            ),
            "ui_subtitle_pattern": _as_text(
                cfa_raw.get("ui_subtitle_pattern"),
                "Android 界面副标题格式",
                default=cfa_default["ui_subtitle_pattern"],
                max_length=500,
            ),
        },
        "global_client_fingerprint": _as_text(
            raw.get("global_client_fingerprint"),
            "全局 TLS 指纹（旧字段）",
            default=default["global_client_fingerprint"],
            max_length=200,
        ),
    }


def normalize_config(raw: Any) -> Dict[str, Any]:
    if raw is None:
        return default_config()
    if not isinstance(raw, Mapping):
        raise BaseConfigError("基础配置内容必须是 JSON 对象")

    def section(name: str) -> Dict[str, Any]:
        value = raw.get(name)
        if value is None:
            return {}
        if not isinstance(value, Mapping):
            raise BaseConfigError(f"{name} 必须是对象")
        return value

    return {
        "general": _normalize_general(section("general")),
        "dns": _normalize_dns(section("dns")),
        "tun": _normalize_tun(section("tun")),
        "sniffer": _normalize_sniffer(section("sniffer")),
        "controller": _normalize_controller(section("controller")),
        "hosts": _normalize_hosts(raw.get("hosts")),
        "ntp": _normalize_ntp(section("ntp")),
        "experimental": _normalize_experimental(section("experimental")),
        "tls": _normalize_tls(section("tls")),
        "iptables": _normalize_iptables(section("iptables")),
        "advanced": _normalize_advanced(section("advanced")),
    }


def _public(row: sqlite3.Row) -> Dict[str, Any]:
    try:
        config = normalize_config(json.loads(row["config_json"]))
    except (TypeError, ValueError):
        config = default_config()
    return {
        "id": int(row["id"]),
        "name": row["name"],
        "description": row["description"],
        "config": config,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_base_configs(db_path: Path) -> List[Dict[str, Any]]:
    connection = db.connect(db_path)
    try:
        rows = connection.execute(
            "SELECT * FROM base_configs ORDER BY id ASC"
        ).fetchall()
        return [_public(row) for row in rows]
    finally:
        connection.close()


def get_base_config(db_path: Path, config_id: int) -> Dict[str, Any]:
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM base_configs WHERE id = ?", (config_id,)
        ).fetchone()
        if row is None:
            raise BaseConfigError("基础配置不存在", 404)
        return _public(row)
    finally:
        connection.close()


def create_base_config(db_path: Path, payload: Mapping[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise BaseConfigError("请求体必须是 JSON 对象")
    name = _as_text(
        payload.get("name"), "基础配置名称", required=True, max_length=80
    )
    if any(ord(character) < 32 for character in name):
        raise BaseConfigError("基础配置名称不能包含控制字符")
    description = _as_text(
        payload.get("description"),
        "配置说明",
        default="",
        max_length=500,
    )
    config = normalize_config(payload.get("config")) if "config" in payload else default_config()
    now = db.utc_now()
    connection = db.connect(db_path)
    try:
        try:
            cursor = connection.execute(
                """
                INSERT INTO base_configs (name, description, config_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    name,
                    description,
                    json.dumps(config, ensure_ascii=False, separators=(",", ":")),
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            raise BaseConfigError(f"基础配置名称「{name}」已存在", 409) from None
        connection.commit()
        row = connection.execute(
            "SELECT * FROM base_configs WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return _public(row)
    finally:
        connection.close()


def update_base_config(
    db_path: Path, config_id: int, payload: Mapping[str, Any]
) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise BaseConfigError("请求体必须是 JSON 对象")
    connection = db.connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM base_configs WHERE id = ?", (config_id,)
        ).fetchone()
        if row is None:
            raise BaseConfigError("基础配置不存在", 404)
        name = _as_text(
            payload.get("name", row["name"]),
            "基础配置名称",
            required=True,
            max_length=80,
        )
        if any(ord(character) < 32 for character in name):
            raise BaseConfigError("基础配置名称不能包含控制字符")
        description = _as_text(
            payload.get("description", row["description"]),
            "配置说明",
            default="",
            max_length=500,
        )
        if "config" in payload:
            config = normalize_config(payload.get("config"))
        else:
            config = normalize_config(json.loads(row["config_json"]))
        now = db.utc_now()
        try:
            connection.execute(
                """
                UPDATE base_configs SET name = ?, description = ?, config_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    name,
                    description,
                    json.dumps(config, ensure_ascii=False, separators=(",", ":")),
                    now,
                    config_id,
                ),
            )
        except sqlite3.IntegrityError:
            raise BaseConfigError(f"基础配置名称「{name}」已存在", 409) from None
        connection.commit()
        row = connection.execute(
            "SELECT * FROM base_configs WHERE id = ?", (config_id,)
        ).fetchone()
        return _public(row)
    finally:
        connection.close()


def delete_base_config(db_path: Path, config_id: int) -> None:
    connection = db.connect(db_path)
    try:
        references = connection.execute(
            "SELECT name FROM delivery_profiles WHERE base_config_id = ? ORDER BY id",
            (config_id,),
        ).fetchall()
        if references:
            names = "、".join(row["name"] for row in references[:3])
            raise BaseConfigError(
                f"基础配置仍被生成订阅引用：{names}。请先修改或删除这些生成订阅",
                409,
            )
        cursor = connection.execute(
            "DELETE FROM base_configs WHERE id = ?", (config_id,)
        )
        if cursor.rowcount == 0:
            raise BaseConfigError("基础配置不存在", 404)
        connection.commit()
    finally:
        connection.close()


def to_mihomo_config(base_config: Mapping[str, Any]) -> Dict[str, Any]:
    """把基础配置转换为可直接交给 Mihomo 的顶层配置片段（不含节点和规则）。"""

    normalized = normalize_config(base_config)
    general = normalized["general"]
    dns = normalized["dns"]
    tun = normalized["tun"]
    sniffer = normalized["sniffer"]
    controller = normalized["controller"]
    ntp = normalized["ntp"]
    experimental = normalized["experimental"]
    tls = normalized["tls"]
    iptables = normalized["iptables"]
    advanced = normalized["advanced"]

    result: Dict[str, Any] = {
        "mixed-port": general["mixed_port"],
    }
    for key, yaml_key in (
        ("port", "port"),
        ("socks_port", "socks-port"),
        ("redir_port", "redir-port"),
        ("tproxy_port", "tproxy-port"),
    ):
        if general[key] > 0:
            result[yaml_key] = general[key]
    result.update(
        {
            "allow-lan": general["allow_lan"],
            "mode": general["mode"],
            "log-level": general["log_level"],
            "ipv6": general["ipv6"],
            "unified-delay": general["unified_delay"],
            "tcp-concurrent": general["tcp_concurrent"],
            "find-process-mode": general["find_process_mode"],
            "geo-auto-update": general["geo_auto_update"],
            "geo-update-interval": general["geo_update_interval"],
            "geodata-mode": general["geodata_mode"],
            "geodata-loader": general["geodata_loader"],
            "etag-support": general["etag_support"],
            "profile": {
                "store-selected": general["store_selected"],
                "store-fake-ip": general["store_fake_ip"],
            },
        }
    )
    if general["bind_address"]:
        result["bind-address"] = general["bind_address"]
    for key, yaml_key in (
        ("authentication", "authentication"),
        ("skip_auth_prefixes", "skip-auth-prefixes"),
        ("lan_allowed_ips", "lan-allowed-ips"),
        ("lan_disallowed_ips", "lan-disallowed-ips"),
    ):
        if general[key]:
            result[yaml_key] = list(general[key])
    if general["interface_name"]:
        result["interface-name"] = general["interface_name"]
    if general["routing_mark"]:
        result["routing-mark"] = general["routing_mark"]
    if general["keep_alive_idle"]:
        result["keep-alive-idle"] = general["keep_alive_idle"]
    if general["keep_alive_interval"]:
        result["keep-alive-interval"] = general["keep_alive_interval"]
    if general["disable_keep_alive"]:
        result["disable-keep-alive"] = True
    if general["inbound_tfo"]:
        result["inbound-tfo"] = True
    if general["inbound_mptcp"]:
        result["inbound-mptcp"] = True
    if general["geosite_matcher"]:
        result["geosite-matcher"] = general["geosite_matcher"]
    if general["global_ua"]:
        result["global-ua"] = general["global_ua"]
    geox_url = {
        key: value
        for key, value in general["geox_url"].items()
        if value
    }
    if geox_url:
        result["geox-url"] = geox_url

    # 控制器只在用户填写了对应地址/密钥时输出，避免默认再监听 9090。
    for key, yaml_key in (
        ("external_controller", "external-controller"),
        ("secret", "secret"),
        ("external_controller_tls", "external-controller-tls"),
        ("external_controller_unix", "external-controller-unix"),
        ("external_controller_pipe", "external-controller-pipe"),
        ("external_ui", "external-ui"),
        ("external_ui_url", "external-ui-url"),
        ("external_ui_name", "external-ui-name"),
        ("external_doh_server", "external-doh-server"),
    ):
        if controller[key]:
            result[yaml_key] = controller[key]
    if controller["external_controller_routing_mark"]:
        result["external-controller-routing-mark"] = controller[
            "external_controller_routing_mark"
        ]
    cors = controller["external_controller_cors"]
    controller_configured = any(
        controller[key]
        for key in (
            "external_controller",
            "external_controller_tls",
            "external_controller_unix",
            "external_controller_pipe",
            "external_controller_routing_mark",
            "external_ui",
            "external_ui_url",
            "external_ui_name",
            "external_doh_server",
        )
    )
    cors_non_default = (
        cors["allow_origins"] != DEFAULT_BASE_CONFIG["controller"]["external_controller_cors"]["allow_origins"]
        or cors["allow_private_network"] is not True
    )
    if controller_configured or cors_non_default:
        # 与控制器一起显式输出 CORS，从而允许用户明确填写空来源列表（不允许跨域）。
        result["external-controller-cors"] = {
            "allow-origins": list(cors["allow_origins"]),
            "allow-private-network": cors["allow_private_network"],
        }

    if normalized["hosts"]:
        result["hosts"] = copy.deepcopy(normalized["hosts"])

    dns_output: Dict[str, Any] = {
        "enable": dns["enable"],
        "prefer-h3": dns["prefer_h3"],
        "ipv6": dns["ipv6"],
        "ipv6-timeout": dns["ipv6_timeout"],
        "use-hosts": dns["use_hosts"],
        "use-system-hosts": dns["use_system_hosts"],
        "respect-rules": dns["respect_rules"],
        "enhanced-mode": dns["enhanced_mode"],
        "fake-ip-range": dns["fake_ip_range"],
        "fake-ip-filter": list(dns["fake_ip_filter"]),
        "fake-ip-filter-mode": dns["fake_ip_filter_mode"],
        "fake-ip-disable-mapping": dns["fake_ip_disable_mapping"],
        "fake-ip-ttl": dns["fake_ip_ttl"],
        "default-nameserver": list(dns["default_nameserver"]),
        "nameserver": list(dns["nameserver"]),
        "fallback": list(dns["fallback"]),
        "fallback-filter": {
            "geoip": dns["fallback_filter"]["geoip"],
            "geoip-code": dns["fallback_filter"]["geoip_code"],
            "ipcidr": list(dns["fallback_filter"]["ipcidr"]),
            "domain": list(dns["fallback_filter"]["domain"]),
            "geosite": list(dns["fallback_filter"]["geosite"]),
        },
        "fallback-lazy-query": dns["fallback_lazy_query"],
        "proxy-server-nameserver": list(dns["proxy_server_nameserver"]),
        "direct-nameserver": list(dns["direct_nameserver"]),
        "direct-nameserver-follow-policy": dns["direct_nameserver_follow_policy"],
        "nameserver-policy": copy.deepcopy(dns["nameserver_policy"]),
        "proxy-server-nameserver-policy": copy.deepcopy(
            dns["proxy_server_nameserver_policy"]
        ),
    }
    if dns["fake_ip_range6"]:
        dns_output["fake-ip-range6"] = dns["fake_ip_range6"]
    if dns["listen"]:
        dns_output["listen"] = dns["listen"]
    if dns["listen_routing_mark"]:
        dns_output["listen-routing-mark"] = dns["listen_routing_mark"]
    if dns["cache_algorithm"]:
        dns_output["cache-algorithm"] = dns["cache_algorithm"]
    if dns["cache_max_size"]:
        dns_output["cache-max-size"] = dns["cache_max_size"]
    result["dns"] = dns_output

    tun_output: Dict[str, Any] = {
        "enable": tun["enable"],
        "stack": tun["stack"],
        "auto-route": tun["auto_route"],
        "auto-detect-interface": tun["auto_detect_interface"],
        "strict-route": tun["strict_route"],
        "mtu": tun["mtu"],
        "dns-hijack": list(tun["dns_hijack"]),
    }
    if tun["device"]:
        tun_output["device"] = tun["device"]
    if tun["dns_mode"]:
        tun_output["dns-mode"] = tun["dns_mode"]
    if tun["gso"]:
        tun_output["gso"] = True
    if tun["gso_max_size"]:
        tun_output["gso-max-size"] = tun["gso_max_size"]
    if tun["inet6_address"]:
        tun_output["inet6-address"] = list(tun["inet6_address"])
    if tun["auto_redirect"]:
        tun_output["auto-redirect"] = True
    if tun["auto_redirect_input_mark"]:
        tun_output["auto-redirect-input-mark"] = tun["auto_redirect_input_mark"]
    if tun["auto_redirect_output_mark"]:
        tun_output["auto-redirect-output-mark"] = tun["auto_redirect_output_mark"]
    if tun["auto_redirect_iproute2_fallback_rule_index"]:
        tun_output["auto-redirect-iproute2-fallback-rule-index"] = tun[
            "auto_redirect_iproute2_fallback_rule_index"
        ]
    if tun["iproute2_table_index"]:
        tun_output["iproute2-table-index"] = tun["iproute2_table_index"]
    if tun["iproute2_rule_index"]:
        tun_output["iproute2-rule-index"] = tun["iproute2_rule_index"]
    if tun["loopback_address"]:
        tun_output["loopback-address"] = list(tun["loopback_address"])
    for key, yaml_key in (
        ("route_address", "route-address"),
        ("route_exclude_address", "route-exclude-address"),
        ("route_address_set", "route-address-set"),
        ("route_exclude_address_set", "route-exclude-address-set"),
        ("include_interface", "include-interface"),
        ("exclude_interface", "exclude-interface"),
        ("include_uid", "include-uid"),
        ("include_uid_range", "include-uid-range"),
        ("exclude_uid", "exclude-uid"),
        ("exclude_uid_range", "exclude-uid-range"),
        ("exclude_src_port", "exclude-src-port"),
        ("exclude_src_port_range", "exclude-src-port-range"),
        ("exclude_dst_port", "exclude-dst-port"),
        ("exclude_dst_port_range", "exclude-dst-port-range"),
        ("include_android_user", "include-android-user"),
        ("include_package", "include-package"),
        ("exclude_package", "exclude-package"),
        ("include_mac_address", "include-mac-address"),
        ("exclude_mac_address", "exclude-mac-address"),
        ("inet4_route_address", "inet4-route-address"),
        ("inet6_route_address", "inet6-route-address"),
        ("inet4_route_exclude_address", "inet4-route-exclude-address"),
        ("inet6_route_exclude_address", "inet6-route-exclude-address"),
    ):
        if tun[key]:
            tun_output[yaml_key] = list(tun[key])
    if tun["endpoint_independent_nat"]:
        tun_output["endpoint-independent-nat"] = True
    if tun["udp_timeout"]:
        tun_output["udp-timeout"] = tun["udp_timeout"]
    if tun["icmp_timeout"]:
        tun_output["icmp-timeout"] = tun["icmp_timeout"]
    if tun["disable_icmp_forwarding"]:
        tun_output["disable-icmp-forwarding"] = True
    if tun["congestion_controller"]:
        tun_output["congestion-controller"] = tun["congestion_controller"]
    if tun["file_descriptor"]:
        tun_output["file-descriptor"] = tun["file_descriptor"]
    if tun["recvmsgx"]:
        tun_output["recvmsgx"] = True
    if tun["sendmsgx"]:
        tun_output["sendmsgx"] = True
    if tun["processors_per_channel"]:
        tun_output["processors-per-channel"] = tun["processors_per_channel"]
    result["tun"] = tun_output

    sniffer_output: Dict[str, Any] = {
        "enable": sniffer["enable"],
        "force-dns-mapping": sniffer["force_dns_mapping"],
        "parse-pure-ip": sniffer["parse_pure_ip"],
        "override-destination": sniffer["override_destination"],
        "skip-domain": list(sniffer["skip_domain"]),
        "sniff": {},
    }
    for protocol, enabled_key, ports_key, override_key in (
        ("HTTP", "sniff_http", "http_ports", "http_override_destination"),
        ("TLS", "sniff_tls", "tls_ports", "tls_override_destination"),
        ("QUIC", "sniff_quic", "quic_ports", "quic_override_destination"),
    ):
        if sniffer[enabled_key]:
            protocol_output: Dict[str, Any] = {"ports": list(sniffer[ports_key])}
            if sniffer[override_key]:
                protocol_output["override-destination"] = (
                    sniffer[override_key] == "true"
                )
            sniffer_output["sniff"][protocol] = protocol_output
    if sniffer["force_domain"]:
        sniffer_output["force-domain"] = list(sniffer["force_domain"])
    if sniffer["skip_src_address"]:
        sniffer_output["skip-src-address"] = list(sniffer["skip_src_address"])
    if sniffer["skip_dst_address"]:
        sniffer_output["skip-dst-address"] = list(sniffer["skip_dst_address"])
    if sniffer["sniffing"]:
        sniffer_output["sniffing"] = list(sniffer["sniffing"])
    if sniffer["port_whitelist"]:
        sniffer_output["port-whitelist"] = list(sniffer["port_whitelist"])
    result["sniffer"] = sniffer_output

    if (
        ntp["enable"]
        or ntp["write_to_system"]
        or ntp["server"] != DEFAULT_BASE_CONFIG["ntp"]["server"]
        or ntp["port"] != DEFAULT_BASE_CONFIG["ntp"]["port"]
        or ntp["interval"] != DEFAULT_BASE_CONFIG["ntp"]["interval"]
        or ntp["dialer_proxy"]
    ):
        ntp_output: Dict[str, Any] = {
            "enable": ntp["enable"],
            "server": ntp["server"],
            "port": ntp["port"],
            "interval": ntp["interval"],
            "write-to-system": ntp["write_to_system"],
        }
        if ntp["dialer_proxy"]:
            ntp_output["dialer-proxy"] = ntp["dialer_proxy"]
        result["ntp"] = ntp_output

    experimental_output: Dict[str, Any] = {}
    if experimental["fingerprints"]:
        experimental_output["fingerprints"] = list(experimental["fingerprints"])
    if experimental["quic_go_disable_gso"]:
        experimental_output["quic-go-disable-gso"] = True
    if experimental["quic_go_disable_ecn"] is False:
        experimental_output["quic-go-disable-ecn"] = False
    if experimental["dialer_ip4p_convert"]:
        experimental_output["dialer-ip4p-convert"] = True
    if experimental_output:
        result["experimental"] = experimental_output

    tls_output: Dict[str, Any] = {}
    for key, yaml_key in (
        ("certificate", "certificate"),
        ("private_key", "private-key"),
        ("client_auth_type", "client-auth-type"),
        ("client_auth_cert", "client-auth-cert"),
        ("ech_key", "ech-key"),
    ):
        if tls[key]:
            tls_output[yaml_key] = tls[key]
    if tls["custom_trust_cert"]:
        # 官方源码当前使用的 YAML 拼写就是 custom-certifactes。
        tls_output["custom-certifactes"] = list(tls["custom_trust_cert"])
    if tls_output:
        result["tls"] = tls_output

    iptables_default = DEFAULT_BASE_CONFIG["iptables"]
    if (
        iptables["enable"]
        or iptables["inbound_interface"] != iptables_default["inbound_interface"]
        or iptables["bypass"]
        or iptables["dns_redirect"] != iptables_default["dns_redirect"]
    ):
        result["iptables"] = {
            "enable": iptables["enable"],
            "inbound-interface": iptables["inbound_interface"],
            "bypass": list(iptables["bypass"]),
            "dns-redirect": iptables["dns_redirect"],
        }

    if advanced["ss_config"]:
        result["ss-config"] = advanced["ss_config"]
    if advanced["vmess_config"]:
        result["vmess-config"] = advanced["vmess_config"]
    if advanced["tuic_server"]:
        result["tuic-server"] = copy.deepcopy(advanced["tuic_server"])
    if advanced["listeners"]:
        result["listeners"] = copy.deepcopy(advanced["listeners"])
    if advanced["tunnels"]:
        result["tunnels"] = copy.deepcopy(advanced["tunnels"])
    if advanced["sub_rules"]:
        result["sub-rules"] = copy.deepcopy(advanced["sub_rules"])
    android = advanced["clash_for_android"]
    if android["append_system_dns"] or android["ui_subtitle_pattern"]:
        result["clash-for-android"] = {
            "append-system-dns": android["append_system_dns"],
            "ui-subtitle-pattern": android["ui_subtitle_pattern"],
        }
    if advanced["global_client_fingerprint"]:
        result["global-client-fingerprint"] = advanced["global_client_fingerprint"]

    return _prune_empty_values(result)
