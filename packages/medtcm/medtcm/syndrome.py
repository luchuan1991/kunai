"""辨证论治辅助：加权覆盖度打分 + 可追溯证据链 + 配伍/剂量审查。

对应需求 TCM-11（三层架构：知识层 medkg 本体 + 规则层 meddrug/剂量 + 应用层 API）。

核心算法（对齐 docs/tcm-P2-ARCH.md §3.3）：
    对每个候选证型 S：raw = W_SYM·|命中症状| + W_TONG·|命中舌象| + W_PUL·|命中脉象|
                          total = W_SYM·|S.症状| + W_TONG·|S.舌象| + W_PUL·|S.脉象|
                          score = raw / total ∈ [0,1]（加权覆盖度）
    排序 score 降序；同分按命中条目数降序；仅「至少命中 1 条证据」产出候选；top_k/min_score 裁剪。

诚实标注：规则/图谱法对复杂兼证、开放域/未见症状能力有限；剂量预警为粗参考（非药典），
不构成诊疗建议；LLM 不参与核心辨证。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

from .knowledge import (
    REL_FORMULA_HERB,
    REL_HERB_FUNCTION,
    REL_HERB_MERIDIAN,
    REL_HERB_NATURE,
    REL_SYNDROME_FORMULA,
    REL_SYNDROME_PULSE,
    REL_SYNDROME_SYMPTOM,
    REL_SYNDROME_TONGUE,
    build_tcm_knowledge_graph,
    get_knowledge,
    herb_props_from_kg,
)

# ---------------------------------------------------------------------------
# 辨证权重与阈值（单点定义，API/前端只读不硬编码）
# ---------------------------------------------------------------------------
W_SYM = 1.0
W_TONGUE = 1.5
W_PULSE = 1.5
MIN_SCORE = 0.0
TOP_K = 5


# ---------------------------------------------------------------------------
# 数据结构（证据链 schema，见 docs/tcm-P2-ARCH.md §3.4）
# ---------------------------------------------------------------------------
@dataclass
class EvidenceItem:
    """命中证据：证型 --关系--> 命中的症状/舌象/脉象。"""
    subject: str
    relation: str
    object: str


@dataclass
class HerbRef:
    """单味药属性（四气/五味/归经/功效，下钻自 HERB）。"""
    name: str
    four_qi: list[str] = field(default_factory=list)
    five_flavor: list[str] = field(default_factory=list)
    meridians: list[str] = field(default_factory=list)
    functions: list[str] = field(default_factory=list)


@dataclass
class FormulaRef:
    """证-方 → 方剂（治则治法 + 组成）链式依据。"""
    name: str
    principle: str = ""
    via: str = REL_SYNDROME_FORMULA
    herbs: list[HerbRef] = field(default_factory=list)


@dataclass
class HerbReview:
    """配伍/剂量审查结果。"""
    incompatibilities: list[tuple] = field(default_factory=list)
    dose_alerts: list[dict] = field(default_factory=list)
    safe: bool = True


@dataclass
class SyndromeCandidate:
    """候选证型（得分 + 命中证据 + 图谱三元组 + 方药依据 + 审查）。"""
    syndrome: str
    score: float
    matched: list[EvidenceItem] = field(default_factory=list)
    evidence_triples: list[tuple] = field(default_factory=list)
    formulas: list[FormulaRef] = field(default_factory=list)
    review: Optional[HerbReview] = None


# ---------------------------------------------------------------------------
# 剂量预警
# ---------------------------------------------------------------------------
def check_dose(herb: str, dose, unit: str) -> Optional[dict]:
    """超量/低量预警（粗参考，非药典）。仅 ``unit in {"g","克"}`` 且剂量为数字时比较。

    无记录或非克单位返回 None（静默跳过，不误报）。
    """
    from .syndrome_rules import DOSE_RANGES

    if unit not in ("g", "克"):
        return None
    if herb not in DOSE_RANGES:
        return None
    try:
        d = float(dose)
    except (TypeError, ValueError):
        return None
    lo, hi = DOSE_RANGES[herb]
    if d > hi:
        return {"herb": herb, "dose": str(dose), "unit": unit,
                "alert": f"剂量 {dose}{unit} 超出常用量上限 {hi}{unit}（粗参考，非药典）"}
    if d < lo:
        return {"herb": herb, "dose": str(dose), "unit": unit,
                "alert": f"剂量 {dose}{unit} 低于常用量下限 {lo}{unit}（粗参考，非药典）"}
    return None


def review_formula(herbs: list[dict], *, kg=None, herb_df=None) -> HerbReview:
    """对一组中药做配伍（十八反/十九畏）+ 剂量审查，返回 HerbReview。

    ``herbs``：``[{"name": "甘草", "dose": "10", "unit": "g"}, ...]``。
    药名先经 ``HerbNormalizer`` 炮制剥离（炙甘草→甘草）再交 meddrug（对齐 §8.5）。
    """
    from meddrug import check_incompatibility

    from .data_loader import load_herb
    from .normalize import HerbNormalizer

    if herb_df is None:
        herb_df = load_herb()
    normalizer = HerbNormalizer(herb_df=herb_df if not herb_df.empty else None)

    items = [h if isinstance(h, dict) else {"name": h} for h in (herbs or [])]
    canonical: list[str] = []
    for item in items:
        norm = normalizer.normalize(str(item.get("name", "")))
        canonical.append(norm.herb if norm.herb else str(item.get("name", "")).strip())

    incompatibilities = check_incompatibility(canonical)
    dose_alerts: list[dict] = []
    for i, item in enumerate(items):
        alert = check_dose(canonical[i], item.get("dose", ""), str(item.get("unit", "")))
        if alert:
            dose_alerts.append(alert)

    return HerbReview(
        incompatibilities=incompatibilities,
        dose_alerts=dose_alerts,
        safe=(len(incompatibilities) == 0 and len(dose_alerts) == 0),
    )


# ---------------------------------------------------------------------------
# 辨证器
# ---------------------------------------------------------------------------
class SyndromeDifferentiator:
    """辨证论治：加权覆盖度打分 + 证据链生成 + 方药下钻 + 审查。"""

    def __init__(self, kg=None, herb_df=None,
                 w_sym: float = W_SYM, w_tongue: float = W_TONGUE, w_pulse: float = W_PULSE,
                 min_score: float = MIN_SCORE, top_k: int = TOP_K):
        self.kg = kg
        self.herb_df = herb_df
        self.w_sym = w_sym
        self.w_tongue = w_tongue
        self.w_pulse = w_pulse
        self.min_score = min_score
        self.top_k = top_k
        self._principle = self._build_principle_lookup()

    # ------------------------------------------------------------------ 内部
    def _get_kg(self) -> tuple:
        if self.kg is None:
            self.kg, self._entity_types = get_knowledge()
            return self.kg, self._entity_types
        entity_types = getattr(self.kg, "_entities", {})
        return self.kg, entity_types

    @staticmethod
    def _build_principle_lookup() -> dict[str, str]:
        from .syndrome_rules import SYNDROME_RULES

        return {f["name"]: f["principle"] for r in SYNDROME_RULES for f in r.get("formulas", [])}

    def _build_formulas(self, syndrome: str, kg, entity_types) -> list[FormulaRef]:
        formulas: list[FormulaRef] = []
        for fname in kg.query_neighbors(syndrome, REL_SYNDROME_FORMULA):
            herbs: list[HerbRef] = []
            for herb in kg.query_neighbors(fname, REL_FORMULA_HERB):
                props = herb_props_from_kg(kg, entity_types, herb)
                herbs.append(HerbRef(
                    name=herb,
                    four_qi=props["四气"],
                    five_flavor=props["五味"],
                    meridians=props["归经"],
                    functions=props["功效"],
                ))
            formulas.append(FormulaRef(
                name=fname,
                principle=self._principle.get(fname, ""),
                via=REL_SYNDROME_FORMULA,
                herbs=herbs,
            ))
        return formulas

    # ------------------------------------------------------------------ 主流程
    def differentiate(self, symptoms=None, tongue=None, pulse=None) -> list[SyndromeCandidate]:
        symptoms = [str(s).strip() for s in (symptoms or []) if str(s).strip()]
        tongue = [str(t).strip() for t in (tongue or []) if str(t).strip()]
        pulse = [str(p).strip() for p in (pulse or []) if str(p).strip()]

        kg, entity_types = self._get_kg()
        syndrome_nodes = [n for n, t in entity_types.items() if t == "证型"]

        candidates: list[SyndromeCandidate] = []
        for S in syndrome_nodes:
            sym_set = set(kg.query_neighbors(S, REL_SYNDROME_SYMPTOM))
            tong_set = set(kg.query_neighbors(S, REL_SYNDROME_TONGUE))
            pul_set = set(kg.query_neighbors(S, REL_SYNDROME_PULSE))

            matched_sym = [x for x in symptoms if x in sym_set]
            matched_tong = [x for x in tongue if x in tong_set]
            matched_pul = [x for x in pulse if x in pul_set]

            if not (matched_sym or matched_tong or matched_pul):
                continue  # 至少命中 1 条证据才产出候选

            raw = (self.w_sym * len(matched_sym)
                   + self.w_tongue * len(matched_tong)
                   + self.w_pulse * len(matched_pul))
            total = (self.w_sym * len(sym_set)
                     + self.w_tongue * len(tong_set)
                     + self.w_pulse * len(pul_set))
            score = raw / total if total > 0 else 0.0
            if score < self.min_score:
                continue

            matched = (
                [EvidenceItem(S, REL_SYNDROME_SYMPTOM, x) for x in matched_sym]
                + [EvidenceItem(S, REL_SYNDROME_TONGUE, x) for x in matched_tong]
                + [EvidenceItem(S, REL_SYNDROME_PULSE, x) for x in matched_pul]
            )
            evidence_triples = (
                [(S, REL_SYNDROME_SYMPTOM, x) for x in matched_sym]
                + [(S, REL_SYNDROME_TONGUE, x) for x in matched_tong]
                + [(S, REL_SYNDROME_PULSE, x) for x in matched_pul]
            )
            formulas = self._build_formulas(S, kg, entity_types)
            review = None
            if formulas:
                first_herbs = [{"name": h.name} for h in formulas[0].herbs]
                review = review_formula(first_herbs, kg=kg, herb_df=self.herb_df)

            candidates.append(SyndromeCandidate(
                syndrome=S,
                score=round(score, 4),
                matched=matched,
                evidence_triples=evidence_triples,
                formulas=formulas,
                review=review,
            ))

        candidates.sort(key=lambda c: (-c.score, -len(c.matched)))
        return candidates[:self.top_k]

    def review_formula(self, herbs: list[dict]) -> HerbReview:
        return review_formula(herbs, kg=self.kg, herb_df=self.herb_df)


# ---------------------------------------------------------------------------
# 模块级便捷函数（对应设计 §3.6）
# ---------------------------------------------------------------------------
def differentiate(symptoms=None, tongue=None, pulse=None, *,
                  kg=None, herb_df=None, top_k: int = TOP_K, min_score: float = MIN_SCORE,
                  w_sym: float = W_SYM, w_tongue: float = W_TONGUE, w_pulse: float = W_PULSE) -> list[SyndromeCandidate]:
    """模块级辨证入口。"""
    diff = SyndromeDifferentiator(kg=kg, herb_df=herb_df, w_sym=w_sym,
                                  w_tongue=w_tongue, w_pulse=w_pulse,
                                  min_score=min_score, top_k=top_k)
    return diff.differentiate(symptoms, tongue, pulse)


def candidates_to_dicts(candidates: list[SyndromeCandidate]) -> list[dict]:
    """把候选证型列表序列化为 JSON 友好 dict（dataclass 嵌套 → dict）。"""
    return [asdict(c) for c in candidates]


__all__ = [
    "W_SYM", "W_TONGUE", "W_PULSE", "MIN_SCORE", "TOP_K",
    "EvidenceItem", "HerbRef", "FormulaRef", "HerbReview", "SyndromeCandidate",
    "SyndromeDifferentiator", "check_dose", "review_formula", "differentiate",
    "candidates_to_dicts",
]
