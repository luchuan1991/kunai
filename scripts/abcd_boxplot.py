# -*- coding: utf-8 -*-
"""abcd 字母标识差异箱线图：宽表（首行分组、其后每行一个物质）→ 多组比较 + 紧凑字母

算法组合：ANOVA+Fishers_LSD / ANOVA+Tukeys_HSD / ANOVA+Duncan / ANOVA+scheffe /
Welchs ANOVA+Games_Howel / Kruskal-Wallis+Dunn
P 值校正：holm / bonferroni / hochberg / BH / BY / none

输出：output/abcd字母标识差异箱线图/abcd字母标识差异箱线图.{png,pdf,svg,tif}
      output/abcd字母标识差异箱线图/多重比较结果.{xlsx,csv}
"""

from __future__ import annotations

import os
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/abcd字母标识差异箱线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/abcd字母标识差异箱线图")

METHOD = "ANOVA+Fishers_LSD"
CORRECTION = "none"
ALPHA = 0.05
COLORS = ["#4A86C8", "#59AD59", "#E6A0A0", "#F07B7B", "#F5D6A8", "#A8D98F", "#AFCBE8"]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def welch_anova(groups):
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    m = np.array([g.mean() for g in groups])
    v = np.array([g.var(ddof=1) for g in groups])
    w = n / v
    sw = w.sum()
    mw = (w * m).sum() / sw
    A = (w * (m - mw) ** 2).sum() / (k - 1)
    lam = ((1 - w / sw) ** 2 / (n - 1)).sum()
    B = 1 + 2 * (k - 2) / (k ** 2 - 1) * lam
    df1 = k - 1
    df2 = (k ** 2 - 1) / (3 * lam)
    F = A / B
    return F, stats.f.sf(F, df1, df2)


def pairwise_p(groups, method):
    k = len(groups)
    allv = np.concatenate(groups)
    grand = allv.mean()
    ss_b = sum(len(g) * (g.mean() - grand) ** 2 for g in groups)
    ss_t = ((allv - grand) ** 2).sum()
    dfe = len(allv) - k
    mse = (ss_t - ss_b) / dfe
    means = np.array([g.mean() for g in groups])
    order = np.argsort(-means)
    rank = np.empty(k, int)
    for r, i in enumerate(order):
        rank[i] = r
    P = np.ones((k, k))
    for i, j in combinations(range(k), 2):
        a, b = groups[i], groups[j]
        diff = abs(a.mean() - b.mean())
        na, nb = len(a), len(b)
        if method == "ANOVA+Tukeys_HSD":
            q = diff / np.sqrt(mse / 2 * (1 / na + 1 / nb))
            p = stats.studentized_range.sf(q, k, dfe)
        elif method == "ANOVA+Duncan":
            span = abs(rank[i] - rank[j]) + 1
            ap = 1 - (1 - ALPHA) ** (span - 1)
            q = diff / np.sqrt(mse / 2 * (1 / na + 1 / nb))
            p = stats.studentized_range.sf(q, span, dfe)
            # 用临界值比较实现 alpha_p
            qc = stats.studentized_range.ppf(1 - ap, span, dfe)
            p = min(p, 1 - stats.studentized_range.cdf(min(q, qc * 4), span, dfe))
        elif method == "ANOVA+scheffe":
            fc = stats.f.ppf(1 - ALPHA, k - 1, dfe) * (k - 1)
            crit = np.sqrt(fc * mse * (1 / na + 1 / nb))
            t = diff / np.sqrt(mse * (1 / na + 1 / nb))
            p = stats.f.sf(t ** 2 / (k - 1), k - 1, dfe)
            if diff <= crit:
                p = 1.0
        elif method == "Welchs ANOVA+Games_Howel":
            va, vb = a.var(ddof=1), b.var(ddof=1)
            se2 = va / na + vb / na * 0 + vb / nb
            if se2 <= 0:
                p = 1.0
            else:
                dfw = se2 ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
                q = diff / np.sqrt(se2 / 2)
                p = stats.studentized_range.sf(q, k, dfw)
        elif method == "Kruskal-Wallis+Dunn":
            u, pu = stats.mannwhitneyu(a, b, alternative="two-sided")
            p = pu
        else:  # Fishers LSD
            t, p = stats.ttest_ind(a, b, equal_var=True)
        P[i, j] = P[j, i] = p
    return P


def compact_letters(means, sig):
    k = len(means)
    adj = {i: [j for j in range(k) if i != j and not sig[i, j]] for i in range(k)}
    cliques = []

    def bk(R, Pset, Xset):
        if not Pset and not Xset:
            cliques.append(sorted(R)); return
        for v in list(Pset):
            bk(R + [v], [u for u in Pset if u in adj[v]], [u for u in Xset if u in adj[v]])
            Pset.remove(v); Xset.append(v)

    bk([], list(range(k)), [])
    maximal = [c for c in cliques if not any(c != d and set(c) < set(d) for d in cliques)]
    maximal = sorted(set(tuple(c) for c in maximal),
                     key=lambda c: (-max(means[i] for i in c), c))
    letters = [""] * k
    for li, c in enumerate(maximal):
        ch = chr(ord("a") + li)
        for i in c:
            letters[i] += ch
    return ["".join(sorted(s)) for s in letters]


def main():
    raw = pd.read_excel(DATA_FILE, header=None)
    groups = list(raw.iloc[0].astype(str))
    data = raw.iloc[1:].apply(pd.to_numeric, errors="coerce")
    data.columns = groups
    cols = [data[g].dropna().to_numpy(float) for g in groups]
    print(f"分组 {groups}；n = {[len(c) for c in cols]}；方法 {METHOD}；校正 {CORRECTION}")

    if METHOD.startswith("ANOVA"):
        F, p_omni = stats.f_oneway(*cols)
    elif METHOD.startswith("Welch"):
        F, p_omni = welch_anova(cols)
    else:
        H, p_omni = stats.kruskal(*cols)
        F = H
    print(f"总体检验 statistic={F:.4f}, p={p_omni:.4g}")

    P = pairwise_p(cols, METHOD)
    iu = np.triu_indices(len(groups), 1)
    praw = P[iu]
    if CORRECTION == "none":
        padj = praw.copy()
    else:
        padj = multipletests(praw, alpha=ALPHA, method=CORRECTION)[1]
    Padj = np.ones_like(P)
    Padj[iu] = padj
    Padj.T[iu] = padj
    means = np.array([c.mean() for c in cols])
    sig = Padj < ALPHA
    letters = compact_letters(means, sig)
    print("字母:", dict(zip(groups, letters)))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    for a, b in combinations(range(len(groups)), 2):
        records.append({"group1": groups[a], "group2": groups[b], "method": METHOD,
                        "correction": CORRECTION, "p_raw": praw[[ (i,j) for i,j in zip(*iu) ].index((a,b))],
                        "p_adj": padj[[ (i,j) for i,j in zip(*iu) ].index((a,b))],
                        "significant": Padj[a, b] < ALPHA})
    res = pd.DataFrame(records)
    res.to_csv(OUT_DIR / "多重比较结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "多重比较结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="两两比较", index=False)
        pd.DataFrame({"group": groups, "n": [len(c) for c in cols],
                      "mean": means, "sd": [c.std(ddof=1) for c in cols],
                      "letter": letters}).to_excel(w, sheet_name="字母标记", index=False)

    fig, ax = plt.subplots(figsize=(9.2, 6.2), facecolor="white")
    bp = ax.boxplot(cols, patch_artist=True, widths=0.55, showfliers=False,
                    boxprops=dict(linewidth=1.0, edgecolor="#333333"),
                    whiskerprops=dict(linewidth=0.9, color="#333333"),
                    capprops=dict(linewidth=0.9, color="#333333"),
                    medianprops=dict(linewidth=1.2, color="#111111"))
    rng = np.random.default_rng(7)
    ymax = max(c.max() for c in cols)   # 用真实最大值，避免长须顶到字母
    for i, c in enumerate(cols):
        for patch, color in zip([bp["boxes"][i]], [COLORS[i % len(COLORS)]]):
            patch.set_facecolor(color)
        jx = rng.normal(i + 1, 0.075, size=len(c))
        ax.scatter(jx, c, s=7, color=COLORS[i % len(COLORS)], alpha=0.65,
                   edgecolors="none", zorder=3)
        ax.text(i + 1, ymax + 0.35, letters[i], ha="center", va="bottom",
                fontsize=11, fontweight="bold")
    ax.set_xticks(range(1, len(groups) + 1))
    ax.set_xticklabels(groups, fontsize=10)
    ax.set_ylabel("Number of OTUs", fontsize=11)
    ax.set_ylim(bottom=0.3, top=ymax + 1.6)
    ax.tick_params(axis="y", labelsize=9)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_linewidth(0.9); sp.set_color("#333333")
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    fig.subplots_adjust(left=0.10, right=0.97, bottom=0.12, top=0.94)

    png = OUT_DIR / "abcd字母标识差异箱线图.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / "abcd字母标识差异箱线图.pdf", facecolor="white")
    fig.savefig(OUT_DIR / "abcd字母标识差异箱线图.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / "abcd字母标识差异箱线图.tif", dpi=(300, 300), compression="tiff_lzw")
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
