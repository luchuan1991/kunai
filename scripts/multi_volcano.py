# -*- coding: utf-8 -*-
"""多组火山图：每个 cluster（组织/条件）占一条竖直带，带内按 log2FC 分布。

判据（两条件同时满足）：
- UP   : log2FC >  阈值 且 p < p 阈值
- DOWN : log2FC < -阈值 且 p < p 阈值
- 其余为 NS（浅灰，融入带底）

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 分类表
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/differential/多组火山图.xlsx"
OUT_DIR = Path("D:/kunai/output/多组火山图")
STEM = "多组火山图"

P_CUT = 0.05
LFC_CUT = 1.0
C_UP, C_DN, C_NS = "#E8402A", "#2B7FD9", "#CFCFCF"
BAND = "#EDEDED"


def load() -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "gene", df.columns[1]: "log2FC",
                            df.columns[2]: "p", df.columns[3]: "cluster",
                            df.columns[4]: "label"})
    df["log2FC"] = pd.to_numeric(df["log2FC"], errors="coerce")
    df["p"] = pd.to_numeric(df["p"], errors="coerce")
    df["label"] = pd.to_numeric(df["label"], errors="coerce").fillna(0).astype(int)
    df["cluster"] = df["cluster"].astype(str).str.strip()
    df = df.dropna(subset=["log2FC", "p"])
    df["cls"] = np.where((df["p"] < P_CUT) & (df["log2FC"] > LFC_CUT), "UP",
                np.where((df["p"] < P_CUT) & (df["log2FC"] < -LFC_CUT), "DOWN", "NS"))
    order = sorted(df["cluster"].unique().tolist())
    return df, order


def draw(df: pd.DataFrame, order: list[str]) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(7.4, 5.4))
    fig.subplots_adjust(left=0.085, right=0.975, top=0.965, bottom=0.145)

    ymin = float(df["log2FC"].min()) - 0.35
    ymax = float(df["log2FC"].max()) + 0.45
    bw = 0.36          # 带宽半宽

    rng = np.random.default_rng(2026)
    for i, cl in enumerate(order):
        sub = df[df["cluster"] == cl]
        # 带底
        ax.add_patch(Rectangle((i - bw, ymin + 0.30), bw * 2, ymax - ymin - 0.55,
                               facecolor=BAND, edgecolor="none", zorder=0))
        jx = i + rng.uniform(-bw * 0.86, bw * 0.86, len(sub))
        for cls, c, s, a, z in (("NS", C_NS, 3.2, 0.55, 2),
                                ("DOWN", C_DN, 3.6, 0.62, 3),
                                ("UP", C_UP, 3.6, 0.62, 3)):
            m = (sub["cls"] == cls).to_numpy()
            if m.any():
                ax.scatter(jx[m], sub["log2FC"].to_numpy()[m], s=s, c=c, alpha=a,
                           linewidths=0, zorder=z)
        # cluster 名：放在 0 线下方，白底避免被点淹没
        ax.text(i, -0.30, cl, ha="center", va="center", fontsize=7.0,
                color="#1A1A1A", zorder=8,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88))

        # 基因标签
        lab = sub[sub["label"] == 1].copy()
        for _, r in lab.iterrows():
            yy = float(r["log2FC"])
            left = r["log2FC"] < 0
            ax.text(i + (bw * 1.02 if not left else -bw * 1.02), yy, r["gene"],
                    ha="left" if not left else "right", va="center",
                    fontsize=5.4, color="#1A1A1A", zorder=7,
                    path_effects=[pe.withStroke(linewidth=1.5, foreground="white")])

    ax.axhline(0, color="#8A8A8A", linewidth=0.8, zorder=4)
    ax.set_xlim(-0.75, len(order) - 0.25)
    ax.set_ylim(ymin, ymax)
    ax.set_xticks([])
    ax.set_ylabel("log2(FoldChange)", fontsize=10.5)
    ax.tick_params(axis="y", labelsize=8.5)
    for s in ("top", "right", "bottom"):
        ax.spines[s].set_visible(False)

    n_up = int((df["cls"] == "UP").sum())
    n_dn = int((df["cls"] == "DOWN").sum())
    ax.legend(handles=[
        Line2D([], [], marker="o", linestyle="", markersize=7,
               markerfacecolor=C_DN, markeredgecolor="none", label="DOWN"),
        Line2D([], [], marker="o", linestyle="", markersize=7,
               markerfacecolor=C_UP, markeredgecolor="none", label="UP"),
    ], loc="upper left", bbox_to_anchor=(0.005, 0.995), frameon=False,
        fontsize=9, handletextpad=0.4, labelspacing=0.55, ncol=1,
        borderaxespad=0)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, order = load()
    df[["gene", "log2FC", "p", "cluster", "cls", "label"]].to_csv(
        OUT_DIR / f"{STEM}_分类结果.csv", index=False, encoding="utf-8-sig")

    fig = draw(df, order)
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

    print(f"n={len(df)}  组数={len(order)}")
    print(pd.crosstab(df["cluster"], df["cls"]).reindex(order).to_string())
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
