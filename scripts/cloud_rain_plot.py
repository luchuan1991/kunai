# -*- coding: utf-8 -*-
"""
云雨图（cloud-rain plot）：核密度 + 箱线 + 蜂群雨点
平台卡片复现（CNS 复现图案例风格）

每行自上而下：密度曲线（填充 α0.72 + 同色描边）→ 基线 → 箱线（填充 α0.8，
中位线实色，须为 1.5IQR 带端帽）→ 一行雨点（蜂群，重叠时向下层叠）。

几何按截图像素反解（行距 = 1）：
  基线在 0；密度峰高 0.45；箱体 0.047~0.227；须线中心 0.137；端帽 0.05~0.223
  雨点中心 0.26，点径 0.05；面板上下各留 0.507 行距
  竖直网格 #E9EDF4、底部轴线灰、y 轴仅短横刻度、无 y 轴标题与 x 轴标题
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import matplotlib.colors as mcolors
from scipy.stats import gaussian_kde
from PIL import Image
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "charts" / "box_violin" / "云雨图.xlsx"
OUT = ROOT / "figures" / "云雨图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(DATA)
COLS = list(df.columns)

COL = {                       # 平台 5 色调色板取自截图图例（#FE2E64/#4000FF/#DF01A5/#04B404/#000000）
    "LPS":       "#FE2E64",
    "LPS+ML133": "#4000FF",
    "LPS+KCl":   "#DF01A5",
}

H_DENS = 0.45                 # 密度峰高（行距 = 1）
BOX_TOP, BOX_BOT = 0.047, 0.227
WHISK_Y = 0.5 * (BOX_TOP + BOX_BOT)
CAP_TOP, CAP_BOT = 0.050, 0.223
RAIN_Y = 0.260
DOT = 0.045                   # 雨点直径
SPACING = 1.0                 # 散点间距（数据单位），平台默认 1
MARGIN = 0.507                # 面板上下留白
SHOW_MEAN = False             # 卡片描述里的红色均值点+连线；平台当前截图未渲染，默认关闭
ALPHA_FILL = 0.72
ALPHA_BOX = 0.80
GRID_C = "#E9EDF4"
AXIS_C = "#9A9A9A"
TICK_C = "#C0C0C0"

XMIN, XMAX = -27.0, 103.0
XTICKS = [-20, 0, 20, 40, 60, 80, 100]

ROWS = COLS
n = len(ROWS)

# 1 行距对应多少磅（用于把「行距单位」的点径换算成 pt²）
_PITCH_PT = (2.33 * 72) / (n - 1 + 2 * MARGIN)
DOT_PT = DOT * _PITCH_PT

FIG_W, FIG_H = 7.50, 2.95
AX_L, AX_B = 1.12 / FIG_W, 0.145   # 左边距 1.12 in 供长标签
AX_W, AX_H = 4.14 / FIG_W, 2.33 / FIG_H
fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")
ax = fig.add_axes([AX_L, AX_B, AX_W, AX_H])

ax.set_xlim(XMIN, XMAX)
ax.set_ylim(n - 1 + MARGIN, -MARGIN)          # y 向下
ax.set_yticks(list(range(n)))
ax.set_yticklabels(ROWS, family="Arial", fontsize=11.5, color="#1A1A1A")
ax.tick_params(axis="y", length=0, pad=8)
ax.set_xticks(XTICKS)
ax.set_xticklabels([f"{t:g}" for t in XTICKS], family="Arial",
                   fontsize=8.2, color="#333333")
ax.tick_params(axis="x", length=0, pad=5)
for sp in ax.spines.values():
    sp.set_visible(False)
ax.set_axisbelow(True)

# 竖直网格
for t in XTICKS:
    ax.add_line(Line2D([t, t], [-MARGIN, n - 1 + MARGIN], color=GRID_C,
                       lw=1.1, zorder=0, solid_capstyle="butt"))
# 底部轴线
ax.add_line(Line2D([XMIN, XMAX], [n - 1 + MARGIN] * 2, color=AXIS_C,
                   lw=0.9, zorder=1, clip_on=False))
# y 轴短刻度
for i in range(n):
    ax.add_line(Line2D([XMIN - 1.3, XMIN], [i, i], color=TICK_C,
                       lw=1.0, zorder=1, clip_on=False))

for i, col in enumerate(ROWS):
    y0 = i
    v = df[col].dropna().to_numpy(float)
    c = COL[col]

    # ---------------------------------------------------------- 密度
    bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=float(bw / np.sqrt(np.var(v, ddof=1))))
    gx = np.linspace(max(v.min() - 3 * bw, XMIN), min(v.max() + 3 * bw, XMAX), 600)
    d = np.asarray(kde(gx)).ravel()
    h = d / d.max() * H_DENS
    ax.fill_between(gx, y0 - h, y0, facecolor=mcolors.to_rgba(c, ALPHA_FILL),
                    edgecolor="none", lw=0, zorder=2)
    ax.plot(gx, y0 - h, color=c, lw=0.9, zorder=2.2, solid_joinstyle="round")

    # ---------------------------------------------------------- 箱线
    q1, med, q3 = np.percentile(v, [25, 50, 75])
    iqr = q3 - q1
    wlo, whi = v.min(), v.max()
    lo = q1 - 1.5 * iqr
    hi = q3 + 1.5 * iqr
    wlo = wlo if wlo >= lo else v[v >= lo].min()
    whi = whi if whi <= hi else v[v <= hi].max()

    ax.add_patch(Rectangle((q1, y0 + BOX_TOP), q3 - q1, BOX_BOT - BOX_TOP,
                           facecolor=mcolors.to_rgba(c, ALPHA_BOX), edgecolor=c,
                           lw=0.65, zorder=3))
    ax.add_line(Line2D([med, med], [y0 + BOX_TOP, y0 + BOX_BOT], color=c,
                       lw=1.4, zorder=3.2))
    ax.add_line(Line2D([wlo, whi], [y0 + WHISK_Y] * 2, color=c, lw=0.8, zorder=3))
    for xw in (wlo, whi):
        ax.add_line(Line2D([xw, xw], [y0 + CAP_TOP, y0 + CAP_BOT], color=c,
                           lw=0.8, zorder=3))

    # ---------------------------------------------------------- 雨点（蜂群）
    order = np.argsort(v, kind="stable")
    vs = v[order]
    bins = np.floor(vs / SPACING).astype(int)
    offs = np.zeros(len(vs))
    for b in np.unique(bins):
        idx = np.where(bins == b)[0]
        for k, ii in enumerate(idx):          # 同箱内向下层叠
            offs[ii] = k * DOT * 0.95
    ax.scatter(vs, y0 + RAIN_Y + offs, s=DOT_PT ** 2,
               c=c, edgecolors="none", zorder=3.4, clip_on=True)

if SHOW_MEAN:
    mx = [df[cc].dropna().mean() for cc in ROWS]
    my = [i + WHISK_Y for i in range(n)]
    ax.plot(mx, my, color="#FF0000", lw=1.0, zorder=5)
    ax.scatter(mx, my, s=22, c="#FF0000", edgecolors="white", linewidths=0.5, zorder=5.1)

handles = [Rectangle((0, 0), 1, 1, facecolor=COL[cc], edgecolor="none")
           for cc in ROWS]
ax.legend(handles, ROWS, loc="center left", bbox_to_anchor=(1.035, 0.52),
          frameon=False, fontsize=9.5, handlelength=1.15, handleheight=0.70,
          labelspacing=0.95, borderpad=0, handletextpad=0.75)

fig.savefig(OUT / "云雨图.pdf", facecolor="white")
fig.savefig(OUT / "云雨图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "云雨图.png", dpi=(300, 300))
im.save(OUT / "云雨图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()
print("size", im.size)

for c in COLS:
    v = df[c].dropna()
    print(f"{c:10s} n={len(v):2d} mean={v.mean():5.1f} med={v.median():5.1f} "
          f"IQR={np.percentile(v,25):.1f}-{np.percentile(v,75):.1f} "
          f"range={v.min():.0f}-{v.max():.0f}")
