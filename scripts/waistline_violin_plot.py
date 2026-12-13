# -*- coding: utf-8 -*-
"""
腰线小提琴图（violin + 中位线，Meta Omics+NC 复现案例）
--------------------------------------------------------
输入 data/charts/box_violin/腰线小提琴图.xlsx：分面名 / 二级分组（TN、HC）/ 数值
  · 每个分面一个面板，2×2 排列；每个分面两组小提琴，用中位线替代箱线
  · 顶部括号标注组间检验结果：p≥0.05 写 ns，否则写 p 值

版式反解（1741x777 平台截图逐像素标定）：
  · 小提琴无描边、纯色填充（TN #E3948F、HC #B998B6），中位线深灰贯穿该高度的琴身；
  · 只保留左侧 y 轴（浅灰），无下轴线、无刻度短线；y 轴标题为第三列列名，加粗竖排；
  · 括号左腿起于左组最大值上方，右腿止于右组最大值上方，横杠再高 0.3 个量程。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MaxNLocator
from scipy.stats import gaussian_kde, ttest_ind, mannwhitneyu
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "腰线小提琴图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "腰线小提琴图.xlsx")
fac_col, grp_col, val_col = df.columns[0], df.columns[1], df.columns[2]
GROUPS = ["TN", "HC"]
COL = {"TN": "#E3948F", "HC": "#B998B6"}
ORDER = ["Thalamus", "Left insula", "Right middle gyrus", "Left middle gyrus"]
ORDER = [f for f in ORDER if f in set(df[fac_col])] + \
        [f for f in dict.fromkeys(df[fac_col]) if f not in ORDER]

HALF_W = 0.30          # 小提琴半宽（类别间距的倍数）
METHOD = "t"           # t 或 wilcox

fig, axes = plt.subplots(2, 2, figsize=(7.4, 5.7))
axes = axes.ravel()

for ax, fac in zip(axes, ORDER):
    sub = df[df[fac_col] == fac]
    data = {g: sub.loc[sub[grp_col] == g, val_col].dropna().to_numpy(float) for g in GROUPS}
    allv = np.concatenate([data[g] for g in GROUPS])
    lo, hi = allv.min(), allv.max()
    pad = (hi - lo) * 0.15
    ymin, ymax = lo - pad, hi + pad * 3.2

    curves = {}
    for g in GROUPS:
        v = data[g]
        rng0 = hi - lo
        yy = np.linspace(lo - 1.2 * rng0, hi + 0.6 * rng0, 500)
        dens = gaussian_kde(v)(yy)
        keep = dens > 0.006 * dens.max()
        curves[g] = (yy[keep], dens[keep] / dens.max() * HALF_W)

    vlo = min(c[0].min() for c in curves.values())
    vhi = max(c[0].max() for c in curves.values())
    rng = (vhi - vlo)
    ymin, ymax = vlo - 0.03 * rng, None
    top = max(data["TN"].max(), data["HC"].max())
    bar = top + (vhi - vlo) * 0.13
    ymax = bar + (vhi - vlo) * 0.12

    for k, g in enumerate(GROUPS):
        yy, w = curves[g]
        ax.add_patch(Polygon(np.c_[np.r_[k + w, (k - w)[::-1]], np.r_[yy, yy[::-1]]],
                             closed=True, fc=COL[g], ec="none", zorder=2))
        med = np.median(data[g])
        wm = np.interp(med, yy, w)
        ax.add_line(Line2D([k - wm, k + wm], [med, med], color="#3D3D3D", lw=1.1, zorder=3))

    # 括号
    ax.add_line(Line2D([0, 0, 1, 1],
                       [data["TN"].max() + rng * 0.02, bar, bar,
                        data["HC"].max() + rng * 0.02],
                       color="#3D3D3D", lw=0.9))
    p = (ttest_ind(data["TN"], data["HC"]).pvalue if METHOD == "t"
         else mannwhitneyu(data["TN"], data["HC"]).pvalue)
    ax.text(0.5, bar + rng * 0.015, "ns" if p >= 0.05 else f"{p:.3f}",
            ha="center", va="bottom", fontsize=6.6, family="Arial", color="#222222")

    ax.set_xlim(-0.62, 1.62)
    ax.set_ylim(ymin, ymax)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xticks([0, 1])
    ax.set_xticklabels(GROUPS, fontsize=7.2, family="Arial")
    ax.tick_params(axis="x", length=0, pad=3)
    ax.tick_params(axis="y", labelsize=6.4, width=0.7, length=2.6, colors="#444444", pad=1.5)
    for lb in ax.get_yticklabels():
        lb.set_family("Arial")
    for sp in ("top", "right", "bottom"):
        ax.spines[sp].set_visible(False)
    ax.spines["left"].set_color("#8C8C8C")
    ax.spines["left"].set_linewidth(0.8)
    ax.set_title(fac, fontsize=8.2, fontweight="bold", family="Arial", pad=6)
    ax.set_ylabel(val_col, fontsize=7.6, fontweight="bold", family="Arial", labelpad=4)

fig.subplots_adjust(left=0.075, right=0.985, top=0.93, bottom=0.07, wspace=0.34, hspace=0.45)

fig.savefig(OUT / "腰线小提琴图.pdf", facecolor="white")
fig.savefig(OUT / "腰线小提琴图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "腰线小提琴图.png", dpi=(300, 300))
im.save(OUT / "腰线小提琴图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

rows = []
for fac in ORDER:
    sub = df[df[fac_col] == fac]
    a = sub.loc[sub[grp_col] == "TN", val_col].dropna()
    b = sub.loc[sub[grp_col] == "HC", val_col].dropna()
    rows.append([fac, len(a), len(b), round(a.median(), 2), round(b.median(), 2),
                 round(ttest_ind(a, b).pvalue, 4), round(mannwhitneyu(a, b).pvalue, 4)])
print(pd.DataFrame(rows, columns=["分面", "n_TN", "n_HC", "中位_TN", "中位_HC",
                                  "t 检验 p", "Wilcoxon p"]).to_string(index=False))
print("输出：", OUT)
