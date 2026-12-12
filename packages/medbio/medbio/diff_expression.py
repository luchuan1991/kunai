"""差异表达分析（DESeq2 简化版）。

对应资产库第二十八、八十四章。用 fold change + Welch t 检验近似 DESeq2，
适合初步筛选差异基因/lncRNA（正式分析建议用 R/DESeq2 或 edgeR）。

用法：
    from medbio import differential_expression
    result = differential_expression(expr, group)
    # expr: (genes, samples)；group: (samples,) 0/1
    # 返回 (log2FC, pvalue, padj) 三个数组
"""

from typing import Tuple

import numpy as np
from scipy import stats


def differential_expression(expr: np.ndarray, group: np.ndarray,
                            pseudo_count: float = 1.0) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """差异表达：log2 fold change + Welch t 检验 + BH 校正。

    expr: 表达矩阵 (n_genes, n_samples)
    group: 分组 (n_samples,)，0=对照 1=处理
    返回：(log2FC, pvalue, padj_fdr)
    """
    expr = np.asarray(expr, float)
    group = np.asarray(group, int)
    g0 = group == 0
    g1 = group == 1

    m0 = expr[:, g0].mean(axis=1) + pseudo_count
    m1 = expr[:, g1].mean(axis=1) + pseudo_count
    log2fc = np.log2(m1 / m0)

    pvals = np.array([
        stats.ttest_ind(e[g1], e[g0], equal_var=False).pvalue
        for e in expr
    ])

    # Benjamini-Hochberg FDR 校正
    n = len(pvals)
    order = np.argsort(pvals)
    ranks = np.empty(n)
    ranks[order] = np.arange(1, n + 1)
    padj = pvals * n / ranks
    padj = np.minimum.accumulate(padj[::-1])[::-1]
    padj = np.clip(padj, 0, 1)
    return log2fc, pvals, padj
