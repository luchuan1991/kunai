"""工具层：构建脚本 + 影像处理工具箱。

* ``kunai_std.tools.imaging``：36 个影像/病理批处理工具（格式转化、预处理、
  数据生成、病理处理、投稿出图）；
* 本层其余脚本（``build_registry`` / ``feature_scan`` 等）是仓库维护工具。

工具箱要显式导入子包才会完成注册，因此这里直接 re-export。
"""
from __future__ import annotations

from . import imaging

__all__ = ["imaging"]
