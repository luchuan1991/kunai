"""相关性分析：矩阵、显著性、热图。

临床场景里"相关性"几乎总是三件事之一：
1. 两个连续变量有没有关系（Pearson/Spearman + r 与 P）
2. 一组变量之间的共线性（给建模前的特征筛选提供依据）
3. 一张能放进论文的热图（带 r 值标注、下三角）
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result


def corr_matrix(
    df: pd.DataFrame,
    cols: list[str] | None = None,
    method: str = "pearson",
    run: RunContext | None = None,
    heatmap: bool = True,
    mask_upper: bool = True,
) -> Result:
    """相关矩阵 + P 值矩阵（可选热图）。

    参数
    ----
    method
        ``pearson``（正态、线性）或 ``spearman``（偏态、单调）。默认 pearson。
    mask_upper
        热图只画下三角（期刊常见做法，避免重复信息）。
    """
    if method not in {"pearson", "spearman", "kendall"}:
        raise ValueError("method 只能是 pearson / spearman / kendall")
    cols = cols or [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cols = [c for c in cols if df[c].notna().sum() >= 3]
    if len(cols) < 2:
        raise ValueError("至少需要 2 个数值列")

    data = df[cols].apply(pd.to_numeric, errors="coerce")
    r = data.corr(method=method)
    n = data.notna().sum().min()

    # P 值矩阵：逐对计算（列数一般 <50，可接受）
    pmat = pd.DataFrame(np.nan, index=cols, columns=cols)
    for i, a in enumerate(cols):
        for b in cols[i:]:
            pair = data[[a, b]].dropna()
            if len(pair) < 3 or a == b:
                continue
            if method == "pearson":
                p = st.pearsonr(pair[a], pair[b]).pvalue
            elif method == "spearman":
                p = st.spearmanr(pair[a], pair[b]).pvalue
            else:
                p = st.kendalltau(pair[a], pair[b]).pvalue
            pmat.loc[a, b] = pmat.loc[b, a] = float(p)

    res = Result.create(f"相关性分析（{method}）", run, method=method, n_vars=len(cols))
    res.add_table("corr_r", r.round(3).reset_index().rename(columns={"index": "变量"}))
    res.add_table("corr_p", pmat.round(4).reset_index().rename(columns={"index": "变量"}))

    strong = [
        (a, b, float(r.loc[a, b]))
        for i, a in enumerate(cols) for b in cols[i + 1:]
        if abs(r.loc[a, b]) >= 0.5
    ]
    res.add_metric("n_pairs", len(cols) * (len(cols) - 1) // 2)
    res.add_metric("n_strong", len(strong))
    res.add_metric("min_n", int(n))
    if strong:
        res.add_text("|r|≥0.5 的变量对：" + "；".join(f"{a}-{b}={v:.2f}" for a, b, v in strong[:8]))

    if heatmap and len(cols) <= 30:
        plt = style()
        fig, ax = plt.subplots(figsize=(max(5, 0.55 * len(cols) + 2),) * 2)
        mat = r.to_numpy(dtype=float)
        if mask_upper:
            mat = np.tril(mat)
        im = ax.imshow(mat, vmin=-1, vmax=1, cmap="RdBu_r")
        ax.set_xticks(range(len(cols)), cols, rotation=90)
        ax.set_yticks(range(len(cols)), cols)
        for i in range(len(cols)):
            for j in range(len(cols)):
                if mask_upper and j > i:
                    continue
                v = r.iloc[i, j]
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8)
        fig.colorbar(im, ax=ax, shrink=0.8, label=f"{method.title()} r")
        ax.set_title("Correlation matrix")
        res.add_figure(fig, f"corr_{method}")
        plt.close(fig)

    res.save()
    return res


def corr_test(df: pd.DataFrame, x: str, y: str, method: str = "pearson") -> dict:
    """单对变量的相关检验，返回 r、95%CI、P、n（写正文时直接用）。"""
    pair = df[[x, y]].apply(pd.to_numeric, errors="coerce").dropna()
    if len(pair) < 4:
        raise ValueError(f"有效样本仅 {len(pair)} 例，无法做相关分析")
    if method == "pearson":
        res = st.pearsonr(pair[x], pair[y])
    elif method == "spearman":
        res = st.spearmanr(pair[x], pair[y])
    elif method == "kendall":
        res = st.kendalltau(pair[x], pair[y])
    else:
        raise ValueError("method 只能是 pearson / spearman / kendall")
    r = float(res.statistic)
    n = len(pair)
    # Fisher z 变换求 CI
    z = np.arctanh(r)
    se = 1 / np.sqrt(max(n - 3, 1))
    lo, hi = np.tanh([z - 1.96 * se, z + 1.96 * se])
    return {
        "r": r, "ci_low": float(lo), "ci_high": float(hi),
        "p": float(res.pvalue), "p_text": fmt_p(float(res.pvalue)), "n": n, "method": method,
    }


def scatter_correlation(
    df: pd.DataFrame,
    x: str,
    y: str,
    run: RunContext | None = None,
    method: str = "pearson",
    compute_r: bool = True,
    trend: bool = True,
    ci: bool = True,
    point_color: str = "#F4A460",
    line_color: str = "#FF6A6A",
    band_color: str = "#FF6A6A",
    point_size: float = 26.0,
    point_alpha: float = 0.75,
    title: str | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
) -> Result:
    """两变量散点图 + 相关系数（对应 Zstats「相关分析」界面）。

    界面选项与参数一一对应
    ----------------------
    | 界面 | 参数 | 取值 |
    |------|------|------|
    | 请选择 x 轴变量 / Y 轴变量 | ``x`` / ``y`` | 列名 |
    | 是否需要计算相关系数 | ``compute_r`` | True/False |
    | 请选择相关的方法 | ``method`` | ``pearson`` / ``spearman`` / ``kendall`` |
    | 是否需要拟合趋势线 | ``trend`` | True/False |
    | 点颜色 / 线条颜色 / 置信区间颜色 | ``point_color`` / ``line_color`` / ``band_color`` | 十六进制色 |

    为什么默认画 CI 带
    ------------------
    只有一条回归线时读者无法判断"这点偏离是不是随机"。95% 均值置信带能直观看出
    样本量与离散程度；注意它是**均值的置信带**，不是个体预测带（后者宽得多）。

    Kendall 只给 τ 与 P，不给 95%CI（其抽样分布无简单的 Fisher-z 变换）。
    Spearman 的 CI 用 Fisher-z 近似，n<10 时只作参考。
    """
    if method not in {"pearson", "spearman", "kendall"}:
        raise ValueError("method 只能是 pearson / spearman / kendall")
    require = [x, y]
    missing = [c for c in require if c not in df.columns]
    if missing:
        raise KeyError(f"列不存在：{missing}")

    data = df[[x, y]].apply(pd.to_numeric, errors="coerce").dropna()
    n = len(data)
    if n < 4:
        raise ValueError(f"有效样本仅 {n} 例，无法做相关分析")

    res = Result.create("相关分析（散点图）", run, n=int(n), method=method,
                        x=x, y=y)
    stats_row: dict = {
        "x 变量": x, "y 变量": y, "n": n,
        "相关方法": {"pearson": "Pearson", "spearman": "Spearman",
                     "kendall": "Kendall τ"}[method],
    }
    if compute_r:
        r, p, lo, hi = float("nan"), float("nan"), float("nan"), float("nan")
        if method == "pearson":
            out = st.pearsonr(data[x], data[y])
            r, p = float(out.statistic), float(out.pvalue)
        elif method == "spearman":
            out = st.spearmanr(data[x], data[y])
            r, p = float(out.statistic), float(out.pvalue)
        else:
            out = st.kendalltau(data[x], data[y])
            r, p = float(out.statistic), float(out.pvalue)

        if method in {"pearson", "spearman"} and n > 3:
            z = np.arctanh(max(min(r, 0.999999), -0.999999))
            se = 1 / np.sqrt(n - 3)
            lo, hi = np.tanh([z - 1.96 * se, z + 1.96 * se])
            stats_row["95%CI"] = f"{lo:.3f}–{hi:.3f}"
        else:
            stats_row["95%CI"] = "-"
        stats_row.update({
            "r/τ": round(r, 3),
            "P值": fmt_p(p) + p_stars(p),
            "决定系数R²": round(r**2, 3) if method == "pearson" else "-",
        })
        res.add_metric("r", round(r, 3))
        res.add_metric("p", fmt_p(p))
        res.add_metric("n", n)
        res.add_table("corr_result", pd.DataFrame([stats_row]))
        res.add_text(
            f"{x} 与 {y} 的{stats_row['相关方法']}相关系数 r={r:.3f}"
            f"（95%CI {stats_row['95%CI']}），P={fmt_p(p)}，n={n}。"
        )
        if abs(r) < 0.3:
            res.add_text("|r|<0.3 属弱相关：即使 P<0.05 也说明线性关系很弱，别过度解释。")
        if n < 30:
            res.warn(f"n={n}<30：相关系数不稳定，CI 仅供参考")
    else:
        res.add_table("corr_result", pd.DataFrame([stats_row]))
        res.add_text("按要求未计算相关系数，仅输出散点图。")

    plt = style()
    fig, ax = plt.subplots(figsize=(5.6, 4.8))
    ax.scatter(data[x], data[y], s=point_size, color=point_color,
               alpha=point_alpha, edgecolors="white", linewidths=0.5, zorder=3)
    if trend:
        b1, b0 = np.polyfit(data[x], data[y], 1)
        xs = np.linspace(data[x].min(), data[x].max(), 100)
        ax.plot(xs, b0 + b1 * xs, color=line_color, lw=1.8, zorder=4)
        if ci and n > 3:
            resid = data[y] - (b0 + b1 * data[x])
            s2 = float(resid @ resid) / max(n - 2, 1)
            xbar = float(data[x].mean())
            sxx = float(((data[x] - xbar) ** 2).sum())
            if sxx > 0:
                se_fit = np.sqrt(s2 * (1 / n + (xs - xbar) ** 2 / sxx))
                tcrit = float(st.t.ppf(0.975, n - 2))
                ax.fill_between(xs, b0 + b1 * xs - tcrit * se_fit,
                                b0 + b1 * xs + tcrit * se_fit,
                                color=band_color, alpha=0.18, lw=0, zorder=2)
    if compute_r and stats_row.get("P值"):
        ax.text(0.03, 0.97, f"r = {stats_row['r/τ']:.3f}\nP {stats_row['P值']}\nn = {n}",
                transform=ax.transAxes, ha="left", va="top", fontsize=10,
                bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none"})
    ax.set_xlabel(xlabel or x)
    ax.set_ylabel(ylabel or y)
    ax.set_title(title or f"{x} 与 {y} 的散点图")
    ax.grid(ls=":", color="#ececec")
    ax.set_axisbelow(True)
    fig.tight_layout()
    key = "scatter" if fmt == "png" else f"scatter.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)
    res.save()
    return res
