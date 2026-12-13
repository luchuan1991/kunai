"""差异气泡图（气泡图 + GO 通路表）平台卡片复现。

数据：data/group_compare/差异气泡图_重建.csv —— 本卡片未提供原始 xlsx，表格内容与气泡位置由截图逐像素反解：
  · ID / Description / 分类（CC/BP/MF）直接读自右侧表格；
  · 气泡中心 (x, y) 由像素标定换算（x 轴 −0.6~0.9、y 轴 1~9，刻度像素位置回归）；
  · x = (up − down)/(up + down)，据此反解出整数上下调计数；
  · 气泡面积 ∝ 基因数（up + down）。
**定稿前请用原始富集结果替换该 CSV**——尤其被同色大气泡完全遮挡的 3 行（vesicle lumen /
fatty acid metabolic process / ABC-type transporter activity），坐标只能就近放置。

绘制：左气泡图（x 归一下调比、y = −log10 P、面积 = 基因数、颜色 = 分类）+ 右三线表。
"""

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from PIL import Image

mpl.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "font.size": 8,
    "axes.linewidth": 0.8,
    "savefig.facecolor": "white",
})

CSV = "data/group_compare/差异气泡图_重建.csv"
OUT = Path("figures/差异气泡图_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

CAT_COLOR = {"CC": "#33CCCC", "BP": "#FFCC00", "MF": "#CCFF33"}
ORDER = ["CC", "BP", "MF"]
BUBBLE_ALPHA = 0.80
GRID = "#E3E3E3"

df = pd.read_csv(CSV)
df["n"] = df["Up"] + df["Down"]
df["x"] = (df["Up"] - df["Down"]) / df["n"]
df["y"] = df["log10P"]

# ---------------------------------------------------------------- 版面
FIG_W, FIG_H = 10.2, 5.6
fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=300, facecolor="white")

AX_W, AX_H = 3.62, 4.18
ax = fig.add_axes([0.068, 0.135, AX_W / FIG_W, AX_H / FIG_H])

# ---------------------------------------------------------------- 气泡图
ax.set_xlim(-0.6, 0.9)
ax.set_ylim(0.75, 9.15)
ax.set_xticks(np.round(np.arange(-0.6, 0.9001, 0.3), 10))
ax.set_yticks(np.arange(1, 10))
ax.tick_params(axis="both", labelsize=7.4, length=3.0, width=0.8, pad=2.5,
               colors="#333333")
ax.grid(True, which="major", color=GRID, lw=0.7, ls=(0, (4, 3)), zorder=0)
ax.set_axisbelow(True)
for sp in ax.spines.values():
    sp.set_color("#999999")
    sp.set_linewidth(0.8)

pt_per_px = AX_W * 72 / 448.0          # 平台绘图区宽 448 px
for _, row in df.iterrows():
    r_px = np.sqrt(row["n"] / 0.0962)  # 面积 ∝ 基因数，标定 n=65 → r=26 px
    s = (2 * r_px * pt_per_px) ** 2
    ax.scatter(row["x"], row["y"], s=s, c=CAT_COLOR[row["Category"]],
               alpha=BUBBLE_ALPHA, edgecolors="none", zorder=3)

ax.set_xlabel("up-down normalization", fontsize=9.0, color="#222222", labelpad=6)
ax.set_ylabel("-log10(Pvalue)", fontsize=9.0, color="#222222", labelpad=6)

handles = [Line2D([], [], marker="o", ls="none", ms=7.5,
                  markerfacecolor=CAT_COLOR[c], markeredgecolor="none",
                  alpha=BUBBLE_ALPHA, label=c) for c in ORDER]
ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.115),
          ncol=3, frameon=False, fontsize=8.0, handletextpad=0.4,
          columnspacing=1.6, borderaxespad=0)

fig.text(0.068 + AX_W / FIG_W / 2, 0.945, "差异气泡图", ha="center", va="center",
         fontsize=11.5, fontweight="bold", color="#222222")

# ---------------------------------------------------------------- 右侧表格
TB_W, TB_H = 4.86, 4.58
ax_t = fig.add_axes([0.470, 0.072, TB_W / FIG_W, TB_H / FIG_H])
ax_t.set_xlim(0, 1)
ax_t.set_ylim(0, 1)
ax_t.axis("off")

n_row = len(df)
X_SPLIT = 0.31
HEAD_H = 1.0 / (n_row + 1.6)
ROW_H = (1 - HEAD_H - 0.02) / n_row
y0 = 0.985 - HEAD_H

# 表头
ax_t.add_patch(Rectangle((0.0, 1 - HEAD_H), 1.0, HEAD_H, facecolor="#DDDDDD",
                         edgecolor="white", lw=1.2, zorder=1))
ax_t.text(X_SPLIT / 2, 1 - HEAD_H / 2, "ID", ha="center", va="center",
          fontsize=8.2, fontweight="bold", color="#111111", zorder=3)
ax_t.text(X_SPLIT + (1 - X_SPLIT) / 2, 1 - HEAD_H / 2, "Description",
          ha="center", va="center", fontsize=8.2, fontweight="bold",
          color="#111111", zorder=3)

for i, (_, row) in enumerate(df.iterrows()):
    top = y0 - i * ROW_H
    ax_t.add_patch(Rectangle((0.0, top - ROW_H), 1.0, ROW_H,
                             facecolor=CAT_COLOR[row["Category"]],
                             edgecolor="white", lw=1.2, zorder=1))
    ax_t.text(X_SPLIT / 2, top - ROW_H / 2, row["ID"], ha="center", va="center",
              fontsize=7.0, fontweight="bold", color="#111111", zorder=3)
    ax_t.text(X_SPLIT + (1 - X_SPLIT) / 2, top - ROW_H / 2, row["Description"],
              ha="center", va="center", fontsize=7.0, color="#111111", zorder=3)

ax_t.add_patch(Rectangle((0.0, y0 - n_row * ROW_H), 1.0, 1 - (y0 - n_row * ROW_H),
                         facecolor="none", edgecolor="#BBBBBB", lw=0.8, zorder=4))

fig.text(0.470 + TB_W / FIG_W / 2, 0.945, "GO term Top 20", ha="center",
         va="center", fontsize=11.5, fontweight="bold", color="#222222")

# ---------------------------------------------------------------- 导出
base = OUT / "差异气泡图_GO富集"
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
print(df[["ID", "Description", "Category", "Up", "Down", "n", "x", "y"]].to_string(index=False))
print("\n气泡半径（px，与截图对照）：")
for _, r in df.iterrows():
    print(f"  {r['ID']}  n={r['n']:3d}  r={np.sqrt(r['n'] / 0.0962):5.1f}")
