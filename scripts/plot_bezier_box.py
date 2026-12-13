# -*- coding: utf-8 -*-
"""贝塞尔曲线箱线图：宽表（首列两组、其余每列一个 class）→ 并列箱线图 + 配对个体贝塞尔连线

版式（对照平台卡片）：三个并排面板（class:A / class:B / class:C），
面板内两组（Female / Male）箱线图，个体按行配对，用 S 形三次贝塞尔曲线连接；
面板顶部两行标题：class 名 + "T-test, p = xxx"。

输出：output/贝塞尔曲线箱线图/贝塞尔曲线箱线图.{png,pdf,svg,tif}
      output/贝塞尔曲线箱线图/组间检验结果.{xlsx,csv}
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/box_violin/贝塞尔曲线箱线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/贝塞尔曲线箱线图")

TEST = "t_test"          # t_test | wilcox_test
PAIRED = False           # 是否配对检验（连线不因配对与否改变，均由行号配对）
COLORS = ["#4A90C4", "#EFCE4A"]
EDGE = "#333333"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def bezier_path(x0: float, y0: float, x1: float, y1: float, bend: float = 0.55) -> MPath:
    """S 形三次贝塞尔：水平出发、水平进入，中间自然过渡。"""
    dx = (x1 - x0) * bend
    verts = [(x0, y0), (x0 + dx, y0), (x1 - dx, y1), (x1, y1)]
    return MPath(verts, [MPath.MOVETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4])


def pval(a: np.ndarray, b: np.ndarray) -> float:
    if TEST == "wilcox_test":
        if PAIRED:
            return float(stats.wilcoxon(a, b).pvalue)
        return float(stats.mannwhitneyu(a, b, alternative="two-sided").pvalue)
    if PAIRED:
        return float(stats.ttest_rel(a, b).pvalue)
    return float(stats.ttest_ind(a, b, equal_var=True).pvalue)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    first = df.columns[0]
    classes = list(df.columns[1:])
    groups = list(dict.fromkeys(df[first].astype(str)))
    if len(groups) < 2:
        raise SystemExit("首列至少需要两个分组")
    g1, g2 = groups[0], groups[1]
    sub = df[df[first].astype(str).isin([g1, g2])]

    series = {}
    for c in classes:
        a = sub[sub[first].astype(str) == g1][c].to_numpy(float)
        b = sub[sub[first].astype(str) == g2][c].to_numpy(float)
        series[c] = (a, b)

    allv = np.concatenate([np.concatenate(v) for v in series.values()])
    lo, hi = allv.min(), allv.max()
    pad = (hi - lo) * 0.18
    ylim = (lo - pad * 1.2, hi + pad * 1.6)

    n = len(classes)
    fig, axes = plt.subplots(1, n, figsize=(2.05 * n + 0.9, 3.5), sharey=True)
    axes = np.atleast_1d(axes)

    recs = []
    for ax, c in zip(axes, classes):
        a, b = series[c]
        m = min(len(a), len(b))
        p = pval(a[:m], b[:m])

        # 箱线图
        bp = ax.boxplot([a, b], positions=[0, 1], widths=0.52, patch_artist=True,
                        showfliers=False, medianprops=dict(color="#1A1A1A", lw=1.0),
                        whiskerprops=dict(color=EDGE, lw=0.8),
                        capprops=dict(color=EDGE, lw=0.8),
                        boxprops=dict(lw=0.9))
        for patch, col in zip(bp["boxes"], COLORS):
            patch.set_facecolor(col)
            patch.set_alpha(0.85)
            patch.set_edgecolor(EDGE)
        for i, arr in enumerate([a, b]):
            ax.scatter(np.full(len(arr), i), arr, s=9, facecolor="white",
                       edgecolor=EDGE, linewidth=0.7, zorder=5)

        # 个体贝塞尔连线
        for k in range(m):
            ax.add_patch(PathPatch(bezier_path(0, a[k], 1, b[k]), fill=False,
                                   edgecolor="#7A7A7A", lw=0.55, alpha=0.85, zorder=4))

        ax.set_xlim(-0.6, 1.6)
        ax.set_ylim(*ylim)
        ax.set_xticks([0, 1])
        ax.set_xticklabels([g1, g2], fontsize=7.5)
        ax.tick_params(axis="x", length=0, pad=3)
        ax.tick_params(axis="y", labelsize=7, length=2.5, width=0.6, pad=2)
        ax.grid(axis="y", color="#E9E9E9", lw=0.7, zorder=0)
        ax.set_axisbelow(True)
        for s in ax.spines.values():
            s.set_linewidth(0.8)
            s.set_color("#8A8A8A")
        label = "T-test" if TEST == "t_test" else "Wilcox-test"
        ax.set_title(f"class:{c}\n{label}, p = {p:.3f}", fontsize=7.6,
                     fontweight="bold", linespacing=1.5, pad=6)

        recs.append({"class": c, g1: f"{a.mean():.2f}±{a.std(ddof=1):.2f}",
                     g2: f"{b.mean():.2f}±{b.std(ddof=1):.2f}", "n": m,
                     "检验": label, "P值": p})

    fig.subplots_adjust(left=0.075, right=0.985, top=0.84, bottom=0.10, wspace=0.12)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf", "svg", "tif"):
        kw = {"dpi": 300} if ext in ("png", "tif") else {}
        fig.savefig(OUT_DIR / f"贝塞尔曲线箱线图.{ext}", facecolor="white", **kw)
    # 交付前去掉 alpha 通道：期刊要求 RGB、白底
    from PIL import Image as _Img
    for _e in ("png", "tif"):
        _p = OUT_DIR / f"贝塞尔曲线箱线图.{_e}"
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
    res.to_excel(OUT_DIR / "组间检验结果.xlsx", index=False)
    res.to_csv(OUT_DIR / "组间检验结果.csv", index=False, encoding="utf-8-sig")
    print(res.to_string(index=False))


if __name__ == "__main__":
    main()
