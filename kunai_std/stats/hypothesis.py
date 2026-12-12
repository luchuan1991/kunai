"""基本假设检验：对齐 Zstats「其他统计模块」的单样本/成组/配对 t、秩和、方差分析。

界面参数与本模块的对应
--------------------
| 界面选项 | 参数 | 说明 |
|----------|------|------|
| 分析变量（定量，可多选） | `y` / `x` | 多变量批量比较由 `batch_compare` 负责 |
| 分组变量（二分类/多组） | `group` | 多于两组走 ANOVA/Kruskal |
| 分层变量（可选） | `strata` | 逐层分析 + 固定效应合并，并给异质性 Q |
| 参照值 | `mu` | 单样本检验的比较值 |
| 检验水准 α | `alpha` | 同时影响 CI 与判定 |
| 小数位数 | `digits` | 表内数值统一 |
| 单双侧检验 | `alternative` | `two-sided` / `less` / `greater` |
| 方差齐性 TRUE/FALSE | `equal_var` | 覆盖自动判断（TRUE=Student，FALSE=Welch） |
| 非劣效界值 | `margin` | 单侧非劣效检验，H0: μ1−μ2 ≤ −margin |
| 精确检验 TRUE/FALSE | `exact` | Wilcoxon/Mann-Whitney 用精确分布 |
| 多重比较方法 | `posthoc_method` | tukey / lsd |
| 多重比较 P 调整 | `p_adjust` | none / bonferroni / holm / fdr_bh |

设计原则
--------
* 依旧"能自动就自动"：不指定 `equal_var` 时先正态、再 Levene；指定则尊重用户
* 单双侧只影响 P 与单侧 CI 边界，不改变点估计
* 分层不是简单拼接：连续变量按**逆方差固定效应**合并，并给 Q 检验提示异质性
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns, binary_array
from .common import cohen_d, cramers_v, lilliefors_test, normality
from .rates import _maybe_export

KINDS = {
    "t1": "单样本 t", "t2": "成组两样本 t", "paired": "配对 t/Wilcoxon",
    "mw": "成组两样本秩和", "wilcoxon": "配对秩和",
    "chi2": "卡方/Fisher", "mcnemar": "McNemar 配对", "variance": "方差齐性",
    "anova": "方差分析与多重比较",
}


def _arr(x) -> np.ndarray:
    return pd.to_numeric(pd.Series(x), errors="coerce").dropna().to_numpy(dtype=float)


def _mean_ci(v: np.ndarray, alpha: float = 0.05) -> tuple[float, float, float]:
    """均值的双侧 t 区间；返回 (lo, hi, se)。"""
    n = v.size
    if n < 2:
        return float("nan"), float("nan"), float("nan")
    se = v.std(ddof=1) / math.sqrt(n)
    tcrit = st.t.ppf(1 - alpha / 2, n - 1)
    return float(v.mean() - tcrit * se), float(v.mean() + tcrit * se), float(se)


def _one_sided_ci(est: float, se: float, df: int, alpha: float, alternative: str):
    if alternative == "greater":
        return est - st.t.ppf(1 - alpha, df) * se, float("inf")
    if alternative == "less":
        return float("-inf"), est + st.t.ppf(1 - alpha, df) * se
    return None


def _pool_strata(rows: list[dict]) -> dict | None:
    """逆方差固定效应合并各层的均数差。"""
    est = [(r["diff"], r["se"]) for r in rows if np.isfinite(r["se"]) and r["se"] > 0]
    if not est:
        return None
    w = np.array([1 / se**2 for _, se in est])
    d = np.array([v for v, _ in est])
    pooled = float((w * d).sum() / w.sum())
    se = float(math.sqrt(1 / w.sum()))
    z = pooled / se if se > 0 else float("nan")
    q = float((w * (d - pooled) ** 2).sum())
    return {"diff": pooled, "se": se, "p": float(2 * st.norm.sf(abs(z))),
            "q": q, "q_p": float(st.chi2.sf(q, max(len(d) - 1, 1))), "k": len(d)}


def _round(v, digits):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else round(float(v), digits)


def _bound(v, digits):
    """置信区间边界：单侧时显示 ±∞，其余按位数取整。"""
    if v is None:
        return None
    if isinstance(v, float) and math.isinf(v):
        return "∞" if v > 0 else "-∞"
    return round(float(v), digits)


# ---------------------------------------------------------------------------
# 单样本
# ---------------------------------------------------------------------------
def one_sample_t(
    x,
    mu: float = 0.0,
    run: RunContext | None = None,
    nonparametric: bool = False,
    exact: bool = False,
    alpha: float = 0.05,
    alternative: str = "two-sided",
    digits: int = 3,
    strata=None,
    export=None,
) -> Result:
    """单样本 t 检验（或 Wilcoxon 符号秩）：样本均值是否等于给定值。"""
    v = _arr(x)
    if v.size < 3:
        raise ValueError("单样本检验至少需要 3 个观测")
    if alternative not in {"two-sided", "less", "greater"}:
        raise ValueError("alternative 只能是 two-sided / less / greater")

    if nonparametric:
        try:
            r = st.wilcoxon(v - mu, alternative=alternative,
                            method="exact" if exact else "auto")
        except ValueError:
            r = st.wilcoxon(v - mu, alternative=alternative, method="auto")
        stat, p, method = float(r.statistic), float(r.pvalue), "Wilcoxon 符号秩"
    else:
        r = st.ttest_1samp(v, mu, alternative=alternative)
        stat, p, method = float(r.statistic), float(r.pvalue), "单样本 t"
    lo, hi, se = _mean_ci(v, alpha)
    if alternative != "two-sided":
        lo, hi = _one_sided_ci(float(v.mean()), se, v.size - 1, alpha, alternative)
    dz = (v.mean() - mu) / v.std(ddof=1) if v.std(ddof=1) > 0 else float("nan")

    res = Result.create("单样本检验", run, n=int(v.size), mu=mu, alpha=alpha,
                        alternative=alternative)
    res.add_table("result", pd.DataFrame([{
        "检验": method, "n": int(v.size), "均值": _round(v.mean(), digits),
        "标准差": _round(v.std(ddof=1), digits), "检验值": mu,
        "统计量": _round(stat, digits), "P值": fmt_p(p) + p_stars(p),
        "均值差": _round(v.mean() - mu, digits),
        f"{int((1 - alpha) * 100)}%CI下限": _bound(lo, digits),
        f"{int((1 - alpha) * 100)}%CI上限": _bound(hi, digits),
        "效应量dz": _round(dz, digits), "单双侧": alternative,
    }]))
    res.add_metric("p", fmt_p(p))
    res.add_text(
        f"{method}：均值 {v.mean():.{digits}f}（{int((1 - alpha) * 100)}%CI "
        + ("-∞" if not np.isfinite(lo) else f"{lo:.{digits}f}")
        + f"–{'∞' if not np.isfinite(hi) else f'{hi:.{digits}f}'}）与 {mu} 比较，P={fmt_p(p)}；"
        f"效应量 dz={dz:.2f}。"
    )

    if strata is not None:
        s = pd.Series(strata).reset_index(drop=True)
        d = pd.DataFrame({"x": pd.Series(x).reset_index(drop=True), "s": s}).dropna()
        rows = []
        for lv, g in d.groupby("s", observed=True):
            vv = pd.to_numeric(g["x"], errors="coerce").dropna().to_numpy(dtype=float)
            if vv.size < 3:
                continue
            rr = st.ttest_1samp(vv, mu, alternative=alternative)
            lo_i, hi_i, ss = _mean_ci(vv, alpha)
            rows.append({"层": str(lv), "n": int(vv.size), "均值": _round(vv.mean(), digits),
                         "均值差": _round(vv.mean() - mu, digits),
                         "95%CI": f"{lo_i:.{digits}f}–{hi_i:.{digits}f}",
                         "P值": fmt_p(float(rr.pvalue)) + p_stars(float(rr.pvalue))})
        if rows:
            res.add_table("by_stratum", pd.DataFrame(rows))
            res.add_text("分层结果为各层单独检验；单样本没有统一效应量，不做跨层合并。")
    _maybe_export(res, export, "result", "单样本检验")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 配对
# ---------------------------------------------------------------------------
def paired_test(
    a,
    b,
    run: RunContext | None = None,
    method: str = "auto",
    alpha: float = 0.05,
    alternative: str = "two-sided",
    exact: bool = False,
    digits: int = 3,
    strata=None,
    plot: bool = True,
    export=None,
) -> Result:
    """配对 t / Wilcoxon 符号秩。``method`` ∈ auto / t / wilcoxon。"""
    x, y = _arr(a), _arr(b)
    if x.size != y.size:
        raise ValueError(f"配对数据长度不一致：{x.size} vs {y.size}")
    d = x - y
    if d.size < 3:
        raise ValueError("配对样本过少")
    p_norm = normality(pd.Series(d))[1]
    if method == "auto":
        method = "t" if p_norm > 0.05 else "wilcoxon"
    if method == "t":
        r = st.ttest_rel(x, y, alternative=alternative)
        name = "配对 t"
    else:
        try:
            r = st.wilcoxon(x, y, alternative=alternative,
                            method="exact" if exact else "auto")
        except ValueError:
            r = st.wilcoxon(x, y, alternative=alternative, method="auto")
        name = "Wilcoxon 符号秩" + ("（精确）" if exact else "")
    lo, hi, se = _mean_ci(d, alpha)
    if alternative != "two-sided":
        lo, hi = _one_sided_ci(float(d.mean()), se, d.size - 1, alpha, alternative)
    dz = d.mean() / d.std(ddof=1) if d.std(ddof=1) > 0 else float("nan")
    _, lf_p = lilliefors_test(d, n_sim=300)

    res = Result.create("配对检验", run, n=int(d.size), method=name, alpha=alpha,
                        alternative=alternative)
    res.add_table("result", pd.DataFrame([{
        "检验": name, "n": int(d.size),
        "前": _round(x.mean(), digits), "后": _round(y.mean(), digits),
        "差值(前-后)": _round(d.mean(), digits),
        f"{int((1 - alpha) * 100)}%CI下限": _bound(lo, digits),
        f"{int((1 - alpha) * 100)}%CI上限": _bound(hi, digits),
        "统计量": _round(float(r.statistic), digits),
        "P值": fmt_p(float(r.pvalue)) + p_stars(float(r.pvalue)),
        "差值正态性P": fmt_p(p_norm), "差值Lilliefors P": fmt_p(lf_p),
        "效应量dz": _round(dz, digits),
        "单双侧": alternative,
    }]))
    res.add_text(
        f"{name}：差值 {d.mean():.{digits}f}（{int((1 - alpha) * 100)}%CI "
        f"{lo:.{digits}f}–{hi:.{digits}f}），P={fmt_p(float(r.pvalue))}；"
        f"差值正态性 P={fmt_p(p_norm)}。"
    )
    if strata is not None:
        s = pd.Series(strata).reset_index(drop=True)
        dd = pd.DataFrame({"d": d, "s": s}).dropna()
        rows = []
        for lv, g in dd.groupby("s", observed=True):
            vv = g["d"].to_numpy(dtype=float)
            if vv.size < 3:
                continue
            rr = st.ttest_1samp(vv, 0, alternative=alternative)
            lo_i, hi_i, ss = _mean_ci(vv, alpha)
            rows.append({"层": str(lv), "n": int(vv.size), "差值": _round(vv.mean(), digits),
                         "95%CI": f"{lo_i:.{digits}f}–{hi_i:.{digits}f}",
                         "P值": fmt_p(float(rr.pvalue)) + p_stars(float(rr.pvalue)),
                         "se": ss, "diff": float(vv.mean())})
        if rows:
            res.add_table("by_stratum", pd.DataFrame(rows).drop(columns=["se", "diff"]))
            pooled = _pool_strata(rows)
            if pooled:
                res.add_metric("pooled_diff", round(pooled["diff"], digits))
                res.add_metric("pooled_p", fmt_p(pooled["p"]))
                res.add_text(
                    f"分层逆方差合并：差值 {pooled['diff']:.{digits}f}，P={fmt_p(pooled['p'])}；"
                    f"异质性 Q={pooled['q']:.2f}（P={fmt_p(pooled['q_p'])}）。"
                )
    if plot:
        _plot_paired(d, res)
    _maybe_export(res, export, "result", "配对检验")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 成组两样本
# ---------------------------------------------------------------------------
def independent_test(
    df: pd.DataFrame,
    y: str,
    group: str,
    run: RunContext | None = None,
    method: str = "auto",
    equal_var: bool | None = None,
    alpha: float = 0.05,
    alternative: str = "two-sided",
    digits: int = 3,
    margin: float = 0.0,
    exact: bool = False,
    strata: str | None = None,
    plot: bool = True,
    export=None,
) -> Result:
    """两组独立连续变量比较（t / Welch / Mann-Whitney），支持非劣效与分层。"""
    require_columns(df, [y, group] + ([strata] if strata else []), "两组比较")
    cols = [y, group] + ([strata] if strata else [])
    data = df[cols].dropna()
    data[y] = pd.to_numeric(data[y], errors="coerce")
    data = data.dropna()
    # 先看结局变量本身：全是缺失时 dropna 会把表清空，接着报"组别有 0 个水平"，
    # 用户跑去查分组变量，其实问题在结局列（实测踩过）
    if data.empty and df[y].notna().sum() == 0:
        raise ValueError(f"{y} 没有有效数值（整列缺失或全是非数字），无法做组间比较")
    levels = sorted(data[group].astype("string").unique().tolist())
    if len(levels) != 2:
        raise ValueError(f"{group} 有 {len(levels)} 个水平，两组比较只接受 2 组；多组请用 anova_test")
    a = data.loc[data[group].astype("string") == levels[0], y].to_numpy(dtype=float)
    b = data.loc[data[group].astype("string") == levels[1], y].to_numpy(dtype=float)
    _warn_small = ""
    if min(len(a), len(b)) < 5:
        # 每组 3 例也能算出 p 值，但效能不足、正态性检验也测不出来，
        # 不提示的话用户会当成"阴性结果"写进论文
        _warn_small = (f"每组样本过少（{levels[0]} n={len(a)}、{levels[1]} n={len(b)}）："
                       f"P 值不稳定，正态性检验也失效；建议每組 ≥30 例或改用非参数方法并说明局限")

    p_a, p_b = normality(pd.Series(a))[1], normality(pd.Series(b))[1]
    lev_p = float(st.levene(a, b, center="median").pvalue)
    if method == "auto":
        method = "t" if (p_a > 0.05 and p_b > 0.05) else "mw"
    if method == "t":
        equal = (lev_p > 0.05) if equal_var is None else bool(equal_var)
        r = st.ttest_ind(a, b, equal_var=equal, alternative=alternative)
        name = "Student t" if equal else "Welch t"
        dfree = (a.size + b.size - 2) if equal else float(
            (a.var(ddof=1) / a.size + b.var(ddof=1) / b.size) ** 2
            / ((a.var(ddof=1) / a.size) ** 2 / (a.size - 1)
               + (b.var(ddof=1) / b.size) ** 2 / (b.size - 1)))
        p_val = float(r.pvalue)
        stat = float(r.statistic)
    else:
        try:
            r = st.mannwhitneyu(a, b, alternative=alternative,
                                method="exact" if exact else "auto")
        except ValueError:
            r = st.mannwhitneyu(a, b, alternative=alternative, method="auto")
        name = "Mann-Whitney U" + ("（精确）" if exact else "")
        p_val, stat, dfree = float(r.pvalue), float(r.statistic), float("nan")

    diff = float(a.mean() - b.mean())
    se = math.sqrt(a.var(ddof=1) / a.size + b.var(ddof=1) / b.size)
    ddf = max(dfree if np.isfinite(dfree) else a.size + b.size - 2, 1)
    tcrit = st.t.ppf(1 - alpha / 2, ddf)
    d = cohen_d(pd.Series(a), pd.Series(b))
    lo, hi = diff - tcrit * se, diff + tcrit * se
    if alternative == "greater":
        lo, hi = diff - st.t.ppf(1 - alpha, ddf) * se, float("inf")
    elif alternative == "less":
        lo, hi = float("-inf"), diff + st.t.ppf(1 - alpha, ddf) * se
    p_ni = float("nan")
    if margin and margin > 0:
        zstat = (diff + margin) / se if se > 0 else float("nan")
        p_ni = float(st.norm.sf(zstat)) if zstat == zstat else float("nan")

    res = Result.create("两组比较", run, n=int(a.size + b.size), method=name,
                        alpha=alpha, alternative=alternative, margin=margin)
    row = {
        "变量": y, "组别": f"{levels[0]} vs {levels[1]}", "检验": name,
        f"{levels[0]}": f"{a.mean():.{digits}f}±{a.std(ddof=1):.{digits}f}（n={a.size}）",
        f"{levels[1]}": f"{b.mean():.{digits}f}±{b.std(ddof=1):.{digits}f}（n={b.size}）",
        "均数差": _round(diff, digits),
        f"{int((1 - alpha) * 100)}%CI下限": _bound(lo, digits),
        f"{int((1 - alpha) * 100)}%CI上限": _bound(hi, digits),
        "统计量": _round(stat, digits),
        "P值": fmt_p(p_val) + p_stars(p_val),
        "Cohen d": _round(d, digits),
        "正态性P": f"{fmt_p(p_a)} / {fmt_p(p_b)}",
        "Levene P": fmt_p(lev_p),
        "单双侧": alternative,
    }
    if margin and margin > 0:
        row["非劣效界值"] = margin
        row["非劣效P(单侧)"] = fmt_p(p_ni) + p_stars(p_ni)
    res.add_table("result", pd.DataFrame([row]))
    res.add_metric("diff", _round(diff, digits))
    res.add_metric("p", fmt_p(p_val))
    res.add_text(
        f"{levels[0]} vs {levels[1]}：{diff:.{digits}f}"
        f"（{int((1 - alpha) * 100)}%CI "
        + ("-∞" if not np.isfinite(lo) else f"{lo:.{digits}f}")
        + "–" + ("∞" if not np.isfinite(hi) else f"{hi:.{digits}f}")
        + f"），{name} P={fmt_p(p_val)}，Cohen d={d:.2f}。"
    )
    if margin and margin > 0:
        res.add_text(
            f"非劣效检验：界值 {margin}，单侧 P={fmt_p(p_ni)}；"
            f"若 P<{alpha} 且 CI 下限 > −{margin}，可认为试验组不劣于对照组。"
        )
    if max(p_a, p_b) < 0.05 and method == "t":
        res.warn("两组均偏离正态，建议改用 Mann-Whitney（method='mw'）")
    if _warn_small:
        res.warn(_warn_small)

    if strata:
        rows = []
        for lv, g in data.groupby(data[strata].astype("string"), observed=True):
            aa = pd.to_numeric(g.loc[g[group].astype("string") == levels[0], y],
                               errors="coerce").dropna().to_numpy(dtype=float)
            bb = pd.to_numeric(g.loc[g[group].astype("string") == levels[1], y],
                               errors="coerce").dropna().to_numpy(dtype=float)
            if aa.size < 3 or bb.size < 3:
                continue
            rr = st.ttest_ind(aa, bb, equal_var=False, alternative=alternative)
            ss = math.sqrt(aa.var(ddof=1) / aa.size + bb.var(ddof=1) / bb.size)
            rows.append({"层": str(lv), "n1": int(aa.size), "n2": int(bb.size),
                         "均数差": _round(aa.mean() - bb.mean(), digits),
                         "SE": _round(ss, digits),
                         "P值": fmt_p(float(rr.pvalue)) + p_stars(float(rr.pvalue)),
                         "diff": float(aa.mean() - bb.mean()), "se": ss})
        if rows:
            res.add_table("by_stratum", pd.DataFrame(rows).drop(columns=["diff", "se"]))
            pooled = _pool_strata(rows)
            if pooled:
                res.add_metric("pooled_diff", round(pooled["diff"], digits))
                res.add_metric("pooled_p", fmt_p(pooled["p"]))
                res.add_text(
                    f"分层逆方差合并：均数差 {pooled['diff']:.{digits}f}，P={fmt_p(pooled['p'])}；"
                    f"异质性 Q={pooled['q']:.2f}（P={fmt_p(pooled['q_p'])}）。"
                )
    if plot:
        _plot_groups(a, b, levels, y, res)
    _maybe_export(res, export, "result", "两组比较")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 分类与方差
# ---------------------------------------------------------------------------
def chi_square_test(df: pd.DataFrame, row: str, col: str, run: RunContext | None = None,
                    exact: bool | None = None, digits: int = 3, export=None) -> Result:
    """分类变量关联：卡方 / 连续校正卡方 / Fisher 精确 + Cramér's V + 标化残差。"""
    require_columns(df, [row, col], "卡方检验")
    data = df[[row, col]].dropna()
    ct = pd.crosstab(data[row], data[col])
    if ct.shape[0] < 2 or ct.shape[1] < 2:
        raise ValueError("交叉表至少需要 2×2，请检查变量水平")
    tab = ct.to_numpy(dtype=float)
    expected = st.chi2_contingency(tab, correction=False)[3]
    small = (expected < 5).mean()

    if exact is None:
        exact = tab.shape == (2, 2) and (expected < 5).any()
    if exact:
        _, p = st.fisher_exact(tab)
        chi2, dof, method = float("nan"), 1, "Fisher 精确"
    elif tab.shape == (2, 2):
        chi2, p, dof, _ = st.chi2_contingency(tab, correction=True)
        method = "卡方（连续校正）"
    else:
        chi2, p, dof, _ = st.chi2_contingency(tab, correction=False)
        method = "Pearson 卡方"

    v = cramers_v(tab)
    sr = (tab - expected) / np.sqrt(expected)
    resid = pd.DataFrame(sr, index=ct.index, columns=ct.columns).round(2)
    resid.insert(0, "行/列", [str(i) for i in ct.index])

    res = Result.create("卡方检验", run, n=int(tab.sum()), method=method)
    long = ct.reset_index().rename(columns={row: f"{row}\\{col}"})
    res.add_table("crosstab", long)
    res.add_table("expected", pd.DataFrame(expected.round(1), index=ct.index,
                                           columns=ct.columns).reset_index())
    res.add_table("std_residual", resid)
    res.add_table("result", pd.DataFrame([{
        "行变量": row, "列变量": col, "检验": method, "n": int(tab.sum()),
        "卡方": _round(chi2, digits), "自由度": int(dof),
        "P值": fmt_p(float(p)) + p_stars(float(p)),
        "Cramér's V": _round(v, digits), "期望频数<5比例": f"{small:.0%}",
    }]))
    res.add_text(
        f"{method}：χ²={chi2:.2f}，P={fmt_p(float(p))}；关联强度 Cramér's V={v:.2f}"
        "（0.1 弱 / 0.3 中 / 0.5 强）。"
    )
    if small > 0.2 and not exact:
        res.warn(f"{small:.0%} 的格子期望频数<5，卡方近似不可靠，建议 Fisher 或合并类别")
    _maybe_export(res, export, "result", "卡方检验")
    res.save()
    return res


def mcnemar_test(df: pd.DataFrame, before: str, after: str, run: RunContext | None = None,
                 exact: bool | None = None) -> Result:
    """配对分类资料（同一批人前后两次阳性/阴性）用 McNemar。"""
    require_columns(df, [before, after], "McNemar 检验")
    data = df[[before, after]].dropna()
    a = binary_array(data[before], before)
    b = binary_array(data[after], after)
    tab = pd.crosstab(pd.Series(a, name=f"{before}=1"), pd.Series(b, name=f"{after}=1"))
    n01 = int(((a == 0) & (b == 1)).sum())
    n10 = int(((a == 1) & (b == 0)).sum())
    disc = n01 + n10
    if disc == 0:
        raise ValueError("前后两次结果完全一致，McNemar 无法计算")

    if exact is None:
        exact = disc < 25
    if exact:
        p = float(st.binomtest(n01, disc, 0.5).pvalue)
        stat, method = float(min(n01, n10)), "McNemar 精确法"
    else:
        stat = (abs(n01 - n10) - 1) ** 2 / disc
        p = float(st.chi2.sf(stat, 1))
        method = "McNemar（连续性校正）"

    res = Result.create("McNemar 配对检验", run, n=int(len(a)), discordant=disc)
    res.add_table("crosstab", tab.reset_index())
    res.add_table("result", pd.DataFrame([{
        "检验": method, "n": int(len(a)),
        "前阴后阳": n01, "前阳后阴": n10, "不一致对": disc,
        "统计量": round(stat, 3), "P值": fmt_p(p) + p_stars(p),
    }]))
    res.add_text(
        f"{method}：不一致对 {disc} 例（前阴后阳 {n01}，前阳后阴 {n10}），P={fmt_p(p)}；"
        "仅不一致对参与检验。"
    )
    res.save()
    return res


def variance_test(df: pd.DataFrame, y: str, group: str, run: RunContext | None = None) -> Result:
    """方差齐性：Levene（稳健，默认）/ Bartlett（正态时更有效）/ Fligner（非参数）。"""
    require_columns(df, [y, group], "方差齐性检验")
    data = df[[y, group]].dropna()
    data[y] = pd.to_numeric(data[y], errors="coerce")
    data = data.dropna()
    groups = [g.to_numpy(dtype=float) for _, g in data.groupby(data[group].astype("string"))[y]
              if len(g) >= 2]
    if len(groups) < 2:
        raise ValueError("至少需要两组")

    rows = []
    lev = st.levene(*groups, center="median")
    rows.append({"检验": "Levene（中位数中心）", "统计量": round(float(lev.statistic), 3),
                 "P值": fmt_p(float(lev.pvalue)), "结论": "方差齐" if lev.pvalue > 0.05 else "方差不齐"})
    if all(normality(pd.Series(g))[1] > 0.05 for g in groups):
        bar = st.bartlett(*groups)
        rows.append({"检验": "Bartlett", "统计量": round(float(bar.statistic), 3),
                     "P值": fmt_p(float(bar.pvalue)), "结论": "方差齐" if bar.pvalue > 0.05 else "方差不齐"})
    fl = st.fligner(*groups)
    rows.append({"检验": "Fligner-Killeen", "统计量": round(float(fl.statistic), 3),
                 "P值": fmt_p(float(fl.pvalue)), "结论": "方差齐" if fl.pvalue > 0.05 else "方差不齐"})

    res = Result.create("方差齐性检验", run, n_groups=len(groups))
    res.add_table("result", pd.DataFrame(rows))
    res.add_text("方差齐（Levene P>0.05）用 Student t / ANOVA；不齐用 Welch t / Welch ANOVA。")
    res.save()
    return res


def _dunn(data: pd.DataFrame, y: str, group: str) -> pd.DataFrame:
    """Dunn 事后两两比较（Kruskal-Wallis 之后），BH 校正。

    实现已统一到 :func:`kunai_std.stats.ranks.dunn_test`，此处保留薄包装，
    保证旧调用方（`anova_test(method="kw")`）行为不变。
    """
    from .ranks import dunn_test

    out = dunn_test(data, y, group, p_adjust="fdr_bh")
    if "校正P(BH（FDR）)" in out.columns:
        out = out.rename(columns={"校正P(BH（FDR）)": "校正P(BH)"})
    return out


def _adjust_p(p: list[float], method: str) -> list[float]:
    """兼容包装：真正的实现在 :func:`kunai_std.stats.common.adjust_pvalues`。"""
    from .common import adjust_pvalues

    if method == "none":
        return p
    return adjust_pvalues(p, method)



def _welch_anova(groups: list[np.ndarray]) -> tuple[float, float, float, float]:
    """Welch ANOVA：返回 (F, df1, df2, p)。"""
    k = len(groups)
    n = np.array([g.size for g in groups], dtype=float)
    m = np.array([g.mean() for g in groups])
    v = np.array([g.var(ddof=1) for g in groups])
    w = n / v
    W = w.sum()
    mw = (w * m).sum() / W
    df1 = k - 1
    num = (w * (m - mw) ** 2).sum() / df1
    tmp = ((1 - w / W) ** 2 / (n - 1)).sum()
    den = 1 + 2 * (k - 2) / (k**2 - 1) * tmp
    F = num / den
    df2 = 1 / (3 / (k**2 - 1) * tmp)
    return float(F), float(df1), float(df2), float(st.f.sf(F, df1, df2))


def anova_test(
    df: pd.DataFrame,
    y: str,
    group: str,
    run: RunContext | None = None,
    posthoc: bool = True,
    method: str = "auto",
    equal_var: bool = True,
    alpha: float = 0.05,
    digits: int = 3,
    posthoc_method: str = "tukey",
    p_adjust: str = "none",
    export=None,
) -> Result:
    """多组连续变量比较：ANOVA（Tukey/LSD）或 Kruskal-Wallis（Dunn），支持 P 调整。"""
    require_columns(df, [y, group], "多组比较")
    data = df[[y, group]].dropna()
    data[y] = pd.to_numeric(data[y], errors="coerce")
    data = data.dropna()
    data[group] = data[group].astype("string")
    levels = sorted(data[group].unique().tolist())
    if len(levels) < 2:
        raise ValueError("分组变量至少需要 2 个水平")
    groups = [data.loc[data[group] == lv, y].to_numpy(dtype=float) for lv in levels]
    groups = [g for g in groups if g.size >= 2]
    if len(groups) < 2:
        raise ValueError("每组至少需要 2 个观测")

    if method == "auto":
        method = "anova" if all(normality(pd.Series(g))[1] > 0.05 for g in groups) else "kw"
    if method == "anova":
        if equal_var:
            r = st.f_oneway(*groups)
            name, stat, p = "单因素 ANOVA", float(r.statistic), float(r.pvalue)
        else:
            stat, _, _, p = _welch_anova(groups)
            name = "Welch ANOVA"
        allv = np.concatenate(groups)
        ss_total = float(((allv - allv.mean()) ** 2).sum())
        ss_between = sum(g.size * (g.mean() - allv.mean()) ** 2 for g in groups)
        eta2 = float(ss_between / ss_total) if ss_total > 0 else float("nan")
    else:
        r = st.kruskal(*groups)
        name, stat, p = "Kruskal-Wallis", float(r.statistic), float(r.pvalue)
        n = sum(g.size for g in groups)
        eta2 = float((stat - len(groups) + 1) / (n - len(groups))) if n > len(groups) else float("nan")

    res = Result.create("多组比较", run, n=int(len(data)), n_groups=len(levels),
                        method=name, alpha=alpha)
    desc = pd.DataFrame([{
        "组别": lv, "n": int(g.size), "均值": _round(g.mean(), digits),
        "标准差": _round(g.std(ddof=1), digits),
        "中位数": _round(np.median(g), digits),
        "P25": _round(np.percentile(g, 25), digits),
        "P75": _round(np.percentile(g, 75), digits),
    } for lv, g in zip(levels, groups, strict=False)])
    res.add_table("descriptive", desc)
    res.add_table("result", pd.DataFrame([{
        "变量": y, "检验": name, "统计量": _round(stat, digits),
        "P值": fmt_p(p) + p_stars(p), "效应量η²": _round(eta2, digits),
        "组数": len(groups), "方差齐性假设": "是" if equal_var else "否（Welch）",
    }]))

    if posthoc and len(groups) >= 3:
        if method == "anova" and posthoc_method in {"tukey", "lsd"}:
            rows = []
            if posthoc_method == "tukey":
                th = st.tukey_hsd(*groups)
                ci = th.confidence_interval(0.95)
                for i, a in enumerate(levels):
                    for j, b in enumerate(levels):
                        if j <= i:
                            continue
                        rows.append({"组1": a, "组2": b,
                                     "均数差": _round(groups[i].mean() - groups[j].mean(), digits),
                                     "95%CI下限": _round(ci.low[i, j], digits),
                                     "95%CI上限": _round(ci.high[i, j], digits),
                                     "P值": float(th.pvalue[i, j])})
            else:
                n_all = sum(g.size for g in groups)
                ss_within = sum(float(((g - g.mean()) ** 2).sum()) for g in groups)
                mse = ss_within / (n_all - len(groups))
                for i, a in enumerate(levels):
                    for j, b in enumerate(levels):
                        if j <= i:
                            continue
                        se = math.sqrt(mse * (1 / groups[i].size + 1 / groups[j].size))
                        t = (groups[i].mean() - groups[j].mean()) / se if se > 0 else float("nan")
                        rows.append({"组1": a, "组2": b,
                                     "均数差": _round(groups[i].mean() - groups[j].mean(), digits),
                                     "95%CI下限": _round(groups[i].mean() - groups[j].mean()
                                                         - st.t.ppf(0.975, n_all - len(groups)) * se, digits),
                                     "95%CI上限": _round(groups[i].mean() - groups[j].mean()
                                                         + st.t.ppf(0.975, n_all - len(groups)) * se, digits),
                                     "P值": float(2 * st.t.sf(abs(t), n_all - len(groups)))})
            post = pd.DataFrame(rows)
            if p_adjust != "none" and not post.empty:
                post["校正P"] = [round(v, 4) for v in _adjust_p(post["P值"].tolist(), p_adjust)]
            if not post.empty:
                post["P值"] = post["P值"].map(lambda v: fmt_p(v))
                if "校正P" in post.columns:
                    post["校正P"] = post["校正P"].map(lambda v: fmt_p(v))
            res.add_table("posthoc", post)
            res.add_text(f"多重比较方法：{posthoc_method}；P 调整：{p_adjust}。")
        else:
            dunn = _dunn(data, y, group)
            res.add_table("posthoc", dunn)
            res.add_text("Kruskal-Wallis 事后用 Dunn 检验，P 值按 BH 校正。")

    res.add_text(
        f"{name}：统计量={stat:.2f}，P={fmt_p(p)}，效应量 η²={eta2:.3f}"
        "（0.01 小 / 0.06 中 / 0.14 大）。"
    )
    _maybe_export(res, export, "result", "多组比较")
    res.save()
    return res


# ---------------------------------------------------------------------------
def hypothesis_test(
    df: pd.DataFrame | None = None,
    kind: str = "t2",
    y: str | None = None,
    group: str | None = None,
    x: str | None = None,
    before: str | None = None,
    after: str | None = None,
    mu: float = 0.0,
    method: str = "auto",
    alpha: float = 0.05,
    alternative: str = "two-sided",
    digits: int = 3,
    equal_var: bool | None = None,
    exact: bool = False,
    strata: str | None = None,
    margin: float = 0.0,
    posthoc_method: str = "tukey",
    p_adjust: str = "none",
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    run: RunContext | None = None,
) -> Result:
    """统一入口：``kind`` ∈ :data:`KINDS`。"""
    if kind not in KINDS:
        raise ValueError(f"kind 只能是 {list(KINDS)}")
    if kind == "t1":
        if df is not None and y:
            v = df[y]
            st_col = df[strata] if strata and strata in df.columns else None
        elif x:
            v, st_col = pd.Series(x), None
        else:
            raise ValueError("单样本检验需要 y（列名）")
        return one_sample_t(v, mu=mu, run=run, nonparametric=(method == "wilcoxon"),
                            exact=exact, alpha=alpha, alternative=alternative,
                            digits=digits, strata=st_col, export=export)
    if kind in {"t2", "paired", "mw", "wilcoxon"}:
        if kind in {"paired", "wilcoxon"}:
            if df is None or not before or not after:
                raise ValueError("配对检验需要 before 与 after 列名")
            if kind == "wilcoxon":
                method = "wilcoxon"
            return paired_test(df[before], df[after], run=run, method=method,
                               alpha=alpha, alternative=alternative, exact=exact,
                               digits=digits,
                               strata=df[strata] if strata and strata in df.columns else None,
                               plot=plot, export=export)
        if df is None or not y or not group:
            raise ValueError("两组比较需要 y 与 group")
        if kind == "mw":
            method = "mw"
        return independent_test(df, y=y, group=group, run=run, method=method,
                                equal_var=equal_var, alpha=alpha, alternative=alternative,
                                digits=digits, margin=margin, exact=exact,
                                strata=strata, plot=plot, export=export)
    if kind == "chi2":
        if df is None or not x or not group:
            raise ValueError("卡方检验需要 x（行变量）与 group（列变量）")
        return chi_square_test(df, row=x, col=group, run=run, digits=digits, export=export)
    if kind == "mcnemar":
        if df is None or not before or not after:
            raise ValueError("McNemar 需要 before 与 after 两个二分类列")
        return mcnemar_test(df, before=before, after=after, run=run)
    if kind == "variance":
        if df is None or not y or not group:
            raise ValueError("方差齐性检验需要 y 与 group")
        return variance_test(df, y=y, group=group, run=run)
    return anova_test(df, y=y, group=group, run=run, method=method,   # type: ignore[arg-type]
                      equal_var=True if equal_var is None else equal_var,
                      alpha=alpha, digits=digits, posthoc_method=posthoc_method,
                      p_adjust=p_adjust, export=export)


def _plot_paired(d: np.ndarray, res: Result) -> None:
    """配对差值：直方图 + Q-Q 图（对应界面"差值直方图/差值 Q-Q 图"）。"""
    from ..core.io import style

    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].hist(d, bins=min(25, max(5, int(np.sqrt(d.size)))), color="#8fb3ff",
                 edgecolor="white")
    axes[0].axvline(0, color="black", ls="--", lw=0.9)
    axes[0].set_title("差值直方图")
    axes[0].set_xlabel("差值（前-后）")
    axes[0].set_ylabel("频数")
    st.probplot(d, dist="norm", plot=axes[1])
    axes[1].set_title("差值 Q-Q 图")
    fig.tight_layout()
    res.add_figure(fig, "paired_diff")
    plt.close(fig)


def _plot_groups(a: np.ndarray, b: np.ndarray, levels: list[str], y: str, res: Result) -> None:
    """两组直方图（对应界面"直方图"）。"""
    from ..core.io import style

    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, v, lv in zip(axes, (a, b), levels, strict=False):
        ax.hist(v, bins=min(20, max(5, int(np.sqrt(v.size)))), color="#8fb3ff",
                edgecolor="white")
        ax.set_title(f"{lv}（n={v.size}）")
        ax.set_xlabel(y)
    axes[0].set_ylabel("频数")
    fig.tight_layout()
    res.add_figure(fig, "hist_by_group")
    plt.close(fig)
