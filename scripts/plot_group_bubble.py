#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
分组气泡图（Group Bubble Chart）科研级复现
-------------------------------------------------
复现平台「分组气泡图」卡片版式：
  · 横轴 = 脂质 Class（GL / GP / SP），组间以细竖线分隔，组内随机抖动避让
  · 纵轴 = log2(FC)
  · 气泡颜色 = Sub Class，同一 Class 下取同一色系的不同明度
  · 气泡大小 ∝ P-value（平台口径：P 越大，气泡越大）

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF(LZW,300dpi)，均为白底、无标题栏、可直接投稿。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator

# ----------------------------------------------------------------------------- 参数
DATA = Path(__file__).resolve().parents[1] / "data/charts/scatter_line/分组气泡图.xlsx"
OUTDIR = Path(r"D:/kunai/outputs/分组气泡图")
STEM = "分组气泡图"

SEED = 20261130
SIZE_MIN, SIZE_MAX = 22.0, 210.0          # 气泡面积（pt^2）上下限
SIZE_TICKS = [0.005, 0.010, 0.020]        # 图例中展示的 P 值

# Class -> Sub Class -> 颜色（同 Class 同色系）
PALETTE = {
    "GL": {"DG": "#A6392B"},
    "GP": {"LPC": "#F2A0BD", "PC": "#D6215F", "PE": "#8B1140"},
    "SP": {"SM": "#1B2C7A"},
}
CLASS_ORDER = ["GL", "GP", "SP"]

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 9,
    "axes.linewidth": 0.8,
    "axes.edgecolor": "#4D4D4D",
    "xtick.color": "#333333",
    "ytick.color": "#333333",
    "pdf.fonttype": 42,      # TrueType，便于期刊排版
    "ps.fonttype": 42,
    "svg.fonttype": "none",  # SVG 保留可编辑文本
})


def load_data(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path)
    df.columns = [str(c).strip() for c in df.columns]
    need = {"Metabolites", "Class", "Sub Class", "log2FC", "Pvalue"}
    missing = need - set(df.columns)
    if missing:
        raise ValueError(f"缺少列: {sorted(missing)}")
    df["Pvalue"] = pd.to_numeric(df["Pvalue"], errors="coerce")
    df["log2FC"] = pd.to_numeric(df["log2FC"], errors="coerce")
    return df.dropna(subset=["log2FC", "Pvalue"]).reset_index(drop=True)


def size_map(p: np.ndarray, p_lo: float, p_hi: float) -> np.ndarray:
    """面积随 P 值线性增长（平台口径：P 越大气泡越大）。"""
    frac = (p - p_lo) / (p_hi - p_lo) if p_hi > p_lo else np.full_like(p, 0.5)
    frac = np.clip(frac, 0.0, 1.0)
    return SIZE_MIN + frac * (SIZE_MAX - SIZE_MIN)


def deoverlap(xs, ys, cls, classes, rng, y_tol_frac=0.055, min_dx=0.16, iters=260):
    """同 Class 内水平避让：纵向过近的点沿 x 推开，避免气泡互相遮盖。

    y_tol_frac : 纵向“过近”阈值（占 y 轴总跨度的比例）
    min_dx     : 两点允许的最小水平间距（单位：组宽 = 1）
    """
    xs = xs.astype(float).copy()
    span = float(np.nanmax(ys) - np.nanmin(ys)) or 1.0
    y_tol = span * y_tol_frac
    lo_off, hi_off = 0.06, 0.94          # 组内可用横向范围
    for _ in range(iters):
        moved = False
        for c in classes:
            idx = np.where(cls == c)[0]
            for a in range(len(idx)):
                for b in range(a + 1, len(idx)):
                    i, j = idx[a], idx[b]
                    if abs(ys[i] - ys[j]) >= y_tol:
                        continue
                    d = xs[j] - xs[i]
                    if abs(d) >= min_dx:
                        continue
                    push = (min_dx - abs(d)) / 2 + 1e-3
                    s = 1.0 if d >= 0 else -1.0
                    if abs(d) < 1e-9:
                        s = 1.0 if rng.random() > 0.5 else -1.0
                    xs[i] -= push * s
                    xs[j] += push * s
                    moved = True
            gi = classes.index(c)
            xs[idx] = np.clip(xs[idx], gi + lo_off, gi + hi_off)
        if not moved:
            break
    return xs


def build_legend(ax, classes, sub_of_class, p_lo, p_hi):
    """左侧图例：Class 分组的 Sub Class 颜色；右侧图例：P-value 尺寸。"""
    handles, labels, header_idx = [], [], []
    handles.append(Line2D([], [], linestyle="none", marker="", color="none"))
    labels.append("Class")
    header_idx.append(0)

    for cls in classes:
        handles.append(Line2D([], [], linestyle="none", marker="", color="none"))
        labels.append(cls)
        header_idx.append(len(labels) - 1)
        for sub in sub_of_class[cls]:
            handles.append(Line2D([], [], linestyle="none", marker="o", markersize=5.2,
                                  markerfacecolor=PALETTE[cls][sub],
                                  markeredgecolor="white", markeredgewidth=0.5))
            labels.append(f"  {sub}")

    leg = ax.legend(handles, labels, loc="upper left", bbox_to_anchor=(1.02, 1.00),
                    frameon=False, borderaxespad=0, handletextpad=0.7,
                    labelspacing=0.55, fontsize=8.2)
    for txt in leg.get_texts():
        txt.set_color("#1A1A1A")
    for i in header_idx:
        leg.get_texts()[i].set_fontweight("bold")

    # P-value 尺寸图例
    ph = [Line2D([], [], linestyle="none", marker="o",
                 markersize=np.sqrt(s), markerfacecolor="#6E6E6E",
                 markeredgecolor="white", markeredgewidth=0.5,
                 label=f"{t:.3f}".rstrip("0").rstrip(".")) for s, t in
          zip(size_map(np.array(SIZE_TICKS), p_lo, p_hi), SIZE_TICKS)]
    leg2 = ax.legend(handles=ph, title="P-value", loc="lower left",
                     bbox_to_anchor=(1.02, 0.02), frameon=False, borderaxespad=0,
                     handletextpad=0.9, labelspacing=0.55, fontsize=8.2,
                     title_fontsize=8.6)
    leg2.get_title().set_color("#1A1A1A")
    for txt in leg2.get_texts():
        txt.set_color("#1A1A1A")
    ax.add_artist(leg)


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df = load_data(DATA)

    classes = [c for c in CLASS_ORDER if c in set(df["Class"])]
    classes += [c for c in df["Class"].unique() if c not in classes]
    sub_of_class = {c: list(dict.fromkeys(df.loc[df["Class"] == c, "Sub Class"])) for c in classes}

    rng = np.random.default_rng(SEED)
    xs, sizes = [], []
    for _, row in df.iterrows():
        gi = classes.index(row["Class"])
        xs.append(gi + 0.5 + rng.uniform(-0.36, 0.36))
        if row["Sub Class"] not in PALETTE.get(row["Class"], {}):
            PALETTE.setdefault(row["Class"], {})[row["Sub Class"]] = "#808080"

    xs = np.array(xs, dtype=float)
    ys = df["log2FC"].to_numpy(float)
    xs = deoverlap(xs, ys, df["Class"].to_numpy(), classes, rng)

    p = df["Pvalue"].to_numpy(float)
    sizes = size_map(p, p.min(), p.max())
    colors = [PALETTE[r["Class"]][r["Sub Class"]] for _, r in df.iterrows()]

    fig, ax = plt.subplots(figsize=(6.4, 4.5), dpi=300)
    fig.subplots_adjust(left=0.10, right=0.70, top=0.94, bottom=0.14)

    ax.scatter(xs, df["log2FC"], s=sizes, c=colors, edgecolors="white",
               linewidths=0.6, alpha=0.95, zorder=3)

    # 组间分隔线（略超出绘图区，模仿卡片版式）
    for k in range(1, len(classes)):
        ax.axvline(k, color="#BFBFBF", lw=0.7, ls="-", zorder=1,
                   ymin=-0.06, ymax=1.06, clip_on=False)
    # 零线
    ax.axhline(0, color="#B0B0B0", lw=0.7, ls=(0, (3, 3)), zorder=1)

    ax.set_xlim(0, len(classes))
    pad = (df["log2FC"].max() - df["log2FC"].min()) * 0.14
    ax.set_ylim(df["log2FC"].min() - pad, df["log2FC"].max() + pad)

    ax.set_xticks([i + 0.5 for i in range(len(classes))])
    ax.set_xticklabels(classes, fontsize=8.6, color="#333333")
    ax.tick_params(axis="x", length=0, pad=5)

    yt = np.arange(-0.1, 0.4, 0.1)
    ax.yaxis.set_major_locator(FixedLocator(np.round(yt, 2)))
    ax.set_yticklabels([f"{v:.1f}" for v in yt], fontsize=8.4)
    ax.tick_params(axis="y", length=2.6, width=0.7, pad=4)

    ax.set_ylabel("log2(FC)", fontsize=9.6, labelpad=6)
    ax.set_xlabel("Lipid Classification", fontsize=9.6, labelpad=7)

    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#7F7F7F")
        ax.spines[side].set_linewidth(0.8)

    build_legend(ax, classes, sub_of_class, p.min(), p.max())

    base = OUTDIR / STEM
    fig.savefig(f"{base}.png", dpi=300, facecolor="white", edgecolor="none",
                bbox_inches="tight", pad_inches=0.12, transparent=False)
    fig.savefig(f"{base}.pdf", facecolor="white", bbox_inches="tight", pad_inches=0.12)
    fig.savefig(f"{base}.svg", facecolor="white", bbox_inches="tight", pad_inches=0.12)
    fig.savefig(f"{base}.tiff", dpi=300, facecolor="white", bbox_inches="tight",
                pad_inches=0.12, pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)

    # 压平 alpha 通道：投稿要求 RGB、无透明层
    from PIL import Image
    for ext, kw in (("png", {"compression": "tiff_lzw"}), ("tiff", {"compression": "tiff_lzw"})):
        f = Path(f"{base}.{ext}")
        im = Image.open(f)
        if im.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            im_rgba = im.convert("RGBA")
            bg.paste(im_rgba, mask=im_rgba.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        if ext == "tiff":
            im.save(f, dpi=(300, 300), compression="tiff_lzw")
        else:
            im.save(f, dpi=(300, 300), optimize=True)


    # 统计信息（便于核对）
    print(f"样本数 n = {len(df)}")
    print(f"Class = {classes}")
    print(f"Sub Class = { {c: sub_of_class[c] for c in classes} }")
    print(f"log2FC 范围 = [{df['log2FC'].min():.4f}, {df['log2FC'].max():.4f}]")
    print(f"P 范围 = [{p.min():.6f}, {p.max():.6f}]")
    print(f"上调(|FC|>0 且 log2FC>0) = {(df['log2FC'] > 0).sum()}，下调 = {(df['log2FC'] < 0).sum()}")
    for ext in ("png", "pdf", "svg", "tiff"):
        f = Path(f"{base}.{ext}")
        print(f"{f}  {f.stat().st_size/1024:.1f} KB")


if __name__ == "__main__":
    main()
