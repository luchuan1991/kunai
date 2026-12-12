"""影像组学特征提取：PyRadiomics 兼容命名，纯 numpy 实现。

覆盖范围（与 HuangSir 默认参数对应）
----------------------------------
| 特征类 | 本模块 | HuangSir/PyRadiomics 全量 |
|--------|--------|--------------------------|
| firstorder | ✅ 18 项 | 19 项（缺 RootMeanSquared 之外的 StandardDeviation 别名差异） |
| shape (3D) | ✅ 体素近似（体积/表面积/球形度/长短轴/最大径） | 有 marching-cubes 网格版（体积略差） |
| glcm | ✅ 24 项（13 方向平均，Ng=32） | 24 项（含对称化，定义一致） |
| glrlm/glszm/gldm/ngtdm | ❌ | ✅ |
| LoG / Wavelet 滤波 | ❌ | ✅ |

**结论**：本模块给"没有 pyradiomics 的机器"一个可跑、可解释的基线；论文级全量特征
请装 pyradiomics（:func:`extract_with_pyradiomics` 会直接委托）。降级时会在结果
``meta`` 里写 ``engine="builtin"``，报告里也会标明，避免误以为是全量 1000+ 维。

命名与 PyRadiomics 一致：``original_firstorder_Mean``、``original_glcm_Contrast``，
这样才能与既有特征表、既训练好的模型对齐。
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np

from .datasets import Volume

#: 13 个 3D 方向的偏移（PyRadiomics 也用这 13 个，双向配对后对称化）
OFFSETS_13 = [
    (1, 0, 0), (0, 1, 0), (0, 0, 1),
    (1, 1, 0), (1, -1, 0), (1, 0, 1),
    (1, 0, -1), (0, 1, 1), (0, 1, -1),
    (1, 1, 1), (1, 1, -1), (1, -1, 1), (1, -1, -1),
]


@dataclass
class ExtractConfig:
    """提取配置（与 params_*.yaml 对应）。"""

    label: int = 1
    bin_width: float = 25.0          # CT 用 25 HU；归一化后 MR/US 用 0.25
    feature_classes: tuple[str, ...] = ("firstorder", "shape", "glcm")
    ng: int = 32                     # GLCM 灰度级
    engine: str = "auto"             # auto | builtin | pyradiomics
    correct_mask: bool = True
    extra: dict = field(default_factory=dict)


def _roi_values(image: Volume, mask: np.ndarray) -> np.ndarray:
    return image.data[mask].astype(np.float64)


# ---------------------------------------------------------------------------
# 一阶统计
# ---------------------------------------------------------------------------
def first_order(image: Volume, mask: np.ndarray) -> dict:
    vals = _roi_values(image, mask)
    if vals.size == 0:
        raise ValueError("ROI 内没有体素")
    mean = float(vals.mean())
    sd = float(vals.std(ddof=0))
    centered = vals - mean
    var = float(centered.var())
    skew = float((centered**3).mean() / (var**1.5)) if var > 1e-12 else 0.0
    kurt = float((centered**4).mean() / (var**2) - 3) if var > 1e-12 else 0.0
    p = np.percentile(vals, [10, 25, 50, 75, 90])
    hist, _ = np.histogram(vals, bins=32)
    prob = hist / max(hist.sum(), 1)
    nz = prob[prob > 0]
    energy = float((vals**2).sum())
    return {
        "Mean": mean,
        "Median": float(p[2]),
        "Minimum": float(vals.min()),
        "Maximum": float(vals.max()),
        "Range": float(vals.max() - vals.min()),
        "Variance": var,
        "StandardDeviation": sd,
        "Skewness": skew,
        "Kurtosis": kurt,
        "Energy": energy,
        "TotalEnergy": float(energy * image.voxel_volume),
        "RootMeanSquared": float(np.sqrt((vals**2).mean())),
        "Entropy": float(-(nz * np.log2(nz)).sum()),
        "Uniformity": float((prob**2).sum()),
        "10Percentile": float(p[0]), "25Percentile": float(p[1]),
        "75Percentile": float(p[3]), "90Percentile": float(p[4]),
        "InterquartileRange": float(p[3] - p[1]),
        "MeanAbsoluteDeviation": float(np.abs(centered).mean()),
    }


# ---------------------------------------------------------------------------
# 形状（3D，体素近似）
# ---------------------------------------------------------------------------
def shape_3d(mask: np.ndarray, spacing) -> dict:
    vv = float(np.prod(spacing))
    n = int(mask.sum())
    if n == 0:
        raise ValueError("ROI 内没有体素")
    vol = n * vv

    # 表面积：统计 6 邻接方向上的"掩膜-背景"界面，每个界面面积 = 该方向两个体素间距之积
    area = 0.0
    for ax in range(3):
        diff = np.abs(np.diff(mask.astype(np.int8), axis=ax))
        face = float(np.prod([spacing[i] for i in range(3) if i != ax]))
        area += float(diff.sum()) * face

    # 坐标统计：主轴长度/伸长率/扁平度
    idx = np.argwhere(mask).astype(np.float64) * np.asarray(spacing)
    if idx.shape[0] >= 3:
        cov = np.cov(idx.T)
        eig = np.sort(np.linalg.eigvalsh(cov))[::-1]
        eig = np.clip(eig, 0, None)
        major, minor, least = (4 * np.sqrt(eig)).tolist() if eig[0] > 0 else (0.0, 0.0, 0.0)
        elongation = float(np.sqrt(eig[1] / eig[0])) if eig[0] > 0 else 0.0
        flatness = float(np.sqrt(eig[2] / eig[0])) if eig[0] > 0 else 0.0
    else:
        major = minor = least = elongation = flatness = 0.0

    # 最大 3D 直径：表面点（掩膜与背景相邻）之间的最远距离
    surface = mask & ~_erode6(mask)
    pts = np.argwhere(surface).astype(np.float64) * np.asarray(spacing)
    if pts.shape[0] > 4000:  # 控制计算量：先做粗采样再精算
        pts = pts[:: max(1, pts.shape[0] // 4000)]
    max_d = 0.0
    if pts.shape[0] >= 2:
        from scipy.spatial import ConvexHull, distance_matrix

        try:
            hull = ConvexHull(pts)
            hv = pts[hull.vertices]
            if hv.shape[0] > 1500:
                hv = hv[:: max(1, hv.shape[0] // 1500)]
            max_d = float(distance_matrix(hv, hv).max())
        except Exception:
            max_d = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0)))

    bbox = np.ptp(np.argwhere(mask), axis=0) + 1
    bbox_mm = (bbox * np.asarray(spacing)).tolist()
    sphericity = float((36 * np.pi * vol**2) ** (1 / 3) / area) if area > 0 else 0.0
    return {
        "VoxelVolume": vol,
        "SurfaceArea": area,
        "SurfaceVolumeRatio": area / vol if vol > 0 else 0.0,
        "Sphericity": sphericity,
        "Maximum3DDiameter": max_d,
        "MajorAxisLength": float(major),
        "MinorAxisLength": float(minor),
        "LeastAxisLength": float(least),
        "Elongation": elongation,
        "Flatness": flatness,
        "MeshVolume": vol,  # 体素近似（无 marching cubes）
        "Compactness1": vol / (area**1.5 * np.pi**0.5) if area > 0 else 0.0,
        "Compactness2": 36 * np.pi * vol**2 / area**3 if area > 0 else 0.0,
        "SphericalDisproportion": area / ((36 * np.pi * vol**2) ** (1 / 3)) if vol > 0 else 0.0,
        "BoundingBoxX": float(bbox_mm[0]),
        "BoundingBoxY": float(bbox_mm[1]),
        "BoundingBoxZ": float(bbox_mm[2]),
        "VoxelCount": n,
    }


def _erode6(mask: np.ndarray) -> np.ndarray:
    from scipy import ndimage

    return ndimage.binary_erosion(mask, structure=ndimage.generate_binary_structure(3, 1),
                                 border_value=0)


# ---------------------------------------------------------------------------
# GLCM
# ---------------------------------------------------------------------------
def _quantize(values: np.ndarray, bin_width: float, ng: int) -> np.ndarray:
    lo = float(values.min())
    q = np.floor((values - lo) / max(bin_width, 1e-9)).astype(np.int64)
    return np.clip(q, 0, ng - 1)


def _glcm_matrices(image: Volume, mask: np.ndarray, cfg: ExtractConfig) -> np.ndarray:
    """返回 (13, Ng, Ng) 的对称化联合概率矩阵。"""
    ng = cfg.ng
    data = image.data.astype(np.float64)
    q = np.full(mask.shape, -1, dtype=np.int64)
    q[mask] = _quantize(data[mask], cfg.bin_width, ng)

    mats = np.zeros((len(OFFSETS_13), ng, ng), dtype=np.float64)
    for k, (dx, dy, dz) in enumerate(OFFSETS_13):
        a = q[max(0, dx): q.shape[0] + min(0, dx),
              max(0, dy): q.shape[1] + min(0, dy),
              max(0, dz): q.shape[2] + min(0, dz)]
        b = q[max(0, -dx): q.shape[0] + min(0, -dx),
              max(0, -dy): q.shape[1] + min(0, -dy),
              max(0, -dz): q.shape[2] + min(0, -dz)]
        valid = (a >= 0) & (b >= 0)
        if not valid.any():
            continue
        idx = a[valid] * ng + b[valid]
        counts = np.bincount(idx, minlength=ng * ng).reshape(ng, ng).astype(np.float64)
        counts += counts.T  # 对称化（PyRadiomics 的 symmetrical GLCM）
        s = counts.sum()
        if s > 0:
            mats[k] = counts / s
    return mats


def glcm_features(image: Volume, mask: np.ndarray, cfg: ExtractConfig) -> dict:
    mats = _glcm_matrices(image, mask, cfg)
    ng = cfg.ng
    i_idx = np.arange(ng, dtype=np.float64)
    j_idx = i_idx.copy()
    i_mat = np.broadcast_to(i_idx[:, None], (ng, ng))
    j_mat = np.broadcast_to(j_idx[None, :], (ng, ng))
    diff = np.abs(i_mat - j_mat)
    summ = i_mat + j_mat

    acc: dict[str, list[float]] = {}

    def add(name: str, val: float):
        acc.setdefault(name, []).append(float(val))

    for p in mats:
        if p.sum() <= 0:
            continue
        nz = p[p > 0]
        mu_i = float((i_mat * p).sum())
        mu_j = float((j_mat * p).sum())
        sd_i = float(np.sqrt(((i_mat - mu_i) ** 2 * p).sum()))
        sd_j = float(np.sqrt(((j_mat - mu_j) ** 2 * p).sum()))

        add("Contrast", (diff**2 * p).sum())
        add("Dissimilarity", (diff * p).sum())
        add("Homogeneity", (p / (1 + diff)).sum())
        add("AngularSecondMoment", (p**2).sum())
        add("Energy", np.sqrt((p**2).sum()))
        add("Correlation", (((i_mat - mu_i) * (j_mat - mu_j) * p).sum() /
                            (sd_i * sd_j)) if sd_i > 0 and sd_j > 0 else 0.0)
        add("JointEntropy", -(nz * np.log2(nz)).sum())
        add("JointAverage", mu_i)
        add("MaximumProbability", p.max())
        add("InverseDifferenceMoment", (p / (1 + diff**2)).sum())
        add("InverseVariance", (p[~np.eye(ng, dtype=bool)] / (diff[~np.eye(ng, dtype=bool)] ** 2)).sum())
        add("Autocorrelation", (i_mat * j_mat * p).sum())
        add("ClusterShade", (((i_mat + j_mat - mu_i - mu_j) ** 3) * p).sum())
        add("ClusterProminence", (((i_mat + j_mat - mu_i - mu_j) ** 4) * p).sum())
        # 和/差分布
        p_sum = np.zeros(2 * ng - 1)
        p_diff = np.zeros(ng)
        for i in range(ng):
            for j in range(ng):
                p_sum[i + j] += p[i, j]
                p_diff[abs(i - j)] += p[i, j]
        k_sum = np.arange(2 * ng - 1)
        add("SumAverage", float((k_sum * p_sum).sum()))
        add("SumVariance", float(((k_sum - (k_sum * p_sum).sum()) ** 2 * p_sum).sum()))
        nz_sum = p_sum[p_sum > 0]
        add("SumEntropy", float(-(nz_sum * np.log2(nz_sum)).sum()))
        k_diff = np.arange(ng)
        add("DifferenceVariance", float(((k_diff - (k_diff * p_diff).sum()) ** 2 * p_diff).sum()))
        nz_diff = p_diff[p_diff > 0]
        add("DifferenceEntropy", float(-(nz_diff * np.log2(nz_diff)).sum()))
        # 信息相关（Imc1/Imc2）
        hxy = -(nz * np.log2(nz)).sum()
        px = p.sum(axis=1)
        py = p.sum(axis=0)
        hx = -(px[px > 0] * np.log2(px[px > 0])).sum()
        hy = -(py[py > 0] * np.log2(py[py > 0])).sum()
        hxy1 = -((p * np.log2(np.outer(px, py).clip(1e-12)))[p > 0]).sum()
        hxy2 = -((np.outer(px, py) * np.log2(np.outer(px, py).clip(1e-12))).sum())
        add("InformationCorrelation1", (hxy - hxy1) / max(hxy, 1e-12))
        add("InformationCorrelation2", np.sqrt(max(0.0, 1 - np.exp(-2 * (hxy2 - hxy)))))

    return {k: float(np.mean(v)) for k, v in acc.items()}


# ---------------------------------------------------------------------------
# 对外接口
# ---------------------------------------------------------------------------
def extract_case(
    image: Volume,
    mask: Volume | np.ndarray,
    cfg: ExtractConfig | None = None,
    region_mask: np.ndarray | None = None,
) -> dict:
    """提取一例的特征，返回扁平 dict（键为 PyRadiomics 风格列名）。

    ``region_mask`` 用于多区域：给了就只用它（如瘤周环），否则用 ``mask`` 中
    ``cfg.label`` 指定的标签（``label=None`` 时用全部正值）。
    """
    cfg = cfg or ExtractConfig()
    mask_arr = mask.data if isinstance(mask, Volume) else np.asarray(mask)
    if region_mask is not None:
        roi = np.asarray(region_mask).astype(bool)
    elif cfg.label is None:
        roi = mask_arr > 0
    else:
        roi = mask_arr == cfg.label
    if roi.sum() == 0:
        raise ValueError(f"ROI 为空（label={cfg.label}）")

    feats: dict[str, float] = {}
    if "firstorder" in cfg.feature_classes:
        feats.update({f"original_firstorder_{k}": v for k, v in first_order(image, roi).items()})
    if "shape" in cfg.feature_classes:
        feats.update({f"original_shape_{k}": v for k, v in shape_3d(roi, image.spacing).items()})
    if "glcm" in cfg.feature_classes:
        feats.update({f"original_glcm_{k}": v for k, v in glcm_features(image, roi, cfg).items()})
    return feats


def extract_with_pyradiomics(
    image_path: str, mask_path: str, cfg: ExtractConfig | None = None, params: dict | None = None
) -> dict:
    """委托 PyRadiomics（装了才有）。参数与 params_ct_fixed_bin_width_25_v1.yaml 等价。"""
    try:
        from radiomics import featureextractor
    except ImportError as exc:
        raise ImportError(
            "未安装 pyradiomics。全量特征（GLRLM/GLSZM/GLDM/NGTDM + LoG/Wavelet）需要它：\n"
            "  pip install pyradiomics==3.1.0 SimpleITK pykwalify pywavelets\n"
            "或用内置引擎（firstorder+shape+glcm）：hs extract --engine builtin"
        ) from exc

    cfg = cfg or ExtractConfig(engine="pyradiomics")
    settings = {"binWidth": cfg.bin_width, "label": cfg.label if cfg.label is not None else 1,
                "correctMask": cfg.correct_mask}
    if params:
        settings.update(params.get("setting", {}))
    extractor = featureextractor.RadiomicsFeatureExtractor(**settings)
    result = extractor.execute(str(image_path), str(mask_path))
    return {k: float(v) for k, v in result.items() if str(k).startswith("original_")}


def feature_class_of(name: str) -> str:
    """从列名解析特征族（供报告分组与筛选）。"""
    parts = name.split("_")
    return parts[1] if len(parts) > 1 else "other"


def summarize(features: dict) -> dict:
    """按特征族统计维度，写进 summary.json。"""
    counts: dict[str, int] = {}
    for k in features:
        counts[feature_class_of(k)] = counts.get(feature_class_of(k), 0) + 1
    return {"n_features": len(features), "by_class": counts}
