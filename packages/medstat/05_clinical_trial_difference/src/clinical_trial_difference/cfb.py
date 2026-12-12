"""
Change-from-baseline (CFB) 分析。

对每个分组计算基线、随访及 change-from-baseline 的 mean±SD，
并对两组间 change 做假设检验：正态时用 t 检验（方差不齐 Welch 校正），
非正态时用 Mann-Whitney U 检验。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .utils import fmt_mean_sd, fmt_median_iqr, fmt_pvalue, summarize_continuous


def _clean(x) -> np.ndarray:
    """剔除 NaN 并转为 float 数组。"""
    return np.asarray([v for v in x if v == v], dtype=float)


def _shapiro_p(values) -> float:
    """Shapiro-Wilk 正态性检验 p 值（n < 3 返回 NaN）。"""
    a = _clean(values)
    if len(a) < 3:
        return np.nan
    try:
        _, p = stats.shapiro(a)
        return float(p)
    except Exception:
        return np.nan


def _compare_two_changes(a, b):
    """
    两组 change 的组间比较。

    两组均正态 -> 独立样本 t 检验（Levene 判方差齐，不齐则 Welch）；
    否则 -> Mann-Whitney U 检验。
    返回 (method, statistic, p)。
    """
    a, b = _clean(a), _clean(b)
    normal = (_shapiro_p(a) >= 0.05) and (_shapiro_p(b) >= 0.05)
    if normal:
        try:
            _, p_lev = stats.levene(a, b, center="median")
            equal_var = bool(p_lev >= 0.05)
        except Exception:
            equal_var = False
        res = stats.ttest_ind(a, b, equal_var=equal_var)
        method = "独立样本 t 检验" if equal_var else "Welch t 检验"
        return method, float(res.statistic), float(res.pvalue)
    res = stats.mannwhitneyu(a, b, use_continuity=True, alternative="two-sided")
    return "Mann-Whitney U 检验", float(res.statistic), float(res.pvalue)


def cfb(df: pd.DataFrame, group_col: str, baseline_col: str,
        followup_col: str) -> pd.DataFrame:
    """
    计算各组的 change-from-baseline 并做组间比较。

    Parameters
    ----------
    df : pd.DataFrame
    group_col : str
        分组变量（2 组）。
    baseline_col : str
        基线值列名。
    followup_col : str
        随访值列名。

    Returns
    -------
    pd.DataFrame
        每行一组（末行为组间比较），列包含 group, n, baseline(mean±SD),
        followup(mean±SD), change(mean±SD), change median[IQR], method,
        statistic, p_value, p_value_fmt。
    """
    for col in (group_col, baseline_col, followup_col):
        if col not in df.columns:
            raise ValueError(f"列 '{col}' 不存在。")

    levels = sorted(df[group_col].dropna().unique())
    data = df[[group_col, baseline_col, followup_col]].dropna()

    rows = []
    changes = []
    for lvl in levels:
        sub = data[data[group_col] == lvl]
        base = sub[baseline_col].astype(float)
        fu = sub[followup_col].astype(float)
        chg = (fu - base).values
        changes.append(chg)

        s_base = summarize_continuous(base)
        s_fu = summarize_continuous(fu)
        s_chg = summarize_continuous(chg)

        rows.append({
            "group": f"{group_col}={lvl}",
            "n": s_chg["n"],
            "baseline": fmt_mean_sd(s_base["mean"], s_base["std"]),
            "followup": fmt_mean_sd(s_fu["mean"], s_fu["std"]),
            "change": fmt_mean_sd(s_chg["mean"], s_chg["std"]),
            "change_median_iqr": fmt_median_iqr(s_chg["median"], s_chg["q25"], s_chg["q75"]),
            "method": "",
            "statistic": np.nan,
            "p_value": np.nan,
            "p_value_fmt": "",
        })

    # 组间比较（仅两组）
    if len(levels) == 2:
        method, stat, p = _compare_two_changes(changes[0], changes[1])
        rows.append({
            "group": "组间比较",
            "n": np.nan,
            "baseline": "",
            "followup": "",
            "change": "",
            "change_median_iqr": "",
            "method": method,
            "statistic": round(stat, 3),
            "p_value": p,
            "p_value_fmt": fmt_pvalue(p),
        })

    return pd.DataFrame(rows)


def plot_cfb(df: pd.DataFrame, group_col: str, baseline_col: str,
             followup_col: str, path: str) -> None:
    """绘制各组 change-from-baseline 的 mean±SD 柱状图。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from .config import COLOR_PALETTE, FIGURE_SIZE

    levels = sorted(df[group_col].dropna().unique())
    data = df[[group_col, baseline_col, followup_col]].dropna()
    means, sds, labels = [], [], []
    for lvl in levels:
        sub = data[data[group_col] == lvl]
        chg = (sub[followup_col].astype(float) - sub[baseline_col].astype(float)).values
        means.append(float(np.mean(chg)))
        sds.append(float(np.std(chg, ddof=1)))
        labels.append(f"{group_col}={lvl}")

    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    bars = ax.bar(labels, means, yerr=sds, capsize=5,
                  color=COLOR_PALETTE[:len(labels)], alpha=0.8, width=0.5)
    ax.set_ylabel(f"change ({followup_col} - {baseline_col})")
    ax.set_title("Change-from-baseline (mean ± SD)")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()

    from .utils import save_figure
    save_figure(fig, path)
