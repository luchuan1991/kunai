"""出版级图形：直方图、箱线/小提琴、柱状（均值±SE）、散点+拟合、折线、热图。

为什么单独抽一层
----------------
同一个课题组的图应该"一眼看是同一篇文章"：字号、线宽、配色、去边框一致。
统计模块内部的图服务于"看结果"，这里的图服务于**投稿**——支持分组、误差棒、
拟合置信带、相关热图、QQ 图与配对图，统一走 :func:`kunai_std.core.io.style`。

用法上既可以在 Notebook 里直接拿 ``fig``，也可以走 ``viz`` 统一入口落盘
（300 dpi、tables/figures 自动归档）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core import theme
from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns

PALETTE = theme.palette()
theme.register(globals(), "PALETTE")


def histogram(df: pd.DataFrame, x: str, by: str | None = None, bins: int = 20,
              density: bool = True):
    """直方图（可分组叠加密度曲线）。"""
    plt = style()
    fig, ax = plt.subplots()
    if by:
        for i, (lv, sub) in enumerate(df.groupby(by, observed=True)):
            ax.hist(sub[x].dropna(), bins=bins, alpha=0.5, density=density,
                    color=PALETTE[i % len(PALETTE)], label=str(lv))
        ax.legend(frameon=False, fontsize=9)
    else:
        ax.hist(df[x].dropna(), bins=bins, color="#2f54eb", alpha=0.75, density=density,
                edgecolor="white")
    ax.set_xlabel(x)
    ax.set_ylabel("密度" if density else "例数")
    ax.set_title(f"{x} 分布")
    return fig


def boxplot(df: pd.DataFrame, y: str, by: str | None = None, violin: bool = False):
    """箱线图（或小提琴图），可分组。"""
    plt = style()
    fig, ax = plt.subplots()
    groups = [g[y].dropna().to_numpy() for _, g in df.groupby(by, observed=True)] if by else [
        df[y].dropna().to_numpy()]
    labels = [str(k) for k, _ in df.groupby(by, observed=True)] if by else [y]
    if violin:
        parts = ax.violinplot(groups, showmeans=True, showextrema=False)
        for i, b in enumerate(parts["bodies"]):
            b.set_facecolor(PALETTE[i % len(PALETTE)])
            b.set_alpha(0.6)
    else:
        bp = ax.boxplot(groups, patch_artist=True, widths=0.55,
                        flierprops={"marker": "o", "markersize": 3, "alpha": 0.6})
        for i, patch in enumerate(bp["boxes"]):
            patch.set_facecolor(PALETTE[i % len(PALETTE)])
            patch.set_alpha(0.65)
    ax.set_xticks(range(1, len(labels) + 1), labels)
    ax.set_ylabel(y)
    ax.set_title(f"{y}" + (f"（按 {by}）" if by else ""))
    return fig


def barplot(df: pd.DataFrame, x: str, y: str, err: str = "se"):
    """柱状图 + 误差棒（均值±SE 或 ±SD）。"""
    plt = style()
    g = df.groupby(x, observed=True)[y].agg(["mean", "std", "count"]).reset_index()
    g["se"] = g["std"] / np.sqrt(g["count"].clip(lower=1))
    e = g["se"] if err == "se" else g["std"]
    fig, ax = plt.subplots()
    ax.bar(g[x].astype(str), g["mean"], yerr=e, capsize=4,
           color=[PALETTE[i % len(PALETTE)] for i in range(len(g))], alpha=0.8,
           edgecolor="white")
    ax.set_xlabel(x)
    ax.set_ylabel(f"{y}（均值±{err.upper()}）")
    ax.set_title(f"{y} 分组比较")
    return fig


def scatter(df: pd.DataFrame, x: str, y: str, by: str | None = None, fit: bool = True):
    """散点图 + 线性拟合与 95% 置信带。"""
    plt = style()
    fig, ax = plt.subplots()
    if by:
        for i, (lv, sub) in enumerate(df.groupby(by, observed=True)):
            ax.scatter(sub[x], sub[y], s=16, alpha=0.6, color=PALETTE[i % len(PALETTE)],
                       label=str(lv))
        ax.legend(frameon=False, fontsize=9)
    else:
        ax.scatter(df[x], df[y], s=16, alpha=0.6, color="#2f54eb")

    if fit:
        sub = df[[x, y]].dropna()
        X = np.column_stack([np.ones(len(sub)), sub[x]])
        beta = np.linalg.lstsq(X, sub[y].to_numpy(), rcond=None)[0]
        grid = np.linspace(sub[x].min(), sub[x].max(), 100)
        pred = beta[0] + beta[1] * grid
        resid = sub[y].to_numpy() - X @ beta
        dof = max(len(sub) - 2, 1)
        s2 = float(resid @ resid) / dof
        se = np.sqrt(s2 * (1 / len(sub) + (grid - sub[x].mean()) ** 2
                           / float(((sub[x] - sub[x].mean()) ** 2).sum() or 1)))
        tcrit = st.t.ppf(0.975, dof)
        ax.plot(grid, pred, color="#eb2f96", lw=1.8)
        ax.fill_between(grid, pred - tcrit * se, pred + tcrit * se, color="#eb2f96", alpha=0.15)
        r, p = st.pearsonr(sub[x], sub[y])
        ax.set_title(f"{x} vs {y}（r={r:.2f}, P={p:.3g}）")
    else:
        ax.set_title(f"{x} vs {y}")
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    return fig


def lineplot(df: pd.DataFrame, x: str, y: str, by: str | None = None):
    """折线图：每个 x 水平给均值±SE（重复测量/剂量趋势）。"""
    plt = style()
    fig, ax = plt.subplots()

    def draw(sub, label, color):
        g = sub.groupby(x, observed=True)[y].agg(["mean", "std", "count"]).reset_index()
        se = g["std"] / np.sqrt(g["count"].clip(lower=1))
        ax.errorbar(g[x], g["mean"], yerr=se, fmt="o-", capsize=3, color=color, label=label)

    if by:
        for i, (lv, sub) in enumerate(df.groupby(by, observed=True)):
            draw(sub, str(lv), PALETTE[i % len(PALETTE)])
        ax.legend(frameon=False, fontsize=9)
    else:
        draw(df, y, "#2f54eb")
    ax.set_xlabel(x)
    ax.set_ylabel(f"{y}（均值±SE）")
    ax.set_title(f"{y} 随 {x} 的变化")
    return fig


def corr_heatmap(df: pd.DataFrame, vars: list[str], method: str = "pearson"):
    """相关矩阵热图（下三角+数值）。"""
    plt = style()
    sub = df[vars].apply(pd.to_numeric, errors="coerce")
    R = sub.corr(method=method)
    fig, ax = plt.subplots(figsize=(max(4.5, 0.55 * len(vars) + 2), max(4, 0.55 * len(vars) + 1.5)))
    im = ax.imshow(R, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(vars)), vars, rotation=40, ha="right", fontsize=9)
    ax.set_yticks(range(len(vars)), vars, fontsize=9)
    for i in range(len(vars)):
        for j in range(len(vars)):
            ax.text(j, i, f"{R.iloc[i, j]:.2f}", ha="center", va="center", fontsize=7)
    ax.set_title(f"{method.capitalize()} 相关矩阵")
    fig.colorbar(im, ax=ax, fraction=0.046)
    return fig


def qqplot(df: pd.DataFrame, x: str):
    """正态 Q-Q 图。"""
    plt = style()
    xv = pd.to_numeric(df[x], errors="coerce").dropna().to_numpy()
    fig, ax = plt.subplots()
    st.probplot(xv, dist="norm", plot=ax)
    ax.get_lines()[0].set_markerfacecolor("#2f54eb")
    ax.get_lines()[0].set_markeredgecolor("#2f54eb")
    ax.get_lines()[0].set_markersize(3)
    ax.get_lines()[1].set_color("#eb2f96")
    ax.set_title(f"{x} 正态 Q-Q 图")
    return fig


def ecdf(df: pd.DataFrame, x: str, by: str | None = None):
    """经验累积分布曲线。"""
    plt = style()
    fig, ax = plt.subplots()
    if by:
        for i, (lv, sub) in enumerate(df.groupby(by, observed=True)):
            v = np.sort(sub[x].dropna().to_numpy())
            ax.step(v, np.arange(1, len(v) + 1) / len(v), where="post",
                    color=PALETTE[i % len(PALETTE)], label=str(lv))
        ax.legend(frameon=False, fontsize=9)
    else:
        v = np.sort(df[x].dropna().to_numpy())
        ax.step(v, np.arange(1, len(v) + 1) / len(v), where="post", color="#2f54eb")
    ax.set_xlabel(x)
    ax.set_ylabel("累积比例")
    ax.set_title(f"{x} 经验分布")
    return fig


def paired_plot(df: pd.DataFrame, before: str, after: str):
    """配对前后连线图（每个病例一条线），看个体变化方向。"""
    plt = style()
    fig, ax = plt.subplots()
    sub = df[[before, after]].dropna()
    for _, r in sub.iterrows():
        ax.plot([0, 1], [r[before], r[after]], color="grey", alpha=0.25, lw=0.8)
    ax.plot([0, 1], [sub[before].mean(), sub[after].mean()], "o-", color="#eb2f96", lw=2)
    ax.set_xticks([0, 1], [before, after])
    ax.set_ylabel("取值")
    ax.set_title(f"配对变化（n={len(sub)}）")
    return fig


_KINDS = {"hist": histogram, "box": boxplot, "violin": boxplot, "bar": barplot,
          "scatter": scatter, "line": lineplot, "corr": corr_heatmap, "qq": qqplot,
          "ecdf": ecdf, "paired": paired_plot}


def viz(
    df: pd.DataFrame, kind: str, run: RunContext | None = None,
    x: str | None = None, y: str | None = None, by: str | None = None,
    vars: list[str] | None = None, fit: bool = True,
) -> Result:
    """图形统一入口：给定数据与图形类型，返回带图的 Result。"""
    if kind not in _KINDS:
        raise ValueError(f"未知图形类型：{kind}；可选 {sorted(_KINDS)}")
    need = [c for c in (x, y, by) if c]
    if vars:
        need += vars
    require_columns(df, need, "作图")
    fn = _KINDS[kind]
    if kind == "hist":
        fig = fn(df, x, by)
    elif kind in {"box", "violin"}:
        fig = fn(df, y or x, by, violin=(kind == "violin"))
    elif kind == "bar":
        fig = fn(df, x, y)
    elif kind == "scatter":
        fig = fn(df, x, y, by, fit)
    elif kind == "line":
        fig = fn(df, x, y, by)
    elif kind == "corr":
        fig = fn(df, vars or [])
    elif kind == "qq":
        fig = fn(df, x)
    elif kind == "ecdf":
        fig = fn(df, x, by)
    else:
        fig = fn(df, x, y)
    res = Result.create(f"图形-{kind}", run, n=int(len(df)), kind=kind)
    res.add_figure(fig, kind)
    import matplotlib.pyplot as plt

    plt.close(fig)
    res.add_text(f"已生成 {kind} 图；分辨率 300 dpi，可直接用于投稿。")
    res.save()
    return res
