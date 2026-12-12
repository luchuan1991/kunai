# -*- coding: utf-8 -*-
"""
zkey_algo.classification3d —— 开源 3D 深度学习分类模块（替代原版加密模块）。

原版 ``zkey_algo.classification3d`` 依赖加密的模型 zoo 与训练/评估逻辑，
去 onekey 化后此处以**纯公开库**（torch + monai）重写，接口与原版对齐：

- ``run_classification3d.main(Args)``   —— List 模式 3D 分类训练
- ``eval_classification3d.init_from_zkey3d(viz_dir)`` —— 加载训练好的模型做特征提取 / Grad-CAM

统一输入约定：(B, C, D, H, W)，C=通道，D=深度(切片数)，H/W=空间尺寸。
"""
from .models import build_model, list_models

__all__ = ["build_model", "list_models"]
