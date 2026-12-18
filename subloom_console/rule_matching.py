"""域名规则匹配的基础实现：域名规范化、domain 规则集解析与自定义域名规则匹配。"""

from __future__ import annotations

import bisect
import io
import ipaddress
import re
import struct
import urllib.parse
from typing import Any, Iterable, List, Sequence, Tuple

import regex as regex_engine
import yaml


MAX_DECOMPRESSED_MRS_BYTES = 64 * 1024 * 1024

# 仅凭一个域名就能判断的 Mihomo 规则类型；其余类型需要 IP、端口、进程等额外信息。
DOMAIN_RULE_TYPES = {
    "DOMAIN",
    "DOMAIN-SUFFIX",
    "DOMAIN-KEYWORD",
    "DOMAIN-WILDCARD",
    "DOMAIN-REGEX",
}

_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?$")


class DomainMatchError(ValueError):
    """域名输入或域名规则格式错误。"""


def normalize_test_domain(raw: Any) -> str:
    """接受域名或 URL，返回用于匹配的 ASCII 小写域名。"""

    text = str(raw or "").strip()
    if not text:
        raise DomainMatchError("请输入要测试的域名")
    if len(text) > 2048:
        raise DomainMatchError("输入内容过长，请输入一个域名")
    try:
        parsed = urllib.parse.urlsplit(text if "://" in text else "//" + text)
    except ValueError:
        raise DomainMatchError("域名格式无效，请输入例如 www.google.com") from None
    host = parsed.hostname
    if not host:
        raise DomainMatchError("域名格式无效，请输入例如 www.google.com")
    host = host.strip().rstrip(".").lower()
    if not host:
        raise DomainMatchError("请输入要测试的域名")
    if any(character.isspace() for character in host) or any(
        character in host for character in "*/\\:"
    ):
        raise DomainMatchError("请输入具体域名，不支持通配符、路径或空格")
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        pass
    else:
        raise DomainMatchError("请输入域名而不是 IP 地址")
    try:
        if any(ord(character) > 127 for character in host):
            host = host.encode("idna").decode("ascii")
    except UnicodeError:
        raise DomainMatchError("域名格式无效") from None
    if len(host) > 253:
        raise DomainMatchError("域名过长（最多 253 个字符）")
    for label in host.split("."):
        if not _DOMAIN_LABEL_RE.fullmatch(label):
            raise DomainMatchError("域名格式无效，请输入例如 www.google.com")
    return host


def wildcard_match(pattern: str, text: str) -> bool:
    """Mihomo DOMAIN-WILDCARD 语义：``*`` 匹配任意字符，``?`` 匹配单个字符。"""

    pattern_index = text_index = 0
    star_index = -1
    star_text_index = 0
    while text_index < len(text):
        if pattern_index < len(pattern) and (
            pattern[pattern_index] == "?" or pattern[pattern_index] == text[text_index]
        ):
            pattern_index += 1
            text_index += 1
        elif pattern_index < len(pattern) and pattern[pattern_index] == "*":
            star_index = pattern_index
            star_text_index = text_index
            pattern_index += 1
        elif star_index != -1:
            pattern_index = star_index + 1
            star_text_index += 1
            text_index = star_text_index
        else:
            return False
    while pattern_index < len(pattern) and pattern[pattern_index] == "*":
        pattern_index += 1
    return pattern_index == len(pattern)


class DomainPatterns:
    """domain behavior 规则集的匹配器。

    ``exact`` 精确匹配域名；``suffix`` 只匹配子域名；其余带 ``*`` 的模式以标签为单位
    匹配（MRS 的 domain set 中 ``*`` 代表一个完整域名标签）。
    """

    __slots__ = ("exact", "suffix", "wildcards")

    def __init__(self) -> None:
        self.exact = set()
        self.suffix = set()
        self.wildcards: List[Tuple[Tuple[str, ...], bool]] = []

    def add(self, raw_pattern: Any) -> None:
        pattern = str(raw_pattern or "").strip().lower()
        if not pattern or pattern.startswith("#"):
            return
        pattern = pattern.rstrip(".")
        if not pattern or any(character.isspace() for character in pattern):
            return
        if "/" in pattern or "\\" in pattern or "@" in pattern:
            return
        if pattern.startswith("+."):
            base = pattern[2:]
            if not base:
                return
            self._add_base(base, exact=True, suffix=True)
            return
        suffix_only = pattern.startswith(".")
        if suffix_only:
            pattern = pattern[1:]
            if not pattern:
                return
        self._add_base(pattern, exact=not suffix_only, suffix=suffix_only)

    def _add_base(self, base: str, *, exact: bool, suffix: bool) -> None:
        if "*" in base:
            labels = tuple(base.split("."))
            if exact:
                self.wildcards.append((labels, False))
            if suffix:
                self.wildcards.append((labels, True))
            return
        if exact:
            self.exact.add(base)
        if suffix:
            self.suffix.add(base)

    def matches(self, domain: str) -> bool:
        domain = domain.lower()
        if domain in self.exact:
            return True
        if self.suffix:
            labels = domain.split(".")
            for index in range(1, len(labels)):
                if ".".join(labels[index:]) in self.suffix:
                    return True
        if self.wildcards:
            labels = domain.split(".")
            for pattern_labels, suffix_only in self.wildcards:
                pattern_len = len(pattern_labels)
                if suffix_only:
                    if len(labels) <= pattern_len:
                        continue
                    target = labels[-pattern_len:]
                else:
                    if len(labels) != pattern_len:
                        continue
                    target = labels
                if all(
                    part == "*" or part == label
                    for part, label in zip(pattern_labels, target)
                ):
                    return True
        return False


def compile_domain_patterns(patterns: Iterable[Any]) -> DomainPatterns:
    matcher = DomainPatterns()
    for pattern in patterns:
        matcher.add(pattern)
    return matcher


def _text_patterns(data: bytes) -> List[str]:
    text = data.decode("utf-8-sig", errors="replace")
    patterns: List[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
        if line:
            patterns.append(line)
    return patterns


def _yaml_domain_patterns(data: bytes) -> List[str]:
    text = data.decode("utf-8-sig", errors="replace")
    try:
        document = yaml.safe_load(text)
    except Exception as exc:
        raise ValueError(f"YAML 解析失败：{str(exc).splitlines()[0]}") from None
    if not isinstance(document, dict) or not isinstance(document.get("payload"), list):
        raise ValueError("YAML 规则集缺少 payload 列表")
    patterns: List[str] = []
    for item in document["payload"]:
        if isinstance(item, str) and item.strip():
            patterns.append(item.strip())
    return patterns


def _read_mrs_i64(data: bytes, offset: int) -> Tuple[int, int]:
    if offset + 8 > len(data):
        raise ValueError("MRS 规则集数据不完整")
    return struct.unpack_from(">q", data, offset)[0], offset + 8


def _mrs_select_one(words: Sequence[int], prefix: Sequence[int], index: int) -> int:
    """返回位图中第 index 个（从 0 开始）置位 bit 的位置。"""

    word_index = bisect.bisect_right(prefix, index) - 1
    if word_index < 0:
        word_index = 0
    remaining = index - prefix[word_index]
    word = words[word_index]
    while remaining > 0:
        if not word:
            raise ValueError("MRS 规则集位图损坏")
        word &= word - 1
        remaining -= 1
    if not word:
        raise ValueError("MRS 规则集位图损坏")
    lowest = word & -word
    return word_index * 64 + lowest.bit_length() - 1


def decode_mrs_domain_patterns(data: bytes) -> List[str]:
    """解析 Mihomo MRS v1 的 domain 规则集，返回 domain set 中的原始模式。

    格式参考 Mihomo ``rules/provider/mrs_reader.go`` 与
    ``component/trie/domain_set_bin.go``：文件本身是 zstd 帧，解压后的头部为
    ``MRS\\x01`` + behavior(0=domain) + count + extra，随后是 succinct trie。
    """

    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("MRS 规则集为空")
    try:
        import zstandard
    except ImportError:
        raise ValueError("服务端缺少 zstandard 依赖，无法解析 MRS 规则集") from None
    try:
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(bytes(data))) as reader:
            payload = reader.read(MAX_DECOMPRESSED_MRS_BYTES + 1)
    except Exception as exc:
        raise ValueError(f"MRS 规则集解压失败：{str(exc).splitlines()[0]}") from None
    if len(payload) > MAX_DECOMPRESSED_MRS_BYTES:
        raise ValueError("MRS 规则集解压后体积过大")
    if len(payload) < 21 or payload[:4] != b"MRS\x01":
        raise ValueError("不是有效的 MRS v1 规则集")
    behavior = payload[4]
    if behavior != 0:
        raise ValueError("MRS 规则集不是 domain 类型（behavior 非 domain）")
    _count, offset = _read_mrs_i64(payload, 5)
    extra_length, offset = _read_mrs_i64(payload, 13)
    if extra_length < 0 or offset + extra_length > len(payload):
        raise ValueError("MRS 规则集头部扩展区无效")
    offset += extra_length
    if offset >= len(payload) or payload[offset] != 1:
        raise ValueError("MRS 规则集 domain set 版本无效")
    offset += 1

    leaves_count, offset = _read_mrs_i64(payload, offset)
    if leaves_count < 1 or offset + leaves_count * 8 > len(payload):
        raise ValueError("MRS 规则集 leaves 区域无效")
    leaves = struct.unpack_from(f">{leaves_count}Q", payload, offset)
    offset += leaves_count * 8

    bitmap_count, offset = _read_mrs_i64(payload, offset)
    if bitmap_count < 1 or offset + bitmap_count * 8 > len(payload):
        raise ValueError("MRS 规则集 label bitmap 区域无效")
    bitmap = struct.unpack_from(f">{bitmap_count}Q", payload, offset)
    offset += bitmap_count * 8

    labels_count, offset = _read_mrs_i64(payload, offset)
    if labels_count < 0 or offset + labels_count > len(payload):
        raise ValueError("MRS 规则集 labels 区域无效")
    labels = payload[offset : offset + labels_count]

    leaf_nodes = set()
    for word_index, word in enumerate(leaves):
        while word:
            lowest = word & -word
            leaf_nodes.add(word_index * 64 + lowest.bit_length() - 1)
            word -= lowest

    prefix: List[int] = []
    total = 0
    for word in bitmap:
        prefix.append(total)
        total += bin(word).count("1")

    internal_keys: List[bytes] = []
    current = bytearray()

    def traverse(node: int, bitmap_index: int) -> None:
        if node in leaf_nodes:
            internal_keys.append(bytes(current))
        while True:
            if (bitmap[bitmap_index >> 6] >> (bitmap_index & 63)) & 1:
                return
            current.append(labels[bitmap_index - node])
            next_node = bitmap_index - node + 1
            next_bitmap = _mrs_select_one(bitmap, prefix, next_node - 1) + 1
            traverse(next_node, next_bitmap)
            current.pop()
            bitmap_index += 1

    traverse(0, 0)

    patterns: List[str] = []
    for internal in internal_keys:
        text = internal.decode("utf-8", errors="replace")
        if text.endswith("+"):
            text = text[:-1]
        if text:
            patterns.append(text[::-1])
    return patterns


def parse_domain_rule_set(format_: str, data: bytes) -> DomainPatterns:
    """把 domain behavior 的规则集内容（mrs/yaml/text）解析为匹配器。"""

    fmt = str(format_ or "").lower()
    if fmt == "mrs":
        patterns = decode_mrs_domain_patterns(data)
    elif fmt == "yaml":
        patterns = _yaml_domain_patterns(data)
    elif fmt == "text":
        patterns = _text_patterns(data)
    else:
        raise ValueError(f"不支持的规则集格式：{fmt or '（空）'}")
    return compile_domain_patterns(patterns)


def match_domain_rule(rule_type: str, value: str, domain: str) -> bool:
    """按 Mihomo 语义匹配只依赖域名的自定义规则类型。"""

    kind = str(rule_type or "").upper()
    raw = str(value or "")
    domain = domain.lower()
    if kind == "DOMAIN":
        return domain == raw.lower().rstrip(".")
    if kind == "DOMAIN-SUFFIX":
        suffix = raw.lower().lstrip(".").rstrip(".")
        return bool(suffix) and (domain == suffix or domain.endswith("." + suffix))
    if kind == "DOMAIN-KEYWORD":
        keyword = raw.lower()
        return bool(keyword) and keyword in domain
    if kind == "DOMAIN-WILDCARD":
        return wildcard_match(raw.lower(), domain)
    if kind == "DOMAIN-REGEX":
        try:
            return regex_engine.search(raw, domain, regex_engine.IGNORECASE) is not None
        except regex_engine.error as exc:
            raise DomainMatchError(f"DOMAIN-REGEX 无效：{exc}") from None
    raise ValueError(f"不是仅依赖域名的规则类型：{kind}")
