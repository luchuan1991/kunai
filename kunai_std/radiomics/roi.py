"""ROI 与生境：瘤内 / 瘤周环 / 多区域 / 生境分区。

HuangSir 的对应功能
------------------
* ``toolbox.roi_regions``：瘤内留周 ROI 生成（内缩、外扩、环状）
* ``clinical_habitat`` / ``step_habitat``：生境分析（ROI 内按强度/纹理聚类分区）
* 多区域影像组学（``step_multiregion_radiomics``）：同时提多个区域的组学

本模块用距离变换实现"按毫米定义的环"——这比"膨胀 N 次"更可靠，因为膨胀次数依赖
体素间距，换层厚结果就变了（HuangSir 的 ROI 功能也做毫米级定义）。
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .datasets import Volume

#: 常用区域定义（名称 → (内边界 mm, 外边界 mm)；0 表示贴边）
DEFAULT_REGIONS = {
    "tumor": (None, 0.0),        # 掩膜本身
    "core": (None, 0.0),         # 内缩后在 :func:`multi_region` 里单独处理
    "ring_3": (0.0, 3.0),
    "ring_5": (0.0, 5.0),
    "ring_10": (0.0, 10.0),
}


def positive_mask(volume: Volume, label: int | None = None) -> np.ndarray:
    """取 ROI 布尔掩膜；``label`` 为 None 时视为"所有正整数标签"。"""
    data = volume.data
    if label is None:
        return data > 0
    return data == label


def distance_map(mask: np.ndarray, spacing) -> np.ndarray:
    """掩膜内的到边界距离（mm）与外部的到掩膜距离，分别由 ``edt`` 两个方向得到。"""
    inside = ndimage.distance_transform_edt(mask, sampling=spacing)
    outside = ndimage.distance_transform_edt(~mask, sampling=spacing)
    return np.where(mask, inside, -outside)


def ring_mask(mask: np.ndarray, spacing, inner_mm: float = 0.0, outer_mm: float = 5.0) -> np.ndarray:
    """掩膜外扩形成的环：``inner_mm < 到瘤体距离 <= outer_mm``。"""
    if outer_mm <= inner_mm:
        raise ValueError("outer_mm 必须大于 inner_mm")
    dist = ndimage.distance_transform_edt(~mask.astype(bool), sampling=spacing)
    return (dist > inner_mm) & (dist <= outer_mm)


def erode_mask(mask: np.ndarray, spacing, by_mm: float) -> np.ndarray:
    """按毫米内缩（``by_mm=0`` 返回原掩膜）。"""
    if by_mm <= 0:
        return mask.astype(bool)
    dist = ndimage.distance_transform_edt(mask.astype(bool), sampling=spacing)
    return dist > by_mm


def multi_region(
    mask: np.ndarray,
    spacing,
    rings: tuple[float, ...] = (3.0, 5.0),
    core_erode_mm: float = 0.0,
) -> dict[str, np.ndarray]:
    """生成多区域掩膜字典：``tumor`` / ``core`` / ``ring_3`` / ``ring_5`` …"""
    base = mask.astype(bool)
    out = {"tumor": base}
    if core_erode_mm > 0:
        out["core"] = erode_mask(base, spacing, core_erode_mm)
    prev = 0.0
    for r in sorted(rings):
        out[f"ring_{int(r) if float(r).is_integer() else r}"] = ring_mask(base, spacing, prev, r)
        prev = r
    return out


def check_geometry(image: Volume, mask: Volume, tol: float = 1e-3) -> dict:
    """几何一致性检查（HuangSir 的 preflight 也做这件事）。

    返回 ``{"ok": bool, "issues": [...]}``；影像与掩膜形状/间距不一致时，
    **必须先重采样掩膜**（最近邻），否则特征会算到错误位置。
    """
    issues = []
    if image.shape != mask.shape:
        issues.append(f"尺寸不一致：影像 {image.shape} vs 掩膜 {mask.shape}")
    if not np.allclose(image.spacing, mask.spacing, rtol=0, atol=tol):
        issues.append(f"体素间距不一致：影像 {image.spacing} vs 掩膜 {mask.spacing}")
    n_pos = int((mask.data > 0).sum())
    if n_pos == 0:
        issues.append("掩膜为空（没有正标签体素）")
    labels = np.unique(mask.data[mask.data > 0])
    if labels.size > 1:
        issues.append(f"掩膜含多个标签 {labels.tolist()[:6]}，请用 --label 指定")
    return {"ok": not issues, "issues": issues, "n_voxels": n_pos,
            "labels": [float(x) for x in labels[:6]]}


def _kmeans(x: np.ndarray, k: int, seed: int = 42, iters: int = 30) -> np.ndarray:
    """一维 k-means（生境按强度分区足够；不引入 sklearn）。"""
    rng = np.random.default_rng(seed)
    centers = np.quantile(x, np.linspace(0.1, 0.9, k))
    centers = centers + rng.normal(0, 1e-6, k)
    labels = np.zeros(x.size, dtype=int)
    for _ in range(iters):
        dist = np.abs(x[:, None] - centers[None, :])
        new = dist.argmin(axis=1)
        if np.array_equal(new, labels):
            break
        labels = new
        for j in range(k):
            if (labels == j).any():
                centers[j] = x[labels == j].mean()
    return labels


def habitat_partition(
    image: Volume,
    mask: np.ndarray,
    k: int = 3,
    feature: str = "intensity",
    seed: int = 42,
) -> tuple[np.ndarray, dict]:
    """生境分区：ROI 内按强度（或局部均值）聚成 k 个亚区。

    返回 ``(标签图, 统计)``，标签 0 表示 ROI 外。
    统计含每个生境的体素数、体积（mm³）、占比、均值强度。
    """
    roi = mask.astype(bool)
    if roi.sum() < k * 10:
        raise ValueError(f"ROI 仅 {int(roi.sum())} 个体素，不足以分成 {k} 个生境")

    if feature == "intensity":
        values = image.data[roi].astype(np.float64)
    elif feature == "local_mean":
        values = ndimage.uniform_filter(image.data.astype(np.float64), size=3)[roi]
    else:
        raise ValueError("feature 只能是 intensity / local_mean")

    labels = _kmeans(values, k, seed=seed)
    out = np.zeros(image.shape, dtype=np.int16)
    out[roi] = labels + 1

    vv = image.voxel_volume
    stats = {"k": k, "feature": feature, "voxel_volume_mm3": round(vv, 4), "habitats": []}
    for j in range(k):
        m = out == j + 1
        n = int(m.sum())
        stats["habitats"].append({
            "habitat": j + 1,
            "n_voxels": n,
            "volume_mm3": round(n * vv, 2),
            "fraction": round(n / max(int(roi.sum()), 1), 4),
            "mean_intensity": round(float(image.data[m].mean()), 4) if n else None,
        })
    return out, stats


def ith_score(image: Volume, mask: np.ndarray, k: int = 3,
              feature: str = "intensity") -> dict:
    """无监督瘤内异质性评分（ITH）：生境比例熵 + Simpson + 生境均值离散度。

    **这是自定义的复合指标，不是经过验证的量表**，只能用于同一批数据内的相对比较
    （例如"高 ITH 组预后更差"），不能宣称某个绝对阈值对应某种生物学行为。

    三项分量的含义：

    * ``entropy``：生境体积分布的香农熵（除以 log k 归一化到 0–1）——分布越均匀越高
    * ``simpson``：1−Σp²，对"最大生境是否压倒性占比"更敏感
    * ``mean_spread``：各生境平均强度的极差 / 全 ROI 标准差——强度层面的分离度

    ``ith_score`` 取三者等权平均（都在 0–1 附近），权重不调，避免过度拟合临床终点。
    """
    mask = np.asarray(mask).astype(bool)
    if mask.sum() < 10:
        raise ValueError("ROI 体素太少（<10），无法评估异质性")
    habitat, hstats = habitat_partition(image, mask, k=k, feature=feature)

    fractions = np.array([h["fraction"] for h in hstats["habitats"]], dtype=float)
    means = np.array([h["mean_intensity"] if h["mean_intensity"] is not None else np.nan
                      for h in hstats["habitats"]], dtype=float)
    p = fractions[fractions > 0]
    entropy = float(-(p * np.log(p)).sum() / np.log(k)) if k > 1 else 0.0
    simpson = float(1 - (p ** 2).sum())

    vals = image.data[mask].astype(float)
    sd_all = float(np.nanstd(vals)) or 1.0
    raw_spread = float((np.nanmax(means) - np.nanmin(means)) / sd_all) if np.isfinite(means).sum() > 1 else 0.0
    # 用 x/(1+x) 映射到 0–1：直接 clip 会在 3 个生境、对比强烈的肿瘤上长期贴着 1.0，
    # 失去区分度（实测 head/neck 病例全部饱和），有界映射才能保留排序信息
    spread = raw_spread / (1.0 + raw_spread)

    score = float(np.mean([entropy, simpson, spread]))
    return {
        "ith_score": round(score, 4),
        "entropy": round(entropy, 4),
        "simpson": round(simpson, 4),
        "mean_spread": round(spread, 4),
        "k": k,
        "dominant_fraction": round(float(fractions.max()), 4),
        "n_voxels": int(mask.sum()),
        "note": "自定义复合指标，仅用于组内相对比较，非验证量表",
    }
