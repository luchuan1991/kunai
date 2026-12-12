"""中医领域本体建模（Ontology Schema）。

对应资产库第八十六章「本体建模七步法」，落地为可复用的实体/关系 Schema。
中医妇科/肾病的"病-证-症-方-药"五层实体 + 核心关系定义。

用法：
    from medkg import TCMOntology
    onto = TCMOntology("gynecology")   # 或 "nephrology"
    onto.entities   # 实体类型列表
    onto.relations  # 关系类型列表
"""

from dataclasses import dataclass, field
from typing import List, Dict, ClassVar


@dataclass
class TCMOntology:
    """中医领域本体 Schema。

    domain: "gynecology" | "nephrology" | "general"
    """

    domain: str = "general"

    # 核心实体类型（病-证-症-方-药 五层）
    ENTITY_TYPES: List[str] = field(
        default_factory=lambda: [
            "疾病",      # Disease
            "证型",      # Syndrome
            "症状",      # Symptom
            "舌象",      # Tongue
            "脉象",      # Pulse
            "方剂",      # Formula
            "中药",      # Herb
            "治则",      # Treatment principle
            "体质",      # Constitution
            "医家",      # Doctor
        ],
        init=False,
    )

    # 核心关系类型（含时态标注）
    RELATION_TYPES: List[str] = field(
        default_factory=lambda: [
            "病-证",      # hasSyndrome（疾病-证型）
            "证-症",      # hasSymptom（证型-症状）
            "医家-方",    # prescribesFormula
            "方-药",      # containsHerb（方剂-中药）
            "方-证",      # targetsPattern（方剂-证型）
            "药-药",      # 配伍（君臣佐使/禁忌）
            "证-证",      # 证候转化（时态）
            "药-归经",    # 归经
        ],
        init=False,
    )

    # 各领域扩展实体/关系（类属性，非 dataclass field）
    _DOMAIN_EXT: ClassVar[Dict[str, Dict[str, List[str]]]] = {
        "gynecology": {
            "entities": ["肾-天癸-冲任-子宫轴", "月经周期"],
            "relations": ["证-月经周期", "方-月经周期"],
        },
        "nephrology": {
            "entities": ["eGFR分期", "并发症"],
            "relations": ["证-并发症", "药-肾功能"],
        },
        # P2 辨证论治 + 知识图谱问答扩展域（不动上面 P1 三域）
        "tcm_p2": {
            "entities": ["月经", "病性", "病位", "功效", "四气", "五味", "归经", "炮制"],
            "relations": ["药-功效", "药-性味", "药-归经", "证-方"],
        },
    }

    def __post_init__(self):
        self.entities = list(self.ENTITY_TYPES)
        self.relations = list(self.RELATION_TYPES)
        ext = self._DOMAIN_EXT.get(self.domain, {})
        self.entities += ext.get("entities", [])
        self.relations += ext.get("relations", [])

    def is_valid_entity(self, label: str) -> bool:
        return label in self.entities

    def is_valid_relation(self, rel: str) -> bool:
        return rel in self.relations
