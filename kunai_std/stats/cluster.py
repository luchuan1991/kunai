"""聚类分析：系统聚类（层次）、K-means、PAM 与轮廓系数。

临床场景
--------
没有现成标签时找"表型"：如按实验室指标把狼疮肾炎分成 3 个亚型、按证候四诊
指标把体质分群。聚类不是目的，**群与硬终点（复发/死亡）的关联**才是。

三种方法怎么选
--------------
* **层次聚类**：样本量小（<500）、要看树状图、不想预设群数 → Ward 法最稳
* **K-means**：样本量大、变量连续、群近似球形 → 快，但对量纲和异常值敏感
* **PAM（k-medoids）**：有异常值、想用"真实病例"代表群中心 → 稳健

变量必须先标准化（否则血糖 mmol/L 会被肌酐 μmol/L 淹没），本模块默认标准化。
群数选择同时给**轮廓系数**（越大越好，>0.5 结构清晰）与**肘部法**（组内平方和拐点）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram as _dendro
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import cdist, pdist, squareform

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns


def _standardize(df: pd.DataFrame, cols: list[str]) -> np.ndarray:
    X = df[cols].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    mu = np.nanmean(X, axis=0)
    sd = np.nanstd(X, axis=0, ddof=0)
    sd[sd == 0] = 1.0
    return (X - mu) / sd


def kmeans(X: np.ndarray, k: int, n_init: int = 10, max_iter: int = 300,
           seed: int = 42) -> dict:
    """K-means（k-means++ 初始化，多次重启取最优）。"""
    X = np.asarray(X, float)
    n = len(X)
    rng = np.random.default_rng(seed)
    best = None
    for _ in range(n_init):
        # k-means++
        centers = [X[rng.integers(0, n)]]
        for _ in range(1, k):
            d2 = np.min(cdist(X, np.array(centers)) ** 2, axis=1)
            prob = d2 / d2.sum() if d2.sum() > 0 else np.full(n, 1 / n)
            centers.append(X[rng.choice(n, p=prob)])
        C = np.array(centers)
        labels = np.zeros(n, dtype=int)
        for _it in range(max_iter):
            D = cdist(X, C)
            new = D.argmin(axis=1)
            if np.array_equal(new, labels) and _it > 0:
                break
            labels = new
            for j in range(k):
                if (labels == j).any():
                    C[j] = X[labels == j].mean(axis=0)
        inertia = float(np.sum((X - C[labels]) ** 2))
        if best is None or inertia < best["inertia"]:
            best = {"labels": labels, "centers": C, "inertia": inertia, "iter": _it + 1}
    return best


def pam(X: np.ndarray, k: int, max_iter: int = 100, seed: int = 42) -> dict:
    """PAM（k-medoids）：以真实样本为中心，抗异常值。"""
    X = np.asarray(X, float)
    D = squareform(pdist(X))
    n = len(X)
    rng = np.random.default_rng(seed)
    medoids = list(rng.choice(n, size=k, replace=False))
    for _ in range(max_iter):
        labels = D[:, medoids].argmin(axis=1)
        cost = float(D[np.arange(n), np.array(medoids)[labels]].sum())
        improved = False
        for j in range(k):
            for cand in range(n):
                if cand in medoids:
                    continue
                trial = list(medoids)
                trial[j] = cand
                lab = D[:, trial].argmin(axis=1)
                c = float(D[np.arange(n), np.array(trial)[lab]].sum())
                if c < cost - 1e-9:
                    medoids, cost, improved = trial, c, True
        if not improved:
            break
    medoids = np.asarray(medoids, dtype=int)
    labels = D[:, medoids].argmin(axis=1)
    return {"labels": labels, "medoids": medoids,
            "cost": float(D[np.arange(n), medoids[labels]].sum())}


def silhouette(X: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """轮廓系数 s(i)=(b−a)/max(a,b)，a=同群平均距离，b=最近异群平均距离。"""
    D = squareform(pdist(np.asarray(X, float)))
    labels = np.asarray(labels)
    uniq = np.unique(labels)
    s = np.zeros(len(labels))
    for i in range(len(labels)):
        same = labels == labels[i]
        same[i] = False
        a = D[i, same].mean() if same.any() else 0.0
        b = min(D[i, labels == u].mean() for u in uniq if u != labels[i])
        s[i] = (b - a) / max(a, b) if max(a, b) > 0 else 0.0
    return s


def ari(a, b) -> float:
    """调整兰德指数（与真实分型比对）。"""
    a, b = np.asarray(a), np.asarray(b)
    tab = pd.crosstab(a, b).to_numpy()
    from math import comb

    sum_comb = sum(comb(int(x), 2) for x in tab.ravel() if x >= 2)
    row = sum(comb(int(x), 2) for x in tab.sum(axis=1) if x >= 2)
    col = sum(comb(int(x), 2) for x in tab.sum(axis=0) if x >= 2)
    total = comb(len(a), 2)
    expected = row * col / total if total else 0
    maxi = 0.5 * (row + col)
    return float((sum_comb - expected) / (maxi - expected)) if maxi != expected else 0.0


def _pca2(X: np.ndarray) -> np.ndarray:
    Xc = X - X.mean(axis=0)
    U, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    return Xc @ Vt[:2].T


def cluster_analysis(
    df: pd.DataFrame, vars: list[str], run: RunContext | None = None,
    method: str = "kmeans", k: int | None = None, k_range: tuple[int, int] = (2, 6),
    standardize: bool = True, label: str | None = None, plot: bool = True,
) -> Result:
    """聚类分析一站式：选群数 → 聚类 → 群特征画像 → 可视化。

    ``label`` 传入已知分型可计算调整兰德指数（ARI），用于验证聚类是否对应临床分型。
    """
    require_columns(df, vars + ([label] if label else []), "聚类分析")
    data = df[vars].apply(pd.to_numeric, errors="coerce").dropna()
    if len(data) < 20:
        raise ValueError("有效样本不足 20 例")
    X = _standardize(data, vars) if standardize else data.to_numpy(float)

    lo, hi = k_range
    n_unique = len(np.unique(X, axis=0))
    hi = min(hi, len(data) - 1, n_unique)
    if hi < lo:
        raise ValueError(f"有效样本/不同取值太少（{n_unique}），无法聚类")
    scores = []
    for kk in range(lo, hi + 1):
        if method == "hclust":
            Z = linkage(X, method="ward")
            lab = fcluster(Z, kk, criterion="maxclust") - 1
        elif method == "pam":
            lab = pam(X, kk)["labels"]
        else:
            lab = kmeans(X, kk)["labels"]
        s = silhouette(X, lab)
        inertia = float(sum(((X[lab == j] - X[lab == j].mean(axis=0)) ** 2).sum()
                            for j in range(kk) if (lab == j).any()))
        scores.append({"k": kk, "平均轮廓系数": float(np.mean(s)), "组内平方和": inertia})

    score_df = pd.DataFrame(scores)
    if k is None:
        k = int(score_df.loc[score_df["平均轮廓系数"].idxmax(), "k"])
    k = max(2, min(int(k), hi))

    if method == "hclust":
        Z = linkage(X, method="ward")
        labels = fcluster(Z, k, criterion="maxclust") - 1
    elif method == "pam":
        fit = pam(X, k)
        labels = fit["labels"]
    else:
        fit = kmeans(X, k)
        labels = fit["labels"]

    sil = silhouette(X, labels)
    prof = data.assign(聚类=[f"群{j + 1}" for j in labels]).groupby("聚类")[vars].mean()
    prof.insert(0, "例数", pd.Series(labels).value_counts().sort_index().to_numpy())
    prof["平均轮廓系数"] = [round(float(sil[labels == j].mean()), 3) for j in range(k)]
    detail = data.assign(聚类=[f"群{j + 1}" for j in labels], 轮廓系数=np.round(sil, 3))

    res = Result.create("聚类分析", run, n=int(len(data)), method=method, k=int(k),
                        n_vars=len(vars))
    res.add_table("k_selection", score_df.round(4))
    res.add_table("profile", prof.round(3).reset_index())
    res.add_table("assignments", detail.round(4).reset_index(names="行号"))
    res.add_metric("silhouette", float(np.mean(sil)))
    res.add_metric("cluster_sizes", pd.Series(labels).value_counts().sort_index().tolist())
    if label:
        res.add_metric("ari_vs_label", ari(labels, df.loc[data.index, label].to_numpy()))
    if np.mean(sil) < 0.25:
        res.warn(f"平均轮廓系数 {np.mean(sil):.2f}<0.25，群结构不清晰，不建议强行分型")
    if k == hi:
        res.warn("最优群数落在搜索区间上界，建议扩大 k_range 再试")

    res.add_text(
        f"{method} 聚类取 k={k}，平均轮廓系数 {np.mean(sil):.3f}；"
        f"各群例数 {'/'.join(map(str, pd.Series(labels).value_counts().sort_index().tolist()))}。"
    )
    res.add_text("聚类结果需在独立队列重复，并与硬终点（复发/死亡/缓解）关联才有临床意义。")

    if plot:
        plt = style()
        fig, axes = plt.subplots(1, 2, figsize=(10, 4))
        ax = axes[0]
        ax.plot(score_df["k"], score_df["平均轮廓系数"], "o-", color="#2f54eb")
        ax.axvline(k, ls="--", color="#eb2f96", lw=1)
        ax.set_xlabel("群数 k")
        ax.set_ylabel("平均轮廓系数")
        ax.set_title("轮廓系数（越大越好）")
        ax = axes[1]
        ax.plot(score_df["k"], score_df["组内平方和"], "o-", color="#13c2c2")
        ax.axvline(k, ls="--", color="#eb2f96", lw=1)
        ax.set_xlabel("群数 k")
        ax.set_ylabel("组内平方和")
        ax.set_title("肘部法")
        res.add_figure(fig, "k_selection")
        plt.close(fig)

        if method == "hclust":
            fig, ax = plt.subplots(figsize=(8, 4.2))
            _dendro(Z, ax=ax, no_labels=True, color_threshold=Z[-k + 1, 2] if k > 1 else None)
            ax.set_ylabel("距离")
            ax.set_title("Ward 系统聚类树")
            res.add_figure(fig, "dendrogram")
            plt.close(fig)

        pc = _pca2(X)
        fig, ax = plt.subplots()
        for j in range(k):
            m = labels == j
            ax.scatter(pc[m, 0], pc[m, 1], s=14, alpha=0.7, label=f"群{j + 1}（n={m.sum()}）")
        ax.set_xlabel("PC1")
        ax.set_ylabel("PC2")
        ax.set_title(f"{method} 聚类（k={k}，轮廓系数 {np.mean(sil):.2f}）")
        ax.legend(frameon=False, fontsize=9)
        res.add_figure(fig, "cluster_scatter")
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(max(5, 0.6 * len(vars) + 2.5), 0.5 * k + 2))
        z = (prof[vars] - prof[vars].mean()) / prof[vars].std(ddof=0).replace(0, 1)
        im = ax.imshow(z.to_numpy(), cmap="RdBu_r", aspect="auto",
                       vmin=-2, vmax=2)
        ax.set_xticks(range(len(vars)), vars, rotation=35, ha="right", fontsize=9)
        ax.set_yticks(range(k), [f"群{j + 1}" for j in range(k)])
        for i in range(k):
            for j in range(len(vars)):
                ax.text(j, i, f"{prof[vars].iloc[i, j]:.2f}", ha="center", va="center", fontsize=7)
        ax.set_title("各群变量均值（颜色=标准化差异）")
        fig.colorbar(im, ax=ax, fraction=0.03)
        res.add_figure(fig, "cluster_heatmap")
        plt.close(fig)

    res.save()
    return res
