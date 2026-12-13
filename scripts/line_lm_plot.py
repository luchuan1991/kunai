# -*- coding: utf-8 -*-
"""折线图 + 线性回归（分组）平台卡片复现。

数据：data/regression/折线图+线性回归.xlsx，20 行（A/B 各 10）× 6 个时间点（0/3/6/12/18/24）。
绘制：每个样本一条细折线（缺测处断开）→ 组内回归 95% 置信带 → 组均值折线（粗线 + 圆点）。
每组的线性回归基于全部 (时间, 值) 观测对，左上角标注方程、R² 与 P。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

XLSX = "data/regression/折线图+线性回归.xlsx"
OUT = Path("figures/折线图线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

STYLE = {
    "A": dict(line="#9C8C82", band="#D3CBC4", dot="#9C8C82"),
    "B": dict(line="#EF6B6B", band="#FF9C9C", dot="#EF6B6B"),
}

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
times = np.array([float(c) for c in df.columns if c != "types"])

fig, ax = plt.subplots(figsize=(6.2, 5.0), dpi=300)
ax.set_axisbelow(True)

handles = []
for grp in ["A", "B"]:
    st = STYLE[grp]
    rows = df[df["types"] == grp]
    vals = rows[times.astype(str).tolist() if False else [str(int(t)) for t in times]]

    # 个体轨迹
    for _, row in vals.iterrows():
        ax.plot(times, row.to_numpy(float), color=st["line"], lw=0.75,
                alpha=0.42, zorder=1)

    # 组内回归（长格式）
    long_t, long_v = [], []
    for t in times:
        col = str(int(t))
        for v in rows[col].dropna().to_numpy(float):
            long_t.append(t)
            long_v.append(v)
    long_t, long_v = np.array(long_t), np.array(long_v)
    X = sm.add_constant(long_t)
    model = sm.OLS(long_v, X).fit()
    b0, b1 = model.params

    gx = np.linspace(0, 24, 120)
    pf = model.get_prediction(sm.add_constant(gx)).summary_frame(alpha=0.05)
    ax.fill_between(gx, pf["mean_ci_lower"], pf["mean_ci_upper"],
                    color=st["band"], alpha=0.62, lw=0, zorder=2)

    means = [rows[str(int(t))].mean() for t in times]
    ax.plot(times, means, color=st["line"], lw=1.9, marker="o", ms=4.0,
            mfc=st["dot"], mec="none", zorder=4)

    handles.append((grp, st["dot"],
                    f"{grp}: y={b1:.4g}*x+{b0:.4g},R2 = {model.rsquared:.4g},"
                    f"P = {model.f_pvalue:.4g}"))

for i, (grp, color, txt) in enumerate(handles):
    ax.text(0.012, 0.985 - i * 0.045, "\u25A0 " + txt, transform=ax.transAxes,
            color=color, fontsize=6.4, ha="left", va="top")

ax.set_xlim(-1.2, 25.2)
ax.set_ylim(0, 2500)
ax.set_xticks([0, 5, 10, 15, 20])
ax.set_yticks(np.arange(0, 2501, 500))
ax.set_yticklabels([f"{int(v):,}" for v in np.arange(0, 2501, 500)])
ax.set_xlabel("X", fontsize=10, labelpad=6)
ax.set_ylabel("Y", fontsize=10, labelpad=6)
ax.tick_params(axis="both", labelsize=8.5, length=3.2, width=0.8, pad=4)

for s in ax.spines.values():
    s.set_color("#666666")
    s.set_linewidth(0.9)

fig.subplots_adjust(left=0.135, right=0.985, top=0.965, bottom=0.115)

base = OUT / "折线图+线性回归_分组"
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

for grp, color, txt in handles:
    print(txt)
print("saved:", base.with_suffix(".png"))
