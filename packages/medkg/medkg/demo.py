"""medkg 端到端演示。

跑通「病案文本 → NER → 关系抽取 → 建图 → 多跳检索」完整链路。

用法：
    python -m medkg.demo
"""

from medkg.ner import TCMNER
from medkg.relation_extraction import RelationExtractor
from medkg.kg_build import KnowledgeGraph
from medkg.graphrag import GraphRAG


def demo():
    # 模拟一段中医病案文本
    text = ("患者月经后期，腰酸，夜尿多，舌淡胖，脉沉细。"
            "辨证肾阳虚，治以右归丸加减。")

    # 1. NER
    ner = TCMNER()
    entities = ner.extract(text)
    print("【实体识别】")
    for name, etype in entities:
        print(f"  {name} -> {etype}")

    # 2. 关系抽取
    rex = RelationExtractor()
    triples = rex.extract(entities)
    print("\n【关系抽取】")
    for s, rel, o in triples:
        print(f"  ({s}) --[{rel}]--> ({o})")

    # 3. 建图
    kg = KnowledgeGraph()
    kg.add_triples(triples)
    print(f"\n【建图】节点 {kg.stats['nodes']} 个，边 {kg.stats['edges']} 条")

    # 4. 证型查询
    print("\n【证型查询：肾阳虚】")
    info = kg.query_syndrome("肾阳虚")
    for k, v in info.items():
        if v:
            print(f"  {k}: {v}")

    # 5. GraphRAG 多跳推理（顺向：右归丸 → 肾阳虚 → 腰酸）
    rag = GraphRAG(kg)
    result = rag.reason("右归丸", "腰酸")
    print("\n【多跳推理：右归丸 → 腰酸】")
    print(rag.format_for_llm(result))

    # 6. Cypher 导出示例
    print("\n【Neo4j Cypher 导出（前 2 条）】")
    print("\n".join(kg.to_cypher().split("\n")[:2]))


if __name__ == "__main__":
    demo()
