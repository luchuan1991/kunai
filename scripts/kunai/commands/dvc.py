"""DVC 数据版本管理轻量封装。

平台约定 data/ 与 pretrain/ 不进 git，由 DVC 管理（见平台 README）。
本命令在 dvc 可用时透传 status / pull / push / add / checkout 等子命令；
dvc 未安装时给出明确提示并返回 2，便于脚本与 CI 判断。
"""
from __future__ import annotations

import argparse
import shutil
import subprocess


def run(args: argparse.Namespace, logger) -> int:
    dvc = shutil.which("dvc")
    if not dvc:
        logger.error("未检测到 dvc（可执行 pip install dvc）；data/ 与 pretrain/ 需 DVC 管理")
        return 2

    cmd = [dvc, args.dvc_cmd, *args.args]
    if args.remote:
        cmd += ["--remote", args.remote]
    logger.info("执行: %s", " ".join(cmd))
    try:
        return subprocess.call(cmd)
    except Exception as exc:  # noqa: BLE001
        logger.error("dvc 执行失败: %s", exc)
        return 1


def build_parser(subparsers: argparse._SubParsersAction, parents=None) -> argparse.ArgumentParser:
    p = subparsers.add_parser("dvc", help="DVC 数据版本管理封装（需安装 dvc）", parents=parents or [])
    p.add_argument("dvc_cmd", choices=["status", "pull", "push", "add", "checkout"], help="dvc 子命令")
    p.add_argument("args", nargs="*", help="透传给 dvc 的附加参数")
    p.add_argument("--remote", help="指定 DVC remote 名称")
    p.set_defaults(func=run)
    return p
