"""影像预处理：重采样、归一化、裁剪、去噪、超分（经典插值版）。

与 HuangSir 的对应关系
--------------------
HuangSir 的 ``step0_image_preprocess`` 做四件事：统一间距、强度归一化、裁剪到 ROI 周边、
（可选）去噪。本模块逐项实现，**不依赖 SimpleITK**：

| HuangSir | 本模块 |
|----------|--------|
| ``resample_image``（sitkBSpline） | :func:`resample_to_spacing`（map_coordinates，三次样条近似） |
| ``normalize``（z-score / CT 窗） | :func:`normalize` |
| ``crop``（ROI + margin） | :func:`crop_to_mask` |
| 去噪 | :func:`denoise`（高斯/中值） |
| 超分（研究增强） | :func:`super_resample`（bicubic，**非 AI**，仅作插值基线） |

顺序很重要：**先裁剪再重采样**能省 3–10 倍时间（空背景不参与插值），本模块的
:func:`preprocess_case` 按"读 → 转 float → 裁剪 → 重采样 → 归一化"执行。
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .datasets import Volume


def _resample_array(data: np.ndarray, src_spacing, dst_spacing, order: int = 1) -> np.ndarray:
    """按间距重采样（世界坐标对齐到原点，保持 FOV 覆盖）。"""
    src = np.asarray(src_spacing, dtype=float)
    dst = np.asarray(dst_spacing, dtype=float)
    if np.allclose(src, dst):
        return data
    src_shape = np.asarray(data.shape, dtype=float)
    new_shape = np.maximum(np.round(src_shape * src / dst), 1).astype(int)

    # 目标体素中心 → 源体素坐标
    grid = np.indices(new_shape, dtype=float)
    coords = np.empty_like(grid)
    for ax in range(3):
        coords[ax] = grid[ax] * dst[ax] / src[ax]
    result = ndimage.map_coordinates(
        data.astype(np.float32), coords, order=order, mode="nearest", prefilter=order > 1
    )
    return result


def resample_to_spacing(volume: Volume, target=(1.0, 1.0, 1.0), order: int = 1,
                        is_mask: bool = False) -> Volume:
    """重采样到目标体素间距。掩膜默认最近邻（``order=0``），避免产生小数标签。"""
    order = 0 if is_mask else order
    data = _resample_array(volume.data, volume.spacing, target, order=order)
    if is_mask:
        data = np.rint(data).astype(np.int16)
    new = Volume(data, tuple(float(x) for x in target), volume.origin, None, dict(volume.meta))
    new.meta["resampled_from"] = tuple(round(float(s), 4) for s in volume.spacing)
    return new


def resample_like(volume: Volume, reference: Volume, is_mask: bool = False) -> Volume:
    """把 ``volume`` 重采样到 ``reference`` 的网格上（多模态对齐的基本操作）。"""
    out = resample_to_spacing(volume, reference.spacing, is_mask=is_mask)
    # 形状对齐（取交集尺寸，缺的补 0）
    target_shape = reference.shape
    if out.shape != target_shape:
        pad = [(0, max(0, t - s)) for s, t in zip(out.shape, target_shape)]
        data = np.pad(out.data, pad, mode="constant", constant_values=0)
        data = data[tuple(slice(0, t) for t in target_shape)]
        out = Volume(data, out.spacing, out.origin, None, dict(out.meta))
    return out


def normalize(volume: Volume, method: str = "zscore", window: tuple[float, float] | None = None,
              mask: np.ndarray | None = None) -> Volume:
    """强度归一化。

    * ``zscore``：用掩膜内（无掩膜则全体）均值/标准差，**不是**全图 z-score，
      避免空气把均值拉低——这是 CT/MR 影像组学的常见错误。
    * ``minmax``：掩膜内线性拉伸到 0–1。
    * ``ct_window``：CT 窗（默认肺窗 -1000~400 HU），裁剪后转 0–1。
    """
    data = volume.data.astype(np.float32)
    roi = (mask > 0) if mask is not None and mask.shape == data.shape else np.ones_like(data, bool)
    vals = data[roi]
    if vals.size == 0:
        raise ValueError("掩膜内没有体素，无法归一化")

    if method == "zscore":
        mu, sd = float(vals.mean()), float(vals.std())
        out = (data - mu) / (sd if sd > 1e-8 else 1.0)
    elif method == "minmax":
        lo, hi = float(vals.min()), float(vals.max())
        out = (data - lo) / (hi - lo if hi - lo > 1e-8 else 1.0)
    elif method == "ct_window":
        lo, hi = window or (-1000.0, 400.0)
        out = (np.clip(data, lo, hi) - lo) / (hi - lo)
    else:
        raise ValueError(f"未知归一化方式 {method}（zscore/minmax/ct_window）")

    new = Volume(np.clip(out, -8, 8) if method == "zscore" else np.clip(out, 0, 1),
                 volume.spacing, volume.origin, None, dict(volume.meta))
    new.meta["normalize"] = method
    return new


def crop_to_mask(image: Volume, mask: Volume, margin_mm: float = 5.0,
                 is_mask: bool = True) -> tuple[Volume, Volume]:
    """按掩膜外接盒裁剪（各方向留 ``margin_mm`` 毫米）。"""
    if mask.data.shape != image.data.shape:
        raise ValueError(f"影像 {image.shape} 与掩膜 {mask.shape} 尺寸不一致")
    idx = np.argwhere(mask.data > 0)
    if idx.size == 0:
        raise ValueError("掩膜为空，无法裁剪")
    lo, hi = idx.min(axis=0), idx.max(axis=0)
    margin = np.round(np.asarray(margin_mm) / np.asarray(image.spacing)).astype(int)
    lo = np.maximum(lo - margin, 0)
    hi = np.minimum(hi + margin + 1, np.asarray(image.shape))
    sl = tuple(slice(int(a), int(b)) for a, b in zip(lo, hi))

    img = Volume(image.data[sl], image.spacing, image.origin, None, dict(image.meta))
    msk = Volume(mask.data[sl], mask.spacing, mask.origin, None, dict(mask.meta))
    img.meta["crop_bbox"] = [int(v) for v in lo] + [int(v) for v in hi]
    return img, msk


def denoise(volume: Volume, method: str = "gaussian", sigma: float = 0.8,
            size: int = 3) -> Volume:
    """去噪：``gaussian``（sigma 体素）或 ``median``（奇数窗口）。"""
    data = volume.data.astype(np.float32)
    if method == "gaussian":
        out = ndimage.gaussian_filter(data, sigma=sigma)
    elif method == "median":
        out = ndimage.median_filter(data, size=size)
    else:
        raise ValueError("method 只能是 gaussian / median")
    return Volume(out, volume.spacing, volume.origin, None, dict(volume.meta))


def super_resample(volume: Volume, factor: float = 2.0, order: int = 3) -> Volume:
    """各向同性上采样（bicubic）。

    **这是插值，不是超分辨重建**：不会产生新的高频信息，只用于统一网格或可视化。
    真超分需要训练好的模型（HuangSir 的 SR 功能依赖其模型资源，属未迁移项）。
    """
    if factor <= 1:
        raise ValueError("factor 必须 > 1")
    new_spacing = tuple(float(s) / factor for s in volume.spacing)
    data = _resample_array(volume.data, volume.spacing, new_spacing, order=order)
    out = Volume(data, new_spacing, volume.origin, None, dict(volume.meta))
    out.meta["super_resolution"] = f"bicubic x{factor}（插值，非 AI 重建）"
    return out


def preprocess_case(
    image: Volume,
    mask: Volume | None = None,
    target_spacing: tuple[float, float, float] | None = (1.0, 1.0, 1.0),
    normalize_method: str = "zscore",
    crop_margin_mm: float = 5.0,
    denoise_method: str | None = None,
    ct_window: tuple[float, float] | None = None,
) -> tuple[Volume, Volume | None]:
    """一站式预处理（与 HuangSir step0 等价的顺序）。"""
    img = image.astype(np.float32)
    msk = mask
    if msk is not None and msk.data.shape != img.data.shape:
        msk = resample_like(msk, img, is_mask=True)

    if msk is not None and crop_margin_mm is not None:
        img, msk = crop_to_mask(img, msk, margin_mm=crop_margin_mm)

    if target_spacing:
        img = resample_to_spacing(img, target_spacing)
        if msk is not None:
            msk = resample_to_spacing(msk, target_spacing, is_mask=True)

    if denoise_method:
        img = denoise(img, denoise_method)

    img = normalize(img, normalize_method, window=ct_window,
                    mask=None if msk is None else msk.data)
    return img, msk
