"""知识图谱（kg）：三元组建图、查询、GraphRAG 问诊，零重依赖。

| 需求 | 入口 |
|------|------|
| 建图（CSV/DataFrame） | :func:`build_graph` |
| 文本 + 词典抽三元组 | :func:`extract_triples` |
| 邻居 / 路径 / 多跳 / 画像 | :func:`neighbors` / :func:`paths` / :func:`k_hop` / :func:`profile` |
| 一句话查询 | :func:`query` |
| 基于图作答 | :func:`graph_answer` |
| 导入 Neo4j | :func:`export_cypher` |

图存储在内存 dict 里，落盘为 jsonl；需要图数据库时导出 Cypher，不强依赖 Neo4j。
"""
from __future__ import annotations

from .build import RELATION_ALIASES, build_graph, dictionary_from_csv, export_cypher, extract_triples
from .graphrag import graph_answer
from .query import as_graph, k_hop, neighbors, paths, profile, query
from .store import Graph

__all__ = [
    "Graph", "build_graph", "extract_triples", "dictionary_from_csv",
    "RELATION_ALIASES", "export_cypher",
    "neighbors", "paths", "k_hop", "profile", "query", "as_graph",
    "graph_answer",
]
