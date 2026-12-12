"""信效度分析：量表类论文的必经环节（Zstats 有、kunai 原 medstat 缺）。

三个指标
--------
* **Cronbach's α**：内部一致性。≥0.8 良好，0.7–0.8 可接受；条目数少时 α 天然偏低，
  同时给"删除该条目后的 α"用于条目筛选。
* **ICC(2,1)**：两名（或多名）评价者的一致性，双向随机效应、绝对一致。
  ICC≥0.75 良好（Koo & Li 2016 推荐用 ICC 与 95%CI 报告，不用 P 值）。
* **KMO 与 Bartlett**：是否适合做因子分析。KMO≥0.7 尚可，≥0.8 良好。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p
from ..core.result import Result


def cronbach_alpha(items: pd.DataFrame) -> dict:
    """Cronbach's α 与逐条目诊断。``items`` 每列一个条目、每行一个受试者。"""
    data = items.apply(pd.to_numeric, errors="coerce").dropna()
    k = data.shape[1]
    if k < 2:
        raise ValueError("至少需要 2 个条目")
    if len(data) < 10:
        raise ValueError("有效样本过少（<10），α 不稳定")

    item_var = data.var(axis=0, ddof=1)
    total_var = data.sum(axis=1).var(ddof=1)
    alpha = k / (k - 1) * (1 - item_var.sum() / total_var) if total_var > 0 else float("nan")

    rows = []
    for c in data.columns:
        rest = data.drop(columns=[c])
        a_drop = (
            (k - 1) / (k - 2) * (1 - rest.var(axis=0, ddof=1).sum() / rest.sum(axis=1).var(ddof=1))
            if k > 2 and rest.sum(axis=1).var(ddof=1) > 0 else float("nan")
        )
        r_it = float(np.corrcoef(data[c], data.drop(columns=[c]).sum(axis=1))[0, 1])
        rows.append({
            "条目": c, "均值": round(float(data[c].mean()), 2),
            "SD": round(float(data[c].std(ddof=1)), 2),
            "条目-总分相关": round(r_it, 3),
            "删除后α": round(float(a_drop), 3) if a_drop == a_drop else None,
            "建议": "考虑删除" if (a_drop == a_drop and a_drop > alpha + 0.02 and r_it < 0.3) else "",
        })
    return {"alpha": float(alpha), "k": k, "n": len(data), "items": pd.DataFrame(rows)}


def icc21(matrix: pd.DataFrame) -> dict:
    """ICC(2,1)：双向随机效应、单个评价者、绝对一致性。

    ``matrix`` 行=受试者，列=评价者（≥2 列）。
    """
    data = matrix.apply(pd.to_numeric, errors="coerce").dropna()
    n, k = data.shape
    if k < 2 or n < 3:
        raise ValueError("ICC 需要 ≥2 名评价者、≥3 名受试者")

    grand = data.to_numpy().mean()
    row_means = data.mean(axis=1).to_numpy()
    col_means = data.mean(axis=0).to_numpy()

    ss_total = ((data.to_numpy() - grand) ** 2).sum()
    ss_rows = k * ((row_means - grand) ** 2).sum()
    ss_cols = n * ((col_means - grand) ** 2).sum()
    ss_err = ss_total - ss_rows - ss_cols

    msr = ss_rows / (n - 1)
    msc = ss_cols / (k - 1)
    mse = ss_err / ((n - 1) * (k - 1))

    denom = msr + (k - 1) * mse + k * (msc - mse) / n
    icc = (msr - mse) / denom if denom > 0 else float("nan")

    # 置信区间（F 分布法，Shrout & Fleiss）
    f_val = msr / mse if mse > 0 else float("inf")
    df1, df2 = n - 1, (n - 1) * (k - 1)
    f_low = f_val / st.f.ppf(0.975, df1, df2) if np.isfinite(f_val) else 1.0
    f_high = f_val * st.f.ppf(0.975, df2, df1) if np.isfinite(f_val) else 1.0
    lo = (f_low - 1) / (f_low + k - 1)
    hi = (f_high - 1) / (f_high + k - 1)

    return {"icc": float(icc), "ci_low": float(max(-1, lo)), "ci_high": float(min(1, hi)),
            "n": n, "k": k, "msr": float(msr), "mse": float(mse)}


def kmo_bartlett(df: pd.DataFrame) -> dict:
    """KMO 抽样充分性 + Bartlett 球形检验。"""
    data = df.apply(pd.to_numeric, errors="coerce").dropna()
    p = data.shape[1]
    if p < 3:
        raise ValueError("KMO 至少需要 3 个变量")
    corr = data.corr().to_numpy()
    inv = np.linalg.pinv(corr)
    # 偏相关平方和
    d = np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
    partial = -inv / d
    np.fill_diagonal(partial, 0)
    corr_off = corr.copy()
    np.fill_diagonal(corr_off, 0)
    num = (corr_off**2).sum()
    den = num + (partial**2).sum()
    kmo = float(num / den) if den > 0 else float("nan")

    n = len(data)
    chi2 = -(n - 1 - (2 * p + 5) / 6) * np.log(np.linalg.det(corr))
    dof = p * (p - 1) / 2
    pval = float(st.chi2.sf(chi2, dof))
    return {"kmo": kmo, "bartlett_chi2": float(chi2), "bartlett_df": int(dof),
            "bartlett_p": pval, "n": n, "n_vars": p}


def reliability(
    df: pd.DataFrame,
    items: list[str],
    run: RunContext | None = None,
    raters: list[str] | None = None,
    reverse: list[str] | None = None,
    scale_min: float | None = None,
    scale_max: float | None = None,
    n_factors: int | None = None,
    rotation: str = "oblimin",
    cfa_factors: int | None = None,
    cfa_structure: dict[str, list[str]] | None = None,
    plot: bool = True,
    export_code: bool = True,
) -> Result:
    """信效度分析（量表场景直达 :func:`kunai_std.stats.scale.scale_analysis`）。

    * 只给 ``items``：走完整量表分析（α、条目分析、相关热图、KMO、EFA、可选 CFA）
    * 另给 ``raters``：走"评价者一致性"路径（α + ICC(2,1) + KMO），用于两名医生打分的一致性

    参数（量表场景）
    ----------------
    ``reverse`` 反向计分条目；``scale_min/max`` Likert 计分范围；
    ``n_factors`` 因子数（None = 平行分析自动推荐）；``rotation`` oblimin/varimax；
    ``cfa_factors`` 潜变量数；``cfa_structure`` 理论结构 ``{"维度1": ["Q1","Q2"]}``。
    """
    if not raters:
        from .scale import scale_analysis

        return scale_analysis(
            df, items=items, run=run, reverse=reverse,
            scale_min=scale_min, scale_max=scale_max,
            n_factors=n_factors, rotation=rotation,
            cfa_factors=cfa_factors, cfa_structure=cfa_structure,
            plot=plot, export_code=export_code,
        )

    res = Result.create("信效度分析", run, n_items=len(items))

    alpha = cronbach_alpha(df[items])
    res.add_table("cronbach_items", alpha["items"])
    res.add_metric("cronbach_alpha", round(alpha["alpha"], 3))
    res.add_metric("n_items", alpha["k"])
    level = (
        "良好" if alpha["alpha"] >= 0.8 else "可接受" if alpha["alpha"] >= 0.7
        else "偏低（建议检查条目或增加条目数）"
    )
    res.add_text(f"Cronbach's α={alpha['alpha']:.3f}（{level}）。")

    if raters and len(raters) >= 2:
        icc = icc21(df[raters])
        res.add_metric("icc21", round(icc["icc"], 3))
        res.add_metric("icc_ci", f"{icc['ci_low']:.3f}–{icc['ci_high']:.3f}")
        grade = "良好" if icc["icc"] >= 0.75 else "中等" if icc["icc"] >= 0.5 else "较差"
        res.add_text(f"ICC(2,1)={icc['icc']:.3f}（95%CI {icc['ci_low']:.3f}–{icc['ci_high']:.3f}，{grade}）。")

    if len(items) >= 3:
        kb = kmo_bartlett(df[items])
        res.add_metric("kmo", round(kb["kmo"], 3))
        res.add_metric("bartlett_p", fmt_p(kb["bartlett_p"]))
        if kb["kmo"] < 0.6:
            res.warn(f"KMO={kb['kmo']:.2f} 偏低，不太适合做因子分析")
        res.add_text(
            f"KMO={kb['kmo']:.3f}；Bartlett χ²={kb['bartlett_chi2']:.1f}，"
            f"P={fmt_p(kb['bartlett_p'])}。"
        )
    res.save()
    return res
