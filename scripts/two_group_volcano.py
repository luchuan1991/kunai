# -*- coding: utf-8 -*-
"""两组火山图：上下镜像，上半为第 1 组、下半为第 2 组的倒置火山图。

坐标设计（对齐平台）：
- x  : log2FC
- y  : 上半 = +(-log10 p)；下半 = -(-log10 p)，使两组共用一条 x 轴上下对照
- 色 : 按 log2FC 连续着色（负=蓝，正=红）
- 显著：|log2FC| > LFC_CUT 且 p < P_CUT，两个条件同时满足

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 分类结果表
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Rectangle

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/differential/两组火山图.xlsx"
OUT_DIR = Path("D:/kunai/output/两组火山图")
STEM = "两组火山图"

P_CUT = 0.05
LFC_CUT = 1.0
YMAX = 25.0      # -log10(p) 显示上限
XMAX = 8.0       # |log2FC| 显示上限

CMAP = LinearSegmentedColormap.from_list("bwr", ["#2B5FD9", "#FFFFFF", "#D93B2B"])
QUAD = {"ul": "#B9DEC6", "ur": "#F6E9A6", "ll": "#A9C7E8", "lr": "#F2B9D2"}


def load() -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "group", df.columns[1]: "gene",
                            df.columns[2]: "log2FC", df.columns[3]: "p",
                            df.columns[4]: "label"})
    df["log2FC"] = pd.to_numeric(df["log2FC"], errors="coerce")
    df["p"] = pd.to_numeric(df["p"], errors="coerce")
    df["label"] = pd.to_numeric(df["label"], errors="coerce").fillna(0).astype(int)
    df = df.dropna(subset=["log2FC", "p"])
    df = df[df["p"] > 0]
    df["neglog"] = np.clip(-np.log10(df["p"]), 0, YMAX)
    df["sig"] = (df["p"] < P_CUT) & (df["log2FC"].abs() > LFC_CUT)
    df["dir"] = np.where(df["sig"], np.where(df["log2FC"] > 0, "up", "down"), "ns")
    return df, list(pd.unique(df["group"]))


def draw(df: pd.DataFrame, groups: list[str]) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(7.0, 5.6))
    fig.subplots_adjust(left=0.115, right=0.895, top=0.945, bottom=0.125)

    # 四象限底色
    ax.add_patch(Rectangle((-XMAX, 0), XMAX, YMAX * 1.18, facecolor=QUAD["ul"],
                           edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((0, 0), XMAX, YMAX * 1.18, facecolor=QUAD["ur"],
                           edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((-XMAX, -YMAX * 1.18), XMAX, YMAX * 1.18,
                           facecolor=QUAD["ll"], edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((0, -YMAX * 1.18), XMAX, YMAX * 1.18,
                           facecolor=QUAD["lr"], edgecolor="none", zorder=0))

    norm = Normalize(vmin=-6, vmax=6)
    ycut = -np.log10(P_CUT)

    for i, g in enumerate(groups[:2]):
        sub = df[df["group"] == g]
        sign = 1.0 if i == 0 else -1.0
        y = sign * sub["neglog"].to_numpy()
        x = np.clip(sub["log2FC"].to_numpy(), -XMAX, XMAX)
        colors = CMAP(norm(np.clip(sub["log2FC"].to_numpy(), -6, 6)))
        ns = (~sub["sig"]).to_numpy()
        ax.scatter(x[ns], y[ns], s=9, c=colors[ns], alpha=0.45,
                   linewidths=0.25, edgecolors="#4A4A4A", zorder=2)
        ax.scatter(x[~ns], y[~ns], s=15, c=colors[~ns], alpha=0.95,
                   linewidths=0.45, edgecolors="#1A1A1A", zorder=3)

        # 标签
        placed = []
        for _, r in sub[sub["label"] == 1].iterrows():
            yy = sign * r["neglog"]
            xx = float(np.clip(r["log2FC"], -XMAX, XMAX))
            dy = 0.75 * sign
            for _ in range(5):
                if not any(abs(xx - px) < 0.95 and abs(yy - py) < 1.25 for px, py in placed):
                    break
                yy += dy * 1.15
            placed.append((xx, yy))
            ax.text(xx, yy, r["gene"], ha="center", va="center", fontsize=4.6,
                    color="#333333", zorder=6,
                    path_effects=[pe.withStroke(linewidth=1.4, foreground="white")])

    # 阈值线
    ax.axhline(0, color="#2B2B2B", linewidth=0.9, zorder=4)
    for yv in (ycut, -ycut):
        ax.axhline(yv, color="#2B2B2B", linewidth=0.9, linestyle=(0, (4, 3)), zorder=4)
    for xv in (-LFC_CUT, LFC_CUT):
        ax.axvline(xv, color="#2B2B2B", linewidth=0.9, linestyle=(0, (1.5, 2)), zorder=4)

    # 象限标注
    ax.text(0.0, YMAX * 1.10, f"upper: {groups[0]}    |    lower (mirrored): {groups[1]}",
            fontsize=8, color="#333333", ha="center", va="bottom")
    ax.text(-XMAX + 0.25, YMAX * 1.02, f"{groups[0]}: down", fontsize=7.5,
            color="#2F6B45", va="top", ha="left", fontweight="bold")
    ax.text(XMAX - 0.25, YMAX * 1.02, f"{groups[0]}: up", fontsize=7.5,
            color="#8A6D1F", va="top", ha="right", fontweight="bold")
    ax.text(-XMAX + 0.25, -YMAX * 1.02, f"{groups[1]}: down", fontsize=7.5,
            color="#2B4F7A", va="bottom", ha="left", fontweight="bold")
    ax.text(XMAX - 0.25, -YMAX * 1.02, f"{groups[1]}: up", fontsize=7.5,
            color="#8A2B58", va="bottom", ha="right", fontweight="bold")

    ax.set_xlim(-XMAX, XMAX)
    ax.set_ylim(-YMAX * 1.18, YMAX * 1.18)
    ax.set_xticks([-6, -4, -2, 0, 2, 4, 6])
    ax.set_yticks([-25, -20, -15, -10, -5, 0, 5, 10, 15, 20, 25])
    ax.set_yticklabels([25, 20, 15, 10, 5, 0, 5, 10, 15, 20, 25])
    ax.set_xlabel("log2FC", fontsize=10.5)
    ax.set_ylabel("-log10(P value)", fontsize=10.5)
    ax.tick_params(axis="both", labelsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    # 色标
    import matplotlib as mpl2
    sm = mpl2.cm.ScalarMappable(norm=norm, cmap=CMAP)
    cax = fig.add_axes([0.905, 0.60, 0.016, 0.26])
    cb = fig.colorbar(sm, cax=cax)
    cb.set_label("log2FC", fontsize=8)
    cb.ax.tick_params(labelsize=7.5)
    cb.outline.set_linewidth(0.6)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, groups = load()
    df[["group", "gene", "log2FC", "p", "dir", "label"]].to_csv(
        OUT_DIR / f"{STEM}_分类结果.csv", index=False, encoding="utf-8-sig")

    # 数据自检：两组是否被填成同一份
    if len(groups) == 2:
        a = df[df["group"] == groups[0]].set_index("gene").sort_index()
        b = df[df["group"] == groups[1]].set_index("gene").sort_index()
        common = a.index.intersection(b.index)
        if len(common):
            d = float(np.abs(a.loc[common, "log2FC"] - b.loc[common, "log2FC"]).max())
            print(f"[自检] 两组的 log2FC 最大绝对差 = {d:.3e}"
                  f"{'  ← 两组数值完全相同，请检查数据！' if d == 0 else ''}")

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

    print(pd.crosstab(df["group"], df["dir"]).to_string())
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
