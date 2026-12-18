"""服务端订阅抓取：支持自定义 UA、可选出站代理和逐跳重定向校验。"""

from __future__ import annotations

import gzip
import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass
from typing import Any, Dict, Optional


DEFAULT_USER_AGENT = "clash.meta"
DEFAULT_TIMEOUT = 30.0
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


class SubscriptionFetchError(RuntimeError):
    pass


@dataclass
class FetchResult:
    text: str
    status: int
    content_type: str
    final_host: str
    byte_count: int
    subscription_userinfo: Optional[str] = None


@dataclass
class FetchBytesResult:
    data: bytes
    status: int
    content_type: str
    final_host: str
    byte_count: int


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _check_url(url: str, *, allow_private: bool, resolve: bool) -> str:
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        raise SubscriptionFetchError("订阅链接格式无效") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SubscriptionFetchError("只支持 http 或 https 订阅链接")
    if parts.username is not None or parts.password is not None:
        raise SubscriptionFetchError("不支持在订阅链接中携带用户名和密码")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        raise SubscriptionFetchError("订阅链接端口无效") from None

    # 即使走代理也阻止字面量内网 IP；主机名解析交给代理，避免必须本地可达。
    try:
        literal = ipaddress.ip_address(parts.hostname.strip("[]"))
    except ValueError:
        literal = None
    if literal is not None and not allow_private and not literal.is_global:
        raise SubscriptionFetchError("默认禁止访问本机、内网或保留地址")

    if not resolve or allow_private:
        return url
    try:
        infos = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise SubscriptionFetchError("无法解析订阅站点的域名") from None
    for info in infos:
        address = info[4][0].split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if not ip.is_global:
            raise SubscriptionFetchError("默认禁止访问本机、内网或保留地址")
    return url


def _decode_body(data: bytes, headers: Any) -> str:
    encoding = (headers.get("Content-Encoding") or "identity").strip().lower()
    try:
        if encoding == "gzip":
            data = gzip.decompress(data)
        elif encoding == "deflate":
            data = zlib.decompress(data)
        elif encoding not in ("identity", "none", ""):
            raise SubscriptionFetchError(f"订阅站点使用了不支持的压缩格式：{encoding}")
    except (OSError, zlib.error):
        raise SubscriptionFetchError("订阅站点的压缩响应无法解压") from None
    if len(data) > MAX_RESPONSE_BYTES:
        raise SubscriptionFetchError("订阅响应超过 16 MB 上限")

    charset = headers.get_content_charset() or "utf-8"
    try:
        return data.decode(charset)
    except (LookupError, UnicodeDecodeError):
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return data.decode("utf-8", errors="replace")


def fetch_subscription(
    url: str,
    *,
    user_agent: str = DEFAULT_USER_AGENT,
    proxy_url: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_private: bool = False,
    max_redirects: int = 5,
) -> FetchResult:
    """获取订阅正文；proxy_url 为空时强制直连（不读取环境变量代理）。"""

    if proxy_url:
        proxy_handler = urllib.request.ProxyHandler(
            {"http": proxy_url, "https": proxy_url}
        )
    else:
        proxy_handler = urllib.request.ProxyHandler({})
    opener = urllib.request.build_opener(proxy_handler, _NoRedirect())

    current_url = _check_url(
        url,
        allow_private=allow_private,
        resolve=not bool(proxy_url),
    )
    for _ in range(max_redirects + 1):
        request = urllib.request.Request(
            current_url,
            headers={
                "User-Agent": user_agent,
                "Accept": "*/*",
                "Accept-Encoding": "identity",
            },
        )
        try:
            with opener.open(request, timeout=timeout) as response:
                data = response.read(MAX_RESPONSE_BYTES + 1)
                if len(data) > MAX_RESPONSE_BYTES:
                    raise SubscriptionFetchError("订阅响应超过 16 MB 上限")
                text = _decode_body(data, response.headers)
                final_url = response.geturl()
                return FetchResult(
                    text=text,
                    status=getattr(response, "status", 200),
                    content_type=response.headers.get("Content-Type", ""),
                    final_host=urllib.parse.urlsplit(final_url).hostname or "",
                    byte_count=len(data),
                    subscription_userinfo=response.headers.get("Subscription-Userinfo"),
                )
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location")
                if not location:
                    raise SubscriptionFetchError(
                        f"订阅站点返回 HTTP {exc.code}，但没有重定向地址"
                    ) from None
                current_url = urllib.parse.urljoin(current_url, location)
                current_url = _check_url(
                    current_url,
                    allow_private=allow_private,
                    resolve=not bool(proxy_url),
                )
                continue
            raise SubscriptionFetchError(f"订阅站点返回 HTTP {exc.code}") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise SubscriptionFetchError("获取订阅超时") from None
            raise SubscriptionFetchError("订阅站点不可达") from None
        except (TimeoutError, socket.timeout):
            raise SubscriptionFetchError("获取订阅超时") from None
        except OSError:
            raise SubscriptionFetchError("订阅站点连接失败") from None
    raise SubscriptionFetchError("订阅站点重定向层数过多")


def fetch_bytes(
    url: str,
    *,
    user_agent: str = DEFAULT_USER_AGENT,
    proxy_url: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_private: bool = False,
    max_redirects: int = 5,
) -> FetchBytesResult:
    """获取原始字节内容（用于 MRS 等二进制规则集）；默认直连，不读取环境变量代理。"""

    if proxy_url:
        proxy_handler = urllib.request.ProxyHandler(
            {"http": proxy_url, "https": proxy_url}
        )
    else:
        proxy_handler = urllib.request.ProxyHandler({})
    opener = urllib.request.build_opener(proxy_handler, _NoRedirect())

    current_url = _check_url(
        url,
        allow_private=allow_private,
        resolve=not bool(proxy_url),
    )
    for _ in range(max_redirects + 1):
        request = urllib.request.Request(
            current_url,
            headers={
                "User-Agent": user_agent,
                "Accept": "*/*",
                "Accept-Encoding": "identity",
            },
        )
        try:
            with opener.open(request, timeout=timeout) as response:
                data = response.read(MAX_RESPONSE_BYTES + 1)
                if len(data) > MAX_RESPONSE_BYTES:
                    raise SubscriptionFetchError("规则集响应超过 16 MB 上限")
                final_url = response.geturl()
                return FetchBytesResult(
                    data=data,
                    status=getattr(response, "status", 200),
                    content_type=response.headers.get("Content-Type", ""),
                    final_host=urllib.parse.urlsplit(final_url).hostname or "",
                    byte_count=len(data),
                )
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location")
                if not location:
                    raise SubscriptionFetchError(
                        f"规则集站点返回 HTTP {exc.code}，但没有重定向地址"
                    ) from None
                current_url = urllib.parse.urljoin(current_url, location)
                current_url = _check_url(
                    current_url,
                    allow_private=allow_private,
                    resolve=not bool(proxy_url),
                )
                continue
            raise SubscriptionFetchError(f"规则集站点返回 HTTP {exc.code}") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise SubscriptionFetchError("下载规则集超时") from None
            raise SubscriptionFetchError("规则集站点不可达") from None
        except (TimeoutError, socket.timeout):
            raise SubscriptionFetchError("下载规则集超时") from None
        except OSError:
            raise SubscriptionFetchError("规则集站点连接失败") from None
    raise SubscriptionFetchError("规则集站点重定向层数过多")


def validate_proxy_url(proxy_url: str) -> str:
    parts = urllib.parse.urlsplit(proxy_url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("代理地址必须是 http:// 或 https:// 的 URL")
    try:
        parts.port
    except ValueError as exc:
        raise ValueError("代理端口无效") from exc
    return proxy_url


def parse_subscription_userinfo(header: Optional[str]) -> Optional[Dict[str, Any]]:
    """解析 Clash 约定的 Subscription-Userinfo 响应头（流量单位为字节）。"""

    if not header or not isinstance(header, str):
        return None

    def read_number(key: str) -> Optional[int]:
        match = re.search(
            rf"(?:^|[;,\s]){re.escape(key)}\s*=\s*([-+]?\d+(?:\.\d+)?)",
            header,
            re.IGNORECASE,
        )
        if not match:
            return None
        value = match.group(1)
        try:
            return int(float(value))
        except (TypeError, ValueError, OverflowError):
            return None

    upload = read_number("upload")
    download = read_number("download")
    total = read_number("total")
    expire = read_number("expire")
    if all(value is None for value in (upload, download, total, expire)):
        return None
    if expire is not None and expire <= 0:
        expire = None
    return {
        "upload": upload if upload is not None else 0,
        "download": download if download is not None else 0,
        "total": total if total is not None and total >= 0 else None,
        "expire": expire,
    }


def detect_system_proxy() -> Optional[str]:
    """读取当前系统的 http(s) 代理，供“经代理获取订阅”在未显式配置时使用。"""

    try:
        proxies = urllib.request.getproxies()
    except Exception:
        return None
    for key in ("https", "http"):
        raw = proxies.get(key)
        if not raw:
            continue
        candidate = raw if "://" in raw else f"http://{raw}"
        try:
            return validate_proxy_url(candidate)
        except ValueError:
            continue
    return None
