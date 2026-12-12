"""亚组分析：按亚组水平拟合 treatment 的 logistic，并做 treatment×subgroup 交互检验。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats


def _fit_logit_or(df, outcome, treatment, covariates):
    """在单个数据子集上拟合 logistic，返回 treatment 的 OR/CI/p。

    当亚组内结局/暴露无变异导致完全分离（无法估计 OR）时返回 NaN。
    """
    try:
        X = df[[treatment] + list(covariates)].astype(float)
        X = sm.add_constant(X)
        y = df[outcome].astype(float)
        fit = sm.Logit(y, X).fit(disp=0)
        coef = float(fit.params[treatment])
        ci = fit.conf_int().loc[treatment].values
        p = float(fit.pvalues[treatment])
        return float(np.exp(coef)), float(np.exp(ci[0])), float(np.exp(ci[1])), p
    except Exception:
        return np.nan, np.nan, np.nan, np.nan


def interaction_test(df, outcome, treatment, subgroup_var, covariates=None):
    """
    用似然比检验（LR test）检验 treatment×subgroup 交互项。

    null 模型：outcome ~ treatment + subgroup(虚拟) + covariates
    full 模型：null + treatment×subgroup 交互项

    Returns
    -------
    (lr_stat, df, p_value)
    """
    covariates = list(covariates or [])
    df = df.dropna(subset=[outcome, treatment, subgroup_var] + covariates).copy()
    y = df[outcome].astype(float)

    base = df[[treatment] + covariates].astype(float).reset_index(drop=True)
    dummies = pd.get_dummies(df[subgroup_var], prefix=subgroup_var, dtype=float)
    # 去掉第一水平作为参照，避免与截距共线
    dummies = dummies.iloc[:, 1:].reset_index(drop=True)
    inter = dummies.mul(df[treatment].astype(float).values, axis=0)
    inter.columns = [f"{treatment}x{c}" for c in dummies.columns]

    X_null = sm.add_constant(pd.concat([base, dummies], axis=1))
    X_full = sm.add_constant(pd.concat([base, dummies, inter], axis=1))

    fit_null = sm.Logit(y, X_null).fit(disp=0)
    fit_full = sm.Logit(y, X_full).fit(disp=0)

    lr = 2.0 * (fit_full.llf - fit_null.llf)
    df_inter = int(dummies.shape[1])
    p = float(stats.chi2.sf(lr, df_inter))
    return lr, df_inter, p


def subgroup_analysis(df, outcome, treatment, subgroup_var, covariates=None):
    """
    亚组分析：对 subgroup_var 的每个水平拟合 treatment 的 logistic，并做交互检验。

    Parameters
    ----------
    df : pandas.DataFrame
        原始数据。
    outcome : str
        结局变量列名（0/1）。
    treatment : str
        主要暴露/治疗变量列名。
    subgroup_var : str
        亚组变量列名。
    covariates : list of str, optional
        需要调整的协变量列名。

    Returns
    -------
    pandas.DataFrame
        每行一个亚组水平，含 level、n、n_events、or、ci_low、ci_high、p_value。
        交互检验结果存于 DataFrame.attrs：
          - "p_interaction"、- "lr_stat"、- "df_interaction"
    """
    covariates = list(covariates or [])
    df = df.dropna(subset=[outcome, treatment, subgroup_var] + covariates).copy()

    rows = []
    for level in sorted(df[subgroup_var].unique()):
        sub = df[df[subgroup_var] == level]
        or_val, ci_low, ci_high, p = _fit_logit_or(sub, outcome, treatment, covariates)
        rows.append({
            "level": level,
            "n": int(len(sub)),
            "n_events": int(sub[outcome].astype(float).sum()),
            "or": or_val,
            "ci_low": ci_low,
            "ci_high": ci_high,
            "p_value": p,
        })

    results = pd.DataFrame(rows)

    lr, df_inter, p_inter = interaction_test(df, outcome, treatment, subgroup_var, covariates)
    results.attrs["lr_stat"] = lr
    results.attrs["df_interaction"] = df_inter
    results.attrs["p_interaction"] = p_inter
    results.attrs["treatment"] = treatment
    results.attrs["subgroup_var"] = subgroup_var

    return results
