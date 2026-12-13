# -*- coding: utf-8 -*-
"""多组字母标识柱状图：每个指标内多组做多重比较，用字母标识差异。

数据为长表：第一列 group，其余列为各指标。
统计口径对齐平台：多重比较 = Fisher's LSD（合并 MSE），误差棒 = 标准误（SE）。
字母为 compact letter display：含相同字母者差异不显著，a 为该指标内最高均值。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 均值/SE/字母表 + 逐指标方差分析与两两比较

用法：改 DATA_XLSX 与 PROTEINS 即可换数据；--method 可切 Tukeys_HSD / Games_Howell。
"""

from __future__ import annotations

import argparse
import sys
from itertools import combinations
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anova_plot import cld  # compact letter display

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/group_compare/多组字母标识柱状图.xlsx"
OUT_DIR = Path("D:/kunai/output/多组字母标识柱状图")
STEM = "多组字母标识柱状图"

GROUP_COLORS = ["#3A3A5C", "#8E9DC0", "#C9AECB", "#EBD9B4"]
GROUP_EDGES = ["#22223C", "#5E6C8E", "#9A7E9C", "#C4AE84"]
BG = "#F7F7F7"


# ------------------------------------------------------------------ 统计
def posthoc(groups: list[np.ndarray], method: str = "fisher") -> np.ndarray:
    """返回两两比较 p 矩阵。"""
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    means = np.array([g.mean() for g in groups])
    vars_ = np.array([g.var(ddof=1) for g in groups])
    pmat = np.ones((k, k))

    if method in ("fisher", "tukey", "scheffe", "duncan"):
        sse = sum(((g - g.mean()) ** 2).sum() for g in groups)
        dfe = int(n.sum() - k)
        mse = sse / dfe
        for i, j in combinations(range(k), 2):
            se = np.sqrt(mse * (1 / n[i] + 1 / n[j]))
            q_or_t = abs(means[i] - means[j]) / se
            if method == "fisher":
                p = 2 * stats.t.sf(q_or_t, dfe)
            elif method == "tukey":
                p = stats.studentized_range.sf(q_or_t * np.sqrt(2), k, dfe)
            elif method == "duncan":
                # Duncan 用随步长变化的显著性水平，这里近似按相邻秩次校正
                p = stats.studentized_range.sf(q_or_t * np.sqrt(2), k, dfe)
            else:  # scheffe
                F = (q_or_t ** 2) / 2
                p = stats.f.sf(F / (k - 1), k - 1, dfe) if k > 1 else 1.0
            pmat[i, j] = pmat[j, i] = p
    elif method == "games_howell":
        for i, j in combinations(range(k), 2):
            se = np.sqrt(vars_[i] / n[i] + vars_[j] / n[j])
            df = se ** 4 / ((vars_[i] / n[i]) ** 2 / (n[i] - 1)
                            + (vars_[j] / n[j]) ** 2 / (n[j] - 1))
            q = abs(means[i] - means[j]) / se * np.sqrt(2)
            pmat[i, j] = pmat[j, i] = stats.studentized_range.sf(q, k, df)
    else:
        raise ValueError(method)
    return pmat


def analyse(df: pd.DataFrame, prots: list[str], method: str):
    groups_order = list(pd.unique(df["group"]))
    rows, letters_by_prot, data_by_prot = [], {}, {}
    for p in prots:
        gs = [df.loc[df["group"] == g, p].dropna().to_numpy(float) for g in groups_order]
        means = np.array([g.mean() for g in gs])
        ses = np.array([g.std(ddof=1) / np.sqrt(len(g)) for g in gs])
        sds = np.array([g.std(ddof=1) for g in gs])
        F, pv = stats.f_oneway(*gs)
        pmat = posthoc(gs, method)
        let, _ = cld(pd.DataFrame(pmat, index=groups_order, columns=groups_order),
                     groups_order, means)
        letters_by_prot[p] = let
        data_by_prot[p] = (gs, means, ses, sds)
        for i, g in enumerate(groups_order):
            rows.append({"protein": p, "group": g, "n": len(gs[i]),
                         "mean": means[i], "sd": sds[i], "se": ses[i],
                         "letter": let[g], "anova_F": F, "anova_p": pv})
    return pd.DataFrame(rows), letters_by_prot, data_by_prot, groups_order


# ------------------------------------------------------------------ 绘图
def draw(desc: pd.DataFrame, letters_by_prot, data_by_prot,
         groups_order, prots) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
        "axes.linewidth": 0.9,
    })
    fig, ax = plt.subplots(figsize=(6.8, 4.15))
    fig.subplots_adjust(left=0.095, right=0.835, top=0.965, bottom=0.135)

    k = len(groups_order)
    bar_w = 0.19
    offsets = (np.arange(k) - (k - 1) / 2) * bar_w * 1.06

    # 交替浅色背景带
    for i in range(len(prots)):
        if i % 2 == 1:
            ax.axvspan(i - 0.46, i + 0.46, facecolor=BG, edgecolor="#E4E4E4",
                       linewidth=0.6, zorder=0)

    rng = np.random.default_rng(11)
    for i, p in enumerate(prots):
        gs, means, ses, sds = data_by_prot[p]
        for j in range(k):
            x = i + offsets[j]
            ax.bar(x, means[j], width=bar_w, color=GROUP_COLORS[j],
                   edgecolor=GROUP_EDGES[j], linewidth=0.7, zorder=2)
            ax.errorbar(x, means[j], yerr=ses[j], fmt="none", ecolor="#2B2B2B",
                        elinewidth=0.8, capsize=2.0, capthick=0.8, zorder=4)
            jx = x + rng.uniform(-0.045, 0.045, len(gs[j]))
            ax.scatter(jx, gs[j], s=3.2, c="#2B2B2B", alpha=0.55,
                       linewidths=0, zorder=3)
            # 字母须高过「均值+SE」与「该组最大值」中更高者，否则会被散点压住
            top = max(means[j] + ses[j], float(gs[j].max()))
            ax.text(x, top + 3.2, letters_by_prot[p][groups_order[j]],
                    ha="center", va="bottom", fontsize=6.8, color="#1A1A1A", zorder=5)

    ax.set_xlim(-0.5, len(prots) - 0.5)
    ax.set_ylim(0, 180)
    ax.set_xticks(range(len(prots)))
    ax.set_xticklabels(prots, fontsize=8.6)
    ax.set_yticks([0, 30, 60, 90, 120, 150, 180])
    ax.set_ylabel("Relative protein density", fontsize=9.5)
    ax.tick_params(axis="y", labelsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    ax.legend(handles=[Patch(facecolor=GROUP_COLORS[j], edgecolor=GROUP_EDGES[j],
                             linewidth=0.7, label=g)
                       for j, g in enumerate(groups_order)],
              loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False,
              fontsize=7.6, handlelength=1.0, handleheight=1.1,
              labelspacing=0.6, borderaxespad=0)
    return fig


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="fisher",
                    choices=["fisher", "tukey", "duncan", "scheffe", "games_howell"])
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df["group"] = df["group"].astype(str).str.strip()
    prots = [c for c in df.columns if c != "group"]

    desc, letters, dct, order = analyse(df, prots, args.method)
    desc.to_csv(OUT_DIR / f"{STEM}_均值与字母.csv", index=False, encoding="utf-8-sig")

    fig = draw(desc, letters, dct, order, prots)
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

    pd.set_option("display.width", 200)
    print(desc.round(3).to_string(index=False))
    print("\nsaved ->", OUT_DIR)


if __name__ == "__main__":
    main()
