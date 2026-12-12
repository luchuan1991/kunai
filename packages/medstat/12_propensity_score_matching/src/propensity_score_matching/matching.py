"""倾向性评分计算与贪心最近邻匹配。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm


def propensity_score(df: pd.DataFrame, treatment: str,
                     covariates: list) -> pd.Series:
    """
    用逻辑回归估计倾向性评分 P(treatment=1 | covariates)。

    使用 ``statsmodels.api.Logit`` 拟合 treatment ~ covariates（含截距），
    返回每个样本的预测概率，索引与输入 DataFrame 对齐。

    参数
    ----
    df : DataFrame
        数据。
    treatment : str
        处理变量列名（0/1）。
    covariates : list
        用于估计 PS 的协变量列名。

    返回
    ----
    pd.Series
        倾向性评分（0~1），索引为 df 中无缺失样本的原始索引。
    """
    covariates = list(covariates)
    cols = [treatment] + covariates
    sub = df.dropna(subset=cols).copy()

    y = sub[treatment].astype(float)
    X = sm.add_constant(sub[covariates].astype(float))

    model = sm.Logit(y, X).fit(disp=0)
    ps = model.predict(X)

    return pd.Series(ps, index=sub.index, name="propensity_score")


def smd(group1, group2) -> float:
    """
    计算两组间的标准化均差（Standardized Mean Difference）。

    SMD = (mean1 - mean2) / pooled_std，
    其中 pooled_std = sqrt((var1 + var2) / 2)，var 使用样本方差（ddof=1）。
    """
    g1 = np.asarray(group1, dtype=float)
    g2 = np.asarray(group2, dtype=float)

    if len(g1) == 0 or len(g2) == 0:
        return float("nan")

    mean1, mean2 = g1.mean(), g2.mean()
    var1 = g1.var(ddof=1)
    var2 = g2.var(ddof=1)
    pooled = np.sqrt((var1 + var2) / 2.0)

    if pooled == 0:
        return 0.0
    return float((mean1 - mean2) / pooled)


def nearest_neighbor_matching(ps_treated: pd.Series, ps_control: pd.Series,
                              caliper: float = None, ratio: int = 1) -> list:
    """
    贪心最近邻匹配（不放回）。

    对每个治疗样本（treatment=1），在对照样本（treatment=0）中寻找倾向性评分
    距离（绝对值差）最小者进行配对。按治疗组 PS 升序依次匹配（先匹配 PS 较低、
    更靠近对照组分布的治疗样本），在治疗组多于对照组时保留与对照组更接近的样本，
    从而改善匹配后协变量平衡。每个对照样本最多被匹配一次；``ratio`` 控制每个
    治疗样本匹配的对照数。

    参数
    ----
    ps_treated : pd.Series
        治疗组 PS，索引为原始 df 索引。
    ps_control : pd.Series
        对照组 PS，索引为原始 df 索引。
    caliper : float, 可选
        最大允许 PS 距离；超过则放弃该治疗样本的匹配。None 表示不限制。
    ratio : int
        每个治疗样本匹配的对照数（默认 1）。

    返回
    ----
    list
        匹配后样本的原始索引列表（治疗组 + 对照组的并集，去重）。
    """
    if ratio < 1:
        raise ValueError("ratio must be >= 1")

    t_idx = ps_treated.index.to_numpy()
    t_ps = ps_treated.to_numpy(dtype=float)
    c_idx = ps_control.index.to_numpy()
    c_ps = ps_control.to_numpy(dtype=float)

    available = list(range(len(c_ps)))  # 尚未被匹配的对照位置
    matched_pairs = []                  # [(treated_index, control_index), ...]

    # 治疗组按 PS 升序匹配：先匹配 PS 较低、与对照组重叠更好的样本，
    # 在治疗组样本数多于对照组时可保留平衡性更好的样本
    order = np.argsort(t_ps)

    for pos in order:
        for _ in range(ratio):
            if not available:
                break
            avail = np.asarray(available, dtype=int)
            dists = np.abs(c_ps[avail] - t_ps[pos])
            k = int(np.argmin(dists))
            best_control_pos = avail[k]

            if caliper is not None and dists[k] > caliper:
                break  # 卡钳内无可用对照，放弃该治疗样本的后续匹配

            matched_pairs.append((t_idx[pos], c_idx[best_control_pos]))
            available.remove(best_control_pos)

    # 返回匹配样本索引并集（保持配对顺序、去重）
    seen = set()
    matched_idx = []
    for t, c in matched_pairs:
        if t not in seen:
            seen.add(t)
            matched_idx.append(t)
        if c not in seen:
            seen.add(c)
            matched_idx.append(c)
    return matched_idx
