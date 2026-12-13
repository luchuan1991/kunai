# -*- coding: utf-8 -*-
"""矩阵星标柱状图：宽表（首列分组、其余每列一个物质）→ 多面板误差柱状图 + 两两比较星号

版式（对照平台卡片）：3 列 × 2 行面板矩阵，每个面板一个物质；
柱顶误差棒默认标准差，柱下方贴一条同色标带；
两两比较（或对照组比较）的 P 值以 6 层括号 + 星号标注：
    *** p<0.001, ** p<0.01, * p<0.05, ns p>=0.05

输出：output/矩阵星标柱状图/矩阵星标柱状图.{png,pdf,svg,tif}
      output/矩阵星标柱状图/两两比较结果.{xlsx,csv}
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/矩阵星标柱状图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/矩阵星标柱状图")

COMPARE = "pairwise"      # pairwise | control
TEST = "t_test"           # t_test | wilcox_test
ERR = "sd"                # sd | se | ci
ALPHA = 0.05

COLORS = ["#D3D3D3", "#9DB2CE", "#6E9C93", "#E8A87C"]
EDGE = "#2B2B2B"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def err_value(x: np.ndarray) -> float:
    n = len(x)
    sd = x.std(ddof=1)
    if ERR == "sd":
        return sd
    if ERR == "se":
        return sd / np.sqrt(n)
    tcrit = stats.t.ppf(0.975, n - 1)
    return tcrit * sd / np.sqrt(n)


def pvalue(a: np.ndarray, b: np.ndarray) -> float:
    if TEST == "wilcox_test":
        return float(stats.mannwhitneyu(a, b, alternative="two-sided").pvalue)
    return float(stats.ttest_ind(a, b, equal_var=True).pvalue)


def brackets_for(n: int) -> list[tuple[int, int]]:
    """按跨度升序给出待标注的比较对。"""
    if COMPARE == "control":
        pairs = [(0, j) for j in range(1, n)]
    else:
        pairs = list(combinations(range(n), 2))
    pairs.sort(key=lambda ij: (ij[1] - ij[0], ij[0]))
    return pairs


def assign_levels(pairs: list[tuple[int, int]]) -> list[int]:
    """跨度优先分层：跨度小的先占低层，同跨度自左而右各占一层（与平台版式一致）。"""
    levels = [0] * len(pairs)
    base = 0
    k = 0
    while k < len(pairs):
        span = pairs[k][1] - pairs[k][0]
        e = k
        while e < len(pairs) and pairs[e][1] - pairs[e][0] == span:
            levels[e] = base + (e - k)
            e += 1
        base += e - k
        k = e
    return levels


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    groups = list(df.iloc[:, 0].astype(str))
    order = list(dict.fromkeys(groups))
    variables = list(df.columns[1:])
    data = {g: df[df.iloc[:, 0].astype(str) == g][variables].to_numpy(float) for g in order}

    ncol, nrow = 3, int(np.ceil(len(variables) / 3))
    fig, axes = plt.subplots(nrow, ncol, figsize=(8.4, 2.85 * nrow + 0.35))
    axes = np.atleast_2d(axes).ravel()

    recs = []
    for k, var in enumerate(variables):
        ax = axes[k]
        vals = [data[g][:, k] for g in order]
        means = np.array([v.mean() for v in vals])
        errs = np.array([err_value(v) for v in vals])

        x = np.arange(len(order))
        bw = 0.72
        for i, g in enumerate(order):
            ax.bar(x[i], means[i], bw, color=COLORS[i % len(COLORS)],
                   edgecolor=EDGE, linewidth=0.7, zorder=3)
            ax.errorbar(x[i], means[i], yerr=[[0.0], [errs[i]]], fmt="none",
                        ecolor=EDGE, elinewidth=0.8, capsize=3.0, capthick=0.8, zorder=4)

        # 柱下方同色标带（复刻平台版式的 x 轴色条）
        for i in range(len(order)):
            ax.add_patch(Rectangle((i - bw / 2, -0.020), bw, 0.020,
                                   transform=ax.get_xaxis_transform(),
                                   facecolor=COLORS[i % len(COLORS)], edgecolor=EDGE,
                                   linewidth=0.6, clip_on=False, zorder=6))

        # 顶部留白 + 括号分层（区间着色，避免同层交叉）
        top = (means + errs).max()
        brs = brackets_for(len(order))
        levels = assign_levels(brs)
        step = top * 0.055
        y0 = top + step * 0.8
        for (i, j), lv in zip(brs, levels):
            p = pvalue(vals[i], vals[j])
            recs.append({"物质": var, "组1": order[i], "组2": order[j],
                         "比较": f"{order[i]} vs {order[j]}", "P值": p, "显著性": stars(p)})
            yy = y0 + lv * step
            ax.plot([x[i], x[i], x[j], x[j]], [yy, yy + step * 0.28, yy + step * 0.28, yy],
                    color="#4D4D4D", lw=0.6, solid_capstyle="butt", zorder=7)
            ax.text((x[i] + x[j]) / 2, yy + step * 0.34, stars(p), ha="center", va="bottom",
                    fontsize=4.6, color="#1A1A1A", zorder=8)

        ax.set_ylim(0, y0 + max(levels) * step + step * 1.65)
        ax.set_xlim(-0.55, len(order) - 0.45)
        ax.set_xticks(x)
        ax.set_xticklabels(order, rotation=45, ha="right", rotation_mode="anchor", fontsize=5.6)
        ax.tick_params(axis="y", labelsize=5.6, length=2.4, width=0.6, pad=1.6)
        ax.tick_params(axis="x", length=0, pad=4.0)
        ax.set_title(var, fontsize=7.2, fontweight="bold", pad=9)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_linewidth(0.7)
            ax.spines[s].set_color("#333333")
        ax.set_facecolor("white")

    for k in range(len(variables), len(axes)):
        axes[k].axis("off")

    fig.subplots_adjust(left=0.055, right=0.99, top=0.955, bottom=0.105,
                        wspace=0.40, hspace=0.46)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf", "svg", "tif"):
        kw = {"dpi": 300} if ext in ("png", "tif") else {}
        fig.savefig(OUT_DIR / f"矩阵星标柱状图.{ext}", facecolor="white", **kw)
    # 交付前去掉 alpha 通道：期刊要求 RGB、白底
    from PIL import Image as _Img
    for _e in ("png", "tif"):
        _p = OUT_DIR / f"矩阵星标柱状图.{_e}"
        _im = _Img.open(_p)
        if _im.mode == "RGBA":
            _bg = _Img.new("RGB", _im.size, (255, 255, 255))
            _bg.paste(_im, mask=_im.split()[-1])
            _im.close()
            _tmp = _p.with_name(_p.stem + "_conv" + _p.suffix)
            _bg.save(_tmp, dpi=(300, 300), **({"compression": "tiff_lzw"} if _e == "tif" else {}))
            _bg.close()
            _tmp.replace(_p)
        else:
            _im.close()
    plt.close(fig)

    res = pd.DataFrame(recs)
    res["P值"] = res["P值"].map(lambda v: f"{v:.6g}")
    res.to_excel(OUT_DIR / "两两比较结果.xlsx", index=False)
    res.to_csv(OUT_DIR / "两两比较结果.csv", index=False, encoding="utf-8-sig")

    desc = pd.DataFrame({
        "组别": order,
        **{f"{v}(mean±{ERR})": [f"{data[g][:, i].mean():.2f}±{err_value(data[g][:, i]):.2f}"
                                for g in order] for i, v in enumerate(variables)},
    })
    print(desc.to_string(index=False))
    print(res.to_string(index=False))


if __name__ == "__main__":
    main()
