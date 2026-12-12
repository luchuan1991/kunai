# -*- coding: utf-8 -*-
"""极坐标小提琴图（polar violin plot）平台卡片复现

每个分组占据圆周上一个角度，提琴沿半径方向展开（半径=数值，角向=核密度宽度），
内部叠加箱线（中位点 / 四分位短矩形 / 极值须）。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

XLSX = Path(r"D:/kunai/data/极坐标小提琴图.xlsx")
OUTDIR = Path(r"D:/kunai/figures/极坐标小提琴图_平台复现")
BASENAME = "极坐标小提琴图"
PREVIEW = False

COLORS = ["#F06BB0", "#8B6FE8", "#F26D6D", "#6D7CE8", "#E8A05F", "#5FC8B0",
          "#C86FE8", "#6FA8E8"]
EDGE_DARK = "#4A4A4A"
R_TICKS = None            # None = 自动
WIDTH = 0.34              # 提琴角向最大半宽（弧度）


# ---------------------------------------------------------------- 数据
def load_groups():
    if XLSX.exists():
        df = pd.read_excel(XLSX, header=0, index_col=0)
        names = [str(c).strip() for c in df.columns]
        data = [pd.to_numeric(df[c], errors="coerce").dropna().values for c in df.columns]
        return names, data, True
    # 无数据文件时用 iris 四个变量作演示（每列 150 个观测）
    from sklearn.datasets import load_iris
    d = load_iris(as_frame=True)
    names = ["Sepal.Length", "Sepal.Width", "Petal.Length", "Petal.Width"]
    data = [d.data.iloc[:, i].values.astype(float) for i in range(4)]
    return names, data, False


def kde(v, xs, bw=None):
    v = np.asarray(v, float)
    n = len(v)
    s = np.std(v, ddof=1)
    bw = bw or 0.9 * min(s, (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) * n ** (-0.2)
    bw = max(bw, 1e-6)
    z = np.exp(-0.5 * ((xs[:, None] - v[None, :]) / bw) ** 2).sum(1)
    return z / (n * bw * np.sqrt(2 * np.pi))


# ---------------------------------------------------------------- 绘制
def draw(names, data, stem: Path):
    n = len(names)
    fig = plt.figure(figsize=(6.6, 6.4), dpi=(110 if PREVIEW else 300), facecolor="white")
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96], projection="polar")
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)          # 顺时针
    ax.spines["polar"].set_visible(False)
    ax.grid(False)

    allv = np.concatenate(data)
    rmax = np.ceil(np.percentile(allv, 99.5))
    ticks = list(range(2, int(rmax) + 1, 2))
    tick_ang = 2 * np.pi * 0.125          # 刻度放在第 1、2 组之间的空档
    for t in ticks:
        th = np.linspace(0, 2 * np.pi, 361)
        ax.plot(th, np.full(th.shape, t), color="#C8C8C8", lw=0.7, ls=(0, (4, 3)), zorder=1)
        ax.text(tick_ang, t, str(int(t)), fontsize=7.5, color="#555555",
                ha="center", va="center", zorder=6,
                bbox=dict(boxstyle="square,pad=0.05", fc="white", ec="none"))
    ax.set_ylim(0, rmax * 1.34)
    ax.set_yticks([])
    ax.set_xticks([])

    for i, (nm, v) in enumerate(zip(names, data)):
        t0 = 2 * np.pi * i / n
        lo, hi = np.min(v), np.max(v)
        gx = np.linspace(lo, hi, 200)
        dz = kde(v, gx)
        w = dz / dz.max() * WIDTH
        col = COLORS[i % len(COLORS)]
        th_up = t0 + w
        th_dn = t0 - w
        poly_t = np.concatenate([th_up, th_dn[::-1]])
        poly_r = np.concatenate([gx, gx[::-1]])
        ax.fill(poly_t, poly_r, color=col, alpha=0.62, lw=0, zorder=3)
        ax.plot(poly_t, poly_r, color=EDGE_DARK, lw=0.55, zorder=4)

        q1, med, q3 = np.percentile(v, [25, 50, 75])
        half = 0.055
        ax.plot([t0, t0], [lo, hi], color=EDGE_DARK, lw=0.7, zorder=5)
        box_t = [t0 - half, t0 + half, t0 + half, t0 - half, t0 - half]
        box_r = [q1, q1, q3, q3, q1]
        ax.fill(box_t, box_r, color=col, alpha=1.0, lw=0.7, edgecolor=EDGE_DARK, zorder=6)
        ax.plot([t0], [med], marker="o", ms=2.6, color="#3A3A3A", zorder=7)

        rot = np.degrees(t0)
        rot = -rot if rot <= 180 else 360 - rot
        if 90 < (rot % 360) < 270:
            rot += 180
        ax.text(t0, rmax * 1.19, nm, rotation=rot, rotation_mode="anchor",
                ha="center", va="center", fontsize=9.5, color="#333333", zorder=8)

    ax.text(0, rmax * 1.28, "y", fontsize=11, color="#222222", ha="center", va="bottom")

    OUTDIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(stem.with_suffix(".png"), dpi=(110 if PREVIEW else 300),
                facecolor="white", transparent=False)
    if not PREVIEW:
        fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
        fig.savefig(stem.with_suffix(".svg"), facecolor="white")
        fig.savefig(stem.with_suffix(".tif"), dpi=300, facecolor="white",
                    pil_kwargs={"compression": "tiff_lzw"})
        from PIL import Image
        for ext, kw in ((".png", {"dpi": (300, 300)}),
                        (".tif", {"dpi": (300, 300), "compression": "tiff_lzw"})):
            f = stem.with_suffix(ext)
            Image.open(f).convert("RGB").save(f, **kw)
    plt.close(fig)


def main():
    names, data, from_file = load_groups()
    print("数据来源:", XLSX if from_file else "iris 演示数据（未找到数据文件）")
    for nm, d in zip(names, data):
        print(f"  {nm:<14} n={len(d):<4} 中位={np.median(d):.2f}  IQR={np.subtract(*np.percentile(d,[75,25])):.2f}")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"group": nm, "n": len(d), "median": round(float(np.median(d)), 3),
                   "q1": round(float(np.percentile(d, 25)), 3),
                   "q3": round(float(np.percentile(d, 75)), 3)}
                  for nm, d in zip(names, data)]
                 ).to_csv(OUTDIR / f"{BASENAME}_统计.csv", index=False, encoding="utf-8-sig")
    draw(names, data, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
