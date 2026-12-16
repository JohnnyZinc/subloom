#!/usr/bin/env python3
"""从 Clash/Mihomo 订阅中提取代理节点和需要补充的 DNS 例外。

输入是一个返回完整 Clash/Mihomo YAML 的订阅链接。输出是一份可直接解析的
YAML 片段，包含：

- proxies: 原订阅中的节点条目（不重命名、不过滤）；
- dns.proxy-server-nameserver-policy: 仅匹配节点 server 域名的 DNS 策略。

目标共享配置必须已经设置非空的 dns.proxy-server-nameserver，这个策略才会
对节点域名解析生效。
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


DEFAULT_USER_AGENT = "clash.meta/1.19.35"
DEFAULT_TIMEOUT = 30.0
MAX_RESPONSE_BYTES = 16 * 1024 * 1024

DNS_POLICY_FIELD = "proxy-server-nameserver-policy"
DEDICATED_RESOLVER_FIELD = "proxy-server-nameserver"


class SubscriptionError(RuntimeError):
    """订阅获取或解析失败。错误消息不包含订阅 URL 或节点凭据。"""


@dataclass
class ExtractionResult:
    proxies: List[Any]
    policy: Dict[str, List[str]] = field(default_factory=dict)
    source_field: Optional[str] = None
    node_domains: List[str] = field(default_factory=list)
    covered_domains: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def uncovered_domains(self) -> List[str]:
        covered = set(self.covered_domains)
        return [domain for domain in self.node_domains if domain not in covered]


def fetch_subscription(
    url: str,
    *,
    user_agent: str = DEFAULT_USER_AGENT,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> bytes:
    """以 Clash/Mihomo 的 User-Agent 获取订阅响应体。"""

    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise SubscriptionError("订阅链接必须是 http 或 https URL")
    if timeout <= 0:
        raise SubscriptionError("超时时间必须大于 0")

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept-Encoding": "identity",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        raise SubscriptionError(f"抓取订阅失败：HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, TimeoutError):
            raise SubscriptionError("抓取订阅超时") from None
        raise SubscriptionError("抓取订阅失败：网络请求错误") from None
    except TimeoutError:
        raise SubscriptionError("抓取订阅超时") from None
    except OSError:
        raise SubscriptionError("抓取订阅失败：网络连接错误") from None

    if len(data) > max_bytes:
        raise SubscriptionError(f"订阅响应超过 {max_bytes} 字节上限")
    return data


def load_document(payload: bytes) -> Mapping[str, Any]:
    """把响应体解析成 Clash/Mihomo YAML 对象。"""

    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SubscriptionError("订阅响应不是 UTF-8 文本") from None

    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"（第 {mark.line + 1} 行）" if mark is not None else ""
        # 不输出异常原文，避免把 YAML 中的凭据写进日志。
        raise SubscriptionError(f"订阅响应不是有效的 YAML{where}") from None

    if not isinstance(document, Mapping):
        raise SubscriptionError("订阅响应不是 Clash/Mihomo YAML 对象")

    proxies = document.get("proxies")
    if proxies is None and document.get("proxy-providers"):
        raise SubscriptionError(
            "该订阅只包含 proxy-providers；当前脚本只支持内联 proxies 的完整配置"
        )
    if not isinstance(proxies, list) or not proxies:
        raise SubscriptionError("订阅响应中没有可用的 proxies 列表")
    return document


def _normalize_domain(value: str) -> str:
    return value.strip().rstrip(".").lower()


def is_ip_literal(value: str) -> bool:
    """判断 server 是否为 IPv4/IPv6 字面量（无需 DNS 解析）。"""

    candidate = value.strip()
    if candidate.startswith("[") and candidate.endswith("]"):
        candidate = candidate[1:-1]
    candidate = candidate.split("%", 1)[0]
    try:
        ipaddress.ip_address(candidate)
        return True
    except ValueError:
        return False


def collect_node_domains(proxies: Sequence[Any]) -> List[str]:
    """收集 proxies[].server 中需要 DNS 解析的唯一域名。"""

    domains = set()
    for entry in proxies:
        if not isinstance(entry, Mapping):
            continue
        server = entry.get("server")
        if not isinstance(server, str):
            continue
        server = server.strip()
        if not server or is_ip_literal(server):
            continue
        domain = _normalize_domain(server)
        if domain:
            domains.add(domain)
    return sorted(domains)


def _is_dynamic_policy_key(key: str) -> bool:
    lowered = key.strip().lower()
    return lowered.startswith("geosite:") or lowered.startswith("rule-set:")


def match_domain_policy_key(host: str, key: str) -> bool:
    """按 Mihomo 的域名通配符语义判断 policy key 是否匹配 host。

    支持：
      - 精确域名；
      - ``+.example.com``：匹配 example.com 及所有层级子域；
      - ``*.example.com``：只匹配一级子域；
      - ``.example.com``：匹配子域但不匹配裸域；
      - 其它包含 ``*`` 的模式：每个 ``*`` 只匹配一级标签。

    ``geosite:`` 和 ``rule-set:`` 需要额外规则数据，本函数不处理。
    """

    host = _normalize_domain(host)
    key = _normalize_domain(key)
    if not host or not key or _is_dynamic_policy_key(key):
        return False

    if key.startswith("+."):
        suffix = key[2:]
        return bool(suffix) and (host == suffix or host.endswith("." + suffix))
    if key.startswith("*."):
        suffix = key[2:]
        if not suffix or not host.endswith("." + suffix):
            return False
        label = host[: -(len(suffix) + 1)]
        return bool(label) and "." not in label
    if key.startswith("."):
        suffix = key[1:]
        return (
            bool(suffix)
            and host != suffix
            and host.endswith("." + suffix)
        )
    if "*" in key:
        pattern = "^" + "[^.]+".join(re.escape(part) for part in key.split("*")) + "$"
        return re.match(pattern, host) is not None
    return host == key


def _has_values(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, Mapping)):
        return bool(value)
    return bool(value)


def _normalize_resolvers(value: Any) -> List[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def extract_from_document(document: Mapping[str, Any]) -> ExtractionResult:
    """提取节点和节点域名 DNS 策略。

    与 Mihomo 的解析路径保持一致：

    - ``proxy-server-nameserver`` 非空时，节点域名只使用
      ``proxy-server-nameserver-policy`` + ``proxy-server-nameserver``；
    - 它为空或不存在时，节点域名才跟随 ``nameserver-policy`` 等普通解析配置。

    输出统一把匹配到的策略放进 ``proxy-server-nameserver-policy``。
    """

    proxies = document.get("proxies")
    if not isinstance(proxies, list) or not proxies:
        raise SubscriptionError("订阅响应中没有可用的 proxies 列表")
    for index, entry in enumerate(proxies, start=1):
        if not isinstance(entry, Mapping):
            raise SubscriptionError(f"proxies 第 {index} 项不是对象")

    node_domains = collect_node_domains(proxies)
    result = ExtractionResult(proxies=proxies, node_domains=node_domains)
    if not node_domains:
        return result

    dns = document.get("dns")
    if not isinstance(dns, Mapping):
        return result

    dedicated_resolver = dns.get(DEDICATED_RESOLVER_FIELD)
    uses_dedicated_resolver = _has_values(dedicated_resolver)
    policy_field = (
        DNS_POLICY_FIELD if uses_dedicated_resolver else "nameserver-policy"
    )
    result.source_field = f"dns.{policy_field}"

    raw_policy = dns.get(policy_field)
    if raw_policy is None:
        raw_policy = {}
    if not isinstance(raw_policy, Mapping):
        result.warnings.append(f"{result.source_field} 不是映射，已忽略")
        return result

    dynamic_keys: List[str] = []
    for key in raw_policy.keys():
        if not isinstance(key, str):
            continue
        if _is_dynamic_policy_key(key):
            dynamic_keys.append(key)
    if dynamic_keys:
        result.warnings.append(
            "存在未展开的规则集键（geosite/rule-set）："
            + ", ".join(dynamic_keys)
            + "；提取结果可能不完整，请人工复核"
        )

    # 按 Mihomo 的“首个匹配项生效”语义，为每个域名找出第一个匹配的 key。
    selected_keys = set()
    for domain in node_domains:
        for key in raw_policy.keys():
            if not isinstance(key, str) or _is_dynamic_policy_key(key):
                continue
            if match_domain_policy_key(domain, key):
                selected_keys.add(key)
                result.covered_domains.append(domain)
                break

    for key, value in raw_policy.items():
        if key not in selected_keys:
            continue
        resolvers = _normalize_resolvers(value)
        if not resolvers:
            result.warnings.append(f"{result.source_field}[{key!r}] 的值无效，已跳过")
            continue
        result.policy[str(key)] = resolvers
        if any("#" in resolver for resolver in resolvers):
            result.warnings.append(
                f"{result.source_field}[{key!r}] 含有 '#...' 出口指定；"
                "已原样保留，请确认目标配置存在对应策略组"
            )

    if uses_dedicated_resolver and result.uncovered_domains:
        result.warnings.append(
            "源配置设置了 proxy-server-nameserver；未匹配专用策略的节点域名"
            "原本使用该解析器，本脚本未迁移这个默认解析器"
        )

    return result


def render_fragment(result: ExtractionResult) -> str:
    """把提取结果渲染成可直接合并的 YAML 片段。"""

    document = {
        "proxies": result.proxies,
        "dns": {DNS_POLICY_FIELD: result.policy},
    }
    body = yaml.safe_dump(
        document,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=4096,
    )
    header = (
        "# 由 extract_subscription.py 生成；包含节点凭据，请勿公开。\n"
        "# proxy-server-nameserver-policy 仅在目标 dns.proxy-server-nameserver 非空时生效。\n"
    )
    return header + body


def _write_output(path: str, text: str) -> None:
    if path == "-":
        sys.stdout.write(text)
        return
    output = Path(path)
    if output.parent != Path("."):
        output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(output), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(str(output), 0o600)


def _print_summary(result: ExtractionResult, host: str) -> None:
    stderr = sys.stderr
    print(f"来源主机: {host}", file=stderr)
    print(f"提取代理条目: {len(result.proxies)}", file=stderr)
    print(
        f"节点服务器域名: {len(result.node_domains)}（{', '.join(result.node_domains) or '无'}）",
        file=stderr,
    )
    covered = len(result.covered_domains)
    total = len(result.node_domains)
    if result.policy:
        print(
            f"DNS 补充: {len(result.policy)} 条策略，覆盖 {covered}/{total} 个节点域名"
            f"（来源 {result.source_field}）",
            file=stderr,
        )
    elif result.node_domains:
        print(
            f"DNS 补充: 无（未找到匹配的节点域名策略；{result.source_field or '无 DNS 配置'}）",
            file=stderr,
        )
    else:
        print("DNS 补充: 无（节点 server 均为 IP 或未提供 server）", file=stderr)
    if result.uncovered_domains:
        print(
            "未匹配策略的节点域名: " + ", ".join(result.uncovered_domains),
            file=stderr,
        )
    for warning in result.warnings:
        print(f"警告: {warning}", file=stderr)
    print("输出包含节点凭据，请妥善保管。", file=stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="从 Clash/Mihomo 订阅提取节点和待补充的节点域名 DNS 策略。"
    )
    parser.add_argument("url", help="返回完整 Clash/Mihomo YAML 的订阅链接")
    parser.add_argument(
        "-o",
        "--output",
        default="-",
        help="输出 YAML 文件路径；'-' 表示标准输出（默认）",
    )
    parser.add_argument(
        "--user-agent",
        default=DEFAULT_USER_AGENT,
        help=f"请求订阅使用的 User-Agent（默认 {DEFAULT_USER_AGENT}）",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"网络超时秒数（默认 {DEFAULT_TIMEOUT:g}）",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        payload = fetch_subscription(
            args.url, user_agent=args.user_agent, timeout=args.timeout
        )
        document = load_document(payload)
        result = extract_from_document(document)
        output = render_fragment(result)
        _write_output(args.output, output)
    except SubscriptionError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0

    host = urllib.parse.urlsplit(args.url).hostname or "<unknown>"
    _print_summary(result, host)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
