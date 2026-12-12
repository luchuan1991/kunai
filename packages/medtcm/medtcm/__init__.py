"""medtcm — 中医领域包。

中药属性库落地（HERB）、中药统计、关联规则/聚类、思维导图、医案批量整理。
公共 API 统一从本包导出，其他模块（webapp 适配器/API）一律 ``from medtcm import ...``。
"""

from medtcm.normalize import (
    FIVE_FLAVORS,
    FOUR_QI,
    TWELVE_MERIDIANS,
    HerbName,
    HerbNormalizer,
)
from medtcm.data_loader import (
    HerbDatabase,
    download_herb,
    import_herb,
    load_herb,
    query_herb,
    split_meridians,
    split_properties,
    write_license_log,
)
from medtcm.herb_stats import (
    effect_distribution,
    herb_frequency,
    property_distribution,
)
from medtcm.association import apriori_rules, cooccurrence_network, plot_network
from medtcm.cluster import (
    cooccurrence_cluster,
    cooccurrence_distance,
    cooccurrence_matrix,
    hierarchical_cluster,
    plot_dendrogram,
)
from medtcm.mindmap import efficacy_tree, herb_card, syndrome_network
from medtcm.deidentify import Deidentifier
from medtcm.medical_case import CASE_SCHEMA_FIELDS, MedicalCaseProcessor
from medtcm.syndrome_rules import DOSE_RANGES, SYNDROME_RULES
from medtcm.knowledge import (
    build_document_corpus,
    build_tcm_knowledge_graph,
    get_document_corpus,
    get_knowledge,
)
from medtcm.syndrome import (
    MIN_SCORE,
    TOP_K,
    W_PULSE,
    W_SYM,
    W_TONGUE,
    EvidenceItem,
    FormulaRef,
    HerbRef,
    HerbReview,
    SyndromeCandidate,
    SyndromeDifferentiator,
    candidates_to_dicts,
    check_dose,
    differentiate,
    review_formula,
)
from medtcm.qa import QUERY_TYPES, TCMQA, ask
from medtcm.term_check import (
    Match,
    available as term_vocab_available,
    check as check_term,
    check_rule_table,
    normalize as normalize_term,
    therapy_check,
)

__all__ = [
    # 枚举
    "FOUR_QI", "FIVE_FLAVORS", "TWELVE_MERIDIANS",
    # 标准化
    "HerbName", "HerbNormalizer",
    # 数据层
    "HerbDatabase", "download_herb", "import_herb", "load_herb", "query_herb",
    "split_meridians", "split_properties", "write_license_log",
    # 统计
    "herb_frequency", "property_distribution", "effect_distribution",
    # 关联/聚类
    "apriori_rules", "cooccurrence_network", "plot_network",
    "cooccurrence_matrix", "cooccurrence_distance", "hierarchical_cluster",
    "plot_dendrogram", "cooccurrence_cluster",
    # 思维导图
    "syndrome_network", "efficacy_tree", "herb_card",
    # 医案
    "Deidentifier", "MedicalCaseProcessor", "CASE_SCHEMA_FIELDS",
    # 辨证论治 + 知识图谱问答（P2）
    "SYNDROME_RULES", "DOSE_RANGES",
    "build_tcm_knowledge_graph", "build_document_corpus",
    "get_knowledge", "get_document_corpus",
    "W_SYM", "W_TONGUE", "W_PULSE", "MIN_SCORE", "TOP_K",
    "EvidenceItem", "HerbRef", "FormulaRef", "HerbReview", "SyndromeCandidate",
    "SyndromeDifferentiator", "differentiate", "review_formula", "check_dose",
    "candidates_to_dicts", "QUERY_TYPES", "TCMQA", "ask",
    # 权威术语校验（中医传承辅助平台词表）
    "Match", "term_vocab_available", "check_term", "check_rule_table",
    "normalize_term", "therapy_check",
]

__version__ = "0.1.0"
