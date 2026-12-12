"""交错双重差分（Difference-in-Differences）模块。

对应资产库第六十一章，需求 R-21~R-24。

提供：传统 TWFE + Goodman-Bacon 分解、Callaway–Sant'Anna 分组-时期 ATT、
Sun–Abraham 交互加权估计量、DiD 诊断（平行趋势 / 安慰剂 / 事件研究）。

输入约定：``data`` 为 pandas DataFrame，含 ``y_col``（结局）、``unit_col``（个体）、
``time_col``（时期）、``treat_time_col``（首次处理时期；从未处理为 NaN）。

用法：
    from medcausal import twfe_did, callaway_santanna
    res = twfe_did(data, "y", "unit", "time", "treat_time")
"""

from __future__ import annotations

import numpy as np
from scipy.stats import chi2, norm

from medcausal._utils import _as_float_array, _ci_bounds, _z_to_p

_NEVER = np.inf  # 从未处理组的处理时点哨兵值


def _prepare(data, y_col, unit_col, time_col, treat_time_col):
    """把 DataFrame 转为 numpy 数组并返回 (y, unit, time, cohort, D, sort_order)。"""
    import pandas as pd

    if not isinstance(data, pd.DataFrame):
        raise TypeError("data 必须为 pandas DataFrame")
    df = data.copy()
    for col in (y_col, unit_col, time_col, treat_time_col):
        if col not in df.columns:
            raise ValueError(f"列 {col} 不存在于 data")

    df = df.sort_values([unit_col, time_col]).reset_index(drop=True)
    y = _as_float_array(df[y_col], name="结局 y")
    time = _as_float_array(df[time_col], name="时期 time")
    cohort = np.where(df[treat_time_col].isna(), _NEVER,
                      df[treat_time_col].to_numpy(dtype=float))
    unit = df[unit_col].to_numpy()
    D = (time >= cohort).astype(float)
    return df, y, unit, time, cohort, D


def _unit_dummies(unit):
    """unit 哑变量矩阵（无需引用类别，后续 lstsq 处理秩亏）。"""
    vals, inv = np.unique(unit, return_inverse=True)
    U = np.zeros((len(unit), len(vals)))
    U[np.arange(len(unit)), inv] = 1.0
    return U


def _time_dummies(time):
    vals, inv = np.unique(time, return_inverse=True)
    T = np.zeros((len(time), len(vals)))
    T[np.arange(len(time)), inv] = 1.0
    return T


def _residualize(x, Z):
    """把 x 对 Z 回归取残差（lstsq 处理秩亏）。"""
    beta, *_ = np.linalg.lstsq(Z, x, rcond=None)
    return x - Z @ beta


def _cluster_robust_se(D_res, e_res, unit):
    """按 unit 聚类的稳健标准误（针对残差化后的单回归元）。"""
    denom = float(D_res @ D_res)
    score = D_res * e_res
    _, inv = np.unique(unit, return_inverse=True)
    s_g = np.bincount(inv, weights=score)
    return float(np.sqrt(np.sum(s_g ** 2) / denom ** 2))


def twfe_did(data, y_col, unit_col, time_col, treat_time_col) -> dict:
    """传统双向固定效应（TWFE）+ Goodman-Bacon 分解。（R-21）

    返回:
        dict，键：att / se / ci_low / ci_high / p_value / bacon_decomposition。
        bacon_decomposition 为 list[dict]，每项 {estimate, weight,
        treated_group, control_group}。
    """
    df, y, unit, time, cohort, D = _prepare(data, y_col, unit_col, time_col, treat_time_col)
    Z = np.column_stack([_unit_dummies(unit), _time_dummies(time)])
    y_res = _residualize(y, Z)
    D_res = _residualize(D, Z)
    att = float((D_res @ y_res) / (D_res @ D_res))
    e_res = y_res - att * D_res
    se = _cluster_robust_se(D_res, e_res, unit)
    ci_low, ci_high = _ci_bounds(att, se)
    p_value = _z_to_p(att / se) if se > 0 else 1.0

    bacon = _bacon_decomposition(df, y_col, unit_col, time_col, treat_time_col)
    return {
        "att": att,
        "se": se,
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": p_value,
        "bacon_decomposition": bacon,
    }


def _bacon_decomposition(df, y_col, unit_col, time_col, treat_time_col):
    """Goodman-Bacon 分解（简化）：每个处理组 vs 从未处理 / 后处理组 的 2x2 DID。"""
    cohorts = sorted([g for g in df[treat_time_col].dropna().unique()])
    times = sorted(df[time_col].unique())
    comps = []
    for g in cohorts:
        treated = df[df[treat_time_col] == g]
        # 1) vs 从未处理组
        never = df[df[treat_time_col].isna()]
        comp = _twoway_did(treated, never, g, times, y_col, time_col)
        if comp is not None:
            comps.append({**comp, "treated_group": float(g), "control_group": "never"})
        # 2) vs 后处理组（作为对照组，仅用其未处理期）
        for c in cohorts:
            if c > g:
                later = df[df[treat_time_col] == c]
                later_control = later[later[time_col] < c]
                comp = _twoway_did(treated, later_control, g, times, y_col, time_col)
                if comp is not None:
                    comps.append({**comp, "treated_group": float(g), "control_group": float(c)})
    if comps:
        total_w = sum(c["weight"] for c in comps)
        for c in comps:
            c["weight"] = c["weight"] / total_w if total_w > 0 else 0.0
    return comps


def _twoway_did(treated, control, g, times, y_col, time_col):
    """单组 2x2 DID：处理组（后 g 期 vs 前 g 期）减 对照组同窗变化。"""
    pre_t = [t for t in times if t < g]
    post_t = [t for t in times if t >= g]
    if not pre_t or not post_t or len(control) == 0:
        return None
    y_t_pre = treated[treated[time_col].isin(pre_t)][y_col].mean()
    y_t_post = treated[treated[time_col].isin(post_t)][y_col].mean()
    y_c_pre = control[control[time_col].isin(pre_t)][y_col].mean()
    y_c_post = control[control[time_col].isin(post_t)][y_col].mean()
    est = float((y_t_post - y_t_pre) - (y_c_post - y_c_pre))
    weight = float(len(treated))
    return {"estimate": est, "weight": weight}


def callaway_santanna(data, y_col, unit_col, time_col, treat_time_col,
                      control_type: str = "notyet", random_state: int = 42) -> dict:
    """Callaway–Sant'Anna 分组-时期 ATT（无协变量版本）。（R-22）

    参数:
        control_type: "notyet"（尚未处理组，默认）或 "nevertreated"。

    返回:
        dict，键：group_time_att（{(g,t): dict}）、overall_att（dict）、
        event_study（dict，含 relative_time/effect/se/ci_low/ci_high/simultaneous_cv）。
    """
    df, y, unit, time, cohort, D = _prepare(data, y_col, unit_col, time_col, treat_time_col)
    cohorts = sorted([g for g in np.unique(cohort) if np.isfinite(g)])
    group_time_att = {}

    for g in cohorts:
        base_t = g - 1
        if base_t not in np.unique(time):
            continue
        for t in sorted(np.unique(time)):
            if t < g:
                continue
            treated_mask = (cohort == g)
            delta_treated = _delta_outcome(df, y_col, unit_col, time_col,
                                           treated_mask, base_t, t)
            if control_type == "nevertreated":
                ctrl_mask = (cohort == _NEVER)
            else:
                ctrl_mask = (cohort > t)  # 在 t 时仍未处理
            delta_control = _delta_outcome(df, y_col, unit_col, time_col,
                                           ctrl_mask, base_t, t)
            if delta_treated is None or delta_control is None:
                continue
            att = float(delta_treated[0] - delta_control[0])
            se = float(np.sqrt(delta_treated[1] + delta_control[1]))
            ci_low, ci_high = _ci_bounds(att, se)
            group_time_att[(float(g), float(t))] = {
                "att": att, "se": se, "ci_low": float(ci_low), "ci_high": float(ci_high),
            }

    # overall ATT（按组规模加权）
    n_g = {g: int((cohort == g).sum()) for g in cohorts}
    overall = _aggregate_overall(group_time_att, cohorts, n_g)

    # 事件研究（相对时期 e = t - g）
    event_study = _aggregate_event_study(group_time_att, cohorts, n_g)
    return {
        "group_time_att": group_time_att,
        "overall_att": overall,
        "event_study": event_study,
    }


def _delta_outcome(df, y_col, unit_col, time_col, cohort_mask, base_t, t):
    """计算 cohort_mask 选定个体从 base_t 到 t 的结局变化均值与方差。

    仅保留 base_t 与 t 两期都存在的个体；返回 (mean_delta, var_delta/n)。
    """
    sel_units = df.loc[cohort_mask, unit_col].unique()
    base = df[(df[time_col] == base_t) & (df[unit_col].isin(sel_units))][[unit_col, y_col]]
    cur = df[(df[time_col] == t) & (df[unit_col].isin(sel_units))][[unit_col, y_col]]
    merged = base.merge(cur, on=unit_col, suffixes=("_b", "_t"))
    if len(merged) < 2:
        return None
    delta = (merged[y_col + "_t"] - merged[y_col + "_b"]).to_numpy(dtype=float)
    return float(delta.mean()), float(delta.var(ddof=1) / len(delta))


def _aggregate_overall(group_time_att, cohorts, n_g):
    """按组规模加权聚合 overall ATT。"""
    atts, ses, ws = [], [], []
    for g in cohorts:
        cells = [(gg, tt) for (gg, tt) in group_time_att if gg == float(g)]
        if not cells:
            continue
        g_att = float(np.mean([group_time_att[c]["att"] for c in cells]))
        g_se = float(np.sqrt(np.mean([group_time_att[c]["se"] ** 2 for c in cells]) / len(cells)))
        atts.append(g_att)
        ses.append(g_se)
        ws.append(n_g.get(g, 1))
    ws = np.array(ws, dtype=float)
    ws = ws / ws.sum()
    att = float(np.sum(np.array(atts) * ws))
    se = float(np.sqrt(np.sum((np.array(ses) ** 2) * (ws ** 2))))
    ci_low, ci_high = _ci_bounds(att, se)
    return {"att": att, "se": se, "ci_low": float(ci_low), "ci_high": float(ci_high),
            "p_value": _z_to_p(att / se) if se > 0 else 1.0}


def _aggregate_event_study(group_time_att, cohorts, n_g):
    """按相对时期聚合事件研究（含同时置信带临界值）。"""
    from collections import defaultdict

    events = defaultdict(list)
    for (g, t), r in group_time_att.items():
        e = int(t - g)
        events[e].append((r["att"], r["se"], n_g.get(int(g), 1)))
    rel = sorted(events.keys())
    effect, se = [], []
    for e in rel:
        items = events[e]
        w = np.array([it[2] for it in items], dtype=float)
        w = w / w.sum()
        eff = float(np.sum(np.array([it[0] for it in items]) * w))
        se_e = float(np.sqrt(np.sum((np.array([it[1] for it in items]) ** 2) * (w ** 2))))
        effect.append(eff)
        se.append(se_e)
    effect = np.array(effect)
    se = np.array(se)
    z = norm.ppf(0.975)
    ci_low = effect - z * se
    ci_high = effect + z * se
    # 同时置信带：对事件数做 Bonferroni 校正的临界值
    simultaneous_cv = float(norm.ppf(1 - 0.05 / (2 * len(rel)))) if rel else 1.96
    return {
        "relative_time": [int(e) for e in rel],
        "effect": [float(x) for x in effect],
        "se": [float(x) for x in se],
        "ci_low": [float(x) for x in ci_low],
        "ci_high": [float(x) for x in ci_high],
        "simultaneous_cv": simultaneous_cv,
    }


def sun_abraham(data, y_col, unit_col, time_col, treat_time_col) -> dict:
    """Sun–Abraham 交互加权估计量（无协变量，事件研究回归版）。（R-23）

    以从未处理组为基准、e=-1 归一化，回归各 (组, 相对时期) 交互项后按组规模聚合。

    返回:
        dict，键：att / se / ci_low / ci_high / p_value / event_study。
    """
    df, y, unit, time, cohort, D = _prepare(data, y_col, unit_col, time_col, treat_time_col)
    cohorts = sorted([g for g in np.unique(cohort) if np.isfinite(g)])
    rel = time - cohort
    finite = np.isfinite(cohort)

    # 交互设计矩阵（排除 e=-1 参考）
    cols = []
    for g in cohorts:
        for e in sorted(np.unique(rel[finite & (cohort == g)])):
            if e == -1:
                continue
            cols.append((float(g), float(e)))
    Z_int = np.zeros((len(y), len(cols)))
    for j, (g, e) in enumerate(cols):
        Z_int[:, j] = ((cohort == g) & (rel == e)).astype(float)

    # 去均值（unit FE + time FE）
    F = np.column_stack([_unit_dummies(unit), _time_dummies(time)])
    y_res = _residualize(y, F)
    Z_res = np.apply_along_axis(lambda c: _residualize(c, F), 0, Z_int)

    beta, *_ = np.linalg.lstsq(Z_res, y_res, rcond=None)
    n_g = {g: int((cohort == g).sum()) for g in cohorts}

    # 组-时期 ATT
    atts, ses, ws = [], [], []
    rss = float(np.sum((y_res - Z_res @ beta) ** 2))
    dof = max(len(y) - len(cols), 1)
    sigma2 = rss / dof
    gram = Z_res.T @ Z_res
    cov_beta = sigma2 * np.linalg.pinv(gram)
    se_beta = np.sqrt(np.diag(cov_beta))

    for j, (g, e) in enumerate(cols):
        if e >= 0:
            atts.append(float(beta[j]))
            ses.append(float(se_beta[j]))
            ws.append(n_g.get(int(g), 1))
    ws = np.array(ws, dtype=float)
    ws = ws / ws.sum()
    att = float(np.sum(np.array(atts) * ws))
    se = float(np.sqrt(np.sum((np.array(ses) ** 2) * (ws ** 2))))
    ci_low, ci_high = _ci_bounds(att, se)
    p_value = _z_to_p(att / se) if se > 0 else 1.0

    # 事件研究聚合
    event_study = _sun_event_study(cols, beta, se_beta, cohorts, n_g)
    return {
        "att": att,
        "se": se,
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": p_value,
        "event_study": event_study,
    }


def _sun_event_study(cols, beta, se_beta, cohorts, n_g):
    from collections import defaultdict

    events = defaultdict(list)
    for j, (g, e) in enumerate(cols):
        events[int(e)].append((float(beta[j]), float(se_beta[j]), n_g.get(int(g), 1)))
    rel = sorted(events.keys())
    effect, se = [], []
    for e in rel:
        w = np.array([it[2] for it in events[e]], dtype=float)
        w = w / w.sum()
        eff = float(np.sum(np.array([it[0] for it in events[e]]) * w))
        se_e = float(np.sqrt(np.sum((np.array([it[1] for it in events[e]]) ** 2) * (w ** 2))))
        effect.append(eff)
        se.append(se_e)
    z = norm.ppf(0.975)
    return {
        "relative_time": [int(e) for e in rel],
        "effect": effect,
        "se": se,
        "ci_low": [float(e - z * s) for e, s in zip(effect, se)],
        "ci_high": [float(e + z * s) for e, s in zip(effect, se)],
    }


def did_diagnostics(data, y_col, unit_col, time_col, treat_time_col) -> dict:
    """DiD 诊断三件套：平行趋势 + 安慰剂 + 事件研究。（R-24）

    返回:
        dict，键：parallel_trend_p、placebo_p、event_study。
    """
    cs = callaway_santanna(data, y_col, unit_col, time_col, treat_time_col,
                           control_type="notyet")
    es = cs["event_study"]
    rel = np.array(es["relative_time"])
    eff = np.array(es["effect"])
    se = np.array(es["se"])

    # 平行趋势：预处理期（e<0）联合为零的 Wald 检验
    pre = rel < 0
    parallel_trend_p = 1.0
    if pre.sum() > 0:
        stat = float(np.sum((eff[pre] / np.where(se[pre] > 0, se[pre], 1.0)) ** 2))
        parallel_trend_p = float(chi2.sf(stat, int(pre.sum())))

    # 安慰剂：预处理期平均效应是否为零
    placebo_p = 1.0
    if pre.sum() > 0:
        mean_eff = float(np.mean(eff[pre]))
        mean_se = float(np.sqrt(np.mean(se[pre] ** 2) / pre.sum()))
        placebo_p = _z_to_p(mean_eff / mean_se) if mean_se > 0 else 1.0

    return {
        "parallel_trend_p": parallel_trend_p,
        "placebo_p": placebo_p,
        "event_study": es,
    }


__all__ = ["twfe_did", "callaway_santanna", "sun_abraham", "did_diagnostics"]
