# -*- coding: utf-8 -*-
"""相关性气泡图(Correlation Bubble Plot)复现脚本

复现平台卡片"关联分析 > 相关性气泡图"的版式：
    x 轴为各变量名，y 轴为相关系数 cor；
    气泡大小 ∝ |cor|，红色为正相关、蓝色为负相关；
    p < alpha 用圆形(Significant)，否则用方形(NoSignificant)；
    右侧自上而下三组图例：P-value / cor / |cor|。

输出：PNG(300dpi, RGB) / PDF(矢量) / SVG(矢量) / TIFF(300dpi, LZW)
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---------------------------------------------------------------- 作图参数
DATA_FILE = Path(__file__).resolve().parents[1] / "data/correlation_network/相关性气泡图.xlsx"
OUT_DIR = Path(r"D:/kunai/data/相关性气泡图_output")

FIXED_COL = "disp"          # 固定列：计算其余变量与它之间的相关性
METHOD = "spearman"          # pearson / spearman / kendall
ALPHA = 0.05                 # 显著性水平
Y_LABEL = "cor"
Y_TICKS = (-1.2, 1.2, 0.3)   # (下界, 上界, 步长)
LABEL_ANGLE = 0              # X 轴标签角度

RED = "#F5333F"              # 正相关
BLUE = "#3A8DF5"             # 负相关
GRID = "#E3E3E3"
INK = "#333333"
GRAY = "#5A5A5A"

FS_TICK = 8.5                # 标签字号
FS_AXIS = 8.5                # 轴标题字号
FS_NUM = 7.0                 # 气泡数值标注
FS_LEG = 8.0                 # 图例文字

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,      # PDF 内嵌 TrueType，避免字体丢失
    "ps.fonttype": 42,
})


def bubble_area(cor: float) -> float:
    """|cor| -> 散点面积(pt^2)，线性映射，与卡片图例 0.2~0.8 的梯度一致。"""
    return 25.0 + 265.0 * abs(cor)


def fmt(r: float) -> str:
    """相关系数标注：最多 4 位小数，去掉末尾多余的 0。"""
    s = f"{r:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def load() -> pd.DataFrame:
    df = pd.read_excel(DATA_FILE, sheet_name=0)
    df = df.dropna(axis=1, how="all")
    num = df.select_dtypes(include=[np.number])
    dropped = [c for c in df.columns if c not in num.columns]
    if dropped:
        print(f"[warn] 非数值列已剔除: {dropped}")
    return num.dropna(axis=0).reset_index(drop=True)


def correlate(df: pd.DataFrame, fixed: str, method: str, alpha: float) -> pd.DataFrame:
    rows = []
    for col in df.columns:
        if col == fixed:
            continue
        x, y = df[fixed].to_numpy(float), df[col].to_numpy(float)
        if method == "pearson":
            r, p = stats.pearsonr(x, y)
        elif method == "kendall":
            r, p = stats.kendalltau(x, y)
        else:
            r, p = stats.spearmanr(x, y)
        rows.append({"var": str(col), "cor": float(r), "p": float(p)})
    out = pd.DataFrame(rows)
    out["sig"] = out["p"] < alpha
    return out


def draw_legends(ax_leg, alpha: float) -> None:
    """右侧三组图例：P-value / cor / |cor|。"""
    ax_leg.set_xlim(0, 1)
    ax_leg.set_ylim(0, 1)
    ax_leg.axis("off")

    def head(y, txt):
        ax_leg.text(0.00, y, txt, fontsize=FS_LEG + 0.8, color=INK,
                    ha="left", va="center", fontweight="normal")

    # --- P-value
    head(0.965, "P-value")
    ax_leg.scatter([0.05], [0.885], s=95, marker="o", facecolors="none",
                   edgecolors=INK, linewidths=0.9, clip_on=False)
    ax_leg.text(0.19, 0.885, "Significant", fontsize=FS_LEG, color=INK, va="center")
    ax_leg.scatter([0.05], [0.800], s=85, marker="s", facecolors="none",
                   edgecolors=INK, linewidths=0.9, clip_on=False)
    ax_leg.text(0.19, 0.800, "NoSignificant", fontsize=FS_LEG, color=INK, va="center")

    # --- cor
    head(0.700, "cor")
    ax_leg.scatter([0.05], [0.618], s=110, marker="o", color=RED,
                   edgecolors="none", clip_on=False)
    ax_leg.text(0.19, 0.618, "+", fontsize=FS_LEG + 1, color=INK, va="center")
    ax_leg.scatter([0.05], [0.535], s=110, marker="o", color=BLUE,
                   edgecolors="none", clip_on=False)
    ax_leg.text(0.19, 0.535, "\u2212", fontsize=FS_LEG + 1, color=INK, va="center")

    # --- |cor|
    head(0.435, "|cor|")
    ys = (0.350, 0.268, 0.186, 0.104)
    for y, mag in zip(ys, (0.2, 0.4, 0.6, 0.8)):
        ax_leg.scatter([0.05], [y], s=bubble_area(mag), marker="o", color="black",
                       edgecolors="none", clip_on=False)
        ax_leg.text(0.19, y, f"{mag:.1f}", fontsize=FS_LEG, color=INK, va="center")


def main() -> None:
    df = load()
    if FIXED_COL not in df.columns:
        raise SystemExit(f"固定列 '{FIXED_COL}' 不在数据列中: {list(df.columns)}")
    res = correlate(df, FIXED_COL, METHOD, ALPHA)
    print(res.to_string(index=False))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(7.2, 4.55), facecolor="white")
    ax = fig.add_axes([0.090, 0.125, 0.556, 0.812])
    ax_leg = fig.add_axes([0.668, 0.125, 0.322, 0.812])

    xs = np.arange(len(res))
    ax.set_axisbelow(True)
    ax.grid(True, which="major", axis="both", color=GRID, linewidth=0.7, zorder=0)

    for x, row in zip(xs, res.itertuples(index=False)):
        color = RED if row.cor >= 0 else BLUE
        marker = "o" if row.sig else "s"
        ax.scatter([x], [row.cor], s=bubble_area(row.cor), marker=marker,
                   color=color, edgecolors=color, linewidths=0.4, zorder=3)

        # 数值标注：统一置于气泡上方，颜色跟随相关方向（与卡片一致）
        radius_pt = np.sqrt(bubble_area(row.cor)) / 2.0
        ax.annotate(fmt(row.cor), xy=(x, row.cor),
                    xytext=(0, radius_pt + 2.2), textcoords="offset points",
                    ha="center", va="bottom",
                    fontsize=FS_NUM, color=color, zorder=4)

    ax.set_xlim(-0.65, len(res) - 0.35)
    ax.set_ylim(Y_TICKS[0], Y_TICKS[1])
    ax.set_yticks(np.arange(Y_TICKS[0], Y_TICKS[1] + 1e-9, Y_TICKS[2]))
    # 刻度标签去掉多余的 ".0"（0.0 -> 0），与卡片一致
    ax.yaxis.set_major_formatter(
        matplotlib.ticker.FuncFormatter(lambda v, _: f"{round(v, 6):g}"))
    ax.set_ylabel(Y_LABEL, fontsize=FS_AXIS, color=INK, labelpad=6)
    ax.set_xticks(xs)
    ax.set_xticklabels(res["var"], rotation=LABEL_ANGLE,
                       ha="center" if LABEL_ANGLE == 0 else "right",
                       fontsize=FS_TICK, color=INK)
    ax.tick_params(axis="both", which="both", length=3, width=0.8,
                   colors=INK, labelsize=FS_TICK, direction="out")
    ax.tick_params(axis="x", pad=3)

    for sp in ax.spines.values():
        sp.set_linewidth(0.9)
        sp.set_color(INK)

    draw_legends(ax_leg, ALPHA)

    stem = "相关性气泡图"
    png = OUT_DIR / f"{stem}.png"
    fig.savefig(png, dpi=300, facecolor="white", bbox_inches=None)
    fig.savefig(OUT_DIR / f"{stem}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.svg", facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}_preview.png", dpi=110, facecolor="white")
    plt.close(fig)

    # PNG / TIFF：统一转 RGB(无 alpha 通道)，300dpi，TIFF 用 LZW 压缩
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / f"{stem}.tiff", dpi=(300, 300), compression="tiff_lzw")

    res.to_csv(OUT_DIR / "相关系数表.csv", index=False, encoding="utf-8-sig")
    print(f"\n[ok] 输出目录: {OUT_DIR}")
    for f in sorted(OUT_DIR.iterdir()):
        print(f"  {f.name}  {os.path.getsize(f) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
