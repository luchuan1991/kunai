"""临床试验差值分析：前后对照/两组对照的"变化量"比较，含 ANCOVA 校正基线。

为什么不能只比"终点值"
--------------------
两组终点值有差异，可能只是基线就不平衡。审稿人必问的两件事：

1. **组内**：每组从基线到终点有没有变化（配对 t / Wilcoxon）
2. **组间**：变化量（Δ）的组间差异，以及**校正基线后的组间差异**（ANCOVA）

本模块同时给三个口径，并明确推荐以 ANCOVA 为主（统计效能更高、不受基线不平衡影响）：

* 未校正：Δ 的组间 t / Mann-Whitney
* 校正：ANCOVA ``终点 ~ 基线 + 分组``，报校正后组间均数差与 95%CI
* 反应率：按预设阈值把 Δ 二分化，比较两组反应率（卡方/Fisher）

多重指标
--------
``endpoints`` 可给多列（如收缩压、舒张压、心率），一次输出整张表，
并按 FDR 给出校正后 P，避免"测了 12 个指标挑一个显著"。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import require_columns
from .common import fdr_bh, normality, parse_exports


def _ancova(end: np.ndarray, base: np.ndarray, grp: np.ndarray) -> dict:
    """终点 ~ 基线 + 分组（一组虚拟变量）。返回分组系数、SE、P、95%CI。"""
    X = np.column_stack([np.ones_like(end), base, grp.astype(float)])
    beta, *_ = np.linalg.lstsq(X, end, rcond=None)
    resid = end - X @ beta
    n, k = X.shape
    dof = max(n - k, 1)
    sigma2 = float(resid @ resid) / dof
    xtx_inv = np.linalg.pinv(X.T @ X)
    se = float(np.sqrt(max(xtx_inv[2, 2] * sigma2, 0)))
    t = beta[2] / se if se > 0 else float("nan")
    p = float(2 * st.t.sf(abs(t), dof))
    tcrit = float(st.t.ppf(0.975, dof))
    return {"diff": float(beta[2]), "se": se, "p": p,
            "lo": float(beta[2] - tcrit * se), "hi": float(beta[2] + tcrit * se), "dof": dof}


def change_analysis(
    df: pd.DataFrame,
    group: str,
    baseline: str | list[str],
    endpoint: str | list[str],
    run: RunContext | None = None,
    responder: float | None = None,
    better: str = "lower",
    covariates: list[str] | None = None,
    plot: bool = True,
) -> Result:
    """临床试验差值分析。

    参数
    ----
    group
        两组分组列（必须恰好 2 个水平）。
    baseline / endpoint
        列名，或等长的列名列表（多指标一一配对）；单个 baseline 配多个 endpoint 时复用。
    responder
        反应阈值（Δ 的绝对值），给出则额外汇总反应率。
    better
        ``lower`` 表示数值下降为优（如血压、CRP）；``upper`` 表示上升为优（如评分、LVEF）。
    covariates
        ANCOVA 中额外校正的变量（可选）。
    """
    require_columns(df, [group], "临床试验差值分析")
    bases = [baseline] if isinstance(baseline, str) else list(baseline)
    ends = [endpoint] if isinstance(endpoint, str) else list(endpoint)
    if len(bases) == 1 and len(ends) > 1:
        bases = bases * len(ends)
    if len(bases) != len(ends):
        raise ValueError("baseline 与 endpoint 数量不一致")
    require_columns(df, bases + ends + [group] + (covariates or []), "临床试验差值分析")

    # 前置校验：把分组列或非数值列选成基线/终点，算出来的"差值"没有意义，
    # 而且往往不报错（pandas 会尽力相减），最后写成论文就是事故
    bad = [c for c in bases + ends if c == group]
    if bad:
        raise ValueError(f"基线/终点列不能与分组列相同（{group}）")
    nonnum = [c for c in bases + ends if not pd.api.types.is_numeric_dtype(df[c])]
    if nonnum:
        raise ValueError(f"基线/终点列必须是数值列：{nonnum}")

    levels = sorted(df[group].dropna().astype("string").unique().tolist())
    if len(levels) != 2:
        raise ValueError(f"{group} 需恰好 2 个水平，当前 {levels}")

    res = Result.create("临床试验差值分析", run, n=int(len(df)), group=group)
    rows: list[dict] = []
    pvals: list[float] = []
    within_rows: list[dict] = []

    for b, e in zip(bases, ends, strict=False):
        sub = df[[b, e, group] + (covariates or [])].copy()
        sub[b] = pd.to_numeric(sub[b], errors="coerce")
        sub[e] = pd.to_numeric(sub[e], errors="coerce")
        sub = sub.dropna(subset=[b, e, group])
        if len(sub) < 8:
            res.warn(f"{e} 有效样本仅 {len(sub)} 例，结果不稳定")
            continue
        sub["_delta"] = sub[e] - sub[b]

        # 组内
        gstats = {}
        for lv in levels:
            s = sub.loc[sub[group].astype("string") == lv]
            if len(s) < 3:
                continue
            pn = normality(s["_delta"])[1]
            if pn > 0.05:
                pr = st.ttest_rel(s[e], s[b])
                wmethod = "配对 t"
            else:
                pr = st.wilcoxon(s[e], s[b])
                wmethod = "Wilcoxon"
            gstats[lv] = {
                "n": int(len(s)), "base": (s[b].mean(), s[b].std(ddof=1)),
                "end": (s[e].mean(), s[e].std(ddof=1)),
                "delta": s["_delta"].mean(), "delta_sd": s["_delta"].std(ddof=1),
                "p": float(pr.pvalue), "method": wmethod,
            }
            within_rows.append({
                "指标": e, "组别": lv, "n": int(len(s)), "检验": wmethod,
                "差值": round(float(s["_delta"].mean()), 2),
                "P值": fmt_p(float(pr.pvalue)) + p_stars(float(pr.pvalue)),
            })

        d0 = sub.loc[sub[group].astype("string") == levels[0], "_delta"].to_numpy(dtype=float)
        d1 = sub.loc[sub[group].astype("string") == levels[1], "_delta"].to_numpy(dtype=float)
        if d0.size >= 3 and d1.size >= 3:
            pn = min(normality(pd.Series(d0))[1], normality(pd.Series(d1))[1])
            if pn > 0.05:
                rb = st.ttest_ind(d0, d1, equal_var=False)
                bmethod = "Welch t"
            else:
                rb = st.mannwhitneyu(d0, d1, alternative="two-sided")
                bmethod = "Mann-Whitney"
            p_between = float(rb.pvalue)
        else:
            bmethod, p_between = "样本不足", float("nan")

        # ANCOVA：分组虚拟变量 = 第二组
        grp = (sub[group].astype("string") == levels[1]).to_numpy().astype(float)
        Xextra = [sub[c].to_numpy(dtype=float) for c in (covariates or [])]
        end_v = sub[e].to_numpy(dtype=float)
        base_v = sub[b].to_numpy(dtype=float)
        if Xextra:
            X = np.column_stack([np.ones_like(end_v), base_v, grp] + Xextra)
            beta, *_ = np.linalg.lstsq(X, end_v, rcond=None)
            resid = end_v - X @ beta
            dof = max(len(end_v) - X.shape[1], 1)
            se = float(np.sqrt(max(np.linalg.pinv(X.T @ X)[2, 2] * (resid @ resid) / dof, 0)))
            tval = beta[2] / se if se > 0 else float("nan")
            anc = {"diff": float(beta[2]), "p": float(2 * st.t.sf(abs(tval), dof)),
                   "lo": float(beta[2] - st.t.ppf(0.975, dof) * se),
                   "hi": float(beta[2] + st.t.ppf(0.975, dof) * se)}
        else:
            anc = _ancova(end_v, base_v, grp)

        pvals.append(p_between)
        row = {"指标": e}
        for lv in levels:
            g = gstats.get(lv)
            row[f"{lv}（n={g['n']}）"] = (
                f"{g['base'][0]:.2f}→{g['end'][0]:.2f}，Δ{g['delta']:.2f}" if g else "-"
            )
        row.update({
            "组内P": "；".join(f"{lv}:{fmt_p(gstats[lv]['p'])}" for lv in gstats),
            "组间Δ检验": bmethod,
            "组间Δ P": fmt_p(p_between) + p_stars(p_between),
            "校正后组间差": f"{anc['diff']:.2f}",
            "校正95%CI": f"{anc['lo']:.2f}–{anc['hi']:.2f}",
            "ANCOVA P": fmt_p(anc["p"]) + p_stars(anc["p"]),
        })
        if responder is not None:
            thr = abs(float(responder))
            if better == "lower":
                resp0 = float((d0 <= -thr).mean()) if d0.size else float("nan")
                resp1 = float((d1 <= -thr).mean()) if d1.size else float("nan")
            else:
                resp0 = float((d0 >= thr).mean()) if d0.size else float("nan")
                resp1 = float((d1 >= thr).mean()) if d1.size else float("nan")
            tab = np.array([[int((d0 <= -thr).sum() if better == "lower" else (d0 >= thr).sum()),
                             int(d0.size - (d0 <= -thr).sum() if better == "lower" else d0.size - (d0 >= thr).sum())],
                            [int((d1 <= -thr).sum() if better == "lower" else (d1 >= thr).sum()),
                             int(d1.size - (d1 <= -thr).sum() if better == "lower" else d1.size - (d1 >= thr).sum())]])
            # 某一组无人达标（或全部达标）时卡方不可算，直接给 "-"
            if tab.sum(axis=1).min() == 0 or tab[:, 0].sum() == 0 or tab[:, 1].sum() == 0:
                p_resp = float("nan")
            elif (st.chi2_contingency(tab)[3] < 5).any():
                p_resp = float(st.fisher_exact(tab).pvalue)
            else:
                p_resp = float(st.chi2_contingency(tab)[1])
            row["反应率"] = f"{resp0:.1%} vs {resp1:.1%}"
            row["反应率P"] = fmt_p(p_resp) + p_stars(p_resp)
        rows.append(row)

    table = pd.DataFrame(rows)
    if not table.empty and len(pvals) > 1:
        table["组间Δ P(FDR)"] = [fmt_p(v) for v in fdr_bh(pvals)]
    res.add_table("change", table)
    if within_rows:
        res.add_table("within_group", pd.DataFrame(within_rows))
    res.add_metric("n_endpoints", len(table))

    if plot and ends:
        _plot_change(df, group, levels, bases[0], ends[0], res)

    res.add_text(
        "推荐以 ANCOVA（校正基线）的组间差作为主要结论：它同时消除基线不平衡并提高效能；"
        "未校正的 Δ 组间检验作为敏感性分析。"
    )
    res.add_text("组内比较按差值正态性自动选择配对 t 或 Wilcoxon。")
    res.save()
    return res


def _plot_change(df: pd.DataFrame, group: str, levels: list[str],
                 base: str, end: str, res: Result) -> None:
    """前后配对折线：细线为个体，粗线为组均值。"""
    sub = df[[base, end, group]].copy()
    for c in (base, end):
        sub[c] = pd.to_numeric(sub[c], errors="coerce")
    sub = sub.dropna()
    if sub.empty:
        return
    plt = style()
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    colors = ["#2f54eb", "#eb2f96"]
    rng = np.random.default_rng(42)
    for i, lv in enumerate(levels):
        s = sub[sub[group].astype("string") == lv]
        if s.empty:
            continue
        x = np.array([0, 1]) + rng.normal(0, 0.02, 2)
        for _, row in s.head(120).iterrows():
            ax.plot(x, [row[base], row[end]], color=colors[i % 2], alpha=0.12, lw=0.8)
        ax.plot([0, 1], [s[base].mean(), s[end].mean()], color=colors[i % 2],
                marker="o", lw=2.4, label=f"{lv}（n={len(s)}）")
    ax.set_xticks([0, 1], [base, end])
    ax.set_ylabel("测量值")
    ax.set_title("基线—终点变化")
    ax.legend(frameon=False)
    res.add_figure(fig, "before_after")
    plt.close(fig)


# ---------------------------------------------------------------------------
# 前后差值差异性分析（对应 Zstats「前后差值差异性分析」）
# ---------------------------------------------------------------------------
_POSTHOC_CN = {
    "lsd": "LSD（最小显著差）",
    "tukey": "Tukey HSD",
    "bonferroni": "Bonferroni",
    "scheffe": "Scheffé",
    "dunnett": "Dunnett（vs 对照组）",
    "dunn": "Dunn（秩和事后）",
    "wilcoxon": "两两 Wilcoxon",
}


def _order_levels(s: pd.Series) -> list[str]:
    """分组水平排序：数字/罗马数字优先，"<60""≥60" 这类也按数字位置排。"""
    import re

    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}

    def key(v: str):
        t = str(v).strip()
        m = re.search(r"-?\d+(?:\.\d+)?", t)
        if m:
            return (0, float(m.group()))
        if t.upper() in roman:
            return (0, float(roman[t.upper()]))
        return (1, t)

    ss = s.astype("string")
    return sorted(ss.dropna().unique().tolist(), key=key)


def _posthoc_multi(groups: dict[str, np.ndarray], method: str, alpha: float,
                   digits: int, parametric: bool) -> pd.DataFrame:
    """多组两两比较，统一输出「效应(95%CI) + 原始P + 校正P」。

    参数法：合并组内均方（pooled MSE）算标准误；
    * LSD：不做校正（仅作探索）
    * Tukey：`scipy.stats.tukey_hsd` 的调整 P 与 CI
    * Bonferroni：P×(对数)，CI 同步放宽
    * Scheffé：F 检验反推 P，保守但适合任意对比
    * Dunnett：以第一个水平为对照，P 用 Bonferroni 近似（注明与 R multcomp 的差异）

    非参数法：Dunn（全体秩，Holm 调整）或两两 Wilcoxon（Holm 调整），
    效应给各组中位数与平均秩差。
    """
    levels = list(groups)
    k = len(levels)
    if k < 3:
        return pd.DataFrame()
    if not parametric and method in {"lsd", "tukey", "bonferroni", "scheffe", "dunnett"}:
        method = "dunn"
    if parametric and method in {"dunn", "wilcoxon"}:
        method = "bonferroni"

    if not parametric:
        from .ranks import dunn_test, wilcoxon_pairs

        long = pd.DataFrame({
            "grp": np.concatenate([[lv] * len(g) for lv, g in groups.items()]),
            "val": np.concatenate(list(groups.values())),
        })
        tbl = (dunn_test(long, "val", "grp", p_adjust="holm", digits=digits)
               if method == "dunn" else
               wilcoxon_pairs(long, "val", "grp", p_adjust="holm", digits=digits))
        adj_cols = [c for c in tbl.columns if c.startswith("校正P")]
        med = {lv: float(np.median(g)) for lv, g in groups.items()}
        rows = []
        for _, r in tbl.iterrows():
            raw = float(str(r["P值"]).replace("*", "").replace("<", ""))
            adj = float(str(r[adj_cols[0]]).replace("*", "").replace("<", "")) if adj_cols else raw
            rows.append({
                "组1": r["组1"], "组2": r["组2"],
                "中位数(组1)": round(med[r["组1"]], digits),
                "中位数(组2)": round(med[r["组2"]], digits),
                "平均秩差": r.get("平均秩差", "-"),
                "P值": fmt_p(raw) + p_stars(raw),
                "校正P": fmt_p(adj) + p_stars(adj),
                "方法": _POSTHOC_CN.get(method, method),
            })
        return pd.DataFrame(rows)

    n_all = sum(len(g) for g in groups.values())
    ss_within = sum(float(((g - g.mean()) ** 2).sum()) for g in groups.values())
    mse = ss_within / max(n_all - k, 1)
    dfw = max(n_all - k, 1)
    pairs = [(0, j) for j in range(1, k)] if method == "dunnett" else \
        [(i, j) for i in range(k) for j in range(i + 1, k)]
    th = st.tukey_hsd(*[groups[lv] for lv in levels]) if method == "tukey" else None
    ci = th.confidence_interval(1 - alpha) if th is not None else None

    rows = []
    for i, j in pairs:
        a, b = groups[levels[i]], groups[levels[j]]
        diff = float(a.mean() - b.mean())
        se = float(np.sqrt(mse * (1 / len(a) + 1 / len(b))))
        tval = diff / se if se > 0 else float("nan")
        raw = float(2 * st.t.sf(abs(tval), dfw)) if np.isfinite(tval) else float("nan")
        if method == "tukey":
            adj = float(th.pvalue[i, j])
            lo, hi = float(ci.low[i, j]), float(ci.high[i, j])
        elif method == "scheffe":
            fval = (diff**2 / (mse * (1 / len(a) + 1 / len(b)))) / (k - 1) if se > 0 else float("nan")
            adj = float(st.f.sf(fval, k - 1, dfw)) if np.isfinite(fval) else float("nan")
            half = float(np.sqrt((k - 1) * st.f.ppf(1 - alpha, k - 1, dfw)) * se)
            lo, hi = diff - half, diff + half
        elif method == "bonferroni":
            adj = min(1.0, raw * len(pairs))
            half = float(st.t.ppf(1 - alpha / (2 * len(pairs)), dfw) * se)
            lo, hi = diff - half, diff + half
        elif method == "dunnett":
            adj = min(1.0, raw * (k - 1))
            half = float(st.t.ppf(1 - alpha / (2 * (k - 1)), dfw) * se)
            lo, hi = diff - half, diff + half
        else:  # lsd
            adj = raw
            half = float(st.t.ppf(1 - alpha / 2, dfw) * se)
            lo, hi = diff - half, diff + half
        rows.append({
            "组1": levels[i], "组2": levels[j],
            "均数差(95%CI)": f"{diff:.{digits}f}（{lo:.{digits}f}–{hi:.{digits}f}）",
            "P值": fmt_p(raw) + p_stars(raw),
            "校正P": fmt_p(adj) + p_stars(adj),
            "方法": _POSTHOC_CN.get(method, method),
        })
    return pd.DataFrame(rows)


def prepost_analysis(
    df: pd.DataFrame,
    baseline: str | list[str],
    followup: str | list[str],
    group: str | None = None,
    run: RunContext | None = None,
    normality: str = "auto",
    posthoc: str = "tukey",
    transpose: str = "row",
    digits: int = 2,
    alpha: float = 0.05,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """前后差值差异性分析（对应 Zstats 同名模块）。

    与 :func:`change_analysis` 的分工
    --------------------------------
    * :func:`change_analysis`：**两组** RCT，重点是 ANCOVA 校正基线与反应率；
    * 本函数：**可多组**（≥3 组也能出事后两两比较），重点是"基线—随访—差值"
      三列的统计描述与两两比较，适合多中心/多剂量组的干预前后观察。

    参数
    ----
    ``baseline`` / ``followup``
        干预前基线值列与随访值列（可给多个指标，一一配对）。
    ``group``
        分组变量，**可选**；不给时只做单组前后配对检验。
    ``normality``
        ``auto``（逐组按差值正态性判定）/ ``normal``（全部按正态）/
        ``skewed``（全部按偏态）。
    ``posthoc``
        两两比较：``tukey``（默认）/ ``lsd`` / ``bonferroni`` / ``scheffe`` /
        ``dunnett``（以第一个水平为对照）/ ``dunn`` / ``wilcoxon``。
        数据判为偏态时自动改用 Dunn 并告警。
    ``transpose``
        ``row``（默认，指标为行）或 ``col``（指标为列，适合指标少、组别多的表）。

    输出四张表（与界面右侧四个折叠块对应）
    ------------------------------------
    ``desc`` 统计描述（n、基线、随访、差值、组内 P）、
    ``delta_desc`` 差值统计描述（mean±SD 或 median(P25–P75)，含组内检验）、
    ``post_treat`` 治疗后（随访值）两两比较、
    ``post_delta`` 治疗前后差值两两比较。
    """
    from .common import normality as _norm

    bases = [baseline] if isinstance(baseline, str) else list(baseline)
    ends = [followup] if isinstance(followup, str) else list(followup)
    if len(bases) == 1 and len(ends) > 1:
        bases = bases * len(ends)
    if len(bases) != len(ends):
        raise ValueError("baseline 与 followup 数量不一致")
    same = [b for b, e in zip(bases, ends, strict=False) if b == e]
    if same:
        raise ValueError(f"基线列与随访列不能是同一列：{same}")
    if normality not in {"auto", "normal", "skewed"}:
        raise ValueError("normality 只能是 auto / normal / skewed")
    if posthoc not in _POSTHOC_CN:
        raise ValueError(f"posthoc 只能是 {list(_POSTHOC_CN)}")
    if transpose not in {"row", "col"}:
        raise ValueError("transpose 只能是 row / col")

    cols = list(dict.fromkeys([*bases, *ends, *([group] if group else [])]))
    require_columns(df, cols, "前后差值差异性分析")

    res = Result.create("前后差值差异性分析", run, n=int(len(df)),
                        group=group or "无", normality=normality, posthoc=posthoc)
    desc_rows, delta_rows = [], []
    post_treat_rows, post_delta_rows = [], []
    skipped: list[str] = []

    for b, e in zip(bases, ends, strict=False):
        sub = df[[b, e] + ([group] if group else [])].copy()
        for c in (b, e):
            sub[c] = pd.to_numeric(sub[c], errors="coerce")
        sub = sub.dropna(subset=[b, e])
        if group:
            sub = sub.dropna(subset=[group])
            sub[group] = sub[group].astype("string")
            levels = _order_levels(sub[group])
        else:
            levels = ["全部"]
            sub["_all"] = "全部"
            sub["__grp"] = "全部"
        if len(sub) < 6:
            skipped.append(e)
            res.warn(f"{e} 有效样本仅 {len(sub)} 例，已跳过")
            continue
        sub["_delta"] = sub[e] - sub[b]
        gcol = group if group else "__grp"

        per_group: dict[str, np.ndarray] = {}
        for lv in levels:
            s = sub.loc[sub[gcol] == lv]
            if len(s) < 3:
                continue
            per_group[lv] = s["_delta"].to_numpy(dtype=float)
            d = s["_delta"].to_numpy(dtype=float)
            if normality == "normal":
                is_norm = True
            elif normality == "skewed":
                is_norm = False
            else:
                is_norm = float(_norm(pd.Series(d))[1]) > alpha
            if is_norm:
                pw = st.ttest_rel(s[e], s[b])
                wmethod = "配对 t"
                base_cell = f"{s[b].mean():.{digits}f}±{s[b].std(ddof=1):.{digits}f}"
                end_cell = f"{s[e].mean():.{digits}f}±{s[e].std(ddof=1):.{digits}f}"
                delta_cell = f"{d.mean():.{digits}f}±{d.std(ddof=1):.{digits}f}"
                delta_desc = f"{d.mean():.{digits}f}（{d.mean() - 1.96 * d.std(ddof=1) / np.sqrt(len(d)):.{digits}f}–{d.mean() + 1.96 * d.std(ddof=1) / np.sqrt(len(d)):.{digits}f}）"
            else:
                pw = st.wilcoxon(s[e], s[b])
                wmethod = "Wilcoxon"
                base_cell = (f"{np.median(s[b]):.{digits}f}"
                             f"（{np.percentile(s[b], 25):.{digits}f}–{np.percentile(s[b], 75):.{digits}f}）")
                end_cell = (f"{np.median(s[e]):.{digits}f}"
                            f"（{np.percentile(s[e], 25):.{digits}f}–{np.percentile(s[e], 75):.{digits}f}）")
                delta_cell = (f"{np.median(d):.{digits}f}"
                              f"（{np.percentile(d, 25):.{digits}f}–{np.percentile(d, 75):.{digits}f}）")
                delta_desc = (f"{np.median(d):.{digits}f}"
                              f"（{np.percentile(d, 25):.{digits}f}–{np.percentile(d, 75):.{digits}f}）")
            desc_rows.append({
                "指标": e, "组别": lv, "n": int(len(s)),
                "基线": base_cell, "随访": end_cell, "差值(随访−基线)": delta_cell,
                "组内检验": wmethod,
                "组内P": fmt_p(float(pw.pvalue)) + p_stars(float(pw.pvalue)),
            })
            delta_rows.append({
                "指标": e, "组别": lv, "n": int(len(s)),
                "差值描述": delta_desc,
                "差值均数": round(float(d.mean()), digits),
                "差值SD": round(float(d.std(ddof=1)), digits),
                "95%CI": (f"{d.mean() - 1.96 * d.std(ddof=1) / np.sqrt(len(d)):.{digits}f}–"
                          f"{d.mean() + 1.96 * d.std(ddof=1) / np.sqrt(len(d)):.{digits}f}"),
                "组内检验": wmethod,
                "组内P": fmt_p(float(pw.pvalue)) + p_stars(float(pw.pvalue)),
            })

        if len(per_group) < 2:
            continue
        # 整体检验：随访值 & 差值
        for key, table_rows, label in ((e, post_treat_rows, "随访值"),
                                       ("_delta", post_delta_rows, "差值")):
            groups_vals = {lv: sub.loc[sub[gcol] == lv, key].to_numpy(dtype=float)
                           for lv in per_group}
            arrays = [g for g in groups_vals.values() if g.size >= 3]
            if len(arrays) < 2:
                continue
            parametric = (normality == "normal") or (
                normality == "auto" and all(_norm(pd.Series(g))[1] > alpha for g in arrays))
            if parametric:
                if len(arrays) == 2:
                    ov = st.ttest_ind(*arrays, equal_var=False)
                    ov_text = f"Welch t，P={fmt_p(float(ov.pvalue))}"
                else:
                    ov = st.f_oneway(*arrays)
                    ov_text = f"单因素 ANOVA，F={float(ov.statistic):.{digits}f}，P={fmt_p(float(ov.pvalue))}"
            else:
                if len(arrays) == 2:
                    ov = st.mannwhitneyu(*arrays, alternative="two-sided")
                    ov_text = f"Mann-Whitney，P={fmt_p(float(ov.pvalue))}"
                else:
                    ov = st.kruskal(*arrays)
                    ov_text = f"Kruskal-Wallis，H={float(ov.statistic):.{digits}f}，P={fmt_p(float(ov.pvalue))}"
            if len(arrays) >= 3:
                used = posthoc
                if not parametric and posthoc not in {"dunn", "wilcoxon"}:
                    used = "dunn"
                    res.warn(f"{e} 的{label}判为偏态，两两比较由 {posthoc} 自动改为 Dunn")
                tbl = _posthoc_multi(groups_vals, posthoc, alpha, digits, parametric)
                if not tbl.empty:
                    tbl.insert(0, "指标", e)
                    tbl.insert(1, "比较对象", label)
                    tbl.attrs["overall"] = ov_text
                    table_rows.extend(tbl.to_dict("records"))
                    res.add_text(f"{e} {label}整体检验：{ov_text}；"
                                 f"两两比较方法：{_POSTHOC_CN.get(used, used)}，见下表。")

    if not desc_rows:
        raise ValueError("没有可分析的前后配对数据")
    if skipped:
        res.add_text(f"以下指标因有效样本不足被跳过：{'、'.join(skipped)}。")

    desc = pd.DataFrame(desc_rows)
    ddesc = pd.DataFrame(delta_rows)
    if transpose == "col":
        # 指标为列：行 = 组别，列 = 指标×(基线/随访/差值)
        wide = desc.pivot_table(index="组别", columns="指标",
                                values=["基线", "随访", "差值(随访−基线)"],
                                aggfunc="first")
        wide.columns = [f"{metric}-{ind}" for metric, ind in wide.columns]
        desc = wide.reset_index()
        dwide = ddesc.pivot_table(index="组别", columns="指标", values="差值描述",
                                  aggfunc="first")
        dwide.columns = [f"差值-{c}" for c in dwide.columns]
        ddesc = dwide.reset_index()

    res.add_table("desc", desc)
    res.add_table("delta_desc", ddesc)
    if post_treat_rows:
        res.add_table("post_treat", pd.DataFrame(post_treat_rows))
    if post_delta_rows:
        res.add_table("post_delta", pd.DataFrame(post_delta_rows))
    res.add_metric("n_measures", len(bases))
    res.add_metric("n_rows_desc", len(desc_rows))
    if group:
        res.add_metric("n_groups", len(levels))

    if plot and group and len(per_group) >= 2:
        _plot_change(df, group, list(per_group), bases[0], ends[0], res)

    res.add_text(
        "差值 = 随访值 − 基线值。组内检验按差值正态性选择配对 t 或 Wilcoxon；"
        "多组两两比较按所选方法出表，偏态数据自动改用 Dunn（秩和事后）。"
    )
    if posthoc == "dunnett":
        res.add_text("Dunnett 以第一个水平为对照组，P 值用 Bonferroni 近似（(k−1) 次比较），"
                     "与 R multcomp 的 Dunnett 略有出入，结论方向一致。")
    if posthoc in {"lsd", "none"}:
        res.warn("LSD 不控制族错误率，3 组以上时假阳性偏高，建议改用 Tukey 或 Holm 调整")
    _export_prepost(res, export, digits)
    res.save()
    return res


def _export_prepost(res: Result, export, digits: int) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in ("desc", "delta_desc", "post_treat", "post_delta"):
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(res.run.tables_dir / f"{key}.xlsx",
                                              t.astype(str).values.tolist(),
                                              sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(res.run.tables_dir / f"{key}.docx",
                                              [list(t.columns)] + t.astype(str).values.tolist(),
                                              title=f"表 {key}：前后差值差异性分析")))
    if files:
        res.add_metric("files", files)
