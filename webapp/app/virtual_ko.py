"""虚拟敲除：在基因调控网络上做「删点—重构—比较」，找受扰动的下游基因。

参考 scTenifoldKnk 的思路（建网 → 敲除 → 比较网络位移 → 检验），但**没有做张量分解**：
本机是单细胞小样本，张量分解跑不动也没必要，这里用**偏相关网络**代替 PC 回归建网。

做法（每一步都能复核）：
1. 读内置 10x 样本 → QC → CP10K+log1p → 取方差前 N 个高变基因 → 抽样若干细胞；
2. 用 Ledoit-Wolf 收缩协方差求逆，得到偏相关网络 A（基因 × 基因）；
3. 敲除基因 g：把 A 中 g 的行列置零后重新求逆，得到 A_ko；
4. 每个基因的位移 distance = ‖A_ko[i] − A[i]‖₂ / ‖A[i]‖₂；
5. 对 distance 做标准化得 Z，双侧 p，FC = distance / 中位数，BH 校正得 p-adj；
6. 出六张图与两张表。

边界写在页面上：这是**网络层面的代理模拟**，不是 CRISPR 实验预测；偏相关网络对样本量敏感，
细胞数太少时网络本身不稳，结论只能当方向参考。
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import norm

from kunai_std.core.fonts import font_stack

from . import scrna

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "var" / "output" / "virtual_ko"

MAX_GENES = 500
MAX_CELLS = 2000
DEFAULT_GENES = 300
DEFAULT_CELLS = 500

LABEL_FONTS = font_stack("zh")


class VKFailed(RuntimeError):
    pass


def dataset_options() -> list[dict]:
    try:
        return scrna.datasets().get("items", [])
    except Exception:  # noqa: BLE001
        return []


def _matrix(sample: str, n_genes: int, n_cells: int,
            force_gene: str = "") -> tuple[np.ndarray, list[str], str]:
    d = scrna.load("builtin:单细胞流程", [sample], n_cells)
    x, genes, _ = scrna._qc(d["x"], d["genes"], 100, 3)
    xn = scrna._normalize(x)
    hv = list(scrna._hvg(xn, n_genes))
    # 用户点名的基因如果不在高变基因里，也要放进来——否则「换个基因」这种提示等于没说
    if force_gene and force_gene in genes and genes.index(force_gene) not in hv:
        hv = hv[:max(1, len(hv) - 1)] + [genes.index(force_gene)]
    sub = xn[:, hv].toarray()
    names = [genes[i] for i in hv]
    # 有些基因在抽样后近乎常数，方差为 0 会让协方差奇异
    keep = sub.std(0) > 1e-8
    return sub[:, keep], [n for n, k in zip(names, keep) if k], d["title"]


def _network(mat: np.ndarray) -> np.ndarray:
    """偏相关网络：对收缩协方差求逆，非对角元即条件依赖强度。"""
    from sklearn.covariance import LedoitWolf
    lw = LedoitWolf().fit(mat)
    prec = np.linalg.pinv(lw.covariance_)
    d = np.sqrt(np.diag(prec))
    d[d == 0] = 1.0
    a = -prec / np.outer(d, d)
    np.fill_diagonal(a, 0.0)
    return a


def _knockout_network(mat: np.ndarray, idx: int) -> np.ndarray:
    """敲除：把该基因从协方差里剔除（等价于网络上删点）后重建。"""
    keep = np.arange(mat.shape[1]) != idx
    return _network(mat[:, keep])


def run(sample: str, gene: str, n_genes: int = DEFAULT_GENES,
        n_cells: int = DEFAULT_CELLS) -> dict:
    gene = (gene or "").strip().upper()
    if not re.match(r"^[A-Z0-9\-\.]{2,20}$", gene):
        raise ValueError("待敲除基因只接受字母数字符号，例如 TP53")
    n_genes = max(80, min(int(n_genes), MAX_GENES))
    n_cells = max(100, min(int(n_cells), MAX_CELLS))

    t0 = time.time()
    mat, genes, title = _matrix(sample, n_genes, n_cells, gene)
    if gene not in genes:
        hint = "、".join(genes[:8])
        raise ValueError(f"{gene} 在该样本 QC 后的矩阵里没有表达（或表达细胞数 <3）。"
                         f"可换这些基因试试：{hint}")
    gi = genes.index(gene)

    a_wt = _network(mat)
    a_ko = _knockout_network(mat, gi)

    # 敲除后少了这一列，按基因名对齐再比
    keep_idx = [i for i in range(len(genes)) if i != gi]
    diff = a_ko - a_wt[keep_idx][:, keep_idx]
    base = np.linalg.norm(a_wt[keep_idx][:, keep_idx], axis=1)
    base[base == 0] = 1e-9
    dist = np.linalg.norm(diff, axis=1) / base

    names = [genes[i] for i in keep_idx]
    mean_expr = mat[:, keep_idx].mean(0)
    ps, n_path = _pathway_scores(names, gene)
    stats = _stats(names, dist, mean_expr, ps)
    job = time.strftime("%Y%m%d-%H%M%S")
    figs = _figures(job, gene, stats, mean_expr, a_ko, names)

    return {
        "job": job, "gene": gene, "sample": sample, "title": title,
        "n_genes": len(names) + 1, "n_cells": int(mat.shape[0]),
        "rows": stats[:200],
        "mean_expression": [{"gene": n, "mean": round(float(m), 4)}
                            for n, m in sorted(zip(names, mean_expr), key=lambda x: -x[1])[:20]],
        "n_sig": int(sum(1 for r in stats if r["padj"] < 0.05)),
        "n_pathways": n_path,
        "has_pathway": bool(ps),
        "figures": figs,
        "seconds": round(time.time() - t0, 1),
        "note": ("偏相关网络 + 删点重构的代理模拟（scTenifoldKnk 思路，未做张量分解）。"
                 "distance 是网络位移的相对量，Z 由位移标准化得到，p 为双侧正态近似，"
                 "p-adj 为 BH。它衡量「网络结构因该基因被移除而重排多少」，"
                 "不等于实验敲除后的表达变化幅度。"
                 + (f" 另附 pathway_score：与该基因同处 {n_path} 条 KEGG 通路的下游打分，"
                    "权重 1/通路大小，越小的通路权重越高。" if ps else
                    " 通路打分不可用：KEGG 注释库未初始化或该基因不在任何通路里。")),
    }


def _pathway_scores(genes: list[str], ko: str) -> tuple[dict[str, float], int]:
    """通路层面的下游打分：与敲除基因同处一条 KEGG 通路的基因，按通路特异性加权。

    权重取 1/|pathway|——同处一条 200 个基因的大通路，说明不了什么；同处一条 15 个基因的
    小通路，关系才紧。这是「基于通路的下游打分」最朴素的版本，不涉及拓扑与动力学。
    """
    try:
        from . import enrich
        lib = enrich.load_library()
        sets = lib["kegg"]["sets"]
    except Exception:  # noqa: BLE001 - 注释库没初始化就退化为无通路分
        return {}, 0
    ko_upper = ko.upper()
    hits = [(name, members) for name, members in sets.items()
            if ko_upper in {g.upper() for g in members}]
    if not hits:
        return {}, 0
    score: dict[str, float] = {}
    for _, members in hits:
        w = 1.0 / max(len(members), 1)
        for g in members:
            score[g.upper()] = score.get(g.upper(), 0.0) + w
    return score, len(hits)


def _stats(names: list[str], dist: np.ndarray, mean_expr: np.ndarray,
           path_score: dict[str, float] | None = None) -> list[dict]:
    med = float(np.median(dist)) or 1e-9
    z = (dist - dist.mean()) / (dist.std() or 1e-9)
    # 单侧：只有「位移异常大」才是被扰动，双侧检验会把位移特别小（几乎没受影响）的基因
    # 也判成显著，气泡图会裂成 V 形（第一版就是这样）。
    p = norm.sf(z)
    # BH
    order = np.argsort(p)
    m = len(p)
    padj = np.empty(m)
    prev = 1.0
    for rank, idx in enumerate(order[::-1], start=1):
        val = p[idx] * m / rank
        prev = min(prev, val)
        padj[idx] = min(prev, 1.0)
    ps = path_score or {}
    rows = [{
        "gene": names[i], "distance": round(float(dist[i]), 6),
        "z": round(float(z[i]), 3), "fc": round(float(dist[i] / med), 3),
        "p": float(p[i]), "padj": float(padj[i]),
        "mean_expression": round(float(mean_expr[i]), 4),
        "pathway_score": round(float(ps.get(names[i].upper(), 0.0)), 5) if ps else None,
    } for i in range(m)]
    rows.sort(key=lambda r: (-r["distance"], r["gene"]))
    return rows   # p / padj 保持数值型，前端再格式化；提前转字符串会让下游比较炸掉


def _figures(job: str, gene: str, rows: list[dict], mean_expr: np.ndarray,
             a_ko: np.ndarray, names: list[str]) -> dict:
    out = OUT / job
    out.mkdir(parents=True, exist_ok=True)
    dist = np.array([float(r["distance"]) for r in rows])
    pv = np.array([float(r["p"]) for r in rows])
    fc = np.array([float(r["fc"]) for r in rows])
    y = -np.log10(np.maximum(pv, 1e-300))
    me = np.array([float(r["mean_expression"]) for r in rows])
    figs = {}

    # 图 1 气泡：distance × -log10 p，点大小 = 平均表达，颜色 = FC
    fig, ax = plt.subplots(figsize=(6.4, 4.4), dpi=200)
    sc = ax.scatter(dist, y, s=12 + 60 * (me / (me.max() or 1)), c=fc,
                    cmap="coolwarm", edgecolors="#66788a", linewidths=.35)
    ax.set_xlabel("network distance", fontsize=9)
    ax.set_ylabel("-log10(p-value)", fontsize=9)
    ax.axvline(float(np.median(dist)), color="#94a3b8", ls="--", lw=.8)
    ax.grid(alpha=.2)
    cb = fig.colorbar(sc, ax=ax, fraction=.03, pad=.02)
    cb.set_label("FC（位移倍数）", fontsize=8, fontfamily=LABEL_FONTS)
    cb.ax.tick_params(labelsize=7)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    ax.set_title(f"{gene} 敲除后的显著扰动基因", fontsize=9.5, fontfamily=LABEL_FONTS)
    fig.tight_layout()
    fig.savefig(out / "bubble.png", facecolor="white", dpi=300)
    plt.close(fig)
    figs["bubble"] = f"/api/tools/virtual-ko/fig/{job}/bubble.png"

    # 图 2 调控网络：敲除基因连到位移最大的 6 个基因
    top = [r for r in rows[:6]]
    fig, ax = plt.subplots(figsize=(4.8, 4.2), dpi=200)
    ang = np.linspace(0, 2 * np.pi, len(top), endpoint=False)
    xs, ys = 1.0 * np.cos(ang), 1.0 * np.sin(ang)
    for (x0, y0), r in zip(zip(xs, ys), top):
        ax.plot([0, x0], [0, y0], color="#7BA7F5", lw=1.2, alpha=.8)
        ax.text(x0 * 1.22, y0 * 1.22, r["gene"], fontsize=8, ha="center", va="center",
                fontfamily=LABEL_FONTS)
        ax.scatter([x0], [y0], s=90, c="#F2994A", zorder=3, edgecolors="white")
    ax.scatter([0], [0], s=620, c="#2F80ED", zorder=1, edgecolors="white")
    ax.text(0, 0, gene, fontsize=8.5, color="white", ha="center", va="center",
            fontfamily=LABEL_FONTS, weight="bold")
    ax.set_xlim(-1.6, 1.6)
    ax.set_ylim(-1.6, 1.6)
    ax.set_aspect("equal")
    ax.set_axis_off()
    fig.tight_layout(pad=0.2)
    fig.savefig(out / "net.png", facecolor="white", dpi=300)
    plt.close(fig)
    figs["net"] = f"/api/tools/virtual-ko/fig/{job}/net.png"

    # 图 3 前 20 位移柱状
    top20 = rows[:20][::-1]
    fig, ax = plt.subplots(figsize=(6.0, 4.6), dpi=200)
    vals = [float(r["distance"]) for r in top20]
    ax.barh([r["gene"] for r in top20], vals,
            color=["#EB5757" if r["padj"] != "1" and float(r["padj"]) < 0.05 else "#F2C94C"
                   for r in top20])
    ax.set_xlabel("network distance", fontsize=9)
    ax.tick_params(labelsize=7.5)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    ax.set_title("前 20 个位移最大的基因", fontsize=9.5, fontfamily=LABEL_FONTS)
    fig.tight_layout()
    fig.savefig(out / "top20.png", facecolor="white", dpi=300)
    plt.close(fig)
    figs["top20"] = f"/api/tools/virtual-ko/fig/{job}/top20.png"

    # 图 4 位移 vs 平均表达
    fig, ax = plt.subplots(figsize=(5.6, 4.2), dpi=200)
    ax.scatter(np.log1p(me), dist, s=10, c="#94a3b8", alpha=.6, linewidths=0)
    if me.max() > 0:
        co = np.polyfit(np.log1p(me), dist, 2)
        xr = np.linspace(np.log1p(me).min(), np.log1p(me).max(), 80)
        ax.plot(xr, np.polyval(co, xr), color="#2F80ED", lw=1.4)
    ax.set_xlabel("log(mean expression + 1)", fontsize=9)
    ax.set_ylabel("network distance", fontsize=9)
    ax.grid(alpha=.2)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "expr.png", facecolor="white", dpi=300)
    plt.close(fig)
    figs["expr"] = f"/api/tools/virtual-ko/fig/{job}/expr.png"

    # 图 5 Z vs -log10(p)
    zs = np.array([float(r["z"]) for r in rows])
    fig, ax = plt.subplots(figsize=(5.2, 4.2), dpi=200)
    ax.scatter(zs, y, s=10, c="#7BA7F5", alpha=.7, linewidths=0)
    ax.axvline(1.96, color="#C0392B", ls="--", lw=.9)
    ax.axvline(-1.96, color="#C0392B", ls="--", lw=.9)
    ax.set_xlabel("Z-score", fontsize=9)
    ax.set_ylabel("-log10(p-value)", fontsize=9)
    ax.grid(alpha=.2)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "zvp.png", facecolor="white", dpi=300)
    plt.close(fig)
    figs["zvp"] = f"/api/tools/virtual-ko/fig/{job}/zvp.png"

    # 图 6 火山图：log2(FC) × -log10(p)
    fig, ax = plt.subplots(figsize=(5.8, 4.4), dpi=200)
    sig = np.array([float(r["padj"]) < 0.05 for r in rows])
    ax.scatter(np.log2(np.maximum(fc, 1e-6)), y, s=11,
               c=np.where(sig, "#EB5757", "#c2c9d4"), alpha=.85, linewidths=0)
    ax.axhline(-np.log10(0.05), color="#94a3b8", ls="--", lw=.8)
    ax.set_xlabel("log2(FC)", fontsize=9)
    ax.set_ylabel("-log10(p-value)", fontsize=9)
    ax.grid(alpha=.2)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "volcano.png", facecolor="white", dpi=300)
    plt.close(fig)
    figs["volcano"] = f"/api/tools/virtual-ko/fig/{job}/volcano.png"
    return figs


def figure(job: str, name: str) -> Path:
    fp = OUT / (job or "").replace("..", "").replace("/", "") / (name or "").replace("..", "")
    if not fp.exists() or fp.suffix.lower() != ".png":
        raise FileNotFoundError(name)
    return fp


def manifest() -> dict:
    return {
        "max_genes": MAX_GENES, "max_cells": MAX_CELLS,
        "default_genes": DEFAULT_GENES, "default_cells": DEFAULT_CELLS,
        "datasets": dataset_options(),
        "method": "偏相关网络（Ledoit-Wolf 收缩协方差求逆）+ 删点重构 + 网络位移检验",
        "unavailable": "scTenifoldKnk 的张量分解与 PC 回归建网未实现；CRISPR 扰动实验数据本机没有",
    }
