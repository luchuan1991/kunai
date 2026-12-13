# -*- coding: utf-8 -*-
"""多组环形火山图：多个实验分组各占一个扇区，半径表示显著性。

判读规则（对齐平台，两个条件须同时满足）：
- up   : log2FC >  阈值 且 p < p 阈值
- down : log2FC < -阈值 且 p < p 阈值
- NS   : 其余

几何设计：
- 每组一个扇区，扇区内按基因顺序均匀分配角度
- 半径 r = r0 + k * (-log10 p)，r0 为彩色内环半径
- 扇区底色（浅米色）外缘随该组最大显著性自适应

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 逐基因分类表
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch, Wedge

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/differential/多组环形火山图.xlsx"
OUT_DIR = Path("D:/kunai/output/多组环形火山图")
STEM = "多组环形火山图"

P_CUT = 0.05
LFC_CUT = 1.0

R0 = 1.0          # 内环半径
R_SCALE = 0.62    # 半径缩放（-log10 p → 径向长度）
GAP_DEG = 8.0     # 扇区间隙

CLS_COLORS = {"up": "#D93B2B", "down": "#2B6FD9", "NS": "#8C8C8C"}
# 1→7 的 group 配色（与平台一致）
GROUP_COLORS = ["#9CC8E8", "#3A6BB5", "#5BA85A", "#E04A3A",
                "#F096A0", "#C9382A", "#F0A030"]


def load() -> pd.DataFrame:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "gene", df.columns[1]: "log2FC",
                            df.columns[2]: "p", df.columns[3]: "group",
                            df.columns[4]: "label"})
    df["log2FC"] = pd.to_numeric(df["log2FC"], errors="coerce")
    df["p"] = pd.to_numeric(df["p"], errors="coerce")
    df["label"] = pd.to_numeric(df["label"], errors="coerce").fillna(0).astype(int)
    df = df.dropna(subset=["log2FC", "p"])
    df = df[df["p"] >= 0]
    df["group"] = df["group"].astype(str).str.strip()
    # p = 0 无法取对数，截断到 1e-8
    df["p_plot"] = df["p"].replace(0, 1e-8)
    # 必须先取负再截断：写成 -log10(p).clip(upper=8) 时 clip 作用在负数上，等于没截断
    df["neglog10p"] = np.clip(-np.log10(df["p_plot"]), 0, 8)
    df["cls"] = np.where((df["p"] < P_CUT) & (df["log2FC"] > LFC_CUT), "up",
                np.where((df["p"] < P_CUT) & (df["log2FC"] < -LFC_CUT), "down", "NS"))
    return df


def draw(df: pd.DataFrame) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig = plt.figure(figsize=(7.4, 6.8))
    ax = fig.add_subplot(111, projection="polar")
    fig.subplots_adjust(left=0.03, right=0.78, top=0.97, bottom=0.09)
    ax.set_theta_zero_location("N")   # 0 度置于正上方
    ax.set_theta_direction(-1)        # 顺时针
    ax.grid(False)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines["polar"].set_visible(False)

    groups = list(pd.unique(df["group"]))
    try:
        groups = sorted(groups, key=lambda x: float(x))
    except ValueError:
        pass
    k = len(groups)
    span = 2 * np.pi / k
    pad = np.deg2rad(GAP_DEG) / 2

    # 先确定统一的外径，保证各扇区可比
    vqs = {}
    for g in groups:
        v = df.loc[df["group"] == g, "neglog10p"].to_numpy()
        vqs[g] = float(np.quantile(v, 0.97))
    # 用平方根压缩组间半径差异，否则极显著组会把其余扇区挤成薄片
    rmax = R0 + R_SCALE * np.sqrt(max(vqs.values())) * 1.15
    rmax = max(rmax, R0 + 1.2)

    import matplotlib.patheffects as pe
    for i, g in enumerate(groups):
        sub = df[df["group"] == g]
        v = sub["neglog10p"].to_numpy()
        r_out = R0 + R_SCALE * np.sqrt(vqs[g])

        th0 = i * span + pad
        th1 = (i + 1) * span - pad
        # 扇区底色
        ax.bar((th0 + th1) / 2, r_out - R0, width=th1 - th0, bottom=R0,
               color="#F7EDD8", edgecolor="none", align="center", zorder=0)
        # 组色内环
        ax.bar((th0 + th1) / 2, 0.10, width=th1 - th0, bottom=R0,
               color=GROUP_COLORS[i % len(GROUP_COLORS)], edgecolor="none",
               align="center", zorder=2)

        n = len(sub)
        ang = np.linspace(th0, th1, n + 2)[1:-1]
        rn = np.clip(v / vqs[g], 0, 1) ** 0.5
        r = R0 + (r_out - R0) * rn
        for cls, z, sz in (("NS", 3, 11), ("down", 4, 16), ("up", 4, 16)):
            m = (sub["cls"] == cls).to_numpy()
            if m.any():
                ax.scatter(ang[m], r[m], s=sz, c=CLS_COLORS[cls],
                           alpha=0.75 if cls == "NS" else 0.92,
                           linewidths=0.3, edgecolors="white", zorder=z)

        # 标签：沿径向外侧
        lab_idx = [j for j in range(n) if sub["label"].to_numpy()[j] == 1]
        placed = []
        for j in lab_idx:
            rr = min(r[j] + 0.20, rmax * 1.02)
            # 与同扇区已放置标签角度太近时，交替内外错开
            for _ in range(5):
                if not any(abs(ang[j] - a) < np.deg2rad(4.6)
                           and abs(rr - r_) < 0.30 for a, r_ in placed):
                    break
                rr += 0.30
            rr = min(rr, r_out * 0.985)   # 标签不得越出本组扇区
            placed.append((ang[j], rr))
            ax.text(ang[j], rr, sub["gene"].to_numpy()[j],
                    ha="center", va="center", fontsize=5.2, color="#4A4A4A", zorder=6,
                    path_effects=[pe.withStroke(linewidth=1.7, foreground="white")])

    # 中心白圆
    th = np.linspace(0, 2 * np.pi, 240)
    ax.fill_between(th, 0, R0, color="white", zorder=5, linewidth=0)
    ax.set_ylim(0, rmax * 1.02)

    # 图例：分类
    n_up = int((df["cls"] == "up").sum())
    n_dn = int((df["cls"] == "down").sum())
    n_ns = int((df["cls"] == "NS").sum())
    leg1 = ax.legend(
        handles=[Line2D([], [], marker="o", linestyle="", markersize=5.5,
                        markerfacecolor=CLS_COLORS["up"], markeredgecolor="white",
                        label=f"up ({n_up})"),
                 Line2D([], [], marker="o", linestyle="", markersize=5.5,
                        markerfacecolor=CLS_COLORS["down"], markeredgecolor="white",
                        label=f"down ({n_dn})"),
                 Line2D([], [], marker="o", linestyle="", markersize=5.5,
                        markerfacecolor=CLS_COLORS["NS"], markeredgecolor="white",
                        label=f"NS ({n_ns})")],
        loc="upper left", bbox_to_anchor=(0.96, 0.98), frameon=False, fontsize=8.5,
        handletextpad=0.5, labelspacing=0.7, borderaxespad=0)
    ax.add_artist(leg1)

    gh = [Patch(facecolor=GROUP_COLORS[i % len(GROUP_COLORS)], edgecolor="none",
                label=str(g)) for i, g in enumerate(groups)]
    ax.legend(handles=gh, loc="lower center", bbox_to_anchor=(0.46, -0.055),
              ncol=len(groups), frameon=False, fontsize=8.5, handlelength=0.9,
              handleheight=0.9, columnspacing=1.1, handletextpad=0.4,
              borderaxespad=0)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = load()
    df[["gene", "log2FC", "p", "group", "cls", "label"]].to_csv(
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

    print("总数", len(df))
    print(pd.crosstab(df["group"], df["cls"]).to_string())
    print(df["cls"].value_counts().to_string())
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
