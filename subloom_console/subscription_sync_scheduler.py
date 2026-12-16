"""订阅的后台定时更新。"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from . import app_settings
from . import subscriptions as subscriptions_service


ProxyResolver = Callable[[], Optional[str]]


def run_due_subscription_sync(
    db_path: Path,
    *,
    timeout: float,
    allow_private: bool,
    proxy_resolver: ProxyResolver,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """若已到下次运行时间则同步全部订阅；期间不会抛出普通同步错误。"""

    interval = app_settings.get_sync_interval_hours(db_path)
    if interval <= 0:
        return {"executed": False, "reason": "disabled"}
    next_run = app_settings.ensure_sync_next_run(db_path)
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if next_run is not None and current < next_run:
        return {
            "executed": False,
            "reason": "not_due",
            "next_run_at": next_run.isoformat().replace("+00:00", "Z"),
        }

    try:
        results = subscriptions_service.sync_all_subscriptions(
            db_path,
            fetch_proxy=proxy_resolver(),
            timeout=timeout,
            allow_private=allow_private,
        )
    except Exception as exc:
        attempted_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        error = f"{type(exc).__name__}: {exc}"
        app_settings.record_sync_run(
            db_path,
            attempted_at=attempted_at,
            interval_hours=interval,
            success=False,
            error=error,
        )
        return {
            "executed": True,
            "success": False,
            "total": 0,
            "failed": 0,
            "error": error,
        }

    failed = [item for item in results if item.get("status") == "error"]
    error = ""
    if failed:
        first = failed[0]
        detail = str(first.get("last_error") or "未知错误")
        error = f"{len(failed)} 个订阅同步失败：{detail}"
    attempted_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    app_settings.record_sync_run(
        db_path,
        attempted_at=attempted_at,
        interval_hours=interval,
        success=not failed,
        error=error,
    )
    return {
        "executed": True,
        "success": not failed,
        "total": len(results),
        "failed": len(failed),
        "error": error or None,
    }


def start_subscription_sync_scheduler(
    db_path: Path,
    *,
    timeout: float,
    allow_private: bool,
    proxy_resolver: ProxyResolver,
    initial_delay: float = 2.0,
    poll_seconds: float = 30.0,
) -> threading.Thread:
    """后台守护线程：按照页面里的间隔设置到期后同步全部订阅。"""

    def run() -> None:
        if initial_delay > 0:
            time.sleep(initial_delay)
        while True:
            try:
                result = run_due_subscription_sync(
                    db_path,
                    timeout=timeout,
                    allow_private=allow_private,
                    proxy_resolver=proxy_resolver,
                )
                if result.get("executed"):
                    if result.get("success"):
                        print(
                            f"订阅定时更新完成：{result.get('total', 0)} 个订阅",
                            flush=True,
                        )
                    else:
                        print(
                            f"订阅定时更新失败：{result.get('error') or '未知错误'}",
                            flush=True,
                        )
            except Exception as exc:
                print(
                    f"订阅定时更新异常：{type(exc).__name__}: {exc}",
                    flush=True,
                )
            time.sleep(max(2.0, float(poll_seconds)))

    thread = threading.Thread(
        target=run, name="subloom-subscription-sync", daemon=True
    )
    thread.start()
    return thread
