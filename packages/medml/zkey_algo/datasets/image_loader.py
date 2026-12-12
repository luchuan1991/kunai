# -*- coding: utf-8 -*-
"""image_loader —— 图像加载工具。"""
import os

import numpy as np
from PIL import Image


def default_loader(path):
    """读取图像。

    - 常见图片（.png/.jpg/...）返回 PIL Image（RGB）。
    - 多通道 ``.npy``（(H, W, C) uint8）返回 numpy 数组，便于 Grad-CAM 等
      按 ``img.shape[-1]`` 取通道数。
    """
    if str(path).endswith(".npy"):
        arr = np.load(path, allow_pickle=True)
        if arr.ndim == 2:
            arr = arr[..., None]
        return arr
    return Image.open(path).convert("RGB")
