# -*- coding: utf-8 -*-
"""剂量-反应曲线（4PL 模型，分组）平台卡片复现。

数据：data/regression/剂量-反应曲线（4PL模型）.xlsx，56 行；agonist（1e-10~3e-4）、
response（0~412）、treatment（ctr/trt）。
模型：4PL  Y = D + (A - D) / (1 + 10^((logEC50 - x) * B))，x = log10(agonist)。

说明：截图坐标轴为 x∈[-2.5, 0]、y∈[-1.4, 0]，与其展示的 agonist(1e-10~) 和
response(0~412) 不自洽，说明平台内部另做了缩放且无法反推；
本图按数据的真实对数刻度与原始响应值绘制。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy.optimize import curve_fit

XLSX = "data/regression/剂量-反应曲线（4PL模型）.xlsx"
OUT = Path("figures/剂量反应曲线4PL_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

STYLE = {
    "ctr": ("#1B7A8A", "o", "ctr"),
    "trt": ("#7B1FA2", "s", "trt"),
}

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})


def f4(x, A, B, C, D):
    return D + (A - D) / (1.0 + 10 ** ((C - x) * B))


df = pd.read_excel(XLSX)
df["lx"] = np.log10(df["agonist"])

fig, ax = plt.subplots(figsize=(6.0, 5.2), dpi=300)
ax.set_axisbelow(True)

handles, rows = [], []
for grp, sub in df.groupby("treatment"):
    color, marker, label = STYLE[grp]
    x = sub["lx"].to_numpy(float)
    y = sub["response"].to_numpy(float)

    p0 = [y.max(), 1.0, np.median(x), y.min()]
    popt, _ = curve_fit(f4, x, y, p0=p0, maxfev=200000,
                        bounds=([0, -10, x.min() - 2, -500], [2000, 10, x.max() + 2, 500]))

    gx = np.linspace(x.min(), x.max(), 300)
    ax.plot(gx, f4(gx, *popt), color=color, lw=1.6, zorder=3)
    ax.scatter(x, y, s=34, c=color, marker=marker, alpha=0.9,
               edgecolors="none", zorder=4)

    handles.append(Line2D([], [], marker=marker, ls="none", markersize=6,
                          markerfacecolor=color, markeredgecolor="none", label=label))
    rows.append((label, popt, 10 ** popt[2]))

ax.set_xlim(-10.4, -3.2)
ax.set_ylim(-20, 450)
ax.set_xticks(np.arange(-10, -3, 1))
ax.set_yticks(np.arange(0, 401, 100))
ax.set_xlabel("log.agonist", fontsize=11, labelpad=6)
ax.set_ylabel("response", fontsize=11, labelpad=6)
ax.tick_params(axis="both", labelsize=9, length=3.5, width=0.9, pad=4)

for s in ax.spines.values():
    s.set_color("#555555")
    s.set_linewidth(0.9)

ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.02, 0.40),
          frameon=False, fontsize=9, handlelength=0.9,
          handletextpad=0.5, labelspacing=0.6, borderaxespad=0)

fig.subplots_adjust(left=0.115, right=0.84, top=0.965, bottom=0.105)

base = OUT / "剂量反应曲线_4PL分组"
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

for label, p, ec in rows:
    print(f"{label}: A={p[0]:.1f}  B={p[1]:.2f}  logEC50={p[2]:.2f}  D={p[3]:.1f}  EC50={ec:.3e}")
print("saved:", base.with_suffix(".png"))
