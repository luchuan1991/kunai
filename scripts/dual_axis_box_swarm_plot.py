# -*- coding: utf-8 -*-
"""
双轴箱线密度图（左轴 Y1 黄、右轴 Y2 蓝；箱线 + 蜂群散点）
输入：data/charts/box_violin/双轴箱线密度图.xlsx（首列 Y_groups，其余为 x 分类）
输出：figures/双轴箱线密度图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from PIL import Image

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "双轴箱线密度图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "双轴箱线密度图.xlsx")
GCOL = df.columns[0]
CATS = ["T", "HSC", "pDC"]                 # 平台只画前三列
GRPS = list(dict.fromkeys(df[GCOL]))       # Y1 / Y2
STY = {GRPS[0]: dict(fill="#F7D45C", edge="#E8B028", name="Y1", ax="left"),
       GRPS[1]: dict(fill="#7FB2E5", edge="#3C7CBF", name="Y2", ax="right")}

Y1_RANGE = (0, 100)
Y2_RANGE = (0, 10)

BOX_W = 0.080
CAP_W = 0.045
SWARM_W = 0.098          # 蜂群最大半宽（类别单位）
OFF = {GRPS[0]: dict(box=-0.30, pts=-0.155), GRPS[1]: dict(box=0.155, pts=0.30)}

fig = plt.figure(figsize=(6.6, 5.6), facecolor="white")
ax = fig.add_axes([0.085, 0.095, 0.815, 0.855])
ax2 = ax.twinx()
ax.set_xlim(0.4, len(CATS) + 0.6)
ax.set_ylim(*Y1_RANGE)
ax2.set_ylim(*Y2_RANGE)


def swarm(v, width, ylim):
    """按 y 分箱，同箱内左右交替铺开成蜂群"""
    order = np.argsort(v)
    v_sorted = v[order]
    step = (ylim[1] - ylim[0]) * 0.016          # 约一个点高
    bins = np.floor((v_sorted - v_sorted.min()) / step).astype(int)
    offs = np.zeros(len(v_sorted))
    for b in np.unique(bins):
        idx = np.where(bins == b)[0]
        for j, ii in enumerate(idx):
            k = (j + 1) // 2
            offs[ii] = (0 if j == 0 else (k if j % 2 else -k)) * (width / 2.2)
    out = np.zeros(len(v))
    out[order] = np.clip(offs, -width, width)
    return out


for i, cat in enumerate(CATS, start=1):
    for g in GRPS:
        s = STY[g]
        target = ax if s["ax"] == "left" else ax2
        v = df.loc[df[GCOL] == g, cat].dropna().to_numpy(float)

        xb = i + OFF[g]["box"]
        xp = i + OFF[g]["pts"]

        q1, q2, q3 = np.percentile(v, [25, 50, 75])
        iqr = q3 - q1
        lo = max(v.min(), q1 - 1.5 * iqr)
        hi = min(v.max(), q3 + 1.5 * iqr)
        # 须线 + 端帽
        target.add_line(Line2D([xb, xb], [lo, q1], color=s["edge"], lw=0.9, zorder=3))
        target.add_line(Line2D([xb, xb], [q3, hi], color=s["edge"], lw=0.9, zorder=3))
        for yy in (lo, hi):
            target.add_line(Line2D([xb - CAP_W, xb + CAP_W], [yy, yy], color=s["edge"],
                                   lw=0.9, zorder=3))
        # 空心箱体 + 中位线
        target.add_patch(Rectangle((xb - BOX_W / 2, q1), BOX_W, q3 - q1, fc="white",
                                   ec=s["edge"], lw=1.0, zorder=4))
        target.add_line(Line2D([xb - BOX_W / 2, xb + BOX_W / 2], [q2, q2],
                               color=s["edge"], lw=1.3, zorder=5))
        # 蜂群散点
        ylim = Y1_RANGE if s['ax'] == 'left' else Y2_RANGE
        target.scatter(xp + swarm(v, SWARM_W, ylim), v, s=18, facecolor=s["fill"],
                       edgecolor=s["edge"], linewidth=0.4, alpha=0.9, zorder=6)

# ------------------------------------------------------------------ 双轴样式
ax.set_yticks(np.arange(0, 101, 20))
ax.set_yticklabels([f"{t:g}" for t in np.arange(0, 101, 20)],
                   family="Arial", fontsize=7.2, color=STY[GRPS[0]]["edge"])
ax.tick_params(axis="y", length=3, width=0.9, color=STY[GRPS[0]]["edge"], pad=3)
ax.spines["left"].set_color(STY[GRPS[0]]["edge"])
ax.spines["left"].set_linewidth(1.0)
ax.set_ylabel("Y1", family="Arial", fontsize=8.2, color=STY[GRPS[0]]["edge"], labelpad=4)

ax2.set_yticks(np.arange(0, 11, 2))
ax2.set_yticklabels([f"{t:g}" for t in np.arange(0, 11, 2)],
                    family="Arial", fontsize=7.2, color=STY[GRPS[1]]["edge"])
ax2.tick_params(axis="y", length=3, width=0.9, color=STY[GRPS[1]]["edge"], pad=3)
ax2.spines["right"].set_color(STY[GRPS[1]]["edge"])
ax2.spines["right"].set_linewidth(1.0)
ax2.set_ylabel("Y2", family="Arial", fontsize=8.2, color=STY[GRPS[1]]["edge"],
               labelpad=4, rotation=270, va="bottom")

for a in (ax, ax2):
    a.spines["top"].set_visible(False)
ax.spines["bottom"].set_color("#4A4A4A")
ax.spines["bottom"].set_linewidth(0.9)
ax.set_xticks(range(1, len(CATS) + 1))
ax.set_xticklabels(CATS, family="Arial", fontsize=8.0, color="#222222")
ax.tick_params(axis="x", length=3.2, width=0.9, color="#4A4A4A", pad=4)

leg = ax.legend(handles=[Line2D([], [], marker="s", ls="", markersize=7,
                               markerfacecolor=STY[g]["fill"], markeredgecolor=STY[g]["edge"],
                               label=STY[g]["name"]) for g in GRPS],
                title="group", loc="upper left", bbox_to_anchor=(0.855, 1.0),
                frameon=False, fontsize=7.6, title_fontsize=7.8,
                handletextpad=0.4, labelspacing=0.35, borderpad=0.1)
leg.get_title().set_family("Arial")
for t in leg.get_texts():
    t.set_family("Arial")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "双轴箱线密度图.pdf", facecolor="white")
fig.savefig(OUT / "双轴箱线密度图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "双轴箱线密度图.png", dpi=(300, 300))
im.save(OUT / "双轴箱线密度图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for cat in CATS:
    for g in GRPS:
        v = df.loc[df[GCOL] == g, cat].dropna()
        print(f"{cat:4s} {STY[g]['name']} n={len(v):3d} med={v.median():6.2f} "
              f"IQR={np.percentile(v,25):6.2f}-{np.percentile(v,75):6.2f} max={v.max():6.2f}")
