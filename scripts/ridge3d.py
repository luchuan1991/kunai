# -*- coding: utf-8 -*-
"""3D 山脊图（3D 核密度山峦图）平台卡片复现

每组数据一条 KDE 山脊，沿 y 轴平移排列，用 3D 透视叠加。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/charts/3d/3D山脊图宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/charts/3d/3D山脊图长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/3D山脊图_平台复现")
BASENAME = "3D山脊图_月度温度"
PREVIEW = False

ELEV, AZIM = 20, -58
XLABEL = "Mean Temperature (F)"
ZLABEL = "Density"


# ---------------------------------------------------------------- 数据
def load_groups():
    if USE_LONG:
        df = pd.read_excel(LONG, header=0)
        df.columns = ["grp", "val"]
        df = df.dropna()
        names = list(dict.fromkeys(df["grp"].astype(str)))
        data = [pd.to_numeric(df.loc[df["grp"].astype(str) == g, "val"],
                              errors="coerce").dropna().values for g in names]
    else:
        df = pd.read_excel(WIDE, header=0)
        names = [str(c).strip() for c in df.columns]
        data = [pd.to_numeric(df[c], errors="coerce").dropna().values for c in df.columns]
    return names, data


def kde(v, xs, bw=None):
    v = np.asarray(v, float)
    n = len(v)
    s = np.std(v, ddof=1)
    bw = bw or 0.9 * min(s, (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) * n ** (-0.2)
    bw = max(bw, 1e-6)
    z = np.exp(-0.5 * ((xs[:, None] - v[None, :]) / bw) ** 2).sum(1)
    z /= (n * bw * np.sqrt(2 * np.pi))
    return z


# ---------------------------------------------------------------- 绘制
def draw(names, data, stem: Path):
    n = len(names)
    allv = np.concatenate(data)
    xs = np.linspace(allv.min() - 0.05 * np.ptp(allv), allv.max() + 0.05 * np.ptp(allv), 300)
    dens = [kde(d, xs) for d in data]
    zmax = max(d.max() for d in dens)

    fig = plt.figure(figsize=(7.4, 5.6), dpi=(110 if PREVIEW else 300), facecolor="white")
    ax = fig.add_axes([-0.01, 0.12, 0.92, 0.90], projection="3d")
    # 1 月偏暖（红粉）→ 12 月偏冷（青绿），与卡片一致
    warm = ["#F2868C", "#F49B78", "#F5B183", "#F2C587", "#EFD590", "#E3DE8A",
            "#CDDF8C", "#ACD992", "#8FD39A", "#74CBA6", "#63C2B4", "#5FB8C4"]
    cols = [warm[i % len(warm)] for i in range(n)]

    for i, (nm, z) in enumerate(zip(names, dens)):
        y = i
        verts = [(xs[0], y, 0)]
        verts += [(x, y, zi) for x, zi in zip(xs, z)]
        verts += [(xs[-1], y, 0)]
        poly = Poly3DCollection([verts], facecolors=[cols[i]], edgecolors=["#6b6b6b"],
                                linewidths=0.35, alpha=0.92)
        ax.add_collection3d(poly)

    ax.set_xlim(xs[0], xs[-1])
    ax.set_xticks(np.arange(20, np.ceil(xs[-1] / 20) * 20 + 1, 20))
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_zlim(0, zmax * 1.06)
    ax.set_yticks(range(n))
    ax.set_yticklabels(names, fontsize=6.0)
    ax.set_xlabel(XLABEL, fontsize=8.5, labelpad=4)
    ax.set_zlabel(ZLABEL, fontsize=8.5, labelpad=2)
    ax.tick_params(axis="x", labelsize=7)
    ax.tick_params(axis="z", labelsize=7)
    ax.view_init(elev=ELEV, azim=AZIM)
    ax.set_box_aspect((2.2, 1.85, 0.80))

    ax.xaxis.pane.set_facecolor((0.86, 0.90, 0.78, 1.0))
    ax.yaxis.pane.set_facecolor((1, 1, 1, 1.0))
    ax.zaxis.pane.set_facecolor((1, 1, 1, 1.0))
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.pane.set_edgecolor("#9a9a9a")
        axis.pane.set_alpha(1.0)
        axis._axinfo["grid"].update(color="#c9c9c9", linewidth=0.5, linestyle="-")

    handles = [Patch(facecolor=cols[i], edgecolor="#6b6b6b", lw=0.4, label=names[i])
               for i in range(n)]
    fig.legend(handles=handles, loc="lower center", ncol=6, frameon=False,
               fontsize=7.6, handlelength=0.9, columnspacing=1.1, labelspacing=0.7,
               bbox_to_anchor=(0.42, 0.005))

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
    names, data = load_groups()
    print("分组:", {nm: len(d) for nm, d in zip(names, data)})
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"group": nm, "n": len(d), "mean": round(float(np.mean(d)), 2),
                   "sd": round(float(np.std(d, ddof=1)), 2)}
                  for nm, d in zip(names, data)]
                 ).to_csv(OUTDIR / f"{BASENAME}_统计.csv", index=False, encoding="utf-8-sig")
    draw(names, data, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
