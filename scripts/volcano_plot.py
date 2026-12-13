# -*- coding: utf-8 -*-
"""火山图：log2FC vs -log10(p)，按显著性/分组着色。

规则（对齐平台）：
- p ≤ 阈值(默认 0.05) 为显著；且 log2FC>0 记 High、<0 记 Low
- group 列有值的点用该组颜色；group 为空时，显著者归 Hits、不显著归 Notsig
- label 列 = 1 的基因显示名称
- 阈值线 y = -log10(p threshold)，两侧渐变底色，顶部标注 Hits 计数

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/differential/火山图2.xlsx"
OUT_DIR = Path("D:/kunai/output/火山图2")
STEM = "火山图"

P_CUT = 0.05

C_HITS = "#E8402A"
C_NOT = "#6E6E6E"
GROUP_COLORS = {"A": "#2B5FD9", "B": "#8B5CF6", "C": "#2E9E4F", "D": "#25B0B0"}
C_LOW = "#2B4FD9"
C_HIGH = "#D93B2B"


def load() -> pd.DataFrame:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "name", df.columns[1]: "log2FC",
                            df.columns[2]: "pvalue", df.columns[3]: "group",
                            df.columns[4]: "label"})
    df["name"] = df["name"].astype(str).str.strip()
    df["group"] = df["group"].where(df["group"].notna(), None)
    df["group"] = df["group"].apply(lambda v: str(v).strip() if v is not None else None)
    df["log2FC"] = pd.to_numeric(df["log2FC"], errors="coerce")
    df["pvalue"] = pd.to_numeric(df["pvalue"], errors="coerce")
    df["label"] = pd.to_numeric(df["label"], errors="coerce").fillna(0).astype(int)
    df = df.dropna(subset=["log2FC", "pvalue"])
    df = df[df["pvalue"] > 0]
    df["neglog10p"] = -np.log10(df["pvalue"])
    df["sig"] = df["pvalue"] <= P_CUT
    return df


def classify(df: pd.DataFrame) -> pd.DataFrame:
    """分组成员用组色；未分组的按显著性归 Hits / Notsig。"""
    df = df.copy()
    grp = df["group"].fillna("")
    df["cls"] = np.where(grp != "", grp,
                         np.where(df["sig"], "Hits", "Notsig"))
    return df


def draw(df: pd.DataFrame) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
        "axes.linewidth": 0.9,
    })
    fig, ax = plt.subplots(figsize=(7.4, 4.9))
    fig.subplots_adjust(left=0.075, right=0.845, top=0.90, bottom=0.135)

    ycut = -np.log10(P_CUT)
    xabs = np.ceil(df["log2FC"].abs().max()) + 0.6
    ymax = df["neglog10p"].max() * 1.12
    ytop = ymax * 0.97

    # 两侧渐变底色（显著区，从中心向外加深）
    g = np.linspace(0, 1, 400).reshape(1, -1)
    cmap_l = LinearSegmentedColormap.from_list("bl", ["#FFFFFF", "#B2C1EE"])
    cmap_r = LinearSegmentedColormap.from_list("rd", ["#FFFFFF", "#F3B7B0"])
    # 左侧数组反转，使 x=0 处为白、向左逐渐加深，否则中心会拼出硬边
    ax.imshow(g[:, ::-1], extent=[-xabs, 0, ycut, ytop], aspect="auto", origin="lower",
              cmap=cmap_l, interpolation="bilinear", zorder=0, alpha=0.95)
    ax.imshow(g, extent=[0, xabs, ycut, ytop], aspect="auto", origin="lower",
              cmap=cmap_r, interpolation="bilinear", zorder=0, alpha=0.95)

    # 散点：先画不显著，再画显著，保证显著点在上层
    order = {"Notsig": 0, "Hits": 1}
    for cls in ["Notsig", "Hits"] + sorted(k for k in GROUP_COLORS):
        sub = df[df["cls"] == cls]
        if sub.empty:
            continue
        if cls == "Hits":
            c, s, a, z = C_HITS, 13, 0.85, 4
        elif cls == "Notsig":
            c, s, a, z = C_NOT, 8, 0.42, 2
        else:
            c, s, a, z = GROUP_COLORS[cls], 14, 0.9, 3
        ax.scatter(sub["log2FC"], sub["neglog10p"], s=s, c=c, alpha=a,
                   linewidths=0.25, edgecolors="white" if cls != "Notsig" else "none",
                   zorder=z)

    # 阈值线
    ax.axhline(ycut, color="#555555", linewidth=0.9, linestyle=(0, (4, 3)), zorder=5)

    # 顶部双向箭头 + Hits 计数
    n_low = int(((df["cls"] == "Hits") & (df["log2FC"] < 0)).sum())
    n_high = int(((df["cls"] == "Hits") & (df["log2FC"] > 0)).sum())
    ay = ytop * 1.035
    ax.annotate("", xy=(-xabs * 0.97, ay), xytext=(-0.02, ay),
                arrowprops=dict(arrowstyle="-|>", color=C_LOW, lw=1.1,
                                shrinkA=0, shrinkB=0, mutation_scale=11),
                zorder=6, annotation_clip=False)
    ax.annotate("", xy=(xabs * 0.97, ay), xytext=(0.02, ay),
                arrowprops=dict(arrowstyle="-|>", color=C_HIGH, lw=1.1,
                                shrinkA=0, shrinkB=0, mutation_scale=11),
                zorder=6, annotation_clip=False)
    ax.text(-xabs * 0.5, ay * 1.012, f"Hits in Low ({n_low})", ha="center",
            va="bottom", fontsize=8.2, color=C_LOW, fontweight="bold",
            clip_on=False)
    ax.text(xabs * 0.5, ay * 1.012, f"Hits in High ({n_high})", ha="center",
            va="bottom", fontsize=8.2, color=C_HIGH, fontweight="bold",
            clip_on=False)

    # 基因标签
    lab = df[df["label"] == 1].sort_values("neglog10p", ascending=False)
    placed = []
    for _, r in lab.iterrows():
        right = r["log2FC"] >= 0
        dx = 0.18 * xabs / 8 if right else -0.18 * xabs / 8
        px, py = r["log2FC"] + dx, r["neglog10p"] + 0.05
        for _ in range(6):   # 与已放置标签过近则上移
            if not any(abs(px - qx) < 1.05 and abs(py - qy) < 0.17 for qx, qy in placed):
                break
            py += 0.19
        placed.append((px, py))
        ax.text(px, py, r["name"], ha="left" if right else "right", va="bottom",
                fontsize=6.8, color="#C0392B", zorder=7)

    # 坐标轴
    ax.set_xlim(-xabs, xabs)
    ax.set_ylim(0, ymax)
    ax.set_xlabel("log2FC", fontsize=10)
    ax.set_ylabel("-log10Pvalue", fontsize=10)
    ax.tick_params(axis="both", labelsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    # 图例
    counts = df["cls"].value_counts()
    handles, labels = [], []
    for cls in ["Hits", "Notsig"] + sorted(k for k in GROUP_COLORS):
        if cls not in counts:
            continue
        color = C_HITS if cls == "Hits" else (C_NOT if cls == "Notsig" else GROUP_COLORS[cls])
        handles.append(Line2D([], [], marker="o", linestyle="", markersize=5.2,
                              markerfacecolor=color, markeredgecolor="white",
                              markeredgewidth=0.4))
        labels.append(f"{cls} ({counts[cls]})")
    ax.legend(handles, labels, loc="center left", bbox_to_anchor=(1.015, 0.52),
              frameon=False, fontsize=8, title="Group", title_fontsize=8.5,
              handletextpad=0.5, labelspacing=0.6, borderaxespad=0)

    # 总基因数
    ax.text(0.985, -0.115, f"{len(df)} genes", transform=ax.transAxes,
            ha="right", va="top", fontsize=7.6, color="#333333")
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = classify(load())
    df[["name", "log2FC", "pvalue", "group", "cls", "label"]].to_csv(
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

    print("总基因数:", len(df))
    print(df["cls"].value_counts().to_string())
    print("\n显著且未分组 — Low:",
          int(((df["cls"] == "Hits") & (df["log2FC"] < 0)).sum()),
          "High:", int(((df["cls"] == "Hits") & (df["log2FC"] > 0)).sum()))
    print("标签基因:", ", ".join(df.loc[df["label"] == 1, "name"].tolist()))
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
