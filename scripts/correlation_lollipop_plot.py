"""相关性棒棒糖图（免疫细胞与目标基因的相关性）平台卡片复现。

数据：data/correlation_network/相关性棒棒糖图.xlsx，19 行（Cells / cor / pvalue），按 cor 由正到负排列。

编码：
  · 棍棒：从 0 到 cor，方向表示正负；
  · 球直径：d ≈ 6.5 + 28·|cor|（px，按平台截图逐点标定）；
  · 球颜色：p 值五档 —— [0,0.2) 深绿、[0.2,0.4) 亮绿、[0.4,0.6) 橙、
    [0.6,0.8) 粉、[0.8,1] 黄；
  · 右侧 p 值文字：p<0.05 标红，否则黑色（与球颜色是两套编码）。
"""

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Rectangle
from PIL import Image

mpl.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "font.size": 7.5,
    "axes.linewidth": 0.8,
    "savefig.facecolor": "white",
})

XLSX = "data/correlation_network/相关性棒棒糖图.xlsx"
OUT = Path("figures/相关性棒棒糖图_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

P_BINS = [(0.0, 0.2, "#006400"), (0.2, 0.4, "#32CC33"),
          (0.4, 0.6, "#FDA300"), (0.6, 0.8, "#FEBFCA"),
          (0.8, 1.0, "#FCD600")]
STRIPE = "#F4F4F4"

df = pd.read_excel(XLSX)
df = df.rename(columns={df.columns[0]: "Cells", df.columns[1]: "cor",
                        df.columns[2]: "pvalue"})
n = len(df)
ypos = np.arange(n)[::-1]


def p_color(p):
    for lo, hi, c in P_BINS:
        if lo <= p < hi or (hi == 1.0 and p >= 0.8):
            return c
    return P_BINS[-1][2]


FIG_W, FIG_H = 7.6, 5.8
AX_L, AX_B, AX_W, AX_H = 0.243, 0.098, 0.395, 0.822

fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=300, facecolor="white")
ax = fig.add_axes([AX_L, AX_B, AX_W, AX_H])

ax.set_xlim(-0.4, 0.4)
ax.set_ylim(-0.7, n - 0.3)
ax.set_xticks([-0.4, -0.2, 0.0, 0.2, 0.4])
ax.set_xticklabels(["-0.4", "-0.2", "0.0", "0.2", "0.4"], fontsize=7.6,
                   color="#222222")
ax.set_yticks(ypos)
ax.set_yticklabels(df["Cells"], fontsize=7.6, color="#222222")
ax.tick_params(axis="x", length=3.0, width=0.8, pad=3, colors="#333333")
ax.tick_params(axis="y", length=0, pad=4, colors="#333333")

for sp in ("top", "right", "left"):
    ax.spines[sp].set_visible(False)
ax.spines["bottom"].set_color("#666666")
ax.spines["bottom"].set_linewidth(0.8)

# 斑马纹 + 竖向网格（白线只在灰底上可见，与平台一致）
for i in range(n):
    if i % 2 == 1:
        ax.axhspan(ypos[i] - 0.5, ypos[i] + 0.5, color=STRIPE, zorder=0)
for t in [-0.4, -0.2, 0.0, 0.2, 0.4]:
    ax.axvline(t, color="white", lw=1.3, zorder=1)

# 棍棒 + 球
PT_PER_PX = AX_W * FIG_W * 72 / 287.0        # 平台绘图区宽 287 px
for i, row in df.iterrows():
    cor, p = float(row["cor"]), float(row["pvalue"])
    ax.plot([0, cor], [ypos[i], ypos[i]], color="#1A1A1A", lw=1.05,
            solid_capstyle="butt", zorder=2)
    d_px = 6.5 + 28.0 * abs(cor)
    s = (d_px * PT_PER_PX) ** 2
    ax.scatter(cor, ypos[i], s=s, color=p_color(p), edgecolors="none",
               zorder=3, clip_on=False)

    txt = "<0.001" if p < 0.001 else f"{p:.3f}"
    col = "#FF0000" if p < 0.05 else "#000000"
    ax.text(1.018, ypos[i], txt, transform=ax.get_yaxis_transform(),
            ha="left", va="center", fontsize=7.2, color=col, clip_on=False)

ax.set_xlabel("Correlation Coefficient", fontsize=8.6, labelpad=5,
              color="#222222")

# ---------------------------------------------------------------- 大小图例
ax_s = fig.add_axes([0.700, 0.545, 0.110, 0.270])
ax_s.set_xlim(0, 1)
ax_s.set_ylim(0, 1)
ax_s.axis("off")
ax_s.text(0.0, 1.06, "abs(cor)", fontsize=8.0, fontweight="bold",
          ha="left", va="bottom", color="#222222")
for k, v in enumerate([0.1, 0.2, 0.3, 0.4, 0.5]):
    yy = 0.90 - k * 0.185
    d_px = 6.5 + 28.0 * v
    ax_s.scatter(0.10, yy, s=(d_px * PT_PER_PX) ** 2, color="#1A1A1A",
                 edgecolors="none", clip_on=False)
    ax_s.text(0.34, yy, f"{v:g}", fontsize=7.4, va="center", ha="left",
              color="#222222")

# ---------------------------------------------------------------- p 值色块图例
ax_p = fig.add_axes([0.700, 0.115, 0.110, 0.290])
ax_p.set_xlim(0, 1)
ax_p.set_ylim(0, 1)
ax_p.axis("off")
ax_p.text(0.0, 1.09, "pvalue", fontsize=8.0, fontweight="bold",
          ha="left", va="bottom", color="#222222")
h = 0.78 / 5
for k, (lo, hi, c) in enumerate(P_BINS):
    ax_p.add_patch(Rectangle((0.0, 0.80 - (k + 1) * h), 0.42, h,
                             facecolor=c, edgecolor="white", lw=0.6))
for k in range(6):
    yy = 0.80 - k * h
    ax_p.text(0.50, yy, f"{k * 0.2:g}", fontsize=7.2, va="center", ha="left",
              color="#222222")

# ---------------------------------------------------------------- 导出
base = OUT / "相关性棒棒糖图_免疫细胞"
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
print(df.assign(pbin=[p_color(p) for p in df.pvalue]).to_string(index=False))
