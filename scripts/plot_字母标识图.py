# -*- coding: utf-8 -*-
"""
字母标识图（多重比较，平台卡片复现）
--------------------------------------
平台卡片：统计学分析 / 字母标识图
数据：data/group_compare/字母标识图.xlsx（宽数据：6 组 A~F × 22 重复）

参数映射（对应平台"参数设置"面板默认值）
  * 数据类型       -> 宽数据
  * 多重比较算法   -> Fishers_LSD
  * 输出           -> 柱状图 / 箱式图 / 小提琴图（三张，带显著性字母）

统计口径
  * 先做单因素 ANOVA；若 p>=0.05 则不拆分字母
  * Fisher's LSD：t = (mean_i-mean_j)/sqrt(MSE*(1/n_i+1/n_j))，df=df_within
  * 紧凑字母显示（compact letter display）：按均值降序，
    当前组继承所有与它无显著差异的既往组字母，剔除与显著差异组冲突的字母；
    若无可用字母则启用新字母。保证"含相同字母即无显著差异"。

输出：PNG(300dpi, RGB) / PDF / SVG / TIFF
"""
from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from scipy import stats

ROOT = Path(__file__).resolve().parents[1]

METHOD = "Fishers_LSD"        # Fishers_LSD / Tukeys_HSD / Duncan / scheffe / Games_Howel
ALPHA = 0.05

BAR_COLORS = ["#8B0033", "#6A5A7A", "#2B7FD4", "#C8A225", "#9ACD32", "#4CAF50"]
BOX_COLORS = ["#FF2A2A", "#00C800", "#FFA500", "#333333", "#FF00FF", "#00C800"]
VIO_COLORS = ["#8A2BE2", "#00E676", "#448AFF", "#FFB74D", "#E040FB", "#607D8B"]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.edgecolor": "#333333",
    "axes.linewidth": 0.8,
    "xtick.color": "#333333",
    "ytick.color": "#333333",
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def load():
    df = pd.read_excel(ROOT / "data" / "group_compare" / "字母标识图.xlsx")
    names = [str(c) for c in df.columns]
    arrays = [df[c].dropna().to_numpy(float) for c in df.columns]
    return names, arrays


def pairwise(arrays, method=METHOD):
    k = len(arrays)
    allv = np.concatenate(arrays)
    grand = allv.mean()
    N = allv.size
    ssb = sum(len(x) * (x.mean() - grand) ** 2 for x in arrays)
    ssw = sum(((x - x.mean()) ** 2).sum() for x in arrays)
    dfb, dfw = k - 1, N - k
    mse = ssw / dfw
    F = (ssb / dfb) / mse
    p_anova = float(stats.f.sf(F, dfb, dfw))

    sig = np.zeros((k, k), bool)
    if p_anova >= ALPHA:
        return sig, dict(F=F, p=p_anova, mse=mse, dfw=dfw)

    if method == "Tukeys_HSD":
        res = stats.tukey_hsd(*arrays)
        for i, j in itertools.combinations(range(k), 2):
            sig[i, j] = sig[j, i] = res.pvalue[i, j] < ALPHA
    elif method == "Scheffe":
        for i, j in itertools.combinations(range(k), 2):
            num = (arrays[i].mean() - arrays[j].mean()) ** 2
            den = mse * (1 / len(arrays[i]) + 1 / len(arrays[j])) * dfb
            fs = num / den
            pv = float(stats.f.sf(fs, dfb, dfw))
            sig[i, j] = sig[j, i] = pv < ALPHA
    elif method == "Games_Howel":
        for i, j in itertools.combinations(range(k), 2):
            a, b = arrays[i], arrays[j]
            se2 = a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)
            t = (a.mean() - b.mean()) / np.sqrt(se2)
            df = se2 ** 2 / ((a.var(ddof=1) / len(a)) ** 2 / (len(a) - 1)
                             + (b.var(ddof=1) / len(b)) ** 2 / (len(b) - 1))
            pv = float(2 * stats.t.sf(abs(t), df))
            sig[i, j] = sig[j, i] = pv < ALPHA
    else:   # Fishers_LSD（Duncan 在平台中同样基于 LSD 的简化实现，保留入口）
        for i, j in itertools.combinations(range(k), 2):
            t = (arrays[i].mean() - arrays[j].mean()) \
                / np.sqrt(mse * (1 / len(arrays[i]) + 1 / len(arrays[j])))
            pv = float(2 * stats.t.sf(abs(t), dfw))
            sig[i, j] = sig[j, i] = pv < ALPHA

    return sig, dict(F=F, p=p_anova, mse=mse, dfw=dfw)


def cld(sig, means):
    """紧凑字母显示：均值降序，继承无显著差异组的字母并剔除冲突。"""
    k = len(means)
    order = np.argsort(-np.asarray(means))
    letters: list[set[int]] = [set() for _ in range(k)]
    used = 0
    for i in order:
        # 继承所有与当前组无显著差异的既往组的字母
        cand: set[int] = set()
        for j in range(k):
            if j != i and not sig[i, j]:
                cand |= letters[j]
        # 剔除与当前组存在显著差异的组所持有的字母（冲突字母不可再用）
        for L in list(cand):
            if any(sig[i, j] and L in letters[j] for j in range(k)):
                cand.discard(L)
        if not cand:
            cand = {used}
            used += 1
        letters[i] = cand

    # 回溯补齐：无显著差异的两组若字母完全不相交，必须补一个共享字母。
    # 否则 "不同字母=显著差异" 的解读会出错（本例 B 与 C/E/F 即属此情形）。
    for _ in range(k * 3):
        changed = False
        for i, j in itertools.combinations(range(k), 2):
            if sig[i, j] or letters[i] & letters[j]:
                continue
            safe = [L for L in range(used) if all(not sig[i, m] and not sig[j, m]
                                                  for m in range(k) if L in letters[m])]
            L = min(safe) if safe else used
            if not safe:
                used += 1
            letters[i].add(L)
            letters[j].add(L)
            changed = True
        if not changed:
            break

    return ["".join(chr(97 + L) for L in sorted(s)) for s in letters]


def style_axes(ax):
    ax.set_facecolor("white")
    ax.grid(False)
    ax.tick_params(axis="both", labelsize=7.5, length=3, width=0.7, pad=3)


def add_labels(ax, arrays, letters, colors, offset):
    for i, (x, lab) in enumerate(zip(arrays, letters)):
        y = float(x.max()) + offset
        ax.text(i, y, lab, ha="center", va="bottom", fontsize=9.2,
                fontweight="bold", color=colors[i % len(colors)], zorder=8)


def add_legend(ax, names, letters, colors):
    handles = [Line2D([], [], marker="s", linestyle="none", markersize=6.5,
                      markerfacecolor=colors[i % len(colors)], markeredgecolor="none",
                      label=f"{n} ({letters[i]})")
               for i, n in enumerate(names)]
    leg = ax.legend(handles=handles, title="group", loc="upper left",
                    bbox_to_anchor=(1.01, 1.0), frameon=False,
                    fontsize=7.6, title_fontsize=8.2, borderpad=0.25,
                    labelspacing=0.35, handletextpad=0.5)
    leg._legend_box.align = "left"


def build(names, arrays, letters):
    fig = plt.figure(figsize=(10.6, 7.0), dpi=300)
    fig.patch.set_facecolor("white")
    pos = [(0.055, 0.55, 0.37, 0.40), (0.555, 0.55, 0.37, 0.40),
           (0.305, 0.065, 0.37, 0.40)]
    axes = [fig.add_axes(p) for p in pos]
    means = [float(x.mean()) for x in arrays]
    sds = [float(x.std(ddof=1)) for x in arrays]
    gmax = max(float(x.max()) for x in arrays)
    gmin = min(float(x.min()) for x in arrays)
    y_top = gmax + (gmax - gmin) * 0.12
    lab_offset = (gmax - gmin) * 0.026

    # ---------- 柱状图
    ax = axes[0]
    style_axes(ax)
    for i, (m, s, x, c) in enumerate(zip(means, sds, arrays, BAR_COLORS)):
        ax.bar(i, m, width=0.66, color=c, edgecolor="none", zorder=2)
        ax.errorbar(i, m, yerr=s, fmt="none", ecolor="#333333",
                    elinewidth=0.8, capsize=3, capthick=0.8, zorder=3)
        rng = np.random.default_rng(20261124 + i)
        ax.scatter(i + rng.uniform(-0.22, 0.22, len(x)), x, s=6,
                   c="#333333", alpha=0.55, linewidths=0, zorder=4)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, fontsize=7.5)
    ax.set_ylabel("Expression", fontsize=8.5)
    ax.set_ylim(0, y_top)
    add_labels(ax, arrays, letters, BAR_COLORS, lab_offset)
    add_legend(ax, names, letters, BAR_COLORS)

    # ---------- 箱线图
    ax = axes[1]
    style_axes(ax)
    bp = ax.boxplot(arrays, positions=range(len(names)), widths=0.52,
                    patch_artist=True, showfliers=False,
                    medianprops=dict(color="#222222", lw=1.0),
                    whiskerprops=dict(color="#555555", lw=0.8),
                    capprops=dict(color="#555555", lw=0.8))
    for patch, c in zip(bp["boxes"], BOX_COLORS):
        patch.set_facecolor(c)
        patch.set_edgecolor("#444444")
        patch.set_linewidth(0.8)
    rng = np.random.default_rng(20261124)
    for i, x in enumerate(arrays):
        ax.scatter(i + rng.uniform(-0.18, 0.18, len(x)), x, s=6,
                   c=BOX_COLORS[i % len(BOX_COLORS)], alpha=0.75,
                   edgecolors="#444444", linewidths=0.35, zorder=4)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, fontsize=7.5)
    ax.set_ylabel("Expression", fontsize=8.5)
    ax.set_ylim(0, y_top)
    add_labels(ax, arrays, letters, BOX_COLORS, lab_offset)
    add_legend(ax, names, letters, BOX_COLORS)

    # ---------- 小提琴图
    ax = axes[2]
    style_axes(ax)
    parts = ax.violinplot(arrays, positions=range(len(names)), widths=0.72,
                          showmedians=True, showextrema=False, bw_method=0.35)
    for body, c in zip(parts["bodies"], VIO_COLORS):
        body.set_facecolor(c)
        body.set_edgecolor("#555555")
        body.set_linewidth(0.7)
        body.set_alpha(0.85)
    parts["cmedians"].set_color("#222222")
    parts["cmedians"].set_linewidth(1.0)
    rng = np.random.default_rng(20261124)
    for i, x in enumerate(arrays):
        ax.scatter(i + rng.uniform(-0.10, 0.10, len(x)), x, s=5,
                   c="#333333", alpha=0.45, linewidths=0, zorder=3)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, fontsize=7.5)
    ax.set_ylabel("Expression", fontsize=8.5)
    ax.set_ylim(0, y_top)
    add_labels(ax, arrays, letters, VIO_COLORS, lab_offset)
    add_legend(ax, names, letters, VIO_COLORS)

    return fig


def strip_alpha(paths):
    from PIL import Image
    for p in paths:
        if p.suffix.lower() in (".png", ".tif", ".tiff"):
            with Image.open(p) as im:
                if im.mode != "RGB":
                    im.convert("RGB").save(p, dpi=im.info.get("dpi", (300, 300)))


def main():
    out = ROOT / "output" / "字母标识图"
    out.mkdir(parents=True, exist_ok=True)
    names, arrays = load()
    sig, info = pairwise(arrays, METHOD)
    means = [float(x.mean()) for x in arrays]
    letters = cld(sig, means)

    fig = build(names, arrays, letters)
    stem = "字母标识图"
    fig.savefig(out / f"{stem}.png", dpi=300, facecolor="white")
    fig.savefig(out / f"{stem}.pdf", facecolor="white")
    fig.savefig(out / f"{stem}.svg", facecolor="white")
    fig.savefig(out / f"{stem}.tif", dpi=300, facecolor="white",
                pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)
    strip_alpha([out / f"{stem}.png", out / f"{stem}.tif"])

    from PIL import Image
    with Image.open(out / f"{stem}.png") as im:
        print(f"PNG {im.size[0]}x{im.size[1]} px  mode={im.mode}  dpi={im.info.get('dpi')}")
    print(f"方法={METHOD}  组数={len(names)}  每组 n={len(arrays[0])}  "
          f"ANOVA F={info['F']:.3f} p={info['p']:.3g}")
    print("字母标记:", dict(zip(names, letters)))
    for p in sorted(out.iterdir()):
        print(f"  {p.name}  {p.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
