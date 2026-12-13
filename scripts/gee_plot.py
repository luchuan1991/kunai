# -*- coding: utf-8 -*-
"""广义估计方程（GEE）结果图 平台卡片复现。

数据：data/regression/广义估计方程（GEE）.xlsx，503 行；name 为个体编号，同一 name 的重复测量按行序编号为 times。
绘制：各组各时刻的均值折线 + 误差棒（mean ± SD），左上标注 GEE 模型中分组项的 Wald P 值。
横坐标按参数上限设为 8，只呈现 1—7 次测量（与平台演示一致；本地数据另有 9 个个体测到 8—12 次，n≤7 未绘制）。
模型：Gaussian GEE，result ~ group + times，exchangeable 工作相关结构。
"""

from pathlib import Path

import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from matplotlib.lines import Line2D

warnings.filterwarnings("ignore")

XLSX = "data/regression/广义估计方程（GEE）.xlsx"
OUT = Path("figures/GEE分析_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_CONTROL = "#0000FF"
C_TUMOR = "#FF0000"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 1.0,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
df["times"] = df.groupby("name").cumcount() + 1

# GEE：分组项 Wald 检验
gee = sm.GEE.from_formula(
    "result ~ C(group) + times", groups="name", data=df,
    cov_struct=sm.cov_struct.Exchangeable(),
).fit()
p_group = float(gee.pvalues["C(group)[T.TUMOR]"])

fig, ax = plt.subplots(figsize=(7.2, 5.6), dpi=300)
ax.set_axisbelow(True)

for grp, color in [("Control", C_CONTROL), ("TUMOR", C_TUMOR)]:
    sub = df[df["group"] == grp]
    agg = sub.groupby("times")["result"].agg(["mean", "std", "count"]).reset_index()
    agg = agg[agg["times"] <= 7]
    m = agg["mean"].to_numpy()
    sd = agg["std"].to_numpy()
    t = agg["times"].to_numpy()

    ax.errorbar(t, m, yerr=sd, fmt="none", ecolor=color, elinewidth=1.0,
                capsize=3.2, capthick=1.0, zorder=2)
    ax.plot(t, m, color=color, lw=1.6, marker="o", ms=4.2,
            markerfacecolor=color, markeredgecolor=color, zorder=3)

ax.text(0.025, 0.965, f"P={p_group:.4f}", transform=ax.transAxes,
        fontsize=8.2, ha="left", va="top", color="#222222")

ax.set_xlim(0, 8)
ax.set_ylim(0, 70)
ax.set_xticks(range(0, 8))
ax.set_yticks(np.arange(0, 71, 10))
ax.set_xlabel("Times", fontsize=10.5, labelpad=5)
ax.set_ylabel("PCL", fontsize=10.5, labelpad=5)
ax.tick_params(axis="both", labelsize=9, length=3.5, width=0.9, color="#555555", pad=4)

for s in ax.spines.values():
    s.set_color("#8C8C8C")
    s.set_linewidth(0.9)

handles = [Line2D([], [], marker="s", ls="none", markersize=7,
                  markerfacecolor=c, markeredgecolor="none", label=g)
           for g, c in [("Control", C_CONTROL), ("TUMOR", C_TUMOR)]]
ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.015, 0.50),
          frameon=False, fontsize=8.5, handlelength=0.6,
          handletextpad=0.5, labelspacing=0.5, borderaxespad=0)

fig.subplots_adjust(left=0.105, right=0.815, top=0.965, bottom=0.115)

base = OUT / "广义估计方程_分组趋势"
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

print(f"GEE 分组项 P = {p_group:.4f}   coef = {gee.params['C(group)[T.TUMOR]']:.3f}")
print(df.groupby(["group", "times"])["result"].agg(["mean", "std", "count"]).head(16).round(1).to_string())
print("saved:", base.with_suffix(".png"))
