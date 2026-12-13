# -*- coding: utf-8 -*-
"""
趋势小提琴图（分面小提琴 + 中位数趋势线）—— 平台卡片复现
----------------------------------------------------------
输入 data/charts/box_violin/趋势小提琴图.xlsx：name（分面）+ 5 个分组列 Head_Mac0–4，长表、允许缺失

版式反解（1764x781 平台截图逐像素标定）：
  · 每个分面 5 个小提琴（按列顺序：褐 #D6A276、紫 #9E2CB1、蓝 #7982D8、
    粉 #F1CACF、青 #91BCB6），实心填充 + 黑描边；
  · 琴内一个细长箱线（1.5 IQR 须带帽、无填充）+ 黑点抖动散点；
  · 黑色细线把 5 个中位数连起来 —— 即“趋势线”；分面标题加粗居中；
  · x 轴无刻度标签（分组由颜色/图例区分），y 轴仅 0/50/100 与端点。

说明：平台按 2 列排布、每面各自 y 量程；本图 6 个分面全部输出（3 行×2 列），
并统一 y 量程，便于跨分面比较趋势高低。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Patch
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "趋势小提琴图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "趋势小提琴图.xlsx")
facets = list(dict.fromkeys(df["name"]))
groups = list(df.columns[1:])
COL = dict(zip(groups, ["#D6A276", "#9E2CB1", "#7982D8", "#F1CACF", "#91BCB6"]))
rng = np.random.default_rng(20261126)

lo = np.nanmin(df[groups].to_numpy())
hi = np.nanmax(df[groups].to_numpy())
YMIN, YMAX = lo - 21.0, hi + 21.0   # 留足空间让琴身自然收尖

ncol = 2
nrow = int(np.ceil(len(facets) / ncol))
fig, axes = plt.subplots(nrow, ncol, figsize=(3.4 * ncol, 2.55 * nrow),
                         sharex=False, sharey=True)
axes = np.atleast_1d(axes).ravel()

for ax, fac in zip(axes, facets):
    sub = df[df["name"] == fac]
    meds = []
    for k, g in enumerate(groups, start=1):
        v = sub[g].dropna().to_numpy(float)
        if len(v) < 2:
            meds.append(np.nan)
            continue
        yy = np.linspace(YMIN - 10, YMAX + 10, 400)
        dens = gaussian_kde(v)(yy)
        keep = (yy >= YMIN) & (yy <= YMAX)
        yy, dens = yy[keep], dens[keep]
        w = dens / dens.max() * 0.38
        ax.add_patch(Polygon(np.c_[np.r_[k + w, (k - w)[::-1]], np.r_[yy, yy[::-1]]],
                             closed=True, fc=COL[g], ec="black", lw=0.8, zorder=2))

        q1, md, q3 = np.percentile(v, [25, 50, 75])
        iqr = q3 - q1
        wlo, whi = max(v.min(), q1 - 1.5 * iqr), min(v.max(), q3 + 1.5 * iqr)
        ax.add_patch(plt.Rectangle((k - 0.055, q1), 0.11, q3 - q1, fc="none",
                                   ec="black", lw=0.8, zorder=4))
        ax.add_line(Line2D([k, k], [wlo, q1], color="black", lw=0.8, zorder=4))
        ax.add_line(Line2D([k, k], [q3, whi], color="black", lw=0.8, zorder=4))
        for yv in (wlo, whi):
            ax.add_line(Line2D([k - 0.045, k + 0.045], [yv, yv], color="black", lw=0.8, zorder=4))
        ax.add_line(Line2D([k - 0.055, k + 0.055], [md, md], color="black", lw=2.2, zorder=5))
        meds.append(md)

        ax.scatter(np.full_like(v, k) + rng.normal(0, 0.055, len(v)), v,
                   s=9, c="black", edgecolors="none", alpha=0.85, zorder=6)

    ax.plot(range(1, len(groups) + 1), meds, color="black", lw=1.2, zorder=7,
            solid_capstyle="round")
    ax.set_title(fac, fontsize=8.6, fontweight="bold", family="Arial", pad=3)
    ax.set_xlim(0.35, len(groups) + 0.65)
    ax.set_ylim(YMIN, YMAX)
    ax.set_xticks([])
    ax.set_yticks([0, 50, 100])
    ax.tick_params(axis="y", labelsize=7, width=0.8, length=3, colors="#333333")
    for lb in ax.get_yticklabels():
        lb.set_family("Arial")
    for sp in ax.spines.values():
        sp.set_color("#333333")
        sp.set_linewidth(0.9)

for ax in axes[len(facets):]:
    ax.set_visible(False)

handles = [Patch(fc=COL[g], ec="black", lw=0.6, label=g) for g in groups]
fig.legend(handles=handles, loc="lower center", ncol=len(groups), frameon=False,
           bbox_to_anchor=(0.5, 0.005), handlelength=1.0, handleheight=1.0,
           columnspacing=1.6, fontsize=8)
fig.subplots_adjust(left=0.075, right=0.985, top=0.955, bottom=0.075,
                    wspace=0.12, hspace=0.22)

fig.savefig(OUT / "趋势小提琴图.pdf", facecolor="white")
fig.savefig(OUT / "趋势小提琴图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "趋势小提琴图.png", dpi=(300, 300))
im.save(OUT / "趋势小提琴图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("分面", len(facets), facets)
print(df.groupby("name")[groups].median().round(1).to_string())
print("输出：", OUT)
