# -*- coding: utf-8 -*-
"""多组显著性折线图（Multi-group line plot with per-point omnibus test）

长数据三列：分组 ID / 变量 ID（时间点或条件）/ 数值。
每个 X 位置对全部组做一次整体检验（单因素 ANOVA 或 Kruskal-Wallis），
各组均值用直线段连接并带误差棒（标准误 / 标准差 / 95% 置信区间），
显著位置在最高那一组的上方标星号，不显著不标。

星号（卡片）：*** p<0.001；** p<0.01；* p<0.05；ns 不显示

输出：output/多组显著性折线图/多组显著性折线图.{png,pdf,svg,tif} + 差异检验结果.{xlsx,csv}
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/多组显著性折线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/多组显著性折线图")

METHOD = "anova"        # anova / kruskal
ERROR = "sem"           # sem / sd / ci95
COLORS = ["#E1252F", "#1F2FBF", "#F5A21B", "#2CA02C", "#9467BD", "#8C564B"]
MARKERS = ["o", "s", "^", "D", "v", "P"]
FS = 8.5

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
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def err_of(v: np.ndarray, kind: str) -> float:
    n = len(v)
    sd = v.std(ddof=1)
    if kind == "sd":
        return sd
    if kind == "ci95":
        return stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)
    return sd / np.sqrt(n)


def omnibus(groups: list[np.ndarray]) -> tuple[float, float]:
    if METHOD == "kruskal":
        h = stats.kruskal(*groups)
        return float(h.statistic), float(h.pvalue)
    f = stats.f_oneway(*groups)
    return float(f.statistic), float(f.pvalue)


def nice_ceil(v: float) -> float:
    """向上取到 1/2/2.5/5/10 × 10^k 的整齐刻度。"""
    if not np.isfinite(v) or v <= 0:
        return 1.0
    mag = 10 ** np.floor(np.log10(v))
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * mag >= v - 1e-12:
            return round(m * mag, 10)
    return round(10 * mag, 10)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol, xcol, ycol = df.columns[:3]
    groups = list(dict.fromkeys(df[gcol].astype(str)))
    if len(groups) < 3:
        print(f"[warn] 只找到 {len(groups)} 组，卡片要求三组及以上")
    xs = list(dict.fromkeys(df[xcol].astype(str)))

    fig, ax = plt.subplots(figsize=(5.0, 3.6))
    fig.subplots_adjust(left=0.11, right=0.855, bottom=0.135, top=0.945)

    recs, tops = [], []
    for gi, g in enumerate(groups):
        means, errs = [], []
        for x in xs:
            v = df[(df[gcol].astype(str) == g) & (df[xcol].astype(str) == x)][ycol].to_numpy(float)
            v = v[np.isfinite(v)]
            means.append(v.mean() if len(v) else np.nan)
            errs.append(err_of(v, ERROR) if len(v) > 1 else 0.0)
        means, errs = np.array(means), np.array(errs)
        idx = np.arange(len(xs))
        ax.errorbar(idx, means, yerr=errs, fmt="none", ecolor=COLORS[gi % len(COLORS)],
                    elinewidth=0.75, capsize=2.0, capthick=0.75, zorder=3)
        ax.plot(idx, means, color=COLORS[gi % len(COLORS)], lw=1.0,
                marker=MARKERS[gi % len(MARKERS)], ms=3.4,
                mfc=COLORS[gi % len(COLORS)], mec=COLORS[gi % len(COLORS)], mew=0.7,
                zorder=5, clip_on=False)
        recs.append({"group": g, "means": means, "errs": errs})

    rows = []
    for xi, x in enumerate(xs):
        arrs = [df[(df[gcol].astype(str) == g) & (df[xcol].astype(str) == x)][ycol].to_numpy(float)
                for g in groups]
        arrs = [a[np.isfinite(a)] for a in arrs]
        stat, p = omnibus(arrs)
        s = stars(p)
        row = {"X": x}
        for g, a in zip(groups, arrs):
            row[f"{g} 均值"] = round(float(a.mean()), 4)
            row[f"{g} 误差"] = round(err_of(a, ERROR), 4)
            row[f"{g} n"] = len(a)
        row.update({"统计量": stat, "检验": "Kruskal-Wallis H" if METHOD == "kruskal" else "ANOVA F",
                    "P值": p, "显著性": s})
        rows.append(row)
        top = max(a.mean() + err_of(a, ERROR) for a in arrs)
        tops.append(top)
        if s != "ns":
            ax.annotate(s, xy=(xi, top), xytext=(0, 2.0), textcoords="offset points",
                        ha="center", va="bottom", fontsize=FS - 1.6, color="#1A1A1A")

    hi = float(np.nanmax(tops))
    y_top = nice_ceil(hi * 1.12)
    ax.set_ylim(0, y_top)
    ax.yaxis.set_major_locator(plt.MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]))
    ax.set_xlim(-0.45, len(xs) - 0.55)
    ax.set_xticks(np.arange(len(xs)))
    ax.set_xticklabels(xs, fontsize=FS)
    ax.set_xlabel("X", fontsize=FS + 0.5)
    ax.set_ylabel("Y", fontsize=FS + 0.5)
    ax.tick_params(axis="both", labelsize=FS, width=0.9, length=3.2, color="#333333", pad=3)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#333333")
        ax.spines[side].set_linewidth(0.9)

    handles = [Line2D([], [], color=COLORS[i % len(COLORS)], marker=MARKERS[i % len(MARKERS)],
                      lw=1.0, ms=4.0, mfc=COLORS[i % len(COLORS)],
                      mec=COLORS[i % len(COLORS)], mew=0.7, label=g)
               for i, g in enumerate(groups)]
    ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.015, 0.44),
              frameon=False, fontsize=FS, handlelength=1.1, handletextpad=0.5,
              labelspacing=0.55, borderaxespad=0)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_DIR / "多组显著性折线图.png", dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / "多组显著性折线图.pdf", facecolor="white")
    fig.savefig(OUT_DIR / "多组显著性折线图.svg", facecolor="white")
    fig.savefig(OUT_DIR / "多组显著性折线图.tif", dpi=300, facecolor="white")
    # 交付前去掉 alpha 通道：期刊要求 RGB、白底
    from PIL import Image as _Img
    for _e in ("png", "tif"):
        _p = OUT_DIR / f"多组显著性折线图.{_e}"
        _im = _Img.open(_p)
        if _im.mode == "RGBA":
            _bg = _Img.new("RGB", _im.size, (255, 255, 255))
            _bg.paste(_im, mask=_im.split()[-1])
            _im.close()
            _tmp = _p.with_name(_p.stem + "_conv." + _e)
            _bg.save(_tmp, dpi=(300, 300), **(dict(compression="tiff_lzw") if _e == "tif" else {}))
            _bg.close()
            _tmp.replace(_p)
        else:
            _im.close()
    plt.close(fig)

    res = pd.DataFrame(rows)
    res.to_csv(OUT_DIR / "差异检验结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "差异检验结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, index=False, sheet_name="per_X")
    print(res[["X", "统计量", "P值", "显著性"]].to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
