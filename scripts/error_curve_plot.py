"""误差曲线图（Nature Communications 复现案例）平台卡片复现。

宽数据：第 1 列分组（4 μM / 2 μM / 1 μM / 0.5 μM / 0.25 μM / EtOH），
第 2—10 列为 x = 1…9（log2 浓度），每格 3 次重复。
误差棒取标准误 SE = SD / sqrt(n)；拟合曲线为 loess（local quadratic，
span = 0.75，即 R 的 loess 默认值），拟合对象是各组在各 x 上的均值。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

XLSX = "data/charts/bar/误差曲线图.xlsx"
OUT = Path("figures/误差曲线图_平台复现")
ALPHA = 0.5

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 8,
    "axes.linewidth": 0.8,
    "xtick.direction": "out",
    "ytick.direction": "out",
})

STYLE = {
    "4 μM":    ("#0000FF", "o", 5.0),
    "2 μM":    ("#FF0000", "s", 4.6),
    "1 μM":    ("#00DFD7", "o", 5.4),
    "0.5 μM":  ("#C7297F", "^", 5.2),
    "0.25 μM": ("#C7431B", "D", 4.4),
    "EtOH":    ("#9BD935", "o", 3.4),
}


def loess(x, y, grid, span=0.75, deg=2):
    """局部多项式回归（tricube 权重），与 R loess(span, degree) 口径一致。"""
    n = len(x)
    out = []
    for g in grid:
        dist = np.abs(x - g)
        h = np.sort(dist)[min(n - 1, int(np.ceil(span * n)) - 1)]
        w = (1 - (dist / (h * 1.0001)) ** 3) ** 3
        keep = w > 0
        A = np.column_stack([(x[keep] - g) ** j for j in range(deg + 1)])
        W = w[keep]
        beta = np.linalg.lstsq(A * W[:, None], y[keep] * W, rcond=None)[0]
        out.append(beta[0])
    return np.array(out)


df = pd.read_excel(XLSX)
groups = list(dict.fromkeys(df["group"]))
xs = np.arange(1, 10, dtype=float)
grid = np.linspace(1, 9, 121)

fig = plt.figure(figsize=(5.60, 4.60), dpi=300, facecolor="white")
ax = fig.add_axes([0.110, 0.250, 0.870, 0.730])

for g in groups:
    color, marker, ms = STYLE[g]
    vals = df[df["group"] == g].iloc[:, 1:10].to_numpy(float)
    mean = vals.mean(0)
    se = vals.std(0, ddof=1) / np.sqrt(vals.shape[0])

    ax.errorbar(xs, mean, yerr=se, fmt="none", ecolor=color, elinewidth=0.8,
                capsize=2.2, capthick=0.8, alpha=ALPHA, zorder=2)
    ax.plot(xs, mean, ls="none", marker=marker, ms=ms, color=color,
            alpha=ALPHA, markeredgecolor="none", zorder=3)
    ax.plot(grid, loess(xs, mean, grid), color=color, lw=1.5,
            alpha=ALPHA, zorder=4, solid_capstyle="round")

    print(f"{g:8s} mean={np.round(mean, 1)}")
    print(f"{'':8s} se  ={np.round(se, 2)}")

ax.set_xlim(0, 10)
ax.set_ylim(0, 120)
ax.set_xticks([2, 4, 6, 8])
ax.set_yticks(np.arange(0, 121, 20))
ax.set_yticklabels(["0", "20", "40", "60", "80", "100", "120"])
ax.tick_params(labelsize=7.5, length=2.8, width=0.8, pad=3)
ax.set_xlabel("log2(Lovastatin(µM))", fontsize=9, labelpad=4)
ax.set_ylabel("Cell viability(%)", fontsize=9, labelpad=4)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#333333")
    ax.spines[s].set_linewidth(0.9)

handles = [Line2D([], [], color=STYLE[g][0], marker=STYLE[g][1], lw=1.4,
                  ms=STYLE[g][2], alpha=ALPHA, markeredgecolor="none",
                  label=g) for g in groups]
ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.135),
          ncol=6, frameon=False, fontsize=7.2, handlelength=1.5,
          handletextpad=0.35, columnspacing=1.05, borderaxespad=0)

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "误差曲线图_分组loess拟合"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))
fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
            pil_kwargs={"compression": "tiff_lzw"})

from PIL import Image
for ext in ("png", "tif"):
    f = base.with_suffix("." + ext)
    im = Image.open(f).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(f, dpi=(300, 300))
print("saved:", base.with_suffix(".png"))
