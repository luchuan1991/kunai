"""仿生传感特征：电子眼 CIELAB 色度（RGB→Lab）。

对应资产库第九十七（电子眼 CIELAB）与第九十八（中医理论智能化诠释里的舌色 RGB 量化）。
用于舌面诊/中药颜色客观化：把图像 RGB 转成设备无关的 CIE L*a*b*，得到
亮度 L*、红绿轴 a*、黄蓝轴 b* 三个可计算的颜色特征。

用法：
    from medspectra.sensor_features import rgb_to_lab, color_features
    Lab = rgb_to_lab(rgb_array)          # (N,3) RGB[0-255] -> L*a*b*
    feats = color_features(rgb_array)    # 均值/标准差特征向量
"""

from __future__ import annotations

import numpy as np


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """RGB（0-255）→ CIE L*a*b*。

    标准 D65 白点，sRGB 伽马校正 + XYZ 转换 + Lab 非线性映射。
    """
    rgb = np.asarray(rgb, dtype=float) / 255.0

    def _srgb_to_linear(c):
        return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

    r, g, b = _srgb_to_linear(rgb[..., 0]), _srgb_to_linear(rgb[..., 1]), _srgb_to_linear(rgb[..., 2])
    x = 0.4124564 * r + 0.3575761 * g + 0.1804375 * b
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = 0.0193339 * r + 0.1191920 * g + 0.9503041 * b

    # D65 白点归一化
    xn, yn, zn = 0.95047, 1.0, 1.08883
    x, y, z = x / xn, y / yn, z / zn

    def _f(t):
        delta = 6 / 29
        return np.where(t > delta ** 3, t ** (1 / 3), t / (3 * delta ** 2) + 4 / 29)

    fx, fy, fz = _f(x), _f(y), _f(z)
    L = 116 * fy - 16
    a = 500 * (fx - fy)
    bb = 200 * (fy - fz)
    return np.stack([L, a, bb], axis=-1)


def color_features(rgb: np.ndarray) -> np.ndarray:
    """从 RGB 图像（N,3）提取色度特征向量：L*/a*/b* 的均值与标准差（6 维）。"""
    lab = rgb_to_lab(rgb)
    mean = lab.mean(axis=0)
    std = lab.std(axis=0)
    return np.concatenate([mean, std])
