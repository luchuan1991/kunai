#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""相关性热图（平台卡片复现）

版式还原自平台截图：
  - 严格下三角（不含对角线），行序自下而上排列，因此视觉上是一块左上宽、右下窄的阶梯
  - 行标签 = 变量 2..N（自上而下为逆序），列标签 = 变量 1..N-1
  - 格内填两位小数（去掉末尾 0），p >= alpha 的格子叠加灰色 X
  - 右侧图例：sample sizes: n = .. / correlation: .. + 竖直色条（上绿下橙）

用法：
  python correlation_heatmap_plot.py --by col     # 按列（样品）
  python correlation_heatmap_plot.py --by row     # 按行（基因）
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle
from scipy import stats

# 反解自截图的配色：r=-1 橙、r=0 白、r=+1 绿（sRGB 线性）
C_NEG = np.array([234, 158, 26]) / 255
C_MID = np.array([255, 255, 255]) / 255
C_POS = np.array([34, 158, 114]) / 255
CMAP = LinearSegmentedColormap.from_list(
    "corr_go", [(0.0, C_NEG), (0.5, C_MID), (1.0, C_POS)], N=512
)

BORDER = "#9c9c9c"
XCOL = "#7d7d7d"
TICKCOL = "#333333"


def corr_with_p(x: np.ndarray, method: str) -> tuple[np.ndarray, np.ndarray]:
    """返回 r 与双侧 p。sparcc 无现成实现，用 Spearman 近似并在调用处说明。"""
    if method == "pearson":
        n = x.shape[0]
        r = np.corrcoef(x.T)
        with np.errstate(divide="ignore", invalid="ignore"):
            t = r * np.sqrt((n - 2) / np.maximum(1 - r ** 2, 1e-12))
        p = 2 * stats.t.sf(np.abs(t), n - 2)
    elif method == "kendall":
        n = x.shape[1]
        r = np.eye(n)
        p = np.eye(n)
        for i in range(n):
            for j in range(i + 1, n):
                res = stats.kendalltau(x[:, i], x[:, j])
                r[i, j] = r[j, i] = res.statistic
                p[i, j] = p[j, i] = res.pvalue
    else:  # spearman / sparcc
        r, p = stats.spearmanr(x)
    return np.atleast_2d(r), np.atleast_2d(p)


def fmt_num(v: float) -> str:
    s = f"{v:.2f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def draw_staircase(
    r: np.ndarray,
    p: np.ndarray,
    labels: list[str],
    out_base: Path,
    *,
    method_name: str,
    n_obs: int = 32,
    cell: float = 0.34,
    fs_num: float = 7.0,
    fs_tick: float = 7.0,
    alpha: float = 0.05,
    x_thr: float | None = None,
):
    n = len(labels)
    nrow = ncol = n - 1  # 去对角后的阶梯宽高
    cx0 = cell * 0.14 + 0.055 * max(len(s) for s in labels) * fs_tick / 7.0
    cy0 = 0.26 + 0.052 * max(len(s) for s in labels) * fs_tick / 7.0

    fig_w = cx0 + cell * ncol + 0.30 + 0.98
    fig_h = 0.10 + cell * nrow + cy0
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=300, facecolor="white")
    ax = fig.add_axes([cx0 / fig_w, cy0 / fig_h, cell * ncol / fig_w, cell * nrow / fig_h])
    ax.set_xlim(0, ncol)
    ax.set_ylim(nrow, 0)
    ax.set_facecolor("white")
    for sp in ax.spines.values():
        sp.set_visible(False)

    norm = matplotlib.colors.Normalize(vmin=-1, vmax=1)
    for k in range(nrow):           # k: 自上而下的行号
        i = n - 1 - k               # 对应变量下标（自上而下递减）
        for j in range(i):          # 该行只有 j < i 的格子
            val = r[i, j]
            ax.add_patch(
                Rectangle(
                    (j, k), 1, 1,
                    facecolor=CMAP(norm(val)),
                    edgecolor=BORDER,
                    linewidth=0.45,
                    zorder=2,
                )
            )
            ax.text(
                j + 0.5, k + 0.5, fmt_num(val),
                ha="center", va="center",
                fontsize=fs_num, color="black", family="Arial", zorder=3,
            )
            marked = (abs(val) < x_thr) if x_thr is not None else (p[i, j] >= alpha)
            if marked:
                e = 0.055
                ax.plot([j + e, j + 1 - e], [k + e, k + 1 - e],
                        color=XCOL, lw=0.45, solid_capstyle="butt", zorder=4)
                ax.plot([j + e, j + 1 - e], [k + 1 - e, k + e],
                        color=XCOL, lw=0.45, solid_capstyle="butt", zorder=4)

    ax.set_xticks(np.arange(ncol) + 0.5)
    ax.set_xticklabels([labels[j] for j in range(ncol)], rotation=45,
                       ha="right", rotation_mode="anchor",
                       fontsize=fs_tick, color=TICKCOL, family="Arial")
    ax.set_yticks(np.arange(nrow) + 0.5)
    ax.set_yticklabels([labels[n - 1 - k] for k in range(nrow)],
                       fontsize=fs_tick, color=TICKCOL, family="Arial")
    ax.tick_params(axis="both", length=1.8, width=0.5, color=TICKCOL, pad=1.5)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)

    # ---- 右侧图例（位置按英寸排布，换行不随格子尺寸挤压）----
    lx_in = cell * ncol + 0.62 * cell
    lx = lx_in / cell
    ind = 0.30 / cell
    y_in = 1.02                       # 文字块首行距矩阵顶
    lh = 0.150                        # 行距
    fs_leg = min(fs_tick, 8.0)
    ax.text(lx, y_in / cell, "sample sizes:", fontsize=fs_leg, family="Arial",
            fontweight="bold", color="black", va="center")
    ax.text(lx + ind, (y_in + lh) / cell, r"$n$ = %d" % n_obs, fontsize=fs_leg,
            family="Arial", color="black", va="center")
    ax.text(lx, (y_in + 2 * lh) / cell, "correlation:", fontsize=fs_leg,
            family="Arial", fontweight="bold", color="black", va="center")
    ax.text(lx + ind, (y_in + 3 * lh) / cell, method_name, fontsize=fs_leg * 0.95,
            family="Arial", color="#4d4d4d", va="center")

    # 色条
    fig.canvas.draw()
    cb_w_in = 0.155
    cb_top_in = y_in + 3 * lh + 0.135
    cb_h_in = 2.05 * cell
    p0 = ax.transData.transform((lx, cb_top_in / cell))
    p1 = ax.transData.transform((lx, (cb_top_in + cb_h_in) / cell))
    fx0, fy1 = fig.transFigure.inverted().transform(p0)
    _, fy0 = fig.transFigure.inverted().transform(p1)
    cax = fig.add_axes([fx0, fy0, cb_w_in / fig_w, fy1 - fy0])
    grad = np.linspace(1, -1, 512).reshape(-1, 1)
    cax.imshow(grad, aspect="auto", extent=(0, 1, -1, 1), origin="upper",
               cmap=CMAP, vmin=-1, vmax=1, interpolation="bilinear")
    cax.set_xticks([])
    for tk in (-1, -0.5, 0, 0.5, 1):
        cax.plot([0, 0.30], [tk, tk], color="white", lw=2.2,
                 solid_capstyle="butt", clip_on=False, alpha=0.9)
    cax.set_yticks([-1, -0.5, 0, 0.5, 1])
    cax.set_yticklabels(["−1.0", "−0.5", "0.0", "0.5", "1.0"],
                        fontsize=fs_leg * 0.92, family="Arial", color=TICKCOL)
    cax.yaxis.set_ticks_position("right")
    cax.tick_params(axis="y", length=0, pad=2.5)
    for sp in cax.spines.values():
        sp.set_visible(False)
    cax.set_ylim(-1, 1)

    out_base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(out_base.with_suffix(".pdf"), facecolor="white")
    fig.savefig(out_base.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    # TIFF：300 dpi、RGB、无 alpha、LZW 压缩
    from PIL import Image
    png = out_base.with_suffix(".png")
    Image.open(png).convert("RGB").save(
        out_base.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/correlation_network/相关性热图.xlsx")
    ap.add_argument("--by", default="col", choices=["col", "row"])
    ap.add_argument("--method", default="spearman",
                    choices=["spearman", "pearson", "kendall"])
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--x-thr", type=float, default=None,
                    help="改用 |r| 阈值打 X（截图口径约 0.5）")
    ap.add_argument("--outdir", default="figures/相关性热图_平台复现")
    args = ap.parse_args()

    df = pd.read_excel(args.data)
    df = df.set_index(df.columns[0])
    arr = df.values.astype(float)
    if args.by == "row":
        arr = arr.T  # 转置后列即基因

    r, p = corr_with_p(arr, args.method)
    labels = list(df.columns if args.by == "col" else df.index)

    name = {"spearman": "Spearman", "pearson": "Pearson", "kendall": "Kendall"}[args.method]
    outdir = Path(args.outdir)
    tag = "" if args.by == "col" else "_按行基因"
    big = args.by == "col"
    draw_staircase(
        r, p, labels, outdir / f"相关性热图{tag}",
        method_name=name,
        n_obs=arr.shape[0],
        cell=0.34 if big else 0.235,
        fs_num=7.0 if big else 5.6,
        fs_tick=7.0 if big else 5.6,
        alpha=args.alpha,
        x_thr=args.x_thr,
    )
    print("saved ->", outdir)


if __name__ == "__main__":
    main()
