"""GraphRAG 多跳检索 + 路径推理。

对应资产库第八十六章「KG-guided LLM Reasoning」。
在知识图谱上做多跳检索，输出可解释的推理路径，
供 LLM 生成时作为"事实锚点"约束、缓解幻觉。

用法：
    from medkg import GraphRAG
    rag = GraphRAG(kg)
    result = rag.reason("腰酸", "右归丸")
    # {"paths": [["腰酸","肾阳虚","右归丸"]],
    #  "evidence": [("肾阳虚","证-症","腰酸"), ...]}
"""

from typing import Dict, List

from medkg.kg_build import KnowledgeGraph


class GraphRAG:
    """知识图谱多跳检索，输出推理路径 + 证据三元组。"""

    def __init__(self, kg: KnowledgeGraph):
        self.kg = kg

    def reason(self, start: str, end: str, max_depth: int = 4) -> Dict:
        """从 start 到 end 的多跳推理，返回路径 + 证据链。"""
        paths = self.kg.query_path(start, end, max_depth=max_depth)
        evidence = []
        for path in paths:
            for i in range(len(path) - 1):
                s, o = path[i], path[i + 1]
                # MultiDiGraph: graph[s][o] 是 {edge_key: attr_dict}
                for edge_data in self.kg.graph[s][o].values():
                    evidence.append((s, edge_data["relation"], o))
        return {"paths": paths, "evidence": evidence}

    def multi_hop(self, query_node: str, relations: List[str]) -> List[str]:
        """按关系序列多跳：query_node --r1--> x --r2--> y ..."""
        current = [query_node]
        for rel in relations:
            nxt = []
            for node in current:
                nxt += self.kg.query_neighbors(node, rel)
            current = nxt
        return current

    def format_for_llm(self, result: Dict) -> str:
        """把推理路径格式化为 LLM 可用的证据文本（事实锚点）。"""
        if not result["paths"]:
            return "（知识图谱中无对应路径）"
        lines = []
        for path in result["paths"]:
            lines.append(" → ".join(path))
        for s, rel, o in result["evidence"]:
            lines.append(f"三元组：{s} --[{rel}]--> {o}")
        return "\n".join(lines)
