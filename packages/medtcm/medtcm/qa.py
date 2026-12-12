"""知识图谱问答：规则意图解析 + 图谱多跳 + RAG 文档检索 + 证据拼接。

对应需求 TCM-12。流程（对齐 docs/tcm-P2-ARCH.md §4.2）：
    自然语言 → ``TCMNER.extract`` 抽实体 → 关键词规则定意图（5+ 类）→
    ``GraphRAG.multi_hop/reason`` 图谱多跳 → ``SimpleRAG.search`` 文档检索 →
    组装 {intent, focus, answer, evidence{graph_paths, triples, documents}}。

诚实标注：核心问答纯规则 + 图谱，不接 LLM 生成（避免幻觉）；``GraphRAG.format_for_llm``
仅作可选事实锚点出口，默认不调用。规则/图谱法对开放域/未见术语能力有限。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from .knowledge import (
    REL_FORMULA_HERB,
    REL_HERB_FUNCTION,
    REL_HERB_MERIDIAN,
    REL_HERB_NATURE,
    REL_SYNDROME_FORMULA,
    REL_SYNDROME_SYMPTOM,
    get_document_corpus,
    get_knowledge,
)

# 意图集合（含多跳）
QUERY_TYPES = ("证→方", "方→药", "药→归经", "药→功效", "药→性味", "证→症", "多跳")


@lru_cache(maxsize=1)
def _get_rag():
    from medllm import SimpleRAG

    return SimpleRAG(documents=get_document_corpus(), top_k=5)


def _build_ner(kg):
    """用 KG 实体类型构建 TCMNER 自定义词典（证型/方剂/中药/症状/舌象/脉象）。"""
    from medkg import TCMNER

    entity_types = getattr(kg, "_entities", {})
    lexicon: dict[str, list[str]] = {}
    for name, t in entity_types.items():
        if t in ("证型", "方剂", "中药", "症状", "舌象", "脉象"):
            lexicon.setdefault(t, []).append(name)
    return TCMNER(custom_lexicon=lexicon)


class TCMQA:
    """知识图谱问答门面。"""

    def __init__(self, kg=None, herb_df=None, rag=None):
        self.kg = kg
        self.herb_df = herb_df
        self.rag = rag
        self._entity_types: dict[str, str] = {}
        self._ner = None
        # 多跳 3 跳目标关系与过滤值（parse_intent 阶段填充，graph_answer 阶段消费）
        self._hop_target: Optional[str] = None   # None | "归经" | "功效" | "性味"
        self._hop_filter: Optional[str] = None   # 归经过滤值（如「肝」）

    # ------------------------------------------------------------------ 内部
    def _get_kg(self) -> tuple:
        if self.kg is None:
            self.kg, self._entity_types = get_knowledge()
            return self.kg, self._entity_types
        self._entity_types = getattr(self.kg, "_entities", {})
        return self.kg, self._entity_types

    def _get_ner(self):
        if self._ner is None:
            kg, _ = self._get_kg()
            self._ner = _build_ner(kg)
        return self._ner

    def _get_rag(self):
        if self.rag is None:
            self.rag = _get_rag()
        return self.rag

    # ------------------------------------------------------------------ 意图
    @staticmethod
    def _extract_meridian(question: str) -> Optional[str]:
        """从「归肝经/入心包经/走肾经」中提取归经值（如「肝」）；无则 None。"""
        import re

        from .normalize import TWELVE_MERIDIANS

        pat = "|".join(sorted(TWELVE_MERIDIANS, key=len, reverse=True))
        m = re.search(rf"(?:归|入|走|行)({pat})经", question)
        return m.group(1) if m else None

    @staticmethod
    def _asks_herbs(question: str) -> bool:
        """问法是否要求下钻到药味（证 → 方 → 药 多跳）。"""
        if any(k in question for k in ("哪些药", "什么药", "用药", "几味", "组成", "包含")):
            return True
        # 「归X经」隐含要下钻到药味再按归经过滤
        return ("归" in question and "经" in question)

    def parse_intent(self, question: str) -> tuple[str, str]:
        """返回 ``(intent, focus_entity)``；无法判定时 intent 为 ``"未知"``。

        多跳目标的归经过滤值通过 ``self._hop_target/_hop_filter`` 传递给 graph_answer。
        """
        self._hop_target = None
        self._hop_filter = None

        entities = self._get_ner().extract(question)
        by_type: dict[str, list[str]] = {}
        for name, t in entities:
            by_type.setdefault(t, []).append(name)

        syndrome = by_type.get("证型", [""])[0] if by_type.get("证型") else ""
        formula = by_type.get("方剂", [""])[0] if by_type.get("方剂") else ""
        herb = by_type.get("中药", [""])[0] if by_type.get("中药") else ""

        # 1) 单味药属性（药 → 归经/功效/性味）
        if herb:
            if "归经" in question:
                return "药→归经", herb
            if any(k in question for k in ("功效", "作用", "主治", "能治")):
                return "药→功效", herb
            if any(k in question for k in ("性味", "四气", "五味", "寒热温凉", "什么性")):
                return "药→性味", herb

        # 2) 证 → 方 → 药 多跳（优先于「证→方」，避免被裸「方剂」关键词短路）
        if syndrome and self._asks_herbs(question):
            meridian = self._extract_meridian(question)
            if meridian:
                self._hop_target = "归经"
                self._hop_filter = meridian
            elif any(k in question for k in ("功效", "作用")):
                self._hop_target = "功效"
            elif any(k in question for k in ("性味", "四气", "五味")):
                self._hop_target = "性味"
            return "多跳", syndrome

        # 3) 证型 → 方剂（仅问方、不问药下钻）
        if syndrome and any(k in question for k in ("方剂", "什么方", "哪些方", "用什么方", "何药方")):
            return "证→方", syndrome

        # 4) 证型 → 症状
        if syndrome and any(k in question for k in ("症状", "表现", "证候", "什么症", "哪些症")):
            return "证→症", syndrome

        # 5) 方剂 → 药
        if formula and any(k in question for k in ("组成", "包含", "几味", "什么药", "哪些药", "用药")):
            return "方→药", formula

        # 兜底：仅凭实体类型组合判定
        if syndrome:
            return "证→方", syndrome
        if formula:
            return "方→药", formula
        if herb:
            return "药→归经", herb
        return "未知", ""

    # ------------------------------------------------------------------ 图谱
    def _hop_paths(self, kg, start: str, relations: list[str]) -> list[list[str]]:
        """按关系序列多跳，返回完整路径列表（含中间节点）。"""
        paths = [[start]]
        for rel in relations:
            nxt: list[list[str]] = []
            for p in paths:
                for o in kg.query_neighbors(p[-1], rel):
                    nxt.append(p + [o])
            paths = nxt
        return paths

    @staticmethod
    def _paths_to_triples(paths: list[list[str]], relations: list[str]) -> list[tuple]:
        """把路径展开为 (主语, 关系, 宾语) 证据三元组。"""
        triples: list[tuple] = []
        for p in paths:
            for i in range(len(p) - 1):
                triples.append((p[i], relations[i], p[i + 1]))
        return triples

    def _multi_hop_answer(self, focus: str, kg, entity_types: dict) -> dict:
        """证 → 方 → 药（可选 →归经/功效/性味）多跳，支持按归经值过滤。"""
        base_rels = [REL_SYNDROME_FORMULA, REL_FORMULA_HERB]
        base_paths = self._hop_paths(kg, focus, base_rels)  # [证, 方, 药]

        target = getattr(self, "_hop_target", None)
        if target == "归经":
            final_rel = REL_HERB_MERIDIAN
        elif target == "功效":
            final_rel = REL_HERB_FUNCTION
        elif target == "性味":
            final_rel = REL_HERB_NATURE
        else:
            final_rel = None

        if final_rel is None:
            # 2 跳：答案 = 药味
            herbs = self._dedup(p[-1] for p in base_paths)
            return {"answer": herbs, "paths": base_paths,
                    "triples": self._paths_to_triples(base_paths, base_rels)}

        # 3 跳：证 → 方 → 药 → 归经/功效/性味
        full_rels = base_rels + [final_rel]
        full_paths = self._hop_paths(kg, focus, full_rels)  # [证, 方, 药, 值]
        filter_val = getattr(self, "_hop_filter", None)

        if filter_val:
            filtered = [p for p in full_paths if p[-1] == filter_val or filter_val in p[-1]]
            herbs = self._dedup(p[-2] for p in filtered)
            return {"answer": herbs, "paths": filtered,
                    "triples": self._paths_to_triples(filtered, full_rels)}

        # 无过滤值：返回去重后的目标属性值（如全部归经/功效/性味）
        values = self._dedup(p[-1] for p in full_paths)
        return {"answer": values, "paths": full_paths,
                "triples": self._paths_to_triples(full_paths, full_rels)}

    @staticmethod
    def _dedup(items) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for x in items:
            if x not in seen:
                seen.add(x)
                out.append(x)
        return out

    def graph_answer(self, intent: str, focus: str) -> dict:
        """返回 ``{answer, paths, triples}``（answer 为列表）。"""
        kg, entity_types = self._get_kg()

        if intent == "多跳":
            return self._multi_hop_answer(focus, kg, entity_types)

        rel_map = {
            "证→方": [REL_SYNDROME_FORMULA],
            "方→药": [REL_FORMULA_HERB],
            "药→归经": [REL_HERB_MERIDIAN],
            "药→功效": [REL_HERB_FUNCTION],
            "药→性味": [REL_HERB_NATURE],
            "证→症": [REL_SYNDROME_SYMPTOM],
        }
        relations = rel_map.get(intent)
        if not relations or not focus:
            return {"answer": [], "paths": [], "triples": []}

        paths = self._hop_paths(kg, focus, relations)
        answers = self._dedup(p[-1] for p in paths)

        if intent == "药→性味":
            # 按实体类型把 药-性味 结果区分为 四气 / 五味
            qi = sorted({a for a in answers if entity_types.get(a) == "四气"})
            flavor = sorted({a for a in answers if entity_types.get(a) == "五味"})
            answers = qi + flavor

        return {"answer": answers, "paths": paths,
                "triples": self._paths_to_triples(paths, relations)}

    # ------------------------------------------------------------------ 文档
    def doc_search(self, question: str, top_k: int = 5) -> list[tuple[str, float]]:
        return self._get_rag().search(question, top_k=top_k)

    # ------------------------------------------------------------------ 主入口
    def ask(self, question: str, top_k: int = 5) -> dict:
        intent, focus = self.parse_intent(question)
        graph = self.graph_answer(intent, focus)
        docs = self.doc_search(question, top_k=top_k)

        answer_text = ""
        if intent == "未知" or not graph["answer"]:
            answer_text = "知识图谱中未找到对应答案，可参考下方文档片段或换一种问法。"
        else:
            answer_text = "、".join(graph["answer"])

        return {
            "question": question,
            "intent": intent,
            "focus": focus,
            "answer": answer_text,
            "evidence": {
                "graph_paths": graph["paths"],
                "triples": [list(t) for t in graph["triples"]],
                "documents": [{"text": text, "score": round(score, 4)} for text, score in docs],
            },
        }


def ask(question: str, *, kg=None, herb_df=None, top_k: int = 5) -> dict:
    """模块级问答入口。"""
    return TCMQA(kg=kg, herb_df=herb_df).ask(question, top_k=top_k)


__all__ = ["QUERY_TYPES", "TCMQA", "ask"]
