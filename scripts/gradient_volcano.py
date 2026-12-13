# -*- coding: utf-8 -*-
"""渐变火山图：颜色与点大小同时编码显著性（-log10 p）。

坐标：x = log2FC，y = -log10(p)
颜色：-log10(p) 连续映射（蓝→青→黄→红），用对数归一化避免极值把中间颜色压扁
大小：同样随 -log10(p) 增大，用幂函数压缩

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 分类表
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm, Normalize
from matplotlib.patches import Rectangle

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/differential/渐变火山图.xlsx"
OUT_DIR = Path("D:/kunai/output/渐变火山图")
STEM = "渐变火山图"

P_CUT = 0.05
XMAX = 8.0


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
    df["x"] = np.clip(df["log2FC"], -XMAX, XMAX)
    df["sig"] = (df["p"] < P_CUT)
    return df


def draw(df: pd.DataFrame) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(6.6, 5.4))
    fig.subplots_adjust(left=0.115, right=0.90, top=0.955, bottom=0.125)

    ymax = float(df["neglog"].max()) * 1.04

    # 左右底色（负 / 正）
    ax.add_patch(Rectangle((-XMAX, 0), XMAX, ymax, facecolor="#F7E9F0",
                           edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((0, 0), XMAX, ymax, facecolor="#EAF5EC",
                           edgecolor="none", zorder=0))

    norm = LogNorm(vmin=max(df["neglog"].min(), 0.05),
                   vmax=float(df["neglog"].max()))
    cmap = plt.get_cmap("Spectral_r")
    v = df["neglog"].to_numpy()
    # 大小：幂函数压缩，极显著点不至于撑爆画面
    size = 6.0 + 46.0 * (v / v.max()) ** 0.42

    ax.scatter(df["x"], df["neglog"], s=size, c=v, cmap=cmap, norm=norm,
               linewidths=0.25, edgecolors="white", alpha=0.95, zorder=3)

    # 阈值
    ax.axvline(0, color="#555555", linewidth=0.9, zorder=4)
    ax.axhline(-np.log10(P_CUT), color="#555555", linewidth=0.9,
               linestyle=(0, (4, 3)), zorder=4)

    # 标签
    placed = []
    for _, r in df[df["label"] == 1].iterrows():
        xx, yy = float(r["x"]), float(r["neglog"])
        for _ in range(4):
            if not any(abs(xx - px) < 1.05 and abs(yy - py) < ymax * 0.055
                       for px, py in placed):
                break
            yy += ymax * 0.030
        yy = min(yy, ymax * 0.965)   # 不推到画布顶端
        placed.append((xx, yy))
        ax.text(xx, yy + ymax * 0.018, r["gene"], ha="center", va="bottom",
                fontsize=6.4, color="#3A3A3A", zorder=6,
                path_effects=[pe.withStroke(linewidth=1.6, foreground="white")])

    ax.set_xlim(-XMAX, XMAX)
    ax.set_ylim(0, ymax)
    ax.set_xlabel("Log2FC", fontsize=10.5)
    ax.set_ylabel("-Log10(p-value)", fontsize=10.5)
    ax.tick_params(axis="both", labelsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    # 色标：图内左上角，避免与 y 轴标题抢位置
    sm = mpl.cm.ScalarMappable(norm=norm, cmap=cmap)
    cax = ax.inset_axes([0.030, 0.700, 0.022, 0.235])
    cb = fig.colorbar(sm, cax=cax)
    ticks = [0.1, 0.5, 1, 5, 10, 28]
    cb.set_ticks([t for t in ticks if norm.vmin <= t <= norm.vmax])
    cb.ax.set_yticklabels(["0.1", "0.5", "1", "5", "10", "25"][:len(cb.get_ticks())])
    cb.ax.minorticks_off()
    cb.set_label("-log10(p)", fontsize=7, labelpad=3)
    cb.ax.yaxis.set_label_position("right")
    cb.ax.tick_params(labelsize=6.6, length=2, width=0.5)
    cb.outline.set_linewidth(0.5)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = load()
    df[["gene", "log2FC", "p", "neglog", "label"]].to_csv(
        OUT_DIR / f"{STEM}_数据.csv", index=False, encoding="utf-8-sig")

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

    print(f"n={len(df)}  显著(p<0.05)={int(df['sig'].sum())}  "
          f"标签={int((df['label'] == 1).sum())}")
    print(f"-log10(p): {df['neglog'].min():.2f} ~ {df['neglog'].max():.2f}, "
          f"中位 {df['neglog'].median():.2f}")
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
