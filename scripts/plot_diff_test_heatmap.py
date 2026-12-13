# -*- coding: utf-8 -*-
"""差异性检验热图（热图 + 紧凑字母标识）

复现平台卡片「差异性检验热图」：
  第 1 行 = 列所属大类（tumor / tumorS / normal / normalS …）
  第 2 行 = 每个大类内的样本名（tumor1…），这些样本是该大类的重复
  第 1 列（第 2 行起）= 行分组（基因）
  其余 = 数值；每个大类取样本均值作为色块颜色，字母来自大类间两两比较

算法（`METHOD` 可选）
  Tukeys_HSD      statsmodels pairwise_tukeyhsd（自带 FWER 校正）
  Student_t_test  两样本 t（方差齐），P 值再做 BH
  Welch_t_test    两样本 t（方差不齐），P 值再做 BH
  Wilcoxon        Mann-Whitney U，P 值再做 BH
  Dunn_test       Kruskal-Wallis 后的 Dunn 检验，Holm 校正
  Games_Howell    方差异质下的 q 检验（studentized range），自带校正
字母标识：同一行内共享字母 = 该对比较 p ≥ 0.05（compact letter display）

输出：output/差异性检验热图/
  差异性检验热图.{png,pdf,svg,tif}
  差异性检验热图结果.xlsx（组均值 / 两两检验 / 字母标识）
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/差异性检验热图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/差异性检验热图")

METHOD = "Tukeys_HSD"      # Tukeys_HSD / Student_t_test / Welch_t_test / Wilcoxon / Dunn_test / Games_Howell
ALPHA = 0.05
CMAP = "RdYlBu_r"
FS = 8

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


# --------------------------------------------------------------------------- 统计
def bh(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, float)
    m = len(p)
    order = np.argsort(p)
    out = np.empty(m)
    ranked = p[order] * m / np.arange(1, m + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out[order] = np.clip(ranked, 0, 1)
    return out


def holm(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, float)
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    run = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * p[idx])
        run = max(run, val)
        adj[idx] = run
    return adj


def pairwise(groups: list[str], data: dict[str, np.ndarray]) -> pd.DataFrame:
    """返回两两比较的原始 P 与校正后 P。"""
    pairs = list(combinations(groups, 2))
    raw, extra = [], []
    if METHOD == "Tukeys_HSD":
        from statsmodels.stats.multicomp import pairwise_tukeyhsd
        vals = np.concatenate([data[g] for g in groups])
        lab = np.concatenate([[g] * len(data[g]) for g in groups])
        res = pairwise_tukeyhsd(vals, lab)
        tab = res.summary().data[1:]
        got = {(r[0], r[1]): float(r[3]) for r in tab}
        for a, b in pairs:
            p = got.get((a, b), got.get((b, a), np.nan))
            raw.append(p)
            extra.append(p)                       # 已含 FWER 校正
        return pd.DataFrame({"group1": [a for a, _ in pairs],
                             "group2": [b for _, b in pairs],
                             "p": raw, "p_adj": extra})
    for a, b in pairs:
        x, y = data[a], data[b]
        if METHOD == "Dunn_test":
            continue
        if METHOD == "Wilcoxon":
            _, p = stats.mannwhitneyu(x, y, alternative="two-sided")
        elif METHOD == "Welch_t_test":
            _, p = stats.ttest_ind(x, y, equal_var=False)
        else:
            _, p = stats.ttest_ind(x, y, equal_var=True)
        raw.append(float(p))
    if METHOD == "Dunn_test":
        allv = np.concatenate([data[g] for g in groups])
        N = len(allv)
        ranks = stats.rankdata(allv)
        idx, mean_rank = 0, {}
        for g in groups:
            n = len(data[g])
            mean_rank[g] = ranks[idx:idx + n].mean()
            idx += n
        _, counts = np.unique(allv, return_counts=True)
        tie = float((counts ** 3 - counts).sum())
        denom0 = N * (N + 1) / 12.0 - tie / (12.0 * (N - 1))
        ps = []
        for a, b in pairs:
            na, nb = len(data[a]), len(data[b])
            z = (mean_rank[a] - mean_rank[b]) / np.sqrt(denom0 * (1 / na + 1 / nb))
            ps.append(float(2 * stats.norm.sf(abs(z))))
        raw = ps
    if METHOD == "Games_Howell":
        ps = []
        for a, b in pairs:
            x, y = data[a], data[b]
            na, nb = len(x), len(y)
            va, vb = x.var(ddof=1) / na, y.var(ddof=1) / nb
            t = (x.mean() - y.mean()) / np.sqrt(va + vb)
            df = (va + vb) ** 2 / (va ** 2 / (na - 1) + vb ** 2 / (nb - 1))
            q = np.sqrt(2) * abs(t)
            ps.append(float(stats.studentized_range.sf(q, len(groups), df)))
        raw = ps
    adj = holm(raw) if METHOD == "Dunn_test" else bh(raw)
    return pd.DataFrame({"group1": [a for a, _ in pairs],
                         "group2": [b for _, b in pairs],
                         "p": raw, "p_adj": adj})


def letters(groups: list[str], pmap: dict[tuple[str, str], float]) -> dict[str, str]:
    """紧凑字母标识：穷举极大团 + 贪心覆盖。"""
    def same(a, b):
        if a == b:
            return True
        p = pmap.get((a, b), pmap.get((b, a), 0.0))
        return bool(np.isfinite(p) and p >= ALPHA)

    cliques = []
    for mask in range(1, 1 << len(groups)):
        sub = [g for i, g in enumerate(groups) if mask >> i & 1]
        if all(same(a, b) for a, b in combinations(sub, 2)):
            cliques.append(sub)
    cliques.sort(key=len, reverse=True)
    chosen, left = [], set(groups)
    while left:
        cand = [c for c in cliques if left & set(c)]
        if not cand:
            break
        best = max(cand, key=lambda c: (len(left & set(c)), len(c)))
        chosen.append(best)
        left -= set(best)
    lab = "abcdefghij"
    out = {g: "" for g in groups}
    for i, c in enumerate(chosen):
        for g in c:
            out[g] += lab[i]
    return {g: "".join(sorted(v)) for g, v in out.items()}


# --------------------------------------------------------------------------- 主流程
def main() -> None:
    raw = pd.read_excel(DATA_FILE, header=None)
    grp_row = raw.iloc[0, 1:].astype(str).tolist()
    smp_row = raw.iloc[1, 1:].astype(str).tolist()
    genes = raw.iloc[2:, 0].astype(str).tolist()
    mat = raw.iloc[2:, 1:].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    groups = list(dict.fromkeys(grp_row))
    # 用列位置而非列名索引：样本名可能重名（本表 tumor 组有一列也叫 normal2）
    cols_of = {g: [j for j, gg in enumerate(grp_row) if gg == g] for g in groups}
    dup = pd.Series(smp_row)[pd.Series(smp_row).duplicated()].tolist()
    if dup:
        print(f"[warn] 样本名重复：{sorted(set(dup))}（按列位置分组，不受影响，但原表命名需核对）")
    print(f"行分组 {len(genes)} 个；大类 {groups}；每类样本数 "
          + ", ".join(f"{g}={len(v)}" for g, v in cols_of.items())
          + f"；算法 {METHOD}")

    means = pd.DataFrame(index=genes, columns=groups, dtype=float)
    letters_by_gene, rec = {}, []
    for gene in genes:
        gi = genes.index(gene)
        data = {g: mat[gi, cols_of[g]] for g in groups}
        data = {g: v[np.isfinite(v)] for g, v in data.items()}
        for g in groups:
            means.loc[gene, g] = data[g].mean() if len(data[g]) else np.nan
        tab = pairwise(groups, data)
        pmap = {(r["group1"], r["group2"]): r["p_adj"] for _, r in tab.iterrows()}
        letters_by_gene[gene] = letters(groups, pmap)
        for _, r in tab.iterrows():
            rec.append({"基因": gene, "组1": r["group1"], "组2": r["group2"],
                        "n1": len(data[r["group1"]]), "n2": len(data[r["group2"]]),
                        "p_raw": None if pd.isna(r["p"]) else round(float(r["p"]), 6),
                        "p_adj": None if pd.isna(r["p_adj"]) else round(float(r["p_adj"]), 6),
                        "significant": "yes" if (not pd.isna(r["p_adj"]) and r["p_adj"] < ALPHA)
                                       else "no"})
    tests = pd.DataFrame(rec)
    print(f"两两比较 {len(tests)} 次；校正后显著 {int((tests['significant'] == 'yes').sum())} 次")

    # ---------------- 绘图
    vals = means.to_numpy(float)
    lim = float(np.nanmax(np.abs(vals)))
    lim = np.ceil(lim * 10) / 10
    nr, nc = vals.shape
    fig, ax = plt.subplots(figsize=(0.62 * nc + 2.6, 0.30 * nr + 1.5), facecolor="white")
    im = ax.imshow(vals, cmap=CMAP, vmin=-lim, vmax=lim, aspect="auto")

    for i in range(nr):
        for j, g in enumerate(groups):
            v = vals[i, j]
            if not np.isfinite(v):
                continue
            txt_color = "white" if abs(v) > lim * 0.62 else "#1A1A1A"
            ax.text(j, i, letters_by_gene[genes[i]][g], ha="center", va="center",
                    fontsize=FS - 1, color=txt_color, fontweight="bold", zorder=3)

    ax.set_xticks(range(nc))
    ax.set_xticklabels(groups, fontsize=FS - 0.5, fontweight="bold")
    ax.set_yticks(range(nr))
    ax.set_yticklabels(genes, fontsize=FS - 1.5)
    ax.set_xticks(np.arange(-0.5, nc, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, nr, 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=0.9)
    ax.tick_params(which="both", length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)

    cbar = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03, ticks=np.linspace(-lim, lim, 5))
    cbar.ax.tick_params(labelsize=FS - 1.5, length=2)
    cbar.outline.set_visible(False)
    cbar.set_label("Mean value", fontsize=FS - 0.5, labelpad=6)

    fig.subplots_adjust(left=0.135, right=0.90, top=0.955, bottom=0.115)
    fig.text(0.012, 0.062,
             "Cell colour = group mean; letters = compact letter display from pairwise "
             f"{METHOD.replace('_', ' ')} (shared letter: P \u2265 {ALPHA:g}).",
             fontsize=6.4, color="#404040", ha="left")
    fig.text(0.012, 0.028,
             f"Replicates per group: " + "; ".join(f"{g} n = {len(cols_of[g])}"
                                                   for g in groups) + ".",
             fontsize=6.4, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "差异性检验热图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im2:
        rgb = im2.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    lab_tab = pd.DataFrame([{"基因": g, **{k: v for k, v in letters_by_gene[g].items()}}
                            for g in genes])
    with pd.ExcelWriter(OUT_DIR / "差异性检验热图结果.xlsx", engine="openpyxl") as w:
        means.round(4).to_excel(w, sheet_name="组均值")
        tests.to_excel(w, sheet_name="两两检验", index=False)
        lab_tab.to_excel(w, sheet_name="字母标识", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
