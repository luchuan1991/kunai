"""协变量平衡评估与 PSM 完整流程。"""
from __future__ import annotations

import pandas as pd

from .matching import (
    nearest_neighbor_matching,
    propensity_score,
    smd,
)


def balance_table(df: pd.DataFrame, treatment: str, covariates: list,
                  matched_idx: list = None) -> pd.DataFrame:
    """
    计算各协变量的标准化均差（SMD）。

    参数
    ----
    df : DataFrame
        数据。
    treatment : str
        处理变量列名（0/1）。
    covariates : list
        协变量列名。
    matched_idx : list, 可选
        匹配后样本索引列表；为 None 时评估匹配前（全体样本）。

    返回
    ----
    DataFrame
        列：covariate、SMD。
    """
    sub = df if matched_idx is None else df.loc[matched_idx]

    rows = []
    for cov in covariates:
        g0 = sub.loc[sub[treatment] == 0, cov].dropna()
        g1 = sub.loc[sub[treatment] == 1, cov].dropna()
        rows.append({"covariate": cov, "SMD": smd(g1, g0)})
    return pd.DataFrame(rows)


def run_psm(df: pd.DataFrame, treatment: str,
            covariates: list, caliper: float = None, ratio: int = 1) -> dict:
    """
    完整 PSM 流程：估计 PS → 贪心最近邻匹配 → 输出匹配前后 SMD 对比。

    参数
    ----
    df : DataFrame
        数据。
    treatment : str
        处理变量列名（0/1）。
    covariates : list
        协变量列名。
    caliper : float, 可选
        最大允许 PS 距离，None 表示不限制。
    ratio : int
        每个治疗样本匹配的对照数（默认 1）。

    返回
    ----
    dict
        键：balance（匹配前后 SMD 对比表）、matched_idx（匹配样本索引）、
        n_treated / n_control（匹配后两组样本数）、propensity_score（PS 序列）。
    """
    ps = propensity_score(df, treatment, covariates)

    treat = df.loc[ps.index, treatment]
    ps_treated = ps[treat == 1]
    ps_control = ps[treat == 0]

    matched_idx = nearest_neighbor_matching(ps_treated, ps_control,
                                            caliper=caliper, ratio=ratio)

    before = balance_table(df, treatment, covariates)
    after = balance_table(df, treatment, covariates, matched_idx)

    balance = before.rename(columns={"SMD": "SMD_before"}).merge(
        after.rename(columns={"SMD": "SMD_after"}), on="covariate"
    )

    matched_df = df.loc[matched_idx]
    n_treated = int((matched_df[treatment] == 1).sum())
    n_control = int((matched_df[treatment] == 0).sum())

    return {
        "balance": balance,
        "matched_idx": matched_idx,
        "n_treated": n_treated,
        "n_control": n_control,
        "propensity_score": ps,
    }
