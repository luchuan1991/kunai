# -*- coding: utf-8 -*-
"""
空心箱线小提琴图（outline violin + hollow box）—— 平台卡片复现
--------------------------------------------------------------
输入 data/charts/box_violin/空心箱线小提琴图.xlsx：Group(A/B) + 若干指标列（TT/PCD/MDF/SDF），允许缺失

版式反解（1764x791 平台截图逐像素标定）：
  · 小提琴只有描边、内部留白（A #DD4AD3、B #4CC66B，线宽 1.4）；
  · 琴内一个空心矩形（Q1~Q3，白底深灰边框），一条贯穿 min~max 的须线，无中位线；
  · 坐标轴为完整矩形框（#434548），仅水平网格（#F3F5F9）；
  · y 轴刻度 = 数据范围外扩后的两端 + 0/20/40/60/80/100，故出现 -9、109 这类非整端点；
    小提琴被画满整个量程，两端被框线切平（平台原样）。
  · x 轴只有一个居中标签（该指标列名），两组小提琴分列 0.25 / 0.75。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "空心箱线小提琴图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "空心箱线小提琴图.xlsx")
GROUPS = ["A", "B"]
COL = {"A": "#DD4AD3", "B": "#4CC66B"}
HALF_W, XPOS = 0.155, {"A": 0.25, "B": 0.75}


def axis_limits(v):
    """平台口径：数据范围外扩约 14% / 10%，取整后作为轴端点"""
    lo, hi = np.nanmin(v), np.nanmax(v)
    rng = hi - lo
    return round(lo - 0.14 * rng), round(hi + 0.10 * rng)


def ticks_for(lo, hi):
    gap = 0.06 * (hi - lo)
    inner = [t for t in (0, 20, 40, 60, 80, 100)
             if lo < t < hi and t - lo > gap and hi - t > gap]
    return [lo] + inner + [hi]


def draw_panel(ax, col):
    sub = df[["Group", col]].dropna()
    allv = sub[col].to_numpy(float)
    lo, hi = axis_limits(allv)
    yy = np.linspace(lo, hi, 400)

    for g in GROUPS:
        v = sub.loc[sub.Group == g, col].to_numpy(float)
        if len(v) < 3:
            continue
        x0 = XPOS[g]
        dens = gaussian_kde(v)(yy)
        w = dens / dens.max() * HALF_W
        ax.add_patch(Polygon(np.c_[np.r_[x0 + w, (x0 - w)[::-1]],
                                   np.r_[yy, yy[::-1]]], closed=True,
                             fill=False, ec=COL[g], lw=1.4, zorder=3))
        q1, q3 = np.percentile(v, [25, 75])
        ax.add_patch(Rectangle((x0 - 0.035, q1), 0.07, q3 - q1, fc="white",
                               ec="#3D3D3D", lw=1.0, zorder=4))
        ax.add_line(Line2D([x0, x0], [v.min(), v.max()], color="#3D3D3D",
                           lw=0.9, zorder=2))

    ax.set_xlim(0, 1)
    ax.set_ylim(lo, hi)
    ax.set_xticks([0.5])
    ax.set_xticklabels([col], fontsize=8.4, fontweight="bold", family="Arial")
    ax.tick_params(axis="x", length=0, pad=6)
    ax.set_yticks(ticks_for(lo, hi))
    ax.tick_params(axis="y", labelsize=7.6, length=0, pad=5, colors="#222222")
    for lb in ax.get_yticklabels():
        lb.set_family("Arial")
    for sp in ax.spines.values():
        sp.set_color("#434548")
        sp.set_linewidth(1.0)
    ax.grid(axis="y", color="#F3F5F9", lw=1.0, zorder=0)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------- 主图（TT）
fig, ax = plt.subplots(figsize=(4.1, 4.3))
fig.subplots_adjust(left=0.13, right=0.97, top=0.97, bottom=0.11)
draw_panel(ax, "TT")
fig.savefig(OUT / "空心箱线小提琴图.pdf", facecolor="white")
fig.savefig(OUT / "空心箱线小提琴图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "空心箱线小提琴图.png", dpi=(300, 300))
im.save(OUT / "空心箱线小提琴图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()
plt.close(fig)

# ---------------------------------------------------------------- 四指标版
cols = [c for c in df.columns if c != "Group"]
fig, axes = plt.subplots(2, 2, figsize=(7.6, 7.4))
for ax, c in zip(axes.ravel(), cols):
    draw_panel(ax, c)
fig.subplots_adjust(left=0.09, right=0.98, top=0.96, bottom=0.07, wspace=0.28, hspace=0.24)
fig.savefig(OUT / "空心箱线小提琴图_四指标.pdf", facecolor="white")
fig.savefig(OUT / "空心箱线小提琴图_四指标.svg", facecolor="white")
tmp = OUT / "_tmp2.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "空心箱线小提琴图_四指标.png", dpi=(300, 300))
im.save(OUT / "空心箱线小提琴图_四指标.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()
plt.close(fig)

print(df.groupby("Group")[cols].agg(["count", "median"]).to_string())
print("输出：", OUT)
for f in sorted(OUT.iterdir()):
    print("  ", f.name, round(f.stat().st_size / 1024, 1), "KB")
