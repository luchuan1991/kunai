# -*- coding: utf-8 -*-
"""多组字母标识图（带误差棒的折线 + 组内多重比较字母）。

口径对齐平台：
- 多重比较算法：Fisher's LSD（合并误差 MSE，df = N - k）
- 误差棒：标准误（SE = SD / sqrt(n)）
- 字母：每组（A / B）在自己的时间点上做 CLD，a 为该组最高均值

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 均值/SE/字母表 + 两两比较表
"""

from __future__ import annotations

import sys
from itertools import combinations
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anova_plot import cld  # 复用 compact letter display 实现

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/group_compare/多组字母标识图.xlsx"
OUT_DIR = Path("D:/kunai/output/多组字母标识图")
STEM = "多组字母标识图"

C_B = "#E8402A"   # B 组（方形，红）
C_A = "#3B3BD6"   # A 组（圆形，蓝）


def fisher_lsd(groups: list[np.ndarray]) -> np.ndarray:
    """Fisher's LSD：合并误差的 t 检验，返回 p 矩阵。"""
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    sse = sum(((g - g.mean()) ** 2).sum() for g in groups)
    dfe = int(n.sum() - k)
    mse = sse / dfe
    pmat = np.ones((k, k))
    for i, j in combinations(range(k), 2):
        se = np.sqrt(mse * (1 / n[i] + 1 / n[j]))
        t = (groups[i].mean() - groups[j].mean()) / se
        p = 2 * stats.t.sf(abs(t), dfe)
        pmat[i, j] = pmat[j, i] = p
    return pmat


def build(df: pd.DataFrame):
    times = [c for c in df.columns if c != "group"]
    out_rows = []
    letters_by_group = {}
    lsr = {}
    for gname, sub in df.groupby("group", sort=True):
        cols = [sub[t].to_numpy(float) for t in times]
        means = np.array([c.mean() for c in cols])
        ses = np.array([c.std(ddof=1) / np.sqrt(len(c)) for c in cols])
        pmat = fisher_lsd(cols)
        let, _ = cld(pd.DataFrame(pmat, index=times, columns=times), times, means)
        letters_by_group[gname] = let
        lsr[gname] = (means, ses)
        for i, t in enumerate(times):
            out_rows.append({"group": gname, "time": int(t), "n": len(cols[i]),
                             "mean": means[i], "sd": cols[i].std(ddof=1),
                             "se": ses[i], "letter": let[t]})
    return pd.DataFrame(out_rows), letters_by_group, lsr, times


def draw(desc: pd.DataFrame, letters_by_group, lsr, times) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
        "axes.linewidth": 0.9,
    })
    fig, ax = plt.subplots(figsize=(5.4, 5.2))
    fig.subplots_adjust(left=0.145, right=0.965, top=0.965, bottom=0.115)

    style = {"A": dict(color=C_A, marker="o", ls="-"),
             "B": dict(color=C_B, marker="s", ls="-")}

    ymax_data = 0.0
    for g in ("A", "B"):
        m, s = lsr[g]
        st = style[g]
        ax.errorbar([int(t) for t in times], m, yerr=s, fmt=st["marker"] + "-",
                    color=st["color"], ecolor=st["color"], linewidth=1.3,
                    markersize=5.2, markeredgecolor=st["color"],
                    markerfacecolor=st["color"], elinewidth=0.9,
                    capsize=2.8, capthick=0.9, zorder=3)
        ymax_data = max(ymax_data, float((m + s).max()))

    # 字母：A 组放在数据点下方、B 组放在上方，避免两条线靠近时互相遮挡；
    # A 组若误差棒过长（如含离群值的时点）则改放上方，避免压住自己的误差棒
    for g in ("A", "B"):
        m, s = lsr[g]
        for i, t in enumerate(times):
            below = (g == "A") and (s[i] < 1.0)
            if below:
                yy, va = m[i] - s[i] - 0.46, "center"
            else:
                yy, va = m[i] + s[i] + 0.34, "bottom"
            ax.text(int(t), yy, letters_by_group[g][t], ha="center", va=va,
                    fontsize=6.8, color="#2B2B2B", zorder=6)

    ax.set_xlim(7.3, 21.2)
    ax.set_ylim(23.5, 45.5)
    ax.set_xticks([8, 10, 12, 14, 16, 18, 20])
    ax.set_yticks([24, 27, 30, 33, 36, 39, 42, 45])
    ax.tick_params(axis="both", labelsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    ax.legend(handles=[Line2D([], [], color=C_A, marker="o", linestyle="-",
                              markersize=5.2, linewidth=1.3, label="A"),
                       Line2D([], [], color=C_B, marker="s", linestyle="-",
                              markersize=5.2, linewidth=1.3, label="B")],
              loc="upper left", bbox_to_anchor=(0.015, 0.995), frameon=False,
              fontsize=9, handlelength=1.6, labelspacing=0.45, borderaxespad=0)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df["group"] = df["group"].astype(str).str.strip()

    desc, letters, lsr, times = build(df)
    desc.to_csv(OUT_DIR / f"{STEM}_均值与字母.csv", index=False, encoding="utf-8-sig")

    fig = draw(desc, letters, lsr, times)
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

    print(desc.round(3).to_string(index=False))
    for g in ("A", "B"):
        print(g, "".join(letters[g][t] for t in times))
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
