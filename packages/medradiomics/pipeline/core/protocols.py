from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from .queue_match import PipelineInputError


CENTER_COLUMN_ALIASES = [
    "center",
    "centre",
    "site",
    "institution",
    "hospital",
    "scanner_site",
    "batch",
    "cohort",
    "中心",
    "中心号",
    "医院",
    "机构",
    "队列",
    "批次",
]


def _validation(
    mode: str,
    *,
    outer_folds: int = 5,
    inner_folds: int = 3,
    repeats: int = 1,
    bootstrap: int = 500,
    combat: bool = False,
    harmonize_prefixes: Optional[List[str]] = None,
) -> Dict[str, object]:
    return {
        "mode": mode,
        "outerFolds": outer_folds,
        "innerFolds": inner_folds,
        "repeats": repeats,
        "bootstrapIterations": bootstrap,
        "randomSeed": 202607,
        "harmonization": {
            "enabled": combat,
            "method": "combat_parametric_eb" if combat else "none",
            "centerColumnAliases": list(CENTER_COLUMN_ALIASES),
            "featurePrefixes": list(harmonize_prefixes or []),
            "fitOnTrainingOnly": True,
            "unseenCenterPolicy": "training_reference_prior",
        },
        "leakageGuard": True,
        "lockedTemplate": True,
    }


COMMON_RAD_PREFIXES = ["rad__", "habitat__"]
COMMON_FUSION_PREFIXES = ["rad__", "deep__", "habitat__", "he__", "report__", "twin__"]
TASK_IDS = {"survival", "classification"}


def _normalize_task_id(task_id: object) -> str:
    task = str(task_id or "").strip().lower()
    if task not in TASK_IDS:
        raise PipelineInputError("未知研究任务：%s；仅支持 survival 或 classification。" % task_id)
    return task


SURVIVAL_OUTCOME_CONTRACT: Dict[str, object] = {
    "schema": "huangsir.radiomics.outcome_contract.survival.v1",
    "taskId": "survival",
    "outcomeType": "time_to_event",
    "timeZero": {
        "required": True,
        "policy": "研究者必须在特征提取前固定共同起点，并在报告中给出可复现定义。",
        "currentExecution": "临床表提供结局字段；系统不自动推断或验证 time-zero。",
    },
    "time": {
        "required": True,
        "acceptedColumns": ["OS_time", "PFS_time", "DFS_time"],
        "policy": "每个主要分析只锁定一个严格大于 0 的有限随访时间列，并声明时间单位。",
    },
    "event": {
        "required": True,
        "acceptedColumns": ["OS_event", "PFS_event", "DFS_event"],
        "coding": "1=目标事件，0=右删失",
        "policy": "事件定义和编码必须在建模前锁定，不能按模型结果重定义。",
    },
    "timeEventPairs": [
        {"time": "OS_time", "event": "OS_event", "label": "总生存"},
        {"time": "PFS_time", "event": "PFS_event", "label": "无进展生存"},
        {"time": "DFS_time", "event": "DFS_event", "label": "无病生存"},
    ],
    "horizon": {
        "required": True,
        "policy": "评估时点应在验证前预设，并限制在具有足够在险样本和事件的随访区间。",
        "currentExecution": "评估时点由训练集事件时间分位点锁定；time-AUC、单时点 Brier、校准与 DCA 使用训练集删失 Kaplan-Meier 的 IPCW 权重。",
    },
    "censoring": {
        "required": True,
        "policy": "报告随访分布、删失比例和非信息删失假设；不得把失访默认为无事件。",
        "currentExecution": "当前 Cox/KM 支持右删失；尚未输出专门的删失机制诊断。",
    },
    "competingRisk": {
        "requiredDecision": True,
        "policy": "存在竞争事件时必须预先声明目标估计量，并选择专门的竞争风险分析。",
        "currentExecution": "not_implemented",
        "guard": "当前流程不执行 Fine-Gray 或原因别风险模型，不得把竞争风险结果标记为已完成。",
    },
    "metrics": [
        {"id": "c_index", "label": "C-index", "role": "primary", "currentExecution": "implemented"},
        {
            "id": "time_auc",
            "label": "时间依赖 AUC",
            "role": "discrimination",
            "currentExecution": "implemented_cumulative_dynamic_ipcw_training_km",
        },
        {
            "id": "ibs",
            "label": "Integrated Brier Score (IBS)",
            "role": "overall_accuracy",
            "currentExecution": "not_implemented",
        },
        {
            "id": "calibration",
            "label": "时间点校准",
            "role": "calibration",
            "currentExecution": "conditional_landmark_ipcw_training_km",
        },
        {
            "id": "dca",
            "label": "Decision Curve Analysis (DCA)",
            "role": "clinical_utility",
            "currentExecution": "conditional_landmark_ipcw_training_km",
        },
    ],
}


CLASSIFICATION_OUTCOME_CONTRACT: Dict[str, object] = {
    "schema": "huangsir.radiomics.outcome_contract.classification.v1",
    "taskId": "classification",
    "outcomeType": "categorical",
    "referenceStandard": {
        "required": True,
        "policy": "在任何训练前锁定参考标准、判定窗口、盲法和不确定病例处理规则。",
        "currentExecution": "系统读取研究者提供的标签列，不独立核验参考标准或 adjudication。",
    },
    "classBalance": {
        "required": True,
        "policy": "分别报告开发集和验证集的类别数与患病率；重采样或类别权重只能在训练折内拟合。",
        "currentExecution": "预检确认至少两个类别；模型使用平衡类别权重，但尚无独立的类别漂移报告。",
    },
    "thresholdLock": {
        "required": True,
        "policy": "二分类阈值必须仅由训练数据或预设临床规则确定，并在外部验证前锁定。",
        "currentExecution": "分层留出时仅用训练集 Youden 指标锁定阈值并落盘 thresholdSource；小样本 OOF 使用预设 0.5，验证折不参与调阈值。",
    },
    "metrics": [
        {"id": "auroc", "label": "AUROC", "role": "primary_discrimination", "currentExecution": "implemented"},
        {
            "id": "auprc",
            "label": "AUPRC",
            "role": "imbalance_sensitive_discrimination",
            "currentExecution": "implemented_binary_only",
        },
        {
            "id": "sensitivity",
            "label": "Sensitivity",
            "role": "threshold_metric",
            "currentExecution": "implemented_binary_only",
        },
        {
            "id": "specificity",
            "label": "Specificity",
            "role": "threshold_metric",
            "currentExecution": "implemented_binary_only",
        },
        {
            "id": "ppv",
            "label": "Positive Predictive Value (PPV)",
            "role": "threshold_metric",
            "currentExecution": "implemented_binary_only",
        },
        {
            "id": "npv",
            "label": "Negative Predictive Value (NPV)",
            "role": "threshold_metric",
            "currentExecution": "implemented_binary_only",
        },
        {
            "id": "calibration",
            "label": "Calibration",
            "role": "calibration",
            "currentExecution": "implemented_binary_only",
        },
        {
            "id": "dca",
            "label": "Decision Curve Analysis (DCA)",
            "role": "clinical_utility",
            "currentExecution": "implemented_binary_only",
        },
    ],
}


TASK_PROTOCOL_TEXT = {
    "survival": {
        "captionSuffix": (
            "生存结局须预先锁定 time-zero、time/event 对和评估时点；"
            "IBS 或竞争风险方法未接入时必须明确标记为未执行。"
        ),
        "chips": ["Time-zero 锁定", "C-index 主指标", "删失/竞争风险门"],
        "primaryMetric": "c_index",
        "stratificationTarget": "event_indicator",
        "qualityRequirements": [
            "time-zero、时间单位和主要 time/event 对在特征提取前锁定",
            "评估 horizon 在查看验证结果前锁定，并核对在险样本与事件数",
            "报告删失比例、随访分布和非信息删失假设",
            "竞争事件存在时不得按普通右删失直接解释",
            "C-index、time-AUC、IBS、校准和 DCA 分别标记已执行、条件执行或未执行",
        ],
    },
    "classification": {
        "captionSuffix": (
            "分类结局须预先锁定参考标准、类别分布和决策阈值；"
            "AUROC、AUPRC、阈值指标、校准与 DCA 必须绑定同一评估队列。"
        ),
        "chips": ["参考标准锁定", "AUROC 主指标", "类别/阈值门"],
        "primaryMetric": "auroc",
        "stratificationTarget": "class_label",
        "qualityRequirements": [
            "参考标准、判定窗口、盲法和不确定标签处理在训练前锁定",
            "分别报告开发集与验证集类别数、患病率和缺失标签",
            "重采样、类别权重和特征选择只在训练折内拟合",
            "二分类阈值仅由训练数据或预设临床规则确定，验证集不得反向调阈值",
            "AUROC、AUPRC、敏感度、特异度、PPV、NPV、校准和 DCA 分别标记已执行或未执行",
        ],
    },
}


def task_protocol_contract(task_id: object) -> Dict[str, object]:
    """Return the canonical task-specific fields shared by every protocol."""
    task = _normalize_task_id(task_id)
    outcome_contract = (
        SURVIVAL_OUTCOME_CONTRACT
        if task == "survival"
        else CLASSIFICATION_OUTCOME_CONTRACT
    )
    task_text = TASK_PROTOCOL_TEXT[task]
    quality_requirements = list(task_text["qualityRequirements"])
    outcome_payload = copy.deepcopy(outcome_contract)
    return {
        "taskId": task,
        "outcomeContract": outcome_payload,
        "qualityRequirements": quality_requirements,
        "validation": {
            "taskId": task,
            "primaryMetric": str(task_text["primaryMetric"]),
            "stratificationTarget": str(task_text["stratificationTarget"]),
            "reportingMetrics": [
                str(metric["id"])
                for metric in outcome_contract.get("metrics", [])
                if isinstance(metric, dict) and metric.get("id")
            ],
            "qualityRequirements": list(quality_requirements),
            "outcomeContract": copy.deepcopy(outcome_contract),
        },
    }


def apply_task_protocol_contract(
    protocol: Dict[str, object],
    task_id: object,
    experiment_id: object,
) -> Dict[str, object]:
    """Inject canonical task fields while preserving route-specific settings."""
    contract = task_protocol_contract(task_id)
    protocol["taskId"] = contract["taskId"]
    protocol["experimentId"] = str(experiment_id or "").strip()
    protocol["outcomeContract"] = contract["outcomeContract"]
    protocol["qualityRequirements"] = contract["qualityRequirements"]
    validation = protocol.get("validation", {})
    if not isinstance(validation, dict):
        validation = {}
        protocol["validation"] = validation
    validation.update(copy.deepcopy(contract["validation"]))
    return protocol


def validate_task_protocol_contract(
    protocol: Dict[str, object],
    task_id: object,
    experiment_id: object,
) -> None:
    """Fail closed when locked task fields in a persisted protocol were altered."""
    task = _normalize_task_id(task_id)
    route = str(experiment_id or "").strip()
    expected = task_protocol_contract(task)
    if protocol.get("taskId") != task:
        raise PipelineInputError("研究方案内层任务与当前任务不一致。")
    if protocol.get("experimentId") != route:
        raise PipelineInputError("研究方案内层实验路线与当前路线不一致。")
    for field in ("outcomeContract", "qualityRequirements"):
        if protocol.get(field) != expected[field]:
            raise PipelineInputError("研究方案任务契约字段不一致：%s。" % field)
    validation = protocol.get("validation")
    if not isinstance(validation, dict):
        raise PipelineInputError("研究方案缺少验证配置。")
    expected_validation = expected["validation"]
    for field in (
        "taskId",
        "primaryMetric",
        "stratificationTarget",
        "reportingMetrics",
        "qualityRequirements",
        "outcomeContract",
    ):
        if validation.get(field) != expected_validation[field]:
            raise PipelineInputError("研究方案验证契约字段不一致：%s。" % field)


PROTOCOLS_BY_ROUTE: Dict[str, List[Dict[str, object]]] = {
    "clinical_radiomics": [
        {
            "id": "rad_reproducible_holdout",
            "label": "可复现标准研究",
            "code": "RAD-REP",
            "tier": "Free",
            "tone": "稳健基线",
            "caption": "分层留出、训练集内筛选与 Bootstrap 置信区间，适合单中心常规课题。",
            "chips": ["Holdout", "Bootstrap", "Leakage Guard"],
            "validation": _validation("adaptive_holdout", outer_folds=1, inner_folds=3, bootstrap=500),
            "reportLevel": "research",
        },
        {
            "id": "rad_multicenter_nested",
            "label": "多中心嵌套验证",
            "code": "RAD-MC",
            "tier": "VIP",
            "tone": "中心校正",
            "caption": "训练折内 ComBat、重复嵌套交叉验证与 Bootstrap，控制中心效应和调参偏倚。",
            "chips": ["ComBat", "Nested CV", "95% CI"],
            "validation": _validation(
                "repeated_nested_cv",
                outer_folds=5,
                inner_folds=3,
                repeats=2,
                bootstrap=1000,
                combat=True,
                harmonize_prefixes=COMMON_RAD_PREFIXES,
            ),
            "reportLevel": "submission",
        },
        {
            "id": "rad_external_center",
            "label": "按中心内部-外部验证",
            "code": "RAD-EXT",
            "tier": "VIP",
            "tone": "泛化检验",
            "caption": "在同一 clinic 数据源内按中心留出（整组）；这属于内部-外部验证，不能替代独立外部队列。",
            "chips": ["Center Holdout", "ComBat", "Calibration"],
            "validation": _validation(
                "external_center",
                outer_folds=5,
                inner_folds=3,
                bootstrap=1000,
                combat=True,
                harmonize_prefixes=COMMON_RAD_PREFIXES,
            ),
            "reportLevel": "submission",
        },
    ],
    "clinical_radiomics_dl": [
        {
            "id": "fusion_transfer_holdout",
            "label": "迁移学习融合基线",
            "code": "FUS-REP",
            "tier": "Free",
            "tone": "双路融合",
            "caption": "临床、Radiomics 与深度特征统一质控，分层留出并给出不确定性。",
            "chips": ["Transfer", "Feature Fusion", "Bootstrap"],
            "validation": _validation("adaptive_holdout", outer_folds=1, inner_folds=3, bootstrap=500),
            "reportLevel": "research",
        },
        {
            "id": "fusion_nested_multicenter",
            "label": "多中心深度融合",
            "code": "FUS-MC",
            "tier": "VIP",
            "tone": "严格验证",
            "caption": "Radiomics/Deep 特征训练折内校正，重复嵌套验证选择融合模型。",
            "chips": ["Nested CV", "ComBat", "Fusion"],
            "validation": _validation(
                "repeated_nested_cv",
                outer_folds=5,
                inner_folds=3,
                repeats=2,
                bootstrap=1000,
                combat=True,
                harmonize_prefixes=COMMON_FUSION_PREFIXES,
            ),
            "reportLevel": "submission",
        },
        {
            "id": "fusion_external_center",
            "label": "按中心留出模型评估",
            "code": "FUS-EXT",
            "tier": "VIP",
            "tone": "迁移泛化",
            "caption": "在同一 clinic 数据源内按中心留出（整组）评估融合模型；独立外部队列需另行提供。",
            "chips": ["Center Holdout", "Center Metrics", "95% CI"],
            "validation": _validation(
                "external_center",
                outer_folds=5,
                inner_folds=3,
                bootstrap=1000,
                combat=True,
                harmonize_prefixes=COMMON_FUSION_PREFIXES,
            ),
            "reportLevel": "submission",
        },
    ],
    "clinical_habitat": [
        {
            "id": "habitat_multik_reproducible",
            "label": "多 K 生境标准研究",
            "code": "HAB-MK",
            "tier": "VIP",
            "tone": "亚区稳定性",
            "caption": "同一版本像素特征图比较 K=2-7；一键默认 K=4，并在训练集内冻结生境表型后输出稳定性与建模结果。",
            "chips": ["K=2-7", "Default K=4", "Versioned Maps", "Bootstrap"],
            "validation": _validation("adaptive_holdout", outer_folds=1, inner_folds=3, bootstrap=500),
            "habitatPlan": "multi_k_stability",
            "requiresHabitatMode": "single_timepoint_traditional",
            "reportLevel": "research",
        },
        {
            "id": "habitat_multicenter_nested",
            "label": "多中心生境验证",
            "code": "HAB-MC",
            "tier": "VIP",
            "tone": "跨中心稳健",
            "caption": "生境特征训练折内 ComBat，重复嵌套验证亚区特征的跨中心泛化。",
            "chips": ["ComBat", "Nested CV", "Subregions"],
            "validation": _validation(
                "repeated_nested_cv",
                outer_folds=5,
                inner_folds=3,
                repeats=2,
                bootstrap=1000,
                combat=True,
                harmonize_prefixes=["habitat__"],
            ),
            "habitatPlan": "multi_k_stability",
            "requiresHabitatMode": "single_timepoint_traditional",
            "reportLevel": "submission",
        },
        {
            "id": "habitat_longitudinal_external",
            "label": "双时点动态生境",
            "code": "HAB-LONG",
            "tier": "VIP",
            "tone": "动态亚区",
            "caption": "配合双时点模式评估亚区迁移、体积变化和 Delta 特征；验证仅为同一数据源内按中心留出。",
            "chips": ["T0/T1", "Delta", "Center Holdout"],
            "validation": _validation(
                "external_center",
                outer_folds=5,
                inner_folds=3,
                bootstrap=1000,
                combat=True,
                harmonize_prefixes=["habitat__"],
            ),
            "habitatPlan": "longitudinal_delta",
            "requiresHabitatMode": "dual_timepoint_delta",
            "reportLevel": "submission",
        },
        {
            "id": "habitat_single_timepoint_free",
            "label": "单时间点生境开放基线",
            "code": "HAB-SINGLE",
            "tier": "Free",
            "tone": "单时点异质性",
            "caption": "单时间点影像与 Mask 从同一版本描述符图重组 K=2-7 生境分区；一键流程默认 K=4，并输出亚区稳定性和建模结果。",
            "chips": ["Single Timepoint", "K=2-7", "Default K=4", "Versioned Maps", "Stability"],
            "validation": _validation(
                "adaptive_holdout",
                outer_folds=1,
                inner_folds=3,
                bootstrap=500,
            ),
            "habitatPlan": "multi_k_stability",
            "requiresHabitatMode": "single_timepoint_traditional",
            "oneClickOnly": True,
            "reportLevel": "research",
        },
    ],
    "clinical_he": [
        {
            "id": "he_resnet50_qc",
            "label": "ResNet50 切片基线",
            "code": "HE-R50",
            "tier": "Free",
            "tone": "开放基线",
            "caption": "组织检测、Macenko 染色归一化、切块和 ImageNet ResNet50 聚合特征。",
            "chips": ["OpenSlide", "Macenko", "ResNet50"],
            "validation": _validation("adaptive_holdout", outer_folds=1, inner_folds=3, bootstrap=500),
            "pathology": {
                "engine": "wsi_foundation",
                "backbone": "resnet50_imagenet",
                "modelId": "torchvision/resnet50",
                "tileSize": 224,
                "targetMagnification": 20,
                "maxTilesPerSlide": 256,
                "stainNormalization": "macenko",
                "pooling": ["mean", "std"],
                "requiresToken": False,
            },
            "reportLevel": "research",
        },
        {
            "id": "he_uni2_foundation",
            "label": "UNI2 病理基础模型",
            "code": "HE-UNI",
            "tier": "VIP",
            "tone": "通用病理表征",
            "caption": "使用 UNI2-h 切片表征，保留模型授权、版本和权重指纹的完整溯源。",
            "chips": ["UNI2-h", "Foundation", "Traceable"],
            "validation": _validation("repeated_nested_cv", outer_folds=5, inner_folds=3, repeats=1, bootstrap=1000),
            "pathology": {
                "engine": "wsi_foundation",
                "backbone": "uni2_h",
                "modelId": "MahmoodLab/UNI2-h",
                "tileSize": 224,
                "targetMagnification": 20,
                "maxTilesPerSlide": 512,
                "stainNormalization": "macenko",
                "pooling": ["mean", "std"],
                "requiresToken": True,
            },
            "reportLevel": "submission",
        },
        {
            "id": "he_conch_foundation",
            "label": "CONCH 视觉语言表征",
            "code": "HE-CONCH",
            "tier": "VIP",
            "tone": "病理语义融合",
            "caption": "CONCH 图像编码器生成切片语义特征，缺少授权或本地权重时阻止正式运行。",
            "chips": ["CONCH", "Vision-Language", "Gated"],
            "validation": _validation("repeated_nested_cv", outer_folds=5, inner_folds=3, repeats=1, bootstrap=1000),
            "pathology": {
                "engine": "wsi_foundation",
                "backbone": "conch",
                "modelId": "MahmoodLab/CONCH",
                "tileSize": 224,
                "targetMagnification": 20,
                "maxTilesPerSlide": 512,
                "stainNormalization": "macenko",
                "pooling": ["mean", "std"],
                "requiresToken": True,
            },
            "reportLevel": "submission",
        },
        {
            "id": "he_virchow2_foundation",
            "label": "Virchow2 高容量表征",
            "code": "HE-VIR2",
            "tier": "VIP",
            "tone": "大模型病理",
            "caption": "Virchow2 特征、切片质量图和模型资产审计；验证仅为同一 clinic 数据源内按中心留出，独立外部队列需另行提供。",
            "chips": ["Virchow2", "WSI QC", "Asset Audit"],
            "validation": _validation("external_center", outer_folds=5, inner_folds=3, bootstrap=1000),
            "pathology": {
                "engine": "wsi_foundation",
                "backbone": "virchow2",
                "modelId": "paige-ai/Virchow2",
                "tileSize": 224,
                "targetMagnification": 20,
                "maxTilesPerSlide": 512,
                "stainNormalization": "macenko",
                "pooling": ["mean", "std"],
                "requiresToken": True,
            },
            "reportLevel": "submission",
        },
        {
            "id": "he_handcrafted_pathomics",
            "label": "传统 HE 病理组学基线",
            "code": "HE-PATH",
            "tier": "Free",
            "tone": "非深度学习",
            "caption": (
                "不运行神经网络；从 H&E 全切片缩略图提取组织面积、颜色、"
                "染色、灰度纹理和边缘统计，形成可审计的患者级病理组学特征。"
            ),
            "chips": ["Pathomics", "Color + Texture", "No Deep Learning"],
            "validation": _validation(
                "adaptive_holdout",
                outer_folds=1,
                inner_folds=3,
                bootstrap=500,
            ),
            "pathology": {
                "engine": "handcrafted_pathomics",
                "algorithmVersion": "thumbnail_color_texture_v1",
                "thumbnailMaxSide": 1200,
                "grayLevels": 16,
                "minTissuePixels": 256,
                "stainNormalization": "none",
                "featureFamilies": [
                    "tissue_morphology",
                    "rgb_distribution",
                    "hed_stain",
                    "grayscale_texture",
                    "edge_structure",
                ],
            },
            "oneClickOnly": True,
            "reportLevel": "research",
        },
    ],
    "clinical_report": [
        {
            "id": "report_rules_tfidf",
            "label": "结构化报告基线",
            "code": "RPT-HASH",
            "tier": "Free",
            "tone": "可解释文本",
            "caption": "章节、否定、时间、测量值与无状态字符哈希共同表征，不预拟合全队列词表。",
            "chips": ["Negation", "Timeline", "Hashing"],
            "validation": _validation("adaptive_holdout", outer_folds=1, inner_folds=3, bootstrap=500),
            "reportNlp": {"engine": "rules_hashing", "baselineDimensions": 96, "longitudinal": False, "extractEntities": True, "extractMeasurements": True},
            "reportLevel": "research",
        },
        {
            "id": "report_bioclinicalbert",
            "label": "BioClinicalBERT 语义",
            "code": "RPT-BCB",
            "tier": "VIP",
            "tone": "英文临床语义",
            "caption": "医学实体与否定规则叠加 BioClinicalBERT embedding，适合英文病历和报告。",
            "chips": ["BioClinicalBERT", "NER", "Embedding"],
            "validation": _validation("repeated_nested_cv", outer_folds=5, inner_folds=3, repeats=1, bootstrap=1000),
            "reportNlp": {
                "engine": "transformer",
                "modelId": "emilyalsentzer/Bio_ClinicalBERT",
                "baselineDimensions": 96,
                "maxLength": 512,
                "chunkStride": 64,
                "longitudinal": False,
            },
            "reportLevel": "submission",
        },
        {
            "id": "report_chinese_medical_embedding",
            "label": "中文医学语义",
            "code": "RPT-ZH",
            "tier": "VIP",
            "tone": "中文病历",
            "caption": "中文医学词典、否定与时间线叠加中文句向量模型，面向中文影像报告。",
            "chips": ["Chinese", "Medical Terms", "Embedding"],
            "validation": _validation("repeated_nested_cv", outer_folds=5, inner_folds=3, repeats=1, bootstrap=1000),
            "reportNlp": {
                "engine": "transformer",
                "modelId": "shibing624/text2vec-base-chinese",
                "baselineDimensions": 96,
                "maxLength": 512,
                "chunkStride": 64,
                "longitudinal": False,
            },
            "reportLevel": "submission",
        },
        {
            "id": "report_longitudinal_timeline",
            "label": "纵向病程时间线",
            "code": "RPT-LONG",
            "tier": "VIP",
            "tone": "病程演化",
            "caption": "按报告日期重建 time-zero 前病程时间线；验证仅为同一 clinic 数据源内按中心留出，独立外部队列需另行提供。",
            "chips": ["Longitudinal", "Delta", "Evidence"],
            "validation": _validation("external_center", outer_folds=5, inner_folds=3, bootstrap=1000),
            "reportNlp": {
                "engine": "transformer",
                "modelId": "shibing624/text2vec-base-chinese",
                "baselineDimensions": 96,
                "maxLength": 512,
                "chunkStride": 64,
                "longitudinal": True,
            },
            "reportLevel": "submission",
        },
    ],
    "digital_twin": [
        {
            "id": "twin_missing_aware_similarity",
            "label": "缺失感知相似网络",
            "code": "TWN-SIM",
            "tier": "VIP",
            "tone": "患者邻域",
            "caption": "按模态标准化、显式编码缺失，构建患者近邻网络和个体相似病例。",
            "chips": ["Missing-aware", "kNN Graph", "Neighbors"],
            "validation": _validation("adaptive_holdout", outer_folds=1, inner_folds=3, bootstrap=500),
            "digitalTwin": {"maturityLevel": "L1", "modules": ["missing_aware_fusion", "patient_similarity"], "neighbors": 8},
            "reportLevel": "research",
        },
        {
            "id": "twin_longitudinal_trajectory",
            "label": "纵向轨迹孪生",
            "code": "TWN-LONG",
            "tier": "VIP",
            "tone": "状态演化",
            "caption": "聚合多时点模态，刻画患者状态轨迹、变化速度和相似轨迹亚群。",
            "chips": ["Trajectory", "Delta", "Phenotype"],
            "validation": _validation("repeated_nested_cv", outer_folds=5, inner_folds=3, repeats=1, bootstrap=1000),
            "digitalTwin": {"maturityLevel": "L2", "modules": ["missing_aware_fusion", "patient_similarity", "longitudinal_trajectory"], "neighbors": 8},
            "reportLevel": "submission",
        },
        {
            "id": "twin_individual_calibration",
            "label": "个体校准回测孪生",
            "code": "TWN-CAL",
            "tier": "VIP",
            "tone": "独立时点回测",
            "caption": "使用前序时点拟合个体轨迹，在末次独立时点回测并量化校准与不确定性。",
            "chips": ["Calibration", "Last-visit Holdout", "Uncertainty"],
            "validation": _validation("repeated_nested_cv", outer_folds=5, inner_folds=3, repeats=1, bootstrap=1000),
            "digitalTwin": {
                "maturityLevel": "L3",
                "modules": ["missing_aware_fusion", "patient_similarity", "longitudinal_trajectory", "individual_calibration_backtest"],
                "neighbors": 8,
                "uncertaintyBootstrap": 1000,
            },
            "reportLevel": "submission",
        },
        {
            "id": "twin_counterfactual_response",
            "label": "反事实疗效孪生",
            "code": "TWN-CF",
            "tier": "VIP",
            "tone": "因果响应",
            "caption": "二分类结局可在严格治疗合同与重叠诊断下执行交叉拟合 AIPW；生存结局在预声明 horizon 与折内 IPCW 实现前 fail closed。本协议仅在同一 clinic 数据源内按中心留出，属于内部-外部验证，不能称为独立外部验证；观察性结果也不等于因果证据。",
            "chips": ["AIPW", "Counterfactual", "Positivity"],
            "validation": _validation("external_center", outer_folds=5, inner_folds=3, bootstrap=1000),
            "digitalTwin": {
                "maturityLevel": "L4",
                "modules": ["missing_aware_fusion", "patient_similarity", "longitudinal_trajectory", "individual_calibration_backtest", "counterfactual_aipw"],
                "neighbors": 8,
                "causalEstimator": "cross_fitted_aipw",
                "pretreatmentCovariates": [],
            },
            "reportLevel": "submission",
        },
    ],
}


# These historical template identities remain in the registry so that audit
# records stay interpretable, but they are not selectable or executable as a
# locked Guided/public protocol.  L4 AIPW requires the explicit treatment,
# effect-direction, and pre-treatment-covariate contract collected by the
# expert parameter lab.
EXPERT_ONLY_PROTOCOL_IDS = frozenset(["twin_counterfactual_response"])


def protocols_for_route(experiment_id: str, task_id: str = "survival") -> List[Dict[str, object]]:
    route = str(experiment_id or "").strip()
    if route not in PROTOCOLS_BY_ROUTE:
        raise PipelineInputError(f"未知实验路线，无法读取研究方案：{route}")
    task = _normalize_task_id(task_id)
    result = copy.deepcopy(PROTOCOLS_BY_ROUTE[route])
    task_text = TASK_PROTOCOL_TEXT[task]
    for item in result:
        apply_task_protocol_contract(item, task, route)
        item["caption"] = "%s。%s" % (
            str(item.get("caption", "")).rstrip("。 "),
            str(task_text["captionSuffix"]),
        )
        item["chips"] = list(item.get("chips", [])) + list(task_text["chips"])
    return result


def default_protocol_id(experiment_id: str, task_id: str = "survival") -> str:
    return str(protocols_for_route(experiment_id, task_id)[0]["id"])


def protocol_by_id(experiment_id: str, protocol_id: str, task_id: str = "survival") -> Dict[str, object]:
    requested_id = str(protocol_id or "").strip()
    if requested_id in EXPERT_ONLY_PROTOCOL_IDS:
        raise PipelineInputError(
            "反事实 AIPW（L4）仅可在专家模式的专家参数实验台中显式配置；"
            "Guided/公共协议不会提供或执行该方案。"
        )
    for protocol in protocols_for_route(experiment_id, task_id):
        if str(protocol.get("id", "")) == requested_id:
            return protocol
    readable = "、".join(str(item["label"]) for item in protocols_for_route(experiment_id, task_id))
    raise PipelineInputError(f"当前路线不支持研究方案 {protocol_id}，可选：{readable}")


def validate_protocol_requirements(
    protocol_config: Dict[str, object],
    *,
    habitat_mode: str = "",
) -> None:
    protocol = protocol_config.get("protocol", {}) if isinstance(protocol_config.get("protocol", {}), dict) else {}
    required_habitat_mode = str(protocol.get("requiresHabitatMode", "") or "")
    if required_habitat_mode and str(habitat_mode or "") != required_habitat_mode:
        readable = "双时间点动态生境" if required_habitat_mode == "dual_timepoint_delta" else "单时间点传统生境"
        raise PipelineInputError(
            f"研究方案“{protocol.get('label', '')}”要求先选择“{readable}”模式；"
            "请在左侧生境模式中保存后再运行。"
        )


def public_protocol_options(experiment_id: str, task_id: str = "survival") -> List[Dict[str, object]]:
    options = []
    for item in protocols_for_route(experiment_id, task_id):
        if str(item.get("id", "")) in EXPERT_ONLY_PROTOCOL_IDS:
            continue
        if bool(item.get("oneClickOnly", False)):
            continue
        options.append(
            {
                "id": item["id"],
                "label": item["label"],
                "code": item["code"],
                "tier": item["tier"],
                "tone": item.get("tone", ""),
                "caption": item.get("caption", ""),
                "chips": list(item.get("chips", [])),
            }
        )
    return options


def build_protocol_config(task_id: str, experiment_id: str, protocol_id: str) -> Dict[str, object]:
    """Build a deterministic protocol payload without touching ``Output``.

    ``savedAt`` is persistence metadata, not part of the scientific protocol.
    Keeping the pure payload stable prevents an otherwise unchanged manual
    preflight from becoming stale on the next Streamlit rerun.
    """

    task = _normalize_task_id(task_id)
    route = str(experiment_id or "").strip()
    protocol = protocol_by_id(route, protocol_id, task)
    return {
        "schema": "huangsir.radiomics.research_protocol.v1",
        "savedAt": "",
        "taskId": task,
        "experimentId": route,
        "protocolId": protocol["id"],
        "protocolLabel": protocol["label"],
        "protocolCode": protocol["code"],
        "tier": protocol["tier"],
        "lockedTemplate": True,
        "protocol": protocol,
    }


def write_protocol_config(
    output_dir: object,
    task_id: str,
    experiment_id: str,
    protocol_id: str,
) -> Dict[str, object]:
    output = Path(str(output_dir))
    output.mkdir(parents=True, exist_ok=True)
    payload = build_protocol_config(task_id, experiment_id, protocol_id)
    payload["savedAt"] = datetime.now().isoformat(timespec="seconds")
    path = output / "research_protocol.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    payload["configPath"] = str(path)
    return payload


def load_protocol_config(
    output_dir: object,
    task_id: str,
    experiment_id: str,
    *,
    create_default: bool = False,
) -> Dict[str, object]:
    task = _normalize_task_id(task_id)
    route = str(experiment_id or "").strip()
    if route not in PROTOCOLS_BY_ROUTE:
        raise PipelineInputError("未知实验路线，无法读取研究方案：%s" % route)
    output = Path(str(output_dir))
    path = output / "research_protocol.json"
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise PipelineInputError(f"研究方案文件损坏：{path}") from exc
        if not isinstance(payload, dict):
            raise PipelineInputError("研究方案 JSON 根节点必须是对象：%s" % path)
        schema = str(payload.get("schema", "") or "")
        supported_schemas = {
            "huangsir.radiomics.research_protocol.v1",
            "huangsir.radiomics.research_protocol.expert.v1",
        }
        if schema not in supported_schemas:
            raise PipelineInputError("研究方案 schema 不受支持：%s" % (schema or "missing"))
        if payload.get("taskId") != task:
            raise PipelineInputError("研究方案与当前任务不一致。")
        if payload.get("experimentId") != route:
            raise PipelineInputError("研究方案与当前实验路线不一致。")
        if schema == "huangsir.radiomics.research_protocol.expert.v1":
            protocol = payload.get("protocol", {})
            if not isinstance(protocol, dict):
                raise PipelineInputError("专家研究方案缺少验证配置。")
            protocol_id = str(payload.get("protocolId", "") or "")
            nested_protocol_id = str(protocol.get("id", "") or "")
            if protocol_id != "expert_custom" or nested_protocol_id != protocol_id:
                raise PipelineInputError("专家研究方案 protocolId 不合法。")
            validate_task_protocol_contract(protocol, task, route)
            payload["configPath"] = str(path)
            return payload
        protocol_id = str(payload.get("protocolId", "") or "")
        protocol = protocol_by_id(route, protocol_id, task)
        payload.update(
            {
                "taskId": task,
                "experimentId": route,
                "protocolId": protocol["id"],
                "protocolLabel": protocol["label"],
                "protocolCode": protocol["code"],
                "tier": protocol["tier"],
                "protocol": protocol,
            }
        )
        payload["configPath"] = str(path)
        return payload
    protocol_id = default_protocol_id(route, task)
    if create_default:
        return write_protocol_config(output, task, route, protocol_id)
    payload = build_protocol_config(task, route, protocol_id)
    payload["configPath"] = str(path)
    payload["implicitDefault"] = True
    return payload
