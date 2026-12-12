"""深度学习（dl）：图像分类、推理、深度特征、Grad-CAM。需要 torch（NPU 需 torch_npu）。

| 需求 | 入口 |
|------|------|
| 训练图像分类 | :func:`train_image_classifier` |
| 批量推理 | :func:`predict_folder` |
| 深度特征（迁移学习） | :func:`extract_features` |
| 可视化 | :func:`gradcam` |
| 分割训练/推理（自动勾画） | `kunai_std.dl.segmentation`（`train_segmenter`） |
| 即插即用模块（13 个） | :mod:`kunai_std.dl.pnp`（`ks.dl.pnp.table()` 看清单） |
| 给骨干装注意力/动态卷积/STN | `ks.dl.pnp.enhance(model, attn="ca")` |

设备由 :mod:`kunai_std.core.device` 决定（npu → cuda → cpu），
NPU 上自动用 bf16 混合精度，不会静默降级到 CPU。
"""
from __future__ import annotations

from . import pnp
from .data import FolderIndex, ImageFolderDataset, load_image, make_loader, scan_folder
from .features import extract_features, predict_folder
from .gradcam import GradCAM, gradcam
from .models import SUPPORTED, build_model, count_params
from .segmentation import (
    SegConfig, build_unet, case_metrics, dice, foreground_slices, hausdorff95,
    iou, postprocess, predict_volume, prepare_cases, segment_folder,
    train_segmenter,
)
from .train import TrainConfig, load_checkpoint, train_image_classifier

__all__ = [
    "scan_folder", "load_image", "FolderIndex", "ImageFolderDataset", "make_loader",
    "build_model", "count_params", "SUPPORTED",
    "TrainConfig", "train_image_classifier", "load_checkpoint",
    "predict_folder", "extract_features",
    "GradCAM", "gradcam",
    "pnp",
    "SegConfig", "build_unet", "train_segmenter", "predict_volume", "segment_folder",
    "dice", "iou", "hausdorff95", "postprocess", "foreground_slices",
    "case_metrics", "prepare_cases",
]
