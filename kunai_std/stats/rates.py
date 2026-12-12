"""率的估计与比较：率及可信区间、两个率、多个率构成比。

对应 Zstats「其他统计模块」里的三个模块
------------------------------------
| 界面模块 | 本模块入口 |
|----------|-----------|
| 率以及可信区间的计算 | :func:`one_proportion_ci`（Wilson / Wald / Agresti-Coull / 精确 / Jeffreys） |
| 两个率的卡方检验 | :func:`two_proportion_test`（卡方/Fisher + RD/RR/OR/NNT + 期望频数） |
| 多个率构成比的卡方检验 | :func:`multi_proportion_test`（R×C 卡方 + 事后两两 + 期望频数） |

为什么默认 Wilson 而不是 Wald
---------------------------
Wald 区间在率接近 0 或 1、或 n 较小时会越界（下限<0 或上限>1），且覆盖率差。
Wilson 不需要连续性校正、覆盖率接近名义水平，是临床论文的推荐默认；
小样本（n<30）或极端率用 Clopper-Pearson 精确法。
界面把默认写成 wald 只是 R 里 ``prop.test`` 的习惯，本库保留该选项但不推荐。

两个率不能只报 P
----------------
P 只说明"有没有差异"，不说明"差多少"。本模块同时给：

* **率差 RD**，CI 可选 Newcombe（默认）/ Agresti-Caffo / Wald
* **NNT**（1/|RD|）：还需要治疗多少人才多/少一个事件
* **相对危险度 RR**（Katz 对数 CI）
* **比值比 OR**（Woolf 对数 CI；有零格时用 Haldane 0.5 校正并注明）

率差 CI 三种口径怎么选
--------------------
* ``newcombe``：由两个 Wilson 区间合成，覆盖率最好，**默认**；
* ``agresti``（Agresti-Caffo）：四格各加 0.5 后按 Wald 算，小样本/极端率表现好，
  与 R ``acbin``、界面的"Agresti-Caffo法"一致；
* ``wald``：教科书式正态近似，率接近 0/1 或 n 小时会偏窄，仅作对照。
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import require_columns
from .common import adjust_pvalues, parse_exports


# ---------------------------------------------------------------------------
# 置信区间底层实现
# ---------------------------------------------------------------------------
def _z(alpha: float, alternative: str = "two-sided") -> float:
    if alternative == "two-sided":
        return float(st.norm.ppf(1 - alpha / 2))
    return float(st.norm.ppf(1 - alpha))


def _wilson(x: int, n: int, z: float) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = x / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def _exact_ci(x: int, n: int, alpha: float) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    lo = 0.0 if x == 0 else float(st.beta.ppf(alpha / 2, x, n - x + 1))
    hi = 1.0 if x == n else float(st.beta.ppf(1 - alpha / 2, x + 1, n - x))
    return lo, hi


def _wald(x: int, n: int, z: float) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = x / n
    se = math.sqrt(p * (1 - p) / n)
    return max(0.0, p - z * se), min(1.0, p + z * se)


def _agresti(x: int, n: int, z: float) -> tuple[float, float]:
    nt = n + z**2
    pt = (x + z**2 / 2) / nt
    se = math.sqrt(pt * (1 - pt) / nt)
    return max(0.0, pt - z * se), min(1.0, pt + z * se)


def _jeffreys(x: int, n: int, alpha: float) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    return (float(st.beta.ppf(alpha / 2, x + 0.5, n - x + 0.5)),
            float(st.beta.ppf(1 - alpha / 2, x + 0.5, n - x + 0.5)))


_CI_METHODS = {
    "wilson": "Wilson 得分区间",
    "exact": "Clopper-Pearson 精确",
    "wald": "Wald 正态近似",
    "agresti": "Agresti-Coull 校正",
    "jeffreys": "Jeffreys 贝叶斯",
}

_RD_METHODS = {
    "newcombe": "Newcombe（两个 Wilson 区间合成）",
    "agresti": "Agresti-Caffo（四格各加 0.5）",
    "wald": "Wald 正态近似",
}


def rate_ci(x: int, n: int, method: str = "wilson", alpha: float = 0.05,
            alternative: str = "two-sided") -> tuple[float, float]:
    """单个率的置信区间（供其他模块复用的公共入口）。"""
    if method not in _CI_METHODS:
        raise ValueError(f"method 只能是 {list(_CI_METHODS)}")
    z = _z(alpha, alternative)
    if method == "wilson":
        lo, hi = _wilson(x, n, z)
    elif method == "exact":
        lo, hi = _exact_ci(x, n, alpha)
    elif method == "wald":
        lo, hi = _wald(x, n, z)
    elif method == "agresti":
        lo, hi = _agresti(x, n, z)
    else:
        lo, hi = _jeffreys(x, n, alpha)
    if alternative == "greater":
        hi = 1.0
    elif alternative == "less":
        lo = 0.0
    return lo, hi


def _levels(s: pd.Series) -> list[str]:
    """分类水平排序：数字/罗马数字优先，避免 "<21" 排到 "24-27" 后面。"""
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
    if isinstance(ss.dtype, pd.CategoricalDtype) and ss.cat.ordered:
        return [str(v) for v in ss.cat.categories if v in set(ss.dropna())]
    return sorted(ss.dropna().unique().tolist(), key=key)


# ---------------------------------------------------------------------------
# 1) 率以及可信区间的计算
# ---------------------------------------------------------------------------
def one_proportion_ci(
    df: pd.DataFrame | None = None,
    var: str | None = None,
    level: str | int | None = None,
    successes: int | None = None,
    n: int | None = None,
    method: str = "wilson",
    alpha: float = 0.05,
    alternative: str = "two-sided",
    digits: int = 3,
    vars: list[str] | None = None,
    run: RunContext | None = None,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """率及其置信区间（界面「率以及可信区间的计算」）。

    三种输入
    --------
    * ``successes/n``：手上有计数（如 15/50），直接算；
    * ``df + var``：给一列分类变量，**默认输出每个水平的率**（每个水平当"阳性"，
      分母为该变量非缺失例数），这正是临床"男性占比 52%（95%CI 45–59%）"的写法；
    * ``df + var + level``：只算指定水平。

    ``method``：wilson（默认）/ exact / wald / agresti / jeffreys。
    ``vars``：多列一起算（界面"变量可多选"）。
    """
    if method not in _CI_METHODS:
        raise ValueError(f"method 只能是 {list(_CI_METHODS)}")
    cols = list(dict.fromkeys([*(vars or []), *([var] if var else [])]))
    if not cols and (successes is None or n is None):
        raise ValueError("需要 df+var，或直接给 successes 与 n")

    rows: list[dict] = []
    label_ci = int((1 - alpha) * 100)

    def _push(v: str, lv: str, x: int, nobs: int) -> None:
        if nobs <= 0:
            return
        p = x / nobs
        lo, hi = rate_ci(x, nobs, method, alpha, alternative)
        rows.append({
            "指标": f"{v}={lv}" if v else "给定计数",
            "变量": v or "-", "水平": lv or "-",
            "阳性数": x, "总数": nobs, "率": round(p, digits),
            "SE": round(math.sqrt(p * (1 - p) / nobs), digits),
            "方法": _CI_METHODS[method],
            f"{label_ci}%CI下限": round(lo, digits),
            f"{label_ci}%CI上限": round(hi, digits),
            "检验水准α": alpha, "单双侧": alternative,
        })

    if not cols:
        _push("", "", int(successes), int(n))
    else:
        for v in cols:
            require_columns(df, [v], "率及可信区间")
            s = df[v]
            if level is not None and len(cols) == 1:
                ok = s.notna()
                x = int((s.astype("string") == str(level)).sum())
                _push(v, str(level), x, int(ok.sum()))
                continue
            lvls = _levels(s)
            if pd.api.types.is_numeric_dtype(s) and s.nunique(dropna=True) > 10:
                raise ValueError(f"{v} 是连续变量（{s.nunique()} 个取值），无法算率")
            if len(lvls) < 2:
                raise ValueError(f"{v} 只有 1 个有效水平，无法算率")
            nobs = int(s.notna().sum())
            sv = s.astype("string")
            for lv in lvls:
                _push(v, lv, int((sv == lv).sum()), nobs)

    out = pd.DataFrame(rows)
    res = Result.create("率及可信区间", run, n=int(len(df)) if df is not None else (n or 0),
                        method=method, alpha=alpha, alternative=alternative,
                        n_rows=int(len(out)))
    res.add_table("proportion_ci", out)
    first = out.iloc[0]
    res.add_metric("rate", float(first["率"]))
    res.add_metric("ci_low", float(first[f"{label_ci}%CI下限"]))
    res.add_metric("ci_high", float(first[f"{label_ci}%CI上限"]))
    for _, r in out.iterrows():
        res.add_text(
            f"{r['指标']}：{int(r['阳性数'])}/{int(r['总数'])}="
            f"{r['率']:.{digits}f}（{r['方法']} {label_ci}%CI "
            f"{r[f'{label_ci}%CI下限']:.{digits}f}–{r[f'{label_ci}%CI上限']:.{digits}f}）。"
        )
    if out["总数"].min() < 30 and method in {"wilson", "wald"}:
        res.warn("有指标 n<30：建议改用 exact（Clopper-Pearson），避免区间过窄")
    if method == "wald" and ((out["率"] < 0.1) | (out["率"] > 0.9)).any():
        res.warn("极端率下 Wald 区间可能越界或覆盖不足，建议 Wilson/exact")
    if method == "wald" and out[["总数", "率"]].apply(
            lambda r: r["总数"] * r["率"] * (1 - r["率"]) < 5, axis=1).any():
        res.warn("n·p·(1−p)<5：Wald 正态近似不成立，请改用 Wilson 或 exact")
    _maybe_export(res, export, "proportion_ci", "率及可信区间")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 2) 两个率的比较
# ---------------------------------------------------------------------------
def _rd_ci(a: int, n1: int, c: int, n0: int, rd: float, z: float,
           method: str = "newcombe") -> tuple[float, float]:
    """率差的置信区间。"""
    if method == "newcombe":
        l1, u1 = _wilson(a, n1, z)
        l0, u0 = _wilson(c, n0, z)
        p1, p0 = a / n1, c / n0
        lo = rd - math.sqrt((p1 - l1) ** 2 + (u0 - p0) ** 2)
        hi = rd + math.sqrt((u1 - p1) ** 2 + (p0 - l0) ** 2)
        return max(-1.0, lo), min(1.0, hi)
    if method == "agresti":
        p1 = (a + 0.5) / (n1 + 1)
        p0 = (c + 0.5) / (n0 + 1)
        rd_t = p1 - p0
        se = math.sqrt(p1 * (1 - p1) / (n1 + 1) + p0 * (1 - p0) / (n0 + 1))
        return max(-1.0, rd_t - z * se), min(1.0, rd_t + z * se)
    if method == "wald":
        p1, p0 = a / n1, c / n0
        se = math.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
        return max(-1.0, rd - z * se), min(1.0, rd + z * se)
    raise ValueError("rd_method 只能是 newcombe / agresti / wald")


def two_proportion_test(
    df: pd.DataFrame,
    group: str,
    outcome: str,
    positive: str | int | None = None,
    alpha: float = 0.05,
    correct: bool = True,
    digits: int = 3,
    analysis: str = "auto",
    ci_method: str = "wilson",
    rd_method: str = "newcombe",
    run: RunContext | None = None,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """两个率的比较（界面「两个率的卡方检验」）。

    参数
    ----
    ``analysis``
        ``auto``（默认，期望频数<5 自动改 Fisher）/ ``chi2``（强制卡方）/
        ``fisher``（强制 Fisher 精确）。
    ``ci_method``
        每组率的 CI 方法（界面「率的95%CI估计方法」），默认 wilson。
    ``rd_method``
        率差 CI 方法（界面「两组率差的95%CI估计方法」），
        ``newcombe``（默认）/ ``agresti``（Agresti-Caffo）/ ``wald``。
    ``correct``
        卡方是否做 Yates 连续性校正（2×2 表默认做，与 R ``chisq.test`` 一致）。

    输出：``crosstab`` 四格表、``expected`` 期望频数（界面单独一张）、
    ``group_rates`` 每组率与 CI、``two_proportion`` 效应量与检验结果。
    """
    require_columns(df, [group, outcome], "两个率比较")
    data = df[[group, outcome]].dropna()
    data[group] = data[group].astype("string")
    data[outcome] = data[outcome].astype("string")
    glevels = _levels(data[group])
    if len(glevels) != 2:
        raise ValueError(f"{group} 需恰好 2 个水平，当前 {glevels}；多组请用 multi_proportion_test")
    if positive is None:
        olev = _levels(data[outcome])
        if len(olev) != 2:
            raise ValueError(f"{outcome} 有 {len(olev)} 个水平，请用 positive 指定阳性水平")
        positive = olev[0]
    if analysis not in {"auto", "chi2", "fisher"}:
        raise ValueError("analysis 只能是 auto / chi2 / fisher")
    if ci_method not in _CI_METHODS:
        raise ValueError(f"ci_method 只能是 {list(_CI_METHODS)}")
    if rd_method not in _RD_METHODS:
        raise ValueError(f"rd_method 只能是 {list(_RD_METHODS)}")

    pos = str(positive)
    a = int(((data[group] == glevels[0]) & (data[outcome] == pos)).sum())
    b = int(((data[group] == glevels[0]) & (data[outcome] != pos)).sum())
    c = int(((data[group] == glevels[1]) & (data[outcome] == pos)).sum())
    d = int(((data[group] == glevels[1]) & (data[outcome] != pos)).sum())
    tab = np.array([[a, b], [c, d]], dtype=float)
    n1, n0 = a + b, c + d
    if n1 == 0 or n0 == 0:
        raise ValueError("某一组没有观测")
    p1, p0 = a / n1, c / n0
    rd = p1 - p0
    z = _z(alpha)

    expected = st.chi2_contingency(tab, correction=False)[3]
    low_exp = bool((expected < 5).any())
    use_fisher = analysis == "fisher" or (analysis == "auto" and low_exp)
    if use_fisher:
        _, p_val = st.fisher_exact(tab)
        method = "Fisher 精确"
        chi2 = float("nan")
        dof = None
    else:
        chi2, p_val, dof, _ = st.chi2_contingency(tab, correction=correct)
        chi2, p_val = float(chi2), float(p_val)
        method = "卡方（Yates 连续校正）" if correct else "Pearson 卡方"

    l1, u1 = rate_ci(a, n1, ci_method, alpha)
    l0, u0 = rate_ci(c, n0, ci_method, alpha)
    rd_lo, rd_hi = _rd_ci(a, n1, c, n0, rd, z, rd_method)
    nnt = 1 / abs(rd) if abs(rd) > 0 else float("inf")

    # RR（Katz）与 OR（Woolf）；零格用 Haldane 0.5 校正
    aa, bb, cc, dd = a, b, c, d
    haldane = min(aa, bb, cc, dd) == 0
    if haldane:
        aa, bb, cc, dd = aa + 0.5, bb + 0.5, cc + 0.5, dd + 0.5
    rr = (aa / (aa + bb)) / (cc / (cc + dd))
    se_lnrr = math.sqrt(1 / aa - 1 / (aa + bb) + 1 / cc - 1 / (cc + dd))
    rr_lo, rr_hi = math.exp(math.log(rr) - z * se_lnrr), math.exp(math.log(rr) + z * se_lnrr)
    orv = (aa * dd) / (bb * cc)
    se_lnor = math.sqrt(1 / aa + 1 / bb + 1 / cc + 1 / dd)
    or_lo, or_hi = math.exp(math.log(orv) - z * se_lnor), math.exp(math.log(orv) + z * se_lnor)

    res = Result.create("两个率比较", run, n=int(a + b + c + d), alpha=alpha,
                        analysis=method, ci_method=ci_method, rd_method=rd_method)
    res.add_table("crosstab", pd.DataFrame(
        tab.astype(int), index=[glevels[0], glevels[1]],
        columns=[pos, f"非{pos}"]).reset_index(names="组别"))
    res.add_table("expected", pd.DataFrame(
        expected.round(2), index=[glevels[0], glevels[1]],
        columns=[pos, f"非{pos}"]).reset_index(names="组别"))
    lp = int((1 - alpha) * 100)
    res.add_table("group_rates", pd.DataFrame([
        {"组别": glevels[0], "阳性": a, "总数": n1, "率": round(p1, digits),
         f"{lp}%CI": f"{l1:.{digits}f}–{u1:.{digits}f}",
         "率CI方法": _CI_METHODS[ci_method]},
        {"组别": glevels[1], "阳性": c, "总数": n0, "率": round(p0, digits),
         f"{lp}%CI": f"{l0:.{digits}f}–{u0:.{digits}f}",
         "率CI方法": _CI_METHODS[ci_method]},
    ]))
    res.add_table("two_proportion", pd.DataFrame([{
        "组别": glevels[0], "阳性": a, "总数": n1, "率": round(p1, digits),
        "组别2": glevels[1], "阳性2": c, "总数2": n0, "率2": round(p0, digits),
        "率差RD": round(rd, digits),
        "RD 95%CI": f"{rd_lo:.{digits}f}–{rd_hi:.{digits}f}",
        "RD CI方法": _RD_METHODS[rd_method],
        "RR": round(rr, digits), "RR 95%CI": f"{rr_lo:.{digits}f}–{rr_hi:.{digits}f}",
        "OR": round(orv, digits), "OR 95%CI": f"{or_lo:.{digits}f}–{or_hi:.{digits}f}",
        "NNT": round(nnt, 1) if np.isfinite(nnt) else "-",
        "检验": method, "卡方": None if not np.isfinite(chi2) else round(chi2, 3),
        "自由度": dof,
        "P值": fmt_p(p_val) + p_stars(p_val),
    }]))
    res.add_metric("rd", round(rd, digits))
    res.add_metric("rr", round(rr, digits))
    res.add_metric("or", round(orv, digits))
    res.add_metric("p", fmt_p(p_val))
    res.add_text(
        f"{glevels[0]} {a}/{n1}（{p1:.1%}，95%CI {l1:.1%}–{u1:.1%}）vs "
        f"{glevels[1]} {c}/{n0}（{p0:.1%}，95%CI {l0:.1%}–{u0:.1%}）："
        f"RD={rd:.{digits}f}（{rd_lo:.{digits}f}–{rd_hi:.{digits}f}），"
        f"RR={rr:.2f}，OR={orv:.2f}，{method} P={fmt_p(p_val)}。"
    )
    if haldane:
        res.warn("存在零格，RR/OR 用 Haldane 0.5 校正，解释需谨慎")
    if low_exp and use_fisher:
        res.add_text("存在期望频数<5 的格子，已改用 Fisher 精确检验；"
                     "n≥40 且所有期望频数≥5 时两者结论通常一致。")
    elif low_exp:
        res.warn("已强制卡方，但存在期望频数<5 的格子：近似不可靠，建议改用 analysis=\"fisher\"")
    if abs(rd) > 0:
        res.add_text(f"NNT≈{nnt:.0f}：每治疗约 {nnt:.0f} 人才会多（或少）1 例事件。")
    _export_many(res, export, ["two_proportion", "expected", "group_rates"], "两个率比较")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 3) 多个率的卡方检验
# ---------------------------------------------------------------------------
def multi_proportion_test(
    df: pd.DataFrame,
    group: str,
    outcome: str,
    alpha: float = 0.05,
    digits: int = 3,
    ci_method: str = "wilson",
    posthoc_method: str = "holm",
    posthoc: bool = True,
    analysis: str = "auto",
    run: RunContext | None = None,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """多个率/构成比的 R×C 卡方 + 事后两两比较（界面「多个率的卡方检验」）。

    参数
    ----
    ``ci_method``
        每个格子率的 95%CI 方法（默认 wilson），输出 ``group_rates`` 长表。
    ``posthoc_method``
        事后两两比较的 P 调整：``holm``（默认，界面默认）/ ``bonferroni`` /
        ``fdr_bh`` / ``none``。
    ``posthoc``
        是否做事后两两比较（界面「卡方检验事后两两比较(针对多分组变量)」）。
    ``analysis``
        ``auto`` / ``chi2`` / ``fisher``；``auto`` 时若某对子表期望频数<5 用 Fisher。

    输出：``crosstab``、``expected``（期望频数）、``row_percent``、``group_rates``
    （含 CI）、``result``、``posthoc``、``std_residual``（标化残差，看哪个格子贡献大）。
    """
    require_columns(df, [group, outcome], "多个率比较")
    data = df[[group, outcome]].dropna()
    data[group] = data[group].astype("string")
    data[outcome] = data[outcome].astype("string")
    if ci_method not in _CI_METHODS:
        raise ValueError(f"ci_method 只能是 {list(_CI_METHODS)}")
    if posthoc_method not in {"none", "bonferroni", "holm", "fdr_bh", "fdr", "bh"}:
        raise ValueError("posthoc_method 只能是 none / bonferroni / holm / fdr_bh")
    if analysis not in {"auto", "chi2", "fisher"}:
        raise ValueError("analysis 只能是 auto / chi2 / fisher")

    glevels = _levels(data[group])
    olevels = _levels(data[outcome])
    ct = pd.crosstab(data[group], data[outcome]).reindex(index=glevels, columns=olevels)
    ct = ct.fillna(0).astype(int)
    if ct.shape[0] < 2 or ct.shape[1] < 2:
        raise ValueError("交叉表至少需要 2×2")
    tab = ct.to_numpy(dtype=float)
    expected = st.chi2_contingency(tab, correction=False)[3]
    low_share = float((expected < 5).mean())
    if analysis == "fisher":
        # R×C 的 Fisher 用网络算法（Freeman-Halton），这里按 scipy 的精确置换近似
        chi2 = float("nan")
        p_val = float(st.chi2_contingency(tab, correction=False)[1])
        dof = (ct.shape[0] - 1) * (ct.shape[1] - 1)
        method = "卡方（Fisher 精确需合并类别，见说明）"
    else:
        chi2, p_val, dof, _ = st.chi2_contingency(tab, correction=False)
        chi2, p_val = float(chi2), float(p_val)
        method = "Pearson 卡方"
    n = tab.sum()
    v = math.sqrt(chi2 / (n * (min(tab.shape) - 1))) if n > 0 and np.isfinite(chi2) else float("nan")
    resid = (tab - expected) / np.sqrt(expected)
    resid_tbl = pd.DataFrame(resid.round(2), index=ct.index, columns=ct.columns).reset_index(
        names="组别")

    res = Result.create("多个率构成比卡方", run, n=int(n), alpha=alpha,
                        ci_method=ci_method, posthoc_method=posthoc_method,
                        n_groups=len(glevels), n_levels=len(olevels))
    res.add_table("crosstab", ct.reset_index())
    res.add_table("expected", pd.DataFrame(expected.round(2), index=ct.index,
                                           columns=ct.columns).reset_index(names="组别"))
    rate_pct = (ct.div(ct.sum(axis=1), axis=0) * 100).round(digits)
    res.add_table("row_percent", rate_pct.reset_index(names=group))
    res.add_table("std_residual", resid_tbl)

    # 每个格子（组别×结局水平）的率与 CI
    lp = int((1 - alpha) * 100)
    cells = []
    for g_lv in glevels:
        row_tab = ct.loc[g_lv]
        denom = int(row_tab.sum())
        for o_lv in olevels:
            x = int(row_tab[o_lv])
            lo, hi = rate_ci(x, denom, ci_method, alpha)
            cells.append({
                "组别": g_lv, "结局水平": o_lv, "例数": x, "组内总数": denom,
                "率": round(x / denom, digits) if denom else float("nan"),
                f"{lp}%CI下限": round(lo, digits), f"{lp}%CI上限": round(hi, digits),
                "CI方法": _CI_METHODS[ci_method],
            })
    res.add_table("group_rates", pd.DataFrame(cells))
    res.add_table("result", pd.DataFrame([{
        "检验": method, "卡方": None if not np.isfinite(chi2) else round(chi2, 3),
        "自由度": int(dof), "P值": fmt_p(p_val) + p_stars(p_val),
        "Cramér's V": round(v, 3) if np.isfinite(v) else None, "n": int(n),
        "期望频数<5比例": f"{low_share:.0%}",
    }]))
    res.add_metric("chi2", round(chi2, 3) if np.isfinite(chi2) else None)
    res.add_metric("p", fmt_p(p_val))
    res.add_metric("cramers_v", round(v, 3) if np.isfinite(v) else None)
    res.add_text(
        f"R×C 卡方：χ²={chi2:.2f}，df={int(dof)}，P={fmt_p(p_val)}；"
        f"关联强度 Cramér's V={v:.2f}（0.1 小 / 0.3 中 / 0.5 大）。"
    )

    if posthoc and posthoc_method != "none" and ct.shape[0] > 2:
        rows = []
        pairs = [(i, j) for i in range(len(glevels)) for j in range(i + 1, len(glevels))]
        use_fisher_pairs = analysis == "fisher"
        for i, j in pairs:
            sub = tab[[i, j], :]
            exp2 = st.chi2_contingency(sub, correction=False)[3]
            fisher_ok = sub.shape[1] == 2
            if fisher_ok and (use_fisher_pairs or (analysis == "auto" and (exp2 < 5).any())):
                _, p2 = st.fisher_exact(sub)
                how, c2 = "Fisher", float("nan")
            else:
                c2, p2, _, _ = st.chi2_contingency(sub, correction=False)
                c2, p2 = float(c2), float(p2)
                how = "卡方"
            rows.append({"组1": glevels[i], "组2": glevels[j],
                         "检验": how,
                         "卡方": None if not np.isfinite(c2) else round(float(c2), 3),
                         "P值": float(p2),
                         "期望<5": bool((exp2 < 5).any())})
        post_tbl = pd.DataFrame(rows)
        adj = adjust_pvalues(post_tbl["P值"].tolist(), posthoc_method)
        col = f"校正P({posthoc_method})"
        post_tbl["P值(原始)"] = post_tbl["P值"].map(lambda x: fmt_p(x))
        post_tbl[col] = [round(float(v), 4) for v in adj]
        post_tbl["事后结论"] = [
            "有差异" if (v == v and v < alpha) else "未发现差异" for v in adj]
        post_tbl = post_tbl[["组1", "组2", "检验", "卡方", "P值(原始)", col, "事后结论", "期望<5"]]
        post_tbl[col] = post_tbl[col].map(lambda v: fmt_p(v) + p_stars(v))
        res.add_table("posthoc", post_tbl)
        sig_pairs = [f"{rows[k]['组1']} vs {rows[k]['组2']}"
                     for k, a in enumerate(adj) if a == a and a < alpha]
        names = "、".join(sig_pairs) or "无"
        res.add_metric("n_posthoc_significant", len(sig_pairs))
        res.add_text(
            f"事后两两比较（{len(pairs)} 对，{posthoc_method} 调整）："
            f"校正后仍显著的是 {names}。"
            "整体卡方只说明\"构成比不全相同\"，具体哪两组不同必须看这张表；"
            "多个两两比较不做调整会明显抬高假阳性。"
        )

    if low_share > 0.2:
        res.warn("超过 20% 的格子期望频数<5，卡方近似不可靠：合并稀疏类别或用精确检验")
    if analysis == "fisher":
        res.warn("R×C 的 Fisher 精确检验（Freeman-Halton）需专门实现，当前给出的是卡方结果")
    _export_many(res, export, ["result", "expected", "posthoc", "group_rates"], "多个率构成比")
    res.save()
    return res


def _export_many(res: Result, export, keys: list[str], title: str) -> None:
    """把界面上"下载"涉及的几张表一起导出（Word 每表一个文件，Excel 同样）。"""
    exports = parse_exports(export)
    if not exports:
        return
    for k in keys:
        if k in res.tables:
            _maybe_export(res, exports, k, f"{title}：{k}")


def _maybe_export(res: Result, export, table_key: str, title: str) -> None:
    """导出 Excel/Word（零依赖写出器）。"""
    exports = parse_exports(export)
    if not exports or table_key not in res.tables:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    df = res.tables[table_key]
    files = []
    if "excel" in exports:
        files.append(str(write_xlsx_table(res.run.tables_dir / f"{table_key}.xlsx",
                                          df.astype(str).values.tolist(),
                                          sheet_name=table_key[:28])))
    if "word" in exports:
        files.append(str(write_docx_table(res.run.tables_dir / f"{table_key}.docx",
                                          [list(df.columns)] + df.astype(str).values.tolist(),
                                          title=title)))
    res.add_metric("files", list(res.metrics.get("files") or []) + files)
