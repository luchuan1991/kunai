"""
基本假设检验封装 (fundamental hypothesis tests).

提供临床统计最基础的假设检验函数，统一返回简洁的 ``(statistic, p)`` 元组，
并提供 :func:`run_all` 批量入口，按分组变量自动选择参数/非参数检验。

方法选择规则（自动）：
  * 两组连续变量：两组均正态 -> 独立样本 t 检验（方差不齐用 Welch 校正）；
    任一组非正态 -> Mann-Whitney U 检验。
  * 多组连续变量：各组均正态 -> 单因素方差分析 (ANOVA)；否则 -> Kruskal-Wallis H 检验。
  * 分类变量：构建列联表；2x2 且任一期望频数 < 5 -> Fisher 精确检验；
    否则 Pearson 卡方检验（大表低期望频数时给出提示）。
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
import pandas as pd
from scipy import stats

from .config import ALPHA, NORMALITY_ALPHA, MIN_EXPECTED, SHAPIRO_MIN_N


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _clean(x) -> np.ndarray:
    """剔除 NaN 并转为 float 数组。"""
    return np.asarray([v for v in x if v == v], dtype=float)


def _as_table(observed) -> np.ndarray:
    """把 2 维 array-like / DataFrame 转成 float numpy 数组。"""
    if isinstance(observed, pd.DataFrame):
        observed = observed.to_numpy()
    table = np.asarray(observed, dtype=float)
    if table.ndim != 2:
        raise ValueError("列联表必须是二维的。")
    return table


def _expected(table: np.ndarray) -> np.ndarray:
    """独立假设下的期望频数。"""
    table = np.asarray(table, dtype=float)
    total = table.sum()
    if total == 0:
        return np.zeros_like(table)
    row_sum = table.sum(axis=1, keepdims=True)
    col_sum = table.sum(axis=0, keepdims=True)
    return row_sum * col_sum / total


def shapiro_pvalue(values) -> float:
    """Shapiro-Wilk 正态性检验 p 值（n < 3 返回 NaN）。"""
    a = _clean(values)
    if len(a) < SHAPIRO_MIN_N:
        return np.nan
    try:
        _, p = stats.shapiro(a)
        return float(p)
    except Exception:
        return np.nan


# ---------------------------------------------------------------------------
# 核心假设检验（统一返回 (statistic, p)）
# ---------------------------------------------------------------------------
def t_test(a, b, paired: bool = False):
    """
    两样本 t 检验。

    - 独立样本 (paired=False)：Student's t 检验（假设方差齐）。
    - 配对样本 (paired=True)：配对 t 检验。

    Returns
    -------
    (statistic, p) : tuple of float
    """
    xa, xb = _clean(a), _clean(b)
    if len(xa) < 2 or len(xb) < 2:
        raise ValueError("t 检验每组至少需要 2 个观测。")
    if paired:
        res = stats.ttest_rel(xa, xb)
    else:
        res = stats.ttest_ind(xa, xb, equal_var=True)
    return float(res.statistic), float(res.pvalue)


def mannwhitney(a, b):
    """
    Mann-Whitney U 检验（两独立样本，连续性校正）。

    Returns
    -------
    (U, p) : tuple of float
    """
    xa, xb = _clean(a), _clean(b)
    if len(xa) < 1 or len(xb) < 1:
        raise ValueError("Mann-Whitney U 检验每组至少需要 1 个观测。")
    res = stats.mannwhitneyu(xa, xb, use_continuity=True, alternative="two-sided")
    return float(res.statistic), float(res.pvalue)


def chi_square(observed_2d_table):
    """
    Pearson 卡方检验（独立性，不加连续性校正）。

    Parameters
    ----------
    observed_2d_table : 2-D array-like
        实际频数列联表。

    Returns
    -------
    (chi2, p, dof) : tuple
    """
    table = _as_table(observed_2d_table)
    chi2, p, dof, _ = stats.chi2_contingency(table, correction=False)
    return float(chi2), float(p), int(dof)


def fisher_exact(observed_2d_table):
    """
    Fisher 精确检验（仅限 2x2 表）。

    Returns
    -------
    (odds_ratio, p) : tuple of float
    """
    table = _as_table(observed_2d_table)
    if table.shape != (2, 2):
        raise ValueError("Fisher 精确检验仅支持 2x2 列联表。")
    odds_ratio, p = stats.fisher_exact(table.astype(int))
    return float(odds_ratio), float(p)


def anova(*groups):
    """
    单因素方差分析（one-way ANOVA，k >= 2 组）。

    Returns
    -------
    (F, p) : tuple of float
    """
    cleaned = [_clean(g) for g in groups]
    usable = [g for g in cleaned if len(g) >= 2]
    if len(usable) < 2:
        raise ValueError("ANOVA 至少需要 2 个组，且每组 >= 2 个观测。")
    F, p = stats.f_oneway(*usable)
    return float(F), float(p)


def kruskal(*groups):
    """
    Kruskal-Wallis H 检验（k >= 2 组独立样本）。

    Returns
    -------
    (H, p) : tuple of float
    """
    cleaned = [_clean(g) for g in groups]
    usable = [g for g in cleaned if len(g) >= 1]
    if len(usable) < 2:
        raise ValueError("Kruskal-Wallis 检验至少需要 2 个组。")
    H, p = stats.kruskal(*usable)
    return float(H), float(p)


# ---------------------------------------------------------------------------
# 批量入口
# ---------------------------------------------------------------------------
def _continuous_two_group(groups):
    """两组连续变量：正态 -> t 检验（必要时 Welch），否则 Mann-Whitney U。"""
    a, b = groups
    normal = (shapiro_pvalue(a) >= NORMALITY_ALPHA) and \
             (shapiro_pvalue(b) >= NORMALITY_ALPHA)
    if normal:
        try:
            _, p_lev = stats.levene(a, b, center="median")
            equal_var = bool(p_lev >= 0.05)
        except Exception:
            equal_var = False
        if equal_var:
            stat, p = t_test(a, b)
            method = "Student's t检验"
        else:
            res = stats.ttest_ind(a, b, equal_var=False)
            stat, p = float(res.statistic), float(res.pvalue)
            method = "Welch t检验"
    else:
        stat, p = mannwhitney(a, b)
        method = "Mann-Whitney U检验"
    return method, stat, p


def _continuous_multi_group(groups):
    """多组连续变量：各组均正态 -> ANOVA，否则 Kruskal-Wallis。"""
    all_normal = all(shapiro_pvalue(g) >= NORMALITY_ALPHA for g in groups)
    if all_normal:
        stat, p = anova(*groups)
        method = "单因素方差分析(ANOVA)"
    else:
        stat, p = kruskal(*groups)
        method = "Kruskal-Wallis H检验"
    return method, stat, p


def _categorical_test(table):
    """分类变量：2x2 且期望频数 <5 -> Fisher；否则卡方。"""
    arr = _as_table(table)
    exp = _expected(arr)
    min_exp = float(exp.min()) if exp.size else 0.0
    if arr.shape == (2, 2) and min_exp < MIN_EXPECTED:
        odds_ratio, p = fisher_exact(arr)
        return "Fisher精确检验", odds_ratio, p, f"statistic=OR(期望频数min={min_exp:.1f})"
    chi2, p, dof = chi_square(arr)
    note = ""
    if min_exp < MIN_EXPECTED:
        note = f"期望频数min={min_exp:.1f}<5，卡方近似可能不稳"
    return "Pearson卡方检验", chi2, p, note


def run_all(df: pd.DataFrame, group_col: str,
            continuous_cols: Optional[List[str]] = None,
            categorical_cols: Optional[List[str]] = None) -> pd.DataFrame:
    """
    按 ``group_col`` 批量做假设检验，返回统一的结果 DataFrame。

    - 连续列：自动选 t 检验 / Mann-Whitney U / ANOVA / Kruskal-Wallis。
    - 分类列：卡方 / Fisher 精确检验（按期望频数自动选择）。

    Parameters
    ----------
    df : pd.DataFrame
    group_col : str
        分组变量（2 组 -> 两样本检验；>=3 组 -> 多样本检验）。
    continuous_cols : list of str, optional
        连续变量列。为 None 时自动探测（数值型且唯一值 > 8）。
    categorical_cols : list of str, optional
        分类变量列。为 None 时自动探测（唯一值 2~8）。

    Returns
    -------
    pd.DataFrame
        列：variable, type, group_col, method, statistic, p_value,
        p_value_fmt, significant, note。
    """
    if group_col not in df.columns:
        raise ValueError(f"分组列 '{group_col}' 不存在。")

    levels = sorted(df[group_col].dropna().unique())
    if len(levels) < 2:
        raise ValueError(f"分组列 '{group_col}' 水平数 < 2，无法比较。")

    if continuous_cols is None and categorical_cols is None:
        from .data_loader import detect_categorical_columns, detect_continuous_columns
        continuous_cols = detect_continuous_columns(df, group_col=group_col)
        categorical_cols = detect_categorical_columns(df, group_col=group_col)
    continuous_cols = list(continuous_cols or [])
    categorical_cols = list(categorical_cols or [])

    rows = []

    for col in continuous_cols:
        if col not in df.columns:
            continue
        groups = [df[df[group_col] == lvl][col].dropna().values for lvl in levels]
        groups = [g for g in groups if len(g) > 0]
        if len(groups) < 2:
            continue
        try:
            if len(groups) == 2:
                method, stat, p = _continuous_two_group(groups)
            else:
                method, stat, p = _continuous_multi_group(groups)
            note = ""
        except Exception as exc:
            method, stat, p, note = "FAILED", np.nan, np.nan, str(exc)
        rows.append(_row(col, "连续", group_col, method, stat, p, note))

    for col in categorical_cols:
        if col not in df.columns:
            continue
        sub = df[[group_col, col]].dropna()
        table = pd.crosstab(sub[group_col], sub[col])
        if table.shape[0] < 2 or table.shape[1] < 2:
            continue
        try:
            method, stat, p, note = _categorical_test(table)
        except Exception as exc:
            method, stat, p, note = "FAILED", np.nan, np.nan, str(exc)
        rows.append(_row(col, "分类", group_col, method, stat, p, note))

    return pd.DataFrame(rows)


def _row(variable, vtype, group_col, method, stat, p, note) -> dict:
    from .utils import fmt_pvalue
    return {
        "variable": variable,
        "type": vtype,
        "group_col": group_col,
        "method": method,
        "statistic": round(stat, 3) if stat == stat else np.nan,
        "p_value": p,
        "p_value_fmt": fmt_pvalue(p),
        "significant": bool(p < ALPHA) if p == p else False,
        "note": note,
    }
