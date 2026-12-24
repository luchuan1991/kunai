"""影像处理工具箱：把「目录进、目录出」的批处理工具统一成可调度、可复现的形态。

设计约束
--------
这类工具与统计命令不同：输入是**目录树**，输出是**新的目录树**，中间要保留相对
路径（否则 300 个病例的 patch 拼不回去）。所以每个工具都遵守同一条契约：

* 参数只有两类：输入目录/文件、输出目录 + 少量数值/枚举；
* 输出严格镜像输入的子目录结构；
* 返回统一的 :class:`~kunai_std.core.result.Result`，里面记处理数、跳过数、失败清单；
* 缺依赖时抛带安装提示的 ImportError，不静默跳过。

工具分六类（与界面一致）：格式转化、影像处理、数据生成、病理处理、隐私与脱敏、其他。

注意：子模块必须在这里显式导入 —— 工具靠 ``@register`` 装饰器登记，
不 import 就不会执行注册，``list_tools()`` 会是空的。
"""
from __future__ import annotations

from .registry import CATEGORIES, TOOLS, ToolSpec, list_tools, run_tool

# 触发注册（顺序即界面默认排序的依据在 registry.CATEGORIES 里）
from . import (  # noqa: E402,F401
    anonymize,
    convert,
    generate,
    misc,
    pathology,
    preprocess,
    registration,
    structure,
)

__all__ = ["CATEGORIES", "TOOLS", "ToolSpec", "list_tools", "run_tool"]
