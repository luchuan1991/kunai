"""深度特征提取入口（实现与批量推理同文件，便于共用数据管线）。

注册表里 ``dl.features:extract_features`` 指向这里；实际实现见
:func:`kunai_std.dl.predict.extract_features`（两者共用同一套 scan/loader，
放一起可避免重复实现导致行为漂移）。
"""
from __future__ import annotations

from .predict import extract_features, predict_folder

__all__ = ["extract_features", "predict_folder"]
