"""四端共用的版本号单一来源。

版本号**只在** ``webapp/pyproject.toml`` 的 ``project.version`` 里写一次。
本模块负责读出来，避免四端各自硬编码导致版本漂移。

用法::

    python -c "from release.common.version import read_version; print(read_version())"

或在构建脚本里::

    VER=$(python release/common/version.py)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = ROOT / "webapp" / "pyproject.toml"

_VER_RE = re.compile(r'^\s*version\s*=\s*"([^"]+)"', re.MULTILINE)


def read_version() -> str:
    """读取平台版本号。

    用正则而不是 ``tomllib``：tomllib 需 Python 3.11+，
    而仓库最低支持 3.10，构建脚本可能在 3.10 机器上跑。
    """
    text = PYPROJECT.read_text(encoding="utf-8")
    m = _VER_RE.search(text)
    if not m:
        raise RuntimeError(f"未在 {PYPROJECT} 找到 project.version")
    return m.group(1)


def build_tag() -> str:
    """返回用于产物命名的标签，例如 ``0.2.0``。

    预留：接入 CI 后可在此拼接 commit 短哈希（如 ``0.2.0+abc1234``）。
    """
    return read_version()


if __name__ == "__main__":
    sys.stdout.write(build_tag())
