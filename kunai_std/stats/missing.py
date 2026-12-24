"""缺失值与异常值：缺失模式、MICE 多重插补、异常值识别。

临床数据的两件脏活
------------------
1. **缺失**：直接删（complete-case）在缺失比例高或非随机缺失时会引入偏倚。
   规范做法是多重插补（MI）：链式方程（MICE）插补 m 份数据 → 分别建模 →
   按 Rubin 规则合并，把插补不确定性算进标准误。
2. **异常值**：检验报告里的"0.7""9999"往往是录入错误，也可能是真实的危重病例。
   先识别、再判断，不能无脑删除（删掉真实极端值会低估风险）。

实现说明
--------
* 缺失模式：按变量组合统计（VIM::aggr 的思路），配缺失矩阵图
* MICE：数值变量用 PMM（预测均值匹配）或正态回归，二分类用 Logistic；
  参数从后验抽样（而非取点估计），保证插补的不确定性被传播
* 异常值：箱线图 1.5×IQR、|z|>3、MAD 稳健 z>3.5、马氏距离（多变量）
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import require_columns
from .common import parse_exports
from .linear import design_matrix
from .logistic import logit_fit


# ---------------------------------------------------------------------------
# 缺失模式
# ---------------------------------------------------------------------------
def missing_summary(df: pd.DataFrame, cols: list[str] | None = None) -> pd.DataFrame:
    """逐变量缺失汇总。"""
    cols = cols or list(df.columns)
    rows = []
    for c in cols:
        s = df[c]
        rows.append({"变量": c, "类型": str(s.dtype), "缺失数": int(s.isna().sum()),
                     "缺失率": round(float(s.isna().mean()), 4),
                     "唯一值": int(s.nunique(dropna=True))})
    return pd.DataFrame(rows).sort_values("缺失率", ascending=False).reset_index(drop=True)


def missing_patterns(df: pd.DataFrame, cols: list[str] | None = None,
                     max_patterns: int = 12) -> pd.DataFrame:
    """缺失模式统计：哪些变量组合同时缺失、各多少例。"""
    cols = cols or list(df.columns)
    mat = df[cols].isna()
    key = mat.astype(int).astype(str).agg("".join, axis=1)
    cnt = key.value_counts()
    rows = []
    for pat, n in cnt.head(max_patterns).items():
        rows.append({"模式": pat, "例数": int(n), "占比": round(float(n / len(df)), 4),
                     "缺失变量": "、".join([c for c, b in zip(cols, pat, strict=False) if b == "1"]) or "无"})
    return pd.DataFrame(rows)


def missing_report(
    df: pd.DataFrame, cols: list[str] | None = None, run: RunContext | None = None,
    plot: bool = True, dpi: int = 300, fmt: str = "png", export=None,
) -> Result:
    """缺失数据报告：比例、模式、缺失与其它变量的关联（提示是否 MCAR）。"""
    cols = cols or list(df.columns)
    require_columns(df, cols, "缺失报告")
    summ = missing_summary(df, cols)
    pats = missing_patterns(df, cols)

    assoc = []
    for c in summ.loc[summ["缺失数"] > 0, "变量"]:
        miss = df[c].isna()
        for other in cols:
            if other == c or df[other].isna().all():
                continue
            obs = df.loc[~miss, other].dropna()
            mis = df.loc[miss, other].dropna()
            if len(obs) < 5 or len(mis) < 5:
                continue
            if pd.api.types.is_numeric_dtype(df[other]):
                p = float(st.mannwhitneyu(obs, mis).pvalue)
            else:
                tab = pd.crosstab(miss, df[other])
                if tab.shape[0] < 2 or tab.shape[1] < 2:
                    continue
                p = float(st.chi2_contingency(tab)[1])
            if p < 0.1:
                assoc.append({"缺失变量": c, "关联变量": other, "P值": fmt_p(p)})
    assoc_df = pd.DataFrame(assoc)

    res = Result.create("缺失数据报告", run, n=int(len(df)),
                        n_vars=len(cols), n_incomplete=int(df[cols].isna().any(axis=1).sum()))
    res.add_table("missing_summary", summ)
    res.add_table("missing_patterns", pats)
    if not assoc_df.empty:
        res.add_table("missing_association", assoc_df)
    overall = float(df[cols].isna().to_numpy().mean())
    res.add_metric("overall_missing_rate", round(overall, 4))
    res.add_metric("n_incomplete_rows", int(df[cols].isna().any(axis=1).sum()))
    if overall > 0.1:
        res.warn("总体缺失率>10%，不建议直接完整病例分析；请用多重插补并做敏感性分析")
    if not assoc_df.empty:
        res.warn("观察到缺失与已测量变量的关联（探索性筛查，P<0.1）。这可提示不符合 MCAR，"
                 "但不能区分 MAR 与 MNAR；多重检验及样本量也会影响结果。完整病例分析可能有偏倚，"
                 "需结合缺失机制假设、插补模型及敏感性分析判断。")

    if plot:
        plt = style()
        mat = df[cols].isna().astype(int).to_numpy()
        order = np.argsort(-mat.sum(axis=0))
        fig, ax = plt.subplots(figsize=(max(6, 0.42 * len(cols) + 2), 4.2))
        ax.imshow(mat[:, order].T, aspect="auto", cmap="Greys", interpolation="nearest")
        ax.set_yticks(range(len(cols)), [cols[i] for i in order], fontsize=9)
        ax.set_xlabel("病例（按原始顺序）")
        ax.set_title(f"缺失矩阵（黑=缺失；总体 {overall:.1%}）")
        key = "missing_matrix" if fmt == "png" else f"missing_matrix.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    res.add_text(
        f"共 {len(df)} 行 × {len(cols)} 列，总体缺失 {overall:.1%}；"
        f"{int(df[cols].isna().any(axis=1).sum())} 行至少缺 1 项。"
    )
    res.add_text("下一步：结合缺失机制假设选择分析方法。若采用多重插补，应让插补模型包含分析模型中的结局、"
                 "暴露和辅助变量，并检查插补模型与收敛；通过敏感性分析评估对 MAR 假设的依赖。")
    _export_missing(res, export)
    res.save()
    return res


def _export_missing(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("missing_summary", "表 各变量缺失情况"),
             ("missing_patterns", "表 缺失模式"),
             ("missing_association", "表 缺失与其它变量的关联检验")]
    files: list[str] = []
    for key, caption in plans:
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / f"{key}.docx",
                [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                title=caption)))
    if files:
        res.add_metric("files", files)


# ---------------------------------------------------------------------------
# 异常值
# ---------------------------------------------------------------------------
def _outlier_bounds(x: np.ndarray, method: str,
                    threshold: float | None) -> tuple[float, float]:
    """返回判定区间 (下限, 上限)。区间外的值判为异常。

    把阈值单独算出来，是为了在结果表里写清"到底以多少为界"——
    只报"箱线法识别 12 个异常"，读者无法复核。
    """
    x = np.asarray(x, float)
    if method == "boxplot":
        q1, q3 = np.nanpercentile(x, [25, 75])
        iqr = q3 - q1
        k = 1.5 if threshold is None else threshold
        return float(q1 - k * iqr), float(q3 + k * iqr)
    if method == "z":
        k = 3.0 if threshold is None else threshold
        mu = float(np.nanmean(x))
        sd = float(np.nanstd(x, ddof=1))
        sd = sd if sd > 0 else 1.0
        return mu - k * sd, mu + k * sd
    if method == "mad":
        k = 3.5 if threshold is None else threshold
        med = float(np.nanmedian(x))
        mad = float(np.nanmedian(np.abs(x - med)))
        scale = (mad if mad > 0 else 1e-9) / 0.6745
        return med - k * scale, med + k * scale
    raise ValueError("method 只能是 boxplot / z / mad（多变量请用 mahalanobis）")


def _outlier_mask(x: np.ndarray, method: str, threshold: float | None) -> np.ndarray:
    lo, hi = _outlier_bounds(x, method, threshold)
    x = np.asarray(x, float)
    return (x < lo) | (x > hi)


def detect_outliers(
    df: pd.DataFrame, cols: list[str], run: RunContext | None = None,
    method: str = "boxplot", threshold: float | None = None, plot: bool = True,
    dpi: int = 300, fmt: str = "png", export=None,
) -> Result:
    """单变量或多变量异常值识别（只识别，不删除）。

    多变量用 ``method="mahalanobis"``：马氏距离超过 χ²(p, 0.975) 视为异常点。
    """
    require_columns(df, cols, "异常值识别")
    num = df[cols].apply(pd.to_numeric, errors="coerce")
    if method == "mahalanobis":
        sub = num.dropna()
        if len(sub) < len(cols) + 5:
            raise ValueError(f"可用于马氏距离的完整行仅 {len(sub)} 行，至少需要 {len(cols) + 5} 行")
        mu = sub.mean().to_numpy()
        S = np.cov(sub.to_numpy(), rowvar=False)
        Sinv = np.linalg.pinv(np.atleast_2d(S))
        d2 = np.einsum("ij,jk,ik->i", sub.to_numpy() - mu, Sinv, sub.to_numpy() - mu)
        cut = float(st.chi2.ppf(0.975, len(cols)))
        flag = d2 > cut
        idx = np.asarray(sub.index)[flag]
        rows = pd.DataFrame({"行号": idx + 1, "马氏距离": np.round(d2[flag], 3)})
        summary = pd.DataFrame([{"变量组合": "、".join(cols), "参与计算行数": int(len(sub)),
                                 "异常例数": int(flag.sum()),
                                 "异常率": round(float(flag.mean()), 4),
                                 "判定阈值": round(cut, 2),
                                 "说明": f"χ²(0.975, df={len(cols)})"}])
    else:
        summary, rows = [], []
        for c in cols:
            v = num[c].to_numpy(float)
            lo, hi = _outlier_bounds(v, method, threshold)
            m = (v < lo) | (v > hi)
            n_ok = int(np.isfinite(v).sum())
            summary.append({
                "变量": c, "异常例数": int(np.nansum(m)),
                "异常率": round(float(np.nansum(m) / max(n_ok, 1)), 4),
                "判定下限": round(lo, 4), "判定上限": round(hi, 4),
                "异常值最小": round(float(np.nanmin(v[m])), 4) if m.any() else None,
                "异常值最大": round(float(np.nanmax(v[m])), 4) if m.any() else None,
            })
            for i in np.where(m)[0]:
                rows.append({"变量": c, "行号": int(i) + 1, "取值": float(v[i])})
        summary = pd.DataFrame(summary)
        rows = pd.DataFrame(rows)

    res = Result.create("异常值识别", run, n=int(len(df)), method=method,
                        threshold=threshold if threshold is not None else "默认")
    res.add_table("summary", summary)
    res.add_table("outliers", rows)
    res.add_metric("n_outlier_values", int(len(rows)))
    res.add_metric("n_outlier_rows", int(rows["行号"].nunique()) if len(rows) else 0)
    names = {"boxplot": "箱线图（1.5×IQR）", "z": "|z|>3", "mad": "稳健 z（MAD）",
             "mahalanobis": "马氏距离"}.get(method, method)
    res.add_text(
        f"用{names}识别出 {len(rows)} 个可疑值，涉及 {res.metrics['n_outlier_rows']} 行。"
        "先核对原始记录：录入错误应更正；真实极端值不应直接删除，可做敏感性分析、"
        "稳健回归，或用缩尾处理限制杠杆。"
    )
    if method == "z":
        res.warn("z 法的均值与标准差本身受极端值影响（遮蔽效应）：一个很大的离群值会"
                 "抬高标准差，让同批的其它异常点漏检。稳健做法看 MAD 法")
    if plot and method != "mahalanobis":
        plt = style()
        n = min(len(cols), 6)
        fig, axes = plt.subplots(1, n, figsize=(2.8 * n, 3.8), squeeze=False)
        for k, c in enumerate(cols[:n]):
            ax = axes[0, k]
            v = num[c].dropna()
            ax.boxplot(v, widths=0.5, flierprops={"marker": "o", "markersize": 3,
                                                  "markerfacecolor": "#eb2f96",
                                                  "markeredgecolor": "#eb2f96"})
            ax.set_title(c, fontsize=9)
            ax.set_xticks([])
            ax.grid(axis="y", ls=":", color="#ededed")
            ax.set_axisbelow(True)
        if len(cols) > n:
            res.add_text(f"图只画了前 {n} 个变量；完整结果见 summary 表。")
        fig.suptitle(f"异常值分布（{names}）", fontsize=10.5)
        fig.tight_layout()
        key = "outlier_boxplot" if fmt == "png" else f"outlier_boxplot.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    if plot and method == "mahalanobis" and len(rows):
        _plot_mahal(sub, d2, flag, cut, cols, dpi=dpi, fmt=fmt, res=res)

    _export_outliers(res, export)
    res.save()
    return res


def _plot_mahal(sub: pd.DataFrame, d2: np.ndarray, flag: np.ndarray, cut: float,
                cols: list[str], dpi: int, fmt: str, res: Result) -> None:
    """马氏距离诊断图：距离排序图 + 前两个变量的散点（异常点标红）。"""
    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.9))

    ax = axes[0]
    order = np.argsort(-d2)
    ax.plot(np.arange(1, len(d2) + 1), d2[order], color="#2f54eb", lw=1.2)
    ax.axhline(cut, color="#eb2f96", ls="--", lw=1.1,
               label=f"阈值 χ²={cut:.2f}")
    n_flag = int(flag.sum())
    if n_flag:
        ax.scatter(np.arange(1, n_flag + 1), d2[order][:n_flag], s=16, color="#eb2f96",
                   zorder=3, label=f"异常 {n_flag} 例")
    ax.set_xlabel("按马氏距离排序的个体")
    ax.set_ylabel("马氏距离 d²")
    ax.set_title("距离排序（拐点即异常）", fontsize=10)
    ax.legend(frameon=False, fontsize=8.5)
    ax.grid(ls=":", color="#ededed")
    ax.set_axisbelow(True)

    ax = axes[1]
    c1, c2 = cols[0], cols[1] if len(cols) > 1 else cols[0]
    ax.scatter(sub[c1][~flag], sub[c2][~flag], s=14, color="#8c8c8c", alpha=0.5,
               edgecolors="none", label="正常")
    if flag.any():
        ax.scatter(sub[c1][flag], sub[c2][flag], s=36, color="#eb2f96",
                   edgecolors="white", linewidths=0.5, label="异常")
    ax.set_xlabel(c1)
    ax.set_ylabel(c2)
    ax.set_title(f"{c1} vs {c2}（异常点已标出）", fontsize=10)
    ax.legend(frameon=False, fontsize=8.5)
    ax.grid(ls=":", color="#ededed")
    ax.set_axisbelow(True)
    fig.tight_layout()
    key = "outlier_mahalanobis" if fmt == "png" else f"outlier_mahalanobis.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export_outliers(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("summary", "表 异常值识别汇总（含判定区间）"),
             ("outliers", "表 逐条异常值清单")]
    files: list[str] = []
    for key, caption in plans:
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / f"{key}.docx",
                [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                title=caption)))
    if files:
        res.add_metric("files", files)


def winsorize_report(
    df: pd.DataFrame, cols: list[str], run: RunContext | None = None,
    limits=(0.01, 0.99), plot: bool = True, dpi: int = 300, fmt: str = "png",
    export=None,
) -> Result:
    """缩尾处理（Winsorize）：把超出分位点的值压到分位点，保留样本、限制杠杆。

    与"删除异常值"的区别：删掉真实的重症病例会低估风险、破坏代表性；
    缩尾只改变极端值的大小，样本量与分组结构都不动，代价是极端信息被压缩。
    """
    require_columns(df, cols, "缩尾处理")
    if isinstance(limits, str):
        parts = [float(x) for x in limits.replace("，", ",").split(",") if x.strip()]
        limits = tuple(parts)
    limits = tuple(float(x) for x in limits)
    if len(limits) != 2 or not (0 <= limits[0] < limits[1] <= 1):
        raise ValueError("limits 需为两个分位点且 0 ≤ 下限 < 上限 ≤ 1，如 0.01,0.99")

    out = df.copy()
    rows = []
    for c in cols:
        v = pd.to_numeric(df[c], errors="coerce")
        lo, hi = np.nanquantile(v, limits)
        clipped = v.clip(lo, hi)
        changed = (v != clipped) & v.notna()
        out[c] = clipped
        rows.append({
            "变量": c,
            "下限分位": f"{limits[0]:.0%}", "上限分位": f"{limits[1]:.0%}",
            "下限值": round(float(lo), 4), "上限值": round(float(hi), 4),
            "缩尾前最小": round(float(np.nanmin(v)), 4),
            "缩尾前最大": round(float(np.nanmax(v)), 4),
            "缩尾后最小": round(float(np.nanmin(clipped)), 4),
            "缩尾后最大": round(float(np.nanmax(clipped)), 4),
            "缩尾前均值": round(float(np.nanmean(v)), 4),
            "缩尾后均值": round(float(np.nanmean(clipped)), 4),
            "被改动例数": int(changed.sum()),
            "改动占比": round(float(changed.mean()), 4),
        })
    summary = pd.DataFrame(rows)

    res = Result.create("缩尾处理", run, n=int(len(df)), n_vars=len(cols),
                        limits=f"{limits[0]:g}–{limits[1]:g}")
    res.add_table("winsor_summary", summary)
    total = int(summary["被改动例数"].sum())
    res.add_metric("n_changed_values", total)
    res.add_metric("max_changed_ratio", float(summary["改动占比"].max()))
    res.add_text(
        f"按 {limits[0]:.1%}/{limits[1]:.1%} 分位缩尾，共改动 {total} 个值。"
        "缩尾保留了样本量与分组结构，只把极端值压到分位点；"
        "若这些极端值本身是真实的重症病例，缩尾会削弱其影响，正文需说明。"
    )
    if total == 0:
        res.warn("没有数值被改动：分位点之外没有观测值（或变量全为缺失）")
    if float(summary["改动占比"].max()) > 0.1:
        res.warn(f"有变量改动比例超过 10%（最大 {summary['改动占比'].max():.1%}），"
                 f"缩尾已不只是「处理极端值」，建议改为检查数据质量或使用稳健方法")

    # 缩尾后的数据落盘，后续可直接用这份数据继续建模
    data_path = res.run.dir / "winsorized.csv"
    try:
        out.to_csv(data_path, index=False, encoding="utf-8-sig")
        res.add_metric("winsorized_data", str(data_path))
    except Exception as exc:      # pragma: no cover
        res.warn(f"缩尾数据保存失败：{type(exc).__name__}")

    if plot:
        n = min(len(cols), 6)
        plt = style()
        fig, axes = plt.subplots(2, n, figsize=(2.9 * n, 5.2), squeeze=False)
        for k, c in enumerate(cols[:n]):
            v = pd.to_numeric(df[c], errors="coerce").dropna()
            w = out[c].dropna()
            for r, (vals, tag) in enumerate(((v, "缩尾前"), (w, "缩尾后"))):
                ax = axes[r, k]
                ax.boxplot(vals, widths=0.5,
                           flierprops={"marker": "o", "markersize": 2.5,
                                       "markerfacecolor": "#eb2f96",
                                       "markeredgecolor": "#eb2f96"})
                ax.set_title(f"{c}（{tag}）", fontsize=9)
                ax.set_xticks([])
                ax.grid(axis="y", ls=":", color="#ededed")
                ax.set_axisbelow(True)
        fig.suptitle(f"缩尾前后对比（{limits[0]:.0%}/{limits[1]:.0%}）", fontsize=10.5)
        fig.tight_layout()
        key = "winsor_boxplot" if fmt == "png" else f"winsor_boxplot.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    if export:
        exports = parse_exports(export)
        from ._docx_table import write_docx_table
        from ._xlsx_table import write_xlsx_table

        t = res.tables["winsor_summary"]
        files: list[str] = []
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / "winsor_summary.xlsx", t.astype(str).values.tolist(),
                sheet_name="winsor")))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / "winsor_summary.docx",
                [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                title="表 缩尾处理前后对比")))
        if res.metrics.get("winsorized_data"):
            files.append(res.metrics["winsorized_data"])
        if files:
            res.add_metric("files", files)

    res.save()
    return res


def winsorize(df: pd.DataFrame, cols: list[str], limits: tuple[float, float] = (0.01, 0.99)
              ) -> pd.DataFrame:
    """缩尾处理：把极端值压到指定分位点（保留样本、限制杠杆）。"""
    out = df.copy()
    for c in cols:
        lo, hi = np.nanquantile(pd.to_numeric(out[c], errors="coerce"), limits)
        out[c] = pd.to_numeric(out[c], errors="coerce").clip(lo, hi)
    return out


# ---------------------------------------------------------------------------
# MICE
# ---------------------------------------------------------------------------
def _draw_linear(y, X, rng):
    """线性回归参数后验抽样（用于正态插补）。"""
    n, p = X.shape
    xtx_inv = np.linalg.pinv(X.T @ X + 1e-8 * np.eye(p))
    beta = xtx_inv @ X.T @ y
    resid = y - X @ beta
    sigma2 = float(resid @ resid) / max(n - p, 1)
    L = np.linalg.cholesky(xtx_inv * sigma2 + 1e-12 * np.eye(p))
    beta_star = beta + L @ rng.normal(size=p)
    sigma_star = np.sqrt(sigma2 * max(n - p, 1) / max(rng.chisquare(max(n - p, 1)), 1e-6))
    return beta_star, sigma_star, beta, sigma2


def impute_mice(
    df: pd.DataFrame, cols: list[str], m: int = 5, max_iter: int = 10,
    method: str = "pmm", seed: int = 42, engine: str = "auto",
) -> dict:
    """链式方程多重插补（MICE）。

    返回 ``{"datasets": [DataFrame×m], "methods": {...}, "log": DataFrame}``。
    数值变量：``pmm``（预测均值匹配）或 ``norm``（正态回归）；
    二分类变量：Logistic 后验抽样；多分类变量：众数插补并提示。
    """
    from .r_backend import resolve_engine

    eng, detail = resolve_engine(engine, ("mice",))
    if eng == "r":
        from .r_backend import REngineError, r_mice

        try:
            out = r_mice(df[cols], cols, m=m, max_iter=max_iter, method=method, seed=seed)
        except (REngineError, RuntimeError) as exc:
            # R 跑到一半失败（最典型：包能 namespace 加载、但 library 时缺依赖）
            # 必须回退 Python 并把原因写进 detail。以前直接抛出去，或返回一张
            # 全 NaN 的 methods 表，两种都比"明确回退 + 记录原因"更糟。
            if engine.lower() == "r":
                raise
            eng, detail = "python", f"R 执行失败已回退 Python：{exc}"
        else:
            if out.get("methods") and not all(
                    isinstance(v, str) and v for v in out["methods"].values()):
                # R 返回了数据但方法表全空 —— 同样视为失败，回退，避免下游误读
                eng, detail = "python", "R 方法表为空已回退 Python"
            else:
                out["detail"] = detail
                return out

    rng = np.random.default_rng(seed)
    base = df[cols].copy()
    methods: dict[str, str] = {}
    # 非数值的二分类列（男/女、有/无）要先编码成 0/1 才能走 logistic 插补；
    # 早期只看 nunique==2 就判定为 logistic，接着 pd.to_numeric("男") 得到全 NaN，
    # logit_fit 直接 SVD 不收敛 —— 只要「性别」这一列有缺失，插补就整段崩掉
    encoders: dict[str, dict[int, str]] = {}
    for c in cols:
        s = base[c]
        n_lv = int(s.nunique(dropna=True))
        if pd.api.types.is_numeric_dtype(s) and n_lv > 2:
            methods[c] = method
        elif n_lv == 2:
            methods[c] = "logistic"
            if not pd.api.types.is_numeric_dtype(s):
                codes, uniques = pd.factorize(s)
                encoders[c] = {i: str(u) for i, u in enumerate(uniques)}
                base[c] = pd.Series(codes.astype(float), index=base.index).where(s.notna())
        else:
            methods[c] = "mode"

    orig = {c: base[c].isna().to_numpy() for c in cols}
    log_rows = []
    datasets = []
    for _imp in range(m):
        data = base.copy()
        # 初始化：从观测值随机抽（后续每轮都会覆盖原本缺失的位置）
        for c in cols:
            miss = orig[c]
            if miss.any():
                obs = data.loc[~miss, c]
                if pd.api.types.is_numeric_dtype(obs):
                    data.loc[miss, c] = rng.choice(obs.to_numpy(), miss.sum())
                else:
                    data.loc[miss, c] = obs.mode().iloc[0] if not obs.mode().empty else "缺失"
        for _it in range(max_iter):
            for c in cols:
                miss = orig[c]
                if not miss.any():
                    continue
                others = [x for x in cols if x != c]
                X, _, _ = design_matrix(data, others)
                obs = ~miss
                if methods[c] == "logistic":
                    yv = pd.to_numeric(data[c], errors="coerce").to_numpy(float)
                    fit = logit_fit(X[obs], yv[obs])
                    eta = X[miss] @ fit["beta"]
                    pr = 1 / (1 + np.exp(-eta))
                    data.loc[miss, c] = (rng.random(len(pr)) < pr).astype(int)
                elif methods[c] in {"pmm", "norm"}:
                    yv = pd.to_numeric(data[c], errors="coerce").to_numpy(float)
                    beta_s, sigma_s, beta_hat, _ = _draw_linear(yv[obs], X[obs], rng)
                    pred_m = X[miss] @ beta_s
                    if methods[c] == "pmm":
                        pred_o = X[obs] @ beta_hat
                        donors = yv[obs]
                        k = min(5, len(donors))
                        vals = []
                        for pv in pred_m:
                            # 只要最近的 k 个供体，argpartition 是 O(n)，
                            # argsort 是 O(n log n)——几千行 × 上千缺失值时差得很明显
                            near = np.argpartition(np.abs(pred_o - pv), k - 1)[:k]
                            vals.append(donors[near[rng.integers(0, k)]])
                        data.loc[miss, c] = vals
                    else:
                        data.loc[miss, c] = pred_m + rng.normal(0, sigma_s, len(pred_m))
                else:
                    obs_vals = data.loc[~miss, c]
                    data.loc[miss, c] = obs_vals.mode().iloc[0]
        # 编码过的二分类列还原成原始标签，否则下游模型里会变成数值 0/1
        for c, back in encoders.items():
            data[c] = data[c].astype(float).round().astype(int).map(back)
        datasets.append(data)

    return {"datasets": datasets, "methods": methods, "log": pd.DataFrame(log_rows),
            "engine": "python", "detail": detail}


def _rubin_pool(estimates: list[float], variances: list[float]) -> dict:
    """Rubin 规则合并多次插补的估计。"""
    Q = np.asarray(estimates, float)
    U = np.asarray(variances, float)
    mm = len(Q)
    Qbar, Ubar = float(Q.mean()), float(U.mean())
    B = float(Q.var(ddof=1)) if mm > 1 else 0.0
    T = Ubar + (1 + 1 / mm) * B
    se = float(np.sqrt(max(T, 1e-12)))
    if B > 0:
        df_ = (mm - 1) * (1 + Ubar / ((1 + 1 / mm) * B)) ** 2
    else:
        df_ = float("inf")
    t = Qbar / se
    p = float(2 * st.t.sf(abs(t), df_)) if np.isfinite(df_) else float(2 * st.norm.sf(abs(t)))
    crit = float(st.t.ppf(0.975, df_)) if np.isfinite(df_) else 1.96
    fmi = float((B + B / mm) / T) if T > 0 else 0.0
    return {"est": Qbar, "se": se, "lo": Qbar - crit * se, "hi": Qbar + crit * se,
            "p": p, "fmi": fmi, "df": df_}


def pool_estimates(
    datasets: list[pd.DataFrame], y: str, xs: list[str],
    family: str = "gaussian", categorical: list[str] | None = None,
) -> pd.DataFrame:
    """对 m 份插补数据分别建模，按 Rubin 规则合并系数。"""
    rows = []
    names_ref = None
    acc = None
    for data in datasets:
        X, names, _ = design_matrix(data, xs, categorical)
        names_ref = names
        if family == "binomial":
            yv = pd.to_numeric(data[y], errors="coerce").to_numpy(float)
            fit = logit_fit(X, yv)
            est, var = fit["beta"], fit["se"] ** 2
        else:
            yv = pd.to_numeric(data[y], errors="coerce").to_numpy(float)
            xtx_inv = np.linalg.pinv(X.T @ X)
            beta = xtx_inv @ X.T @ yv
            resid = yv - X @ beta
            s2 = float(resid @ resid) / max(len(yv) - X.shape[1], 1)
            est, var = beta, np.diag(xtx_inv) * s2
        acc = (est, var) if acc is None else (np.vstack([acc[0], est]), np.vstack([acc[1], var]))

    # 只有 1 份数据（完整病例对照）时 acc 是 1 维的，按 2 维处理才不会索引报错
    est_all, var_all = np.atleast_2d(acc[0]), np.atleast_2d(acc[1])
    for j, nm in enumerate(names_ref):
        pooled = _rubin_pool(list(est_all[:, j]), list(var_all[:, j]))
        rows.append({"变量": nm, "合并β": pooled["est"], "SE": pooled["se"],
                     "95%CI下限": pooled["lo"], "95%CI上限": pooled["hi"],
                     "P值": fmt_p(pooled["p"]), "FMI": round(pooled["fmi"], 3)})
    out = pd.DataFrame(rows)
    if family == "binomial":
        out["OR"] = np.exp(out["合并β"])
        out["OR 95%CI下限"] = np.exp(out["95%CI下限"])
        out["OR 95%CI上限"] = np.exp(out["95%CI上限"])
    return out.round(4)


def impute_and_pool(
    df: pd.DataFrame, y: str, xs: list[str], run: RunContext | None = None,
    m: int = 5, max_iter: int = 10, method: str = "pmm",
    family: str = "binomial", categorical: list[str] | None = None,
    seed: int = 42, engine: str = "auto", title: str | None = None,
    dpi: int = 300, fmt: str = "png", plot: bool = True, export=None,
) -> Result:
    """一步完成 MICE + 建模 + Rubin 合并，并与完整病例分析对照。

    为什么要并排给完整病例结果
    --------------------------
    只说"我们做了多重插补"不够。审稿人真正想知道的是：**插补前后结论变了多少**。
    把两种分析的系数、CI、P 并排放，才能说明缺失处理对结论的影响（或没有影响）。
    """
    cols = list(dict.fromkeys([y, *xs]))
    require_columns(df, cols, "多重插补")
    family = {"gaussian": "gaussian", "linear": "gaussian",
              "binomial": "binomial", "logistic": "binomial"}.get(
        str(family).lower(), str(family).lower())
    if family not in ("gaussian", "binomial"):
        raise ValueError("family 只能是 gaussian（连续结局）或 binomial（二分类结局）")
    n_missing = int(df[cols].isna().to_numpy().sum())
    out = impute_mice(df, cols, m=m, max_iter=max_iter, method=method, seed=seed,
                      engine=engine)
    pooled = pool_estimates(out["datasets"], y, xs, family=family, categorical=categorical)

    # 完整病例（同一模型、同一批变量，只是把有缺失的行整行删掉）
    cc_data = df[cols].dropna()
    cc_tab = None
    if len(cc_data) >= max(20, len(xs) + 5):
        cc_tab = pool_estimates([cc_data], y, xs, family=family, categorical=categorical)

    res = Result.create("多重插补与合并", run, n=int(len(df)), m=int(m),
                        max_iter=int(max_iter), method=method, family=family,
                        engine=out.get("engine", "python"),
                        n_complete_case=int(len(cc_data)))
    res.add_metric("engine", out.get("engine", "python"))
    if out.get("detail"):
        res.add_metric("engine_detail", out["detail"])
    if n_missing == 0:
        res.warn("数据在纳入变量上无缺失，插补未实际改变数据；该表等同于完整病例分析")
    res.add_metric("n_missing_cells", n_missing)
    res.add_metric("missing_rate", round(n_missing / max(len(df) * len(cols), 1), 4))
    res.add_metric("n_complete_case", int(len(cc_data)))
    res.add_table("pooled", pooled)
    res.add_table("imputation_method", pd.DataFrame(
        [{"变量": k, "方法": v} for k, v in out["methods"].items()]))
    res.add_table("missing", missing_summary(df, cols))
    res.add_metric("max_fmi", float(pooled["FMI"].max()))
    if (pooled["FMI"] > 0.5).any():
        res.warn("有变量 FMI>0.5，插补信息占比过高，结论需谨慎并做敏感性分析")

    comparison = None
    if cc_tab is not None:
        a = pooled.set_index("变量")
        b = cc_tab.set_index("变量")
        rows = []
        for nm in a.index:
            if nm == "(截距)":
                continue
            mi_b, cc_b = float(a.loc[nm, "合并β"]), float(b.loc[nm, "合并β"])
            delta = (mi_b - cc_b) / abs(cc_b) if abs(cc_b) > 1e-12 else float("nan")
            rows.append({
                "变量": nm,
                "MI β": round(mi_b, 4),
                "MI 95%CI": f"{a.loc[nm, '95%CI下限']:.3f}~{a.loc[nm, '95%CI上限']:.3f}",
                "MI P": a.loc[nm, "P值"],
                "完整病例 β": round(cc_b, 4),
                "完整病例 95%CI": f"{b.loc[nm, '95%CI下限']:.3f}~{b.loc[nm, '95%CI上限']:.3f}",
                "完整病例 P": b.loc[nm, "P值"],
                "相对变化": f"{delta:+.1%}" if delta == delta else "-",
            })
        comparison = pd.DataFrame(rows)
        res.add_table("comparison", comparison)
        # 比较分析结果差异，但不能仅凭 P 值跨过 0.05 推断哪种分析有偏。
        flip = [r["变量"] for r in rows
                if (float(str(r["MI P"]).replace("<", "").replace("*", "")) < 0.05)
                != (float(str(r["完整病例 P"]).replace("<", "").replace("*", "")) < 0.05)]
        big = [r["变量"] for r in rows if r["相对变化"] not in ("-",)
               and abs(float(r["相对变化"].rstrip("%"))) > 20]
        if flip:
            res.warn(f"MI 与完整病例分析的 P<0.05 判断不同：{flip}。显著性变化本身不能证明偏倚；"
                     f"请结合效应量、置信区间、缺失机制假设和插补模型诊断解释，并进行敏感性分析。")
        elif big:
            res.warn(f"系数相对变化超过 20% 的变量：{big}（显著性未变）")
        else:
            res.add_text("本次 MI 与完整病例分析的估计和显著性判断较接近；这不能验证缺失机制假设，"
                         "仍需结合插补模型诊断和研究背景评估。")

    res.add_text(
        f"生成 {m} 份插补数据（{max_iter} 轮迭代，{method.upper()} / logistic / 众数），"
        f"按 Rubin 规则合并。FMI 为插补信息缺失比例，越大说明该系数越依赖插补模型。"
    )
    res.add_text("报告方法学时应写明：插补软件/版本、m、迭代次数、插补模型纳入的变量、"
                 "是否含结局变量、以及是否做了完整病例的敏感性分析。")

    if plot and comparison is not None and len(comparison) >= 1:
        _plot_mi_vs_cc(comparison, family, title=title, dpi=dpi, fmt=fmt, res=res)

    _export_mi(res, export)
    res.save()
    return res


def _plot_mi_vs_cc(comp: pd.DataFrame, family: str, title, dpi: int, fmt: str,
                   res: Result) -> None:
    """多重插补 vs 完整病例：同一批变量的系数与 CI 并排。"""
    plt = style()
    fig, ax = plt.subplots(figsize=(7.2, max(2.6, 0.42 * len(comp) + 1.4)))
    names = comp["变量"].tolist()
    y = np.arange(len(names))[::-1]
    mi = comp["MI β"].to_numpy(float)
    cc = comp["完整病例 β"].to_numpy(float)

    def ci(col):
        out = []
        for v in comp[col]:
            lo, hi = str(v).replace("–", "~").split("~")
            out.append((float(lo), float(hi)))
        return np.asarray(out)

    mi_ci, cc_ci = ci("MI 95%CI"), ci("完整病例 95%CI")
    if family == "binomial":
        # 二分类结局给 OR 更好读：β 是 log 尺度，读者要自己 exp 才知道"大不大"
        mi, cc = np.exp(mi), np.exp(cc)
        mi_ci, cc_ci = np.exp(mi_ci), np.exp(cc_ci)
        ref = 1.0
    else:
        ref = 0.0
    for i in range(len(names)):
        ax.plot([cc_ci[i, 0], cc_ci[i, 1]], [y[i] + 0.12, y[i] + 0.12], color="#8c8c8c", lw=1.1)
        ax.scatter(cc[i], y[i] + 0.12, s=42, color="#8c8c8c", zorder=3)
        ax.plot([mi_ci[i, 0], mi_ci[i, 1]], [y[i] - 0.12, y[i] - 0.12], color="#2f54eb", lw=1.3)
        ax.scatter(mi[i], y[i] - 0.12, s=46, color="#2f54eb", zorder=3)
    ax.axvline(ref, color="black", ls=":", lw=0.9)
    if family == "binomial":
        ax.set_xscale("log")
        # 对数轴默认给 2×10⁰ 这种刻度，读者读不出"OR 是 1.5 还是 2"
        from matplotlib.ticker import (FixedLocator, FuncFormatter, NullFormatter,
                                       NullLocator)

        allv = np.r_[mi_ci.ravel(), cc_ci.ravel(), mi, cc]
        lo_x, hi_x = float(np.min(allv)), float(np.max(allv))
        cand = [0.2, 0.3, 0.5, 0.7, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 10.0]
        ticks = [t for t in cand if lo_x * 0.9 <= t <= hi_x * 1.1]
        if len(ticks) < 3:
            ticks = list(np.round(np.geomspace(max(lo_x * 0.9, 1e-3), hi_x * 1.1, 4), 2))
        ax.xaxis.set_major_locator(FixedLocator(ticks))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.xaxis.set_minor_locator(NullLocator())
    ax.set_yticks(y, names)
    ax.set_xlabel("β（95%CI）" if family == "gaussian" else "OR（95%CI，对数轴）")
    ax.set_title(title or "多重插补 vs 完整病例", fontsize=10.5)
    ax.grid(axis="x", ls=":", color="#ededed")
    ax.set_axisbelow(True)
    ax.scatter([], [], s=42, color="#8c8c8c", label="完整病例")
    ax.scatter([], [], s=46, color="#2f54eb", label=f"多重插补（m={res.metrics.get('m', '')}）")
    # 图例放坐标区下方：右侧那一行（性别=男）的 CI 一直拉到 1.0 附近，
    # 图例放右下正好压在上面
    ax.legend(frameon=False, fontsize=8.5, loc="upper center",
              bbox_to_anchor=(0.5, -0.24), ncol=2)
    ax.margins(x=0.12)
    fig.tight_layout()
    key = "mi_vs_cc" if fmt == "png" else f"mi_vs_cc.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export_mi(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("pooled", "表 多重插补后按 Rubin 规则合并的回归结果"),
             ("comparison", "表 多重插补与完整病例分析对照"),
             ("missing", "表 各变量缺失情况"),
             ("imputation_method", "表 各变量的插补方法")]
    files: list[str] = []
    for key, caption in plans:
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / f"{key}.docx",
                [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                title=caption)))
    if files:
        res.add_metric("files", files)
