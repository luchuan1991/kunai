"""富集圈图（四圈：通路 ID / 背景基因数 / 上下调 / RichFactor）平台卡片复现。

数据：data/enrichment/富集圈图.csv —— 截圖右侧数据表逐行读出（20 行，参数“用于作图的 20 行 + 区分上下调 T”）。
      ID 列被表格列宽截断，只能读到 "GO:" 后 6 位，需用原始文件补全最后一位。

四圈（自外向内）：
  1) 通路 ID 色带，颜色 = 高级分类（CC 蓝 / MF 绿 / BP 红）
  2) 背景基因数区块，数值写在块内，颜色 = −log10(P) 的浅橙→深红渐变
  3) 上下调比例条：深紫 = 上调占比，浅紫 = 下调占比，外侧标具体基因数
  4) RichFactor 极坐标柱，灰色轨道每 0.1 一格，柱色 = 分类
扇区按分类分组（CC→MF→BP），组内保持原表顺序，与截图一致（用 RichFactor 反算柱长逐条核对过）。
"""

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch
from PIL import Image

mpl.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "font.size": 7,
    "savefig.facecolor": "white",
})

CSV = "data/enrichment/富集圈图.csv"
OUT = Path("figures/富集圈图_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

CLS_COLOR = {"CC": "#2F69FD", "MF": "#0EB13B", "BP": "#FE4D4A"}
C_UP, C_DOWN = "#69115D", "#838BC5"
C_TRACK, C_GRID = "#EFEFEF", "#FFFFFF"

R1 = (0.935, 1.000)
R2 = (0.850, 0.925)
R3 = (0.725, 0.772)
R4_BASE, R4_SPAN = 0.305, 0.384          # RichFactor 0 → 1.0

df = pd.read_csv(CSV)
df["RichFactor"] = (df["Up"] + df["Down"]) / df["All"]
df["log10P"] = -np.log10(df["Pvalue"])
df["UpFrac"] = df["Up"] / (df["Up"] + df["Down"])
n = len(df)
dtheta = 360.0 / n
GAP = 2.0

# −log10(P) → ColorBrewer "Reds" 六档（色值取自平台色条图例）
REDS = ["#FEE5D9", "#FCBBA1", "#FC9272", "#FB6A4A", "#DE2D26", "#A50F15"]
REDS_RGB = [np.array(mpl.colors.to_rgb(c)) for c in REDS]


def reds(v):
    """−log10(P) 落在哪个整数区间就用哪一档 Reds（与图例分档一致）。"""
    k = int(np.clip(np.floor(v), 0, 5))
    return REDS[k]


band_color = [reds(v) for v in df["log10P"]]

FIG_W, FIG_H = 7.5, 6.1
DIA = 5.55                                    # 圆图直径（英寸）
fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=300, facecolor="white")
POS_X, POS_Y = 0.008, (FIG_H - DIA) / 2 / FIG_H
ax = fig.add_axes([POS_X, POS_Y, DIA / FIG_W, DIA / FIG_H], projection="polar")
ax.set_theta_zero_location("N")
ax.set_theta_direction(-1)
ax.set_ylim(0, 1.115)
ax.axis("off")


def tang_rot(deg):
    """切向文字旋转角，保证左右两侧文字都正立可读。"""
    return 90 - deg if deg <= 180 else 270 - deg


for i, row in df.reset_index(drop=True).iterrows():
    th = np.deg2rad(i * dtheta)                     # 扇区起始角（顺时针）
    w = np.deg2rad(dtheta - GAP)                    # 扇区宽度
    mid = np.rad2deg(th + w / 2)
    cls = row["Class"]

    # 圈 1：通路 ID 色带
    ax.bar(th + w / 2, R1[1] - R1[0], width=w, bottom=R1[0],
           color=CLS_COLOR[cls], edgecolor="white", linewidth=0.5, zorder=3)
    ax.text(th + w / 2, (R1[0] + R1[1]) / 2, row["ID"], rotation=tang_rot(mid),
            rotation_mode="anchor", ha="center", va="center",
            fontsize=5.1, color="white", zorder=4)

    # 圈 2：背景基因数 + −log10(P) 渐变
    ax.bar(th + w / 2, R2[1] - R2[0], width=w, bottom=R2[0],
           color=band_color[i], edgecolor="white", linewidth=0.5, zorder=3)
    ax.text(th + w / 2, (R2[0] + R2[1]) / 2, str(row["All"]),
            rotation=tang_rot(mid), rotation_mode="anchor",
            ha="center", va="center", fontsize=4.9, color="#333333", zorder=4)

    # 圈 3：上下调比例条（沿弧分割）
    wu = w * row["UpFrac"]
    ax.bar(th + wu / 2, R3[1] - R3[0], width=wu, bottom=R3[0],
           color=C_UP, edgecolor="none", zorder=3)
    ax.bar(th + wu + (w - wu) / 2, R3[1] - R3[0], width=w - wu, bottom=R3[0],
           color=C_DOWN, edgecolor="none", zorder=3)

    # 圈 3 外侧：上下调基因数
    ax.text(th + wu / 2, 0.797, str(int(row["Up"])),
            rotation=tang_rot(np.rad2deg(th + wu / 2)), rotation_mode="anchor",
            ha="center", va="center", fontsize=4.4, color=C_UP, zorder=4)
    ax.text(th + wu + (w - wu) / 2, 0.797, str(int(row["Down"])),
            rotation=tang_rot(np.rad2deg(th + wu + (w - wu) / 2)),
            rotation_mode="anchor", ha="center", va="center",
            fontsize=4.4, color="#5D6AAE", zorder=4)

    # 圈 4：RichFactor 轨道 + 网格 + 柱
    ax.bar(th + w / 2, R4_SPAN, width=w, bottom=R4_BASE,
           color=C_TRACK, edgecolor="white", linewidth=0.4, zorder=2)
    for k in range(1, 10):
        rr = R4_BASE + R4_SPAN * k / 10
        ax.plot([th, th + w], [rr, rr], color=C_GRID, lw=0.5, zorder=3)
    ax.bar(th + w / 2, R4_SPAN * row["RichFactor"], width=w, bottom=R4_BASE,
           color=CLS_COLOR[cls], edgecolor="none", zorder=3)

# ---------------------------------------------------------------- 中心图例
cx_f, cy_f = POS_X + DIA / FIG_W / 2, POS_Y + DIA / FIG_H / 2
ax_c = fig.add_axes([cx_f - 0.085, cy_f - 0.042, 0.170, 0.084])
ax_c.set_xlim(0, 1)
ax_c.set_ylim(0, 1)
ax_c.axis("off")
items = [(C_TRACK, "Number of Gene"), (C_UP, "Up-regulated"),
         (C_DOWN, "Down-regulated"), ("#E8E8E8", "Rich Factor<1.0")]
for k, (c, lab) in enumerate(items):
    y = 0.86 - k * 0.24
    ax_c.add_patch(plt.Rectangle((0.0, y - 0.065), 0.075, 0.13,
                                 facecolor=c, edgecolor="#BBBBBB", lw=0.4))
    ax_c.text(0.11, y, lab, fontsize=5.2, va="center", ha="left",
              color="#333333")

# ---------------------------------------------------------------- 右侧图例
ax_l = fig.add_axes([0.725, 0.26, 0.255, 0.60])
ax_l.set_xlim(0, 1)
ax_l.set_ylim(0, 1)
ax_l.axis("off")
ax_l.text(0.0, 0.985, "Class", fontsize=7.6, fontweight="bold",
          color="#222222", va="top")
for k, c in enumerate(["CC", "MF", "BP"]):
    y = 0.925 - k * 0.052
    ax_l.add_patch(plt.Rectangle((0.0, y - 0.017), 0.085, 0.034,
                                 facecolor=CLS_COLOR[c], edgecolor="none"))
    ax_l.text(0.13, y, c, fontsize=7.0, va="center", color="#222222")

ax_l.text(0.0, 0.72, "-log10(Pvalue)", fontsize=7.6, fontweight="bold",
          color="#222222", va="top")
bins = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6)]
for k, (lo, hi) in enumerate(bins):
    y = 0.655 - k * 0.055
    ax_l.add_patch(plt.Rectangle((0.0, y - 0.019), 0.085, 0.038,
                                 facecolor=REDS[k], edgecolor="none"))
    ax_l.text(0.13, y, f"({lo}-{hi})", fontsize=6.4, va="center",
              color="#222222")

# ---------------------------------------------------------------- 导出
base = OUT / "富集圈图_四环"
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
print(df[["ID", "Class", "All", "Pvalue", "Up", "Down", "RichFactor"]]
      .round(4).to_string(index=False))
