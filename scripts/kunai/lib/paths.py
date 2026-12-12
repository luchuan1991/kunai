"""仓库路径发现与文件枚举。

统一解决三类问题：
1. 定位仓库根（scripts/lib -> scripts -> repo）。
2. 默认扫描范围（科研代码所在目录）。
3. 自动排除归档/缓存/第三方/虚拟环境等巨型或无关目录，避免误扫数万文件。
"""
from __future__ import annotations

from pathlib import Path

# scripts/lib/paths.py -> scripts/lib -> scripts -> repo 根
REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# 默认扫描根（科研工作代码所在目录，按存在性裁剪）
DEFAULT_SCAN_ROOTS = ("packages", "solutions", "scripts", "webapp")

# 始终跳过的目录：归档、缓存、第三方依赖、虚拟环境、大权重、数据集
EXCLUDE_DIRS = {
    "__pycache__",
    ".git",
    ".ipynb_checkpoints",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "_archive",     # 历史遗留，不纳入自动化
    "zkey_envs",    # 第三方依赖环境（约 3.4w 文件），跳过
    "pretrain",     # 预训练权重，跳过
    "data",         # 数据集目录，跳过
}


def default_roots() -> list[Path]:
    """返回实际存在的默认扫描根目录。"""
    return [REPO_ROOT / name for name in DEFAULT_SCAN_ROOTS if (REPO_ROOT / name).exists()]


def resolve_roots(extra: list[str] | None) -> list[Path]:
    """若显式指定 --root 则用之，否则回退到默认扫描根。"""
    if extra:
        return [Path(p).resolve() for p in extra]
    return default_roots()


def _is_excluded(path: Path) -> bool:
    return any(part in EXCLUDE_DIRS for part in path.parts)


def discover_py_files(roots: list[Path]) -> list[Path]:
    """枚举所有 .py 文件，跳过排除目录。"""
    found: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for p in root.rglob("*.py"):
            if _is_excluded(p):
                continue
            found.append(p)
    return sorted(found)


def discover_notebooks(roots: list[Path]) -> list[Path]:
    """枚举所有 .ipynb 文件，跳过排除目录。"""
    found: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for p in root.rglob("*.ipynb"):
            if _is_excluded(p):
                continue
            found.append(p)
    return sorted(found)


def discover_files(roots: list[Path], exts: list[str] | None = None) -> list[Path]:
    """枚举所有普通文件（跳过排除目录）。

    exts 为扩展名白名单（含点、小写，如 '.py' / '.md'）；None 表示不限扩展名。
    """
    found: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            if _is_excluded(p):
                continue
            if exts is not None and p.suffix.lower() not in exts:
                continue
            found.append(p)
    return sorted(found)
