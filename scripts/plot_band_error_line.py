# -*- coding: utf-8 -*-
"""带状误差折线图（Band error line plot）

复现平台「统计学分析 - 带状误差折线图」卡片（Nature Microbiology 案例）。
数据：第一列分类 ID（group）、第二列变量 ID（Age）、第三列数值（Weight），每 Age 重复 4 次。
误差棒默认「标准误」（SEM = SD / sqrt(n)），带状区域中线为均值，上下边界为均值 ± SEM。

两个曲率版本：
    曲率 0  ：逐点折线，均值不偏移（投稿主图，推荐）
    曲率 0.5：三次平滑样条（残差 rms≈0.3 g），还原平台带曲率时的外观

配色从平台截图反解：带状填充 = 线色在 alpha=0.5 下与白底合成的结果。
输出：output/带状误差折线图/ 下 PNG(300dpi,RGB) / PDF / SVG / TIFF 四件套
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from scipy.interpolate import UnivariateSpline

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/bar/带状误差折线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/带状误差折线图")

COL = "group"
XCOL = "Age"
YCOL = "Weight"

# 线色（由填充色 #EAD0BA / #CE95D8 / #BCC0EB 按 alpha=0.5 与白底合成反解）
COLORS = {
    "Chow (g)": "#D5A175",
    "Rev (g)": "#9D2BB1",
    "WD (g)": "#7982D8",
}
BAND_ALPHA = 0.5
LINE_W = 1.1

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "path",
})


def _mirror(x: np.ndarray, y: np.ndarray, k: int = 3):
    """两端镜像延拓，抑制样条在端点的过冲（否则曲线起点会向下勾）。"""
    xl, yl = 2 * x[0] - x[1:k + 1][::-1], y[1:k + 1][::-1]
    xr, yr = 2 * x[-1] - x[-k - 1:-1][::-1], y[-k - 1:-1][::-1]
    return np.concatenate([xl, x, xr]), np.concatenate([yl, y, yr])


def smooth_curve(x: np.ndarray, y: np.ndarray, curvature: float, n_dense: int = 800):
    """曲率 0 返回折线；|曲率|>0 返回三次平滑样条。"""
    xs = np.linspace(x[0], x[-1], n_dense)
    if abs(curvature) < 1e-9:
        return xs, np.interp(xs, x, y)
    # 平滑强度用绝对尺度控制（残差 rms ≈ |曲率|×0.6 g），避免随各组方差不同而不一致
    rms = abs(curvature) * 0.6
    xm, ym = _mirror(x, y)
    spl = UnivariateSpline(xm, ym, s=len(x) * rms ** 2, k=3, ext=0)
    return xs, spl(xs)


def build(curvature: float, tag: str, stats: pd.DataFrame, groups: list[str]) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 3.7), facecolor="white")
    ax.set_facecolor("white")

    for g in groups:
        d = stats[stats[COL] == g].sort_values(XCOL)
        x = d[XCOL].to_numpy(float)
        mean = d["mean"].to_numpy(float)
        sem = d["sem"].to_numpy(float)
        lo, hi = mean - sem, mean + sem

        xs, m_s = smooth_curve(x, mean, curvature)
        _, lo_s = smooth_curve(x, lo, curvature)
        _, hi_s = smooth_curve(x, hi, curvature)

        ax.fill_between(xs, lo_s, hi_s, color=COLORS[g], alpha=BAND_ALPHA,
                        linewidth=0, zorder=2)
        ax.plot(xs, m_s, color=COLORS[g], linewidth=LINE_W,
                solid_capstyle="round", zorder=3)

    ax.set_xlim(5, 35)
    ax.set_ylim(20, 50)
    ax.set_xticks(np.arange(5, 36, 5))
    ax.set_yticks(np.arange(20, 51, 5))
    ax.set_xlabel(XCOL, fontsize=9, labelpad=4)
    ax.set_ylabel(YCOL, fontsize=9, labelpad=5)

    ax.tick_params(axis="both", which="major", labelsize=8, length=3,
                   width=0.9, color="#333333", direction="out", pad=2.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.9)
        ax.spines[side].set_color("#333333")

    handles = [Line2D([0], [0], color=COLORS[g], linewidth=1.6, label=g) for g in groups]
    leg = ax.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.885, 0.94),
                    frameon=True, fancybox=False, fontsize=8, handlelength=1.9,
                    handletextpad=0.45, borderpad=0.55, labelspacing=0.45,
                    edgecolor="#CCCCCC", facecolor="white", framealpha=1)
    leg.get_frame().set_linewidth(0.7)

    fig.subplots_adjust(left=0.085, right=0.795, bottom=0.155, top=0.965)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"带状误差折线图_{tag}"
    png = OUT_DIR / f"{stem}.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.svg", facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / f"{stem}.tif", dpi=(300, 300), compression="tiff_lzw")
    print(f"[ok] {stem}: {[p.name for p in sorted(OUT_DIR.glob(stem + '.*'))]}")


def main() -> None:
    df = pd.read_excel(DATA_FILE, usecols=[0, 1, 2])
    df.columns = [COL, XCOL, YCOL]
    df = df.dropna()
    df[YCOL] = df[YCOL].astype(float)
    groups = list(dict.fromkeys(df[COL]))          # 图例顺序沿用原表
    print(f"记录 {len(df)} 条；分组 {groups}")

    lvl = df.groupby([COL, XCOL])[YCOL]
    stats = lvl.agg(mean="mean", sd="std", n="count").reset_index()
    stats["sem"] = stats["sd"] / np.sqrt(stats["n"])

    print(f"每个时间点重复数 n = {sorted(stats['n'].unique())}；"
          f"时间点 {stats[XCOL].nunique()} 个（{stats[XCOL].min()}~{stats[XCOL].max()}）")
    print("\n各 Age 均值 ± SEM：")
    pivot = stats.pivot(index=XCOL, columns=COL, values="mean").round(2)
    sem_p = stats.pivot(index=XCOL, columns=COL, values="sem").round(2)
    show = pivot.astype(str) + " ± " + sem_p.astype(str)
    print(show.to_string())

    build(0.0, "曲率0", stats, groups)
    build(0.5, "曲率0.5", stats, groups)

    print("\n输出目录:", OUT_DIR)
    for f in sorted(OUT_DIR.iterdir()):
        print(f"  {f.name}  {os.path.getsize(f) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
