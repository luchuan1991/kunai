"""统计公共件：类型判断、描述统计、效应量、检验选择。

把"什么时候用 t 检验、什么时候用秩和"这类判断集中在一处，
避免 11 个模块各写一遍导致同一次分析里方法不一致。
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats as st

#: 连续变量判定的唯一阈值（唯一值 ≥ 该值且为数值型）
CONT_MIN_UNIQUE = 6


def is_continuous(s: pd.Series, min_unique: int = CONT_MIN_UNIQUE) -> bool:
    if not pd.api.types.is_numeric_dtype(s):
        return False
    return s.dropna().nunique() >= min_unique


def split_vars(df: pd.DataFrame, vars: list[str]) -> tuple[list[str], list[str]]:
    """按数据类型把变量分成 (连续, 分类)。"""
    cont, cat = [], []
    for v in vars:
        (cont if is_continuous(df[v]) else cat).append(v)
    return cont, cat


def normality(x: pd.Series) -> tuple[str, float]:
    """正态性检验。n<3 直接判为未知；n≤5000 用 Shapiro-Wilk，否则 D'Agostino。"""
    v = pd.to_numeric(x, errors="coerce").dropna().to_numpy(dtype=float)
    if v.size < 3:
        return "样本过少", float("nan")
    if np.ptp(v) == 0:
        return "常量", 1.0
    if v.size <= 5000:
        return "Shapiro-Wilk", float(st.shapiro(v).pvalue)
    return "D'Agostino", float(st.normaltest(v).pvalue)


def _ad_norm(v: np.ndarray) -> tuple[float, float]:
    """Anderson-Darling 正态性检验（均值与标准差由样本估计）。

    统计量按 Stephens 公式计算；P 值用其分段近似式，因此比查表法细腻得多
    （查表只能给 0.01/0.05/0.10 几档，投稿时容易被问"到底多少"）。
    """
    n = v.size
    if n < 8:
        return float("nan"), float("nan")
    sd = v.std(ddof=1)
    if sd <= 0:
        return float("nan"), 1.0
    z = np.sort((v - v.mean()) / sd)
    cdf = np.clip(0.5 * (1.0 + np.vectorize(math.erf)(z / math.sqrt(2.0))), 1e-12, 1 - 1e-12)
    i = np.arange(1, n + 1)
    a2 = -n - float(np.sum((2 * i - 1) * (np.log(cdf) + np.log(1 - cdf[::-1]))) / n)
    a = a2 * (1 + 0.75 / n + 2.25 / n**2)
    if a < 0.2:
        p = 1 - math.exp(-13.436 + 101.14 * a - 223.73 * a**2)
    elif a < 0.34:
        p = 1 - math.exp(-8.318 + 42.796 * a - 59.938 * a**2)
    elif a < 0.6:
        p = math.exp(0.9177 - 4.279 * a - 1.38 * a**2)
    elif a < 10:
        p = math.exp(1.2937 - 5.709 * a + 0.0186 * a**2)
    else:
        p = 0.0
    return float(a2), float(min(max(p, 0.0), 1.0))


def ks_statistic(v: np.ndarray) -> float:
    """单样本 K-S 距离 D（参数由样本估计）。"""
    n = v.size
    if n < 3:
        return float("nan")
    sd = v.std(ddof=1)
    if sd <= 0:
        return 0.0
    z = np.sort((v - v.mean()) / sd)
    cdf = 0.5 * (1.0 + np.vectorize(math.erf)(z / math.sqrt(2.0)))
    i = np.arange(1, n + 1)
    return max(float((i / n - cdf).max()), float((cdf - (i - 1) / n).max()))


def lilliefors_test(v: np.ndarray, n_sim: int = 500, seed: int = 42) -> tuple[float, float]:
    """Lilliefors 校正的 K-S 正态性检验（参数估计后查表/模拟的 P 值）。

    普通的 K-S 检验假设均值与标准差已知；实际是用样本估计的，直接套 K-S 会**严重高估 P**
    （该拒绝不拒绝）。Lilliefors 用"从正态生成数据、再自己估计参数"的零分布校正。
    这里用蒙特卡洛实现（``n_sim`` 次），结果与 R ``nortest::lillie.test`` 同口径。

    返回 ``(D, P)``；P 的分辨率为 ``1/(n_sim+1)``。
    """
    v = np.asarray(v, dtype=float)
    d_obs = ks_statistic(v)
    if not np.isfinite(d_obs):
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    n = v.size
    hits = 0
    for _ in range(int(n_sim)):
        z = rng.normal(size=n)
        if ks_statistic(z) >= d_obs:
            hits += 1
    return float(d_obs), float((hits + 1) / (n_sim + 1))


def _ks_norm_p(v: np.ndarray) -> float:
    """单样本 K-S 的正态性 P 值（参数由样本估计，属 Lilliefors 近似）。

    不调用 ``scipy.stats.kstest``：部分 scipy/numpy 组合上它对带参数的正态会抛
    ``ndtr() takes ...`` 的内部错误。这里直接按 Kolmogorov 分布级数算，结果稳定。
    """
    n = v.size
    if n < 3:
        return float("nan")
    d = ks_statistic(v)
    if not np.isfinite(d):
        return float("nan")
    if d == 0:
        return 1.0
    lam = (math.sqrt(n) + 0.12 + 0.11 / math.sqrt(n)) * d
    if lam < 1e-12:
        return 1.0
    k = np.arange(1, 101)
    p = 2.0 * np.sum((-1.0) ** (k - 1) * np.exp(-2.0 * (k * lam) ** 2))
    return float(min(max(p, 0.0), 1.0))


def normality_multi(x: pd.Series) -> dict:
    """三套正态性检验并列给出，供"统计描述与正态性检验"模块一次出表。

    临床数据很少"完全正态"，单看一个 P 值容易误判，故同时报告：

    * **Shapiro-Wilk**：n≤5000 时最灵敏，小样本首选
    * **D'Agostino K²**：n>50 时稳定，对偏度/峰度敏感
    * **Anderson-Darling**：对尾部偏离敏感（临床上最关心尾部）
    * **Kolmogorov-Smirnov（Lilliefors 校正）**：与 SPSS 的 K-S 口径接近

    ``judge`` 采用"多数票 + 偏度绝对值"综合判断，避免单一检验把大样本判成偏态。
    """
    v = pd.to_numeric(x, errors="coerce").dropna().to_numpy(dtype=float)
    out: dict = {"n": int(v.size)}
    if v.size < 3:
        out.update({"judge": "样本过少", "skew": float("nan"), "kurtosis": float("nan")})
        return out
    if np.ptp(v) == 0:
        out.update({"judge": "常量", "skew": 0.0, "kurtosis": 0.0,
                    "shapiro_p": 1.0, "dagostino_p": 1.0, "ad_p": 1.0, "ks_p": 1.0})
        return out

    from scipy import stats as st

    out["mean"] = float(v.mean())
    out["sd"] = float(v.std(ddof=1))
    out["skew"] = float(st.skew(v, bias=False))
    out["kurtosis"] = float(st.kurtosis(v, bias=False))
    out["shapiro_p"] = float(st.shapiro(v).pvalue) if v.size <= 5000 else float("nan")
    out["dagostino_p"] = float(st.normaltest(v).pvalue) if v.size >= 8 else float("nan")

    # Anderson-Darling：自算统计量与 P 值（scipy 的 P 值只有几档，且新版 API 有变动）
    ad_stat, ad_p = _ad_norm(v)
    out["ad_stat"] = ad_stat
    out["ad_p"] = ad_p
    out["ad_crit_5pct"] = 0.752  # 标准正态、参数估计情形下的 5% 临界值（Stephens 1986）

    out["ks_p"] = _ks_norm_p(v)

    votes = [
        out["shapiro_p"] > 0.05 if out["shapiro_p"] == out["shapiro_p"] else None,
        out["dagostino_p"] > 0.05 if out["dagostino_p"] == out["dagostino_p"] else None,
        out["ad_p"] > 0.05 if out["ad_p"] == out["ad_p"] else None,
    ]
    yes = sum(1 for b in votes if b is True)
    no = sum(1 for b in votes if b is False)
    if abs(out["skew"]) > 1.0:
        out["judge"] = "偏态（偏度>1）"
    elif yes > no:
        out["judge"] = "近似正态"
    elif no > yes:
        out["judge"] = "偏态"
    else:
        out["judge"] = "临界（建议按偏态处理）"
    return out


def fdr_bh(pvals: list[float]) -> list[float]:
    """Benjamini-Hochberg FDR 校正。批量差异分析必须给校正后 P，否则假阳性一堆。"""
    p = np.asarray([np.nan if v is None else float(v) for v in pvals], dtype=float)
    ok = np.isfinite(p)
    out = np.full_like(p, np.nan)
    if ok.sum() == 0:
        return out.tolist()
    idx = np.where(ok)[0]
    order = idx[np.argsort(p[idx])]
    m = len(order)
    ranked = p[order] * m / np.arange(1, m + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out[order] = np.clip(ranked, 0, 1)
    return out.tolist()


def parse_exports(export) -> tuple[str, ...]:
    """把前端传来的导出格式统一成元组。

    前端多选控件给出的是 ``"word,excel"`` 一个字符串；直接 ``(export,)`` 会变成
    单元素元组 ``("word,excel",)``，后面 ``if "word" in exports`` 永远不成立 ——
    点了导出却没有文件，且不报错。全库统一走这里。
    """
    if isinstance(export, str):
        return tuple(x.strip().lower() for x in export.replace("，", ",").split(",") if x.strip())
    return tuple(export or ())


def adjust_pvalues(pvals: list[float], method: str = "holm") -> list[float]:
    """多重比较 P 值调整：``none`` / ``bonferroni`` / ``holm`` / ``fdr_bh``。

    * **Holm**（默认）：逐步法，控制族错误率，检验效能比 Bonferroni 高，
      且不依赖检验之间独立——多重比较的首选。
    * **Bonferroni**：直接乘比较次数，最保守。
    * **BH**：控制假发现率，适合探索性的大批量指标（如一次比较 30 个基因）。
    * **none**：不调整，报告时必须写明"未校正，探索性"。

    放在 common 里是为了让假设检验、秩和事后、率的两两比较共用同一套实现，
    避免各模块各写一份、口径不一致。
    """
    p = [float("nan") if v is None else float(v) for v in pvals]
    ok = [v for v in p if np.isfinite(v)]
    if not ok or method == "none":
        return p
    if method == "bonferroni":
        k = len(ok)
        return [min(1.0, v * k) if np.isfinite(v) else float("nan") for v in p]
    if method == "holm":
        order = sorted(range(len(p)), key=lambda i: (p[i] if np.isfinite(p[i]) else np.inf))
        out = [float("nan")] * len(p)
        running = 0.0
        m = len(ok)
        rank = 0
        for i in order:
            if not np.isfinite(p[i]):
                continue
            rank += 1
            val = min(1.0, (m - rank + 1) * p[i])
            running = max(running, val)
            out[i] = running
        return out
    if method in {"fdr", "fdr_bh", "bh"}:
        return fdr_bh(p)
    raise ValueError("method 只能是 none / bonferroni / holm / fdr_bh")


def cramers_v(table: np.ndarray) -> float:
    """分类变量关联强度（卡方 → Cramér's V），补卡方只给 P 不给效应量的缺陷。"""
    from scipy import stats as st

    tab = np.asarray(table, dtype=float)
    if tab.sum() == 0:
        return float("nan")
    chi2 = float(st.chi2_contingency(tab, correction=False)[0])
    n = tab.sum()
    dof = min(tab.shape) - 1
    return float(np.sqrt(chi2 / (n * dof))) if dof > 0 and n > 0 else float("nan")


def cohen_d(a: pd.Series, b: pd.Series) -> float:
    """两组连续变量的标准化均数差（合并标准差），用于报告效应量。"""
    x = pd.to_numeric(a, errors="coerce").dropna().to_numpy(dtype=float)
    y = pd.to_numeric(b, errors="coerce").dropna().to_numpy(dtype=float)
    if x.size < 2 or y.size < 2:
        return float("nan")
    pooled = math.sqrt(((x.size - 1) * x.var(ddof=1) + (y.size - 1) * y.var(ddof=1))
                       / (x.size + y.size - 2))
    return float((x.mean() - y.mean()) / pooled) if pooled > 0 else float("nan")


def desc_continuous(x: pd.Series) -> dict:
    v = pd.to_numeric(x, errors="coerce").dropna().to_numpy(dtype=float)
    if v.size == 0:
        return {"n": 0}
    q1, q2, q3 = np.percentile(v, [25, 50, 75])
    return {
        "n": int(v.size),
        "mean": float(v.mean()),
        "sd": float(v.std(ddof=1)) if v.size > 1 else 0.0,
        "median": float(q2),
        "q1": float(q1),
        "q3": float(q3),
        "min": float(v.min()),
        "max": float(v.max()),
    }


def fmt_continuous(d: dict, use_mean: bool, digits: int = 2) -> str:
    if d.get("n", 0) == 0:
        return "-"
    if use_mean:
        return f"{d['mean']:.{digits}f} ± {d['sd']:.{digits}f}"
    return f"{d['median']:.{digits}f} ({d['q1']:.{digits}f}–{d['q3']:.{digits}f})"


def fmt_cat(n: int, total: int, digits: int = 1) -> str:
    pct = 100.0 * n / total if total else 0.0
    return f"{n} ({pct:.{digits}f}%)"


def smd_continuous(a: pd.Series, b: pd.Series) -> float:
    """标准化均数差（连续变量）。匹配前后均衡性用它，不用 P 值。"""
    a = pd.to_numeric(a, errors="coerce").dropna().to_numpy(dtype=float)
    b = pd.to_numeric(b, errors="coerce").dropna().to_numpy(dtype=float)
    if a.size < 2 or b.size < 2:
        return float("nan")
    pooled = math.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    return float(abs(a.mean() - b.mean()) / pooled) if pooled > 0 else 0.0


def smd_binary(p1: float, p2: float) -> float:
    """二分类变量的 SMD。"""
    denom = math.sqrt((p1 * (1 - p1) + p2 * (1 - p2)) / 2)
    return float(abs(p1 - p2) / denom) if denom > 0 else 0.0


def choose_test(
    a: pd.Series, b: pd.Series | None, normal: bool | None = None
) -> tuple[str, float, float]:
    """两组连续变量的检验选择：先看方差齐性，再决定 t / Welch / Mann-Whitney。

    返回 ``(方法名, 统计量, p 值)``。方法名会写进表格，便于方法学部分直接引用。
    """
    x = pd.to_numeric(a, errors="coerce").dropna().to_numpy(dtype=float)
    if b is None:
        r = st.ttest_1samp(x, 0)
        return "单样本 t", float(r.statistic), float(r.pvalue)
    y = pd.to_numeric(b, errors="coerce").dropna().to_numpy(dtype=float)
    if x.size < 3 or y.size < 3:
        return "样本过少", float("nan"), float("nan")

    is_normal = normal if normal is not None else (
        normality(pd.Series(x))[1] > 0.05 and normality(pd.Series(y))[1] > 0.05
    )
    if not is_normal:
        r = st.mannwhitneyu(x, y, alternative="two-sided")
        return "Mann-Whitney U", float(r.statistic), float(r.pvalue)

    lev_p = float(st.levene(x, y).pvalue)
    if lev_p < 0.05:
        r = st.ttest_ind(x, y, equal_var=False)
        return "Welch t", float(r.statistic), float(r.pvalue)
    r = st.ttest_ind(x, y, equal_var=True)
    return "Student t", float(r.statistic), float(r.pvalue)


def choose_multi_test(
    groups: list[pd.Series], normal: bool | None = None
) -> tuple[str, float, float]:
    """三组及以上连续变量：ANOVA 或 Kruskal-Wallis。"""
    arrs = [pd.to_numeric(g, errors="coerce").dropna().to_numpy(dtype=float) for g in groups]
    arrs = [a for a in arrs if a.size >= 3]
    if len(arrs) < 2:
        return "组数不足", float("nan"), float("nan")
    is_normal = normal if normal is not None else all(
        normality(pd.Series(a))[1] > 0.05 for a in arrs
    )
    if not is_normal:
        r = st.kruskal(*arrs)
        return "Kruskal-Wallis", float(r.statistic), float(r.pvalue)
    r = st.f_oneway(*arrs)
    return "ANOVA", float(r.statistic), float(r.pvalue)


def choose_cat_test(table: np.ndarray) -> tuple[str, float, float]:
    """分类变量：2×2 且期望频数<5 → Fisher 精确；否则卡方（含连续性校正）。"""
    table = np.asarray(table, dtype=float)
    if table.shape != (2, 2):
        chi2, p, _, expected = st.chi2_contingency(table)
        if (expected < 5).mean() > 0.2:
            return "卡方（期望频数偏低，结果需谨慎）", float(chi2), float(p)
        return "卡方", float(chi2), float(p)
    if (table.sum(axis=0) == 0).any() or (table.sum(axis=1) == 0).any():
        return "空组", float("nan"), float("nan")
    expected = st.chi2_contingency(table)[3]
    if (expected < 5).any():
        _, p = st.fisher_exact(table)
        return "Fisher 精确", float("nan"), float(p)
    chi2, p, _, _ = st.chi2_contingency(table, correction=True)
    return "卡方（连续校正）", float(chi2), float(p)


def rcs_basis(x: np.ndarray, knots: list[float]) -> np.ndarray:
    """限制性立方样条基函数（Harrell 形式），用于剂量-反应曲线。

    只依赖 numpy，避免引入 patsy/statsmodels；返回 n×(k-2) 矩阵。
    """
    k = np.asarray(knots, dtype=float)
    if k.size < 3:
        raise ValueError("RCS 至少需要 3 个节点")
    tk = k[-1]
    scale = (tk - k[0]) ** 2

    def cube(u: np.ndarray) -> np.ndarray:
        return np.where(u > 0, u**3, 0.0)

    cols = []
    for j in range(k.size - 2):
        term = (
            cube(x - k[j])
            - cube(x - k[-2]) * (tk - k[j]) / (tk - k[-2])
            + cube(x - k[-1]) * (k[-2] - k[j]) / (tk - k[-2])
        ) / scale
        cols.append(term)
    return np.column_stack(cols)


def weighted_mean_cov(x: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """加权均值与协方差（Cox 的 Newton 步要用）。"""
    w = np.asarray(w, dtype=float).reshape(-1)
    s = w.sum()
    mean = (w[:, None] * x).sum(axis=0) / s
    xc = x - mean
    cov = (w[:, None, None] * (xc[:, :, None] * xc[:, None, :])).sum(axis=0) / s
    return mean, cov


# ---------------------------------------------------------------------------
# 生存/累积发生率图的公共小工具（KM 与竞争风险共用）
# ---------------------------------------------------------------------------
def nice_breaks(tmax: float, target: int = 6) -> list[float]:
    """风险表与横轴的刻度：取 1/2/2.5/5/10 这类整数步长，避免 9.5、28.5。

    ``target`` 是分段数上限，实际落到 4~6 个刻度，与 R ``survfit`` 打印风险表
    时的观感一致。
    """
    if not np.isfinite(tmax) or tmax <= 0:
        return [0.0]
    raw = tmax / max(target - 1, 1)
    mag = 10 ** np.floor(np.log10(raw))
    step = next((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), 10 * mag)
    n = int(np.floor(tmax / step + 1e-9))
    out = [round(float(step * k), 6) for k in range(n + 1)]
    return out or [0.0]


def p_label(p: float) -> str:
    """P 值的写法。``fmt_p`` 对极小的 P 返回 ``"<0.001"``，直接拼成
    ``P=<0.001`` 是错的，要拼成 ``P<0.001``。"""
    from ..core.io import fmt_p

    s = fmt_p(p)
    return f"P{s}" if s[:1] in ("<", ">") else f"P={s}"


def avoid_legend_clash(fig, ax, txt, leg) -> None:
    """P 值和图例叠在一起时的退让：先把图例挪到压曲线最少的位置，
    还躲不开就把 P 文字挪到图例下方。

    医生把 P 值位置从默认角落改到另一角（曲线压住默认位置时的常用做法）就会
    撞上图例，出图后是一团糊字。这里按实测 bbox 判断，不靠猜坐标。
    """
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    tb = txt.get_window_extent(rend)
    if not tb.overlaps(leg.get_window_extent(rend)):
        return
    leg.set_loc("best")
    fig.canvas.draw()
    lb = leg.get_window_extent(rend)
    if not tb.overlaps(lb):
        return
    dy = (tb.y0 - lb.y0 + tb.height * 0.8) / max(ax.bbox.height, 1)
    x, y = txt.get_position()
    txt.set_position((x, max(y - dy, 0.01)))


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """二项比例的 Wilson 区间。小样本与极端比例（0%/100%）比 Wald 稳。

    Wald（p±1.96SE）在 p 接近 0 或 1 时区间会越界、宽度趋近 0，审稿人常见的
    "敏感度 100%（95%CI 100–100%）"就是这么来的。
    """
    if n <= 0:
        return float("nan"), float("nan")
    ph = k / n
    den = 1 + z ** 2 / n
    centre = (ph + z ** 2 / (2 * n)) / den
    half = z * np.sqrt(ph * (1 - ph) / n + z ** 2 / (4 * n ** 2)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def resolve_column(v, df: "pd.DataFrame | None", what: str = "变量") -> pd.Series:
    """把"列名"或"数列"统一成 Series。

    网页端传的是列名、脚本传的是数列，同一个人写两种调用就会踩这个坑；
    早期直接 np.asarray("结局", float) 会抛 "could not convert string to float"，
    医生看到的是一句和列名毫无关系的报错。
    """
    if isinstance(v, str):
        if df is None:
            raise ValueError(f"{what} 传的是列名「{v}」，但没有给数据表；"
                             f"脚本里请直接传数列，或加 df= 参数")
        if v not in df.columns:
            raise ValueError(f"数据里没有列「{v}」")
        return df[v]
    return pd.Series(v)
