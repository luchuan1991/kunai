"""共享中医知识图谱构建器（证候规则表 + 示例医案 + HERB 药性 灌图）。

对应需求 TCM-11 / TCM-12 的知识层。本模块是 P2 辨证论治 / 知识图谱问答与 P1 思维导图
**共享的单一建图入口**（避免 mindmap / syndrome / qa 各建一套图）。

产出：
- ``build_tcm_knowledge_graph(herb_df, include_herb_props) -> (kg, entity_types)``
  灌入关系全集：``证-症 / 证-舌象 / 证-脉象 / 证-方 / 方-药 / 药-性味 / 药-归经 / 药-功效``；
- ``build_document_corpus(kg, herb_df) -> list[str]``：把证-方-药 + 药-功效拼成 RAG 文档片段；
- ``get_knowledge() / get_document_corpus()``：进程级懒加载单例（functools.lru_cache），
  无网络、无落库，避免每次请求重建图。

诚实标注：规则/图谱法对复杂兼证、开放域症状能力有限；验收以「示例证候可辨证 + 证据链
可追溯 + 5 类问答」为准，不承诺临床级准确率。
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd

# ---------------------------------------------------------------------------
# 关系字符串约定（跨 knowledge / syndrome / qa 统一，禁止各写各的）
# ---------------------------------------------------------------------------
REL_SYNDROME_SYMPTOM = "证-症"
REL_SYNDROME_TONGUE = "证-舌象"
REL_SYNDROME_PULSE = "证-脉象"
REL_SYNDROME_FORMULA = "证-方"
REL_FORMULA_HERB = "方-药"
REL_HERB_NATURE = "药-性味"
REL_HERB_MERIDIAN = "药-归经"
REL_HERB_FUNCTION = "药-功效"

ALL_RELATIONS = (
    REL_SYNDROME_SYMPTOM,
    REL_SYNDROME_TONGUE,
    REL_SYNDROME_PULSE,
    REL_SYNDROME_FORMULA,
    REL_FORMULA_HERB,
    REL_HERB_NATURE,
    REL_HERB_MERIDIAN,
    REL_HERB_FUNCTION,
)

_EXAMPLE_CASES_PATH = Path(__file__).resolve().parent.parent / "examples" / "example_cases.json"


def load_rules() -> list[dict]:
    """返回内置证候规则表（syndrome_rules.SYNDROME_RULES）。"""
    from .syndrome_rules import SYNDROME_RULES

    return SYNDROME_RULES


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _split_list(text) -> list[str]:
    """按常见分隔符拆分多值字段（四气/五味/归经/功效），保序去重。"""
    s = str(text) if text is not None else ""
    for sep in ("、", "，", ",", "；", ";", "|", "/"):
        s = s.replace(sep, "\x00")
    out: list[str] = []
    seen: set[str] = set()
    for p in s.split("\x00"):
        p = p.strip()
        if p and p not in seen:
            seen.add(p)
            out.append(p)
    return out


def _load_example_cases() -> list[dict]:
    import json

    if not _EXAMPLE_CASES_PATH.exists():
        return []
    try:
        return json.loads(_EXAMPLE_CASES_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 示例加载失败返回空
        return []


def _regex_capture(text: str, pattern: str) -> str:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else ""


def _match_herbs(text: str, herb_dict: set[str]) -> list[str]:
    """在处方文本中按「已知药名（正名+异名）」最长优先匹配，返回保序药名列表。"""
    if not herb_dict:
        return []
    ordered = sorted(herb_dict, key=len, reverse=True)
    matched: list[str] = []
    # 用占位符逐步替换，避免同名字串重复命中
    for name in ordered:
        if name in text:
            matched.append(name)
            text = text.replace(name, "\u0001", 1)
    return matched


def _herb_dict(herb_df: Optional[pd.DataFrame]) -> set[str]:
    """从 HERB 表构造「正名 + 异名」集合（供示例医案处方药名匹配）。"""
    names: set[str] = set()
    if herb_df is None or herb_df.empty:
        return names
    from .data_loader import ALIASES_COL, NAME_COL

    for _, row in herb_df.iterrows():
        n = str(row.get(NAME_COL, "")).strip()
        if n and n != "nan":
            names.add(n)
        for a in _split_list(row.get(ALIASES_COL, "")):
            if a:
                names.add(a)
    return names


def _herb_prop_lookup(herb_df: Optional[pd.DataFrame]) -> dict[str, dict]:
    """构造 ``药名 -> {四气, 五味, 归经, 功效}`` 查询表（HERB 兜底样本/完整表通用）。"""
    lookup: dict[str, dict] = {}
    if herb_df is None or herb_df.empty:
        return lookup
    from .data_loader import (
        FIVE_FLAVOR_COL,
        FOUR_QI_COL,
        FUNCTION_COL,
        MERIDIANS_COL,
        NAME_COL,
    )

    for _, row in herb_df.iterrows():
        name = str(row.get(NAME_COL, "")).strip()
        if not name or name == "nan":
            continue
        lookup[name] = {
            "四气": _split_list(row.get(FOUR_QI_COL, "")),
            "五味": _split_list(row.get(FIVE_FLAVOR_COL, "")),
            "归经": _split_list(row.get(MERIDIANS_COL, "")),
            "功效": _split_list(row.get(FUNCTION_COL, "")),
        }
    return lookup


def _formula_principle_lookup() -> dict[str, str]:
    """方剂名 -> 治则治法（来自规则表）。"""
    return {
        f["name"]: f["principle"]
        for rule in load_rules()
        for f in rule.get("formulas", [])
    }


def _add_edge_once(kg, subject: str, relation: str, obj: str) -> bool:
    """幂等加边：相同 (主语, 关系, 宾语) 只加一次，避免 MultiDiGraph 产生平行边。

    （规则表与示例医案存在重叠，直接 add_triple 会导致同一三元组重复入图，
    进而使 query_neighbors 返回重复邻居。）
    """
    if kg.graph.has_edge(subject, obj):
        if any(d.get("relation") == relation for d in kg.graph[subject][obj].values()):
            return False
    kg.graph.add_edge(subject, obj, relation=relation)
    return True


# ---------------------------------------------------------------------------
# 核心构建
# ---------------------------------------------------------------------------
def build_tcm_knowledge_graph(
    herb_df: Optional[pd.DataFrame] = None,
    include_herb_props: bool = True,
) -> tuple:
    """规则表 + 示例医案 + HERB 药性 灌图；返回 ``(kg, entity_types)``。

    - 规则表：证-症 / 证-舌象 / 证-脉象 / 证-方 / 方-药（权威、确定、可复现）；
    - 示例医案：按「辨证：/ 方用 / 处方」结构直读（非 NER，避免词典覆盖不全引入噪声），
      补 证-方 / 方-药；
    - HERB 药性：药-性味（四气/五味）/ 药-归经 / 药-功效。
    """
    from medkg import KnowledgeGraph

    from .data_loader import load_herb

    kg = KnowledgeGraph()
    entity_types: dict[str, str] = {}

    # 1) 证候规则表（权威）
    for rule in load_rules():
        syn = str(rule.get("syndrome", "")).strip()
        if not syn:
            continue
        entity_types[syn] = "证型"
        for sym in rule.get("symptoms", []):
            entity_types[str(sym)] = "症状"
            _add_edge_once(kg, syn, REL_SYNDROME_SYMPTOM, str(sym))
        for t in rule.get("tongue", []):
            entity_types[str(t)] = "舌象"
            _add_edge_once(kg, syn, REL_SYNDROME_TONGUE, str(t))
        for p in rule.get("pulse", []):
            entity_types[str(p)] = "脉象"
            _add_edge_once(kg, syn, REL_SYNDROME_PULSE, str(p))
        for f in rule.get("formulas", []):
            fname = str(f.get("name", "")).strip()
            if not fname:
                continue
            entity_types[fname] = "方剂"
            _add_edge_once(kg, syn, REL_SYNDROME_FORMULA, fname)
            for h in f.get("herbs", []):
                entity_types[str(h)] = "中药"
                _add_edge_once(kg, fname, REL_FORMULA_HERB, str(h))

    # 2) 示例医案（结构化直读，补 证-方 / 方-药）
    if herb_df is None:
        herb_df = load_herb()
    herb_names = _herb_dict(herb_df)
    for case in _load_example_cases():
        text = str(case.get("text", ""))
        syn = _regex_capture(text, r"辨证[:：]\s*([^。]+)")
        formula = _regex_capture(text, r"方用([^。]+)").replace("加减", "").strip()
        if syn:
            entity_types.setdefault(syn, "证型")
        if formula:
            entity_types.setdefault(formula, "方剂")
        if syn and formula:
            _add_edge_once(kg, syn, REL_SYNDROME_FORMULA, formula)
        for h in _match_herbs(text, herb_names):
            entity_types.setdefault(h, "中药")
            if formula:
                _add_edge_once(kg, formula, REL_FORMULA_HERB, h)

    # 3) HERB 药性下钻（中药 -> 四气/五味/归经/功效）
    if include_herb_props:
        lookup = _herb_prop_lookup(herb_df)
        for herb in [n for n, t in entity_types.items() if t == "中药"]:
            props = lookup.get(herb, {})
            for q in props.get("四气", []):
                entity_types.setdefault(q, "四气")
                _add_edge_once(kg, herb, REL_HERB_NATURE, q)
            for fl in props.get("五味", []):
                entity_types.setdefault(fl, "五味")
                _add_edge_once(kg, herb, REL_HERB_NATURE, fl)
            for m in props.get("归经", []):
                entity_types.setdefault(m, "归经")
                _add_edge_once(kg, herb, REL_HERB_MERIDIAN, m)
            for fn in props.get("功效", []):
                entity_types.setdefault(fn, "功效")
                _add_edge_once(kg, herb, REL_HERB_FUNCTION, fn)

    # 实体类型注入到 kg._entities，供 build_document_corpus / mindmap 等消费者读取
    kg._entities.update(entity_types)
    return kg, entity_types


def herb_props_from_kg(kg, entity_types: dict[str, str], herb: str) -> dict:
    """从 KG 下钻单味药属性：``{四气, 五味, 归经, 功效}``（列表）。"""
    four_qi: list[str] = []
    five_flavor: list[str] = []
    meridians: list[str] = []
    functions: list[str] = []
    for o in kg.query_neighbors(herb, REL_HERB_NATURE):
        t = entity_types.get(o, "")
        if t == "四气":
            four_qi.append(o)
        elif t == "五味":
            five_flavor.append(o)
    for o in kg.query_neighbors(herb, REL_HERB_MERIDIAN):
        meridians.append(o)
    for o in kg.query_neighbors(herb, REL_HERB_FUNCTION):
        functions.append(o)
    return {"四气": four_qi, "五味": five_flavor, "归经": meridians, "功效": functions}


def build_document_corpus(kg, herb_df: Optional[pd.DataFrame] = None) -> list[str]:
    """把证-方-药 + 药-功效 拼成 RAG 文档片段（供 medllm.SimpleRAG 检索）。"""
    entity_types = getattr(kg, "_entities", {})
    principle = _formula_principle_lookup()
    docs: list[str] = []

    syndromes = [n for n, t in entity_types.items() if t == "证型"]
    for syn in syndromes:
        symptoms = kg.query_neighbors(syn, REL_SYNDROME_SYMPTOM)
        tongue = kg.query_neighbors(syn, REL_SYNDROME_TONGUE)
        pulse = kg.query_neighbors(syn, REL_SYNDROME_PULSE)
        formulas = kg.query_neighbors(syn, REL_SYNDROME_FORMULA)
        parts = [f"证型「{syn}」"]
        if symptoms:
            parts.append("常见症状：" + "、".join(symptoms))
        if tongue:
            parts.append("舌象：" + "、".join(tongue))
        if pulse:
            parts.append("脉象：" + "、".join(pulse))
        for fname in formulas:
            herbs = kg.query_neighbors(fname, REL_FORMULA_HERB)
            p = principle.get(fname, "")
            parts.append(f"常用方剂：{fname}（{p}），组成：" + "、".join(herbs))
        docs.append("。".join(parts) + "。")

    herbs = [n for n, t in entity_types.items() if t == "中药"]
    for herb in herbs:
        props = herb_props_from_kg(kg, entity_types, herb)
        docs.append(
            f"中药「{herb}」性味：" + "、".join(props["四气"] + props["五味"])
            + "；归经：" + "、".join(props["归经"])
            + "；功效：" + "、".join(props["功效"]) + "。"
        )
    return docs


# ---------------------------------------------------------------------------
# 进程级懒加载单例
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def get_knowledge() -> tuple:
    """返回 ``(kg, entity_types)`` 单例（进程级缓存，避免每次请求重建图）。"""
    return build_tcm_knowledge_graph()


@lru_cache(maxsize=1)
def get_document_corpus() -> list[str]:
    """返回 RAG 文档片段单例。"""
    kg, _ = get_knowledge()
    return build_document_corpus(kg)
