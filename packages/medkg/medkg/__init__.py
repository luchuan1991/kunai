"""medkg — 知识图谱模块。

中医本体建模、命名实体识别、关系抽取、三元组构建、GraphRAG 多跳检索。
"""
from medkg.ontology import TCMOntology
from medkg.ner import TCMNER
from medkg.relation_extraction import RelationExtractor
from medkg.kg_build import KnowledgeGraph
from medkg.graphrag import GraphRAG

__all__ = [
    "TCMOntology",
    "TCMNER",
    "RelationExtractor",
    "KnowledgeGraph",
    "GraphRAG",
]
__version__ = "0.1.0"
