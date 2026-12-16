#!/usr/bin/env python3
"""容器入口：准备数据目录权限后以非 root 的 PUID/PGID 运行服务。"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List, Optional


APP_DIR = Path(__file__).resolve().parent


def _data_dir_from_args(args: List[str]) -> Path:
    for index, argument in enumerate(args):
        if argument == "--data-dir" and index + 1 < len(args):
            return Path(args[index + 1]).expanduser()
        if argument.startswith("--data-dir="):
            return Path(argument.split("=", 1)[1]).expanduser()
    return Path(os.environ.get("SUBLOOM_DATA_DIR", "/data")).expanduser()


def _identity(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} 必须是正整数，当前为 {raw!r}") from None
    if value <= 0:
        raise ValueError(f"{name} 必须是正整数，不能使用 root（0）")
    return value


def _prepare_data_dir(data_dir: Path, uid: int, gid: int) -> None:
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chown(data_dir, uid, gid)
    for root, directories, files in os.walk(data_dir, followlinks=False):
        for name in directories + files:
            path = os.path.join(root, name)
            os.chown(path, uid, gid, follow_symlinks=False)


def main() -> int:
    args = sys.argv[1:]
    if os.geteuid() == 0:
        try:
            uid = _identity("PUID", 1000)
            gid = _identity("PGID", 1000)
        except ValueError as exc:
            print(f"[entrypoint] {exc}", file=sys.stderr, flush=True)
            return 2
        data_dir = _data_dir_from_args(args)
        try:
            _prepare_data_dir(data_dir, uid, gid)
        except OSError as exc:
            print(
                f"[entrypoint] 无法准备数据目录 {data_dir}（PUID={uid}, PGID={gid}）：{exc}",
                file=sys.stderr,
                flush=True,
            )
            return 1
        os.setgroups([gid])
        os.setgid(gid)
        os.setuid(uid)
        print(
            f"[entrypoint] running as uid={uid} gid={gid} data={data_dir}",
            flush=True,
        )

    if args and not args[0].startswith("-"):
        os.execvp(args[0], args)
    os.execv(
        sys.executable,
        [sys.executable, str(APP_DIR / "serve.py"), *args],
    )


if __name__ == "__main__":
    raise SystemExit(main())
