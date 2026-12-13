# -*- coding: utf-8 -*-
"""叠层连线箱线图：首列颜色分组、首行 X 轴分组 → 分组箱线图 + 同一样本的跨条件连线

版式（对照平台卡片）：每个 X 分类位置并列 k 个箱线图（颜色区分子组），
同一样本在各 X 位置之间用细线相连形成趋势；每个 X 位置标多组检验的星号
（两组：t / Wilcoxon；三组及以上：ANOVA / Kruskal-Wallis）。

输出：output/叠层连线箱线图/叠层连线箱线图.{png,pdf,svg,tif}
      output/叠层连线箱线图/组间检验结果.{xlsx,csv}
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/box_violin/叠层连线箱线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/叠层连线箱线图")

TEST = "anova"           # anova | kruskal
COLORS = ["#E8A87C", "#8B7BC8", "#C77B9E", "#6E9C93"]
EDGE = "#333333"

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


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    first = df.columns[0]
    xs = list(df.columns[1:])
    groups = list(dict.fromkeys(df[first].astype(str)))
    k = len(groups)

    # 每个 (x, group) 的观测；同一行是同一个体，跨 x 连线
    idx = {g: df.index[df[first].astype(str) == g].tolist() for g in groups}
    vals = {g: df.loc[idx[g], xs].to_numpy(float) for g in groups}
    nAll = [len(idx[g]) for g in groups]

    recs = []
    offsets = np.linspace(-(k - 1) / 2, (k - 1) / 2, k) * 0.26
    bw = 0.22

    fig, ax = plt.subplots(figsize=(6.2, 4.4))
    for g_i, g in enumerate(groups):
        col = COLORS[g_i % len(COLORS)]
        for xi in range(len(xs)):
            arr = vals[g][:, xi]
            arr = arr[~np.isnan(arr)]
            pos = xi + offsets[g_i]
            bp = ax.boxplot([arr], positions=[pos], widths=bw, patch_artist=True,
                            showfliers=False, medianprops=dict(color=EDGE, lw=1.0),
                            whiskerprops=dict(color=col, lw=0.9),
                            capprops=dict(color=col, lw=0.9),
                            boxprops=dict(lw=0.9))
            patch = bp["boxes"][0]
            patch.set_facecolor(col)
            patch.set_alpha(0.30)
            patch.set_edgecolor(col)
            ax.scatter(np.full(len(arr), pos), arr, s=7, color=col, alpha=0.85, zorder=4, lw=0)

        # 同一样本跨 X 连线
        for r in range(len(idx[g])):
            yy = vals[g][r, :]
            xx = np.arange(len(xs)) + offsets[g_i]
            ax.plot(xx, yy, color=col, lw=0.5, alpha=0.55, zorder=2)

    # 每个 X 位置做组间检验
    ymax = np.nanmax(np.concatenate([vals[g] for g in groups]))
    ymin = np.nanmin(np.concatenate([vals[g] for g in groups]))
    span = ymax - ymin
    for xi, xname in enumerate(xs):
        arrays = [vals[g][:, xi][~np.isnan(vals[g][:, xi])] for g in groups]
        if k == 2:
            if TEST == "kruskal":
                p = stats.mannwhitneyu(arrays[0], arrays[1], alternative="two-sided").pvalue
                lab = "Wilcoxon"
            else:
                p = stats.ttest_ind(arrays[0], arrays[1], equal_var=True).pvalue
                lab = "t-test"
        else:
            if TEST == "kruskal":
                p = stats.kruskal(*arrays).pvalue
                lab = "Kruskal-Wallis"
            else:
                p = stats.f_oneway(*arrays).pvalue
                lab = "ANOVA"
        recs.append({"X轴分组": xname, "颜色分组数": k, "检验": lab, "P值": p, "显著性": stars(p)})
        ax.text(xi, ymax + span * 0.06, stars(p), ha="center", va="bottom", fontsize=8, color="#1A1A1A")

    ax.set_xticks(np.arange(len(xs)))
    ax.set_xticklabels(xs, rotation=45, ha="right", rotation_mode="anchor", fontsize=8)
    ax.set_xlim(-0.6, len(xs) - 0.4)
    ax.set_ylim(ymin - span * 0.08, ymax + span * 0.16)
    ax.set_ylabel("Relative protein density", fontsize=9)
    ax.tick_params(axis="y", labelsize=7.5, length=2.5, width=0.7)
    ax.tick_params(axis="x", length=0, pad=4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(EDGE)
        ax.spines[s].set_linewidth(0.8)

    handles = [plt.Line2D([], [], marker="s", linestyle="none", markersize=6,
                          markerfacecolor=COLORS[i % len(COLORS)], markeredgecolor=COLORS[i % len(COLORS)],
                          label=g) for i, g in enumerate(groups)]
    ax.legend(handles=handles, frameon=False, fontsize=8, loc="upper left",
              bbox_to_anchor=(1.005, 1.0), handletextpad=0.4, labelspacing=0.6)

    fig.subplots_adjust(left=0.13, right=0.86, top=0.95, bottom=0.20)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf", "svg", "tif"):
        kw = {"dpi": 300} if ext in ("png", "tif") else {}
        fig.savefig(OUT_DIR / f"叠层连线箱线图.{ext}", facecolor="white", **kw)
    # 交付前去掉 alpha 通道：期刊要求 RGB、白底
    from PIL import Image as _Img
    for _e in ("png", "tif"):
        _p = OUT_DIR / f"叠层连线箱线图.{_e}"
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
    print("每组样本数:", dict(zip(groups, nAll)))
    print(res.to_string(index=False))


if __name__ == "__main__":
    main()
