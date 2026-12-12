"""ssGSEA 简化富集分析。

对应资产库第二十八章。单样本 GSEA：给定基因集，计算样本的富集分数
（基因集内基因在该样本表达排序中是否富集在两端）。

用法：
    from medbio.enrichment import ssgsea
    scores = ssgsea(expr, gene_sets)
    # expr: (genes, samples)；gene_sets: {集合名: [基因索引]}
    # 返回：{集合名: (n_samples,) 富集分数}
"""

from typing import Dict, List

import numpy as np


def ssgsea(expr: np.ndarray, gene_sets: Dict[str, List[int]]) -> Dict[str, np.ndarray]:
    """单样本 GSEA 富集分数。

    expr: 表达矩阵 (n_genes, n_samples)
    gene_sets: 集合名 -> 基因下标列表
    返回：{集合名: (n_samples,) 富集分数}，正=上调富集，负=下调富集。
    """
    expr = np.asarray(expr, float)
    n_genes, n_samples = expr.shape
    result = {}
    for name, gs in gene_sets.items():
        gs = [g for g in gs if 0 <= g < n_genes]
        if not gs:
            result[name] = np.zeros(n_samples)
            continue
        in_set = np.zeros(n_genes, bool)
        in_set[gs] = True
        scores = np.zeros(n_samples)
        for s in range(n_samples):
            order = np.argsort(-expr[:, s])          # 降序
            rank = np.empty(n_genes)
            rank[order] = np.arange(1, n_genes + 1)
            # 富集分数 = 基因集内基因的秩和 vs 随机期望
            n_hit = len(gs)
            hit_ranks = rank[in_set]
            es = (hit_ranks.sum() - n_hit * (n_genes + 1) / 2) / \
                 (n_hit * (n_genes - n_hit) + 1e-8)
            scores[s] = es
        result[name] = scores
    return result
