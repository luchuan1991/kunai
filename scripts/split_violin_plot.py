# -*- coding: utf-8 -*-
"""
分半小提琴图（split violin by sex）—— Nature Communications 复现案例
--------------------------------------------------------------------
输入 data/charts/box_violin/分半小提琴图.xlsx：首列性别（取前两个分类），其后每列一个细胞类型

版式反解（1752x771 平台截图逐像素标定）：
  · 每个类别一对半小提琴：左半 Female #FF4CFF、右半 Male #FFA64C，中间留 ~0.02 缝隙，
    无描边；每半内侧一条深色误差棒（均值±标准差，带端帽）+ 圆点；
  · 顶部每个类别标 ns / * / ** / ***（独立样本 t 检验）；
  · 完整矩形框 + 水平浅灰网格；y 刻度为“端点 + 0/30/60/90”混合，端点即小提琴延伸范围。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, Patch
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde, ttest_ind
from PIL import Image
import colorsys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "分半小提琴图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "分半小提琴图.xlsx")
sex_col = df.columns[0]
cats = list(df.columns[1:])
sexes = list(dict.fromkeys(df[sex_col].dropna()))[:2]      # 只取前两个分类
COL = {sexes[0]: "#FF4CFF", sexes[1]: "#FFA64C"}


def darken(hexc, k=0.24):
    r, g, b = [int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, l * k, s)
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


DARK = {k: darken(v) for k, v in COL.items()}

# 轴范围：先按各小提琴密度降到 2% 处求并集，再留少量余量
allv = df[cats].to_numpy(float)
lo, hi = np.nanmin(allv), np.nanmax(allv)
R = hi - lo
wide = np.linspace(lo - 0.35 * R, hi + 0.35 * R, 800)
ends = []
for cat in cats:
    for sex in sexes:
        v = df.loc[df[sex_col] == sex, cat].dropna().to_numpy(float)
        if len(v) < 2:
            continue
        d = gaussian_kde(v)(wide)
        ok = wide[d > 0.02 * d.max()]
        ends.append((ok.min(), ok.max()))
YMIN = np.floor(min(e[0] for e in ends) - 0.02 * R)
YMAX = np.ceil(max(e[1] for e in ends) + 0.02 * R)

fig, ax = plt.subplots(figsize=(5.6, 4.4))
fig.subplots_adjust(left=0.10, right=0.98, top=0.90, bottom=0.10)

HALF_W = 0.44
GAP = 0.012
D_BAR = 0.065

for i, cat in enumerate(cats, start=1):
    violin_top = 0
    for k, sex in enumerate(sexes):
        v = df.loc[df[sex_col] == sex, cat].dropna().to_numpy(float)
        if len(v) < 2:
            continue
        yy = np.linspace(lo - 0.35 * R, hi + 0.35 * R, 800)
        dens = gaussian_kde(v)(yy)
        keep = (yy >= YMIN) & (yy <= YMAX) & (dens > 0.02 * dens.max())
        yy, dens = yy[keep], dens[keep]
        w = dens / dens.max() * HALF_W
        sign = -1 if k == 0 else +1
        xin = i + sign * GAP
        xx = xin + sign * w
        ax.add_patch(Polygon(np.c_[np.r_[i + sign * w, np.full_like(xx, xin)[::-1]],
                                   np.r_[yy, yy[::-1]]], closed=True,
                             fc=COL[sex], ec="none", zorder=2))
        m, sd = v.mean(), v.std(ddof=1)
        xb = i + sign * D_BAR
        ax.add_line(Line2D([xb, xb], [m - sd, m + sd], color=DARK[sex], lw=1.1, zorder=4))
        for yv in (m - sd, m + sd):
            ax.add_line(Line2D([xb - 0.03, xb + 0.03], [yv, yv], color=DARK[sex], lw=0.9, zorder=4))
        ax.scatter([xb], [m], s=9, c=DARK[sex], zorder=5)

    a = df.loc[df[sex_col] == sexes[0], cat].dropna()
    b = df.loc[df[sex_col] == sexes[1], cat].dropna()
    p = ttest_ind(a, b).pvalue
    lab = "ns" if p >= 0.05 else "***" if p < 0.001 else "**" if p < 0.01 else "*"
    ax.text(i, YMAX - 0.02 * (YMAX - YMIN), lab, ha="center", va="top",
            fontsize=7.6, family="Arial", color="#333333")

ax.set_xlim(0.4, len(cats) + 0.6)
ax.set_ylim(YMIN, YMAX)
ax.set_xticks(range(1, len(cats) + 1))
ax.set_xticklabels(cats, fontsize=7.8, family="Arial")
ticks = [YMIN] + [t for t in (0, 30, 60, 90, 120) if YMIN + 0.06 * (YMAX - YMIN) < t < YMAX - 0.06 * (YMAX - YMIN)] + [YMAX]
ax.set_yticks(ticks)
ax.tick_params(labelsize=7.4, width=0.8, length=3, colors="#333333", pad=2)
for lb in ax.get_yticklabels():
    lb.set_family("Arial")
ax.grid(axis="y", color="#E8E8E8", lw=0.8, zorder=0)
ax.set_axisbelow(True)
for sp in ax.spines.values():
    sp.set_color("#3E3E41")
    sp.set_linewidth(0.9)

handles = [Patch(fc=COL[s], ec="none", label=s) for s in sexes]
ax.legend(handles=handles, loc="upper right", bbox_to_anchor=(1.0, 1.10),
          ncol=2, frameon=False, handlelength=0.9, handleheight=0.9,
          columnspacing=0.8, fontsize=7.6, handletextpad=0.35)

fig.savefig(OUT / "分半小提琴图.pdf", facecolor="white")
fig.savefig(OUT / "分半小提琴图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "分半小提琴图.png", dpi=(300, 300))
im.save(OUT / "分半小提琴图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print(df.groupby(sex_col)[cats].agg(["count", "mean"]).round(1).to_string())
rows = []
for cat in cats:
    a = df.loc[df[sex_col] == sexes[0], cat].dropna()
    b = df.loc[df[sex_col] == sexes[1], cat].dropna()
    rows.append([cat, len(a), len(b), round(a.mean(), 1), round(b.mean(), 1), round(ttest_ind(a, b).pvalue, 4)])
print(pd.DataFrame(rows, columns=["类别", "n_" + sexes[0], "n_" + sexes[1],
                                  "均值_" + sexes[0], "均值_" + sexes[1], "t 检验 p"]).to_string(index=False))
print("y 轴范围", YMIN, YMAX, "刻度", ticks)
print("输出：", OUT)
