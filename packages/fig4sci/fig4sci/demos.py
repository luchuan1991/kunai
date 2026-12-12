"""内置示例（demo）注册与查找。

29 个上游 figures4papers 绘图脚本原样放在 ``fig4sci/demos/figure_*/``，
仅通过「工作目录 = 脚本所在目录」的方式运行，脚本本身零改动。
"""

from __future__ import annotations

from pathlib import Path

from .paths import demos_dir

#: 示例目录统一前缀
DEMO_PREFIX = "figure_"


def list_demos() -> list[str]:
    """列出全部示例目录名（含前缀），按字母序。"""
    root = demos_dir()
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and p.name.startswith(DEMO_PREFIX))


def resolve_demo(name: str) -> Path:
    """把用户输入解析成示例目录，容忍省略 ``figure_`` 前缀与大小写差异。"""
    root = demos_dir()
    if not root.is_dir():
        raise FileNotFoundError(f"未找到示例目录：{root}")

    raw = name.strip()
    candidates = [raw, f"{DEMO_PREFIX}{raw}"]
    for candidate in candidates:
        target = root / candidate
        if target.is_dir():
            return target

    lowered = raw.lower().lstrip("_")
    for demo in list_demos():
        if demo.lower() == lowered or demo.lower() == f"{DEMO_PREFIX}{lowered}":
            return root / demo

    available = ", ".join(list_demos()) or "(空)"
    raise FileNotFoundError(f"没有名为 {name!r} 的示例。可用示例：{available}")


def list_scripts(demo: str | Path) -> list[Path]:
    """列出某个示例目录下的全部绘图脚本（``*.py``），排除 ``raw_data.py``。"""
    target = demo if isinstance(demo, Path) else resolve_demo(demo)
    scripts = [p for p in sorted(target.glob("*.py")) if p.name != "raw_data.py"]
    return scripts


def catalog() -> dict[str, list[str]]:
    """``{示例名: [脚本名, ...]}`` 快照，供 CLI ``fig4sci list`` 与文档使用。"""
    return {demo: [p.name for p in list_scripts(demo)] for demo in list_demos()}
