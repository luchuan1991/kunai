"""轨迹特征提取模块（对应需求 R2）。

每患者对 ``time`` 提取 6 类轨迹特征（全部向量化，2000 患者 <2s）：
斜率（OLS 回归系数）、变化速度（首末差分/时间跨度）、加速度（二次项系数 b2）、
波动度（残差标准差 + 变异系数）、曲线下面积 AUC（trapezoid 积分）、
转折点（最大一阶差分绝对值到达时点）。

顶层仅 import numpy + ``medlongitudinal._utils``；pandas 经 ``_get_pandas()`` 局部导入。
"""

from __future__ import annotations

import warnings
from typing import List, Optional

import numpy as np

from medlongitudinal._utils import _as_codes, _get_pandas, _group_stats, validate_long

__all__ = ["extract_trajectory_features"]

_ALL_FEATURES = [
    "slope",
    "intercept",
    "velocity",
    "acceleration",
    "fluctuation",
    "cv",
    "auc",
    "change_point",
]


def extract_trajectory_features(data, subject_id: str = "subject_id", time: str = "time",
                                value: str = "value", features: Optional[List[str]] = None,
                                min_points: int = 2):
    """每患者提取轨迹特征（R2，向量化）。

    features=None → 全部：slope, intercept, velocity, acceleration, fluctuation,
    cv, auc, change_point。单患者时点 < min_points → 对应列 NaN + warnings.warn。

    参数:
        data: 长格式 DataFrame（含 subject_id/time/value 列）。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        features: 特征列名列表（None 表示全部）。
        min_points: 最少时点数，不足者对应特征置 NaN。

    返回:
        pandas.DataFrame(subject_id, [各特征列])。
    """
    pd = _get_pandas()
    if features is None:
        selected = list(_ALL_FEATURES)
    else:
        selected = list(features)
        unknown = [f for f in selected if f not in _ALL_FEATURES]
        if unknown:
            raise ValueError(f"未知特征列：{unknown}（可选 {_ALL_FEATURES}）")

    df = validate_long(data, subject_id, time, value)
    sid, sizes, offsets = _as_codes(df[subject_id].to_numpy())
    stats = _group_stats(
        df[time].to_numpy(dtype=float), df[value].to_numpy(dtype=float), sid, sizes, offsets
    )
    uniques = df[subject_id].drop_duplicates().to_numpy()

    out = pd.DataFrame({subject_id: uniques})
    for f in selected:
        out[f] = stats[f]

    mask = sizes < min_points
    if bool(mask.any()):
        warnings.warn(
            f"检测到 {int(mask.sum())} 个患者时点数 < {min_points}，对应特征置 NaN",
            stacklevel=2,
        )
        pos = np.where(mask)[0]
        out.iloc[pos, 1:] = np.nan
    return out
