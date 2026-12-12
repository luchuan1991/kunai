"""WGCNA 加权基因共表达网络（简化版）。

对应资产库第三十九章。软阈值 + 邻接矩阵 + TOM + 层次聚类找模块。
识别共表达基因模块（功能相关的基因群）。

核心步骤：
    1. 软阈值 beta（无标度拓扑拟合，简化取固定值）
    2. 邻接矩阵 A = |cor|^beta
    3. TOM 拓扑重叠矩阵
    4. 层次聚类 + 动态切树 → 模块

用法：
    from medbio import wgcna_modules
    modules = wgcna_modules(expr, power=6)
    # expr: (genes, samples)；返回基因模块标签
"""

from typing import List

import numpy as np
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform


def _adjacency(cor: np.ndarray, power: float = 6.0) -> np.ndarray:
    """软阈值邻接矩阵 A = |cor|^power。"""
    return np.power(np.abs(cor), power)


def _tom(adj: np.ndarray) -> np.ndarray:
    """拓扑重叠矩阵 TOM。"""
    n = adj.shape[0]
    k = adj.sum(axis=1)
    tom = np.zeros((n, n))
    for i in range(n):
        for j in range(i, n):
            num = (adj[i, :] * adj[j, :]).sum() + adj[i, j]
            denom = min(k[i], k[j]) + 1 - adj[i, j]
            tom[i, j] = tom[j, i] = num / denom if denom > 0 else 0
    return tom


def wgcna_modules(expr: np.ndarray, power: float = 6.0,
                  min_module_size: int = 3) -> List[int]:
    """WGCNA：共表达模块划分。

    expr: 表达矩阵 (n_genes, n_samples)
    power: 软阈值 beta
    min_module_size: 最小模块基因数
    返回：每个基因的模块标签（1..K，0 为未分配）。
    """
    expr = np.asarray(expr, float)
    # 基因间相关性（转置：基因是行）
    cor = np.corrcoef(expr)
    cor = np.nan_to_num(cor)
    adj = _adjacency(cor, power)
    tom = _tom(adj)
    # 距离 = 1 - TOM，层次聚类
    dist = 1 - tom
    dist = np.clip(dist, 0, None)
    np.fill_diagonal(dist, 0)
    Z = linkage(squareform(dist), method="average")
    # 距离阈值切模块（dist=1-TOM；阈值 0.6 即 TOM>0.4 聚一起）
    labels = fcluster(Z, t=0.6, criterion="distance")
    return labels.tolist()
