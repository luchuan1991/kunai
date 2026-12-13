# -*- coding: utf-8 -*-
"""
组合热图：热图 + 顶部两图（列均值 / 列合计）+ 右侧两图（行合计 / 行均值）

平台卡片复现。几何按截图像素反解：
  单元格 13.18 × 16 px，28 列 × 25 行（行序反排，Blastocatellia 在最上）
  顶部两图各 66 px 高，刻度在左（水平）；右侧两图各 59 px 宽，刻度在下（旋转 90°）
色阶：平台为 log10(v+1)，且归一化到全表合计 1,530,897（不是最大值），
      于是整图偏淡、图例只标出 0 和 14。本脚本出两版：
      组合热图          = 平台原样（归一化到合计，图例 0/14）
      组合热图_校正色阶  = 归一化到最大值 78,310（图例 0/78,310）
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.lines import Line2D
from PIL import Image
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "charts" / "heatmap" / "组合热图.xlsx"
OUT = ROOT / "figures" / "组合热图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(DATA).set_index("SP")
ROWS = list(df.index)[::-1]
COLS = list(df.columns)
V = df.loc[ROWS].values.astype(float)

col_sum, col_mean = V.sum(0), V.mean(0)
row_sum, row_mean = V.sum(1), V.mean(1)
VMAX, TOTAL = V.max(), V.sum()

C_BAR, C_BAR2 = "#FE2EC8", "#0000FF"
C_EDGE = "#EDE7E4"

CMAP = LinearSegmentedColormap.from_list("pinkpurple", [
    (0.0, "#FDE8EA"), (0.1, "#FCCFDC"), (0.2, "#FBB3CB"), (0.3, "#F99BBD"),
    (0.4, "#F87FAC"), (0.5, "#F2679F"), (0.6, "#D65395"), (0.7, "#B63D8C"),
    (0.8, "#9B2A83"), (0.9, "#7C1479"), (1.0, "#670672")])

CW, CH = 0.125, 0.152
nR, nC = V.shape
W_H, H_H = nC * CW, nR * CH
H_TOP, W_R = 0.62, 0.56
LAB_L, LAB_B = 1.32, 0.62
FIG_W = 0.10 + LAB_L + W_H + 2 * W_R + 0.72
FIG_H = 0.16 + 2 * H_TOP + H_H + LAB_B


def render(norm_max, top_label, name, note):
    norm = LogNorm(vmin=1.0, vmax=norm_max)
    L = (0.10 + LAB_L) / FIG_W
    B = LAB_B / FIG_H
    WH, HH = W_H / FIG_W, H_H / FIG_H
    HT = H_TOP / FIG_H
    WR = W_R / FIG_W

    fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")
    axh = fig.add_axes([L, B, WH, HH])
    axb = fig.add_axes([L, B + HH, WH, HT])
    axp = fig.add_axes([L, B + HH + HT, WH, HT])
    axrb = fig.add_axes([L + WH, B, WR, HH])
    axrp = fig.add_axes([L + WH + WR, B, WR, HH])

    for ax in (axh, axb, axp, axrb, axrp):
        for sp in ax.spines.values():
            sp.set_visible(False)

    # ---------------------------------------------------------- 热图
    axh.set_xlim(0, nC)
    axh.set_ylim(nR, 0)
    axh.set_xticks([])
    axh.set_yticks([])
    axh.pcolormesh(np.arange(nC + 1), np.arange(nR + 1), V, cmap=CMAP, norm=norm,
                   edgecolors=C_EDGE, linewidth=0.4)
    for i, r in enumerate(ROWS):
        axh.text(-0.35, i + 0.5, r, ha="right", va="center", fontsize=8.6,
                 family="Arial", color="#1A1A1A", clip_on=False)
    for j, c in enumerate(COLS):
        axh.text(j + 0.5, nR + 0.6, c, rotation=90, ha="center", va="top",
                 fontsize=5.6, family="Arial", color="#1A1A1A", clip_on=False)

    # ---------------------------------------------------------- 顶部两图
    axp.set_xlim(0, nC)
    axp.set_ylim(-3000, 15000)
    axp.set_xticks([])
    axp.set_yticks([])
    axp.bar(np.arange(nC) + 0.5, col_mean, width=0.68, color=C_BAR, edgecolor="none")
    for t in range(-3000, 15001, 3000):
        axp.add_line(Line2D([0, nC], [t, t], color="#EEF1F6", lw=0.6, zorder=0))
        axp.text(-0.6, t, f"{t:,}", ha="right", va="center", fontsize=7.4,
                 family="Arial", color="#333333", clip_on=False)

    axb.set_xlim(0, nC)
    axb.set_ylim(0, 400000)
    axb.set_xticks([])
    axb.set_yticks([])
    axb.bar(np.arange(nC) + 0.5, col_sum, width=0.68, color=C_BAR2, edgecolor="none")
    for t in range(0, 400001, 100000):
        axb.add_line(Line2D([0, nC], [t, t], color="#EEF1F6", lw=0.6, zorder=0))
        axb.text(-0.6, t, f"{t:,}", ha="right", va="center", fontsize=7.4,
                 family="Arial", color="#333333", clip_on=False)

    # ---------------------------------------------------------- 右侧两图
    axrb.set_xlim(0, 300000)
    axrb.set_ylim(nR, 0)
    axrb.barh(np.arange(nR) + 0.5, row_sum, height=0.66, color=C_BAR2, edgecolor="none")
    axrb.set_xticks([])
    axrb.set_yticks([])
    for t in range(0, 300001, 100000):
        axrb.add_line(Line2D([t, t], [0, nR], color="#EEF1F6", lw=0.6, zorder=0))
        axrb.text(t, nR + 0.6, f"{t:,}", rotation=90, ha="center", va="top",
                  fontsize=7.0, family="Arial", color="#333333", clip_on=False)

    axrp.set_xlim(0, 12000)
    axrp.set_ylim(nR, 0)
    axrp.barh(np.arange(nR) + 0.5, row_mean, height=0.66, color=C_BAR, edgecolor="none")
    axrp.set_xticks([])
    axrp.set_yticks([])
    for t in range(0, 12001, 3000):
        axrp.add_line(Line2D([t, t], [0, nR], color="#EEF1F6", lw=0.6, zorder=0))
        axrp.text(t, nR + 0.6, f"{t:,}", rotation=90, ha="center", va="top",
                  fontsize=7.0, family="Arial", color="#333333", clip_on=False)

    # ---------------------------------------------------------- 色标
    axl = fig.add_axes([L + WH + 2 * WR + 0.13 / FIG_W, B + HH * 0.62,
                        0.14 / FIG_W, 0.90 / FIG_H])
    grad = np.logspace(0, np.log10(norm_max), 256).reshape(-1, 1)
    axl.imshow(grad, aspect="auto", cmap=CMAP, norm=norm,
               extent=[0, 1, 0, np.log10(norm_max)])
    axl.set_xticks([])
    axl.set_yticks([])
    for sp in axl.spines.values():
        sp.set_color("#333333")
        sp.set_linewidth(0.6)
    axl.text(1.25, 0, "0", ha="left", va="center", fontsize=7.4,
             family="Arial", color="#111111", clip_on=False)
    axl.text(1.25, np.log10(norm_max), top_label, ha="left", va="center",
             fontsize=7.4, family="Arial", color="#111111", clip_on=False)
    axl.text(-0.7, np.log10(norm_max) * 0.5, "log10", rotation=90, ha="center",
             va="center", fontsize=6.6, family="Arial", color="#111111", clip_on=False)

    fig.savefig(OUT / f"{name}.pdf", facecolor="white")
    fig.savefig(OUT / f"{name}.svg", facecolor="white")
    tmp = OUT / "_tmp.png"
    fig.savefig(tmp, dpi=300, facecolor="white")
    im = Image.open(tmp).convert("RGB")
    im.save(OUT / f"{name}.png", dpi=(300, 300))
    im.save(OUT / f"{name}.tif", compression="tiff_lzw", dpi=(300, 300))
    tmp.unlink()
    plt.close(fig)
    print(name, im.size, note)


render(TOTAL, "14", "组合热图", "平台原样（色阶→全表合计）")
render(VMAX, f"{int(VMAX):,}", "组合热图_校正色阶", "校正（色阶→最大值）")
print("列合计 max %d｜列均值 max %.0f｜行合计 max %d｜行均值 max %.0f｜单元格 max %d｜合计 %d"
      % (col_sum.max(), col_mean.max(), row_sum.max(), row_mean.max(), VMAX, TOTAL))
