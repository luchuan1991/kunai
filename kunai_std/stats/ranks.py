"""多样本秩和检验与多重比较（对应 Zstats「多样本秩和检验与多重比较」）。

界面上的三件事，对应到这里的三层
--------------------------------
1. **数据探索**（右侧第一个页签）：描述性统计、Shapiro-Wilk、Lilliefors、
   方差齐性检验、直方图。写论文时这几张表决定"到底该用参数法还是秩和法"，
   不能跳过直接看 P。
2. **H 检验结果**：Kruskal-Wallis 整体检验（H 统计量、df、P、ε²）。
3. **多重比较**：整体显著只说明"至少两组不同"，必须做事后两两比较才知道是哪两组。

事后两种口径（界面「多重比较方法」下拉）
--------------------------------------
* ``dunn``（默认）：Kruskal-Wallis 的标准事后法，用**全体秩**算，
  保留了整体检验的信息，检验效能较高。
* ``wilcoxon``：对每一对子组单独做 Mann-Whitney U（界面上写"wilcoxon秩和检验"），
  只用这两组的数据，更保守；**必须**做 P 调整，否则 4 组就有 6 次比较，
  假阳性率会从 5% 涨到约 26%。

为什么整体检验不显著还可能事后显著
----------------------------------
整体检验是"全局零假设"，事后是局部比较，两者不是一回事。本模块不阻止这种情形，
但会在结论里提示"整体不显著、个别两两比较显著，只能作探索性解释"。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import require_columns
from .common import adjust_pvalues, lilliefors_test

_ADJ_CN = {
    "none": "不调整",
    "bonferroni": "Bonferroni",
    "holm": "Holm",
    "fdr_bh": "BH（FDR）",
}


def _level_key(v: str):
    """让 "I/II/III"、"<60/≥60"、"10/9" 这类等级按临床顺序排。"""
    import re

    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}
    t = str(v).strip()
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    if m:
        return (0, float(m.group()))
    if t.upper() in roman:
        return (0, float(roman[t.upper()]))
    return (1, t)


def _levels(s: pd.Series) -> list[str]:
    s = s.astype("string")
    if isinstance(s.dtype, pd.CategoricalDtype) and s.cat.ordered:
        return [str(v) for v in s.cat.categories if v in set(s.dropna())]
    return sorted(s.dropna().unique().tolist(), key=_level_key)


def dunn_test(
    data: pd.DataFrame,
    y: str,
    group: str,
    p_adjust: str = "holm",
    digits: int = 3,
) -> pd.DataFrame:
    """Dunn 事后两两比较（基于全体秩，含并列校正）。

    参数
    ----
    ``p_adjust``：``none`` / ``bonferroni`` / ``holm``（默认）/ ``fdr_bh``。

    算法（Dunn 1964）
    ----------------
    记 N 为总样本量、R̄_k 为第 k 组平均秩、n_k 为组样本量，
    并列校正后的方差
    ``σ² = [N(N+1)/12 − Σ(t³−t)/(12(N−1))]``，
    则 ``z = (R̄_i − R̄_j) / sqrt(σ²(1/n_i + 1/n_j))``，双侧 P 由正态近似给出。
    BH 版本与 R ``dunn.test`` 一致。
    """
    levels = _levels(data[group])
    n = len(data)
    yv = data[y].to_numpy(dtype=float)
    ranks = st.rankdata(yv)
    _, counts = np.unique(yv, return_counts=True)
    tie = float(((counts**3 - counts)).sum())
    sigma2 = n * (n + 1) / 12.0 - tie / (12.0 * (n - 1)) if n > 1 else float("nan")
    g = data[group].astype("string").to_numpy()
    mean_rank = {lv: float(ranks[g == lv].mean()) for lv in levels}
    size = {lv: int((g == lv).sum()) for lv in levels}

    rows = []
    for i, a in enumerate(levels):
        for b in levels[i + 1:]:
            se = float(np.sqrt(sigma2 * (1 / size[a] + 1 / size[b]))) if sigma2 > 0 else float("nan")
            z = (mean_rank[a] - mean_rank[b]) / se if se and np.isfinite(se) else float("nan")
            p = float(2 * st.norm.sf(abs(z))) if np.isfinite(z) else float("nan")
            rows.append({"组1": a, "组2": b,
                         "平均秩差": round(mean_rank[a] - mean_rank[b], digits),
                         "Z": round(float(z), 3) if np.isfinite(z) else None,
                         "P值": p})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    adj = adjust_pvalues(out["P值"].tolist(), p_adjust)
    out[f"校正P({_ADJ_CN.get(p_adjust, p_adjust)})"] = [round(v, 4) for v in adj]
    out["P值"] = out["P值"].map(lambda v: fmt_p(v))
    out[f"校正P({_ADJ_CN.get(p_adjust, p_adjust)})"] = out[
        f"校正P({_ADJ_CN.get(p_adjust, p_adjust)})"].map(lambda v: fmt_p(v))
    return out


def wilcoxon_pairs(
    data: pd.DataFrame,
    y: str,
    group: str,
    p_adjust: str = "holm",
    digits: int = 3,
) -> pd.DataFrame:
    """两两 Mann-Whitney U（界面「多重比较方法 = wilcoxon 秩和检验」）。

    与 Dunn 的区别：每对只用这两组的数据重排秩，不借用其他组的信息，所以更保守。
    效应量给**秩二列相关** ``r = 2U/(n1·n2) − 1``（0.1/0.3/0.5 为小/中/大）。
    """
    levels = _levels(data[group])
    g = data[group].astype("string").to_numpy()
    yv = data[y].to_numpy(dtype=float)
    rows = []
    for i, a in enumerate(levels):
        for b in levels[i + 1:]:
            xa = yv[g == a]
            xb = yv[g == b]
            if xa.size < 2 or xb.size < 2:
                continue
            r = st.mannwhitneyu(xa, xb, alternative="two-sided")
            u = float(r.statistic)
            rrb = 2 * u / (xa.size * xb.size) - 1
            rows.append({"组1": a, "组2": b,
                         "中位数(组1)": round(float(np.median(xa)), digits),
                         "中位数(组2)": round(float(np.median(xb)), digits),
                         "U": round(u, 1),
                         "秩二列r": round(float(rrb), digits),
                         "P值": float(r.pvalue)})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    adj = adjust_pvalues(out["P值"].tolist(), p_adjust)
    out[f"校正P({_ADJ_CN.get(p_adjust, p_adjust)})"] = [round(v, 4) for v in adj]
    out["P值"] = out["P值"].map(lambda v: fmt_p(v))
    out[f"校正P({_ADJ_CN.get(p_adjust, p_adjust)})"] = out[
        f"校正P({_ADJ_CN.get(p_adjust, p_adjust)})"].map(lambda v: fmt_p(v))
    return out


def multi_rank_test(
    df: pd.DataFrame,
    vars: list[str] | str,
    group: str,
    posthoc_method: str = "dunn",
    p_adjust: str = "holm",
    digits: int = 3,
    alpha: float = 0.05,
    explore: bool = True,
    plots: bool = True,
    export: str | tuple[str, ...] | None = None,
    run: RunContext | None = None,
) -> Result:
    """多样本秩和检验（Kruskal-Wallis）+ 数据探索 + 多重比较。

    参数
    ----
    ``vars``
        待检验的连续变量，可多个（界面"变量可多选"）。逐个变量做整体 H 检验。
    ``group``
        分组变量，≥3 组才有"多重比较"。
    ``posthoc_method``
        ``dunn``（默认，全体秩）/ ``wilcoxon``（两两 Mann-Whitney）/ ``none``。
    ``p_adjust``
        事后 P 调整：``holm``（默认，界面默认）/ ``bonferroni`` / ``fdr_bh`` / ``none``。
        多变量场景下还会对"每个变量的整体 H 检验"额外做一次跨变量 FDR。
    ``explore``
        是否输出数据探索表（描述统计、Shapiro、Lilliefors、方差齐性）。
    ``plots``
        是否逐变量出分组直方图。

    输出
    ----
    ``explore_desc`` 分组描述、``normality`` 正态性、``variance`` 方差齐性、
    ``rank_desc`` 各组中位数与平均秩、``result`` 整体 H 检验、
    ``posthoc`` 事后两两比较（按变量分段）。
    """
    if isinstance(vars, str):
        vars = [vars]
    require_columns(df, [*vars, group], "多样本秩和检验")
    data = df[[*dict.fromkeys([*vars, group])]].copy()
    for v in vars:
        data[v] = pd.to_numeric(data[v], errors="coerce")
    data[group] = data[group].astype("string")
    data = data.dropna(subset=[group])
    levels = _levels(data[group])
    if len(levels) < 2:
        raise ValueError(f"{group} 至少需要 2 个水平")
    if posthoc_method not in {"dunn", "wilcoxon", "none"}:
        raise ValueError("posthoc_method 只能是 dunn / wilcoxon / none")
    if p_adjust not in _ADJ_CN:
        raise ValueError("p_adjust 只能是 none / bonferroni / holm / fdr_bh")

    res = Result.create("多样本秩和检验与多重比较", run, n=int(len(data)),
                        group=group, n_groups=len(levels), n_vars=len(vars),
                        posthoc=posthoc_method, p_adjust=p_adjust, alpha=alpha)

    desc_rows, norm_rows, var_rows, rank_rows, test_rows, posthoc_rows = [], [], [], [], [], []
    raw_p: list[float] = []

    for v in vars:
        x = data[v]
        groups = [x[data[group] == lv].dropna().to_numpy(dtype=float) for lv in levels]
        groups = [g_ for g_ in groups if g_.size >= 2]
        if len(groups) < 2:
            res.warn(f"{v}：有效组不足 2 个，跳过")
            continue

        # ---- 数据探索 ----
        if explore:
            for lv in levels:
                arr = x[data[group] == lv].dropna().to_numpy(dtype=float)
                if arr.size == 0:
                    continue
                desc_rows.append({
                    "变量": v, "组别": lv, "n": int(arr.size),
                    "mean±SD": f"{arr.mean():.{digits}f}±{arr.std(ddof=1):.{digits}f}",
                    "中位数(P25–P75)": (f"{np.median(arr):.{digits}f}"
                                        f"（{np.percentile(arr, 25):.{digits}f}–"
                                        f"{np.percentile(arr, 75):.{digits}f}）"),
                    "最小": round(float(arr.min()), digits),
                    "最大": round(float(arr.max()), digits),
                })
                sh_p = float(st.shapiro(arr).pvalue) if arr.size <= 5000 else float("nan")
                _, lf_p = lilliefors_test(arr, n_sim=300)
                judge = "近似正态" if (sh_p == sh_p and sh_p > 0.05) else "偏态"
                norm_rows.append({
                    "变量": v, "组别": lv, "n": int(arr.size),
                    "Shapiro P": fmt_p(sh_p), "Lilliefors P": fmt_p(lf_p),
                    "偏度": round(float(st.skew(arr)), 2), "判定": judge,
                })
            if len(groups) >= 2:
                lev = st.levene(*groups, center="median")
                var_rows.append({
                    "变量": v,
                    "Levene 统计量": round(float(lev.statistic), 3),
                    "P值": fmt_p(float(lev.pvalue)) + p_stars(float(lev.pvalue)),
                    "方差齐": "是" if lev.pvalue > 0.05 else "否",
                })

        # ---- 整体 H 检验 ----
        h = st.kruskal(*groups)
        n_all = sum(g_.size for g_ in groups)
        # 效应量 ε² = H(n+1)/(n²−1)：非负，0.01/0.06/0.14 为小/中/大
        eps2 = (float(h.statistic) * (n_all + 1) / (n_all**2 - 1)
                if n_all > 1 else float("nan"))
        medians = [float(np.median(g_)) for g_ in groups]
        allv = np.concatenate(groups)
        rank_all = st.rankdata(allv)
        idx = 0
        mean_rank = {}
        for lv, g_ in zip(levels, groups, strict=False):
            mean_rank[lv] = float(rank_all[idx:idx + g_.size].mean())
            idx += g_.size
        for lv, med, mr in zip(levels, medians, [mean_rank[lv] for lv in levels], strict=False):
            rank_rows.append({"变量": v, "组别": lv, "中位数": round(med, digits),
                              "平均秩": round(mr, 2)})
        p_raw = float(h.pvalue)
        raw_p.append(p_raw)
        test_rows.append({
            "变量": v, "检验": "Kruskal-Wallis",
            "H": round(float(h.statistic), 3), "df": len(groups) - 1,
            "P值": fmt_p(p_raw) + p_stars(p_raw),
            "效应量ε²": round(float(eps2), digits) if np.isfinite(eps2) else None,
            "组中位数": " / ".join(f"{m:.{digits}f}" for m in medians),
            "结论": "各组分布不同" if p_raw < alpha else "未发现差异",
        })

        # ---- 多重比较 ----
        if posthoc_method != "none" and len(groups) >= 3:
            sub = data.dropna(subset=[v])
            tbl = (dunn_test(sub, v, group, p_adjust=p_adjust, digits=digits)
                   if posthoc_method == "dunn"
                   else wilcoxon_pairs(sub, v, group, p_adjust=p_adjust, digits=digits))
            if not tbl.empty:
                tbl.insert(0, "变量", v)
                posthoc_rows.append(tbl)

        # ---- 直方图 ----
        if plots:
            _plot_hist(data, v, group, levels, res)

    if not test_rows:
        raise ValueError("没有可分析的变量")

    # 跨变量 FDR（多指标同时检验时，"哪个变量真的不同"要按多重比较校正）
    if len(test_rows) > 1:
        q = adjust_pvalues(raw_p, "fdr_bh")
        test_rows = [dict(r, **{"P值(FDR)": fmt_p(qi) + p_stars(qi)})
                     for r, qi in zip(test_rows, q, strict=False)]
        n_sig_q = sum(1 for v in q if v == v and v < alpha)
        res.add_metric("n_significant_fdr", int(n_sig_q))

    if explore:
        res.add_table("explore_desc", pd.DataFrame(desc_rows))
        res.add_table("normality", pd.DataFrame(norm_rows))
        res.add_table("variance", pd.DataFrame(var_rows))
    res.add_table("rank_desc", pd.DataFrame(rank_rows))
    res.add_table("result", pd.DataFrame(test_rows))
    res.add_metric("n_significant", int(sum(1 for v in raw_p if v < alpha)))

    if posthoc_rows:
        post = pd.concat(posthoc_rows, ignore_index=True)
        res.add_table("posthoc", post)
        sig = post[post["P值"].str.replace("*", "", regex=False)
                   .str.replace("<", "", regex=False)
                   .astype(float) < alpha] if "P值" in post else post.iloc[0:0]
        adj_col = f"校正P({_ADJ_CN[p_adjust]})"
        names = "、".join(f"{r['组1']} vs {r['组2']}" for _, r in sig.iterrows()) or "无"
        res.add_text(
            f"多重比较：{posthoc_method}（{_ADJ_CN[p_adjust]} 调整），"
            f"校正后显著的两两比较：{names}。"
            f"整体 H 检验显著只说明\"至少两组不同\"，具体是哪两组要看这一列 {adj_col}。"
        )
    elif posthoc_method != "none" and len(levels) >= 3:
        res.add_text("事后比较未能生成（各组有效样本不足）。")
    if any(v < alpha for v in raw_p) is False:
        res.add_text("所有变量整体 H 检验均不显著：此时事后两两比较只能作探索，不应据此下结论。")

    res.add_text(
        "Kruskal-Wallis 检验的零假设是\"各组分布位置相同\"；若各组**离散程度**差别很大，"
        "即使中位数相同也可能显著，因此必须结合上面的方差齐性与直方图一起看。"
    )
    _export(res, export)
    res.save()
    return res


def _plot_hist(data: pd.DataFrame, v: str, group: str, levels: list[str],
               res: Result) -> None:
    """分组直方图（界面「数据探索 → 直方图」）。"""
    from ..core.io import style

    plt = style()
    k = len(levels)
    fig, axes = plt.subplots(1, k, figsize=(3.2 * k, 3.0), sharey=True, squeeze=False)
    for ax, lv in zip(axes[0], levels, strict=False):
        arr = data.loc[data[group] == lv, v].dropna().to_numpy(dtype=float)
        if arr.size == 0:
            ax.set_visible(False)
            continue
        ax.hist(arr, bins=min(20, max(5, int(np.sqrt(arr.size)))), color="#8fb3ff",
                edgecolor="white")
        ax.set_title(f"{lv}（n={arr.size}）", fontsize=10)
        ax.set_xlabel(v, fontsize=9)
    axes[0][0].set_ylabel("频数", fontsize=9)
    fig.suptitle(f"{v} 分组直方图", fontsize=11)
    fig.tight_layout()
    res.add_figure(fig, f"hist_{v}")
    plt.close(fig)


def _export(res: Result, export) -> None:
    # 前端多选写成 "word,excel" 一个串；不拆就一个也匹配不上，静默不导出
    if isinstance(export, str):
        exports = tuple(x.strip().lower() for x in export.replace("，", ",").split(",") if x.strip())
    else:
        exports = tuple(export or ())
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in ("result", "posthoc", "explore_desc"):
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
                                              title=f"多样本秩和检验：{key}")))
    if files:
        res.add_metric("files", files)


def multi_rank_overview(df: pd.DataFrame, group: str, run: RunContext | None = None
                        ) -> Result:
    """只做数据探索（不检验）：给"该不该用秩和检验"提供依据。

    界面左侧是检验入口，右侧第一个页签就是这组表；单独拆出来是为了在
    确定检验方法前先看一眼正态性和方差齐性。
    """
    from .describe import describe_data

    require_columns(df, [group], "数据探索")
    nums = [c for c in df.columns if c != group and pd.api.types.is_numeric_dtype(df[c])]
    if not nums:
        raise ValueError("没有数值变量可探索")
    res = describe_data(df, vars=nums, by=group, plots=("hist",), run=run)
    return res
