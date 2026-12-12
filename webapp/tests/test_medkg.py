"""medkg 知识图谱包单元测试：图构建、查询、Cypher 导出与注入防护。"""

from __future__ import annotations

import sys

# 注入 packages 入口，使 medkg 可 import（与 test_medtcm 同源）
from app.config import package_paths  # noqa: E402

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

from medkg import KnowledgeGraph  # noqa: E402


def test_add_triples_and_stats():
    kg = KnowledgeGraph()
    kg.add_triples([("肾阳虚", "证-症", "腰膝酸软"), ("肾阳虚", "证-症", "畏寒")])
    assert kg.stats["nodes"] == 3
    assert kg.stats["edges"] == 2


def test_query_neighbors():
    kg = KnowledgeGraph()
    kg.add_triples([("肾阳虚", "证-症", "腰膝酸软"), ("肾阳虚", "证-方剂", "金匮肾气丸")])
    assert "腰膝酸软" in kg.query_neighbors("肾阳虚", "证-症")
    assert "金匮肾气丸" in kg.query_neighbors("肾阳虚")
    assert kg.query_neighbors("不存在的节点") == []


def test_query_path():
    kg = KnowledgeGraph()
    kg.add_triples([
        ("畏寒肢冷", "症-证", "肾阳虚"),
        ("肾阳虚", "证-方剂", "金匮肾气丸"),
    ])
    paths = kg.query_path("畏寒肢冷", "金匮肾气丸", max_depth=3)
    assert paths, "应找到 畏寒肢冷 → 肾阳虚 → 金匮肾气丸 的路径"


def test_to_cypher_escapes_quotes():
    """实体名含单引号时，Cypher 输出必须转义，防注入。"""
    kg = KnowledgeGraph()
    kg.add_triple("O'Brien's 证", "证-症", "肾阳虚")
    cypher = kg.to_cypher()
    # 单引号被转义为 \'
    assert "\\'" in cypher
    # 原始未转义单引号不应造成语句断裂（不应出现 name:'O' 这种截断）
    assert "name:'O'" not in cypher


def test_to_cypher_sanitizes_malicious_relation():
    """恶意关系名（含 Cypher 语法字符）应被降级为 RELATED，防注入。"""
    kg = KnowledgeGraph()
    kg.add_triple("A", "证]-[x:DELETE", "B")
    cypher = kg.to_cypher()
    assert "DELETE" not in cypher
    assert "[:RELATED]" in cypher


def test_to_cypher_keeps_valid_relation():
    kg = KnowledgeGraph()
    kg.add_triple("肾阳虚", "证-症", "腰膝酸软")
    cypher = kg.to_cypher()
    assert "[:证-症]" in cypher
    assert "MERGE" in cypher
