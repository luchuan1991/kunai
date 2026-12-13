# -*- coding: utf-8 -*-
"""配对检验柱状图：多个变量各一个面板，柱高为均值，叠加原始点与配对连线。

数据（长表）：第一列变量名，第二列第一分组，第三列第二分组，同一行配对。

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

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/data_prep/长数据.xlsx"
OUT_DIR = Path("D:/kunai/output/配对检验柱状图")
STEM = "配对检验柱状图"

C_BAR = "#E8204A"
C_DOT = "#2B5FD9"
C_LINK = "#B4B4B4"


def star(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def load():
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "var", df.columns[1]: "g1",
                            df.columns[2]: "g2"})
    df["g1"] = pd.to_numeric(df["g1"], errors="coerce")
    df["g2"] = pd.to_numeric(df["g2"], errors="coerce")
    df = df.dropna(subset=["g1", "g2"])
    return df, list(pd.unique(df["var"])), ["ATT", "ECC"]


def draw(df, order, conds, method: str):
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 8.5,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    k = len(order)
    ncol = 3
    nrow = int(np.ceil(k / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(2.5 * ncol, 2.55 * nrow),
                             squeeze=False)
    fig.subplots_adjust(left=0.08, right=0.985, top=0.94, bottom=0.09,
                        wspace=0.40, hspace=0.46)

    rng = np.random.default_rng(7)
    rows = []
    for idx, var in enumerate(order):
        ax = axes[idx // ncol][idx % ncol]
        sub = df[df["var"] == var]
        a = sub["g1"].to_numpy(float)
        b = sub["g2"].to_numpy(float)
        n = len(a)

        if method == "wilcoxon":
            stat, p = stats.wilcoxon(a, b)
        else:
            stat, p = stats.ttest_rel(a, b)
        rows.append({"variable": var, "n_pairs": n, f"mean_{conds[0]}": a.mean(),
                     f"mean_{conds[1]}": b.mean(), "mean_diff": (a - b).mean(),
                     "p": p, "signif": star(p), "test": method})

        # 配对连线（最底层）
        for j in range(n):
            ax.plot([0, 1], [a[j], b[j]], color=C_LINK, linewidth=0.7,
                    alpha=0.75, zorder=1)

        # 柱（均值）
        ax.bar([0, 1], [a.mean(), b.mean()], width=0.24, color=C_BAR,
               edgecolor="#B01030", linewidth=0.8, zorder=2, alpha=0.95)

        # 原始点
        ja = rng.uniform(-0.075, 0.075, n)
        jb = rng.uniform(-0.075, 0.075, n)
        ax.scatter(ja, a, s=13, c=C_DOT, alpha=0.9, linewidths=0, zorder=3)
        ax.scatter(1 + jb, b, s=13, c=C_DOT, alpha=0.9, linewidths=0, zorder=3)

        top = float(max(a.max(), b.max()))
        span = top if top > 0 else 1.0
        ax.set_xlim(-0.62, 1.62)
        ax.set_ylim(0, top * 1.34)
        ybar = top * 1.16
        ax.plot([0, 0, 1, 1], [ybar * 0.97, ybar, ybar, ybar * 0.97],
                color="#1A1A1A", linewidth=0.8, zorder=5)
        ax.text(0.5, ybar * 1.01, star(p), ha="center", va="bottom",
                fontsize=9, fontweight="bold", color="#1A1A1A")

        ax.set_xticks([0, 1])
        ax.set_xticklabels(conds, fontsize=8)
        ax.set_title(var, fontsize=8.5, pad=4)
        ax.tick_params(axis="y", labelsize=7)
        ax.tick_params(axis="x", length=0)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        if idx % ncol == 0:
            ax.set_ylabel("value", fontsize=8.5)

    for j in range(k, nrow * ncol):
        axes[j // ncol][j % ncol].axis("off")
    return fig, pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="ttest", choices=["ttest", "wilcoxon"])
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, order, conds = load()
    fig, res = draw(df, order, conds, args.method)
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

    print(f"变量 {len(order)} 个 | 每组配对数 {df.groupby('var').size().to_dict()}")
    print(res.round(4).to_string(index=False))
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
