"""定期刷新 MetaCubeX 规则集目录索引。"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import __version__, db
from .fetcher import detect_system_proxy
from .policy_catalog import build_meta_rule_sets


DEFAULT_INTERVAL_SECONDS = 86400
GITHUB_API = "https://api.github.com/repos/MetaCubeX/meta-rules-dat"
GITHUB_BRANCH = "meta"


def _fetch_json(
    url: str,
    *,
    timeout: float = 30.0,
    proxy_url: Optional[str] = None,
) -> Dict[str, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"Subloom/{__version__}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("SUBLOOM_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    proxy = proxy_url if proxy_url is not None else detect_system_proxy()
    proxies = {"http": proxy, "https": proxy} if proxy else {}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
    request = urllib.request.Request(url, headers=headers)
    with opener.open(request, timeout=timeout) as response:
        body = response.read()
    try:
        value = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("GitHub API 返回了无法解析的 JSON") from None
    if not isinstance(value, dict):
        raise RuntimeError("GitHub API 返回格式异常")
    return value


def _tree(sha_or_ref: str, *, timeout: float, proxy_url: Optional[str]) -> Dict[str, Any]:
    value = _fetch_json(
        f"{GITHUB_API}/git/trees/{sha_or_ref}",
        timeout=timeout,
        proxy_url=proxy_url,
    )
    if value.get("truncated"):
        raise RuntimeError("GitHub 返回的目录树被截断")
    return value


def fetch_upstream_rule_files(
    *,
    timeout: float = 30.0,
    proxy_url: Optional[str] = None,
) -> Tuple[List[str], str]:
    """只取 geo/geosite 与 geo/geoip 目录下的顶层 .mrs 文件。"""

    root = _tree(GITHUB_BRANCH, timeout=timeout, proxy_url=proxy_url)
    geo = next(
        (entry for entry in root.get("tree", []) if entry.get("path") == "geo"),
        None,
    )
    if not geo or geo.get("type") != "tree":
        raise RuntimeError("GitHub 目录树缺少 geo 目录")
    geo_tree = _tree(str(geo.get("sha") or ""), timeout=timeout, proxy_url=proxy_url)
    files: List[str] = []
    for folder in ("geosite", "geoip"):
        entry = next(
            (
                item
                for item in geo_tree.get("tree", [])
                if item.get("path") == folder
            ),
            None,
        )
        if not entry or entry.get("type") != "tree":
            raise RuntimeError(f"GitHub 目录树缺少 geo/{folder} 目录")
        folder_tree = _tree(
            str(entry.get("sha") or ""), timeout=timeout, proxy_url=proxy_url
        )
        for item in folder_tree.get("tree", []):
            name = str(item.get("path") or "")
            if (
                item.get("type") == "blob"
                and name.endswith(".mrs")
                and "/" not in name
            ):
                files.append(f"geo/{folder}/{name}")
    files.sort()
    if not any(path.startswith("geo/geosite/") for path in files) or not any(
        path.startswith("geo/geoip/") for path in files
    ):
        raise RuntimeError("GitHub 目录树中没有找到完整的规则集")
    return files, str(root.get("sha") or "")


def get_sync_state(db_path: Path) -> Optional[Dict[str, Any]]:
    connection = db.connect(db_path)
    try:
        row = connection.execute("SELECT * FROM rule_catalog_sync WHERE id = 1").fetchone()
    except Exception:
        return None
    finally:
        connection.close()
    return dict(row) if row is not None else None


def _record_attempt(
    db_path: Path,
    *,
    attempted_at: str,
    success_at: Optional[str] = None,
    tree_sha: Optional[str] = None,
    file_count: Optional[int] = None,
    error: Optional[str] = None,
) -> None:
    connection = db.connect(db_path)
    try:
        connection.execute("INSERT OR IGNORE INTO rule_catalog_sync (id) VALUES (1)")
        if success_at is not None:
            connection.execute(
                """
                UPDATE rule_catalog_sync SET
                    last_attempt_at = ?, last_success_at = ?, tree_sha = ?,
                    file_count = ?, last_error = NULL
                WHERE id = 1
                """,
                (attempted_at, success_at, tree_sha, file_count),
            )
        else:
            connection.execute(
                """
                UPDATE rule_catalog_sync SET last_attempt_at = ?, last_error = ?
                WHERE id = 1
                """,
                (attempted_at, error),
            )
        connection.commit()
    finally:
        connection.close()


def _parse_iso(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def sync_rule_catalog_from_upstream(
    db_path: Path,
    *,
    timeout: float = 30.0,
    proxy_url: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    attempted = now or datetime.now(timezone.utc)
    attempted_at = attempted.isoformat().replace("+00:00", "Z")
    try:
        files, tree_sha = fetch_upstream_rule_files(
            timeout=timeout, proxy_url=proxy_url
        )
        entries = build_meta_rule_sets(files)
        if not entries:
            raise RuntimeError("上游目录没有可用规则集")
        connection = db.connect(db_path)
        try:
            stats = db.sync_builtin_rule_sets(connection, entries)
            connection.commit()
        finally:
            connection.close()
        success_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        _record_attempt(
            db_path,
            attempted_at=attempted_at,
            success_at=success_at,
            tree_sha=tree_sha,
            file_count=len(entries),
        )
        return {
            "ok": True,
            "tree_sha": tree_sha,
            "file_count": len(entries),
            "inserted": stats["inserted"],
            "updated": stats["updated"],
            "attempted_at": attempted_at,
            "success_at": success_at,
        }
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        try:
            _record_attempt(db_path, attempted_at=attempted_at, error=error)
        except Exception:
            pass
        return {"ok": False, "error": error, "attempted_at": attempted_at}


def sync_rule_catalog_if_due(
    db_path: Path,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
    *,
    timeout: float = 30.0,
    proxy_url: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    if interval_seconds <= 0:
        return {"ok": True, "skipped": True, "reason": "disabled"}
    now_value = now or datetime.now(timezone.utc)
    state = get_sync_state(db_path)
    last_attempt = _parse_iso(state.get("last_attempt_at")) if state else None
    if last_attempt is not None:
        elapsed = (now_value - last_attempt).total_seconds()
        if 0 <= elapsed < interval_seconds:
            return {
                "ok": True,
                "skipped": True,
                "last_attempt_at": state.get("last_attempt_at"),
            }
    return sync_rule_catalog_from_upstream(
        db_path, timeout=timeout, proxy_url=proxy_url, now=now_value
    )


def start_rule_catalog_sync_scheduler(
    db_path: Path,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
    *,
    initial_delay: float = 2.0,
    timeout: float = 30.0,
    proxy_url: Optional[str] = None,
    proxy_resolver: Optional[Callable[[], Optional[str]]] = None,
) -> Optional[threading.Thread]:
    """后台线程：启动后尝试一次，之后按间隔检查是否到期。"""

    if interval_seconds <= 0:
        return None

    def run() -> None:
        if initial_delay > 0:
            time.sleep(initial_delay)
        while True:
            try:
                current_proxy = (
                    proxy_resolver() if proxy_resolver is not None else proxy_url
                )
                result = sync_rule_catalog_if_due(
                    db_path,
                    interval_seconds,
                    timeout=timeout,
                    proxy_url=current_proxy,
                )
                if result.get("ok") and not result.get("skipped"):
                    print(
                        f"规则集目录已更新：{result.get('file_count')} 个规则集"
                        f"（新增 {result.get('inserted')}，更新 {result.get('updated')}）",
                        flush=True,
                    )
                elif not result.get("ok"):
                    print(
                        f"规则集目录更新失败：{result.get('error')}",
                        file=sys.stderr,
                        flush=True,
                    )
            except Exception as exc:
                print(
                    f"规则集目录自动更新异常：{type(exc).__name__}: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
            time.sleep(min(float(interval_seconds), 3600.0))

    thread = threading.Thread(
        target=run, name="subloom-rule-catalog-sync", daemon=True
    )
    thread.start()
    return thread
