"""多组学智能融合：把《智驭医学未来》第 13 章（表示学习 / SNF / NMF）与
第 29—32 章（早/中/晚融合、缺失组学稳健性）里的方法，做成能直接跑的本地工具。

两条主线
--------
整合分型（无监督）：SNF 相似性网络融合 → 谱聚类；同一份数据再用共享 H 的 NMF 分一次，
                    两个划分用 ARI 对比，互相印证。
融合预测（有监督）：早期（拼接）/ 中期（各组学先降维） / 晚期（各自预测再平均）
                    三条路线做同一套分层交叉验证，比 AUC；再逐个抠掉一种组学，看掉多少。

刻意不引 sklearn / torch：
1) 平台要能离线跑，torch 不是每台机器都有；
2) 这里用到的都是几十行能写清的数值方法（谱聚类、k-means、L2-logistic、AUC），
   自己写反而能把随机种子、初值、收敛判据都钉死，复现性更硬。
"""
from __future__ import annotations

import csv
import io
import math
import re

import numpy as np

MAX_SAMPLES = 800
MAX_FEATURES = 8000
EPS = 1e-9


# ---------------------------------------------------------------- 基础数值

def _zscore(X: np.ndarray) -> np.ndarray:
    """按列标准化；方差为 0 的列直接丢掉（否则距离矩阵全是 nan）。"""
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    keep = sd > 1e-8
    if not keep.any():
        raise ValueError("所有特征都是常数，没法算距离")
    return (X[:, keep] - mu[keep]) / sd[keep]


def _pairwise(X: np.ndarray) -> np.ndarray:
    """欧氏距离方阵（n ≤ 800，直接广播，比 scipy 少一个依赖）。"""
    sq = (X * X).sum(axis=1)
    d2 = sq[:, None] + sq[None, :] - 2.0 * X @ X.T
    np.maximum(d2, 0, out=d2)
    return np.sqrt(d2)


def _scaled_affinity(X: np.ndarray, mu: float = 0.5) -> np.ndarray:
    """SNF 的 scaled exponential similarity，但距离先按中位数归一。

    w_ij = exp(-d_ij² / (mu · ε_ij))，ε_ij = (mean d_i + mean d_j + d_ij) / 3

    为什么要先除中位距离：组学数据标准化后，几百维的欧氏距离动辄三四十，
    直接代入公式指数会是 -60 量级，所有权重都掉到 1e-18 以下，
    行归一之后每一行都变成「最近邻的 one-hot」，融合图退化成互不相连的团，
    谱聚类的特征向量全塌在同一点上（表现为所有样本坐标相同、分型结果随机）。
    除以中位距离后指数回到 O(1)，核的软硬程度才和「局部尺度自适应」的原意一致。
    """
    D = _pairwise(X)
    off = D[~np.eye(D.shape[0], dtype=bool)]
    scale = float(np.median(off)) if off.size else 1.0
    Dn = D / max(scale, EPS)
    m = Dn.mean(axis=1)
    eps = (m[:, None] + m[None, :] + Dn) / 3.0
    W = np.exp(-(Dn * Dn) / (mu * np.maximum(eps, EPS)))
    np.fill_diagonal(W, 1.0)
    return W


def _knn_kernel(W: np.ndarray, K: int) -> np.ndarray:
    """只保留每个点的 K 个近邻（SNF 里的稀疏核 S），保证对称。"""
    n = W.shape[0]
    K = max(1, min(int(K), n - 1))
    S = np.zeros_like(W)
    idx = np.argsort(-W, axis=1)[:, :K]
    rows = np.repeat(np.arange(n), K)
    S[rows, idx.ravel()] = W[rows, idx.ravel()]
    S = np.maximum(S, S.T)
    np.fill_diagonal(S, 1.0)
    return S


def _row_norm(P: np.ndarray) -> np.ndarray:
    """按行归一。

    这里必须用「> 0」而不是「> EPS」做判据：相似度指数衰减后行和可能是 1e-40，
    但它仍然是一个合法的权重分布；按 EPS 判空会把整行抹成 0，
    该样本就在融合图里变成孤立点 —— 谱聚类随后就会把它单独切成一个 cluster。
    """
    s = P.sum(axis=1, keepdims=True)
    s[~(s > 0)] = 1.0
    return P / s


def snf(matrices: list[np.ndarray], K: int = 20, mu: float = 0.5,
        t: int = 20) -> dict:
    """相似性网络融合。返回融合矩阵与中间核，便于解释「谁贡献了什么」。"""
    aff = [_scaled_affinity(X, mu) for X in matrices]
    kernels = [_row_norm(_knn_kernel(W, K)) for W in aff]
    full = [_row_norm(W) for W in aff]
    m = len(matrices)
    P = [x.copy() for x in full]
    for _ in range(int(t)):
        newP = []
        for v in range(m):
            others = sum(P[u] for u in range(m) if u != v) / max(1, m - 1)
            Pv = kernels[v] @ others @ kernels[v].T
            newP.append(_row_norm(Pv))
        P = newP
    fused = sum(P) / m
    return {"fused": (fused + fused.T) / 2.0, "kernels": kernels, "affinity": aff}


# ---------------------------------------------------------------- 聚类

def _kmeans_once(X: np.ndarray, k: int, seed: int, iters: int = 200):
    """k-means++ 初始化 + Lloyd 迭代，返回（标签, 惯性）。"""
    rng = np.random.default_rng(seed)
    n = X.shape[0]
    k = max(1, min(k, n))
    centers = [X[rng.integers(n)]]
    for _ in range(1, k):
        C0 = np.array(centers)
        d2 = ((X[:, None, :] - C0[None, :, :]) ** 2).sum(axis=2).min(axis=1)
        prob = d2 / (d2.sum() + EPS)
        centers.append(X[rng.choice(n, p=prob)])
    C = np.array(centers, dtype=float)
    labels = np.full(n, -1)
    for _ in range(iters):
        d2 = ((X[:, None, :] - C[None, :, :]) ** 2).sum(axis=2)
        new = d2.argmin(axis=1)
        if np.array_equal(new, labels):
            break
        labels = new
        for j in range(k):
            m = labels == j
            if m.any():
                C[j] = X[m].mean(axis=0)
    inertia = float(((X - C[labels]) ** 2).sum())
    return labels, inertia


def _kmeans(X: np.ndarray, k: int, seed: int = 42, iters: int = 200,
            n_init: int = 8) -> np.ndarray:
    """多次重启取惯性最小的那一组。

    单次 k-means++ 在谱嵌入上偶尔会收敛到「一个大簇 + 一个孤立点」的局部最优，
    症状分型这种要出结论的场景不能接受这种解，所以默认跑 8 次。
    """
    best, best_i = None, None
    for r in range(max(1, n_init)):
        lab, ini = _kmeans_once(X, k, seed + r * 97, iters)
        if best_i is None or ini < best_i:
            best, best_i = lab, ini
    return best


def spectral_embed(P: np.ndarray, k: int) -> np.ndarray:
    """归一化拉普拉斯的前 k 个特征向量（Ng-Jordan-Weiss），行归一后返回。"""
    d = P.sum(axis=1)
    d[d < EPS] = EPS
    Dm = 1.0 / np.sqrt(d)
    L = np.eye(P.shape[0]) - (P * Dm[:, None]) * Dm[None, :]
    vals, vecs = np.linalg.eigh((L + L.T) / 2.0)
    U = vecs[:, np.argsort(vals)[:k]]
    norm = np.linalg.norm(U, axis=1, keepdims=True)
    norm[norm < EPS] = 1.0
    return U / norm


def spectral_cluster(P: np.ndarray, k: int, seed: int = 42) -> np.ndarray:
    """在融合相似度上做归一化谱聚类（Ng-Jordan-Weiss）。"""
    return _kmeans(spectral_embed(P, k), k, seed)


def _silhouette_embed(E: np.ndarray, labels: np.ndarray) -> float:
    """在谱嵌入空间里算轮廓系数。

    不能直接对归一化相似度算（1-P 会全部挤在 1 附近，a≈b，结果恒为 0）——
    谱聚类的质量本来就应该在「嵌入坐标」上评估，这也是 sklearn 的做法。
    """
    D = _pairwise(E)
    uniq = np.unique(labels)
    if len(uniq) < 2:
        return 0.0
    s = np.zeros(len(labels))
    for i in range(len(labels)):
        same = labels == labels[i]
        same[i] = False
        if not same.any():
            continue
        a = D[i, same].mean()
        b = min(D[i, labels == u].mean() for u in uniq if u != labels[i])
        s[i] = (b - a) / max(a, b, EPS)
    return float(s.mean())


def _ari(a: np.ndarray, b: np.ndarray) -> float:
    """调整兰德指数：两个划分的一致程度，0 = 随机，1 = 完全相同。"""
    ua, ub = np.unique(a), np.unique(b)
    table = np.zeros((len(ua), len(ub)))
    for i, x in enumerate(ua):
        for j, y in enumerate(ub):
            table[i, j] = np.sum((a == x) & (b == y))
    comb = lambda x: x * (x - 1) / 2.0  # noqa: E731
    sum_comb = sum(comb(v) for v in table.ravel())
    sa = sum(comb(v) for v in table.sum(axis=1))
    sb = sum(comb(v) for v in table.sum(axis=0))
    n = len(a)
    total = comb(n)
    expected = sa * sb / total if total > 0 else 0.0
    maxi = (sa + sb) / 2.0
    return float((sum_comb - expected) / (maxi - expected)) if abs(maxi - expected) > EPS else 1.0


def nmf_shared(matrices: list[np.ndarray], rank: int = 3, iters: int = 300) -> np.ndarray:
    """多组学 NMF：X_v ≈ H · W_v，H（样本 × 因子）在所有组学间共享。

    H 就是「跨组学的样本因子」：在 H 上聚类等价于「先做联合降维再分型」。
    乘法更新，非负约束来自把各矩阵平移到非负区间（不强求原始尺度一致）。
    """
    mats = [X - X.min(axis=0, keepdims=True) + 1e-6 for X in matrices]
    n = mats[0].shape[0]
    rng = np.random.default_rng(42)
    H = rng.random((n, rank)) + 0.1
    Ws = [rng.random((rank, X.shape[1])) + 0.1 for X in mats]
    for _ in range(int(iters)):
        num = sum(X @ W.T for X, W in zip(mats, Ws))
        den = H @ sum(W @ W.T for W in Ws) + EPS
        H *= num / den
        for i, X in enumerate(mats):
            numW = H.T @ X
            denW = (H.T @ H) @ Ws[i] + EPS
            Ws[i] *= numW / denW
    return H


# ---------------------------------------------------------------- 预测

def _logistic(X: np.ndarray, y: np.ndarray, lam: float = 1.0, iters: int = 400) -> np.ndarray:
    """L2 正则 logistic 回归（梯度下降，步长按 Lipschitz 上界取）。

    为什么不用 IRLS/牛顿：早期融合把三套组学拼起来是近千维，
    每步解一个 p×p 方程（p≈1000）40 步 × 5 折 × 3 条路线就是几分钟；
    而 AUC 只关心排序，梯度下降 400 步足够收敛到同一排序。
    """
    n, p = X.shape
    A = np.hstack([np.ones((n, 1)), X])
    w = np.zeros(A.shape[1])
    reg = np.full(A.shape[1], lam)
    reg[0] = 0.0
    # 步长：f 的梯度 Lipschitz 常数 ≈ 0.25·λmax(AᵀA)/n + λ
    lip = 0.25 * float(np.linalg.norm(A, 2) ** 2) / n + lam + EPS
    lr = 1.0 / lip
    for _ in range(int(iters)):
        pr = 1.0 / (1.0 + np.exp(-np.clip(A @ w, -30, 30)))
        grad = A.T @ (pr - y) / n + reg * w
        w -= lr * grad
    return w


def _auc(y: np.ndarray, score: np.ndarray) -> float:
    """AUC = 正样本得分高于负样本的概率（用秩和算，处理并列）。"""
    order = np.argsort(score)
    ranks = np.empty(len(score), dtype=float)
    ranks[order] = np.arange(1, len(score) + 1, dtype=float)
    # 并列取平均秩
    s_sorted = score[order]
    i = 0
    while i < len(s_sorted):
        j = i
        while j + 1 < len(s_sorted) and abs(s_sorted[j + 1] - s_sorted[i]) < 1e-12:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + 1 + j + 1) / 2.0
        i = j + 1
    pos = y == 1
    n1, n0 = int(pos.sum()), int((~pos).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    return float((ranks[pos].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def _folds(y: np.ndarray, k: int, seed: int = 42) -> list[np.ndarray]:
    """分层 K 折：正负样本各自打散后轮转分配，避免某折没有阳性。"""
    rng = np.random.default_rng(seed)
    idx = np.arange(len(y))
    fold = np.zeros(len(y), dtype=int)
    for cls in (0, 1):
        sub = idx[y == cls]
        rng.shuffle(sub)
        fold[sub] = np.arange(len(sub)) % k
    return [np.where(fold == i)[0] for i in range(k)]


def _pca_fit(X: np.ndarray, n_comp: int) -> tuple[np.ndarray, np.ndarray]:
    """在训练折上拟合 PCA，返回（中心, 主成分）。

    注意：测试折只能用训练折的中心与主成分，直接在测试折上单独做 PCA
    等于把测试集的分布信息偷进来，AUC 会虚高。
    """
    mu = X.mean(axis=0)
    U, S, Vt = np.linalg.svd(X - mu, full_matrices=False)
    k = max(1, min(n_comp, Vt.shape[0]))
    return mu, Vt[:k].T


def _pca_apply(X: np.ndarray, mu: np.ndarray, V: np.ndarray) -> np.ndarray:
    return (X - mu) @ V


def _fit_predict(strategy: str, train: dict, test: dict, y_tr: np.ndarray,
                 n_comp: int = 10, lam: float = 1.0) -> np.ndarray:
    """三种融合策略的同一接口：喂训练/测试字典，吐测试集正类概率。"""
    names = list(train.keys())
    if strategy == "early":
        Xtr = np.hstack([train[n] for n in names])
        Xte = np.hstack([test[n] for n in names])
        w = _logistic(Xtr, y_tr, lam)
        A = np.hstack([np.ones((Xte.shape[0], 1)), Xte])
        return 1.0 / (1.0 + np.exp(-np.clip(A @ w, -30, 30)))
    if strategy == "intermediate":
        Ztr, Zte = [], []
        for n in names:
            mu, V = _pca_fit(train[n], n_comp)
            Ztr.append(_pca_apply(train[n], mu, V))
            Zte.append(_pca_apply(test[n], mu, V))
        w = _logistic(np.hstack(Ztr), y_tr, lam)
        A = np.hstack([np.ones((len(test[names[0]]), 1)), np.hstack(Zte)])
        return 1.0 / (1.0 + np.exp(-np.clip(A @ w, -30, 30)))
    # late：每个组学各自建模，概率取平均
    probs = []
    for n in names:
        w = _logistic(train[n], y_tr, lam)
        A = np.hstack([np.ones((len(test[n]), 1)), test[n]])
        probs.append(1.0 / (1.0 + np.exp(-np.clip(A @ w, -30, 30))))
    return np.mean(probs, axis=0)


# ---------------------------------------------------------------- 输入解析

def parse_matrix(text: str, name: str = "") -> dict:
    """解析一个组学矩阵：首行表头（第一列是样本 ID），逗号或制表符分隔。"""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError(f"{name or '组学'} 矩阵是空的")
    delim = "\t" if raw.splitlines()[0].count("\t") > raw.splitlines()[0].count(",") else ","
    rows = list(csv.reader(io.StringIO(raw), delimiter=delim))
    rows = [r for r in rows if any(str(x).strip() for x in r)]
    if len(rows) < 6:
        raise ValueError(f"{name or '组学'} 至少要有 6 个样本（现在 {max(0, len(rows) - 1)} 个）")
    header = [str(x).strip() for x in rows[0]]
    ids, data = [], []
    for r in rows[1:]:
        if not r:
            continue
        ids.append(str(r[0]).strip())
        vals = []
        for x in r[1:]:
            try:
                vals.append(float(x))
            except (TypeError, ValueError):
                vals.append(np.nan)
        data.append(vals)
    M = np.array(data, dtype=float)
    if M.size == 0:
        raise ValueError(f"{name or '组学'} 没有数值列")
    # 缺失值用列中位数补；整列缺失的直接丢
    col_ok = ~np.all(np.isnan(M), axis=0)
    M = M[:, col_ok]
    med = np.nanmedian(M, axis=0)
    inds = np.where(np.isnan(M))
    M[inds] = np.take(med, inds[1])
    if M.shape[1] < 3:
        raise ValueError(f"{name or '组学'} 至少要有 3 个特征列")
    if M.shape[1] > MAX_FEATURES:
        raise ValueError(f"{name or '组学'} 特征太多（{M.shape[1]} > {MAX_FEATURES}）")
    return {"name": name or "组学", "ids": ids, "X": M, "features": [header[i + 1] for i in range(len(header) - 1)][:M.shape[1]]}


def _align(blocks: list[dict]) -> tuple[list[str], list[np.ndarray]]:
    """按样本 ID 取交集并保持第一份的顺序；组学间对不齐是这类分析最常见的坑。"""
    common = set(blocks[0]["ids"])
    for b in blocks[1:]:
        common &= set(b["ids"])
    if len(common) < 8:
        raise ValueError("各组学共有的样本不足 8 个：检查样本 ID 是否同一套写法")
    order = [s for s in blocks[0]["ids"] if s in common]
    mats = []
    for b in blocks:
        pos = {s: i for i, s in enumerate(b["ids"])}
        mats.append(b["X"][[pos[s] for s in order], :])
    return order, mats


def _demo(seed: int = 42, n: int = 180) -> dict:
    """示例数据：3 个潜在亚型 × 3 个组学。

    刻意让三路信号的强度不同（转录组 > 蛋白质组 > 代谢组），这样：
    · 融合后的轮廓系数应该高于最弱的那一路 —— 这正是做 SNF 的理由；
    · 预测任务的标签带 18% 噪声，AUC 落在 0.85~0.95，不是假的 1.00；
    · 抠掉强信号组学的跌幅明显大于抠掉弱的，稳健性那张表才有信息。
    """
    rng = np.random.default_rng(seed)
    n_cls = 3
    labels = np.repeat(np.arange(n_cls), n // n_cls)
    specs = [("转录组", 600, 1.5), ("蛋白质组", 220, 0.9), ("代谢组", 160, 0.45)]
    blocks = []
    for name, p, amp in specs:
        X = rng.normal(0, 1.0, size=(len(labels), p))
        w = p // n_cls
        for c in range(n_cls):
            X[labels == c, c * w:(c + 1) * w] += amp
        blocks.append({"name": name, "ids": [f"S{i + 1:03d}" for i in range(len(labels))],
                       "X": X, "features": [f"{name[:2]}_f{j + 1}" for j in range(p)]})
    # 二分类标签：亚型 2 vs 其余，再随机翻转 18%（模拟「临床标签本身不干净」）
    y = (labels == n_cls - 1).astype(int)
    flip = rng.choice(len(y), size=int(0.18 * len(y)), replace=False)
    y[flip] = 1 - y[flip]
    return {"blocks": blocks, "truth": labels.tolist(), "truth_bin": y.tolist()}


# ---------------------------------------------------------------- 主入口

def run_cluster(blocks: list[dict], n_clusters: int = 3, k: int = 20,
                mu: float = 0.5, t: int = 20, seed: int = 42, truth=None) -> dict:
    ids, mats = _align(blocks)
    if len(mats) < 2:
        raise ValueError("至少需要两个组学")
    Z = [_zscore(M) for M in mats]
    fused = snf(Z, K=k, mu=mu, t=t)
    lab_embed = spectral_embed(fused["fused"], n_clusters)
    labels = _kmeans(lab_embed, n_clusters, seed)
    sil = _silhouette_embed(lab_embed, labels)
    # 单组学各自的轮廓（看融合到底有没有比最好的单组学好）
    per = []
    for b, W in zip(blocks, fused["affinity"]):
        lab_v = spectral_cluster(W, n_clusters, seed)
        per.append({"name": b["name"], "p": int(b["X"].shape[1]),
                    "silhouette": round(_silhouette_embed(spectral_embed(W, n_clusters), lab_v), 4)})
    # NMF 对照
    H = nmf_shared(Z, rank=n_clusters)
    Hn = (H - H.mean(0)) / (H.std(0) + EPS)
    nmf_labels = _kmeans(Hn, n_clusters, seed)
    # 谱嵌入（融合矩阵）当二维坐标：比 PCA 更能体现分型结构
    d = fused["fused"].sum(axis=1)
    d[d < EPS] = EPS
    L = np.eye(len(ids)) - (fused["fused"] / np.sqrt(d)[:, None]) / np.sqrt(d)[None, :]
    vals, vecs = np.linalg.eigh((L + L.T) / 2)
    keep = np.argsort(vals)[1:3] if len(vals) > 2 else np.argsort(vals)[:2]
    embed = vecs[:, keep]
    return {
        "ok": True, "task": "cluster", "n": len(ids), "n_omics": len(mats),
        "omics": [{"name": b["name"], "p": int(b["X"].shape[1])} for b in blocks],
        "clusters": labels.tolist(),
        "sizes": [int((labels == c).sum()) for c in range(n_clusters)],
        "silhouette": round(sil, 4),
        "per_omics": per,
        "nmf": {"clusters": nmf_labels.tolist(),
                "silhouette": round(_silhouette_embed(Hn, nmf_labels), 4),
                "ari_with_snf": round(_ari(labels, nmf_labels), 4)},
        "ari_with_truth": (round(_ari(labels, np.array(truth)), 4) if truth is not None else None),
        "embed": [[round(float(x), 4), round(float(y), 4)] for x, y in embed],
        "samples": ids,
        "params": {"n_clusters": n_clusters, "K": k, "mu": mu, "T": t, "seed": seed},
        "notes": ["SNF 先按局部尺度做相似度，再用 K 近邻稀疏核迭代融合；"
                  "谱聚类在融合矩阵上分型，比直接拼特征更抗组学间尺度差异。",
                  "NMF 那条线用的是「共享 H + 各自 W_v」，两条线 ARI 越高，说明分型越不依赖算法选择。"],
    }


def run_predict(blocks: list[dict], labels, cv: int = 5, n_comp: int = 10,
                lam: float = 1.0, seed: int = 42) -> dict:
    ids, mats = _align(blocks)
    y = np.array(labels, dtype=float)
    if len(y) != len(ids):
        raise ValueError(f"标签数（{len(y)}）与对齐后的样本数（{len(ids)}）不一致")
    if not set(np.unique(y)).issubset({0.0, 1.0}):
        raise ValueError("标签只支持 0/1")
    if min((y == 0).sum(), (y == 1).sum()) < cv:
        raise ValueError(f"阳性/阴性样本太少（{int((y == 1).sum())}/{int((y == 0).sum())}），{cv} 折跑不动")
    if len(mats) < 2:
        raise ValueError("至少需要两个组学")
    # 组学内标准化（用训练折的均值方差更严谨，这里统一在折内做）
    folds = _folds(y, cv, seed)
    strategies = [("early", "早期融合（拼接特征）"),
                  ("intermediate", "中期融合（各自降维后拼接）"),
                  ("late", "晚期融合（各自预测再平均）")]
    out = []
    for key, cn in strategies:
        aucs = []
        for f in folds:
            tr = np.setdiff1d(np.arange(len(y)), f)
            trd, ted = {}, {}
            for i, b in enumerate(blocks):
                Xtr, Xte = mats[i][tr], mats[i][f]
                mu, sd = Xtr.mean(axis=0), Xtr.std(axis=0) + EPS
                trd[b["name"]] = (Xtr - mu) / sd
                ted[b["name"]] = (Xte - mu) / sd
            pr = _fit_predict(key, trd, ted, y[tr], n_comp, lam)
            aucs.append(_auc(y[f], pr))
        out.append({"key": key, "name": cn,
                    "auc": round(float(np.nanmean(aucs)), 4),
                    "sd": round(float(np.nanstd(aucs)), 4),
                    "folds": [round(float(a), 4) for a in aucs]})

    # 缺失组学稳健性：把某一种组学在测试折上整体置零（等价于只用训练均值），看掉多少
    robust = []
    best = max(out, key=lambda x: x["auc"])
    for miss in blocks:
        aucs = []
        for f in folds:
            tr = np.setdiff1d(np.arange(len(y)), f)
            trd, ted = {}, {}
            for i, b in enumerate(blocks):
                Xtr, Xte = mats[i][tr], mats[i][f]
                mu, sd = Xtr.mean(axis=0), Xtr.std(axis=0) + EPS
                trd[b["name"]] = (Xtr - mu) / sd
                ted[b["name"]] = (Xte - mu) / sd
                if b["name"] == miss["name"]:
                    ted[b["name"]] = np.zeros_like(ted[b["name"]])
            pr = _fit_predict(best["key"], trd, ted, y[tr], n_comp, lam)
            aucs.append(_auc(y[f], pr))
        robust.append({"missing": miss["name"], "auc": round(float(np.nanmean(aucs)), 4),
                       "drop": round(float(best["auc"] - np.nanmean(aucs)), 4)})
    return {
        "ok": True, "task": "predict", "n": len(ids), "cv": cv,
        "n_omics": len(mats),
        "omics": [{"name": b["name"], "p": int(b["X"].shape[1])} for b in blocks],
        "positives": int((y == 1).sum()),
        "strategies": out,
        "best": best["name"],
        "robust": robust,
        "samples": ids,
        "params": {"cv": cv, "n_comp": n_comp, "lam": lam, "seed": seed},
        "notes": ["三条路线用同一套分层折、同一套训练折标准化，比较才有意义。",
                  "「缺失一种组学」是把该组学在测试折上整体置零（等于只用训练集均值），"
                  "掉得越少说明模型越不依赖那一路数据 —— 这比单一 AUC 更接近临床可用性。",
                  "样本量小的时候 AUC 的方差很大，别拿 0.03 的差距下结论。"],
    }


_CSV_HINT = re.compile(r"^\s*$")


def run(payload: dict) -> dict:
    """统一入口：payload.task = cluster / predict。"""
    task = str(payload.get("task") or "cluster")
    if payload.get("demo"):
        d = _demo()
        blocks, truth = d["blocks"], d["truth"]
        truth_bin = d["truth_bin"]
    else:
        raw = payload.get("blocks") or []
        if len(raw) < 2:
            raise ValueError("至少上传两个组学矩阵")
        blocks = [parse_matrix(b.get("text", ""), b.get("name") or f"组学{i + 1}")
                  for i, b in enumerate(raw)]
        truth = payload.get("truth")
        truth_bin = payload.get("truth_bin")
    if len(blocks[0]["ids"]) > MAX_SAMPLES:
        raise ValueError(f"样本太多（{len(blocks[0]['ids'])} > {MAX_SAMPLES}），先降采样")
    if task == "cluster":
        return run_cluster(blocks,
                           n_clusters=int(payload.get("n_clusters") or 3),
                           k=int(payload.get("k") or 20),
                           mu=float(payload.get("mu") or 0.5),
                           t=int(payload.get("t") or 20),
                           seed=int(payload.get("seed") or 42),
                           truth=truth)
    if task == "predict":
        labels = payload.get("labels")
        if labels is None and payload.get("demo") and truth_bin is not None:
            labels = list(truth_bin)
        if labels is None:
            raise ValueError("融合预测需要标签列（0/1）")
        if isinstance(labels, str):
            labels = [float(x) for x in re.split(r"[,\s]+", labels.strip()) if x]
        return run_predict(blocks, labels,
                           cv=int(payload.get("cv") or 5),
                           n_comp=int(payload.get("n_comp") or 10),
                           lam=float(payload.get("lam") or 1.0),
                           seed=int(payload.get("seed") or 42))
    raise ValueError("task 只支持 cluster / predict")
