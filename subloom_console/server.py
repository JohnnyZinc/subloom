"""Subloom 控制台 HTTP 服务：认证 API、订阅/节点 API 和静态前端。"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import socket
import sys
import time
import traceback
import urllib.parse
from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

from . import __version__, app_settings, auth, db
from .fetcher import (
    DEFAULT_TIMEOUT,
    SubscriptionFetchError,
    validate_proxy_url,
)
from . import subscriptions as subscriptions_service
from . import policies as policies_service
from . import domain_test as domain_test_service
from . import base_configs as base_configs_service
from .base_configs import BaseConfigError
from . import deliveries as deliveries_service
from .deliveries import DeliveryError
from .domain_test import DomainTestError
from .policies import PolicyServiceError
from .rule_catalog_sync import start_rule_catalog_sync_scheduler
from .subscription_sync_scheduler import start_subscription_sync_scheduler
from .subscriptions import SubscriptionServiceError


ROOT_DIR = Path(__file__).resolve().parent.parent
CONSOLE_DIR = ROOT_DIR / "console"
COOKIE_NAME = "subloom_session"
MAX_JSON_BODY = 512 * 1024
SUBSCRIPTION_ITEM_RE = re.compile(r"^/api/subscriptions/(\d+)$")
SUBSCRIPTION_SYNC_RE = re.compile(r"^/api/subscriptions/(\d+)/sync$")
SUBSCRIPTION_DEDUPE_RE = re.compile(r"^/api/subscriptions/(\d+)/dedupe$")
POLICY_ITEM_RE = re.compile(r"^/api/policies/(\d+)$")
RULE_SET_ITEM_RE = re.compile(r"^/api/rule-sets/(\d+)$")
BASE_CONFIG_ITEM_RE = re.compile(r"^/api/base-configs/(\d+)$")
DELIVERY_ITEM_RE = re.compile(r"^/api/deliveries/(\d+)$")
DELIVERY_PREVIEW_RE = re.compile(r"^/api/deliveries/(\d+)/preview$")
DELIVERY_TOKEN_RE = re.compile(r"^/sub/([A-Za-z0-9_-]{16,128})$")

mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


@dataclass
class ServerConfig:
    db_path: Path
    fetch_proxy: Optional[str]
    timeout: float
    allow_private_targets: bool


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class ConsoleHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = f"Subloom/{__version__}"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(CONSOLE_DIR), **kwargs)

    @property
    def config(self) -> ServerConfig:
        return self.server.config  # type: ignore[attr-defined]

    def log_message(self, format, *args):
        # 不记录请求路径/查询串，避免订阅 token 进入日志。
        return

    # ---------- response helpers ----------

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        super().end_headers()

    def _send_json(
        self,
        status: int,
        payload: Dict[str, Any],
        extra_headers: Optional[list] = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for key, value in extra_headers or []:
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _api_error(self, status: int, message: str) -> None:
        self._send_json(status, {"ok": False, "error": message})

    def _serve_public_delivery(self, path: str) -> None:
        match = DELIVERY_TOKEN_RE.fullmatch(path)
        if not match:
            self._send_json(404, {"ok": False, "error": "订阅不存在"})
            return
        try:
            generated = deliveries_service.generate_delivery_by_token(
                self.config.db_path, match.group(1)
            )
        except DeliveryError as exc:
            self._send_json(exc.status, {"ok": False, "error": exc.message})
            return
        body = generated["yaml"].encode("utf-8")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        if "download" in query:
            disposition = "attachment"
            filename = f"subloom-{match.group(1)[:8]}.yaml"
        else:
            disposition = "inline"
            filename = "subloom.yaml"
        self.send_response(200)
        self.send_header("Content-Type", "text/yaml; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Disposition", f'{disposition}; filename="{filename}"'
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        content_type = self.headers.get("Content-Type", "")
        if content_type.split(";", 1)[0].strip().lower() != "application/json":
            raise ApiError(415, "请求必须是 application/json")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ApiError(400, "Content-Length 无效") from None
        if length <= 0:
            raise ApiError(400, "请求体为空")
        if length > MAX_JSON_BODY:
            raise ApiError(413, "请求体过大")
        raw = self.rfile.read(length)
        self._body_consumed = True
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "请求 JSON 无效") from None
        if not isinstance(data, dict):
            raise ApiError(400, "请求体必须是 JSON 对象")
        return data

    def _discard_body(self) -> None:
        """始终排空 HTTP/1.1 keep-alive 请求体，避免污染下一条请求。"""

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.close_connection = True
            return
        if length <= 0:
            return
        if length > MAX_JSON_BODY:
            self.close_connection = True
            return
        try:
            self.rfile.read(length)
        except OSError:
            self.close_connection = True

    def _check_origin(self) -> None:
        origin = self.headers.get("Origin")
        if not origin:
            return
        try:
            origin_host = urllib.parse.urlsplit(origin).netloc.lower()
        except ValueError:
            origin_host = ""
        request_host = self.headers.get("Host", "").lower()
        if not origin_host or origin_host != request_host:
            raise ApiError(403, "跨站请求被拒绝")

    # ---------- session helpers ----------

    def _token(self) -> Optional[str]:
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(raw)
        except CookieError:
            return None
        morsel = cookie.get(COOKIE_NAME)
        return morsel.value if morsel is not None else None

    def _current_user(self) -> Optional[Dict[str, Any]]:
        return auth.session_user(self.config.db_path, self._token())

    def _require_user(self) -> Dict[str, Any]:
        user = self._current_user()
        if user is None:
            raise ApiError(401, "登录已过期，请重新登录")
        return user

    def _effective_fetch_proxy(self) -> Optional[str]:
        return app_settings.resolve_fetch_proxy(
            self.config.db_path, self.config.fetch_proxy
        )

    def _session_cookie(self, token: str, max_age: int) -> str:
        return (
            f"{COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Strict; "
            f"Max-Age={max_age}"
        )

    # ---------- routing ----------

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/sub/"):
            self._serve_public_delivery(path)
            return
        if path == "/api" or path.startswith("/api/"):
            self._handle_api("GET", path)
            return
        super().do_GET()

    def do_HEAD(self):
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/sub/"):
            self._serve_public_delivery(path)
            return
        super().do_HEAD()

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api" or path.startswith("/api/"):
            self._handle_api("POST", path)
            return
        self.send_error(405)

    def do_PUT(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api" or path.startswith("/api/"):
            self._handle_api("PUT", path)
            return
        self.send_error(405)

    def do_DELETE(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api" or path.startswith("/api/"):
            self._handle_api("DELETE", path)
            return
        self.send_error(405)

    def _handle_api(self, method: str, path: str) -> None:
        self._body_consumed = False
        try:
            self._route_api(method, path)
        except ApiError as exc:
            self._api_error(exc.status, exc.message)
        except SubscriptionServiceError as exc:
            self._api_error(exc.status, exc.message)
        except PolicyServiceError as exc:
            self._api_error(exc.status, exc.message)
        except BaseConfigError as exc:
            self._api_error(exc.status, exc.message)
        except DeliveryError as exc:
            self._api_error(exc.status, exc.message)
        except DomainTestError as exc:
            self._api_error(exc.status, exc.message)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._api_error(500, "服务器内部错误")
        finally:
            if method in ("POST", "PUT", "DELETE") and not self._body_consumed:
                self._discard_body()

    def _route_api(self, method: str, path: str) -> None:
        if method == "GET":
            if path == "/api/health":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "service": "subloom-console",
                        "version": __version__,
                    },
                )
                return
            if path == "/api/auth/me":
                user = self._require_user()
                self._send_json(200, {"ok": True, "user": user})
                return
            if path == "/api/meta":
                self._require_user()
                proxy_info = app_settings.get_proxy_info(
                    self.config.db_path, self.config.fetch_proxy
                )
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "version": __version__,
                        "fetch_proxy_configured": proxy_info["configured"],
                        "fetch_proxy_source": proxy_info["source"],
                    },
                )
                return
            if path == "/api/settings":
                self._require_user()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "settings": {
                            "proxy": app_settings.get_proxy_info(
                                self.config.db_path, self.config.fetch_proxy
                            ),
                            "subscription_sync": app_settings.get_sync_state(
                                self.config.db_path
                            ),
                        },
                    },
                )
                return
            if path == "/api/subscriptions":
                self._require_user()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "subscriptions": subscriptions_service.list_subscriptions(
                            self.config.db_path
                        ),
                    },
                )
                return
            if path == "/api/nodes":
                self._require_user()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "nodes": subscriptions_service.list_nodes(
                            self.config.db_path
                        ),
                    },
                )
                return
            if path == "/api/policies":
                self._require_user()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "policies": policies_service.list_policies(
                            self.config.db_path
                        ),
                    },
                )
                return
            if path == "/api/policy-templates":
                self._require_user()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "templates": policies_service.list_policy_templates(),
                    },
                )
                return
            if path == "/api/rule-sets":
                self._require_user()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "rule_sets": policies_service.list_rule_sets(
                            self.config.db_path
                        ),
                    },
                )
                return
            if path == "/api/base-configs":
                self._require_user()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "base_configs": base_configs_service.list_base_configs(
                            self.config.db_path
                        ),
                    },
                )
                return
            if path == "/api/base-configs/default":
                self._require_user()
                self._send_json(
                    200,
                    {"ok": True, "config": base_configs_service.default_config()},
                )
                return
            match = BASE_CONFIG_ITEM_RE.fullmatch(path)
            if match:
                self._require_user()
                config = base_configs_service.get_base_config(
                    self.config.db_path, int(match.group(1))
                )
                self._send_json(200, {"ok": True, "base_config": config})
                return
            if path == "/api/deliveries":
                self._require_user()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "deliveries": deliveries_service.list_deliveries(
                            self.config.db_path
                        ),
                    },
                )
                return
            match = DELIVERY_PREVIEW_RE.fullmatch(path)
            if match:
                self._require_user()
                preview = deliveries_service.preview_delivery(
                    self.config.db_path, int(match.group(1))
                )
                self._send_json(200, {"ok": True, **preview})
                return
            match = DELIVERY_ITEM_RE.fullmatch(path)
            if match:
                self._require_user()
                delivery = deliveries_service.get_delivery(
                    self.config.db_path, int(match.group(1))
                )
                self._send_json(200, {"ok": True, "delivery": delivery})
                return
            match = POLICY_ITEM_RE.fullmatch(path)
            if match:
                self._require_user()
                detail = policies_service.get_policy_detail(
                    self.config.db_path, int(match.group(1))
                )
                self._send_json(200, {"ok": True, **detail})
                return
            raise ApiError(404, "API 路径不存在")

        self._check_origin()

        if method == "POST":
            if path == "/api/auth/login":
                self._login()
                return
            if path == "/api/auth/logout":
                token = self._token()
                if token:
                    auth.delete_session(self.config.db_path, token)
                self._send_json(
                    200,
                    {"ok": True},
                    extra_headers=[
                        (
                            "Set-Cookie",
                            f"{COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0",
                        )
                    ],
                )
                return

            self._require_user()
            if path == "/api/subscriptions":
                payload = self._read_json()
                subscription = subscriptions_service.create_subscription(
                    self.config.db_path,
                    payload,
                    fetch_proxy=self._effective_fetch_proxy(),
                    timeout=self.config.timeout,
                    allow_private=self.config.allow_private_targets,
                )
                self._send_json(
                    201,
                    {"ok": True, "subscription": subscription},
                )
                return
            if path == "/api/subscriptions/sync-all":
                subscriptions = subscriptions_service.sync_all_subscriptions(
                    self.config.db_path,
                    fetch_proxy=self._effective_fetch_proxy(),
                    timeout=self.config.timeout,
                    allow_private=self.config.allow_private_targets,
                )
                self._send_json(200, {"ok": True, "subscriptions": subscriptions})
                return
            if path == "/api/policies":
                payload = self._read_json()
                detail = policies_service.create_policy(
                    self.config.db_path, payload
                )
                self._send_json(201, {"ok": True, **detail})
                return
            if path == "/api/policies/domain-test":
                payload = self._read_json()
                result = domain_test_service.test_policy_domain(
                    self.config.db_path,
                    payload.get("policy"),
                    payload.get("domain"),
                    proxy_url=self._effective_fetch_proxy(),
                    timeout=min(float(self.config.timeout), 12.0),
                    allow_private=self.config.allow_private_targets,
                )
                self._send_json(200, {"ok": True, **result})
                return
            if path == "/api/base-configs":
                payload = self._read_json()
                config = base_configs_service.create_base_config(
                    self.config.db_path, payload
                )
                self._send_json(201, {"ok": True, "base_config": config})
                return
            if path == "/api/deliveries":
                payload = self._read_json()
                delivery = deliveries_service.create_delivery(
                    self.config.db_path, payload
                )
                self._send_json(201, {"ok": True, "delivery": delivery})
                return
            if path == "/api/rule-sets":
                payload = self._read_json()
                rule_set = policies_service.create_rule_set(
                    self.config.db_path, payload
                )
                self._send_json(201, {"ok": True, "rule_set": rule_set})
                return
            match = SUBSCRIPTION_DEDUPE_RE.fullmatch(path)
            if match:
                subscription = subscriptions_service.dedupe_subscription(
                    self.config.db_path,
                    int(match.group(1)),
                    fetch_proxy=self._effective_fetch_proxy(),
                    timeout=self.config.timeout,
                    allow_private=self.config.allow_private_targets,
                )
                self._send_json(200, {"ok": True, "subscription": subscription})
                return
            match = SUBSCRIPTION_SYNC_RE.fullmatch(path)
            if match:
                subscription = subscriptions_service.sync_subscription(
                    self.config.db_path,
                    int(match.group(1)),
                    fetch_proxy=self._effective_fetch_proxy(),
                    timeout=self.config.timeout,
                    allow_private=self.config.allow_private_targets,
                )
                self._send_json(200, {"ok": True, "subscription": subscription})
                return
            raise ApiError(404, "API 路径不存在")

        if method == "PUT":
            user = self._require_user()
            if path == "/api/auth/account":
                payload = self._read_json()
                current_password = payload.get("current_password")
                if not isinstance(current_password, str) or not current_password:
                    raise ApiError(400, "请输入当前密码")
                verified = auth.verify_login(
                    self.config.db_path, user["username"], current_password
                )
                if verified is None or verified["id"] != user["id"]:
                    raise ApiError(400, "当前密码不正确")
                new_username = payload.get("username", user["username"])
                if not isinstance(new_username, str):
                    raise ApiError(400, "用户名必须是字符串")
                new_password = payload.get("new_password")
                if new_password is not None and not isinstance(new_password, str):
                    raise ApiError(400, "新密码必须是字符串")
                if new_password == "":
                    new_password = None
                try:
                    updated_user = auth.update_account(
                        self.config.db_path,
                        user["id"],
                        username=new_username,
                        new_password=new_password,
                    )
                except ValueError as exc:
                    raise ApiError(400, str(exc)) from None
                token = auth.create_session(
                    self.config.db_path, updated_user["id"]
                )
                self._send_json(
                    200,
                    {"ok": True, "user": updated_user},
                    extra_headers=[
                        (
                            "Set-Cookie",
                            self._session_cookie(token, auth.SESSION_TTL_SECONDS),
                        )
                    ],
                )
                return
            if path == "/api/settings/proxy":
                payload = self._read_json()
                if "fetch_proxy_url" not in payload:
                    raise ApiError(400, "缺少 fetch_proxy_url")
                try:
                    app_settings.set_fetch_proxy_url(
                        self.config.db_path, payload.get("fetch_proxy_url")
                    )
                except ValueError as exc:
                    raise ApiError(400, str(exc)) from None
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "proxy": app_settings.get_proxy_info(
                            self.config.db_path, self.config.fetch_proxy
                        ),
                    },
                )
                return
            if path == "/api/settings/subscription-sync":
                payload = self._read_json()
                try:
                    sync_state = app_settings.set_sync_interval_hours(
                        self.config.db_path, payload.get("interval_hours")
                    )
                except ValueError as exc:
                    raise ApiError(400, str(exc)) from None
                self._send_json(
                    200, {"ok": True, "subscription_sync": sync_state}
                )
                return
            match = POLICY_ITEM_RE.fullmatch(path)
            if match:
                payload = self._read_json()
                detail = policies_service.update_policy(
                    self.config.db_path, int(match.group(1)), payload
                )
                self._send_json(200, {"ok": True, **detail})
                return
            match = BASE_CONFIG_ITEM_RE.fullmatch(path)
            if match:
                payload = self._read_json()
                config = base_configs_service.update_base_config(
                    self.config.db_path, int(match.group(1)), payload
                )
                self._send_json(200, {"ok": True, "base_config": config})
                return
            match = DELIVERY_ITEM_RE.fullmatch(path)
            if match:
                payload = self._read_json()
                delivery = deliveries_service.update_delivery(
                    self.config.db_path, int(match.group(1)), payload
                )
                self._send_json(200, {"ok": True, "delivery": delivery})
                return
            match = SUBSCRIPTION_ITEM_RE.fullmatch(path)
            if not match:
                raise ApiError(404, "API 路径不存在")
            payload = self._read_json()
            subscription = subscriptions_service.update_subscription(
                self.config.db_path,
                int(match.group(1)),
                payload,
                fetch_proxy=self._effective_fetch_proxy(),
                timeout=self.config.timeout,
                allow_private=self.config.allow_private_targets,
            )
            self._send_json(200, {"ok": True, "subscription": subscription})
            return

        if method == "DELETE":
            self._require_user()
            match = POLICY_ITEM_RE.fullmatch(path)
            if match:
                policies_service.delete_policy(
                    self.config.db_path, int(match.group(1))
                )
                self._send_json(200, {"ok": True})
                return
            match = BASE_CONFIG_ITEM_RE.fullmatch(path)
            if match:
                base_configs_service.delete_base_config(
                    self.config.db_path, int(match.group(1))
                )
                self._send_json(200, {"ok": True})
                return
            match = DELIVERY_ITEM_RE.fullmatch(path)
            if match:
                deliveries_service.delete_delivery(
                    self.config.db_path, int(match.group(1))
                )
                self._send_json(200, {"ok": True})
                return
            match = RULE_SET_ITEM_RE.fullmatch(path)
            if match:
                policies_service.delete_rule_set(
                    self.config.db_path, int(match.group(1))
                )
                self._send_json(200, {"ok": True})
                return
            match = SUBSCRIPTION_ITEM_RE.fullmatch(path)
            if not match:
                raise ApiError(404, "API 路径不存在")
            subscriptions_service.delete_subscription(
                self.config.db_path, int(match.group(1))
            )
            self._send_json(200, {"ok": True})
            return

        raise ApiError(405, "不支持的 API 方法")

    def _login(self) -> None:
        payload = self._read_json()
        username = payload.get("username")
        password = payload.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            raise ApiError(400, "请输入用户名和密码")
        if not username.strip() or not password:
            raise ApiError(400, "请输入用户名和密码")
        user = auth.verify_login(self.config.db_path, username, password)
        if user is None:
            time.sleep(0.15)
            raise ApiError(401, "用户名或密码错误")
        token = auth.create_session(self.config.db_path, int(user["id"]))
        self._send_json(
            200,
            {"ok": True, "user": user},
            extra_headers=[
                ("Set-Cookie", self._session_cookie(token, auth.SESSION_TTL_SECONDS))
            ],
        )


class ConsoleHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, config: ServerConfig):
        super().__init__(address, handler)
        self.config = config


def _detect_lan_addresses() -> list:
    addresses = set()
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("8.8.8.8", 80))
            address = probe.getsockname()[0]
            if address and not address.startswith("127."):
                addresses.add(address)
        finally:
            probe.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = info[4][0]
            if address and not address.startswith("127."):
                addresses.add(address)
    except OSError:
        pass
    return sorted(addresses)


def _ensure_private_data_dir(data_dir: Path) -> None:
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.chmod(str(data_dir), 0o700)
    except OSError:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="启动 Subloom 管理控制台（默认监听局域网 0.0.0.0）。"
    )
    parser.add_argument("--host", default="0.0.0.0", help="监听地址（默认 0.0.0.0）")
    parser.add_argument("--port", type=int, default=8787, help="监听端口（默认 8787）")
    parser.add_argument(
        "--data-dir",
        default=str(ROOT_DIR / ".data"),
        help="SQLite 数据目录（默认 .data）",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"抓取订阅超时秒数（默认 {DEFAULT_TIMEOUT:g}）",
    )
    parser.add_argument(
        "--fetch-proxy",
        default=os.environ.get("SUBLOOM_FETCH_PROXY") or None,
        help="订阅“经代理获取”使用的 http(s) 代理地址；也可用 SUBLOOM_FETCH_PROXY",
    )
    parser.add_argument(
        "--allow-private-targets",
        action="store_true",
        help="允许订阅抓取访问本机/内网地址（仅测试时使用）",
    )
    parser.add_argument(
        "--reset-admin-password",
        metavar="NEW_PASSWORD",
        help="重置管理员密码并退出；用户名取 SUBLOOM_ADMIN_USER 或 admin（至少 8 个字符）",
    )
    return parser


def main(argv: Optional[list] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout 必须大于 0")
    raw_catalog_interval = os.environ.get(
        "SUBLOOM_RULE_CATALOG_INTERVAL", "86400"
    )
    try:
        catalog_interval = int(raw_catalog_interval)
    except ValueError:
        parser.error("SUBLOOM_RULE_CATALOG_INTERVAL 必须是整数秒")
    if catalog_interval < 0:
        parser.error("SUBLOOM_RULE_CATALOG_INTERVAL 不能为负数")

    fetch_proxy = args.fetch_proxy
    if fetch_proxy:
        try:
            fetch_proxy = validate_proxy_url(fetch_proxy)
        except ValueError as exc:
            parser.error(str(exc))

    os.umask(0o077)
    data_dir = Path(args.data_dir).expanduser().resolve()
    _ensure_private_data_dir(data_dir)
    db_path = data_dir / "subloom.sqlite3"
    db.initialize(db_path)

    try:
        created_admin = auth.ensure_admin(
            db_path,
            username=os.environ.get("SUBLOOM_ADMIN_USER"),
            password=os.environ.get("SUBLOOM_ADMIN_PASSWORD"),
            password_file=data_dir / "initial_admin_password.txt",
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    if args.reset_admin_password:
        reset_username = os.environ.get("SUBLOOM_ADMIN_USER") or "admin"
        try:
            changed = auth.set_password(
                db_path, reset_username, args.reset_admin_password
            )
        except ValueError as exc:
            print(f"重置失败：{exc}", file=sys.stderr)
            return 2
        if not changed:
            print(f"重置失败：用户「{reset_username}」不存在", file=sys.stderr)
            return 1
        print(f"已重置管理员「{reset_username}」的密码，并注销该账号的现有会话。")
        return 0

    if not CONSOLE_DIR.is_dir():
        print(f"找不到前端目录：{CONSOLE_DIR}", file=sys.stderr)
        return 1

    config = ServerConfig(
        db_path=db_path,
        fetch_proxy=fetch_proxy,
        timeout=args.timeout,
        allow_private_targets=args.allow_private_targets,
    )
    try:
        server = ConsoleHTTPServer((args.host, args.port), ConsoleHandler, config)
    except OSError as exc:
        print(f"无法监听 {args.host}:{args.port}：{exc}", file=sys.stderr)
        return 1

    actual_port = server.server_address[1]
    print(f"Subloom Console v{__version__}", flush=True)
    print(f"本机访问: http://127.0.0.1:{actual_port}/", flush=True)
    if args.host in ("0.0.0.0", "::"):
        for address in _detect_lan_addresses():
            print(f"局域网访问: http://{address}:{actual_port}/", flush=True)
    else:
        display_host = "127.0.0.1" if args.host == "localhost" else args.host
        print(f"监听地址: http://{display_host}:{actual_port}/", flush=True)
    print("按 Ctrl+C 停止。", flush=True)
    if catalog_interval > 0:
        start_rule_catalog_sync_scheduler(
            db_path,
            interval_seconds=catalog_interval,
            initial_delay=2.0,
            timeout=30.0,
            proxy_resolver=lambda: app_settings.resolve_fetch_proxy(
                db_path, fetch_proxy
            ),
        )
        print(
            f"规则集目录自动更新：每 {catalog_interval} 秒检查一次"
            "（设置 SUBLOOM_RULE_CATALOG_INTERVAL=0 可关闭）",
            flush=True,
        )
    start_subscription_sync_scheduler(
        db_path,
        timeout=args.timeout,
        allow_private=args.allow_private_targets,
        proxy_resolver=lambda: app_settings.resolve_fetch_proxy(
            db_path, fetch_proxy
        ),
    )
    sync_state = app_settings.get_sync_state(db_path)
    if sync_state["interval_hours"]:
        print(
            f"订阅定时更新：每 {sync_state['interval_hours']} 小时执行一次",
            flush=True,
        )
    else:
        print("订阅定时更新：未启用（可在订阅管理中设置）", flush=True)
    if created_admin:
        print(
            f"已创建初始管理员: {created_admin['username']} / {created_admin['password']}",
            flush=True,
        )
        if created_admin["generated"]:
            print(
                f"初始密码同时保存在 {data_dir / 'initial_admin_password.txt'}（权限 0600）",
                flush=True,
            )
    proxy_info = app_settings.get_proxy_info(db_path, fetch_proxy)
    if proxy_info["source"] == "saved":
        proxy_status = "已通过页面设置（保存的代理）"
    elif proxy_info["source"] == "explicit":
        proxy_status = "已显式配置（--fetch-proxy / SUBLOOM_FETCH_PROXY）"
    elif proxy_info["source"] == "system":
        proxy_status = "可用（将使用系统代理）"
    else:
        proxy_status = "不可用（可在设置页面添加网络代理，或使用 --fetch-proxy）"
    print(f"订阅代理获取: {proxy_status}", flush=True)
    if args.host in ("0.0.0.0", "::"):
        print("注意：当前是 HTTP，局域网内可访问；请只在可信局域网中使用。", flush=True)
    try:
        server.serve_forever()
        return 0
    except KeyboardInterrupt:
        print("\n已停止。", flush=True)
        return 0
    finally:
        server.server_close()
