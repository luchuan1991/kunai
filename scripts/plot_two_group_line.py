# -*- coding: utf-8 -*-
"""两组显著性折线图（Two-group line plot with per-point significance）

长数据三列：分组 ID / 变量 ID（时间点或条件）/ 数值。
每个 X 位置对两组做一次差异检验（t 检验或 Mann-Whitney U），
均值用直线段连接并带误差棒（标准误 / 标准差 / 95% 置信区间），
显著位置在该点上方标星号，不显著不标。

星号（卡片）：*** p<0.001；** p<0.01；* p<0.05；ns 不显示

输出：output/两组显著性折线图/两组显著性折线图.{png,pdf,svg,tif} + 差异检验结果.{xlsx,csv}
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

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/两组显著性折线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/两组显著性折线图")

METHOD = "t_test"       # t_test / wilcox_test
PAIRED = False          # 配对检验
ERROR = "sem"           # sem / sd / ci95
COLORS = ["#D62728", "#2B3FD4"]     # A 红实心圆、B 蓝空心方
MARKERS = ["o", "s"]
FILLED = [True, False]
ORDER = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
         "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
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


def pvalue(a: np.ndarray, b: np.ndarray) -> float:
    if PAIRED:
        n = min(len(a), len(b))
        a, b = a[:n], b[:n]
    if METHOD == "wilcox_test":
        if PAIRED:
            return float(stats.wilcoxon(a, b).pvalue)
        return float(stats.mannwhitneyu(a, b, alternative="two-sided").pvalue)
    if PAIRED:
        return float(stats.ttest_rel(a, b).pvalue)
    return float(stats.ttest_ind(a, b, equal_var=False).pvalue)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol, xcol, ycol = df.columns[:3]
    groups = list(dict.fromkeys(df[gcol].astype(str)))
    if len(groups) > 2:
        print(f"[warn] 分组数 {len(groups)} > 2，仅取前两组 {groups[:2]}")
        groups = groups[:2]
    xs = [x for x in ORDER if x in set(df[xcol].astype(str))]
    xs += [x for x in dict.fromkeys(df[xcol].astype(str)) if x not in xs]

    fig, ax = plt.subplots(figsize=(5.2, 3.5))
    fig.subplots_adjust(left=0.105, right=0.845, bottom=0.135, top=0.945)

    recs = []
    for gi, g in enumerate(groups):
        means, errs = [], []
        for x in xs:
            v = df[(df[gcol].astype(str) == g) & (df[xcol].astype(str) == x)][ycol].to_numpy(float)
            v = v[np.isfinite(v)]
            means.append(v.mean() if len(v) else np.nan)
            errs.append(err_of(v, ERROR) if len(v) > 1 else 0.0)
        means, errs = np.array(means), np.array(errs)
        idx = np.arange(len(xs))
        ax.errorbar(idx, means, yerr=errs, fmt="none", ecolor=COLORS[gi],
                    elinewidth=0.8, capsize=2.2, capthick=0.8, zorder=3)
        kw = dict(color=COLORS[gi], lw=1.0, marker=MARKERS[gi], ms=3.6,
                  mec=COLORS[gi], mew=0.8, zorder=5, clip_on=False)
        if FILLED[gi]:
            kw["mfc"] = COLORS[gi]
        else:
            kw["mfc"] = "white"
        ax.plot(idx, means, **kw)

    # 每个 X 位置单独检验，星号落在两组中较高的那一点上方
    ymax_seen = []
    for xi, x in enumerate(xs):
        a = df[(df[gcol].astype(str) == groups[0]) & (df[xcol].astype(str) == x)][ycol].to_numpy(float)
        b = df[(df[gcol].astype(str) == groups[1]) & (df[xcol].astype(str) == x)][ycol].to_numpy(float)
        a, b = a[np.isfinite(a)], b[np.isfinite(b)]
        p = pvalue(a, b)
        s = stars(p)
        recs.append({
            "X": x, f"{groups[0]} 均值": round(float(a.mean()), 4),
            f"{groups[0]} 误差": round(err_of(a, ERROR), 4),
            f"{groups[1]} 均值": round(float(b.mean()), 4),
            f"{groups[1]} 误差": round(err_of(b, ERROR), 4),
            f"{groups[0]} n": len(a), f"{groups[1]} n": len(b),
            "检验": "配对-" if PAIRED else "",
            "P值": p, "显著性": s,
        })
        top = max(a.mean() + err_of(a, ERROR), b.mean() + err_of(b, ERROR))
        ymax_seen.append(top)
        if s != "ns":
            ax.annotate(s, xy=(xi, top), xytext=(0, 2.0), textcoords="offset points",
                        ha="center", va="bottom", fontsize=FS - 1.6, color="#1A1A1A")

    res = pd.DataFrame(recs)
    hi = float(np.nanmax(ymax_seen))
    ax.set_ylim(0, hi * 1.14)
    ax.yaxis.set_major_locator(plt.MaxNLocator(nbins=5, steps=[1, 2, 5, 10]))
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

    handles = [Line2D([], [], color=COLORS[i], marker=MARKERS[i], lw=1.0, ms=4.2,
                      mfc=COLORS[i] if FILLED[i] else "white", mec=COLORS[i], mew=0.9,
                      label=groups[i]) for i in range(len(groups))]
    ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.015, 0.55),
              frameon=False, fontsize=FS, handlelength=1.1, handletextpad=0.5,
              labelspacing=0.7, borderaxespad=0)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_DIR / "两组显著性折线图.png", dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / "两组显著性折线图.pdf", facecolor="white")
    fig.savefig(OUT_DIR / "两组显著性折线图.svg", facecolor="white")
    # 交付前去掉 alpha 通道：期刊要求 RGB、白底
    from PIL import Image as _Img
    fig.savefig(OUT_DIR / "两组显著性折线图.tif", dpi=300, facecolor="white")
    for _e in ("png", "tif"):
        _p = OUT_DIR / f"两组显著性折线图.{_e}"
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

    res.to_csv(OUT_DIR / "差异检验结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "差异检验结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, index=False, sheet_name="per_X")
    print(res[["X", "P值", "显著性"]].to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
