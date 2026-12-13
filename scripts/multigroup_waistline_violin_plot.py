# -*- coding: utf-8 -*-
"""
多组腰线小提琴图（multi-group violin with median "waistline"）
输入：data/charts/box_violin/多组腰线小提琴图.xlsx  （Variable / Group / rCBF Values）
输出：figures/多组腰线小提琴图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon, Rectangle
from PIL import Image
from scipy.stats import gaussian_kde, ttest_ind, mannwhitneyu

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "多组腰线小提琴图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------ 数据
df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "多组腰线小提琴图.xlsx")
FACETS = ["absolute ADC", "ADC of spleen", "relative ADC"]      # 平台面板顺序
GROUPS = ["G1PNET", "IPAS", "AAA", "BBB", "CCC"]
COL = {"G1PNET": "#D6A276", "IPAS": "#9E2CB1", "AAA": "#7982D8",
       "BBB": "#F1CAC7", "CCC": "#91BCB6"}
DARK = {k: matplotlib.colors.to_hex(tuple(c * 0.32 for c in matplotlib.colors.to_rgb(v)))
        for k, v in COL.items()}                                  # 描边/腰线/点环

# 平台各面板轴范围与刻度（按截图像素标定后实测）
AXIS = {"absolute ADC": ([6, 29], [6, 10, 14, 18, 22, 26, 29]),
        "ADC of spleen": ([1, 16], [1, 4, 7, 10, 13, 16]),
        "relative ADC": ([1, 31], [1, 7, 13, 19, 25, 31])}

HALF_W = 0.268          # 小提琴最大半宽（类别单位）
JIT = 0.21              # 散点横向抖动幅度
BRACKET_STEP = 1.20     # 相邻两条显著性线的间距（数据单位，实测）
BRACKET_GAP = 1.60      # 最低一条线高出数据最大值的距离

C_AXIS = "#D2D3D6"
C_TEXT = "#333333"

FIG_W, FIG_H = 7.50, 7.10
PW, PH = 1.703 / FIG_W, 6.29 / FIG_H          # 单面板宽高（占画布比例）
LEFT0 = 0.512 / FIG_W
GAPX = 0.418 / FIG_W
BOT = 0.062
PX_PER_IN = 1 / 0.01045                        # 截图 1px 对应的英寸换算


def stars(p):
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"


fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")

for fi, facet in enumerate(FACETS):
    sub = df[df.Variable == facet]
    gs = [g for g in GROUPS if g in set(sub.Group)]          # 保持全局色序
    n = len(gs)
    xc = {g: i + 1 for i, g in enumerate(gs)}

    ax = fig.add_axes([LEFT0 + fi * (PW + GAPX), BOT, PW, PH])
    (ylim, yticks) = AXIS[facet]
    ax.set_xlim(0.5, n + 0.5)
    ax.set_ylim(*ylim)

    # --- 小提琴 + 散点 + 腰线
    for g in gs:
        v = sub.loc[sub.Group == g, "rCBF Values"].dropna().to_numpy(float)
        kde0 = gaussian_kde(v)
        bw = 0.9 * min(v.std(ddof=1),
                       (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) * len(v) ** (-0.2) * 0.68
        cut = 1.8 * bw
        gy = np.linspace(v.min() - cut, v.max() + cut, 500)
        w = kde0(gy) if False else gaussian_kde(v, bw_method=bw / np.sqrt(np.cov(v, ddof=1)))(gy)
        w = w / w.max() * HALF_W
        w[-30:] *= np.linspace(1, 0, 30) ** 0.6
        w[:30] *= np.linspace(0, 1, 30) ** 0.6
        gy = np.r_[gy[0] - 0.2 * bw, gy, gy[-1] + 0.2 * bw]
        w = np.r_[0.0, w, 0.0]
        ax.add_patch(Polygon(np.c_[np.r_[xc[g] + w, (xc[g] - w)[::-1]], np.r_[gy, gy[::-1]]],
                             closed=True, fc=COL[g], ec=DARK[g], lw=0.62,
                             joinstyle="round", zorder=1))

        # 散点（空心描边 + 同色填充），横向抖动
        rng = np.random.default_rng(hash((facet, g)) % 2 ** 32)
        ax.scatter(xc[g] + rng.uniform(-JIT, JIT, len(v)), v,
                   s=24, facecolor=COL[g], edgecolor=DARK[g], linewidth=0.5,
                   zorder=2, clip_on=False)

        # 腰线：中位数高度上横跨琴身
        med = np.median(v)
        wm = float(np.interp(med, gy, np.abs(w)))
        ax.add_line(Line2D([xc[g] - wm, xc[g] + wm], [med, med],
                           color=DARK[g], lw=0.9, zorder=3, solid_capstyle="butt"))

    # --- 显著性：纯横线，无竖腿，星号居中于线上方
    pairs = [(gs[i], gs[j]) for i in range(n) for j in range(i + 1, n)]
    base = float(sub["rCBF Values"].max()) + BRACKET_GAP
    for k, (a, b) in enumerate(pairs):
        ya = base + k * BRACKET_STEP
        ax.add_line(Line2D([xc[a], xc[b]], [ya, ya], color="#3A3A3A", lw=0.72, zorder=6))
        p = ttest_ind(sub.loc[sub.Group == a, "rCBF Values"],
                      sub.loc[sub.Group == b, "rCBF Values"]).pvalue
        ax.text((xc[a] + xc[b]) / 2, ya + 0.10 * 1.2, stars(p), ha="center", va="bottom",
                fontsize=4.8, family="Arial", color="#1A1A1A", zorder=7)

    # --- 轴样式
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(C_AXIS)
        ax.spines[s].set_linewidth(0.72)
    ax.set_yticks(yticks)
    ax.set_yticklabels([f"{t:g}" for t in yticks], fontsize=8.0, family="Arial", color=C_TEXT)
    ax.set_xticks([xc[g] for g in gs])
    ax.set_xticklabels(gs, fontsize=8.0, family="Arial", color=C_TEXT)
    ax.tick_params(axis="both", which="both", length=2.4, width=0.72,
                   color=C_AXIS, pad=2.0, labelcolor=C_TEXT)
    ax.set_title(facet, fontsize=7.4, family="Arial", color="#1A1A1A", pad=4.0)
    ax.set_ylabel("rCBF Values", fontsize=6.6, family="Arial", color=C_TEXT, labelpad=1.5)

# ------------------------------------------------------------------ 图例（面板 3 右上方）
lx = (LEFT0 + 2 * (PW + GAPX) + PW) + 0.10 / FIG_W
top_y = BOT + PH - 0.10 / FIG_H
for i, g in enumerate(GROUPS):
    yy = top_y - i * 0.0185
    fig.patches.append(Rectangle((lx, yy - 0.0072), 0.0155, 0.0144,
                                 transform=fig.transFigure, fc=COL[g], ec="none"))
    fig.text(lx + 0.0255, yy, g, fontsize=8.0, family="Arial", color=C_TEXT,
             va="center", ha="left")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "多组腰线小提琴图.pdf", facecolor="white")
fig.savefig(OUT / "多组腰线小提琴图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "多组腰线小提琴图.png", dpi=(300, 300))
im.save(OUT / "多组腰线小提琴图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for facet in FACETS:
    sub = df[df.Variable == facet]
    for g in GROUPS:
        v = sub.loc[sub.Group == g, "rCBF Values"].dropna()
        if len(v):
            print(f"{facet:15s} {g:7s} n={len(v):2d} med={v.median():6.2f} "
                  f"IQR={np.percentile(v,25):6.2f}-{np.percentile(v,75):6.2f}")
