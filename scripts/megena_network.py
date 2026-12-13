# -*- coding: utf-8 -*-
"""MEGENA 风格的多尺度共表达模块分析。

流程：
  1. 基因×样本矩阵标准化，回归掉第一主成分（全局表达成分，本例占 58.5%）
  2. 以残差相关构造平面过滤网络 PFN（TMFG：三角化最大过滤图，边数恰为 3n-6）
  3. 以 1-r 为距离做平均连接层次聚类，按高度切分得到模块（<MIN_SIZE 并入 grey）
  4. 模块 QC：规模、模块内平均相关、密度、hub 基因、置换检验 p、BH-FDR

输出：模块层次图四件套 + sub-cluster 结果表 + PFN 基因关联权重表
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from scipy.cluster.hierarchy import linkage, fcluster, dendrogram
from scipy.spatial.distance import squareform

DATA = Path(__file__).resolve().parents[1] / "data/omics/多尺度嵌入式基因共表达网络分析（MEGENA）.xlsx"
OUT = Path("D:/kunai/output/MEGENA")
STEM = "MEGENA模块层次图"

CUT_H = 0.90        # 树切分高度（1-r 距离）
MIN_SIZE = 12       # 最小模块基因数
N_PERM = 100        # 置换次数（与平台参数一致）
SEED = 2026

PALETTE = ["#4E79A7", "#F28E2B", "#59A14F", "#E15759", "#B07AA1",
           "#76B7B2", "#EDC948", "#FF9DA7", "#9C755F", "#BAB0AC"]


def resid_corr(X: np.ndarray, n_pc: int = 1):
    """按基因标准化后回归掉前 n_pc 个主成分，返回残差相关矩阵。"""
    Z = (X - X.mean(1, keepdims=True)) / X.std(1, keepdims=True, ddof=1)
    U, S, Vt = np.linalg.svd(Z, full_matrices=False)
    Res = Z - sum(S[k] * np.outer(U[:, k], Vt[k]) for k in range(n_pc))
    R = np.corrcoef(Res)
    np.fill_diagonal(R, 1.0)
    return R, S


def tmfg(W: np.ndarray):
    """三角化最大过滤图：从最大权四面体出发，逐点插入增益最大的面。

    产出平面图，边数 = 3n-6（n>=4），与 MEGENA 的 PFN 同属平面过滤族。
    """
    n = W.shape[0]
    iu = np.triu_indices(n, 1)
    k = int(np.argmax(W[iu]))
    i, j = int(iu[0][k]), int(iu[1][k])
    rest = [x for x in range(n) if x not in (i, j)]
    k1 = max(rest, key=lambda x: W[i, x] + W[j, x]); rest.remove(k1)
    k2 = max(rest, key=lambda x: W[i, x] + W[j, x] + W[k1, x]); rest.remove(k2)
    F = np.array([(i, j, k1), (i, j, k2), (i, k1, k2), (j, k1, k2)])
    rem = np.array(rest)
    while len(rem):
        gain = W[np.ix_(rem, F[:, 0])] + W[np.ix_(rem, F[:, 1])] + W[np.ix_(rem, F[:, 2])]
        r_, f_ = np.unravel_index(np.argmax(gain), gain.shape)
        c = rem[r_]
        a, b, d = F[f_]
        F = np.vstack([np.delete(F, f_, axis=0), [[a, b, c], [a, c, d], [b, c, d]]])
        rem = np.delete(rem, r_)
    e = set()
    for a, b, c in F:
        e.update({(min(a, b), max(a, b)), (min(a, c), max(a, c)), (min(b, c), max(b, c))})
    return np.array(sorted(e))


def module_stats(R, labels, edges, genes):
    rows = []
    for lab in sorted(set(labels) - {"grey"}):
        idx = np.where(labels == lab)[0]
        k = len(idx)
        sub = R[np.ix_(idx, idx)]
        mean_r = (sub.sum() - k) / (k * (k - 1)) if k > 1 else np.nan
        eset = {(a, b) for a, b in edges}
        n_in = sum(1 for x in idx for y in idx if x < y and (x, y) in eset)
        deg = np.array([sum(1 for y in idx if (min(x, y), max(x, y)) in eset) for x in idx])
        hub = [genes[idx[t]] for t in np.argsort(-deg)[:3]]
        rows.append({"module": lab, "n_genes": k, "mean_r": mean_r,
                     "density": n_in / (k * (k - 1) / 2), "n_pfn_edges": n_in,
                     "hub_genes": ", ".join(hub)})
    return pd.DataFrame(rows)


def perm_pvalues(X, labels, n_perm=N_PERM, seed=SEED):
    """基因内打乱样本标签，检验模块内平均相关是否高于随机。"""
    rng = np.random.default_rng(seed)
    mods = [lab for lab in sorted(set(labels) - {"grey"})]
    idxs = [np.where(labels == m)[0] for m in mods]
    obs = []
    for idx in idxs:
        sub = np.corrcoef(X[idx])
        k = len(idx)
        obs.append((sub.sum() - k) / (k * (k - 1)))
    obs = np.array(obs)
    null = np.zeros((n_perm, len(mods)))
    for p in range(n_perm):
        Xp = np.array([rng.permutation(row) for row in X])
        Rp = np.corrcoef(Xp)
        for t, idx in enumerate(idxs):
            sub = Rp[np.ix_(idx, idx)]
            k = len(idx)
            null[p, t] = (sub.sum() - k) / (k * (k - 1))
    pv = (np.sum(null >= obs, axis=0) + 1) / (n_perm + 1)
    # BH
    order = np.argsort(pv)
    q = np.empty_like(pv)
    q[order] = np.minimum.accumulate((pv[order] * len(pv) / np.arange(1, len(pv) + 1))[::-1])[::-1]
    return obs, pv, np.clip(q, 0, 1)


def draw(Z, labels, parent, stats, n_genes, h_fine=CUT_H, h_coarse=1.00):
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 8,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    mods = list(stats["module"])
    cmap = {m: PALETTE[i % len(PALETTE)] for i, m in enumerate(mods)}
    cmap["grey"] = "#D9D9D9"
    pars = sorted([p for p in dict.fromkeys(parent) if p != "grey"])
    pcol = {p: c for p, c in zip(pars, ["#2F4A5E", "#6E95AC", "#B9CED8", "#E8D3B0"])}
    pcol["grey"] = "#EDEDED"

    fig = plt.figure(figsize=(7.6, 5.0))
    gs = fig.add_gridspec(3, 2, width_ratios=[3.05, 1.0],
                          height_ratios=[1, 0.075, 0.11],
                          left=0.062, right=0.985, top=0.965, bottom=0.10,
                          wspace=0.11, hspace=0.16)

    ax = fig.add_subplot(gs[0, 0])
    dn = dendrogram(Z, ax=ax, no_labels=True, color_threshold=0,
                    above_threshold_color="#6E6E6E")
    ax.set_yticks([])
    for sp_ in ("top", "right", "left"):
        ax.spines[sp_].set_visible(False)
    ax.set_ylabel("1 − r", fontsize=9)
    ax.axhline(h_fine, color="#C0392B", lw=0.9, ls=(0, (4, 3)), zorder=1)
    ax.axhline(h_coarse, color="#31556E", lw=0.9, ls=(0, (1.4, 2.2)), zorder=1)
    ax.text(0.997, h_fine, f"scale 2 · h = {h_fine}", transform=ax.get_yaxis_transform(),
            fontsize=6.6, color="#C0392B", va="bottom", ha="right", zorder=6,
            bbox=dict(boxstyle="square,pad=0.18", fc="white", ec="none", alpha=0.92))
    ax.text(0.997, h_coarse, f"scale 1 · h = {h_coarse}", transform=ax.get_yaxis_transform(),
            fontsize=6.6, color="#31556E", va="bottom", ha="right", zorder=6,
            bbox=dict(boxstyle="square,pad=0.18", fc="white", ec="none", alpha=0.92))

    order = dn["leaves"]
    for row, (vals, cols, name) in enumerate((
            (parent, pcol, "S1"),
            (labels, cmap, "S2"))):
        axs = fig.add_subplot(gs[row + 1, 0])
        keys = list(cols)
        band = np.array([[keys.index(vals[i]) for i in order]])
        axs.imshow(band, aspect="auto", cmap=ListedColormap([cols[k] for k in keys]))
        axs.set_xticks([]); axs.set_yticks([0])
        axs.set_yticklabels([name], fontsize=6.6)
        axs.tick_params(length=0, pad=2)
        for sp_ in axs.spines.values():
            sp_.set_visible(False)
        # 在色带内写编号（够宽才写）
        run_start = 0
        for i in range(1, len(order) + 1):
            if i == len(order) or vals[order[i]] != vals[order[run_start]]:
                if i - run_start >= 12:
                    key = vals[order[run_start]]
                    hx = cols[key].lstrip("#")
                    lum = (0.299 * int(hx[0:2], 16) + 0.587 * int(hx[2:4], 16)
                           + 0.114 * int(hx[4:6], 16)) / 255
                    axs.text((run_start + i - 1) / 2, 0, key,
                             ha="center", va="center", fontsize=6.2,
                             color="white" if lum < 0.45 else "#1A1A1A")
                run_start = i
        if row == 1:
            axs.set_xlabel(f"{n_genes} genes ordered by hierarchical clustering", fontsize=8)

    axr = fig.add_subplot(gs[:, 1])
    st = stats.sort_values("n_genes", ascending=True)
    ypos = np.arange(len(st))
    axr.barh(ypos, st["n_genes"], color=[cmap[m] for m in st["module"]],
             height=0.72, edgecolor="none")
    axr.set_yticks(ypos)
    axr.set_yticklabels(st["module"], fontsize=7.5)
    axr.set_xlabel("Genes per module", fontsize=8.5)
    axr.tick_params(axis="x", labelsize=7.5, length=2.5)
    axr.tick_params(axis="y", length=0)
    for y, n_ in enumerate(st["n_genes"]):
        axr.text(n_ + max(st["n_genes"]) * 0.035, y, f"{n_}", va="center",
                 fontsize=6.8, color="#333333")
    axr.set_xlim(0, max(st["n_genes"]) * 1.25)
    for sp_ in ("top", "right"):
        axr.spines[sp_].set_visible(False)
    return fig, cmap


def save(fig, out, stem):
    out.mkdir(parents=True, exist_ok=True)
    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(out / f"{stem}.{ext}", facecolor="white", **kw)
    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = out / f"{stem}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)


def main():
    df = pd.read_excel(DATA).set_index("GENE")
    genes = list(df.index)
    X = df.to_numpy(float)

    R, S = resid_corr(X, 1)
    pc1 = S[0]**2 / (S**2).sum() * 100

    edges = tmfg(R)
    D = 1 - R
    np.fill_diagonal(D, 0)
    D = (D + D.T) / 2
    Z = linkage(squareform(D, checks=False), "average")
    lab = fcluster(Z, CUT_H, "distance")

    sizes = pd.Series(lab).value_counts()
    small = sizes[sizes < MIN_SIZE].index
    labels = np.array([f"M{int(v)}" if v not in small else "grey" for v in lab])

    # 粗尺度：同一棵树在更高处切分，得到父模块（子模块必然嵌套于父模块内）
    plab = fcluster(Z, 1.00, "distance")
    psz = pd.Series(plab).value_counts()
    psmall = psz[psz < MIN_SIZE].index
    parent = np.array([f"P{int(v)}" if v not in psmall else "grey" for v in plab])

    stats = module_stats(R, labels, edges, genes)
    stats = stats.sort_values("n_genes", ascending=False).reset_index(drop=True)

    # 按规模重新编号：M1/P1 为最大模块
    m_map = {old: f"M{i+1}" for i, old in enumerate(stats["module"])}
    labels = np.array([m_map.get(v, v) for v in labels])
    stats["module"] = [m_map[m] for m in stats["module"]]
    p_sizes = pd.Series(parent).value_counts()
    p_map = {old: f"P{i+1}" for i, old in enumerate(p_sizes.index) if old != "grey"}
    parent = np.array([p_map.get(v, v) for v in parent])
    obs, pv, q = perm_pvalues(X, labels)
    stats["mean_r_obs"] = obs
    stats["p_perm"] = pv
    stats["FDR"] = q
    stats["pct"] = stats["n_genes"] / len(genes) * 100
    stats = stats.sort_values("n_genes", ascending=False)

    fig, cmap = draw(Z, labels, parent, stats, len(genes))
    save(fig, OUT, STEM)
    plt.close(fig)

    # sub-cluster 结果表
    sub = stats.copy()
    sub.insert(1, "parent", [pd.Series(parent[labels == m]).mode()[0] for m in sub["module"]])
    sub.insert(2, "genes", [", ".join(np.array(genes)[labels == m][:8]) + ("..." if (labels == m).sum() > 8 else "")
                            for m in sub["module"]])
    sub.to_csv(OUT / f"{STEM}_sub-cluster结果表.csv", index=False, encoding="utf-8-sig")

    # PFN 基因关联权重表
    w = R[edges[:, 0], edges[:, 1]]
    pd.DataFrame({"gene1": [genes[i] for i in edges[:, 0]],
                  "gene2": [genes[j] for j in edges[:, 1]],
                  "weight_r": w, "distance": 1 - w,
                  "module_i": labels[edges[:, 0]], "module_j": labels[edges[:, 1]]}
                 ).sort_values("weight_r", ascending=False).to_csv(
        OUT / f"{STEM}_PFN基因关联权重表.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame({"gene": genes, "module": labels}).to_csv(
        OUT / f"{STEM}_基因模块归属.csv", index=False, encoding="utf-8-sig")

    print(f"基因 {len(genes)} × 样本 {X.shape[1]} | PC1 占 {pc1:.1f}% 总方差（已去掉）")
    print(f"PFN: {len(edges)} 条边（3n-6 = {3*len(genes)-6}），中位 r = {np.median(w):.3f}")
    print(f"切分高度 {CUT_H} -> {len(stats)} 个模块（≥{MIN_SIZE} 基因），grey {int((labels=='grey').sum())} 个")
    print(stats[["module", "n_genes", "mean_r", "density", "p_perm", "FDR", "hub_genes"]]
          .round(3).to_string(index=False))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
