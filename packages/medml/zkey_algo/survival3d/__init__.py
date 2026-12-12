# -*- coding: utf-8 -*-
"""survival3d —— 3D 深度学习生存分析（开源实现）。

对齐 Onekey 平台 ``zkey_algo.survival3d.run_survival3d.main`` 的调用接口，
供 sol39 等「影像组学 + 3D 深度学习 + 生存分析」方案使用。
"""
from .run_survival3d import main  # noqa: F401

__all__ = ["main"]
