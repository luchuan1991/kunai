# -*- coding: utf-8 -*-
"""
stats —— 临床统计（开源实现）。

提供 clinic_stats（组间基线比较）、hosmer_lemeshow_test（拟合优度）。
"""
import numpy as np
import pandas as pd
from scipy.stats import chi2, ttest_ind, mannwhitneyu, chi2_contingency


def _single_test(x, y, is_continuous):
    """单变量检验，返回 p 值。"""
    x = np.asarray(x)
    y = np.asarray(y).ravel()
    try:
        if is_continuous:
            g0 = x[y == 0]
            g1 = x[y == 1]
            if len(g0) >= 2 and len(g1) >= 2:
                _, p = mannwhitneyu(g0, g1)
            else:
                p = np.nan
        else:
            tab = pd.crosstab(pd.Series(x), pd.Series(y))
            if tab.shape[0] >= 2 and tab.shape[1] >= 2:
                _, p, _, _ = chi2_contingency(tab, correction=True)
            else:
                p = np.nan
    except Exception:
        p = np.nan
    return p


def clinic_stats(data, stats_columns=None, label_column='label', group_column=None,
                 continuous_columns=None, pretty=True, verbose=False):
    """临床基线统计表。

    返回 DataFrame，至少包含 feature_name 与 pvalue（float）两列；
    pretty=True 时额外把 pvalue 格式化为字符串用于展示（保留原数值列 pvalue）。
    """
    data = pd.DataFrame(data)
    if stats_columns is None:
        stats_columns = [c for c in data.columns
                         if c not in (label_column, group_column, 'ID')]
    if continuous_columns is None:
        continuous_columns = []
        for c in stats_columns:
            if c not in data.columns:
                continue
            col = data[c]
            if pd.api.types.is_numeric_dtype(col) and col.nunique() > 5:
                continuous_columns.append(c)
    continuous_set = set(continuous_columns)
    y = data[label_column].values.ravel()
    rows = []
    for c in stats_columns:
        if c not in data.columns:
            continue
        is_cont = c in continuous_set
        p = _single_test(data[c].values, y, is_cont)
        rows.append({'feature_name': c, 'pvalue': p})
    out = pd.DataFrame(rows)
    if pretty:
        out['pvalue_str'] = out['pvalue'].apply(
            lambda p: '<0.001' if pd.notna(p) and p < 0.001 else
            (f'{p:.4f}' if pd.notna(p) else ''))
    return out


def hosmer_lemeshow_test(y_true, y_pred, bins=10, remap=False, **kwargs):
    """Hosmer-Lemeshow 拟合优度检验，返回 (chi2_statistic, pvalue)。"""
    y_true = np.asarray(y_true).ravel().astype(float)
    y_pred = np.asarray(y_pred)
    if y_pred.ndim == 2 and y_pred.shape[1] >= 2:
        y_pred = y_pred[:, 1]
    y_pred = y_pred.ravel().astype(float)
    # 分 bin（按预测概率分位）
    if len(y_true) <= bins:
        bins = max(2, len(y_true) - 1)
    edges = np.unique(np.quantile(y_pred, np.linspace(0, 1, bins + 1)))
    if len(edges) < 2:
        return (np.nan, np.nan)
    bin_ids = np.digitize(y_pred, edges[1:-1])
    stat = 0.0
    for b in np.unique(bin_ids):
        mask = bin_ids == b
        n = mask.sum()
        if n == 0:
            continue
        o = y_true[mask].sum()
        e = y_pred[mask].sum()
        if e <= 0 or e >= n:
            continue
        stat += (o - e) ** 2 / (e * (1 - e / n))
    df = max(1, len(edges) - 2)
    p = 1 - chi2.cdf(stat, df) if stat > 0 else 1.0
    return (float(stat), float(p))
