# -*- coding: utf-8 -*-
"""火山图（象限高亮版）：|log2FC| > 阈值 且 p < 阈值 才判为显著。

- Up   : log2FC >  LFC_CUT 且 p < P_CUT
- Down : log2FC < -LFC_CUT 且 p < P_CUT
- 其余为 Not sig
左上/右上两个显著区用紫、粉底色块标出，虚线为 x = ±阈值 与 y = -log10(p 阈值)。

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

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/differential/火山图3.xlsx"
OUT_DIR = Path("D:/kunai/output/火山图3")
STEM = "火山图"

P_CUT = 0.05
LFC_CUT = 1.0
C_UP, C_DN, C_NS = "#F0483C", "#38C938", "#B0B0B0"
BG_UP, BG_DN = "#F9D8E4", "#D9D2EC"


def load() -> pd.DataFrame:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "gene", df.columns[1]: "log2FC",
                            df.columns[2]: "p", df.columns[3]: "label"})
    df["log2FC"] = pd.to_numeric(df["log2FC"], errors="coerce")
    df["p"] = pd.to_numeric(df["p"], errors="coerce")
    df["label"] = pd.to_numeric(df["label"], errors="coerce").fillna(0).astype(int)
    df = df.dropna(subset=["log2FC", "p"])
    df = df[df["p"] > 0]
    df["neglog"] = -np.log10(df["p"])
    df["cls"] = np.where((df["p"] < P_CUT) & (df["log2FC"] > LFC_CUT), "Up",
                np.where((df["p"] < P_CUT) & (df["log2FC"] < -LFC_CUT), "Down", "Not sig"))
    return df


def draw(df: pd.DataFrame) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(6.8, 5.2))
    fig.subplots_adjust(left=0.085, right=0.815, top=0.955, bottom=0.115)

    xmin, xmax = -6.0, 8.0
    ymax = float(df["neglog"].max()) * 1.02
    ycut = -np.log10(P_CUT)

    # 显著区底色：左上（下调）紫、右上（上调）粉
    ax.add_patch(Rectangle((xmin, ycut), -LFC_CUT - xmin, ymax - ycut,
                           facecolor=BG_DN, edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((LFC_CUT, ycut), xmax - LFC_CUT, ymax - ycut,
                           facecolor=BG_UP, edgecolor="none", zorder=0))

    for key, c, s, a, z in (("Not sig", C_NS, 7, 0.55, 2),
                            ("Down", C_DN, 12, 0.88, 3),
                            ("Up", C_UP, 12, 0.88, 3)):
        sub = df[df["cls"] == key]
        if sub.empty:
            continue
        ax.scatter(sub["log2FC"], sub["neglog"], s=s, c=c, alpha=a,
                   linewidths=0.2, edgecolors="white" if key != "Not sig" else "none",
                   zorder=z)

    # 阈值线
    ax.axhline(ycut, color="#444444", linewidth=0.9, linestyle=(0, (4, 3)), zorder=4)
    for xv in (-LFC_CUT, LFC_CUT):
        ax.axvline(xv, color="#444444", linewidth=0.9, linestyle=(0, (4, 3)), zorder=4)

    # 标签（竖向 + 左右分支 + 引线）
    placed = []
    lab = df[df["label"] == 1].sort_values("neglog", ascending=False)
    for k, (_, r) in enumerate(lab.iterrows()):
        x0, y0 = float(r["log2FC"]), float(r["neglog"])
        cands = [(x0, y0 + 0.16), (x0, y0 - 0.20),
                 (x0 + 0.55, y0 + 0.10), (x0 - 0.55, y0 + 0.10),
                 (x0, y0 + 0.34), (x0, y0 - 0.38),
                 (x0 + 1.0, y0), (x0 - 1.0, y0)]
        xx, yy = cands[0]
        for cx, cy in cands:
            if not any(abs(cx - px) < 1.05 and abs(cy - py) < 0.30 for px, py in placed):
                xx, yy = cx, cy
                break
        placed.append((xx, yy))
        far = abs(xx - x0) > 0.3 or abs(yy - y0) > 0.25
        ax.annotate(r["gene"], xy=(x0, y0), xytext=(xx, yy),
                    ha="center", va="center", fontsize=4.6, color="#3A3A3A", zorder=6,
                    arrowprops=dict(arrowstyle="-", color="#8A8A8A", lw=0.4,
                                    shrinkA=0, shrinkB=2) if far else None,
                    path_effects=[pe.withStroke(linewidth=1.5, foreground="white")])

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(0, ymax)
    ax.set_xticks([-6, -4, -2, 0, 2, 4, 6, 8])
    ax.set_xlabel("log2FC", fontsize=10.5)
    ax.set_ylabel("-Log10(P value)", fontsize=10.5)
    ax.tick_params(axis="both", labelsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    n = df["cls"].value_counts()
    ax.legend(handles=[
        Line2D([], [], marker="o", linestyle="", markersize=5,
               markerfacecolor=C_UP, markeredgecolor="white", label=f"Up ({n.get('Up', 0)})"),
        Line2D([], [], marker="o", linestyle="", markersize=5,
               markerfacecolor=C_NS, markeredgecolor="none", label=f"Not sig ({n.get('Not sig', 0)})"),
        Line2D([], [], marker="o", linestyle="", markersize=5,
               markerfacecolor=C_DN, markeredgecolor="white", label=f"Down ({n.get('Down', 0)})"),
    ], loc="upper left", bbox_to_anchor=(1.02, 0.72), frameon=False,
        fontsize=7.6, title="group", title_fontsize=8.2,
        handletextpad=0.5, labelspacing=0.7, borderaxespad=0)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = load()
    df[["gene", "log2FC", "p", "neglog", "cls", "label"]].to_csv(
        OUT_DIR / f"{STEM}_分类结果.csv", index=False, encoding="utf-8-sig")

    fig = draw(df)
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

    print(f"n={len(df)}")
    print(df["cls"].value_counts().to_string())
    print(f"-log10(p) max={df['neglog'].max():.2f}, 阈值线 y={-np.log10(P_CUT):.2f}")
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
