"""系统聚类（调 scipy）与共现聚类（熵聚类简化）。

对应需求 TCM-7。系统聚类用 ``scipy.cluster.hierarchy.linkage/dendrogram``；「熵聚类」
按主理人拍板**简化为共现聚类**——按药味共现聚成「核心组合」。

输入 ``df`` 为「方剂-中药」长表（``formula_col`` 标识方剂，``herb_col`` 标识中药名）。
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from .normalize import HerbNormalizer


def cooccurrence_matrix(df: pd.DataFrame, formula_col: str, herb_col: str,
                        normalizer: Optional[HerbNormalizer] = None) -> pd.DataFrame:
    """构造「方剂 × 中药」0/1 矩阵（行=方剂，列=正名药味）。"""
    if normalizer is None:
        normalizer = HerbNormalizer()
    work = df[[formula_col, herb_col]].dropna().copy()
    work[herb_col] = work[herb_col].astype(str).str.strip().map(normalizer.to_canonical)
    work = work[work[herb_col] != ""]
    txn = pd.crosstab(work[formula_col], work[herb_col])
    return (txn > 0).astype(int)


def _herb_cooccurrence(matrix: pd.DataFrame) -> pd.DataFrame:
    """由「方剂 × 中药」0/1 矩阵求「中药 × 中药」共现次数矩阵。"""
    if matrix.empty:
        return pd.DataFrame()
    a = matrix.values.astype(int)
    co = a.T @ a  # 药味 i 与 j 共同出现的方剂数
    return pd.DataFrame(co, index=matrix.columns, columns=matrix.columns)


def cooccurrence_distance(matrix: pd.DataFrame) -> pd.DataFrame:
    """由「方剂 × 中药」0/1 矩阵求中药两两的 Jaccard 距离矩阵。

    距离 = 1 - (|A∩B| / |A∪B|)，取值 [0,1]，0 表示完全相同共现模式。
    """
    co = _herb_cooccurrence(matrix)
    if co.empty:
        return co
    diag = np.diag(co.values).astype(float)  # 每味药出现总次数
    union = diag[:, None] + diag[None, :] - co.values.astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        jaccard = co.values.astype(float) / union
    jaccard = np.nan_to_num(jaccard, nan=0.0, posinf=1.0, neginf=0.0)
    dist = 1.0 - jaccard
    np.fill_diagonal(dist, 0.0)
    return pd.DataFrame(dist, index=co.index, columns=co.columns)


def hierarchical_cluster(dist_df: pd.DataFrame, method: str = "average") -> np.ndarray:
    """对距离矩阵做系统聚类，返回 scipy ``linkage`` 的 Z 矩阵。"""
    from scipy.cluster.hierarchy import linkage
    from scipy.spatial.distance import squareform

    if dist_df.empty or dist_df.shape[0] < 2:
        raise ValueError("距离矩阵至少需要 2 味药才能聚类。")
    condensed = squareform(dist_df.values, checks=False)
    return linkage(condensed, method=method)


def plot_dendrogram(Z: np.ndarray, labels: list[str], out_path: str | Path,
                    leaf_font_size: int = 9) -> Path:
    """绘制树状图并保存 PNG，返回路径。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.cluster.hierarchy import dendrogram

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(max(8, 0.4 * len(labels) + 3), 6))
    dendrogram(Z, labels=labels, ax=ax, leaf_rotation=90, leaf_font_size=leaf_font_size)
    ax.set_title("Herb Clustering Dendrogram")
    ax.set_ylabel("Distance")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close("all")
    return out_path


def cooccurrence_cluster(df: pd.DataFrame, formula_col: str, herb_col: str,
                         min_count: int = 2,
                         normalizer: Optional[HerbNormalizer] = None) -> pd.DataFrame:
    """共现聚类（熵聚类简化）：按药味共现聚成「核心组合」。

    返回 ``[组合, 成员, 频次]``：对高频药味做层次聚类 + 平切（fcluster），同一簇的药味
    为一个核心组合，频次 = 组合内所有药味出现次数之和。
    """
    from scipy.cluster.hierarchy import fcluster

    if normalizer is None:
        normalizer = HerbNormalizer()
    matrix = cooccurrence_matrix(df, formula_col, herb_col, normalizer)
    if matrix.empty:
        return pd.DataFrame(columns=["组合", "成员", "频次"])

    # 频次过滤：只保留出现次数 >= min_count 的药味
    counts = matrix.sum(axis=0)
    keep = [c for c in matrix.columns if counts[c] >= min_count]
    if len(keep) < 2:
        rows = []
        for c in keep:
            rows.append({"组合": c, "成员": c, "频次": int(counts[c])})
        return pd.DataFrame(rows, columns=["组合", "成员", "频次"])

    sub = matrix[keep]
    dist = cooccurrence_distance(sub)
    Z = hierarchical_cluster(dist, method="average")
    # 平切：以平均距离的 70% 为阈值（无监督聚类常用启发式）
    threshold = float(Z[:, 2].mean()) * 0.7
    labels = fcluster(Z, t=threshold, criterion="distance")
    herb_arr = np.array(keep)

    rows = []
    for cluster_id in sorted(set(labels)):
        members = herb_arr[labels == cluster_id]
        members_str = "、".join(sorted(members))
        freq = int(sum(counts[m] for m in members))
        rows.append({"组合": f"组合{cluster_id}", "成员": members_str, "频次": freq})
    out = pd.DataFrame(rows, columns=["组合", "成员", "频次"])
    return out.sort_values("频次", ascending=False).reset_index(drop=True)


class HerbCluster:
    """系统聚类门面类（对应设计类图 HerbCluster）。"""

    def cooccurrence_matrix(self, df, formula_col, herb_col, normalizer=None):
        return cooccurrence_matrix(df, formula_col, herb_col, normalizer)

    def cooccurrence_distance(self, matrix):
        return cooccurrence_distance(matrix)

    def hierarchical_cluster(self, dist_df, method="average"):
        return hierarchical_cluster(dist_df, method)

    def plot_dendrogram(self, Z, labels, out_path, leaf_font_size=9):
        return plot_dendrogram(Z, labels, out_path, leaf_font_size)

    def cooccurrence_cluster(self, df, formula_col, herb_col, min_count=2, normalizer=None):
        return cooccurrence_cluster(df, formula_col, herb_col, min_count, normalizer)
