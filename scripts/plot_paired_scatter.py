# -*- coding: utf-8 -*-
"""配对连线散点图（Paired connection scatter plot）

复现平台卡片：首列分组，其后每列为一次测量；同一行多个测量互为配对。
对每个分组、每两个测量做配对检验（默认 paired t-test，可切 Wilcoxon 符号秩），
在同一张图的各分组分面里画配对连线、散点以及显著性括号。

输出：
    output/配对连线散点图/配对连线散点图.{png,pdf,svg,tif}
    output/配对连线散点图/配对检验结果.{xlsx,csv}
"""

from __future__ import annotations

import os
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/scatter_line/配对连线散点图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/配对连线散点图")
METHOD = "paired_t"          # paired_t / wilcoxon

COLORS = ["#00A878", "#E5007D", "#B0B0B0"]
MARKERS = ["o", "s", "s"]
LABELS = []
FS_TITLE = 12
FS_TICK = 9

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def stars(p: float) -> str:
    if not np.isfinite(p):
        return "NS"
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "NS"


def paired_test(a: np.ndarray, b: np.ndarray, method: str) -> tuple[float, float, int]:
    ok = np.isfinite(a) & np.isfinite(b)
    x, y = a[ok], b[ok]
    if len(x) < 3:
        return float("nan"), float("nan"), len(x)
    if method == "wilcoxon":
        try:
            stat, p = stats.wilcoxon(x, y, zero_method="wilcox")
        except ValueError:
            stat, p = float("nan"), float("nan")
    else:
        stat, p = stats.ttest_rel(x, y)
    return float(stat), float(p), len(x)


def main() -> None:
    raw = pd.read_excel(DATA_FILE)
    gcol = raw.columns[0]
    vars_ = list(raw.columns[1:])
    groups = list(dict.fromkeys(raw[gcol]))
    print(f"分组 {groups}；测量列 {vars_}；方法 {METHOD}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    rng = np.random.default_rng(20261124)
    n_panels = len(groups)
    fig, axes = plt.subplots(1, n_panels, figsize=(3.5 * n_panels + 1.2, 5.4),
                             facecolor="white", sharey=False)
    if n_panels == 1:
        axes = [axes]

    for ax, g in zip(axes, groups):
        sub = raw[raw[gcol] == g]
        mat = sub[vars_].apply(pd.to_numeric, errors="coerce").to_numpy(float)
        n = mat.shape[0]
        jitter = rng.uniform(-0.055, 0.055, size=n)

        # 配对连线
        for i in range(n):
            xs = np.arange(len(vars_)) + jitter[i]
            valid = np.isfinite(mat[i])
            if valid.sum() >= 2:
                ax.plot(xs[valid], mat[i][valid], color="#C9CDD4", linewidth=0.8, zorder=1)

        # 散点：第一列圆、后两列方
        for j, name in enumerate(vars_):
            x = j + jitter
            y = mat[:, j]
            ok = np.isfinite(y)
            ax.scatter(x[ok], y[ok], marker=MARKERS[j % len(MARKERS)],
                       s=26, color=COLORS[j % len(COLORS)],
                       edgecolors=("white" if j == 0 else COLORS[j % len(COLORS)]),
                       linewidths=0.5, zorder=3)

        # 显著性括号
        finite = mat[np.isfinite(mat).all(axis=1)]
        ymax = float(np.nanmax(mat)) if np.isfinite(mat).any() else 1.0
        ymin = float(np.nanmin(mat)) if np.isfinite(mat).any() else 0.0
        span = (ymax - ymin) or 1.0
        pairs = list(combinations(range(len(vars_)), 2))
        for k, (i, j) in enumerate(pairs):
            stat, p, npair = paired_test(mat[:, i], mat[:, j], METHOD)
            results.append({"group": g, "var1": vars_[i], "var2": vars_[j],
                            "method": METHOD, "n": npair, "statistic": stat,
                            "p": p, "significance": stars(p)})
            yb = ymax + span * (0.07 + 0.085 * k)
            x1, x2 = i + jitter.mean(), j + jitter.mean()
            ax.plot([x1, x1, x2, x2], [yb - span * 0.012, yb, yb, yb - span * 0.012],
                    color="#666666", linewidth=0.9, zorder=4)
            ax.text((x1 + x2) / 2, yb + span * 0.012, stars(p),
                    ha="center", va="bottom", fontsize=9, color="#333333", zorder=5)

        ax.set_title(str(g), fontsize=FS_TITLE, pad=10)
        ax.set_xticks(range(len(vars_)))
        ax.set_xticklabels(vars_, fontsize=FS_TICK)
        ax.set_xlim(-0.5, len(vars_) - 0.5)
        pad = span * 0.10
        ax.set_ylim(ymin - pad, ymax + span * (0.07 + 0.085 * len(pairs) + 0.10))
        ax.tick_params(axis="y", labelsize=FS_TICK, colors="#333333")
        ax.grid(False)
        for sp in ax.spines.values():
            sp.set_linewidth(0.9)
            sp.set_color("#333333")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.subplots_adjust(left=0.08, right=0.97, bottom=0.12, top=0.92, wspace=0.28)
    stem = "配对连线散点图"
    png = OUT_DIR / f"{stem}.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.svg", facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / f"{stem}.tif", dpi=(300, 300), compression="tiff_lzw")

    res = pd.DataFrame(results)
    res.to_csv(OUT_DIR / "配对检验结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "配对检验结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="检验结果", index=False)
    print(res.to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
