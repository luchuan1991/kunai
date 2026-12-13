# -*- coding: utf-8 -*-
"""配对检验小提琴图：每个变量一个面板，两个配对分组左右并列。

- 小提琴：KDE 轮廓，均值处以黑色横线标出（按说明「小提琴中间的横线为平均值」）
- 连线：同一配对的两个观测点相连
- 检验：配对 t 检验（可选 Wilcoxon signed-rank），p 值标注在面板顶部

数据格式（长）：第一列变量名，第二列第一分组，第三列第二分组，同一行配对。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 配对检验结果表
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import gaussian_kde

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/group_compare/配对检验小提琴图.xlsx"
OUT_DIR = Path("D:/kunai/output/配对检验小提琴图")
STEM = "配对检验小提琴图"

C_A, C_B = "#F4A582", "#9CCF6B"
EDGE = "#333333"


def star(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def load() -> tuple[pd.DataFrame, list[str], list[str]]:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "var", df.columns[1]: "g1",
                            df.columns[2]: "g2"})
    df["g1"] = pd.to_numeric(df["g1"], errors="coerce")
    df["g2"] = pd.to_numeric(df["g2"], errors="coerce")
    df = df.dropna(subset=["g1", "g2"])
    order = list(pd.unique(df["var"]))
    return df, order, ["g1", "g2"]


def _violin(ax, y: np.ndarray, x0: float, color: str, width=0.40):
    """画单侧小提琴（数据范围外延 2.2 个带宽，避免平顶）。"""
    y = np.asarray(y, float)
    if len(y) < 3 or np.allclose(y, y[0]):
        return
    kde = gaussian_kde(y, bw_method=0.5)
    bw = float(np.sqrt(kde.covariance[0, 0]))
    lo, hi = y.min() - 2.2 * bw, y.max() + 2.2 * bw
    ys = np.linspace(lo, hi, 300)
    dens = kde(ys)
    dens = dens / dens.max() * width
    ax.fill_betweenx(ys, x0 - dens, x0 + dens, facecolor=color,
                     edgecolor=EDGE, linewidth=0.9, alpha=0.85, zorder=2)


def draw(df: pd.DataFrame, order: list[str], method: str) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    k = len(order)
    fig, axes = plt.subplots(1, k, figsize=(3.3 * k, 4.6), squeeze=False)
    fig.subplots_adjust(left=0.09, right=0.985, top=0.93, bottom=0.135, wspace=0.34)

    rng = np.random.default_rng(2026)
    rows = []
    for ax, var in zip(axes[0], order):
        sub = df[df["var"] == var]
        a = sub["g1"].to_numpy(float)
        b = sub["g2"].to_numpy(float)
        n = len(a)

        if method == "wilcoxon":
            stat, p = stats.wilcoxon(a, b)
            label_stat = "W"
        else:
            stat, p = stats.ttest_rel(a, b)
            label_stat = "t"
        rows.append({"variable": var, "n_pairs": n, "mean_g1": a.mean(),
                     "mean_g2": b.mean(), "mean_diff": (a - b).mean(),
                     "statistic": stat, "p": p, "signif": star(p),
                     "test": method})

        ylo = min(a.min(), b.min())
        yhi = max(a.max(), b.max())
        span = yhi - ylo
        ya, yb = ylo - 0.12 * span, yhi + 0.10 * span
        pad = 0.34 * span
        ax.set_ylim(ya, yb + pad)

        # 配对连线（画在小提琴下层）
        for j in range(n):
            ax.plot([0, 1], [a[j], b[j]], color="#9A9A9A", linewidth=0.6,
                    alpha=0.5, zorder=3)

        _violin(ax, a, 0, C_A)
        _violin(ax, b, 1, C_B)

        # 散点（空心圆）
        ja = rng.uniform(-0.09, 0.09, n)
        jb = rng.uniform(-0.09, 0.09, n)
        ax.scatter(ja, a, s=14, facecolor="white", edgecolor=EDGE,
                   linewidths=0.8, alpha=0.9, zorder=5)
        ax.scatter(1 + jb, b, s=14, facecolor="white", edgecolor=EDGE,
                   linewidths=0.8, alpha=0.9, zorder=5)

        # 均值线
        for x, yv in ((0, a.mean()), (1, b.mean())):
            ax.plot([x - 0.22, x + 0.22], [yv, yv], color="#1A1A1A",
                    linewidth=1.8, solid_capstyle="butt", zorder=6)

        # p 值标注
        ytop = yb + pad * 0.55
        ax.plot([0, 0, 1, 1], [ytop - pad * 0.16, ytop, ytop, ytop - pad * 0.16],
                color="#1A1A1A", linewidth=0.9, zorder=6)
        ax.text(0.5, ytop + pad * 0.04, star(p), ha="center", va="bottom",
                fontsize=11, fontweight="bold", color="#1A1A1A")
        ax.text(0.5, ytop - pad * 0.24, f"P = {p:.4g}", ha="center", va="top",
                fontsize=7.2, color="#444444")

        ax.set_xlim(-0.62, 1.62)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["Patient", "Relative"], fontsize=8.5)
        ax.set_title(var, fontsize=9.5, pad=4)
        ax.tick_params(axis="y", labelsize=8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)

    axes[0][0].set_ylabel("Value", fontsize=10)
    return fig, pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="ttest", choices=["ttest", "wilcoxon"])
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, order, _ = load()
    fig, res = draw(df, order, args.method)
    res.to_csv(OUT_DIR / f"{STEM}_配对检验.csv", index=False, encoding="utf-8-sig")

    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(OUT_DIR / f"{STEM}.{ext}", facecolor="white", **kw)
    plt.close(fig)

    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = OUT_DIR / f"{STEM}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)

    print(res.round(4).to_string(index=False))
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
