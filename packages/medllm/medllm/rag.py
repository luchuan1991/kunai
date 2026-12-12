"""RAG 检索增强（零重依赖版）。

对应资产库第四十七、五十六章。用 numpy 实现向量检索 + HyDE + Multi-Query。
嵌入用简单的词袋（字符 bigram）向量，可替换为 BGE 等真实嵌入模型。

用法：
    from medllm import SimpleRAG
    rag = SimpleRAG(documents=["文档1", "文档2", ...])
    hits = rag.search("查询", top_k=3)
    hyde_hits = rag.hyde_search("查询", hypothesis="假设回答")
"""

import re
from typing import List, Tuple

import numpy as np


def _bow_vector(text: str, vocab: dict) -> np.ndarray:
    """字符 bigram 词袋向量。"""
    vec = np.zeros(len(vocab), dtype=float)
    for ch in text:
        if ch in vocab:
            vec[vocab[ch]] += 1.0
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


class SimpleRAG:
    """零重依赖的 RAG：词袋向量 + 余弦相似度检索。"""

    def __init__(self, documents: List[str], top_k: int = 3):
        self.documents = documents
        self.top_k = top_k
        # 构建字符词表
        vocab = {}
        for doc in documents:
            for ch in doc:
                vocab.setdefault(ch, len(vocab))
        self.vocab = vocab
        self._doc_vecs = np.stack([_bow_vector(d, vocab) for d in documents])

    def _embed(self, text: str) -> np.ndarray:
        return _bow_vector(text, self.vocab)

    def search(self, query: str, top_k: int = None) -> List[Tuple[str, float]]:
        """余弦相似度检索，返回 [(文档, 相似度)]。"""
        k = top_k or self.top_k
        q = self._embed(query)
        sims = self._doc_vecs @ q
        idx = np.argsort(-sims)[:k]
        return [(self.documents[i], float(sims[i])) for i in idx]

    def hyde_search(self, query: str, hypothesis: str = None, top_k: int = None) -> List[Tuple[str, float]]:
        """HyDE（假设文档嵌入）：用假设回答检索，比直接用查询更鲁棒。

        hypothesis 为空时用 query 自身作假设。
        """
        return self.search(hypothesis or query, top_k=top_k)

    def multi_query_search(self, queries: List[str], top_k: int = None) -> List[Tuple[str, float]]:
        """Multi-Query：多个语义变体并行检索后按最高分合并。"""
        k = top_k or self.top_k
        merged = {}
        for q in queries:
            for doc, sim in self.search(q, top_k=k):
                merged[doc] = max(merged.get(doc, 0.0), sim)
        return sorted(merged.items(), key=lambda x: -x[1])[:k]
