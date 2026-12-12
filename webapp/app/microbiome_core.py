"""微生物组后端算法：SPIEC-EASI(MB) 网络与 LinDA 差异丰度。

为什么要有这个模块
------------------
前端的 Spearman 共现网络与 LEfSe-like 只够「先看一眼」：前者在 n<15 时假阳性高，
后者不是 LDA 效应量。投稿常用的两条路是：

* 网络：SpiecEasi（R）——CLR 变换 + Meinshausen–Bühlmann 邻域选择 + StARS 稳定性选择；
* 差异丰度：LinDA（R）——CLR + 线性模型 + FDR，纠正组成性偏差。

本模块用 numpy 重写这两条算法的**核心步骤**，让内网无 R 的机器也能出可复现的结果；
参数、阈值、随机种子全部显式记录，前端把方法名与参数一并写进图注。
与 R 官方实现的差异在 ``NOTES`` 里写明，投稿时按实际使用的方法描述，不冒充满分实现。

依赖：只用 numpy（平台已有），不引入 statsmodels / scikit-learn。
"""

from __future__ import annotations

import math
import time
from typing import Dict, List, Optional, Sequence, Tuple

try:                       # numpy 是唯一依赖；缺失时整个应用仍要能启动
    import numpy as np
    HAS_NUMPY = True
except ImportError:        # pragma: no cover - 环境问题，不是逻辑分支
    np = None              # type: ignore[assignment]
    HAS_NUMPY = False

METHOD_NETWORK = "SPIEC-EASI-MB（CLR + 坐标下降 L1 邻域选择 + 半样本稳定性筛选）"
METHOD_LINDA = "LinDA（CLR + 线性模型 + BH-FDR）"

NOTES = [
    "CLR 伪计数取 0.5 × 最小非零相对丰度，与 LinDA 论文一致。",
    "网络用邻域选择的 AND 规则（两个方向都被选中才算边），稳定性阈值默认 0.7。",
    "权重是标准化偏回归系数的双向均值（截断到 [-1,1]），不是偏相关矩阵元素。",
    "未做 StARS 的 λ 路径搜索：样本 <30 时网络不稳定，建议与前端 Spearman 结果对照。",
    "与 R 包 SpiecEasi / LinDA 的数值不会逐位相同；方法学描述请按实际参数写。",
]


def _require_numpy() -> None:
    if not HAS_NUMPY:
        raise RuntimeError("后端缺少 numpy：pip install numpy（或改用前端 Spearman 方法）")


# ---------------------------------------------------------------------------
# 输入校验与预处理
# ---------------------------------------------------------------------------
def _as_float_matrix(mat: Sequence[Sequence[float]]) -> np.ndarray:
    a = np.asarray(mat, dtype=float)
    if a.ndim != 2:
        raise ValueError("mat 必须是二维数组（特征 × 样本）")
    if a.shape[0] == 0 or a.shape[1] == 0:
        raise ValueError("mat 为空")
    if not np.isfinite(a).all():
        raise ValueError("mat 含非数值（NaN/Inf），请先清洗")
    if (a < 0).any():
        raise ValueError("mat 含负数：相对丰度或计数才能做 CLR")
    return a


def relative_abundance(counts: np.ndarray) -> np.ndarray:
    """按**样本**（列）归一，返回 特征 × 样本。"""
    tot = counts.sum(axis=0)
    tot[tot <= 0] = 1.0
    return counts / tot


def filter_features(rel: np.ndarray, min_prev: float = 0.1, min_rel: float = 1e-4) -> np.ndarray:
    prev = (rel > 0).mean(axis=1)
    avg = rel.mean(axis=1)
    keep = (prev >= min_prev) & (avg >= min_rel)
    if not keep.any():
        raise ValueError("过滤后没有特征：放宽最低检出比例或平均丰度")
    return keep


def clr(rel: np.ndarray, pseudo: Optional[float] = None) -> np.ndarray:
    """中心对数比变换。pseudo=None 时按 LinDA 取 0.5 × 最小非零值。"""
    pos = rel[rel > 0]
    if pseudo is None:
        pseudo = 0.5 * float(pos.min()) if pos.size else 1e-6
    x = rel + pseudo
    lg = np.log(x)
    return lg - lg.mean(axis=0, keepdims=True)


# ---------------------------------------------------------------------------
# 统计工具
# ---------------------------------------------------------------------------
def _betacf(a: float, b: float, x: float) -> float:
    MAXIT, EPS, FPMIN = 200, 3e-14, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delt = d * c
        h *= delt
        if abs(delt - 1.0) < EPS:
            break
    return h


def _betai(a: float, b: float, x: float) -> float:
    """正则化不完全 beta 函数 I_x(a,b)。"""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    bt = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_two_sided_p(t: float, df: float) -> float:
    if not np.isfinite(t) or df <= 0:
        return float("nan")
    return float(_betai(df / 2.0, 0.5, df / (df + t * t)))


def bh_fdr(p: Sequence[float]) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    n = p.size
    order = np.argsort(np.where(np.isfinite(p), p, 1.0))
    q = np.empty(n)
    prev = 1.0
    for rank in range(n, 0, -1):
        idx = order[rank - 1]
        val = min(prev, p[idx] * n / rank if np.isfinite(p[idx]) else 1.0)
        q[idx] = val
        prev = val
    return np.clip(q, 0, 1)


def phylum_of(taxon: str) -> str:
    if not taxon:
        return "Unassigned"
    parts = [p.strip() for p in str(taxon).replace("|", ";").split(";") if p.strip()]
    for p in parts:
        low = p.lower()
        if low.startswith("p__"):
            return p[3:] or "Unassigned"
    for p in parts:
        low = p.lower()
        if low.startswith(("bacteria", "archaea", "fungi", "viruses", "d__", "k__")):
            continue
        return p
    return "Unassigned"


# ---------------------------------------------------------------------------
# LinDA
# ---------------------------------------------------------------------------
def linda(
    counts: np.ndarray,
    groups: Sequence[str],
    reference: Optional[str] = None,
    min_prev: float = 0.1,
    min_rel: float = 1e-4,
) -> Dict[str, object]:
    """LinDA：CLR + 每个分类单元对分组做线性模型 + BH-FDR。

    返回每个「特征 × 非参照组」一行：log2 倍数变化、标准误、p、q。
    """
    _require_numpy()
    t0 = time.time()
    groups = np.asarray(list(groups), dtype=object)
    if groups.size != counts.shape[1]:
        raise ValueError("groups 长度必须等于样本数")
    levels = list(dict.fromkeys(groups.tolist()))
    if len(levels) < 2:
        raise ValueError("至少需要 2 个分组")
    ref = reference or levels[0]
    if ref not in levels:
        raise ValueError(f"参照组 {ref} 不在分组里：{levels}")

    rel = relative_abundance(counts)
    keep = filter_features(rel, min_prev, min_rel)
    rel_k = rel[keep]
    X = clr(rel_k)                      # 特征 × 样本
    n = X.shape[1]

    # 设计矩阵：截距 + 非参照组哑变量
    others = [g for g in levels if g != ref]
    D = np.ones((n, 1 + len(others)))
    for j, g in enumerate(others):
        D[:, j + 1] = (groups == g).astype(float)
    rank = int(np.linalg.matrix_rank(D))
    df = n - rank
    if df < 1:
        raise ValueError("样本数不足以拟合（每组至少 2 个样本）")

    Y = X.T                              # 样本 × 特征
    coef, *_ = np.linalg.lstsq(D, Y, rcond=None)
    resid = Y - D @ coef
    sigma2 = (resid ** 2).sum(axis=0) / df
    xtx_inv = np.linalg.pinv(D.T @ D)

    rows: List[Dict[str, object]] = []
    for j, g in enumerate(others):
        b = coef[j + 1]
        se = np.sqrt(np.maximum(sigma2 * xtx_inv[j + 1, j + 1], 1e-30))
        t = b / se
        p = np.array([t_two_sided_p(float(tv), df) for tv in t])
        q = bh_fdr(p)
        for k in range(X.shape[0]):
            rows.append({
                "feature": int(np.flatnonzero(keep)[k]),
                "group": g,
                "log2fc": float(b[k] / math.log(2.0)),
                "se": float(se[k]),
                "p": float(p[k]),
                "q": float(q[k]),
            })
    return {
        "rows": rows,
        "levels": levels,
        "reference": ref,
        "n_features_tested": int(keep.sum()),
        "n_samples": int(n),
        "df": int(df),
        "elapsed": round(time.time() - t0, 3),
        "method": METHOD_LINDA,
    }


# ---------------------------------------------------------------------------
# SPIEC-EASI（MB + StARS）
# ---------------------------------------------------------------------------
def _soft(x: float, lam: float) -> float:
    if x > lam:
        return x - lam
    if x < -lam:
        return x + lam
    return 0.0


def _lasso_cd(X: np.ndarray, y: np.ndarray, lam: float, iters: int = 60, tol: float = 1e-5) -> np.ndarray:
    """坐标下降解 L1 回归（不惩罚截距）。X: n×p，y: n。"""
    n, p = X.shape
    beta = np.zeros(p)
    r = y - y.mean()
    for _ in range(iters):
        max_delta = 0.0
        for j in range(p):
            xj = X[:, j]
            denom = float(xj @ xj) / n
            if denom <= 1e-12:
                continue
            rho = float(xj @ r) / n + beta[j] * denom
            new = _soft(rho, lam) / denom
            if new != beta[j]:
                delta = new - beta[j]
                r -= xj * delta
                max_delta = max(max_delta, abs(delta))
                beta[j] = new
        if max_delta < tol:
            break
    return beta


def spieceasi_mb(
    counts: np.ndarray,
    taxa: Optional[Sequence[str]] = None,
    top_n: int = 30,
    subsamples: int = 10,
    threshold: float = 0.7,
    lambda_scale: float = 0.25,
    seed: int = 2026,
    min_prev: float = 0.1,
) -> Dict[str, object]:
    """MB 邻域选择 + StARS 稳定性选择，返回无向网络的边。

    步骤：CLR → 取丰度 Top N 特征 → 每个特征对其余特征做 L1 回归
    → 在 subsamples 次半样本重抽中统计选择频率 → 双向都 ≥ threshold 才算边
    → 权重为两个方向的标准化系数均值。
    """
    _require_numpy()
    t0 = time.time()
    rel = relative_abundance(counts)
    keep = filter_features(rel, min_prev, 0.0)
    rel_k = rel[keep]
    ids = np.flatnonzero(keep)
    order = np.argsort(rel_k.mean(axis=1))[::-1][: max(3, min(top_n, rel_k.shape[0]))]
    sel = ids[order]
    Xf = clr(rel[sel])                   # 特征 × 样本
    X = Xf.T                             # 样本 × 特征
    X = (X - X.mean(axis=0)) / (X.std(axis=0, ddof=0) + 1e-12)
    n, p = X.shape
    if n < 5:
        raise ValueError("样本数太少（<5），无法估计网络")
    if p < 3:
        raise ValueError("可用特征不足 3 个")

    # 惩罚强度：固定 λ = lambda_scale × λmax(节点)，再做半样本稳定性筛选。
    # 没做 StARS 的 λ 路径搜索（那需要 n≥50 才稳定，且耗时数十秒），
    # 因此方法名写成「MB + 稳定性筛选」，不冒充完整 SpiecEasi。
    lam_max = []
    for j in range(p):
        cols = [k for k in range(p) if k != j]
        Xc = X[:, cols] - X[:, cols].mean(axis=0, keepdims=True)
        yc = X[:, j] - X[:, j].mean()
        lam_max.append(max(float(np.abs(Xc.T @ yc).max() / n), 1e-8))

    rng = np.random.default_rng(seed)
    half = max(3, n // 2)
    freq = np.zeros((p, p))
    graphs = []
    for _ in range(max(2, subsamples)):
        idx = rng.choice(n, size=half, replace=False)
        Xs = X[idx]
        # 半样本重新中心化：全局已标准化，但子样本均值不为 0，
        # 不中心化会让截距吃掉信号，选边变稀。
        Xs = Xs - Xs.mean(axis=0, keepdims=True)
        g = np.zeros((p, p), dtype=bool)
        for j in range(p):
            cols = [k for k in range(p) if k != j]
            beta = _lasso_cd(Xs[:, cols], Xs[:, j], max(lam_max[j] * lambda_scale, 1e-8))
            for pos, k in enumerate(cols):
                if beta[pos] != 0.0:
                    freq[j, k] += 1
                    g[j, k] = True
        graphs.append(g & g.T)
    freq /= max(1, subsamples)
    adj = (freq >= threshold) & (freq.T >= threshold)
    np.fill_diagonal(adj, False)
    stab = []
    for a in range(len(graphs)):
        for b in range(a + 1, len(graphs)):
            inter = float((graphs[a] & graphs[b]).sum())
            uni = float((graphs[a] | graphs[b]).sum())
            stab.append(inter / uni if uni else 1.0)
    stability = float(np.mean(stab)) if stab else 1.0

    # 权重：在选定邻居上重拟合双向 OLS，取标准化系数均值
    weight = np.zeros((p, p))
    for j in range(p):
        nb = np.flatnonzero(adj[j])
        if nb.size == 0:
            continue
        A = np.column_stack([np.ones(n), X[:, nb]])
        coef, *_ = np.linalg.lstsq(A, X[:, j], rcond=None)
        for pos, k in enumerate(nb):
            weight[j, k] = coef[pos + 1]
    W = (weight + weight.T) / 2.0
    W = np.clip(W, -1.0, 1.0)

    edges = []
    for i in range(p):
        for j in range(i + 1, p):
            if not adj[i, j]:
                continue
            edges.append({
                "a": int(i),
                "b": int(j),
                "weight": round(float(W[i, j]), 4),
                "stability": round(float(min(freq[i, j], freq[j, i])), 3),
                "sign": "positive" if W[i, j] >= 0 else "negative",
            })
    edges.sort(key=lambda e: -abs(e["weight"]))

    notes = list(NOTES)
    if stability < 0.5:
        notes.append(
            f"半样本一致性仅 {stability:.2f}（<0.5）：样本量偏小或信号弱，边列表只能作为探索，"
            "投稿前建议把样本补到 50 例以上，或用 R 版 SpiecEasi 复核。"
        )
    if len(edges) > 3 * p:
        notes.append(f"边数 {len(edges)} 超过节点数的 3 倍，网络偏稠密：提高阈值或降低 lambda_scale 再试。")

    nodes = []
    for i in range(p):
        f = int(sel[i])
        nodes.append({
            "id": (taxa[f] if taxa and f < len(taxa) and taxa[f] else f"OTU{f + 1}"),
            "index": int(f),
            "phylum": phylum_of(taxa[f]) if taxa and f < len(taxa) else "Unassigned",
            "mean_rel": round(float(rel[f].mean()), 8),
            "degree": int(adj[i].sum()),
        })

    return {
        "nodes": nodes,
        "edges": edges,
        "params": {
            "topN": int(p), "subsamples": int(subsamples), "threshold": float(threshold),
            "lambda_scale": float(lambda_scale), "seed": int(seed), "minPrev": float(min_prev),
        },
        "stability": round(float(stability), 3),
        "notes": notes,
        "n_samples": int(n),
        "elapsed": round(time.time() - t0, 3),
        "method": METHOD_NETWORK,
    }


# ---------------------------------------------------------------------------
# 便捷入口：直接吃前端的表结构
# ---------------------------------------------------------------------------
def from_payload(payload: dict) -> Tuple[np.ndarray, List[str], Dict[str, str], List[str]]:
    """把前端 {samples, ids, mat, taxa, groups} 转成 (counts, ids, groups, taxa)。"""
    samples = list(payload.get("samples") or [])
    ids = list(payload.get("ids") or [])
    mat = payload.get("mat") or []
    taxa = list(payload.get("taxa") or [])
    groups = payload.get("groups") or {}
    if not samples or not ids:
        raise ValueError("缺少 samples 或 ids")
    _require_numpy()
    counts = _as_float_matrix(mat)
    if counts.shape[0] != len(ids) or counts.shape[1] != len(samples):
        raise ValueError(f"矩阵形状 {counts.shape} 与 ids({len(ids)})×samples({len(samples)}) 不一致")
    if len(taxa) < len(ids):
        taxa = taxa + [""] * (len(ids) - len(taxa))
    g = {s: groups.get(s, "NA") for s in samples}
    return counts, ids, g, taxa
