"""fig4sci 路径解析：全部靠反推与环境变量，不写死任何绝对路径。

优先级（自高到低）：

1. 环境变量 ``FIG4SCI_OUT_DIR`` / ``FIG4SCI_HOME``
2. kunai 仓库的路径事实源 ``kunai_paths``（若在 ``sys.path`` 上）
3. 从本文件向上查找含 ``kunai_paths.py`` 的目录（仓库根）
4. 当前工作目录 + ``fig4sci_outputs/``（脱离 kunai 独立使用时）

因此仓库整体搬盘、换机器、装进 site-packages 都能正常工作。
"""

from __future__ import annotations

import os
from pathlib import Path

#: 本包目录（``.../fig4sci``），随包内的示例脚本都在其下 demos/
PACKAGE_DIR = Path(__file__).resolve().parent

#: 仓库根的标记文件
_REPO_MARKER = "kunai_paths.py"


def package_dir() -> Path:
    """返回 fig4sci 包目录。"""
    return PACKAGE_DIR


def demos_dir() -> Path:
    """返回内置示例脚本目录（``fig4sci/demos``）。"""
    return PACKAGE_DIR / "demos"


def find_repo_root(start: str | Path | None = None) -> Path | None:
    """从 ``start``（默认本文件）向上查找 kunai 仓库根，找不到返回 None。"""
    cursor = Path(start).resolve() if start else PACKAGE_DIR
    for parent in [cursor, *cursor.parents]:
        if (parent / _REPO_MARKER).is_file():
            return parent
    return None


def repo_root() -> Path | None:
    """返回 kunai 仓库根：先认 ``FIG4SCI_HOME``，再认 kunai 事实源，最后向上反推。"""
    env = os.getenv("FIG4SCI_HOME", "").strip()
    if env:
        return Path(env).resolve()

    try:  # kunai 仓库内运行且仓库根在 sys.path 上时走官方事实源
        import kunai_paths  # noqa: PLC0415 —— 可选依赖，缺失时静默降级

        return Path(kunai_paths.repo_root()).resolve()
    except Exception:
        pass

    return find_repo_root()


def output_root(create: bool = False) -> Path:
    """返回成图输出根目录。

    - 显式 ``FIG4SCI_OUT_DIR`` 优先；
    - kunai 仓库内默认为 ``<root>/data/_outputs/fig4sci``（与原始数据分开存放）；
    - 独立使用时为 ``<cwd>/fig4sci_outputs``。
    """
    env = os.getenv("FIG4SCI_OUT_DIR", "").strip()
    if env:
        target = Path(env).resolve()
    else:
        root = repo_root()
        target = (
            (root / "data" / "_outputs" / "fig4sci") if root else Path.cwd() / "fig4sci_outputs"
        )

    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target


def describe() -> dict[str, str]:
    """返回关键路径快照，供 CLI ``fig4sci path`` 与 doctor 排障使用。"""
    root = repo_root()
    return {
        "package": str(package_dir()),
        "demos": str(demos_dir()),
        "repo_root": str(root) if root else "(未在 kunai 仓库内)",
        "output_root": str(output_root()),
    }
