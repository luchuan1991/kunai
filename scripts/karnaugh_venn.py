# -*- coding: utf-8 -*-
"""Karnaugh 韦恩图（4 组 × 4×4 卡诺图版式）平台卡片复现

列编码 A|C，行编码 B|D：A 占左两列、C 交替（1,3 列）；B 占上两行、D 交替（1,3 行）
每格画一根高度 ∝ 元素数的色条，条上方标数字；空格留白。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Rectangle

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/Karnaugh韦恩图宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/Karnaugh韦恩图长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/Karnaugh韦恩图_平台复现")
BASENAME = "Karnaugh韦恩图_四组卡诺图"
PREVIEW = False

SETS = ["A", "B", "C", "D"]
# 16 格配色（柔和、低饱和，与平台观感接近），按 行*4+列 取用
PALETTE = ["#B59EA6", "#D093A5", "#B1A783", "#FC8D62",
           "#52C79E", "#7C93C8", "#8E97C4", "#B49ACB",
           "#9FC5E8", "#E8A87C", "#A8C686", "#D4A5A5",
           "#9BB7D4", "#C9B8D8", "#B0C4B1", "#E5C07B"]
BAR_W = 0.73          # 色条占格宽比例
PAD = 0.04            # 色条距格底
HEAD = 0.205          # 顶部留给数字的高度
TXT_GRAY = "#444444"


# ---------------------------------------------------------------- 数据
def load_sets():
    if USE_LONG:
        df = pd.read_excel(LONG, header=0)
        df.columns = ["elem", "grp"]
        df = df.dropna()
        df["grp"] = df["grp"].astype(str)
        names = [g for g in SETS if g in set(df["grp"])]
        sets = {g: set(df.loc[df["grp"] == g, "elem"].astype(str)) for g in names}
    else:
        df = pd.read_excel(WIDE, header=0)
        names = [str(c).strip() for c in df.columns]
        sets = {str(c).strip(): set(df[c].dropna().astype(str)) for c in df.columns}
    return names, sets


def combination_counts(sets):
    members: dict[str, set[str]] = {}
    for nm, els in sets.items():
        for e in els:
            members.setdefault(e, set()).add(nm)
    counts: dict[tuple, int] = {}
    for combo in members.values():
        key = tuple(sorted(combo))
        counts[key] = counts.get(key, 0) + 1
    return members, counts


def cell_of(combo) -> tuple[int, int]:
    """(行, 列)，行列均从 1 开始：列= A|C，行= B|D"""
    s = set(combo)
    col = {(True, True): 1, (True, False): 2, (False, True): 3, (False, False): 4}[
        ("A" in s, "C" in s)]
    row = {(True, True): 1, (True, False): 2, (False, True): 3, (False, False): 4}[
        ("B" in s, "D" in s)]
    return row, col


# ---------------------------------------------------------------- 绘制
def label(ax, x, y, letter, bar=False, fs=11.5):
    """文字标签；bar=True 时在上方画一条上划线（y 轴已反向，减 y 即向上）"""
    ax.text(x, y, letter, fontsize=fs, ha="center", va="center", color="black", zorder=20)
    if bar:
        ax.plot([x - 0.115, x + 0.115], [y - 0.165, y - 0.165],
                color="black", lw=1.1, solid_capstyle="butt", zorder=20, clip_on=False)


def draw(sets, counts, stem: Path):
    grid = np.zeros((5, 5), int)
    for combo, c in counts.items():
        r, cc = cell_of(combo)
        grid[r, cc] = c
    vmax = max(grid.max(), 1)

    fig = plt.figure(figsize=(4.6, 4.6), dpi=(110 if PREVIEW else 300), facecolor="white")
    ax = fig.add_axes([0.05, 0.05, 0.90, 0.90])
    ax.set_xlim(-0.50, 4.50)
    ax.set_ylim(4.50, -0.50)
    ax.set_aspect("equal")
    ax.axis("off")

    # 网格
    for i in range(5):
        ax.plot([0, 4], [i, i], color="black", lw=(2.0 if i in (0, 4) else 1.0), zorder=5)
        ax.plot([i, i], [0, 4], color="black", lw=(2.0 if i in (0, 4) else 1.0), zorder=5)

    # 色条 + 数字
    for r in range(1, 5):
        for c in range(1, 5):
            v = grid[r, c]
            if v <= 0:
                continue
            h = (1 - HEAD - PAD) * v / vmax
            x0 = c - 1 + (1 - BAR_W) / 2
            y0 = r - PAD - h
            ax.add_patch(Rectangle((x0, y0), BAR_W, h,
                                   facecolor=PALETTE[(r - 1) * 4 + c - 1],
                                   edgecolor="none", zorder=8))
            ax.text(c - 0.5, y0 - 0.035, str(v), fontsize=8.6, color=TXT_GRAY,
                    ha="center", va="bottom", zorder=12)

    # 四边标签：y 轴反向，y 越小越靠上
    label(ax, 1.0, -0.32, "A")
    label(ax, 3.0, -0.32, "A", bar=True)      # Ā
    label(ax, -0.34, 1.0, "B")
    label(ax, -0.34, 3.0, "B", bar=True)      # B̄
    for r in range(1, 5):                      # 右：D / D̄ 逐行
        label(ax, 4.34, r - 0.5, "D", bar=(r % 2 == 0))
    for c in range(1, 5):                      # 下：C / C̄ 逐列
        label(ax, c - 0.5, 4.34, "C", bar=(c % 2 == 0))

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
    members, counts = combination_counts(sets)
    print("分组:", {k: len(v) for k, v in sets.items()})
    print("元素总数:", len(members))
    rows = []
    for combo, c in sorted(counts.items(), key=lambda kv: (-len(kv[0]), kv[0])):
        r, cc = cell_of(combo)
        rows.append({"region": "∩".join(combo) if combo else "none", "n": c,
                     "row": r, "col": cc})
        print(f"  {'∩'.join(combo):<10} n={c:<3} -> 第{r}行 第{cc}列")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUTDIR / f"{BASENAME}_分区统计.csv", index=False, encoding="utf-8-sig")
    draw(sets, counts, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
