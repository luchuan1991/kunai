# -*- coding: utf-8 -*-
"""分组火山图：显著基因按所属 group 着色，非显著基因统一为 Nonsignificant。

判据：|log2FC| > 阈值 且 p < 阈值，两者同时满足才算显著
（不显著者一律归入 Nonsignificant，不显示其 group 颜色与标签）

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

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/differential/分组火山图.xlsx"
OUT_DIR = Path("D:/kunai/output/分组火山图")
STEM = "分组火山图"

P_CUT = 0.05
LFC_CUT = 1.0

G_COLORS = {"A": "#2B5FD9", "B": "#C0399F", "C": "#2E9E4F",
            "D": "#26B5B5", "E": "#C8B400", "F": "#F08030"}
C_NS = "#A6A6A6"
BG_L, BG_R = "#F9D2E9", "#F6E8C9"


def load() -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "gene", df.columns[1]: "log2FC",
                            df.columns[2]: "p", df.columns[3]: "group",
                            df.columns[4]: "label"})
    df["log2FC"] = pd.to_numeric(df["log2FC"], errors="coerce")
    df["p"] = pd.to_numeric(df["p"], errors="coerce")
    df["label"] = pd.to_numeric(df["label"], errors="coerce").fillna(0).astype(int)
    df["group"] = df["group"].astype(str).str.strip()
    df = df.dropna(subset=["log2FC", "p"])
    df = df[df["p"] > 0]
    df["neglog"] = -np.log10(df["p"])
    df["sig"] = (df["p"] < P_CUT) & (df["log2FC"].abs() > LFC_CUT)
    df["cls"] = np.where(df["sig"], df["group"], "Nonsignificant")
    gs = sorted([g for g in df["group"].unique() if g and g != "nan"])
    return df, gs


def draw(df: pd.DataFrame, groups: list[str]) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(6.8, 5.6))
    fig.subplots_adjust(left=0.09, right=0.975, top=0.955, bottom=0.165)

    xmin, xmax = -6.0, 8.0
    ymax = float(df["neglog"].max()) * 1.03
    ycut = -np.log10(P_CUT)

    # 两个显著区底色
    ax.add_patch(Rectangle((xmin, ycut), -LFC_CUT - xmin, ymax - ycut,
                           facecolor=BG_L, edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((LFC_CUT, ycut), xmax - LFC_CUT, ymax - ycut,
                           facecolor=BG_R, edgecolor="none", zorder=0))

    # 先画不显著，再按组叠加
    ns = df[~df["sig"]]
    ax.scatter(ns["log2FC"], ns["neglog"], s=7, c=C_NS, alpha=0.45,
               linewidths=0.2, edgecolors="#6E6E6E", zorder=2)
    for g in groups:
        sub = df[(df["cls"] == g)]
        if sub.empty:
            continue
        ax.scatter(sub["log2FC"], sub["neglog"], s=16, c=G_COLORS.get(g, "#333333"),
                   alpha=0.92, linewidths=0.35, edgecolors="white", zorder=3)

    # 阈值
    ax.axhline(ycut, color="#3A3A3A", linewidth=0.9, linestyle=(0, (4, 3)), zorder=4)
    for xv in (-LFC_CUT, LFC_CUT):
        ax.axvline(xv, color="#3A3A3A", linewidth=0.9, linestyle=(0, (4, 3)), zorder=4)

    # 标签（仅显著基因）
    placed = []
    lab = df[(df["label"] == 1) & df["sig"]].sort_values("neglog", ascending=False)
    for _, r in lab.iterrows():
        x0, y0 = float(r["log2FC"]), float(r["neglog"])
        cands = [(x0, y0 + 0.18), (x0, y0 - 0.22), (x0 + 0.55, y0 + 0.10),
                 (x0 - 0.55, y0 + 0.10), (x0, y0 + 0.38), (x0, y0 - 0.42)]
        xx, yy = cands[0]
        for cx, cy in cands:
            if not any(abs(cx - px) < 1.0 and abs(cy - py) < 0.28 for px, py in placed):
                xx, yy = cx, cy
                break
        placed.append((xx, yy))
        far = abs(xx - x0) > 0.3 or abs(yy - y0) > 0.25
        ax.annotate(r["gene"], xy=(x0, y0), xytext=(xx, yy), ha="center", va="center",
                    fontsize=5.4, color="#2B2B2B", zorder=6,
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

    # 图例：底部横排
    handles = [Line2D([], [], marker="o", linestyle="", markersize=5.5,
                      markerfacecolor=G_COLORS.get(g, "#333"), markeredgecolor="white",
                      label=g) for g in groups]
    handles.append(Line2D([], [], marker="o", linestyle="", markersize=5.5,
                          markerfacecolor=C_NS, markeredgecolor="none",
                          label="Nonsignificant"))
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.0, -0.105),
              ncol=len(handles), frameon=False, fontsize=8,
              title="Group", title_fontsize=8.4, handletextpad=0.35,
              columnspacing=1.0, borderaxespad=0)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, groups = load()
    df[["gene", "log2FC", "p", "group", "cls", "label"]].to_csv(
        OUT_DIR / f"{STEM}_分类结果.csv", index=False, encoding="utf-8-sig")

    fig = draw(df, groups)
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

    print(f"n={len(df)}  显著={int(df['sig'].sum())}")
    print(df["cls"].value_counts().to_string())
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
