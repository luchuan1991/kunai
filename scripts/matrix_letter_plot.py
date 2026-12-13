# -*- coding: utf-8 -*-
"""矩阵字母标识图（compact letter display matrix）

复现平台卡片：首列分组（物质 ID），其余列为各分组/指标。
对每个分组内的各列做单因素方差分析 + 多重比较，生成紧凑字母标记：
含相同字母的两列无显著差异，字母不同则显著。

算法：Fishers_LSD（默认）/ Tukeys_HSD / Duncan / scheffe / Games_Howel。

输出：output/矩阵字母标识图/矩阵字母标识图.{png,pdf,svg,tif}
      output/矩阵字母标识图/字母标记结果.{xlsx,csv}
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

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/矩阵字母标识图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/矩阵字母标识图")
METHOD = "Fishers_LSD"
ALPHA = 0.05
COLORS = ["#E6A54B", "#9B2FA8", "#6E86D8", "#F0BFC8", "#7FC4B4"]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def pairwise_p(mat: np.ndarray, method: str) -> np.ndarray:
    """mat: n_rep × k，返回 k×k 的 p 值矩阵（下三角镜像）。"""
    n, k = mat.shape
    grand = mat.mean()
    ss_between = n * sum((mat[:, j].mean() - grand) ** 2 for j in range(k))
    ss_total = ((mat - grand) ** 2).sum()
    sse = ss_total - ss_between
    dfe = k * (n - 1)
    mse = sse / dfe if dfe > 0 else np.nan

    P = np.ones((k, k))
    for i, j in combinations(range(k), 2):
        a, b = mat[:, i], mat[:, j]
        diff = abs(a.mean() - b.mean())
        if method == "Tukeys_HSD":
            q = diff / np.sqrt(mse / n)
            p = stats.studentized_range.sf(q, k, dfe)
        elif method == "Duncan":
            # Duncan 按跨度 p 调整 alpha_p = 1-(1-alpha)^(p-1)
            ranks = sorted([mat[:, t].mean() for t in range(k)])
            p_rank = ranks.index(a.mean()) and 0
            r1 = ranks.index(a.mean()); r2 = ranks.index(b.mean())
            span = abs(r2 - r1) + 1
            ap = 1 - (1 - ALPHA) ** (span - 1)
            q = diff / np.sqrt(mse / n)
            p = stats.studentized_range.sf(q, span, dfe) if span > 1 else stats.studentized_range.sf(q, k, dfe)
            # alpha 调整通过临界值比较更稳妥，这里用等效分位重算
            qcrit = stats.studentized_range.ppf(1 - ap, span, dfe) if span > 1 else stats.studentized_range.ppf(1 - ALPHA, k, dfe)
            p = 1 - stats.studentized_range.cdf(min(q, qcrit * 3), span, dfe) if span > 1 else p
        elif method == "scheffe":
            fcrit = (k - 1) * stats.f.ppf(1 - ALPHA, k - 1, dfe)
            tcrit = np.sqrt(fcrit * mse * (2 / n))
            p = stats.f.sf((diff ** 2 / (mse * 2 / n)) / (k - 1), k - 1, dfe)
            if diff <= tcrit:
                p = 1.0
        elif method == "Games_Howel":
            va, vb = a.var(ddof=1), b.var(ddof=1)
            se2 = va / n + vb / n
            if se2 <= 0:
                p = 1.0
            else:
                dfw = se2 ** 2 / ((va / n) ** 2 / (n - 1) + (vb / n) ** 2 / (n - 1))
                q = diff / np.sqrt(se2 / 2)
                p = stats.studentized_range.sf(q, k, dfw)
        else:  # Fishers_LSD
            t, pv = stats.ttest_ind(a, b, equal_var=True)
            p = pv
        P[i, j] = P[j, i] = p
    return P


def compact_letters(means: np.ndarray, P: np.ndarray, alpha: float = 0.05) -> list[str]:
    """用「不显著差异图」的最大团覆盖生成紧凑字母。
    同一最大团内的任意两组无显著差异，共享一个字母；跨团有差异则字母不同。
    这样 p-mTOR 同时属于两个团时会得到 'ab'，与平台卡片一致。"""
    k = len(means)
    adj = {i: set(j for j in range(k) if i != j and P[i, j] >= alpha) for i in range(k)}
    cliques: list[list[int]] = []

    def bronk(R: list[int], Pset: set[int], Xset: set[int]) -> None:
        if not Pset and not Xset:
            cliques.append(sorted(R))
            return
        for v in list(Pset):
            bronk(R + [v], Pset & adj[v], Xset & adj[v])
            Pset.discard(v); Xset.add(v)

    bronk([], set(range(k)), set())
    # 去掉被其它团包含的团，按规模降序分配字母
    maximal = [c for c in cliques if not any(c != d and set(c) < set(d) for d in cliques)]
    # 字母从均值最高的团开始编号（a 给最高组），与卡片一致
    maximal = sorted(set(tuple(c) for c in maximal),
                     key=lambda c: (-max(means[i] for i in c), c))
    letters = [""] * k
    for li, clique in enumerate(maximal):
        ch = chr(ord("a") + li)
        for i in clique:
            letters[i] += ch
    return ["".join(sorted(s)) for s in letters]


def main():
    raw = pd.read_excel(DATA_FILE)
    gcol = raw.columns[0]
    groups = list(dict.fromkeys(raw[gcol]))
    vars_ = list(raw.columns[1:])
    print(f"分组 {groups}；指标 {vars_}；方法 {METHOD}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    letters_map = {}
    for g in groups:
        mat = raw[raw[gcol] == g][vars_].apply(pd.to_numeric, errors="coerce").to_numpy(float)
        P = pairwise_p(mat, METHOD)
        means = mat.mean(axis=0)
        lets = compact_letters(means, P, ALPHA)
        letters_map[g] = lets
        for i, v in enumerate(vars_):
            for j in range(i + 1, len(vars_)):
                records.append({"group": g, "var1": v, "var2": vars_[j], "method": METHOD,
                                "p": P[i, j], "significant": P[i, j] < ALPHA})
        print(g, dict(zip(vars_, lets)))

    res = pd.DataFrame(records)
    res.to_csv(OUT_DIR / "字母标记结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "字母标记结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="两两比较", index=False)
        pd.DataFrame(letters_map, index=vars_).T.to_excel(w, sheet_name="字母标记")

    # 2×4 网格：每个分组两幅（箱线 + 柱状）
    fig, axes = plt.subplots(2, 4, figsize=(14, 6.6), facecolor="white")
    for gi, g in enumerate(groups[:4]):
        row, slot = gi // 2, gi % 2
        mat = raw[raw[gcol] == g][vars_].apply(pd.to_numeric, errors="coerce").to_numpy(float)
        lets = letters_map[g]
        ymax = np.nanmax(mat) * 1.12
        ymin = max(0, np.nanmin(mat) * 0.86)
        for col, kind in [(slot, "box"), (slot + 2, "bar")]:
            ax = axes[row][col]
            if kind == "box":
                ax.boxplot(mat, patch_artist=True, widths=0.55,
                           boxprops=dict(linewidth=0.8), whiskerprops=dict(linewidth=0.8),
                           capprops=dict(linewidth=0.8), medianprops=dict(linewidth=1.0))
                for patch, c in zip(ax.patches, COLORS):
                    patch.set_facecolor(c)
            else:
                ax.bar(range(len(vars_)), mat.mean(axis=0), color=COLORS,
                       edgecolor="#777777", linewidth=0.5, width=0.62)
            for i, v in enumerate(vars_):
                ax.text(i + 1, ymax + (ymax - ymin) * 0.02, lets[i],
                        ha="center", va="bottom", fontsize=9, fontweight="bold")
            ax.set_xticks(range(1, len(vars_) + 1) if kind == "box" else range(len(vars_)))
            ax.set_xticklabels(vars_, fontsize=6.5)
            ax.set_ylim(ymin, ymax + (ymax - ymin) * 0.10)
            ax.set_ylabel(g, fontsize=8)
            ax.tick_params(axis="y", labelsize=7)
            ax.grid(False)
            for sp in ax.spines.values():
                sp.set_linewidth(0.8)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
    fig.subplots_adjust(left=0.06, right=0.98, bottom=0.12, top=0.94, wspace=0.38, hspace=0.45)

    png = OUT_DIR / "矩阵字母标识图.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / "矩阵字母标识图.pdf", facecolor="white")
    fig.savefig(OUT_DIR / "矩阵字母标识图.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / "矩阵字母标识图.tif", dpi=(300, 300), compression="tiff_lzw")
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
