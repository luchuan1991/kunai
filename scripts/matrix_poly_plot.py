# -*- coding: utf-8 -*-
"""矩阵多项式回归（分面二次拟合）平台卡片复现。

数据：data/regression/矩阵多项式回归.xlsx，120 行 = 4 个 plot × 30 行。
    x = LRR；3 个因变量 = 3 个物种，每个分面内每种颜色一条二次曲线 + 95% 置信带。
参数：最高次方 2、相关性检测 spearman、保留 4 位有效数字。

注：平台"回归方程"显示的是 R 中 poly(x, 2) 正交基的系数（截距 = mean(y)），
代入原始 x 无法还原预测值；本图改用普通幂次系数，R²/F/P/r 与平台一致。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FormatStrFormatter
from PIL import Image
from scipy import stats

XLSX = "data/regression/矩阵多项式回归.xlsx"
OUT = Path("figures/矩阵多项式回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

SERIES = [
    ("Celosia argentea", "#E07B34", "#F3C9A2"),
    ("Senna occidentalis", "#8B27B8", "#DCB6E8"),
    ("Setaria viridis", "#7B8FE0", "#C3CCF2"),
]

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
plots = sorted(df["plots"].unique())


def sig4(v):
    return f"{v:.4g}"


def fmt(v, nd=4):
    """系数按 4 位有效数字、去掉多余的 0。"""
    return f"{v:.{nd}g}"


def build(panels, ncol, figsize, fname, note_fs, title_fs, tick_fs, legend_fs, note_dy):
    nrow = int(np.ceil(len(panels) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=figsize, dpi=300)
    axes = np.atleast_1d(axes).ravel()

    for ax, g in zip(axes, panels):
        sub = df[df["plots"] == g]
        x = sub["LRR"].to_numpy(float)
        ax.set_axisbelow(True)

        ymin, ymax = np.inf, -np.inf
        notes = []

        for name, color, band in SERIES:
            y = sub[name].to_numpy(float)
            n = len(x)
            X = np.column_stack([np.ones(n), x, x ** 2])
            beta, *_ = np.linalg.lstsq(X, y, rcond=None)
            resid = y - X @ beta
            dof = n - 3
            s2 = float(resid @ resid) / dof
            cov = np.linalg.inv(X.T @ X) * s2
            tq = stats.t.ppf(0.975, dof)

            gx = np.linspace(x.min(), x.max(), 200)
            G = np.column_stack([np.ones_like(gx), gx, gx ** 2])
            fit = G @ beta
            se = np.sqrt(np.einsum("ij,jk,ik->i", G, cov, G))
            lo, hi = fit - tq * se, fit + tq * se

            ax.fill_between(gx, lo, hi, color=band, alpha=0.9, lw=0, zorder=1)
            ax.scatter(x, y, s=7.5, c=color, alpha=0.85, edgecolors="none", zorder=2)
            ax.plot(gx, fit, color=color, lw=1.5, zorder=3)

            ymin = min(ymin, lo.min(), y.min())
            ymax = max(ymax, hi.max(), y.max())

            ss_res = float(resid @ resid)
            ss_tot = float(((y - y.mean()) ** 2).sum())
            adj_r2 = 1 - (ss_res / ss_tot) * (n - 1) / dof
            df_model = 2
            f_val = ((ss_tot - ss_res) / df_model) / (ss_res / dof)
            p_val = float(stats.f.sf(f_val, df_model, dof))
            r, pr = stats.spearmanr(x, y)

            def term(v, sym):
                return f" - {fmt(abs(v))} * {sym}" if v < 0 else f" + {fmt(v)} * {sym}"

            eq = ("y = " + fmt(beta[0]) + term(beta[1], "x\u00b9") + term(beta[2], "x\u00b2") + " ;\n"
                  f"R\u00b2 = {sig4(adj_r2)} ; F = {sig4(f_val)} ; P$_{{PR}}$ = {sig4(p_val)} ;\n"
                  f"r$_{{spearman}}$ = {sig4(r)} ; p$_{{spearman}}$ = {sig4(pr)}")
            notes.append((color, eq))

        pad = (ymax - ymin) * 0.06
        ax.set_ylim(ymin - pad, ymax + pad)
        ax.set_xlim(x.min() - 0.12, x.max() + 0.12)

        for i, (color, txt) in enumerate(notes):
            ax.text(0.012, 0.995 - i * note_dy, txt, transform=ax.transAxes,
                    color=color, fontsize=note_fs, ha="left", va="top", zorder=5,
                    linespacing=1.32)

        ax.set_title(g, fontsize=title_fs, pad=3)
        ax.xaxis.set_major_formatter(FormatStrFormatter("%g"))
        ax.yaxis.set_major_formatter(FormatStrFormatter("%g"))
        ax.tick_params(axis="both", labelsize=tick_fs, length=2.6, width=0.7, pad=2.5)
        for sp in ax.spines.values():
            sp.set_color("#999999")
            sp.set_linewidth(0.8)

    for ax in axes[len(panels):]:
        ax.set_visible(False)

    handles = [plt.Line2D([], [], marker="s", ls="none", markersize=6,
                          markerfacecolor=c, markeredgecolor="none", label=nm)
               for nm, c, _ in SERIES]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.012, 0.995),
               frameon=False, fontsize=legend_fs, handlelength=0.9,
               handletextpad=0.5, labelspacing=0.35, borderaxespad=0)

    fig.subplots_adjust(left=0.055, right=0.955, top=0.925, bottom=0.045,
                        wspace=0.20, hspace=0.26)

    base = OUT / fname
    fig.savefig(base.with_suffix(".png"), dpi=300)
    fig.savefig(base.with_suffix(".pdf"))
    fig.savefig(base.with_suffix(".svg"))
    fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
                pil_kwargs={"compression": "tiff_lzw"})
    for ext in ("png", "tif"):
        path = base.with_suffix("." + ext)
        im = Image.open(path).convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[3])
        bg.save(path, dpi=(300, 300))
    plt.close(fig)
    print("saved:", base.with_suffix(".png"))


build(plots, 2, (8.4, 8.4), "矩阵多项式回归_分面二次拟合", 4.8, 6.5, 6.0, 6.2, 0.085)
build(plots[:3], 3, (9.6, 7.0), "矩阵多项式回归_三分面_同截图版", 4.0, 6.0, 5.6, 5.8, 0.058)
