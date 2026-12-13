# -*- coding: utf-8 -*-
"""差异校准曲线（两组校准曲线）平台卡片复现。

数据：data/prediction_model/差异校准曲线.xlsx，189 行（birthwt 早产低体重数据）；分组列 = smoke（第6列）。
做法：以 age/lwt/race/ptl/ht/ui/ftv 拟合 logistic 模型得到预测概率，
按 smoke 分组、每组按预测概率 5 等分位切分，计算各区间平均预测值与实际发生率，
误差棒为比例的 Wilson 95% 置信区间，黑色虚线为 45° 理想校准线。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from matplotlib.lines import Line2D

XLSX = "data/prediction_model/差异校准曲线.xlsx"
OUT = Path("figures/差异校准曲线_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

FEATS = ["age", "lwt", "race", "ptl", "ht", "ui", "ftv"]
GROUPS = [("nonsmoker", "#E8607A"), ("smoker", "#3B5BC8")]

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z ** 2 / n
    c = p + z ** 2 / (2 * n)
    h = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2))
    return (c - h) / d, (c + h) / d


df = pd.read_excel(XLSX)
X = sm.add_constant(df[FEATS])
model = sm.Logit(df["low"], X).fit(disp=0)
df["p"] = model.predict(X)

fig, ax = plt.subplots(figsize=(6.4, 4.6), dpi=300)
ax.set_axisbelow(True)

ax.plot([0, 0.85], [0, 0.85], color="#333333", lw=0.8, ls=(0, (3, 3)), zorder=1)

rows = []
for grp, color in GROUPS:
    sub = df[df["smoke"] == grp].copy()
    sub["bin"] = pd.qcut(sub["p"], 5, labels=False, duplicates="drop")
    agg = sub.groupby("bin").agg(n=("low", "size"), pred=("p", "mean"),
                                 obs=("low", "sum"))
    agg["rate"] = agg["obs"] / agg["n"]
    lo, hi = zip(*[wilson(int(k), int(n)) for k, n in zip(agg["obs"], agg["n"])])

    ax.errorbar(agg["pred"], agg["rate"],
                yerr=[agg["rate"] - np.array(lo), np.array(hi) - agg["rate"]],
                fmt="none", ecolor=color, elinewidth=0.9, capsize=2.4,
                capthick=0.9, alpha=0.9, zorder=3)
    ax.plot(agg["pred"], agg["rate"], color=color, lw=1.1, marker="o",
            ms=3.4, mfc=color, mec="none", alpha=0.95, zorder=4)
    rows.append((grp, agg))

ax.set_xlim(0, 0.7)
ax.set_ylim(0, 0.85)
ax.set_xticks(np.arange(0, 0.71, 0.1))
ax.set_yticks(np.arange(0, 0.81, 0.2))
ax.set_xlabel("Predicted probability", fontsize=9, labelpad=6)
ax.set_ylabel("Observed probability", fontsize=9, labelpad=6)
ax.tick_params(axis="both", labelsize=7.5, length=3, width=0.8, pad=3)

for s in ax.spines.values():
    s.set_color("#666666")
    s.set_linewidth(0.9)

handles = [Line2D([], [], marker="o", ls="none", markersize=4.5,
                  markerfacecolor=c, markeredgecolor="none", label=g)
           for g, c in GROUPS]
ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.015, 0.50),
          frameon=False, fontsize=7.5, handlelength=0.7, handletextpad=0.45,
          labelspacing=0.5, borderaxespad=0)

fig.subplots_adjust(left=0.105, right=0.88, top=0.965, bottom=0.125)

base = OUT / "差异校准曲线_两组"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))
fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
            pil_kwargs={"compression": "tiff_lzw"})

from PIL import Image
for ext in ("png", "tif"):
    path = base.with_suffix("." + ext)
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(path, dpi=(300, 300))

for grp, agg in rows:
    print(grp)
    print(agg.round(3).to_string())
print("saved:", base.with_suffix(".png"))
