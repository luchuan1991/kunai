"""富集分析气泡图（RichFactor × 通路，气泡大小 = Count，颜色 = −log10 P）平台卡片复现。

数据：data/enrichment/富集气泡图.csv（20 条通路，自平台截图右侧数据表逐行读出；
     通路全名取自图左纵轴标签，表格列宽不足处已按 GO 术语补全）。

版式：左侧纵轴为通路名，横轴 RichFactor（0–0.35，刻度 0.05）；
     气泡半径与 Count 线性相关（r_px ≈ 0.454·Count − 0.09，由截图实测标定）；
     颜色为 −log10(P) 的连续映射（蓝 → 紫 → 红，色带取自平台色条逐行采样）。
"""

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.cm import ScalarMappable
from PIL import Image

mpl.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "font.size": 8,
    "axes.linewidth": 0.8,
    "axes.edgecolor": "#8C8C8C",
    "xtick.direction": "out",
    "ytick.direction": "out",
    "savefig.facecolor": "white",
})

CSV = "data/enrichment/富集气泡图.csv"
OUT = Path("figures/富集气泡图_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

# 平台色条逐行采样（下 → 上：蓝 → 紫 → 红）
CMAP_STOPS = [
    (0.00, "#0D60D9"),
    (0.12, "#335FC3"),
    (0.19, "#5A5DAE"),
    (0.27, "#815B99"),
    (0.35, "#A85B84"),
    (0.42, "#CE596F"),
    (0.50, "#F55859"),
    (0.58, "#F14C4C"),
    (0.65, "#E84040"),
    (0.73, "#DF3333"),
    (0.81, "#D62727"),
    (0.89, "#CC1B1B"),
    (1.00, "#C30F0F"),
]
CMAP = LinearSegmentedColormap.from_list("blue_purple_red", CMAP_STOPS, N=256)

df = pd.read_csv(CSV)
n = len(df)
ypos = np.arange(n)[::-1]                       # 第一行在最上
vmin, vmax = df["log10P"].min(), df["log10P"].max()
norm = Normalize(vmin, vmax)

FIG_W, FIG_H = 8.8, 6.0
AX_L, AX_B, AX_W, AX_H = 0.360, 0.098, 0.375, 0.822

fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=300, facecolor="white")
ax = fig.add_axes([AX_L, AX_B, AX_W, AX_H])

# 平台绘图区宽 323 px、半径 r_px ≈ 0.454·Count − 0.09
PT_PER_PX = AX_W * FIG_W * 72 / 323.0
for i, row in df.iterrows():
    r_px = max(2.2, 0.454 * row["Count"] - 0.09)
    s = (2 * r_px * PT_PER_PX) ** 2
    ax.scatter(row["RichFactor"], ypos[i], s=s, color=CMAP(norm(row["log10P"])),
               alpha=0.80, edgecolors="none", zorder=3)

ax.set_xlim(0, 0.355)
ax.set_ylim(-0.7, n - 0.3)
ax.set_xticks(np.arange(0.05, 0.301, 0.05))
ax.set_xticklabels([f"{v:.2f}" for v in np.arange(0.05, 0.301, 0.05)], fontsize=7.4)
ax.set_yticks(ypos)
ax.set_yticklabels(df["Description"], fontsize=6.8, color="#222222")
ax.tick_params(axis="x", length=3.0, width=0.8, pad=2.5, colors="#333333")
ax.tick_params(axis="y", length=2.5, width=0.8, pad=3.0, colors="#333333")
for sp in ax.spines.values():
    sp.set_color("#8C8C8C")
    sp.set_linewidth(0.8)

ax.set_xlabel("RichFactor", fontsize=8.4, fontweight="bold", labelpad=6)
ax.set_ylabel("Pathway", fontsize=8.4, fontweight="bold", labelpad=8)

# ---------------------------------------------------------------- 大小图例
ax_s = fig.add_axes([0.765, 0.560, 0.085, 0.290])
ax_s.set_xlim(0, 1)
ax_s.set_ylim(0, 1)
ax_s.axis("off")
ax_s.text(0.0, 1.06, "Number", fontsize=7.2, fontweight="bold", ha="left",
          va="bottom", color="#222222")
counts = [4, 8, 12, 16, 20]
for k, c in enumerate(counts):
    yy = 0.90 - k * 0.185
    r_px = max(2.2, 0.454 * c - 0.09)
    s = (2 * r_px * PT_PER_PX) ** 2
    ax_s.scatter(0.16, yy, s=s, color="#6E6E6E", alpha=0.95,
                 edgecolors="none", clip_on=False)
    ax_s.text(0.52, yy, str(c), fontsize=7.0, va="center", ha="left",
              color="#222222")

# ---------------------------------------------------------------- 色条
cax = fig.add_axes([0.872, 0.200, 0.026, 0.330])
cb = fig.colorbar(ScalarMappable(norm=norm, cmap=CMAP), cax=cax,
                  ticks=np.arange(6, 12, 1))
cb.outline.set_edgecolor("#8C8C8C")
cb.outline.set_linewidth(0.6)
cb.ax.tick_params(labelsize=7.0, length=0, pad=4, colors="#222222")
cb.ax.set_title("-log10Pvalue", fontsize=7.2, fontweight="bold", pad=6,
                color="#222222")

# ---------------------------------------------------------------- 导出
base = OUT / "富集气泡图_RichFactor"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))
fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
            pil_kwargs={"compression": "tiff_lzw"})
for ext in ("png", "tif"):
    p = base.with_suffix("." + ext)
    im = Image.open(p).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(p, dpi=(300, 300))
plt.close(fig)

print(f"saved: {base.with_suffix('.png')}")
print(f"−log10(P) 范围 {vmin:.2f}–{vmax:.2f}；RichFactor {df.RichFactor.min():.4f}–"
      f"{df.RichFactor.max():.4f}；Count {df.Count.min()}–{df.Count.max()}")
print(df[["Description", "RichFactor", "pvalue", "Count", "log10P"]]
      .to_string(index=False))
