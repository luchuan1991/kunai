# -*- coding: utf-8 -*-
"""UpSet 韦恩图（交集柱状图 + 点阵）平台卡片复现

上：每个交集的元素数（柱状图 + 数值）
下：点阵，实心点=该交集包含此集合（按集合着色），空心点=不含；竖线连接
左：各集合大小（横向条 + 数值）
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle, Rectangle

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/UpSet韦恩图宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/UpSet韦恩图长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/UpSet韦恩图_平台复现")
BASENAME = "UpSet韦恩图_四组交集"
PREVIEW = False
MAXCOL = 25

SET_COLORS = ["#4DBF9A", "#F58B5A", "#7C93CB", "#E58AC6", "#C9B45C", "#8FB3C9"]
BAR_COLORS = ["#F08A5D", "#56BFA0", "#8C9BD1", "#A98BCB", "#EE8FC8", "#C4B47C",
              "#A0A7BE", "#6FB8B6", "#B49BB0", "#E39BAE", "#C0857F", "#F58F8B"]
EMPTY = "#D9D5C7"


# ---------------------------------------------------------------- 数据
def load_sets():
    if USE_LONG:
        df = pd.read_excel(LONG, header=0)
        df.columns = ["elem", "grp"]
        df = df.dropna()
        df["grp"] = df["grp"].astype(str)
        names = list(dict.fromkeys(df["grp"]))
        sets = {g: set(df.loc[df["grp"] == g, "elem"].astype(str)) for g in names}
    else:
        df = pd.read_excel(WIDE, header=0)
        names = [str(c).strip() for c in df.columns]
        sets = {str(c).strip(): set(df[c].dropna().astype(str)) for c in df.columns}
    return names, sets


def intersections(sets):
    mem: dict[str, set[int]] = {}
    for i, nm in enumerate(sets):
        for e in sets[nm]:
            mem.setdefault(e, set()).add(i)
    cnt: dict[frozenset, int] = {}
    for idx in mem.values():
        k = frozenset(idx)
        cnt[k] = cnt.get(k, 0) + 1
    return mem, cnt


# ---------------------------------------------------------------- 绘制
def draw(names, sets, cnt, stem: Path):
    n = len(names)
    cols = sorted(cnt.items(), key=lambda kv: (-kv[1], sorted(kv[0])))
    cols = cols[:MAXCOL]
    xs = np.arange(len(cols))
    vals = [v for _, v in cols]
    vmax = max(vals) if vals else 1
    smax = max(len(s) for s in sets.values())

    fig = plt.figure(figsize=(6.2, 5.0), dpi=(110 if PREVIEW else 300), facecolor="white")
    axb = fig.add_axes([0.235, 0.395, 0.735, 0.545])     # 上：交集柱
    axm = fig.add_axes([0.235, 0.075, 0.735, 0.285])     # 下：点阵
    axl = fig.add_axes([0.015, 0.075, 0.195, 0.285])     # 左：集合大小

    # ---- 交集柱
    barw = 0.62
    for i, (_, v) in enumerate(cols):
        axb.bar(i, v, width=barw, color=BAR_COLORS[i % len(BAR_COLORS)],
                edgecolor="none", zorder=3)
        axb.text(i, v + vmax * 0.012, str(v), ha="center", va="bottom", fontsize=7.6,
                 color="#222222")
    axb.set_xlim(-0.75, len(cols) - 0.25)
    axb.set_ylim(0, vmax * 1.14)
    ticks = np.arange(0, vmax + 1, 2 if vmax <= 16 else max(2, int(vmax / 8)))
    axb.set_yticks(ticks)
    axb.set_yticklabels([str(t) for t in ticks], fontsize=8)
    axb.set_xticks([])
    axb.set_ylabel("Intersection Size", fontsize=9.5)
    axb.tick_params(axis="y", length=3, width=0.8, pad=2)
    for sp in ("top", "right"):
        axb.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        axb.spines[sp].set_linewidth(1.0)
        axb.spines[sp].set_color("#222222")

    # ---- 点阵
    axm.set_xlim(-0.75, len(cols) - 0.25)
    axm.set_ylim(-0.7, n - 0.3)
    axm.axis("off")
    for i, (combo, _) in enumerate(cols):
        act = [n - 1 - k for k in sorted(combo)]        # A 在最下面
        if len(act) > 1:
            axm.plot([i, i], [min(act), max(act)], color=BAR_COLORS[i % len(BAR_COLORS)],
                     lw=3.2, alpha=0.85, solid_capstyle="round", zorder=2)
        for k in range(n):
            on = (n - 1 - k) in act
            axm.scatter([i], [k], s=95,
                        c=[SET_COLORS[k % len(SET_COLORS)] if on else EMPTY],
                        edgecolors="none", zorder=4)
    for k in range(n):
        axm.text(-0.62, k, names[k], ha="right", va="center", fontsize=9.5, color="#222222")

    # ---- 集合大小
    axl.set_xlim(0, smax * 1.35)
    axl.set_ylim(-0.7, n - 0.3)
    for k in range(n):
        v = len(sets[names[k]])
        axl.barh(k, v, height=0.62, color=SET_COLORS[k % len(SET_COLORS)],
                 edgecolor="none", zorder=3)
        axl.text(v + smax * 0.03, k, str(v), va="center", ha="left", fontsize=7.4,
                 color="#222222")
    axl.set_yticks([])
    axl.set_xticks([0, smax // 2, smax])
    axl.set_xticklabels(["0", str(smax // 2), str(smax)], fontsize=7.4)
    axl.set_xlabel("Set Size", fontsize=9.5, labelpad=3)
    axl.tick_params(axis="x", length=2.5, width=0.7, pad=1)
    for sp in ("top", "right", "left"):
        axl.spines[sp].set_visible(False)
    axl.spines["bottom"].set_linewidth(0.9)
    axl.spines["bottom"].set_color("#222222")

    OUTDIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(stem.with_suffix(".png"), dpi=(110 if PREVIEW else 300),
                facecolor="white", transparent=False)
    if not PREVIEW:
        fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
        fig.savefig(stem.with_suffix(".svg"), facecolor="white")
        fig.savefig(stem.with_suffix(".tif"), dpi=300, facecolor="white",
                    pil_kwargs={"compression": "tiff_lzw"})
        from PIL import Image
        for ext, kw in ((".png", {"dpi": (300, 300)}),
                        (".tif", {"dpi": (300, 300), "compression": "tiff_lzw"})):
            f = stem.with_suffix(ext)
            Image.open(f).convert("RGB").save(f, **kw)
    plt.close(fig)


def main():
    names, sets = load_sets()
    mem, cnt = intersections(sets)
    print("分组:", {k: len(v) for k, v in sets.items()}, "并集:", len(mem))
    rows = []
    for combo, c in sorted(cnt.items(), key=lambda kv: (-kv[1], sorted(kv[0]))):
        lbl = "∩".join(names[i] for i in sorted(combo))
        print(f"  {lbl:<16} n={c}")
        rows.append({"intersection": lbl, "n": c})
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUTDIR / f"{BASENAME}_交集统计.csv", index=False,
                              encoding="utf-8-sig")
    draw(names, sets, cnt, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
