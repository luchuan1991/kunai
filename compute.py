"""算力通道入口：不设 PYTHONPATH 也能用。

为什么需要这个包装
------------------
``packages/medcompute`` 是源码目录包（没有 pyproject），只能靠 ``kunai_runtime``
往 ``sys.path`` 注入才能 import。于是文档里那句 ``python -m medcompute doctor``
在仓库根目录直接跑会报 ``No module named medcompute``——**自检命令本身先失败**。

这个文件只做一件事：注入路径，然后把参数原样交给 ``medcompute.cli``。

用法::

    python compute.py                     # 等同 doctor
    python compute.py doctor              # 硬件 + 凭证 + 路由预演
    python compute.py set autodl --token 你的开发者Token
    python compute.py balance             # 查各平台余额
    python compute.py run --script-file job.sh --gpu --vram 24 --hours 0.5
    python compute.py run --gpu --vram 24 --dry-run     # 只看决策，不开卡

Windows 上装了 kunai 命令的话，也可以 ``kunai compute doctor``。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _bootstrap() -> None:
    """把 ``packages/`` 放进 sys.path（与 kunai_runtime.enable_all 同效但更窄）。"""
    pkg = ROOT / "packages"
    if pkg.is_dir() and str(pkg) not in sys.path:
        sys.path.insert(0, str(pkg))


def main(argv: list[str] | None = None) -> int:
    _bootstrap()
    try:
        from medcompute.cli import main as cli_main
    except ImportError as exc:  # pragma: no cover - 只在包被删/移动时走到
        print(f"找不到 medcompute：{exc}\n仓库根目录应为：{ROOT}", file=sys.stderr)
        return 2

    args = list(sys.argv[1:] if argv is None else argv)
    # 裸跑（无子命令）= 自检，和 `kunai doctor` 的习惯一致
    return cli_main(args or ["doctor"])


if __name__ == "__main__":
    raise SystemExit(main())
