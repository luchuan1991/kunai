"""知识图谱构建（三元组 + NetworkX 图）。

对应资产库第四十、八十六章。把 NER + 关系抽取产出的三元组建成图，
支持 NetworkX 查询 / 导出 Neo4j Cypher。

用法：
    from medkg import KnowledgeGraph
    kg = KnowledgeGraph()
    kg.add_triples(triples)
    kg.query_syndrome("肾阳虚")   # 该证型的症状/方剂
    cypher = kg.to_cypher()        # 导出 Neo4j 建图语句
"""

import re
from typing import List, Tuple, Dict

import networkx as nx


class KnowledgeGraph:
    """三元组 → NetworkX 有向图，支持查询与 Cypher 导出。"""

    def __init__(self):
        self.graph = nx.MultiDiGraph()
        self._entities: Dict[str, str] = {}   # 实体名 -> 类型

    def add_triples(self, triples: List[Tuple[str, str, str]],
                    entity_types: Dict[str, str] = None):
        """批量加入三元组 (主语, 关系, 宾语)。"""
        for s, rel, o in triples:
            self.add_triple(s, rel, o)
        if entity_types:
            self._entities.update(entity_types)

    def add_triple(self, subject: str, relation: str, obj: str):
        self.graph.add_edge(subject, obj, relation=relation)

    def query_neighbors(self, node: str, relation: str = None) -> List[str]:
        """查询某节点的（指定关系）邻居。"""
        if node not in self.graph:
            return []
        neighbors = []
        for _, o, data in self.graph.out_edges(node, data=True):
            if relation is None or data.get("relation") == relation:
                neighbors.append(o)
        return neighbors

    def query_path(self, start: str, end: str, max_depth: int = 4) -> List[List[str]]:
        """多跳路径查询（症状 → 证型 → 方剂 → 中药）。"""
        if start not in self.graph or end not in self.graph:
            return []
        try:
            paths = list(nx.all_simple_paths(self.graph, start, end, cutoff=max_depth))
        except nx.NetworkXNoPath:
            return []
        return paths

    def query_syndrome(self, syndrome: str) -> Dict[str, List[str]]:
        """证型为中心的查询：该证型关联的症状/舌象/脉象/方剂。"""
        return {
            "症状": self.query_neighbors(syndrome, "证-症"),
            "舌象": self.query_neighbors(syndrome, "证-舌象"),
            "脉象": self.query_neighbors(syndrome, "证-脉象"),
            "方剂": [n for n in self.graph.predecessors(syndrome)
                     if self.graph.has_edge(n, syndrome)]
        }

    def to_cypher(self) -> str:
        """导出 Neo4j Cypher 建图语句。

        实体名转义单引号与反斜杠、关系名白名单校验，防止 Cypher 注入。
        """

        def _escape(value: str) -> str:
            return value.replace("\\", "\\\\").replace("'", "\\'")

        lines = []
        for s, o, data in self.graph.edges(data=True):
            rel = str(data.get("relation", "RELATED"))
            if not re.fullmatch(r"[A-Za-z0-9_\u4e00-\u9fa5\-]+", rel):
                rel = "RELATED"
            lines.append(
                f"MERGE (a:Entity {{name:'{_escape(s)}'}})-[:{rel}]->"
                f"(b:Entity {{name:'{_escape(o)}'}});"
            )
        return "\n".join(lines)

    @property
    def stats(self) -> Dict[str, int]:
        return {"nodes": self.graph.number_of_nodes(),
                "edges": self.graph.number_of_edges()}
