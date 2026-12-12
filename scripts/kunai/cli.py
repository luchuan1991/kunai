"""kunai 开发辅助脚本统一命令行入口。

把分散的运维/科研辅助工具收敛为一个统一 CLI，子命令实现位于 scripts/commands/，
公共工具位于 scripts/lib/。对齐 kunai 平台"标准化、模块化、零重依赖"的工程风格。

用法：
    python scripts/cli.py --help
    python scripts/cli.py fix-syntax --apply
    python scripts/cli.py nb2py path/to/notebooks --delete
    python scripts/cli.py verify-refs paper.md --format json
    python -m scripts.cli --help          # 模块方式运行
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 兼容两种运行方式：
#   - python -m scripts.cli   （推荐，__package__ == "scripts"）
#   - python scripts/cli.py   （脚本模式，__package__ 为 None，需把仓库根加入 sys.path）
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.commands import deid, dicom_deid, dvc, fix_syntax, inventory, nb2py, verify_refs
from scripts.lib.log_utils import setup_logging

__version__ = "0.3.0"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kunai-scripts",
        description="kunai 平台开发辅助脚本（统一 CLI）",
    )
    parser.add_argument("--version", action="version", version=f"kunai-scripts {__version__}")
    # 公共参数通过父解析器挂到每个子命令上，使 --verbose/--root 可写在子命令之后
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-v", "--verbose", action="store_true", help="输出详细调试日志")
    common.add_argument(
        "--root",
        action="append",
        default=None,
        help="覆盖默认扫描根目录（可多次指定）；默认扫描 packages/ solutions/ scripts/ webapp/",
    )

    sub = parser.add_subparsers(dest="command", required=True)
    fix_syntax.build_parser(sub, parents=[common])
    nb2py.build_parser(sub, parents=[common])
    verify_refs.build_parser(sub, parents=[common])
    inventory.build_parser(sub, parents=[common])
    deid.build_parser(sub, parents=[common])
    dicom_deid.build_parser(sub, parents=[common])
    dvc.build_parser(sub, parents=[common])
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logger = setup_logging(args.verbose)

    try:
        return args.func(args, logger)
    except KeyboardInterrupt:  # pragma: no cover
        logger.warning("用户中断")
        return 130
    except Exception as exc:  # noqa: BLE001
        logger.error("执行失败: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
