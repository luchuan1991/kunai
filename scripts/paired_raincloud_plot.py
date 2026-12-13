# -*- coding: utf-8 -*-
"""
多组配对云雨图（paired raincloud plot，CNS 复现图案例）
--------------------------------------------------------
输入 data/charts/box_violin/多组配对云雨图.xlsx：Sample / TissueA / TissueB / group
  · 每个 group 一个面板；x 轴两个类别 A、B 为配对样本
  · 每组画四件套：小提琴（云）+ 抖动散点（雨）+ 箱线 + 均值±95%CI，配对样本间连灰线
  · 顶部括号内标注配对 t 检验 p 值（平台默认 t_test、不做 log 变换）

版式反解（1748x783 平台截图逐像素标定）：
  · 两组的云雨左右镜像：A 组小提琴压在类别刻度上、箱与雨点朝右；
    B 组雨点朝左、小提琴压在刻度上；均值黑点位于两组之间并连线。
  · 配色 A=#E8BC01、B=#2376C6；连线浅灰；仅保留左侧 y 轴线，无下轴线。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon
from matplotlib.lines import Line2D
from scipy import stats
from scipy.stats import gaussian_kde
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "多组配对云雨图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "多组配对云雨图.xlsx")
cols = [c for c in df.columns if c.startswith("Tissue")]
A, B = cols[0], cols[1]
groups = sorted(df["group"].unique())
COL = {A: "#E8BC01", B: "#2376C6"}

YMIN, YMAX = -0.46, 1.5
POS = {A: 0.0, B: 1.0}
SIDE = {A: +1, B: -1}          # 箱/雨点朝向：A 朝右，B 朝左
D_BOX, D_RAIN, D_MEAN = 0.13, 0.26, 0.33
rng = np.random.default_rng(20261126)

fig, axes = plt.subplots(1, len(groups), figsize=(1.85 * len(groups) + 0.45, 4.5))
if len(groups) == 1:
    axes = [axes]

for ax, g in zip(axes, groups):
    sub = df[df["group"] == g]
    a = sub[A].to_numpy(float)
    b = sub[B].to_numpy(float)
    p = stats.ttest_rel(a, b).pvalue

    # 配对连线（先画，压在点下方）
    ja = rng.normal(0, 0.045, len(a))
    jb = rng.normal(0, 0.045, len(b))
    for i in range(len(a)):
        ax.add_line(Line2D([POS[A] + SIDE[A] * D_RAIN + ja[i],
                            POS[B] + SIDE[B] * D_RAIN + jb[i]],
                           [a[i], b[i]], color="#CFCFCF", lw=0.6, zorder=1))

    for name, v, jit in [(A, a, ja), (B, b, jb)]:
        x0 = POS[name]
        s = SIDE[name]
        col = COL[name]

        # 小提琴（云）
        lo, hi = max(YMIN, v.min() - 0.18), min(YMAX, v.max() + 0.18)
        yy = np.linspace(lo, hi, 300)
        dens = gaussian_kde(v)(yy)
        cut = dens > 0.004 * dens.max()          # 掐掉拖尾，避免小提琴顶满全轴
        yy, dens = yy[cut], dens[cut]
        w = dens / dens.max() * 0.090
        ax.add_patch(Polygon(np.c_[np.r_[x0 + w, (x0 - w)[::-1]],
                                   np.r_[yy, yy[::-1]]], closed=True,
                             fc=col, ec="black", lw=0.7, zorder=2))
        ax.add_line(Line2D([x0, x0], [yy.min(), yy.max()], color="black", lw=0.6, zorder=3))

        # 箱线
        q1, q3 = np.percentile(v, [25, 75])
        bx = x0 + s * (D_BOX - 0.0425)
        ax.add_patch(Rectangle((bx, q1), 0.085, q3 - q1, fc=col, ec="black",
                               lw=0.7, zorder=4))
        ax.add_line(Line2D([bx + 0.0425] * 2, [v.min(), v.max()], color="black",
                           lw=0.7, zorder=3))
        for yv in (v.min(), v.max()):
            ax.add_line(Line2D([bx + 0.015, bx + 0.070], [yv, yv], color="black",
                               lw=0.7, zorder=3))

        # 雨
        ax.scatter(np.full_like(v, x0 + s * D_RAIN) + jit, v, s=11, c=col,
                   edgecolors="none", zorder=5)

        # 均值 ± 95%CI
        m = v.mean()
        ci = stats.sem(v) * stats.t.ppf(0.975, len(v) - 1)
        ax.add_line(Line2D([x0 + s * D_MEAN] * 2, [m - ci, m + ci], color=col,
                           lw=1.6, zorder=6))
        ax.scatter([x0 + s * D_MEAN], [m], s=42, c="black", zorder=7)

    # 均值连线
    ax.add_line(Line2D([POS[A] + D_MEAN, POS[B] - D_MEAN],
                       [a.mean(), b.mean()], color="black", lw=1.0, zorder=6))

    # 括号与 p 值
    yb = 1.38
    ax.add_line(Line2D([POS[A] + D_RAIN, POS[A] + D_RAIN, POS[B] - D_RAIN, POS[B] - D_RAIN],
                       [yb - 0.05, yb, yb, yb - 0.05], color="black", lw=0.7))
    ax.text(0.5, yb + 0.02, f"{p:.4f}", ha="center", va="bottom", fontsize=7.0,
            family="Arial", color="#222222")

    ax.set_xlim(-0.55, 1.55)
    ax.set_ylim(YMIN, YMAX)
    ax.set_xticks([POS[A], POS[B]])
    ax.set_xticklabels([A, B], fontsize=6.2, family="Arial")
    ax.tick_params(axis="x", length=0, pad=2)
    ax.tick_params(axis="y", labelsize=5.6, width=0.6, length=2.5, pad=1.5)
    for lb in ax.get_yticklabels():
        lb.set_family("Arial")
    for sp in ("top", "right", "bottom"):
        ax.spines[sp].set_visible(False)
    ax.spines["left"].set_linewidth(0.7)
    ax.set_yticks(np.arange(-0.3, 1.51, 0.3))

fig.subplots_adjust(left=0.065, right=0.995, top=0.97, bottom=0.06, wspace=0.18)

fig.savefig(OUT / "多组配对云雨图.pdf", facecolor="white")
fig.savefig(OUT / "多组配对云雨图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "多组配对云雨图.png", dpi=(300, 300))
im.save(OUT / "多组配对云雨图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print(df.groupby("group")[cols].agg(["count", "mean"]).round(3).to_string())
print("配对 t 检验：", {int(g): round(stats.ttest_rel(df[df.group == g][A],
                                                    df[df.group == g][B]).pvalue, 4)
                   for g in groups})
print("输出：", OUT)
