"""思维导图数据构建：证-方-药网络 + 功效分类树 + 中药属性卡。

对应需求 TCM-8。数据来源：
- 证-方-药网络：``medkg.KnowledgeGraph``（示例医案抽取灌图），前端 ECharts ``graph`` 力导向；
- 功效分类树：HERB ``Therapeutic_*_class`` 层级，前端 ECharts ``tree``；
- 中药属性卡：HERB 单味药四气/五味/归经/功效/异名/分类，前端雷达图 + 文本。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from .data_loader import (
    ALIASES_COL,
    CLASSIFICATION_COL,
    FIVE_FLAVOR_COL,
    FOUR_QI_COL,
    FUNCTION_COL,
    MERIDIANS_COL,
    NAME_COL,
    load_herb,
)

_EXAMPLE_CASES_PATH = Path(__file__).resolve().parent.parent / "examples" / "example_cases.json"

_FORMULA_SUFFIX = ("汤", "丸", "散", "丹", "饮", "膏", "煎", "片", "胶囊", "颗粒")


def _infer_category(name: str, herb_set: set[str]) -> str:
    if name in herb_set:
        return "中药"
    if name.endswith(_FORMULA_SUFFIX):
        return "方剂"
    return "证型"


def _build_demo_kg():
    """构建证-方-药 KnowledgeGraph（复用 knowledge.build_tcm_knowledge_graph，去重）。

    行为不变：仍返回 ``(kg, entity_types, herb_set)`` 三元组，供 syndrome_network 渲染；
    不再重复维护一份示例医案建图逻辑，改为共享 P2 知识层统一建图入口。
    """
    from .knowledge import build_tcm_knowledge_graph

    kg, entity_types = build_tcm_knowledge_graph(include_herb_props=False)
    herb_set: set[str] = {n for n, t in entity_types.items() if t == "中药"}
    return kg, entity_types, herb_set


def _load_example_cases() -> list[dict]:
    import json

    if not _EXAMPLE_CASES_PATH.exists():
        return []
    return json.loads(_EXAMPLE_CASES_PATH.read_text(encoding="utf-8"))


def syndrome_network(kg=None, herbs: Optional[list[str]] = None) -> dict:
    """构建 ECharts graph 数据 ``{nodes:[{id,name,category}], links:[{source,target,relation}]}``。

    ``kg`` 为 ``medkg.KnowledgeGraph``（可空，空则用示例医案兜底）；``herbs`` 用于聚焦
    指定中药（仅保留列表内中药节点及与之相连的证/方节点）。
    """
    if kg is None or kg.graph.number_of_nodes() == 0:
        kg, entity_types, herb_set = _build_demo_kg()
    else:
        entity_types = getattr(kg, "_entities", {})
        herb_set = {n for n, t in entity_types.items() if t == "中药"}

    nodes: list[dict] = []
    seen: set[str] = set()
    for n in kg.graph.nodes():
        cat = entity_types.get(n) or _infer_category(n, herb_set)
        if cat == "中药" and n in herb_set and herbs is not None and n not in herbs:
            continue
        if n not in seen:
            seen.add(n)
            nodes.append({"id": n, "name": n, "category": cat})

    node_ids = {n["id"] for n in nodes}
    links: list[dict] = []
    for s, o, data in kg.graph.edges(data=True):
        if s in node_ids and o in node_ids:
            links.append({"source": s, "target": o,
                          "relation": data.get("relation", "关联")})
    return {"nodes": nodes, "links": links}


def efficacy_tree(herb_df: pd.DataFrame, herbs: Optional[list[str]] = None) -> dict:
    """构建功效分类树（ECharts tree 结构 ``{name, children}``）。

    分类按 ``Therapeutic_*_class`` 的层级展开（``/`` 或 ``>`` 分隔表示父子层级）；
    ``herbs`` 用于过滤只展示指定中药。
    """
    if herb_df is None or herb_df.empty:
        herb_df = load_herb()
    work = herb_df.copy()
    work[NAME_COL] = work[NAME_COL].astype(str).str.strip()
    if herbs:
        work = work[work[NAME_COL].isin(set(herbs))]

    root: dict = {"name": "功效分类", "children": []}
    class_children: dict[str, dict] = {}

    for _, row in work.iterrows():
        herb = row[NAME_COL]
        cls = str(row.get(CLASSIFICATION_COL, "")).strip()
        if not cls or cls == "nan":
            cls = "未分类"
        path = [p.strip() for p in re_split_class(cls) if p.strip()] or ["未分类"]

        # 逐层建树
        cursor = root
        for i, seg in enumerate(path):
            child = next((c for c in cursor["children"] if c["name"] == seg), None)
            if child is None:
                child = {"name": seg, "children": []}
                cursor["children"].append(child)
            cursor = child
        # 叶子 = 中药
        cursor["children"].append({"name": herb, "value": 1})

    return root


def re_split_class(cls: str) -> list[str]:
    """把分类字符串按 ``/`` ``>`` ``、`` 拆为层级列表。"""
    import re as _re

    return [p for p in _re.split(r"[/>、]", cls) if p.strip()]


def herb_card(name: str, herb_df: pd.DataFrame) -> dict:
    """单味药属性卡：四气/五味/归经/功效/异名/分类/毒性/药用部位。"""
    if herb_df is None or herb_df.empty:
        herb_df = load_herb()
    key = str(name).strip()
    df = herb_df.copy()
    df[NAME_COL] = df[NAME_COL].astype(str).str.strip()
    mask = df[NAME_COL] == key
    if not mask.any():
        # 异名兜底
        for _, r in df.iterrows():
            aliases = {a.strip() for a in str(r.get(ALIASES_COL, "")).replace("、", ",").replace(";", ",").split(",") if a.strip()}
            if key in aliases:
                mask = pd.Series(False, index=df.index)
                mask.iloc[df.index.get_loc(r.name)] = True
                break
    if not mask.any():
        return {"name": key, "found": False, "四气": [], "五味": [], "归经": [],
                "功效": "", "分类": "", "异名": [], "毒性": "", "药用部位": ""}

    row = df[mask].iloc[0]

    def _list(val) -> list[str]:
        return [x for x in str(val).replace("、", ",").replace(";", ",").split(",") if x.strip()]

    return {
        "name": str(row[NAME_COL]),
        "found": True,
        "四气": _list(row.get(FOUR_QI_COL, "")),
        "五味": _list(row.get(FIVE_FLAVOR_COL, "")),
        "归经": _list(row.get(MERIDIANS_COL, "")),
        "功效": str(row.get(FUNCTION_COL, "")),
        "分类": str(row.get(CLASSIFICATION_COL, "")),
        "异名": _list(row.get(ALIASES_COL, "")),
        "毒性": str(row.get("toxicity", "")),
        "药用部位": str(row.get("use_part", "")),
    }


class MindMapBuilder:
    """思维导图门面类（对应设计类图 MindMapBuilder）。"""

    def syndrome_network(self, kg, herbs=None):
        return syndrome_network(kg, herbs)

    def efficacy_tree(self, herb_df, herbs=None):
        return efficacy_tree(herb_df, herbs)

    def herb_card(self, name, herb_df):
        return herb_card(name, herb_df)
