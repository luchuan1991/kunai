"""语义熵（Semantic Entropy）不确定性量化。

对应资产库第七十九章。语义熵 = 对多次采样答案按"语义聚类"后算熵，
比 token 熵更鲁棒地反映"答案是否确定"。

零重依赖版：用字符 bigram 相似度做语义聚类（可替换为 embedding 模型）。

用法：
    from medllm import semantic_entropy
    se = semantic_entropy(["答案1", "答案2", ...])
    # 答案越一致，语义熵越低（越确定）
"""

import math
from typing import List, Set

import numpy as np


def _char_bigram_similarity(a: str, b: str) -> float:
    """字符 bigram Jaccard 相似度（零依赖语义相似代理）。"""
    def bigrams(s: str) -> Set[str]:
        return {s[i:i + 2] for i in range(max(1, len(s) - 1))}
    A, B = bigrams(a), bigrams(b)
    if not A or not B:
        return 0.0
    return len(A & B) / len(A | B)


def _semantic_cluster(answers: List[str], threshold: float = 0.6) -> List[List[str]]:
    """贪心聚类：相似度 > threshold 的答案归为同一语义簇。"""
    clusters: List[List[str]] = []
    for ans in answers:
        placed = False
        for cl in clusters:
            if all(_char_bigram_similarity(ans, x) >= threshold for x in cl):
                cl.append(ans)
                placed = True
                break
        if not placed:
            clusters.append([ans])
    return clusters


def semantic_entropy(answers: List[str], threshold: float = 0.6) -> float:
    """计算语义熵。答案越分散 → 熵越高 → 模型越不确定。

    返回 float（0 表示完全确定，>0 表示存在语义分歧）。
    """
    if not answers:
        return 0.0
    clusters = _semantic_cluster(answers, threshold)
    n = len(answers)
    # 每个簇的概率 = 簇大小 / 总数
    probs = [len(c) / n for c in clusters]
    entropy = -sum(p * math.log(p) for p in probs)
    return entropy
