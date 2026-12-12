"""kunai 代码保护与构建工具（medprotect）。

- :mod:`medprotect.guard`    运行时完整性校验、反调试、环境指纹
- :mod:`medprotect.build`    分层保护策略、Nuitka/PyArmor 命令、产物体检
- :mod:`medprotect.strings`  敏感常量封存（混淆级，非密码学保密）
"""
from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
