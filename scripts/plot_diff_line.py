# -*- coding: utf-8 -*-
"""差异折线图（Line chart with pairwise tests at the last time point）

宽数据：首列为分组 ID，其余列为变量/时间点（列名须能转为数值）；
长数据：首列为分类 ID，第二列为变量 ID，第三列为数值。
每组每时间点算均值 + 误差棒（标准误 / 标准差 / 95% 置信度），
曲线用三次样条平滑（curvature 控制），只在最后一个时间点对全部组别做两两检验，
显著性括号画在曲线右端、阶梯状排列。

星号（卡片）：*** p<0.001；** p<0.01；* p<0.05；否则 ns

输出：output/差异折线图/差异折线图.{png,pdf,svg,tif} + 差异检验结果.{xlsx,csv}
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.interpolate import make_interp_spline, UnivariateSpline

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/差异折线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/差异折线图")

METHOD = "t_test"       # t_test / wilcoxon
PAIRED = False          # 配对检验
ERROR = "sem"           # sem / sd / ci
CURVATURE = 0.5         # -1 ~ 1
COLORS = ["#D62728", "#1F3FA5", "#2CA02C", "#9467BD", "#8C564B", "#17BECF"]
MARKERS = ["o", "s", "^", "D", "v", "P"]
FS = 10

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def stars(p: float) -> str:
    if not np.isfinite(p):
        return "ns"
    if p < 0.001: return "***"
    if p < 0.01: return "**"
    if p < 0.05: return "*"
    return "ns"


def test(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    a, b = np.asarray(a, float), np.asarray(b, float)
    if METHOD == "wilcoxon":
        if PAIRED:
            d = a - b
            s, p = stats.wilcoxon(d[d != 0]) if np.any(d != 0) else (0.0, 1.0)
        else:
            s, p = stats.mannwhitneyu(a, b, alternative="two-sided")
    else:
        s, p = stats.ttest_rel(a, b) if PAIRED else stats.ttest_ind(a, b, equal_var=True)
    return float(s), float(p)


def smooth_curve(x: np.ndarray, y: np.ndarray, curv: float):
    """curvature: -1(折线) ~ 1(强平滑)；0.5 为过点的三次样条。"""
    if curv < 0:
        return x, y
    xd = np.linspace(x.min(), x.max(), 240)
    if curv <= 0.6:
        sp = make_interp_spline(x, y, k=3)
        return xd, sp(xd)
    # >0.6 追加轻度平滑（s 随曲率增大）
    var = np.var(y) * len(y)
    s = (curv - 0.6) / 0.4 * var * 0.5
    sp = UnivariateSpline(x, y, k=3, s=s)
    return xd, sp(xd)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol = df.columns[0]
    groups = list(dict.fromkeys(df[gcol]))
    varcols = list(df.columns[1:])
    xs = np.array([float(c) for c in varcols])
    print(f"分组 {groups}；时间点 {len(xs)}（{xs[0]:g}~{xs[-1]:g}）；方法 {METHOD}；"
          f"配对 {PAIRED}；误差 {ERROR}；曲率 {CURVATURE}")

    # 每组每时间点的均值与误差
    means, errs = [], []
    for g in groups:
        mat = df[df[gcol] == g][varcols].to_numpy(float)
        mat = mat[~np.isnan(mat).any(axis=1)]
        m = mat.mean(axis=0)
        sd = mat.std(axis=0, ddof=1)
        n = mat.shape[0]
        if ERROR == "sd":
            e = sd
        elif ERROR == "ci":
            e = stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)
        else:
            e = sd / np.sqrt(n)
        means.append(m); errs.append(e)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10.6, 6.6), facecolor="white")
    for gi, g in enumerate(groups):
        xd, yd = smooth_curve(xs, means[gi], CURVATURE)
        ax.plot(xd, yd, color=COLORS[gi % len(COLORS)], linewidth=2.0,
                label=g, zorder=3 + gi)
        ax.scatter(xs, means[gi], color=COLORS[gi % len(COLORS)],
                   marker=MARKERS[gi % len(MARKERS)], s=38, zorder=5 + gi,
                   edgecolor="white", linewidth=0.6)
        ax.errorbar(xs, means[gi], yerr=errs[gi], fmt="none",
                    ecolor=COLORS[gi % len(COLORS)], elinewidth=1.2,
                    capsize=3, capthick=1.0, zorder=4 + gi)

    # 末时间点两两检验 —— 括号画在曲线右端
    last = len(xs) - 1
    ymax = max(m.max() + e.max() for m, e in zip(means, errs))
    ymin = min(m.min() - e.min() for m, e in zip(means, errs))
    span = ymax - ymin
    xend = xs[-1]
    bracket_x = xend + span * 0.20 * np.arange(1, 10)  # 右侧阶梯
    # 末点从低到高排序，括号连两端组
    order = np.argsort([m[last] for m in means])
    base_y = [means[gi][last] for gi in order]
    records = []
    pairs = list(combinations(range(len(groups)), 2))
    # 截图顺序：相邻组先标，跨度大的后标；按组高度分层
    for k, (i, j) in enumerate(pairs):
        a = df[df[gcol] == groups[i]][varcols[-1]].to_numpy(float)
        b = df[df[gcol] == groups[j]][varcols[-1]].to_numpy(float)
        if PAIRED:
            n = min(len(a), len(b)); a, b = a[:n], b[:n]
        stat, p = test(a, b)
        records.append({"variable": varcols[-1], "group1": groups[i], "group2": groups[j],
                        "method": METHOD, "paired": PAIRED, "statistic": stat,
                        "p": p, "significance": stars(p)})
        y1, y2 = means[i][last], means[j][last]
        xb = xend + span * (0.12 + 0.18 * k)
        tick = span * 0.012
        ax.plot([xb, xb + tick], [y1, y1], color="#222222", linewidth=0.9, zorder=8)
        ax.plot([xb, xb + tick], [y2, y2], color="#222222", linewidth=0.9, zorder=8)
        ax.plot([xb + tick, xb + tick], [y1, y2], color="#222222", linewidth=0.9, zorder=8)
        ax.text(xb + tick * 1.8, (y1 + y2) / 2, stars(p),
                ha="left", va="center", fontsize=FS - 1, color="#222222", zorder=9)

    ax.set_xticks(xs[::2])
    ax.set_xlabel("Age", fontsize=FS + 1)
    ax.set_ylabel("Weight", fontsize=FS + 1)
    ax.set_ylim(ymin - span * 0.06, ymax + span * 0.06)
    ax.set_xlim(xs[0] - 2, xend + span * (0.12 + 0.18 * len(pairs)) + 2)
    ax.tick_params(labelsize=FS)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_linewidth(1.0); sp.set_color("#333333")
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, fontsize=FS, loc="upper left")
    fig.subplots_adjust(left=0.10, right=0.88, bottom=0.13, top=0.93)

    png = OUT_DIR / "差异折线图.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / "差异折线图.pdf", facecolor="white")
    fig.savefig(OUT_DIR / "差异折线图.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / "差异折线图.tif", dpi=(300, 300), compression="tiff_lzw")

    res = pd.DataFrame(records)
    res.to_csv(OUT_DIR / "差异检验结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "差异检验结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="差异检验", index=False)
    print(res.to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
