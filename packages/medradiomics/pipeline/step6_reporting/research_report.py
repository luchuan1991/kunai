from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html
import io
import json
import math
import os
import platform
import re
import stat
import sys
import textwrap
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from medradiomics.pipeline.core.advanced_validation_evidence import validate_advanced_curve_evidence
from medradiomics.pipeline.core.manifest_output_binding import validate_manifest_output_binding
from medradiomics.pipeline.core.protocols import load_protocol_config
from medradiomics.pipeline.core.queue_match import PipelineInputError
from medradiomics.pipeline.core.research_readiness import is_completed_advanced_validation
from medradiomics.pipeline.core.safe_paths import (
    UnsafePathError,
    inspect_path_no_reparse,
    iter_files_no_reparse,
    require_directory_no_reparse,
    require_regular_file_no_reparse,
)
from medradiomics.pipeline.step6_reporting.survival_outcome_contract import (
    build_survival_outcome_contract,
    survival_outcome_rows,
)


SUMMARY_KEYS = [
    ("samples", "纳入样本"),
    ("classCounts", "分类每类样本量"),
    ("events", "结局事件"),
    ("selectedFeatures", "入模特征"),
    ("positiveClass", "二分类正类"),
    ("positiveClassSource", "正类声明来源"),
    ("decisionThreshold", "锁定决策阈值"),
    ("thresholdSource", "决策阈值来源"),
    ("auc", "AUC"),
    ("cIndex", "C-index"),
    ("sensitivity", "敏感度"),
    ("specificity", "特异度"),
    ("logrankP", "Log-rank P"),
    ("validationMode", "验证模式"),
]


POSITIVE_CLASS_SOURCE_LABELS = {
    "explicit_user_input": "用户显式指定（explicit_user_input）",
    "manifest.clinicalSchema.positiveClass": "队列清单显式声明（manifest.clinicalSchema.positiveClass）",
    "manifest.clinicalSchema.positiveLabel": "队列清单显式声明（manifest.clinicalSchema.positiveLabel）",
    "manifest.positiveClass": "队列清单显式声明（manifest.positiveClass）",
    "manifest.positiveLabel": "队列清单显式声明（manifest.positiveLabel）",
    "protocol.analysis.positiveClass": "研究方案显式声明（protocol.analysis.positiveClass）",
    "protocol.analysis.positiveLabel": "研究方案显式声明（protocol.analysis.positiveLabel）",
    "protocol.validation.positiveClass": "验证方案显式声明（protocol.validation.positiveClass）",
    "protocol.validation.positiveLabel": "验证方案显式声明（protocol.validation.positiveLabel）",
    "inferred_0_1": "常规 0/1 标签安全推断（inferred_0_1）",
    "inferred_false_true": "常规 False/True 标签安全推断（inferred_false_true）",
    "inferred_negative_positive": "常规 Negative/Positive 标签安全推断（inferred_negative_positive）",
    "inferred_neg_pos": "常规 Neg/Pos 标签安全推断（inferred_neg_pos）",
    "inferred_阴性_阳性": "常规阴性/阳性标签安全推断（inferred_阴性_阳性）",
}


THRESHOLD_SOURCE_LABELS = {
    "training_youden": "仅训练集 Youden 指标锁定（training_youden）",
    "predefined_0.5": "预设 0.5（predefined_0.5）",
    "not_applicable_multiclass": "不适用（多分类）",
}


FIGURE_KEYS = [
    "cohortFlowPath",
    "tableOnePath",
    "lassoCoefficientPath",
    "lassoCrossValidationPath",
    "featureCorrelationPath",
    "annotatedFeatureClusterPath",
    "rocPath",
    "precisionRecallPath",
    "confusionMatrixPath",
    "kmPath",
    "timeDependentAUCPath",
    "calibrationPath",
    "decisionCurvePath",
    "nomogramPath",
    "modelComparisonPath",
    "radiomicsScoreDistributionPath",
    "radiomicsValidationProbabilityPath",
    "modalityValidationProbabilityPath",
    "shapSummaryPath",
    "shapWaterfallPath",
    "shapForcePath",
    "conformalPredictionPath",
    "deepTrainingCurvePath",
    "deepEmbeddingPath",
    "deepEmbeddingProjectionPath",
    "deepShapExplanationPath",
    "deepAttentionAtlasPath",
    "deepPatchAttributionPath",
    "deepFeatureDiagnosticsPath",
    "deepPredictionConsistencyPath",
    "deepPerformanceDashboardPath",
    "deepPatientExplanationPath",
    "pathologyMilAttentionPath",
    "pathologyTopPatchPath",
    "pathologyEmbeddingPath",
    "pathologyTmeSpatialPath",
    "pathologyLassoPath",
    "pathologyClusterHeatmapPath",
    "pathologyScoreDistributionPath",
    "pathologyScoreWaterfallPath",
    "modelComparisonCalibrationPath",
    "modelComparisonDcaPath",
    "habitatCompositionPath",
    "habitatKSelectionPath",
    "habitatDeltaHeatmapPath",
    "habitatTimepointCompositionPath",
    "coxCoefficientPlotPath",
    "foldPerformancePath",
    "externalValidationPath",
    "externalValidationRocPath",
    "externalValidationKmPath",
    "radiogenomicsAssociationPath",
    "subgroupForestPath",
    "readerStudyPath",
]


FIGURE_LABELS = {
    "cohortFlowPath": "队列纳入与排除流程",
    "tableOnePath": "表 1：基线特征与队列可比性",
    "lassoCoefficientPath": "LASSO 系数收敛路径",
    "lassoCrossValidationPath": "LASSO 内层交叉验证惩罚参数选择",
    "featureCorrelationPath": "入模特征相关性热图",
    "annotatedFeatureClusterPath": "特征层次聚类热图",
    "rocPath": "ROC 与区分度评估",
    "precisionRecallPath": "精确率-召回率与类别不平衡评估",
    "confusionMatrixPath": "锁定阈值下的混淆矩阵",
    "kmPath": "Kaplan-Meier 风险分层",
    "timeDependentAUCPath": "时间依赖 AUC",
    "calibrationPath": "校准评估",
    "decisionCurvePath": "决策曲线与临床净获益",
    "nomogramPath": "模型列线图",
    "modelComparisonPath": "开发集与锁定验证：临床、路线特征与联合模型 ROC、AUC 95% CI 及 DeLong 比较",
    "radiomicsScoreDistributionPath": "次要锁定 holdout 比较模型的 Radiomics 冻结线性 Rad-score 分布（不含标识符）",
    "radiomicsValidationProbabilityPath": "锁定验证 Radiomics 模型预测概率分布（不含标识符）",
    "modalityValidationProbabilityPath": "锁定验证路线特征模型预测概率分布（不含标识符）",
    "shapSummaryPath": "特征贡献与模型解释",
    "shapWaterfallPath": "匿名代表病例 SHAP 瀑布解释",
    "shapForcePath": "匿名代表病例 SHAP 力图解释",
    "conformalPredictionPath": "个体级预测不确定性",
    "deepTrainingCurvePath": "深度模型训练过程",
    "deepEmbeddingPath": "深度特征空间分布",
    "deepEmbeddingProjectionPath": "深度特征独立 UMAP/t-SNE 投影",
    "deepShapExplanationPath": "深度与融合线性模型 SHAP 解释",
    "deepAttentionAtlasPath": "深度模型 CAM / 显著性图谱",
    "deepPatchAttributionPath": "Patch 级模型归因",
    "deepFeatureDiagnosticsPath": "深度特征与可解释性诊断",
    "deepPredictionConsistencyPath": "多模型预测一致性与不确定性",
    "deepPerformanceDashboardPath": "深度模型性能总览",
    "deepPatientExplanationPath": "患者级注意力与 Patch 归因解释",
    "pathologyMilAttentionPath": "MIL 注意力热图",
    "pathologyTopPatchPath": "高注意力 Patch 与病理学家复核",
    "pathologyEmbeddingPath": "病理表征 UMAP / t-SNE 嵌入",
    "pathologyLassoPath": "手工病理组学 LASSO 筛选",
    "pathologyClusterHeatmapPath": "病理组学相关性与聚类热图",
    "pathologyTmeSpatialPath": "TME 细胞空间分布与共定位",
    "pathologyScoreDistributionPath": "Path-score 分类分布",
    "pathologyScoreWaterfallPath": "Path-score 瀑布图",
    "modelComparisonCalibrationPath": "Clinical / Pathology / Fusion 校准比较",
    "modelComparisonDcaPath": "Clinical / Pathology / Fusion 决策曲线比较",
    "habitatCompositionPath": "肿瘤生境组成",
    "habitatKSelectionPath": "生境聚类数量选择",
    "habitatDeltaHeatmapPath": "纵向生境变化热图",
    "habitatTimepointCompositionPath": "各时间点生境组成",
    "coxCoefficientPlotPath": "Cox 模型特征效应",
    "foldPerformancePath": "各验证折性能",
    "externalValidationPath": "独立外部与多中心验证性能",
    "externalValidationRocPath": "外部中心验证 ROC（开发中心以外）",
    "externalValidationKmPath": "外部中心验证 KM 风险分层",
    "radiogenomicsAssociationPath": "患者级匹配 Radiogenomics 关联",
    "subgroupForestPath": "预设亚组与交互检验森林图",
    "readerStudyPath": "真实 Reader study 对比",
}


PUBLICATION_EVIDENCE_MANIFEST = "publication_evidence_manifest.json"
EXTERNAL_VALIDATION_AGGREGATE_EVIDENCE_PATH = (
    "analysis/external_validation_aggregate_evidence.csv"
)
EXTERNAL_VALIDATION_AGGREGATE_EVIDENCE_SCHEMA = (
    "huangsir.radiomics.external_validation_aggregate_evidence.v1"
)
EXTERNAL_VALIDATION_AGGREGATE_EVIDENCE_PRODUCER = (
    "pipeline.step5_advanced_validation.external_validation.v1"
)
EXTERNAL_VALIDATION_AGGREGATE_EVIDENCE_HEADERS = (
    "schema",
    "producer",
    "validationDesign",
    "sourceRelationship",
    "cohortFingerprint",
    "developmentFingerprint",
    "centerFingerprint",
    "centerSampleCount",
    "evaluationMetric",
    "metricEstimate",
    "ci95Lower",
    "ci95Upper",
)

PUBLICATION_DATA_GATE_SPECS = {
    "external_validation": {
        "schema": "huangsir.radiomics.external_validation_evidence.v1",
        "figureKey": "externalValidationPath",
        "title": "独立外部与多中心验证",
        "aggregateEvidencePath": EXTERNAL_VALIDATION_AGGREGATE_EVIDENCE_PATH,
        "aggregateEvidenceSchema": EXTERNAL_VALIDATION_AGGREGATE_EVIDENCE_SCHEMA,
        "allowedFigurePaths": (
            "analysis/external_validation.png",
            "analysis/external_multicenter_performance.png",
        ),
    },
    "radiogenomics": {
        "schema": "huangsir.radiomics.radiogenomics_evidence.v1",
        "figureKey": "radiogenomicsAssociationPath",
        "title": "Radiogenomics 关联",
        "allowedFigurePaths": ("analysis/radiogenomics_association.png",),
    },
    "subgroup": {
        "schema": "huangsir.radiomics.subgroup_evidence.v1",
        "figureKey": "subgroupForestPath",
        "title": "亚组森林图",
        "allowedFigurePaths": ("analysis/subgroup_forest.png",),
    },
    "reader_study": {
        "schema": "huangsir.radiomics.reader_study_evidence.v1",
        "figureKey": "readerStudyPath",
        "title": "Reader study",
        "allowedFigurePaths": ("analysis/reader_study.png",),
    },
}

PUBLICATION_DATA_GATE_FIGURE_KEYS = {
    str(specification["figureKey"])
    for specification in PUBLICATION_DATA_GATE_SPECS.values()
}


PATHOLOGY_RESULT_MANIFEST_SCHEMA = (
    "huangsir.radiomics.pathology_result_manifest.v1"
)
PATHOLOGY_RESULT_MANIFEST_RELATIVE_PATH = (
    "analysis/pathology_result_manifest.json"
)
PATHOLOGY_RESULT_FIGURE_PATHS = {
    "pathologyMilAttentionPath": "analysis/pathology_mil_attention_atlas.png",
    "pathologyTopPatchPath": "analysis/pathology_top_patch_gallery.png",
    "pathologyEmbeddingPath": "analysis/pathology_embedding.png",
    "pathologyTmeSpatialPath": "analysis/pathology_tme_spatial_atlas.png",
    "pathologyLassoPath": "analysis/pathology_lasso_path.png",
    "pathologyClusterHeatmapPath": "analysis/pathology_feature_cluster_heatmap.png",
    "pathologyScoreDistributionPath": "analysis/pathology_score_distribution.png",
    "pathologyScoreWaterfallPath": "analysis/pathology_score_waterfall.png",
    "modelComparisonPath": "analysis/model_comparison.png",
    "modelComparisonCalibrationPath": "analysis/model_comparison_calibration.png",
    "modelComparisonDcaPath": "analysis/model_comparison_dca.png",
    "nomogramPath": "analysis/nomogram.png",
}
PATHOLOGIST_REVIEW_PENDING_WARNING = (
    "病理学家复核状态为 pending；高注意力 Patch 的形态学解释尚未由病理学家确认，"
    "不得表述为已经病理验证。"
)


EXPERIMENT_LABELS = {
    "clinical_radiomics": "临床 + Radiomics",
    "clinical_radiomics_dl": "临床 + Radiomics + Deep Learning",
    "clinical_habitat": "临床 + 生境",
    "clinical_he": "临床 + HE 病理组学",
    "clinical_report": "临床 + 影像报告",
    "digital_twin": "数字孪生",
}


PUBLICATION_ROUTE_PROFILES = {
    "clinical_radiomics": {
        "label": "临床 + Radiomics",
        "featureLabel": "Radiomics 特征",
        "modelFigureLabel": "Radiomics",
        "radiomicsEvidence": True,
    },
    "clinical_radiomics_dl": {
        "label": "临床 + Radiomics + Deep Learning",
        "featureLabel": "Radiomics 与深度特征",
        "modelFigureLabel": "Radiomics + Deep Learning",
        "radiomicsEvidence": True,
    },
    "clinical_habitat": {
        "label": "临床 + 生境",
        "featureLabel": "生境特征",
        "modelFigureLabel": "Habitat",
        "radiomicsEvidence": False,
    },
    "clinical_he": {
        "label": "临床 + HE 病理",
        "featureLabel": "HE 病理特征",
        "modelFigureLabel": "HE pathology",
        "radiomicsEvidence": False,
    },
    "clinical_report": {
        "label": "临床 + 影像报告",
        "featureLabel": "结构化报告特征",
        "modelFigureLabel": "Structured report",
        "radiomicsEvidence": False,
    },
    "digital_twin": {
        "label": "数字孪生",
        "featureLabel": "多模态数字孪生特征",
        "modelFigureLabel": "Digital twin",
        "radiomicsEvidence": False,
    },
}


STANDARD_REPORT_TITLE = "影像组学研究报告"
EXPLORATORY_REPORT_TITLE = "探索性影像组学分析报告（非正式验证）"
EXPLORATORY_REPORT_WARNING = (
    "上游运行已标记为探索性结果；本报告不得表述为正式验证、无泄漏性能、临床可用或可发表结论。"
)


@dataclass(frozen=True)
class ReportFigureSnapshot:
    """Immutable bytes and identity for one current-Output report figure."""

    path: Path
    relative_path: str
    data: bytes
    sha256: str
    size_bytes: int
    identity: Tuple[int, int, int, int, int, int, int]
    suffix: str


@dataclass(frozen=True)
class ReportTableSnapshot:
    """Immutable Table 1 CSV bytes plus their parsed, shared rendering view."""

    path: Path
    relative_path: str
    data: bytes
    sha256: str
    size_bytes: int
    identity: Tuple[int, int, int, int, int, int, int]
    encoding: str
    headers: Tuple[str, ...]
    rows: Tuple[Tuple[str, ...], ...]


def _unique_text_values(value: object) -> List[str]:
    if isinstance(value, (list, tuple, set)):
        candidates = value
    elif value:
        candidates = [value]
    else:
        candidates = []
    result: List[str] = []
    for candidate in candidates:
        text = str(candidate or "").strip()
        if text and text not in result:
            result.append(text)
    return result


def resolve_report_identity(
    manifest: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
) -> Dict[str, object]:
    """Resolve one fail-closed identity shared by every report format.

    A single exploratory source is irreversible: a later payload that happens
    to claim internal/formal validation cannot promote the report again.
    """

    sources = [manifest, base_summary, advanced_summary]
    time_zero_contract = manifest.get("reportTimeZeroContract", {})
    if isinstance(time_zero_contract, dict):
        sources.append(time_zero_contract)
    exploratory = False
    declared_readiness: List[str] = []
    gates: List[str] = []
    warnings: List[str] = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        readiness = str(source.get("researchReadiness", "") or "").strip()
        if readiness and readiness not in declared_readiness:
            declared_readiness.append(readiness)
        eligibility = source.get("formalValidationEligible")
        if eligibility is False or readiness.casefold().startswith("exploratory"):
            exploratory = True
        for gate in _unique_text_values(source.get("readinessGates", [])) + _unique_text_values(
            source.get("readinessGate", "")
        ):
            if gate not in gates:
                gates.append(gate)
        for warning in _unique_text_values(source.get("readinessWarnings", [])):
            if warning not in warnings:
                warnings.append(warning)
    if exploratory:
        if not gates:
            gates.append("exploratory_source_features")
        if EXPLORATORY_REPORT_WARNING not in warnings:
            warnings.append(EXPLORATORY_REPORT_WARNING)
        return {
            "title": EXPLORATORY_REPORT_TITLE,
            "eyebrow": "Exploratory Analysis · Not Formal Validation",
            "reportKind": "exploratory_analysis",
            "researchReadiness": "exploratory_only",
            "formalValidationEligible": False,
            "readinessGate": gates[0],
            "readinessGates": gates,
            "readinessWarnings": warnings,
            "exploratory": True,
        }
    readiness = declared_readiness[0] if declared_readiness else "not_declared"
    return {
        "title": STANDARD_REPORT_TITLE,
        "eyebrow": "Research Evidence Report",
        "reportKind": "research_evidence_report",
        "researchReadiness": readiness,
        # Positive eligibility is a report-level conclusion, not a value that
        # may be OR-promoted from any one sub-stage.  Until a canonical global
        # gate verifies all study conditions, only False propagates and a
        # non-exploratory report remains unassessed (None).
        "formalValidationEligible": None,
        "readinessGate": gates[0] if gates else "",
        "readinessGates": gates,
        "readinessWarnings": warnings,
        "exploratory": False,
    }


def read_json(path: Path) -> Dict[str, object]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def file_digest(path: Path, block_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(block_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def artifact_record(path: Path, root: Path) -> Dict[str, object]:
    try:
        require_regular_file_no_reparse(path, root_value=root)
        stat = path.lstat()
    except UnsafePathError as exc:
        raise PipelineInputError("报告产物路径不安全：%s" % exc) from exc
    relative = str(path.relative_to(root)) if root in path.parents or path == root else str(path)
    record: Dict[str, object] = {
        "path": relative,
        "sizeBytes": int(stat.st_size),
        "modifiedAt": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
        "sha256": "",
        "hashStatus": "metadata_only",
    }
    if stat.st_size <= 128 * 1024 * 1024:
        try:
            record["sha256"] = file_digest(path)
            record["hashStatus"] = "sha256"
        except OSError:
            record["hashStatus"] = "unreadable"
    return record


def collect_artifacts(output_dir: Path) -> List[Dict[str, object]]:
    ignored = {
        "formal_report.html",
        "formal_report.docx",
        "formal_report.pdf",
        "formal_report_summary.json",
        "artifact_manifest.csv",
        "report_provenance.json",
    }
    advanced_summary = read_json(
        output_dir / "advanced_validation" / "advanced_validation_summary.json"
    )
    advanced_ready = is_completed_advanced_validation(advanced_summary)
    records = []
    try:
        paths = sorted(iter_files_no_reparse(output_dir), key=lambda item: str(item).casefold())
    except UnsafePathError as exc:
        raise PipelineInputError("报告输出树不安全：%s" % exc) from exc
    for path in paths:
        try:
            relative_parts = path.relative_to(output_dir).parts
        except ValueError:
            relative_parts = path.parts
        if (
            path.name in ignored
            or "__pycache__" in relative_parts
            or ".pipeline_runtime" in relative_parts
            or (
                len(relative_parts) >= 2
                and relative_parts[0] == "formal_report"
                and relative_parts[1] == "assets"
            )
            or (
                relative_parts
                and relative_parts[0] == "advanced_validation"
                and path.name != "advanced_validation_summary.json"
                and not advanced_ready
            )
        ):
            continue
        records.append(artifact_record(path, output_dir))
    return records


def artifact_hash_coverage(artifacts: Iterable[Dict[str, object]]) -> Dict[str, object]:
    records = list(artifacts)
    def has_sha256(record: Dict[str, object]) -> bool:
        digest = str(record.get("sha256", "") or "").strip().lower()
        return (
            str(record.get("hashStatus", "") or "") == "sha256"
            and len(digest) == 64
            and all(character in "0123456789abcdef" for character in digest)
        )

    hashed = sum(1 for item in records if has_sha256(item))
    metadata_only = sum(1 for item in records if str(item.get("hashStatus", "")) == "metadata_only")
    unverified = max(0, len(records) - hashed - metadata_only)
    if records and hashed == len(records):
        status = "complete_sha256"
    elif records:
        status = "partial"
    else:
        status = "no_artifacts"
    return {
        "status": status,
        "artifactCount": int(len(records)),
        "sha256Count": int(hashed),
        "metadataOnlyCount": int(metadata_only),
        "unverifiedCount": int(unverified),
    }


def _normalized_figure_evidence(value: object) -> List[Dict[str, object]]:
    records = value if isinstance(value, list) else []
    normalized = []
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        path_text = str(record.get("path", "") or "").strip().replace("\\", "/")
        digest = str(record.get("sha256", "") or "").strip().lower()
        try:
            size_bytes = int(record.get("sizeBytes", -1))
        except (TypeError, ValueError):
            continue
        relative = Path(path_text)
        if (
            not path_text
            or relative.is_absolute()
            or bool(relative.drive)
            or ".." in relative.parts
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            or size_bytes <= 0
        ):
            continue
        identity = (path_text.casefold(), digest)
        if identity in seen:
            continue
        seen.add(identity)
        normalized.append(
            {
                "key": str(record.get("key", "") or ""),
                "path": path_text,
                "sha256": digest,
                "sizeBytes": size_bytes,
                "source": str(record.get("source", "") or ""),
                "title": str(record.get("title", "") or ""),
            }
        )
    return normalized


def _normalized_embedded_figure_evidence(value: object) -> Dict[str, List[Dict[str, object]]]:
    mapping = value if isinstance(value, dict) else {}
    return {
        "html": _normalized_figure_evidence(mapping.get("html", [])),
        "docx": _normalized_figure_evidence(mapping.get("docx", [])),
        "pdf": _normalized_figure_evidence(mapping.get("pdf", [])),
    }


def _normalized_table_evidence(value: object) -> List[Dict[str, object]]:
    normalized = _normalized_figure_evidence(value)
    source_records = value if isinstance(value, list) else []
    extras = {}
    for record in source_records:
        if not isinstance(record, dict):
            continue
        identity = (
            str(record.get("path", "") or "").strip().replace("\\", "/").casefold(),
            str(record.get("sha256", "") or "").strip().lower(),
        )
        try:
            column_count = int(record.get("columnCount", 0))
            row_count = int(record.get("rowCount", 0))
        except (TypeError, ValueError):
            continue
        encoding = str(record.get("encoding", "") or "").strip()
        if encoding == "utf-8-sig" and column_count > 0 and row_count >= 0:
            extras[identity] = {
                "encoding": encoding,
                "columnCount": column_count,
                "rowCount": row_count,
            }
    for record in normalized:
        identity = (str(record["path"]).casefold(), str(record["sha256"]))
        if identity in extras:
            record.update(extras[identity])
    return normalized


def _normalized_embedded_table_evidence(value: object) -> Dict[str, List[Dict[str, object]]]:
    mapping = value if isinstance(value, dict) else {}
    return {
        "html": _normalized_table_evidence(mapping.get("html", [])),
        "docx": _normalized_table_evidence(mapping.get("docx", [])),
        "pdf": _normalized_table_evidence(mapping.get("pdf", [])),
    }


def _normalized_report_artifacts(value: object) -> List[Dict[str, object]]:
    records = value if isinstance(value, list) else []
    normalized = []
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        report_format = str(record.get("format", "") or "").strip().lower()
        path_text = str(record.get("path", "") or "").strip().replace("\\", "/")
        digest = str(record.get("sha256", "") or "").strip().lower()
        try:
            size_bytes = int(record.get("sizeBytes", -1))
        except (TypeError, ValueError):
            continue
        relative = Path(path_text)
        if (
            report_format not in {"html", "docx", "pdf"}
            or not path_text
            or relative.is_absolute()
            or bool(relative.drive)
            or ".." in relative.parts
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            or size_bytes <= 0
            or report_format in seen
        ):
            continue
        seen.add(report_format)
        normalized.append(
            {
                "format": report_format,
                "path": path_text,
                "sha256": digest,
                "sizeBytes": size_bytes,
            }
        )
    return normalized


def write_artifact_evidence(
    manifest_file: Path,
    base_output: Path,
    report_dir: Path,
    report_identity_value: Optional[Dict[str, object]] = None,
    figure_snapshots: Optional[List[Dict[str, object]]] = None,
    embedded_figures: Optional[Dict[str, List[Dict[str, object]]]] = None,
    table_snapshots: Optional[List[Dict[str, object]]] = None,
    embedded_tables: Optional[Dict[str, List[Dict[str, object]]]] = None,
    report_artifacts: Optional[List[Dict[str, object]]] = None,
) -> tuple:
    """Write a point-in-time, self-verifiable inventory of final run artifacts.

    Report files and ephemeral runtime bookkeeping are deliberately excluded by
    ``collect_artifacts``.  This helper is also called once more after downstream
    summaries and optional style rendering have completed, so every listed hash
    describes the bytes users actually receive.
    """

    stored_report = read_json(report_dir / "formal_report_summary.json")
    identity = report_identity_value
    if identity is None:
        manifest = read_json(manifest_file)
        base = read_json(base_output / "analysis" / "analysis_summary.json")
        advanced = read_json(base_output / "advanced_validation" / "advanced_validation_summary.json")
        identity = resolve_report_identity(manifest, base, advanced)
        if stored_report:
            # Preserve a prior direct-API downgrade even when its in-memory
            # source summary was never written to the conventional path.
            identity = resolve_report_identity(manifest, identity, stored_report)
    figure_snapshot_evidence = _normalized_figure_evidence(
        figure_snapshots
        if figure_snapshots is not None
        else stored_report.get("figureSnapshots", [])
    )
    embedded_figure_evidence = _normalized_embedded_figure_evidence(
        embedded_figures
        if embedded_figures is not None
        else stored_report.get("embeddedFigures", {})
    )
    table_snapshot_evidence = _normalized_table_evidence(
        table_snapshots
        if table_snapshots is not None
        else stored_report.get("tableSnapshots", [])
    )
    embedded_table_evidence = _normalized_embedded_table_evidence(
        embedded_tables
        if embedded_tables is not None
        else stored_report.get("embeddedTables", {})
    )
    report_artifact_evidence = _normalized_report_artifacts(
        report_artifacts
        if report_artifacts is not None
        else stored_report.get("reportArtifacts", [])
    )
    artifacts = collect_artifacts(base_output)
    hash_coverage = artifact_hash_coverage(artifacts)
    artifact_path = report_dir / "artifact_manifest.csv"
    with artifact_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "sizeBytes", "modifiedAt", "sha256", "hashStatus"])
        writer.writeheader()
        writer.writerows(artifacts)
    provenance = {
        "schema": "huangsir.radiomics.report_provenance.v1",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "pythonVersion": platform.python_version(),
        "pythonImplementation": platform.python_implementation(),
        "platform": platform.platform(),
        "manifestRef": manifest_file.name,
        "protocolRef": "research_protocol.json",
        "artifactCount": int(len(artifacts)),
        "artifacts": artifacts,
        "hashCoverage": hash_coverage,
        "reportTitle": identity.get("title", STANDARD_REPORT_TITLE),
        "reportKind": identity.get("reportKind", "research_evidence_report"),
        "researchReadiness": identity.get("researchReadiness", "not_declared"),
        "formalValidationEligible": identity.get("formalValidationEligible"),
        "readinessGate": identity.get("readinessGate", ""),
        "readinessGates": identity.get("readinessGates", []),
        "readinessWarnings": identity.get("readinessWarnings", []),
        "figureSnapshots": figure_snapshot_evidence,
        "embeddedFigures": embedded_figure_evidence,
        "tableSnapshots": table_snapshot_evidence,
        "embeddedTables": embedded_table_evidence,
        "reportArtifacts": report_artifact_evidence,
    }
    protocol = read_json(base_output / "research_protocol.json")
    provenance["protocolId"] = protocol.get("protocolId", "")
    provenance_path = report_dir / "report_provenance.json"
    write_json(provenance_path, provenance)
    return artifacts, artifact_path, provenance_path


def refresh_report_provenance(
    manifest_path: object,
    output_dir: object,
    report_identity_value: Optional[Dict[str, object]] = None,
    figure_snapshots: Optional[List[Dict[str, object]]] = None,
    embedded_figures: Optional[Dict[str, List[Dict[str, object]]]] = None,
    table_snapshots: Optional[List[Dict[str, object]]] = None,
    embedded_tables: Optional[Dict[str, List[Dict[str, object]]]] = None,
    report_artifacts: Optional[List[Dict[str, object]]] = None,
) -> Dict[str, object]:
    """Refresh report evidence after every mutable pipeline summary is final."""

    manifest_file = Path(str(manifest_path))
    manifest = read_json(manifest_file)
    base_output = Path(str(output_dir))
    validate_manifest_output_binding(
        manifest_file,
        manifest,
        base_output,
        operation="报告 provenance 刷新",
    )
    report_dir = base_output / "formal_report"
    report_dir.mkdir(parents=True, exist_ok=True)
    artifacts, artifact_path, provenance_path = write_artifact_evidence(
        manifest_file,
        base_output,
        report_dir,
        report_identity_value=report_identity_value,
        figure_snapshots=figure_snapshots,
        embedded_figures=embedded_figures,
        table_snapshots=table_snapshots,
        embedded_tables=embedded_tables,
        report_artifacts=report_artifacts,
    )
    return {
        "artifactCount": int(len(artifacts)),
        "artifactManifestPath": str(artifact_path),
        "provenancePath": str(provenance_path),
    }


def value_text(value: object) -> str:
    if value is None or value == "":
        return "未提供"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        numeric = float(value)
        if not math.isfinite(numeric):
            return "不可计算"
        if isinstance(value, int):
            return str(value)
        return f"{numeric:.4f}" if abs(numeric) < 1000 else f"{numeric:,.2f}"
    text = str(value).strip()
    if text.casefold() in {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}:
        return "不可计算"
    return text


def task_label(manifest: Dict[str, object]) -> str:
    return "分类研究" if str(manifest.get("taskId", "")) == "classification" else "生存研究"


def experiment_label(manifest: Dict[str, object]) -> str:
    experiment_id = str(manifest.get("experimentId", "") or "")
    return EXPERIMENT_LABELS.get(experiment_id, "多模态科研分析")


def report_subtitle(manifest: Dict[str, object], protocol: Dict[str, object]) -> str:
    parts = [task_label(manifest), experiment_label(manifest)]
    protocol_label = value_text(protocol.get("label", ""))
    if protocol_label not in {"", "未提供"} and protocol_label not in parts:
        parts.append(protocol_label)
    return " · ".join(parts)


def _append_warning(warnings: List[str], message: str) -> None:
    text = str(message or "").strip()
    if text and text not in warnings:
        warnings.append(text)


def _stat_time_ns(status: os.stat_result, name: str) -> int:
    value = getattr(status, name + "_ns", None)
    if value is not None:
        return int(value)
    return int(float(getattr(status, name, 0.0) or 0.0) * 1000000000)


def _report_figure_identity(status: os.stat_result) -> Tuple[int, int, int, int, int, int, int]:
    return (
        int(getattr(status, "st_dev", 0) or 0),
        int(getattr(status, "st_ino", 0) or 0),
        int(getattr(status, "st_mode", 0) or 0),
        int(getattr(status, "st_size", -1)),
        _stat_time_ns(status, "st_mtime"),
        _stat_time_ns(status, "st_ctime"),
        int(getattr(status, "st_nlink", 1) or 0),
    )


def _safe_current_output_figure(path_value: object, output_dir: Optional[Path]):
    """Return a no-reparse, non-empty figure confined to the current Output."""

    if output_dir is None:
        return None, "缺少当前 Output 上下文"
    root = Path(os.path.abspath(str(output_dir)))
    raw_path = str(path_value or "").strip()
    if not raw_path:
        return None, "登记路径为空"
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = Path(os.path.abspath(str(candidate)))
    try:
        safe_path = require_regular_file_no_reparse(candidate, root_value=root)
        stat_result = safe_path.lstat()
        if stat_result.st_size <= 0:
            return None, "文件为空"
        if int(getattr(stat_result, "st_nlink", 1) or 0) != 1:
            return None, "文件为硬链接，无法证明其属于当前 Output 的独立产物"
    except (OSError, UnsafePathError):
        return None, "未绑定当前 Output、路径不安全或不是普通文件"
    return safe_path, ""


def _snapshot_current_output_figure(path_value: object, output_dir: Optional[Path]):
    """Read one report figure once and bind those bytes to its inspected path."""

    safe_path, issue = _safe_current_output_figure(path_value, output_dir)
    if safe_path is None:
        return None, issue
    root = Path(os.path.abspath(str(output_dir)))
    try:
        before = safe_path.lstat()
        before_identity = _report_figure_identity(before)
        with safe_path.open("rb") as handle:
            opened_before = _report_figure_identity(os.fstat(handle.fileno()))
            if opened_before != before_identity:
                return None, "文件在打开前被替换"
            payload = handle.read()
            opened_after = _report_figure_identity(os.fstat(handle.fileno()))
        if opened_after != opened_before:
            return None, "文件在读取期间发生变化"
        confirmed_path = require_regular_file_no_reparse(safe_path, root_value=root)
        after_identity = _report_figure_identity(confirmed_path.lstat())
    except (OSError, UnsafePathError):
        return None, "文件无法稳定读取或读取期间路径变得不安全"
    if after_identity != before_identity:
        return None, "文件身份在读取期间被替换"
    if len(payload) != int(before.st_size):
        return None, "读取字节数与文件身份不一致"
    try:
        relative = str(safe_path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return None, "文件未绑定当前 Output"
    immutable = bytes(payload)
    return (
        ReportFigureSnapshot(
            path=safe_path,
            relative_path=relative,
            data=immutable,
            sha256=hashlib.sha256(immutable).hexdigest(),
            size_bytes=len(immutable),
            identity=before_identity,
            suffix=safe_path.suffix.lower(),
        ),
        "",
    )


def _normalized_sha256(value: object) -> str:
    digest = str(value or "").strip().lower()
    if len(digest) != 64:
        return ""
    if any(character not in "0123456789abcdef" for character in digest):
        return ""
    return digest


def _pathologist_review_status(profile: Dict[str, object]) -> str:
    candidates = [profile.get("pathologistReviewStatus")]
    for key in ("pathologistReview", "review"):
        detail = profile.get(key)
        if isinstance(detail, dict):
            candidates.append(detail.get("status"))
        else:
            candidates.append(detail)
    evidence_policy = profile.get("evidencePolicy")
    if isinstance(evidence_policy, dict):
        candidates.append(evidence_policy.get("pathologistReviewStatus"))
    for candidate in candidates:
        status = str(candidate or "").strip().casefold()
        if status in {
            "review_pending",
            "pending_review",
            "not_reviewed",
            "not_started",
        }:
            return "pending"
        if status:
            return status
    # Clinical pathology interpretation is never promoted merely because a
    # producer omitted the review field.  Missing review evidence stays pending.
    return "pending"


def _declared_path_matches(
    output_root: Path,
    expected_path: Path,
    declared_value: object,
) -> bool:
    raw_value = str(declared_value or "").strip()
    if not raw_value:
        return False
    candidate = Path(raw_value)
    if not candidate.is_absolute():
        candidate = output_root / candidate
    return os.path.normcase(os.path.abspath(str(candidate))) == os.path.normcase(
        os.path.abspath(str(expected_path))
    )


def pathology_result_contract(
    output_dir: Path,
) -> Dict[str, object]:
    """Load current-run clinical-HE figures through one fail-closed manifest.

    No analysis-summary or filename fallback is permitted.  Each exported
    figure must be declared ``generated`` at its fixed key/path and its
    manifest SHA-256 must match a stable snapshot of the current Output file.
    """

    output_root = Path(os.path.abspath(str(output_dir)))
    warnings: List[str] = []
    manifest_path = output_root / PATHOLOGY_RESULT_MANIFEST_RELATIVE_PATH
    contract: Dict[str, object] = {
        "schema": PATHOLOGY_RESULT_MANIFEST_SCHEMA,
        "manifestPath": str(manifest_path),
        "experimentId": "clinical_he",
        "validManifest": False,
        "pathologistReviewStatus": "pending",
        "figurePaths": {},
        "figures": {},
        "warnings": warnings,
    }
    manifest_snapshot, manifest_issue = _snapshot_current_output_figure(
        PATHOLOGY_RESULT_MANIFEST_RELATIVE_PATH,
        output_root,
    )
    if manifest_snapshot is None:
        _append_warning(
            warnings,
            "临床 + HE 病理结果清单缺失或不安全，已拒绝嵌入病理结果图：{0}。".format(
                manifest_issue or "无法读取当前运行清单"
            ),
        )
        return contract
    try:
        profile = json.loads(manifest_snapshot.data.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError):
        _append_warning(
            warnings,
            "临床 + HE 病理结果清单不是有效 UTF-8 JSON，已拒绝嵌入病理结果图。",
        )
        return contract
    if not isinstance(profile, dict):
        _append_warning(
            warnings,
            "临床 + HE 病理结果清单不是 JSON 对象，已拒绝嵌入病理结果图。",
        )
        return contract
    if (
        str(profile.get("schema", "") or "")
        != PATHOLOGY_RESULT_MANIFEST_SCHEMA
        or str(profile.get("experimentId", "") or "") != "clinical_he"
    ):
        _append_warning(
            warnings,
            "临床 + HE 病理结果清单 schema 或 experimentId 不匹配，已拒绝嵌入病理结果图。",
        )
        return contract
    figures = profile.get("figures")
    if not isinstance(figures, dict):
        _append_warning(
            warnings,
            "临床 + HE 病理结果清单缺少 figures 对象，已拒绝嵌入病理结果图。",
        )
        return contract

    contract["validManifest"] = True
    contract["pathologistReviewStatus"] = _pathologist_review_status(profile)
    figure_paths: Dict[str, object] = {}
    figure_evidence: Dict[str, object] = {}
    for key, relative_path in PATHOLOGY_RESULT_FIGURE_PATHS.items():
        detail = figures.get(key)
        if not isinstance(detail, dict):
            continue
        status = str(detail.get("status", "") or "").strip().casefold()
        if status != "generated":
            continue
        expected_path = output_root / Path(relative_path)
        declared_values = [
            detail.get(name)
            for name in ("path", "relativePath")
            if str(detail.get(name, "") or "").strip()
        ]
        top_level_path = profile.get(key)
        if str(top_level_path or "").strip():
            declared_values.append(top_level_path)
        if not declared_values or any(
            not _declared_path_matches(output_root, expected_path, value)
            for value in declared_values
        ):
            _append_warning(
                warnings,
                "病理结果图“{0}”的清单路径不是固定路径 {1}，已拒绝嵌入。".format(
                    FIGURE_LABELS.get(key, key),
                    relative_path,
                ),
            )
            continue
        manifest_digest = _normalized_sha256(detail.get("sha256"))
        if not manifest_digest:
            _append_warning(
                warnings,
                "病理结果图“{0}”缺少有效 SHA-256，已拒绝嵌入。".format(
                    FIGURE_LABELS.get(key, key)
                ),
            )
            continue
        figure_snapshot, figure_issue = _snapshot_current_output_figure(
            relative_path,
            output_root,
        )
        if figure_snapshot is None or figure_snapshot.sha256 != manifest_digest:
            reason = figure_issue or "当前文件 SHA-256 与清单不一致"
            _append_warning(
                warnings,
                "病理结果图“{0}”未通过当前文件哈希核对，已拒绝嵌入：{1}。".format(
                    FIGURE_LABELS.get(key, key),
                    reason,
                ),
            )
            continue
        figure_paths[key] = relative_path
        figure_evidence[key] = {
            "status": "generated",
            "path": relative_path,
            "sha256": manifest_digest,
            "sizeBytes": int(figure_snapshot.size_bytes),
        }
    contract["figurePaths"] = figure_paths
    contract["figures"] = figure_evidence
    return contract


def bind_pathology_result_figures(
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    output_dir: Path,
) -> Tuple[Dict[str, object], Dict[str, object], Dict[str, object]]:
    """Replace every pathology report pointer with current manifest evidence."""

    bound_base = dict(base_summary) if isinstance(base_summary, dict) else {}
    bound_advanced = (
        dict(advanced_summary) if isinstance(advanced_summary, dict) else {}
    )
    for key in PATHOLOGY_RESULT_FIGURE_PATHS:
        bound_base.pop(key, None)
        bound_advanced.pop(key, None)
    contract = pathology_result_contract(output_dir)
    paths = contract.get("figurePaths", {})
    if isinstance(paths, dict):
        bound_base.update(paths)
    return bound_base, bound_advanced, contract


def _snapshot_bound_to_record(
    snapshot: object,
    record: Dict[str, object],
    output_root: Optional[Path],
) -> bool:
    if not isinstance(snapshot, ReportFigureSnapshot) or output_root is None:
        return False
    root = Path(os.path.abspath(str(output_root)))
    raw_path = str(record.get("path", "") or "").strip()
    if not raw_path:
        return False
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = Path(os.path.abspath(str(candidate)))
    if os.path.normcase(str(candidate)) != os.path.normcase(str(snapshot.path)):
        return False
    try:
        relative = str(snapshot.path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return False
    return bool(
        relative == snapshot.relative_path
        and snapshot.size_bytes > 0
        and snapshot.size_bytes == len(snapshot.data)
        and snapshot.sha256 == hashlib.sha256(snapshot.data).hexdigest()
        and snapshot.suffix == snapshot.path.suffix.lower()
        and int(snapshot.identity[-1]) == 1
    )


def _figure_snapshot_evidence(records: Iterable[Dict[str, object]]) -> List[Dict[str, object]]:
    evidence = []
    for record in records:
        if not isinstance(record, dict):
            continue
        snapshot = record.get("_figureSnapshot")
        if not isinstance(snapshot, ReportFigureSnapshot):
            continue
        evidence.append(
            {
                "key": str(record.get("key", "") or ""),
                "path": snapshot.relative_path,
                "sha256": snapshot.sha256,
                "sizeBytes": int(snapshot.size_bytes),
                "source": str(record.get("source", "") or ""),
                "title": str(record.get("title", "") or ""),
            }
        )
    return evidence


def _snapshot_table_one_csv(
    figure_snapshot: object,
    output_root: Optional[Path],
):
    if not isinstance(figure_snapshot, ReportFigureSnapshot) or output_root is None:
        return None, "Table 1 图像快照或当前 Output 上下文缺失"
    csv_path = figure_snapshot.path.with_suffix(".csv")
    try:
        csv_path.lstat()
    except FileNotFoundError:
        return None, ""
    except OSError:
        return None, "Table 1 sibling CSV 元数据不可读取"
    raw_snapshot, issue = _snapshot_current_output_figure(csv_path, output_root)
    if raw_snapshot is None:
        return None, issue
    try:
        text = raw_snapshot.data.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except (UnicodeError, csv.Error):
        return None, "Table 1 sibling CSV 无法按 UTF-8 CSV 稳定解析"
    if not rows or not rows[0]:
        return None, "Table 1 sibling CSV 没有可渲染表头"
    headers = tuple(value_text(item) for item in rows[0])
    parsed_body = []
    for source_row in rows[1:]:
        row = [value_text(item) for item in source_row]
        if row and row[0].lstrip().startswith("clinic__"):
            indentation = row[0][: len(row[0]) - len(row[0].lstrip())]
            row[0] = indentation + row[0].lstrip()[len("clinic__") :]
        parsed_body.append(tuple(row))
    body = tuple(parsed_body)
    return (
        ReportTableSnapshot(
            path=raw_snapshot.path,
            relative_path=raw_snapshot.relative_path,
            data=raw_snapshot.data,
            sha256=raw_snapshot.sha256,
            size_bytes=raw_snapshot.size_bytes,
            identity=raw_snapshot.identity,
            encoding="utf-8-sig",
            headers=headers,
            rows=body,
        ),
        "",
    )


def _table_snapshot_bound_to_record(
    snapshot: object,
    record: Dict[str, object],
    output_root: Optional[Path],
) -> bool:
    if not isinstance(snapshot, ReportTableSnapshot) or output_root is None:
        return False
    root = Path(os.path.abspath(str(output_root)))
    figure_path = Path(str(record.get("path", "") or ""))
    if not figure_path.is_absolute():
        figure_path = root / figure_path
    expected_path = Path(os.path.abspath(str(figure_path))).with_suffix(".csv")
    if os.path.normcase(str(expected_path)) != os.path.normcase(str(snapshot.path)):
        return False
    try:
        relative = str(snapshot.path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return False
    return bool(
        relative == snapshot.relative_path
        and snapshot.size_bytes > 0
        and snapshot.size_bytes == len(snapshot.data)
        and snapshot.sha256 == hashlib.sha256(snapshot.data).hexdigest()
        and int(snapshot.identity[-1]) == 1
        and bool(snapshot.headers)
    )


def _table_snapshot_evidence(records: Iterable[Dict[str, object]]) -> List[Dict[str, object]]:
    evidence = []
    for record in records:
        if not isinstance(record, dict):
            continue
        snapshot = record.get("_tableSnapshot")
        if not isinstance(snapshot, ReportTableSnapshot):
            continue
        evidence.append(
            {
                "key": str(record.get("key", "") or ""),
                "path": snapshot.relative_path,
                "sha256": snapshot.sha256,
                "sizeBytes": int(snapshot.size_bytes),
                "source": str(record.get("source", "") or ""),
                "title": str(record.get("title", "") or ""),
                "encoding": snapshot.encoding,
                "columnCount": int(len(snapshot.headers)),
                "rowCount": int(len(snapshot.rows)),
            }
        )
    return evidence


def _record_consumed_figure(
    consumed: Optional[List[Dict[str, object]]],
    record: Dict[str, object],
) -> None:
    if consumed is None:
        return
    evidence = _figure_snapshot_evidence([record])
    if not evidence:
        return
    candidate = evidence[0]
    identity = (candidate["path"], candidate["sha256"])
    if any(
        (str(item.get("path", "")), str(item.get("sha256", ""))) == identity
        for item in consumed
        if isinstance(item, dict)
    ):
        return
    consumed.append(candidate)


def _record_consumed_table(
    consumed: Optional[List[Dict[str, object]]],
    record: Dict[str, object],
) -> None:
    if consumed is None:
        return
    evidence = _table_snapshot_evidence([record])
    if not evidence:
        return
    candidate = evidence[0]
    identity = (candidate["path"], candidate["sha256"])
    if any(
        (str(item.get("path", "")), str(item.get("sha256", ""))) == identity
        for item in consumed
        if isinstance(item, dict)
    ):
        return
    consumed.append(candidate)


def _html_figure_data_uri(snapshot: object):
    """Bind validated frozen raster bytes directly into the final HTML hash."""

    if not isinstance(snapshot, ReportFigureSnapshot):
        return None, "图像快照缺失"
    suffix = snapshot.suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
        return None, "HTML 仅允许冻结的 PNG/JPEG/GIF/WebP 图像资产"
    if (
        snapshot.size_bytes <= 0
        or snapshot.size_bytes != len(snapshot.data)
        or snapshot.sha256 != hashlib.sha256(snapshot.data).hexdigest()
    ):
        return None, "HTML 图像快照的大小或 SHA-256 不一致"
    try:
        from PIL import Image as PillowImage

        with PillowImage.open(io.BytesIO(snapshot.data)) as image_value:
            detected_format = str(image_value.format or "").upper()
            dimensions = tuple(image_value.size)
            image_value.verify()
    except Exception:  # noqa: BLE001
        return None, "冻结图像字节无法解码为受支持的 raster 图像"
    expected_formats = {
        ".png": {"PNG"},
        ".jpg": {"JPEG"},
        ".jpeg": {"JPEG"},
        ".gif": {"GIF"},
        ".webp": {"WEBP"},
    }
    if (
        detected_format not in expected_formats[suffix]
        or len(dimensions) != 2
        or int(dimensions[0]) <= 0
        or int(dimensions[1]) <= 0
    ):
        return None, "冻结图像的真实格式、扩展名或尺寸不一致"
    mime_types = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }
    payload = base64.b64encode(snapshot.data).decode("ascii")
    return "data:{0};base64,{1}".format(mime_types[suffix], payload), ""


def _prune_html_figure_assets(
    report_dir: Path,
    keep_paths: Iterable[Path],
    warnings: Optional[List[str]] = None,
) -> None:
    """Remove only stale, content-addressed assets owned by this report."""

    asset_dir = report_dir / "assets"
    if not asset_dir.exists():
        return
    try:
        safe_dir = require_directory_no_reparse(asset_dir)
    except (OSError, UnsafePathError):
        if warnings is not None:
            _append_warning(warnings, "报告图像资产目录不安全，未清理历史内容寻址资产。")
        return
    keep_names = {Path(path).name for path in keep_paths}
    allowed_suffixes = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
    for candidate in safe_dir.iterdir():
        suffix = candidate.suffix.lower()
        name = candidate.name
        digest = candidate.stem[len("figure-") :] if candidate.stem.startswith("figure-") else ""
        if (
            name in keep_names
            or suffix not in allowed_suffixes
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            continue
        try:
            safe_file = require_regular_file_no_reparse(candidate, root_value=safe_dir)
            status = safe_file.lstat()
            if int(getattr(status, "st_nlink", 1) or 0) != 1:
                continue
            safe_file.unlink()
        except (OSError, UnsafePathError):
            if warnings is not None:
                _append_warning(
                    warnings,
                    "历史报告图像资产未能安全清理：{0}。".format(name),
                )


def _report_artifact_evidence(
    output_root: Path,
    paths: Iterable[Tuple[str, Path]],
    warnings: Optional[List[str]] = None,
) -> List[Dict[str, object]]:
    evidence = []
    for report_format, path in paths:
        snapshot, issue = _snapshot_current_output_figure(path, output_root)
        if snapshot is None:
            if warnings is not None:
                _append_warning(
                    warnings,
                    "{0} 交付文件未通过稳定哈希复核：{1}。".format(
                        report_format.upper(),
                        issue,
                    ),
                )
            continue
        evidence.append(
            {
                "format": report_format,
                "path": snapshot.relative_path,
                "sha256": snapshot.sha256,
                "sizeBytes": int(snapshot.size_bytes),
            }
        )
    return evidence


_LINUX_MOUNTINFO_ESCAPES = {
    "\\040": " ",
    "\\011": "\t",
    "\\012": "\n",
    "\\134": "\\",
}


def _decode_linux_mountinfo_path(value: str) -> str:
    """Decode the path escaping defined by Linux ``proc_pid_mountinfo``."""

    decoded = []
    index = 0
    while index < len(value):
        if value[index] != "\\":
            decoded.append(value[index])
            index += 1
            continue
        token = value[index : index + 4]
        replacement = _LINUX_MOUNTINFO_ESCAPES.get(token)
        if replacement is None:
            raise UnsafePathError("Linux mountinfo 包含无法识别的路径转义。")
        decoded.append(replacement)
        index += 4
    return "".join(decoded)


def _publication_lexical_absolute(path: Path) -> Path:
    """Normalize a path without resolving through a link or mount."""

    return Path(os.path.abspath(str(Path(path).expanduser())))


def _publication_mount_points():
    """Return Linux mount points, failing shut when mountinfo is unavailable."""

    if not sys.platform.startswith("linux"):
        return set()
    try:
        with io.open(
            "/proc/self/mountinfo",
            "r",
            encoding="utf-8",
            errors="strict",
        ) as handle:
            lines = list(handle)
    except (OSError, UnicodeError) as exc:
        raise UnsafePathError("无法读取 Linux mountinfo，拒绝清理论文交付包。") from exc

    mount_points = set()
    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.rstrip("\n")
        if not line:
            continue
        fields = line.split()
        if len(fields) < 10 or "-" not in fields[6:]:
            raise UnsafePathError(
                "Linux mountinfo 第 %d 行格式异常，拒绝清理论文交付包。" % line_number
            )
        mount_point = _decode_linux_mountinfo_path(fields[4])
        if not os.path.isabs(mount_point):
            raise UnsafePathError(
                "Linux mountinfo 第 %d 行挂载路径不是绝对路径。" % line_number
            )
        mount_points.add(_publication_lexical_absolute(Path(mount_point)))
    if not mount_points:
        raise UnsafePathError("Linux mountinfo 未提供任何挂载点，拒绝清理论文交付包。")
    return mount_points


def _assert_publication_cleanup_boundary(
    candidate: Path,
    cleanup_root: Path,
    expected_device: int,
    mount_points=None,
):
    """Reject mount/device boundaries from the cleanup root through candidate."""

    absolute_root = _publication_lexical_absolute(cleanup_root)
    absolute_candidate = _publication_lexical_absolute(candidate)
    try:
        relative = absolute_candidate.relative_to(absolute_root)
    except ValueError as exc:
        raise UnsafePathError("论文交付包清理路径越出声明目录：%s" % candidate) from exc

    raw_mount_points = _publication_mount_points() if mount_points is None else mount_points
    normalized_mount_points = {
        _publication_lexical_absolute(Path(str(item))) for item in raw_mount_points
    }
    current = absolute_root
    components = [current]
    for part in relative.parts:
        current = current / part
        components.append(current)

    candidate_status = None
    for current in components:
        current_status = inspect_path_no_reparse(current, root_value=absolute_root)
        current_device = int(getattr(current_status, "st_dev", 0) or 0)
        if current_device != int(expected_device):
            raise UnsafePathError("论文交付包清理路径跨越文件系统边界：%s" % current)
        try:
            is_mount = os.path.ismount(str(current))
        except OSError as exc:
            raise UnsafePathError("无法复核论文交付包挂载边界：%s" % current) from exc
        if current in normalized_mount_points or is_mount:
            raise UnsafePathError("论文交付包清理路径包含挂载点：%s" % current)
        candidate_status = current_status
    return candidate_status


def _cleanup_identity(status: os.stat_result):
    """Return enough lstat identity to detect a path swap before deletion."""

    stable_identity = (
        int(status.st_mode),
        int(getattr(status, "st_dev", 0) or 0),
        int(getattr(status, "st_ino", 0) or 0),
    )
    if stat.S_ISDIR(status.st_mode):
        # Removing a child legitimately changes a parent directory's size and
        # ctime on POSIX.  mode/device/inode plus a fresh no-reparse check is
        # the stable identity needed before the final non-recursive rmdir.
        return stable_identity
    return stable_identity + (
        int(getattr(status, "st_size", 0) or 0),
        int(
            getattr(
                status,
                "st_ctime_ns",
                int(float(getattr(status, "st_ctime", 0.0) or 0.0) * 1000000000),
            )
        ),
    )


def _publication_directory_cleanup_plan(path: Path, report_dir: Path):
    """Validate an owned tree without following links and return a bottom-up plan."""

    require_directory_no_reparse(report_dir)
    report_status = inspect_path_no_reparse(report_dir)
    root_status = inspect_path_no_reparse(path, root_value=report_dir)
    if not stat.S_ISDIR(root_status.st_mode):
        raise UnsafePathError("论文交付包历史路径不是普通目录：%s" % path)
    root_device = int(getattr(root_status, "st_dev", 0) or 0)
    if root_device != int(getattr(report_status, "st_dev", 0) or 0):
        raise UnsafePathError("论文交付包历史路径跨越文件系统边界：%s" % path)
    _assert_publication_cleanup_boundary(path, path, root_device)
    plan = []

    def scan(current: Path) -> None:
        # Reload mountinfo for every directory.  This catches a same-device
        # bind mount before os.scandir can enumerate its external contents.
        current_status = _assert_publication_cleanup_boundary(
            current,
            path,
            root_device,
        )
        if not stat.S_ISDIR(current_status.st_mode):
            raise UnsafePathError("论文交付包目录项不是普通目录：%s" % current)
        try:
            with os.scandir(str(current)) as entries:
                children = sorted(
                    (current / entry.name for entry in entries),
                    key=lambda item: str(item).casefold(),
                )
        except OSError as exc:
            raise UnsafePathError("无法枚举论文交付包历史目录：%s" % current) from exc
        for child in children:
            # Check each child against a fresh mount table before recursing or
            # recording it in a deletion plan.  st_dev also catches ordinary
            # cross-filesystem mounts; mountinfo catches same-device binds.
            child_status = _assert_publication_cleanup_boundary(
                child,
                path,
                root_device,
            )
            if stat.S_ISDIR(child_status.st_mode):
                scan(child)
                plan.append((child, "directory", _cleanup_identity(child_status)))
            elif stat.S_ISREG(child_status.st_mode):
                plan.append((child, "file", _cleanup_identity(child_status)))
            else:
                raise UnsafePathError("论文交付包含非普通目录项：%s" % child)

    scan(path)
    plan.append((path, "directory", _cleanup_identity(root_status)))
    return plan


def _execute_publication_cleanup_plan(plan, report_dir: Path) -> None:
    """Delete only a stable plan after a full and per-object boundary recheck."""

    if not plan:
        raise UnsafePathError("论文交付包清理计划为空，拒绝执行。")
    cleanup_root = Path(plan[-1][0])
    expected_root_identity = plan[-1][2]
    expected_device = int(expected_root_identity[1])
    report_status = inspect_path_no_reparse(report_dir)
    if expected_device != int(getattr(report_status, "st_dev", 0) or 0):
        raise UnsafePathError("论文交付包清理根目录跨越文件系统边界：%s" % cleanup_root)

    def validate(target, kind, expected_identity, mount_points=None):
        current_status = _assert_publication_cleanup_boundary(
            target,
            cleanup_root,
            expected_device,
            mount_points=mount_points,
        )
        if _cleanup_identity(current_status) != expected_identity:
            raise UnsafePathError("论文交付包历史路径在清理前发生变化：%s" % target)
        if kind == "file" and not stat.S_ISREG(current_status.st_mode):
            raise UnsafePathError("论文交付包历史路径类型发生变化：%s" % target)
        if kind == "directory" and not stat.S_ISDIR(current_status.st_mode):
            raise UnsafePathError("论文交付包历史路径类型发生变化：%s" % target)
        if kind not in {"file", "directory"}:
            raise UnsafePathError("论文交付包清理计划包含未知类型：%s" % target)
        return current_status

    # Detect a mount introduced after planning before deleting even an
    # unrelated ordinary file.  A second fresh check immediately precedes
    # every unlink/rmdir to catch later changes as well.
    execution_mount_points = _publication_mount_points()
    for target, kind, expected_identity in plan:
        validate(target, kind, expected_identity, mount_points=execution_mount_points)

    for target, kind, expected_identity in plan:
        current_status = validate(target, kind, expected_identity)
        if kind == "file":
            target.unlink()
        elif kind == "directory":
            # rmdir never traverses a directory (or a junction swapped in after
            # the lstat check); a non-empty/raced directory therefore fails shut.
            target.rmdir()


def _remove_owned_publication_path(path: Path, report_dir: Path, directory: bool = False) -> None:
    """Remove only a known publication-package path after no-reparse checks."""

    try:
        path.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise PipelineInputError("论文交付包历史路径无法检查：%s" % path.name) from exc
    try:
        if directory:
            plan = _publication_directory_cleanup_plan(path, report_dir)
            _execute_publication_cleanup_plan(plan, report_dir)
        else:
            safe_file = require_regular_file_no_reparse(path, root_value=report_dir)
            before = _cleanup_identity(safe_file.lstat())
            after = inspect_path_no_reparse(safe_file, root_value=report_dir)
            if _cleanup_identity(after) != before:
                raise UnsafePathError("论文交付包历史文件在清理前发生变化：%s" % path)
            path.unlink()
    except (OSError, UnsafePathError) as exc:
        raise PipelineInputError("论文交付包历史路径不安全，拒绝覆盖：%s" % path.name) from exc


def _clear_publication_outputs(report_dir: Path) -> None:
    for path, is_directory in (
        (report_dir / "publication_package.tmp", True),
        (report_dir / "publication_package", True),
        (report_dir / "publication_results.zip.tmp", False),
        (report_dir / "publication_results.zip", False),
    ):
        _remove_owned_publication_path(path, report_dir, directory=is_directory)


def _publication_scalar(value: object) -> str:
    safe_value = _publication_safe_method_value(value)
    text = value_text(safe_value)
    return "未记录" if text in {"未提供", ""} else text


def _publication_route_profile(manifest: Dict[str, object]) -> Dict[str, object]:
    """Return presentation-only route metadata without inferring execution."""

    raw_experiment_id = str(manifest.get("experimentId", "") or "").strip()
    experiment_id = (
        raw_experiment_id
        if raw_experiment_id in PUBLICATION_ROUTE_PROFILES
        else ""
    )
    configured = PUBLICATION_ROUTE_PROFILES.get(experiment_id)
    if configured is not None:
        return dict(configured)
    return {
        "label": "未记录路线",
        "featureLabel": "本路线特征",
        "modelFigureLabel": "",
        "radiomicsEvidence": False,
    }


def _publication_mapping(value: object) -> Dict[str, object]:
    return value if isinstance(value, dict) else {}


def _publication_first(mapping: object, *keys: str):
    source = _publication_mapping(mapping)
    for key in keys:
        value = source.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def _publication_list_text(value: object):
    if value in (None, "", [], {}):
        return None
    if isinstance(value, dict):
        values = sorted(str(key) for key in value)
    elif isinstance(value, (list, tuple, set)):
        values = [str(item) for item in value]
    else:
        return value
    return "、".join(item for item in values if item) or None


def _publication_runtime_evidence(base_output: Path) -> Dict[str, object]:
    """Load only known runtime summaries as stable, path-bound snapshots.

    The summaries may themselves contain patient previews or absolute paths.
    Callers therefore must continue to use an explicit scalar allow-list rather
    than serialising a summary wholesale into the publication package.
    """

    evidence: Dict[str, object] = {}
    for key, filename, schemas in (
        ("featureSummary", "feature_extraction_summary.json", ()),
        ("featureParameters", "feature_extraction_parameters.json", ()),
        (
            "deepFeatureSummary",
            "deep_feature_summary.json",
            ("huangsir.radiomics.deep_feature_summary.v2",),
        ),
        (
            "deepTrainingSummary",
            "deep_training/deep_training_summary.json",
            (
                "huangsir.radiomics.deep_training_summary.v1",
                "huangsir.radiomics.deep_training_summary.v2",
            ),
        ),
        (
            "habitatSummary",
            "habitat_feature_summary.json",
            ("huangsir.radiomics.habitat_feature_summary.v2",),
        ),
        (
            "heSummary",
            "he_feature_summary.json",
            ("huangsir.radiomics.he_feature_summary.v1",),
        ),
        (
            "reportSummary",
            "report_feature_summary.json",
            ("huangsir.radiomics.report_feature_summary.v1",),
        ),
        (
            "twinSummary",
            "twin_feature_summary.json",
            ("huangsir.radiomics.twin_feature_summary.v1",),
        ),
    ):
        snapshot, _ = _snapshot_current_output_figure(base_output / filename, base_output)
        if snapshot is None or snapshot.size_bytes > 5 * 1024 * 1024:
            continue
        try:
            payload = json.loads(snapshot.data.decode("utf-8-sig"))
        except (UnicodeError, json.JSONDecodeError):
            continue
        if (
            isinstance(payload, dict)
            and (
                not schemas
                or str(payload.get("schema", "") or "") in schemas
            )
        ):
            evidence[key] = payload
            evidence[key + "Sha256"] = snapshot.sha256
    return evidence


def _publication_safe_method_value(value: object):
    """Return a path-free scalar/list value suitable for Methods output."""

    if value in (None, "", [], {}):
        return None
    if isinstance(value, dict):
        return None
    if isinstance(value, (list, tuple, set)):
        safe_items = []
        for item in value:
            if isinstance(item, (dict, list, tuple, set)):
                return None
            text = str(item).strip()
            if (
                not _publication_cell_is_safe(text)
                or _publication_method_value_looks_like_relative_path(text)
            ):
                return None
            safe_items.append(text)
        return "、".join(safe_items) if safe_items else None
    text = str(value).strip()
    return (
        value
        if _publication_cell_is_safe(text)
        and not _publication_method_value_looks_like_relative_path(text)
        else None
    )


def _publication_method_value_looks_like_relative_path(value: object) -> bool:
    """Reject path-shaped Methods metadata, including extensionless paths.

    Methods values are copied from several allow-listed runtime summaries.  A
    relative path such as ``analysis/private_run`` does not trip absolute-path
    checks and must not be transcribed.  A plain numeric ratio remains usable
    as a scientific setting rather than being mistaken for a path.
    """

    text = str(value or "").strip()
    if "\\" in text:
        return True
    if "/" not in text:
        return False
    if text in {
        "torchvision/resnet50",
        "MahmoodLab/UNI2-h",
        "MahmoodLab/CONCH",
        "paige-ai/Virchow2",
        "emilyalsentzer/Bio_ClinicalBERT",
        "shibing624/text2vec-base-chinese",
    }:
        # Product protocols expose these fixed, namespaced model identifiers;
        # arbitrary slash-containing metadata remains rejected below.
        return False
    return re.fullmatch(
        r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)/[+-]?(?:\d+(?:\.\d*)?|\.\d+)",
        text,
    ) is None


PUBLICATION_PARALLELISM_METHOD_KEYS = (
    "schema",
    "configuredWorkerCount",
    "effectiveWorkerCount",
    "workerCount",
    "source",
    "reason",
    "parallelUsed",
    "backend",
    "scope",
    "nativeThreadsPerWorker",
    "orderContract",
    "taskCount",
    "cpuWorkerLimit",
    "memoryWorkerLimit",
    "memoryCapacitySufficient",
    "thumbnailWorkerLimit",
    "thumbnailMaxSide",
    "memoryPerWorkerBytes",
    "availableMemoryBytes",
    "taskTimeoutSeconds",
    "memoryBudgetPerWorkerMb",
)


def _publication_parallelism_method_fields(
    label_prefix: str,
    runtime_summary: object,
) -> List[Tuple[str, object]]:
    """Transcribe a recorded execution contract through a strict allow-list.

    Parallelism summaries can also contain runtime diagnostics that are not
    suitable for a publication handoff.  Only known, path-free scalar values
    are copied, and absent fields are not reconstructed from legacy worker
    counts or from byte-level memory estimates.
    """

    summary = _publication_mapping(runtime_summary)
    parallelism = _publication_mapping(summary.get("parallelism"))
    fields: List[Tuple[str, object]] = []
    for key in PUBLICATION_PARALLELISM_METHOD_KEYS:
        if key not in parallelism:
            continue
        safe_value = _publication_safe_method_value(parallelism.get(key))
        if safe_value is None:
            continue
        fields.append(("%s 并行 %s" % (label_prefix, key), safe_value))
    return fields


def _publication_route_method_fields(
    route_profile: Dict[str, object],
    protocol: Dict[str, object],
    runtime: Dict[str, object],
) -> List[Tuple[str, object]]:
    """Return route-specific, non-patient parameters recorded by this run.

    Protocol settings and observed runtime values are deliberately labelled
    separately: a configured module is not treated as evidence that it ran.
    """

    route = str(route_profile.get("label", "") or "")
    fields: List[Tuple[str, object]] = []
    if route == "临床 + Radiomics + Deep Learning":
        summary = _publication_mapping(runtime.get("deepFeatureSummary"))
        training = _publication_mapping(runtime.get("deepTrainingSummary"))
        batching = _publication_mapping(training.get("batching"))
        optimizer = _publication_mapping(training.get("optimizer"))
        regularization = _publication_mapping(training.get("regularization"))
        leakage_guard = _publication_mapping(training.get("leakageGuard"))
        fields.extend(
            [
                ("DL 实际特征模式", _publication_safe_method_value(summary.get("mode"))),
                ("DL 实际执行引擎", _publication_safe_method_value(summary.get("engine"))),
                ("DL 模型 ID", _publication_safe_method_value(summary.get("modelId"))),
                ("DL 模型名称", _publication_safe_method_value(summary.get("modelLabel"))),
                ("DL 模型家族", _publication_safe_method_value(summary.get("family"))),
                ("DL 输入定义", _publication_safe_method_value(summary.get("input"))),
                ("DL embedding 定义", _publication_safe_method_value(summary.get("embedding"))),
                ("DL 特征提取样本数", _publication_safe_method_value(summary.get("samples"))),
                ("DL 特征列数", _publication_safe_method_value(summary.get("features"))),
                ("DL 实际 embedding 维数", _publication_safe_method_value(summary.get("observedFeatureDim") or summary.get("featureDim"))),
                ("DL 实际输入通道范围", _publication_safe_method_value(
                    "%s–%s" % (summary.get("minInputChannels"), summary.get("maxInputChannels"))
                    if summary.get("minInputChannels") not in (None, "") and summary.get("maxInputChannels") not in (None, "")
                    else None
                )),
                ("DL 实际序列名称", _publication_safe_method_value(summary.get("sequenceNames"))),
                ("DL 通道适配器", _publication_safe_method_value(summary.get("channelAdapters"))),
                ("DL ROI 策略", _publication_safe_method_value(summary.get("roiStrategies"))),
                ("DL 权重已加载", _publication_safe_method_value(summary.get("weightsLoaded"))),
                ("DL 模型资产状态", _publication_safe_method_value(summary.get("modelAssetStatus"))),
                ("DL 推理设备", _publication_safe_method_value(summary.get("deviceUsed"))),
                ("DL PyTorch 版本", _publication_safe_method_value(summary.get("torchVersion"))),
                ("DL 训练模式", _publication_safe_method_value(training.get("mode"))),
                ("DL 训练样本数", _publication_safe_method_value(training.get("samples"))),
                ("DL 训练设备", _publication_safe_method_value(training.get("deviceUsed"))),
                ("DL 混合精度", _publication_safe_method_value(training.get("mixedPrecisionEnabled"))),
                ("DL 计划/完成 epoch", _publication_safe_method_value(
                    "%s/%s" % (training.get("epochs"), training.get("completedEpochs"))
                    if training.get("epochs") not in (None, "") and training.get("completedEpochs") not in (None, "")
                    else None
                )),
                ("DL 早停", _publication_safe_method_value(training.get("earlyStopped"))),
                ("DL 冻结 backbone", _publication_safe_method_value(training.get("freezeBackbone"))),
                ("DL 实际 batch size", _publication_safe_method_value(batching.get("actualBatchSize"))),
                ("DL 梯度累积步数", _publication_safe_method_value(batching.get("gradientAccumulationSteps"))),
                ("DL 优化器", _publication_safe_method_value(optimizer.get("name"))),
                ("DL 学习率", _publication_safe_method_value(optimizer.get("learningRate"))),
                ("DL 权重衰减", _publication_safe_method_value(optimizer.get("weightDecay"))),
                ("DL 数据增强方案", _publication_safe_method_value(regularization.get("augmentationProfile"))),
                ("DL 训练随机种子", _publication_safe_method_value(regularization.get("seed"))),
                ("DL 确定性执行", _publication_safe_method_value(regularization.get("deterministic"))),
                ("DL 监督训练队列范围", _publication_safe_method_value(leakage_guard.get("trainingCohort"))),
                ("DL 同队列验证许可", _publication_safe_method_value(leakage_guard.get("sameCohortValidationAllowed"))),
            ]
        )
    elif route == "临床 + 生境":
        summary = _publication_mapping(runtime.get("habitatSummary"))
        fields.extend(
            [
                ("Habitat 方案", _publication_safe_method_value(protocol.get("habitatPlan"))),
                ("Habitat 方案要求模式", _publication_safe_method_value(protocol.get("requiresHabitatMode"))),
                ("Habitat 实际模式", _publication_safe_method_value(summary.get("mode"))),
                ("Habitat 实际模式名称", _publication_safe_method_value(summary.get("modeLabel"))),
                ("Habitat 特征提取样本数", _publication_safe_method_value(summary.get("samples"))),
                ("Habitat 特征列数", _publication_safe_method_value(summary.get("features"))),
                ("Habitat K 值", _publication_safe_method_value(summary.get("habitatCounts") or summary.get("habitatCount"))),
                ("Habitat 基线/随访标签", _publication_safe_method_value(
                    "%s/%s" % (summary.get("baselinePrefix"), summary.get("followupPrefix"))
                    if summary.get("baselinePrefix") not in (None, "") and summary.get("followupPrefix") not in (None, "")
                    else None
                )),
                ("Habitat 实际 worker 数", _publication_safe_method_value(summary.get("workerCount"))),
                ("Habitat 使用通道", _publication_safe_method_value(summary.get("usedChannels"))),
                ("Habitat 丢弃通道", _publication_safe_method_value(summary.get("droppedChannels"))),
                ("Habitat 通道适配器", _publication_safe_method_value(summary.get("channelAdapters"))),
                ("Habitat ROI 策略", _publication_safe_method_value(summary.get("roiStrategies"))),
                ("Habitat 生成标签图数", _publication_safe_method_value(summary.get("mapCount"))),
                ("Habitat 研究状态", _publication_safe_method_value(summary.get("researchStatus"))),
                ("Habitat 正式 Delta 资格", _publication_safe_method_value(summary.get("formalDeltaEligible"))),
            ]
        )
        fields.extend(
            _publication_parallelism_method_fields("Habitat", summary)
        )
    elif route == "临床 + HE 病理":
        summary = _publication_mapping(runtime.get("heSummary"))
        pathology = _publication_mapping(protocol.get("pathology"))
        foundation = _publication_mapping(summary.get("foundationSummary"))
        asset = _publication_mapping(foundation.get("asset"))
        fields.extend(
            [
                ("HE 实际特征模式", _publication_safe_method_value(summary.get("mode"))),
                ("HE 特征提取样本数", _publication_safe_method_value(summary.get("samples"))),
                ("HE 特征列数", _publication_safe_method_value(summary.get("features"))),
                ("HE 匹配/未匹配切片数", _publication_safe_method_value(
                    "%s/%s" % (summary.get("matched"), summary.get("unmatched"))
                    if summary.get("matched") not in (None, "") and summary.get("unmatched") not in (None, "")
                    else None
                )),
                ("HE 方案引擎", _publication_safe_method_value(pathology.get("engine"))),
                ("HE 方案 backbone", _publication_safe_method_value(pathology.get("backbone"))),
                ("HE 方案模型 ID", _publication_safe_method_value(pathology.get("modelId"))),
                ("HE tile 尺寸", _publication_safe_method_value(pathology.get("tileSize"))),
                ("HE 目标放大倍数", _publication_safe_method_value(pathology.get("targetMagnification"))),
                ("HE 每张切片最大 tile 数", _publication_safe_method_value(pathology.get("maxTilesPerSlide"))),
                ("HE 最小组织比例", _publication_safe_method_value(pathology.get("minTissueFraction"))),
                ("HE 染色归一化", _publication_safe_method_value(foundation.get("stainNormalization") or pathology.get("stainNormalization"))),
                ("HE 聚合方法", _publication_safe_method_value(foundation.get("aggregator") or pathology.get("aggregator"))),
                ("HE pooling", _publication_safe_method_value(pathology.get("pooling"))),
                ("HE 实际 embedding 维数", _publication_safe_method_value(foundation.get("expectedEmbeddingDimensions"))),
                ("HE 模型权重已加载", _publication_safe_method_value(asset.get("weightsLoaded"))),
                ("HE 模型指纹", _publication_safe_method_value(asset.get("modelFingerprint"))),
                ("HE 病理组学算法版本", _publication_safe_method_value(summary.get("algorithmVersion") or pathology.get("algorithmVersion"))),
                ("HE 缩略图最大边长", _publication_safe_method_value(pathology.get("thumbnailMaxSide"))),
                ("HE 灰度级数", _publication_safe_method_value(pathology.get("grayLevels"))),
                ("HE 最小组织像素", _publication_safe_method_value(pathology.get("minTissuePixels"))),
                ("HE 特征家族", _publication_safe_method_value(pathology.get("featureFamilies"))),
                ("HE 实际 worker 数", _publication_safe_method_value(summary.get("workerCount"))),
                ("HE 失败切片数", _publication_safe_method_value(summary.get("failedSlides") if "failedSlides" in summary else foundation.get("failures"))),
            ]
        )
        fields.extend(_publication_parallelism_method_fields("HE", summary))
    elif route == "临床 + 影像报告":
        summary = _publication_mapping(runtime.get("reportSummary"))
        nlp = _publication_mapping(protocol.get("reportNlp"))
        rule = _publication_mapping(summary.get("ruleSummary"))
        transformer = _publication_mapping(summary.get("transformerSummary"))
        asset = _publication_mapping(transformer.get("asset"))
        time_zero = _publication_mapping(summary.get("timeZeroContract"))
        fields.extend(
            [
                ("报告特征实际模式", _publication_safe_method_value(summary.get("mode"))),
                ("报告特征提取样本数", _publication_safe_method_value(summary.get("samples"))),
                ("报告特征列数", _publication_safe_method_value(summary.get("features"))),
                ("报告匹配/未匹配人数", _publication_safe_method_value(
                    "%s/%s" % (summary.get("matched"), summary.get("unmatched"))
                    if summary.get("matched") not in (None, "") and summary.get("unmatched") not in (None, "")
                    else None
                )),
                ("报告实际来源类型", _publication_safe_method_value(_publication_mapping(summary.get("sourceMeta")).get("sourceType"))),
                ("报告 NLP 方案引擎", _publication_safe_method_value(nlp.get("engine"))),
                ("报告 Transformer 模型 ID", _publication_safe_method_value(asset.get("modelId") or nlp.get("modelId"))),
                ("报告字符哈希维数", _publication_safe_method_value(rule.get("hashingDimensions") or nlp.get("baselineDimensions"))),
                ("报告字符哈希是否拟合词表", _publication_safe_method_value(False if rule.get("statelessVectorizer") is True else None)),
                ("报告 Transformer embedding 维数", _publication_safe_method_value(asset.get("embeddingDimensions"))),
                ("报告 Transformer 最大长度", _publication_safe_method_value(asset.get("maxLength") or nlp.get("maxLength"))),
                ("报告 Transformer chunk stride", _publication_safe_method_value(asset.get("chunkStride") or nlp.get("chunkStride"))),
                ("报告纵向模式", _publication_safe_method_value(asset.get("longitudinal") if "longitudinal" in asset else nlp.get("longitudinal"))),
                ("报告方案实体提取", _publication_safe_method_value(nlp.get("extractEntities"))),
                ("报告方案测量值提取", _publication_safe_method_value(nlp.get("extractMeasurements"))),
                ("报告每位患者最大文档数", _publication_safe_method_value(_publication_mapping(summary.get("sourceMeta")).get("maxReportsPerPatient"))),
                ("报告实际纳入文档数", _publication_safe_method_value(rule.get("documents") or transformer.get("documents"))),
                ("报告实际实体记录数", _publication_safe_method_value(rule.get("entities"))),
                ("报告时零合同状态", _publication_safe_method_value(time_zero.get("status"))),
                ("报告时零证据资格", _publication_safe_method_value(time_zero.get("timeZeroEvidenceEligible"))),
                ("报告特征正式验证资格", _publication_safe_method_value(summary.get("formalValidationEligible"))),
                ("报告 Transformer 权重已加载", _publication_safe_method_value(asset.get("weightsLoaded"))),
                ("报告 Transformer 模型指纹", _publication_safe_method_value(asset.get("modelFingerprint"))),
                ("Transformers 版本", _publication_safe_method_value(asset.get("transformersVersion"))),
            ]
        )
    elif route == "数字孪生":
        summary = _publication_mapping(runtime.get("twinSummary"))
        twin = _publication_mapping(protocol.get("digitalTwin"))
        analysis = _publication_mapping(summary.get("digitalTwinAnalysis"))
        representation = _publication_mapping(analysis.get("representation"))
        trajectory = _publication_mapping(analysis.get("trajectory"))
        calibration = _publication_mapping(analysis.get("individualCalibration"))
        counterfactual = _publication_mapping(analysis.get("counterfactual"))
        fields.extend(
            [
                ("数字孪生实际特征模式", _publication_safe_method_value(summary.get("mode"))),
                ("数字孪生特征提取样本数", _publication_safe_method_value(summary.get("samples"))),
                ("数字孪生特征列数", _publication_safe_method_value(summary.get("features"))),
                ("数字孪生输入表数", _publication_safe_method_value(summary.get("tables"))),
                ("数字孪生实际来源标签", _publication_safe_method_value(summary.get("usedSourceLabels"))),
                ("数字孪生纵向回测记录数", _publication_safe_method_value(summary.get("longitudinalBacktestRows"))),
                ("数字孪生方案模块", _publication_safe_method_value(twin.get("modules"))),
                ("数字孪生实际模块", _publication_safe_method_value(analysis.get("modules"))),
                ("数字孪生近邻数", _publication_safe_method_value(twin.get("neighbors"))),
                ("数字孪生最少模态数", _publication_safe_method_value(representation.get("minimumModalities") or twin.get("minimumModalities"))),
                ("数字孪生表示维数", _publication_safe_method_value(representation.get("representationDimensions"))),
                ("数字孪生请求成熟度", _publication_safe_method_value(analysis.get("requestedMaturityLevel"))),
                ("数字孪生实际成熟度", _publication_safe_method_value(analysis.get("achievedMaturityLevel"))),
                ("数字孪生纵向轨迹状态", _publication_safe_method_value(trajectory.get("status"))),
                ("数字孪生个体校准状态", _publication_safe_method_value(calibration.get("status"))),
                ("数字孪生个体校准方法", _publication_safe_method_value(calibration.get("method"))),
                ("数字孪生个体校准 Bootstrap 次数", _publication_safe_method_value(calibration.get("bootstrapIterations"))),
                ("数字孪生反事实状态", _publication_safe_method_value(counterfactual.get("status"))),
                ("数字孪生反事实估计器", _publication_safe_method_value(counterfactual.get("estimator") or twin.get("causalEstimator"))),
                ("数字孪生反事实折数", _publication_safe_method_value(counterfactual.get("folds"))),
                ("数字孪生 nuisance 预处理范围", _publication_safe_method_value(counterfactual.get("nuisancePreprocessing"))),
                ("数字孪生 positivity 阈值", _publication_safe_method_value(counterfactual.get("positivityThreshold"))),
                ("数字孪生反事实 Bootstrap 次数", _publication_safe_method_value(counterfactual.get("bootstrapIterations") or twin.get("uncertaintyBootstrap"))),
                ("数字孪生 L4 资格", _publication_safe_method_value(counterfactual.get("l4MaturityEligible"))),
            ]
        )
    return [
        (str(label), _publication_safe_method_value(value))
        for label, value in fields
    ]


def _publication_profile_setting(parameters: Dict[str, object], *keys: str):
    """Return recorded profile settings without exposing settings-file paths."""

    profiles = parameters.get("profiles", [])
    if not isinstance(profiles, list):
        return None
    values = []
    for profile in profiles:
        if not isinstance(profile, dict):
            continue
        settings = _publication_mapping(profile.get("settings"))
        value = _publication_first(settings, *keys)
        if value in (None, "", [], {}):
            continue
        if isinstance(value, (list, tuple)):
            text = "[" + ", ".join(str(item) for item in value) + "]"
        elif isinstance(value, dict):
            text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        else:
            text = str(value)
        if text not in values:
            values.append(text)
    return "；".join(values) if values else None


def _publication_profile_keys(parameters: Dict[str, object], field: str):
    profiles = parameters.get("profiles", [])
    if not isinstance(profiles, list):
        return None
    values = []
    for profile in profiles:
        mapping = _publication_mapping(profile).get(field)
        if isinstance(mapping, dict):
            for key in sorted(str(item) for item in mapping):
                if key not in values:
                    values.append(key)
    return "、".join(values) if values else None


def _publication_methods_fields(
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    runtime_evidence: Optional[Dict[str, object]] = None,
) -> List[Tuple[str, object]]:
    """Return a strict allow-list of non-patient runtime/config method fields."""

    route_profile = _publication_route_profile(manifest)
    protocol = protocol_config.get("protocol", {})
    protocol = protocol if isinstance(protocol, dict) else {}
    configured_validation = _publication_mapping(protocol.get("validation"))
    configured_analysis = _publication_mapping(protocol.get("analysis"))
    effective_validation = _publication_mapping(
        base_summary.get("effectiveValidationConfig")
    )
    effective_analysis = _publication_mapping(base_summary.get("effectiveAnalysisConfig"))
    validation = effective_validation or configured_validation
    analysis = effective_analysis or configured_analysis
    harmonization = validation.get("harmonization", {})
    harmonization = harmonization if isinstance(harmonization, dict) else {}
    clinical_schema = manifest.get("clinicalSchema", {})
    clinical_schema = clinical_schema if isinstance(clinical_schema, dict) else {}
    target = (
        base_summary.get("target")
        or base_summary.get("targetColumn")
        or clinical_schema.get("classificationTarget")
    )
    validation_mode = (
        base_summary.get("validationMode")
        or advanced_summary.get("validationMode")
        or validation.get("mode")
    )
    random_seed = validation.get("randomSeed")
    selected_features = base_summary.get("selectedFeatures")
    if isinstance(selected_features, (list, tuple, set, dict)):
        selected_features = len(selected_features)
    harmonization_method = harmonization.get("method")
    if not harmonization_method and harmonization.get("enabled") is False:
        harmonization_method = "none"
    feature_engineering = _publication_mapping(base_summary.get("featureEngineering"))
    runtime = runtime_evidence if isinstance(runtime_evidence, dict) else {}
    feature_summary = _publication_mapping(runtime.get("featureSummary"))
    feature_parameters = _publication_mapping(runtime.get("featureParameters"))
    software_versions = _publication_mapping(
        _publication_first(
            feature_parameters,
            "softwareVersions",
            "softwareVersion",
        )
    )
    if not software_versions:
        software_versions = _publication_mapping(
            _publication_first(feature_summary, "softwareVersions", "softwareVersion")
        )
    if not software_versions:
        software_versions = _publication_mapping(base_summary.get("softwareVersions"))
    profile_ids = _publication_first(feature_summary, "profileIds")
    if profile_ids in (None, "", [], {}):
        profiles = feature_parameters.get("profiles", [])
        if isinstance(profiles, list):
            profile_ids = [
                profile.get("profileId")
                for profile in profiles
                if isinstance(profile, dict) and profile.get("profileId")
            ]
    effective_inner_folds = base_summary.get("effectiveInnerFolds")
    if effective_inner_folds in (None, ""):
        effective_inner_folds = validation.get("innerFolds")
    modeling_parallelism = _publication_mapping(base_summary.get("modelingParallelism"))
    modeling_parallelism_parts = []
    for key in (
        "schema",
        "configuredWorkerCount",
        "workerCount",
        "backend",
        "scope",
        "source",
        "deterministicOrdering",
        "used",
    ):
        safe_value = _publication_safe_method_value(modeling_parallelism.get(key))
        if safe_value not in (None, ""):
            modeling_parallelism_parts.append("%s=%s" % (key, safe_value))
    fields = [
        ("任务类型", manifest.get("taskId", "")),
        ("实验路线", manifest.get("experimentId", "")),
        ("实验路线名称", route_profile.get("label")),
        ("入模特征模态", route_profile.get("featureLabel")),
        ("研究方案 ID", protocol_config.get("protocolId") or protocol.get("id")),
        ("研究方案代码", protocol_config.get("protocolCode") or protocol.get("code")),
        ("研究方案名称", protocol_config.get("protocolLabel") or protocol.get("label")),
        ("研究结局/分类目标列", target),
        ("生存时间列", base_summary.get("timeColumn")),
        ("生存事件列", base_summary.get("eventColumn")),
        ("生存时间单位", base_summary.get("survivalTimeUnit") or base_summary.get("timeUnit")),
        ("模型状态", base_summary.get("modelStatus")),
        ("建模并行运行合同", "；".join(modeling_parallelism_parts) or None),
        ("网格搜索 worker 数", _publication_safe_method_value(base_summary.get("gridSearchWorkerCount"))),
        ("网格搜索后端", _publication_safe_method_value(base_summary.get("gridSearchBackend"))),
        ("网格搜索范围", _publication_safe_method_value(base_summary.get("gridSearchScope"))),
        ("网格搜索实际启用并行", _publication_safe_method_value(base_summary.get("gridSearchParallelismUsed"))),
        ("验证模式", validation_mode),
        ("方案外层折数", validation.get("outerFolds")),
        ("实际内层折数", effective_inner_folds),
        ("方案重复次数", validation.get("repeats")),
        ("方案 Bootstrap 次数", validation.get("bootstrapIterations")),
        ("随机种子", random_seed),
        ("开发/验证特征模式拟合范围", feature_engineering.get("schemaFitScope")),
        ("OOF 预处理范围", feature_engineering.get("oofPreprocessing")),
        ("内层预处理与特征筛选范围", base_summary.get("innerPreprocessingScope")),
        ("分类 L1 惩罚网格（C）", _publication_list_text(analysis.get("classificationCGrid"))),
        ("Cox L1 penalizer", base_summary.get("penalizer")),
        ("Cox 比例风险假设检查", base_summary.get("phAssumptionStatus")),
        ("生存指标估计器", base_summary.get("survivalMetricEstimator")),
        ("删失分布估计来源", base_summary.get("censoringModelSource")),
        ("入模特征数", selected_features),
        ("样本数", base_summary.get("samples")),
        ("二分类正类", base_summary.get("positiveClass")),
        ("锁定决策阈值", base_summary.get("decisionThreshold")),
        ("阈值来源", base_summary.get("thresholdSource")),
        ("模型比较 AUC 95% CI", base_summary.get("modelComparisonAucCiMethod")),
        ("DeLong 比较范围", base_summary.get("modelComparisonDelongScope")),
        ("Rad-score 惩罚参数来源", base_summary.get("radiomicsScorePenaltySelection")),
        ("Rad-score 公式 SHA-256", base_summary.get("radiomicsScoreFormulaSha256")),
        ("HL 检验定位", base_summary.get("calibrationHosmerLemeshowRole")),
        ("HL 期望频数适用性规则", base_summary.get("calibrationHosmerLemeshowAdequacyRule")),
        ("DCA 阈值概率网格", base_summary.get("decisionCurveThresholdGrid")),
        ("SHAP 背景队列", base_summary.get("shapBackgroundScope")),
        ("SHAP 解释队列", base_summary.get("shapExplanationCohort")),
        ("SHAP 匿名代表病例选择规则", base_summary.get("shapAnonymousSelectionRule")),
        ("中心效应校正", harmonization_method),
        ("scikit-learn 版本", _publication_first(software_versions, "scikit-learn", "sklearn", "scikitLearn")),
        ("报告生成 Python 版本", platform.python_version()),
        ("研究就绪状态", base_summary.get("researchReadiness")),
    ]
    if route_profile.get("radiomicsEvidence") is True:
        fields.extend(
            [
                ("Radiomics 特征提取引擎", feature_summary.get("engine") or feature_parameters.get("engine")),
                ("Radiomics Profile", _publication_list_text(profile_ids)),
                ("PyRadiomics 参数 SHA-256", runtime.get("featureParametersSha256")),
                ("患者级并行 worker 数", feature_summary.get("workerCount")),
                ("PyRadiomics 版本", _publication_first(software_versions, "pyradiomics", "PyRadiomics", "radiomics")),
                ("SimpleITK 版本", _publication_first(software_versions, "simpleitk", "SimpleITK", "sitk")),
                ("灰度离散化 binWidth", _publication_profile_setting(feature_parameters, "binWidth")),
                ("灰度离散化 binCount", _publication_profile_setting(feature_parameters, "binCount")),
                ("重采样体素间距", _publication_profile_setting(feature_parameters, "resampledPixelSpacing")),
                ("重采样插值器", _publication_profile_setting(feature_parameters, "interpolator")),
                ("强度归一化", _publication_profile_setting(feature_parameters, "normalize")),
                ("强度归一化尺度", _publication_profile_setting(feature_parameters, "normalizeScale")),
                ("启用图像类型", _publication_profile_keys(feature_parameters, "enabledImageTypes")),
                ("启用特征类别", _publication_profile_keys(feature_parameters, "enabledFeatures")),
            ]
        )
        fields.extend(
            _publication_parallelism_method_fields(
                "Radiomics",
                feature_summary,
            )
        )
    fields.extend(
        _publication_route_method_fields(
            route_profile,
            protocol,
            runtime,
        )
    )
    return [
        (str(label), _publication_safe_method_value(value))
        for label, value in fields
    ]


def _publication_methods_markdown(
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    runtime_evidence: Optional[Dict[str, object]] = None,
) -> str:
    fields = _publication_methods_fields(
        manifest,
        protocol_config,
        base_summary,
        advanced_summary,
        runtime_evidence=runtime_evidence,
    )
    values = {label: _publication_scalar(value) for label, value in fields}
    narrative = [
        "本说明由本次运行保存的研究方案、队列清单和分析摘要逐项转写；"
        "未被运行证据记录的字段统一标为“未记录”，未作方法学补写或推断。"
        "方案预设与实际运行摘要分列记录；方案字段本身不证明对应模块已经执行。"
    ]
    if values["实验路线名称"] != "未记录":
        narrative.append("队列清单记录的实验路线为“%s”。" % values["实验路线名称"])
    if values["模型状态"] != "未记录":
        narrative.append("建模实现记录为“%s”。" % values["模型状态"])
    if values["验证模式"] != "未记录":
        narrative.append("模型评估采用运行记录中的“%s”验证设计。" % values["验证模式"])
    if values["入模特征数"] != "未记录":
        narrative.append("最终入模特征数为 %s。" % values["入模特征数"])
    if values["随机种子"] != "未记录":
        narrative.append("运行记录的随机种子为 %s。" % values["随机种子"])
    if values["二分类正类"] != "未记录":
        narrative.append("二分类正类锁定为“%s”。" % values["二分类正类"])
    if values["模型比较 AUC 95% CI"] != "未记录":
        narrative.append(
            "模型比较的 AUC 95%% CI 方法记录为“%s”。" % values["模型比较 AUC 95% CI"]
        )
    if values["DeLong 比较范围"] != "未记录":
        narrative.append(
            "DeLong 检验在同一锁定验证队列上作配对比较，运行记录为“%s”。"
            % values["DeLong 比较范围"]
        )
    if values["HL 检验定位"] != "未记录":
        narrative.append(
            "Hosmer-Lemeshow 仅作兼容性补充；期望频数不满足规则时不输出 p 值。"
        )
    if values["SHAP 背景队列"] != "未记录":
        narrative.append(
            "SHAP 以“%s”为背景，并仅导出按“%s”选取的一例匿名局部解释。"
            % (
                values["SHAP 背景队列"],
                values["SHAP 匿名代表病例选择规则"],
            )
        )
    lines = [
        "# 论文 Methods 素材（运行证据版）",
        "",
        "## 可直接整理进论文的方法说明",
        "",
        "".join(narrative),
        "",
        "## 本次运行方法参数",
        "",
        "| 字段 | 本次运行记录 |",
        "| --- | --- |",
    ]
    for label, value in fields:
        safe_value = _publication_scalar(value).replace("|", "\\|").replace("\n", " ")
        lines.append("| %s | %s |" % (label, safe_value))
    lines.extend(
        [
            "",
            "## 使用边界",
            "",
            "- 本文件不包含批量患者级预测、风险评分、患者 ID、原始路径或模型权重；如本次生成 SHAP 局部解释，交付包可包含一例无标识符匿名代表病例的贡献、log-odds 与最终概率。",
            "- “未记录”字段必须由研究者依据预注册方案或原始实验记录补充，不能从结果反推。",
            "- 外部验证、多中心、校准、DCA 或其他结论仅可在正式报告已有相应证据时陈述。",
            "",
        ]
    )
    return "\n".join(lines)


def _publication_methods_html(markdown_text: str) -> str:
    escaped = html.escape(markdown_text)
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>论文 Methods 素材</title>
<style>body{{font-family:Arial,'Microsoft YaHei',sans-serif;max-width:980px;margin:32px auto;padding:0 20px;color:#203047}}pre{{white-space:pre-wrap;line-height:1.7;background:#f7fafc;border:1px solid #dce6f0;border-radius:12px;padding:24px}}</style>
</head><body><pre>{0}</pre></body></html>""".format(escaped)


def _publication_file_row(
    title: str,
    source: str,
    cohort: str,
    caption: str,
    relative_path: str,
    payload: bytes,
) -> Dict[str, str]:
    return {
        "title": _publication_scalar(title),
        "source": _publication_scalar(source),
        "cohort": _publication_scalar(cohort),
        "caption": _publication_scalar(caption),
        "path": str(relative_path).replace("\\", "/"),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def _write_publication_bytes(root: Path, relative_path: str, payload: bytes) -> Path:
    target = root / Path(relative_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    return target


def _publication_normalized_token(value: object) -> str:
    return "".join(
        character
        for character in str(value or "").strip().casefold()
        if character.isalnum()
    )


def _publication_cell_is_safe(value: object) -> bool:
    text = str(value or "").strip()
    if (
        len(text) > 4096
        or any(ord(character) < 32 or 127 <= ord(character) <= 159 for character in text)
    ):
        return False
    if text.startswith(("=", "+", "@")):
        return False
    if text.startswith("-"):
        try:
            numeric = float(text)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(numeric):
            return False
    lowered = text.casefold()
    if (
        "file://" in lowered
        or "\\\\" in text
        or "\\" in text
        or re.search(r"[A-Za-z]:[\\/]", text) is not None
        or re.search(r"(?:^|[\s\"'=:(])(?:/|~/|\.\./|\./)[^\s]+", text) is not None
        or "../" in text
        or "..\\" in text
    ):
        return False
    identifier_match = re.search(
        r"(?i)(?:^|[^A-Za-z0-9])(?:P(?:ATIENT)?|PT|SUBJECT|CASE|SAMPLE|MRN)"
        r"[-_]?(?:\d{2,}|SECRET[A-Za-z0-9_-]*)(?:$|[^A-Za-z0-9])",
        text,
    )
    # P50 is a conventional percentile label in imaging and tabular Methods,
    # not sufficient evidence of a case identifier on its own.
    if identifier_match is not None and text.casefold() != "p50":
        return False
    normalized_path = lowered.replace("\\", "/")
    sensitive_suffixes = (
        ".nii",
        ".nii.gz",
        ".dcm",
        ".csv",
        ".xls",
        ".xlsx",
        ".json",
        ".pkl",
        ".pt",
        ".pth",
        ".yaml",
        ".yml",
    )
    if "/" in normalized_path and normalized_path.endswith(sensitive_suffixes):
        return False
    token = _publication_normalized_token(text)
    forbidden_tokens = {
        "id",
        "patientid",
        "patientidentifier",
        "subjectid",
        "caseid",
        "sampleid",
        "medicalrecordnumber",
        "mrn",
        "patientname",
        "prediction",
        "probability",
        "probabilitypositive",
        "riskscore",
        "imagepath",
        "maskpath",
        "filepath",
    }
    return token not in forbidden_tokens


def _publication_csv_rows(payload: bytes):
    try:
        text = payload.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except (UnicodeError, csv.Error):
        return None, None
    if not rows or not rows[0]:
        return None, None
    headers = tuple(str(value).strip() for value in rows[0])
    body = tuple(tuple(str(value) for value in row) for row in rows[1:])
    return headers, body


def _publication_csv_is_aggregate(
    payload: bytes,
    required_headers: Iterable[str],
    allowed_headers: Iterable[str],
    max_rows: int,
) -> bool:
    headers, rows = _publication_csv_rows(payload)
    if headers is None or rows is None:
        return False
    normalized = [_publication_normalized_token(value) for value in headers]
    required = {_publication_normalized_token(value) for value in required_headers}
    allowed = {_publication_normalized_token(value) for value in allowed_headers}
    if (
        not required.issubset(set(normalized))
        or any(value not in allowed for value in normalized)
        or len(normalized) != len(set(normalized))
        or not 1 <= len(rows) <= int(max_rows)
        or len(headers) > 32
    ):
        return False
    for header in headers:
        if not _publication_cell_is_safe(header):
            return False
    for row in rows:
        if len(row) > len(headers) or any(not _publication_cell_is_safe(value) for value in row):
            return False
    return True


def _publication_checklist_is_aggregate(payload: bytes) -> bool:
    headers, _ = _publication_csv_rows(payload)
    if headers is None:
        return False
    normalized = {_publication_normalized_token(value) for value in headers}
    if {"topic", "status"}.issubset(normalized):
        required = {"topic", "status"}
        allowed = {"topic", "status"}
    else:
        required = {"mappingid", "domain", "requirement", "standard", "status"}
        allowed = {
            "mappingid",
            "domain",
            "requirement",
            "standard",
            "status",
            "evidence",
            "evidencesource",
            "evaluationmode",
            "evaluationsamples",
            "evidencebinding",
        }
    return _publication_csv_is_aggregate(payload, required, allowed, max_rows=500)


def _publication_shap_explanation_is_anonymous(payload: bytes) -> bool:
    headers, rows = _publication_csv_rows(payload)
    if headers is None or rows is None:
        return False
    try:
        identifier_index = list(headers).index("patientIdentifierExported")
    except ValueError:
        return False
    return bool(rows) and all(
        len(row) == len(headers)
        and str(row[identifier_index]).strip().casefold() in {"false", "0", "no"}
        for row in rows
    )


def _publication_rad_score_formula_is_valid(
    payload: bytes,
    expected_hash: object,
) -> bool:
    """Recompute the producer's canonical formula hash before publication."""

    expected = str(expected_hash or "").strip().lower()
    if len(expected) != 64 or any(character not in "0123456789abcdef" for character in expected):
        return False
    try:
        rows = list(
            csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""))
        )
    except (UnicodeError, csv.Error):
        return False
    if not rows or len(rows) > 128:
        return False
    string_fields = (
        "schema",
        "scoreName",
        "fitScope",
        "penalty",
        "penaltySelection",
        "feature",
        "scoreDefinition",
    )
    integer_fields = (
        "positiveClassCode",
        "candidateFeatures",
        "selectedFeatures",
        "nonzeroFeatures",
    )
    float_fields = (
        "C",
        "imputationMedian",
        "standardizationMean",
        "standardizationScale",
        "coefficient",
        "intercept",
    )
    canonical_rows = []
    row_hashes = set()
    features = []
    count_signatures = set()
    try:
        for row in rows:
            canonical = {field: str(row[field]) for field in string_fields}
            canonical.update({field: int(row[field]) for field in integer_fields})
            canonical.update({field: float(row[field]) for field in float_fields})
            if (
                canonical["schema"] != "huangsir.radiomics.rad_score_formula.v1"
                or canonical["fitScope"] != "development_only"
                or canonical["penaltySelection"]
                != "prespecified_C_0.3_comparison_protocol"
                or canonical["positiveClassCode"] != 1
                or not all(math.isfinite(canonical[field]) for field in float_fields)
                or canonical["standardizationScale"] <= 0.0
            ):
                return False
            row_hashes.add(str(row.get("formulaDefinitionSha256", "") or "").strip().lower())
            features.append(canonical["feature"])
            count_signatures.add(
                (
                    canonical["candidateFeatures"],
                    canonical["selectedFeatures"],
                    canonical["nonzeroFeatures"],
                )
            )
            canonical_rows.append(canonical)
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    if (
        row_hashes != {expected}
        or len(features) != len(set(features))
        or len(count_signatures) != 1
    ):
        return False
    candidate_count, selected_count, nonzero_count = next(iter(count_signatures))
    if (
        selected_count != len(rows)
        or candidate_count < selected_count
        or not 0 <= nonzero_count <= selected_count
    ):
        return False
    canonical_payload = json.dumps(
        canonical_rows,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical_payload).hexdigest() == expected


def _publication_rad_score_contract(
    base_output: Path,
    base_summary: Dict[str, object],
) -> Dict[str, object]:
    """Bind the secondary holdout Rad-score plot to its frozen formula."""

    if (
        str(base_summary.get("modelComparisonEvidenceRole", "") or "")
        != "secondary_locked_holdout_model_comparison"
        or str(base_summary.get("radiomicsScorePenaltySelection", "") or "")
        != "prespecified_C_0.3_comparison_protocol"
    ):
        return {}
    expected_hash = str(
        base_summary.get("radiomicsScoreFormulaSha256", "") or ""
    ).strip().lower()
    if len(expected_hash) != 64 or any(
        character not in "0123456789abcdef" for character in expected_hash
    ):
        return {}
    figure_snapshot, _ = _snapshot_current_output_figure(
        base_summary.get("radiomicsScoreDistributionPath", ""),
        base_output,
    )
    formula_snapshot, _ = _snapshot_current_output_figure(
        base_summary.get("radiomicsScoreFormulaPath", ""),
        base_output,
    )
    if (
        figure_snapshot is None
        or formula_snapshot is None
        or not _publication_rad_score_formula_is_valid(
            formula_snapshot.data,
            expected_hash,
        )
    ):
        return {}
    positive_class = _publication_safe_method_value(
        base_summary.get("positiveClass")
    )
    return {
        "figureSnapshot": figure_snapshot,
        "formulaSnapshot": formula_snapshot,
        "formulaSha256": expected_hash,
        "positiveClass": str(positive_class or "").strip(),
        "evidenceRole": "secondary_locked_holdout_model_comparison",
    }


def _publication_positive_integer(value: object, minimum: int = 1) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and int(value) >= int(minimum)
    )


def _publication_gate_provenance_is_valid(
    analysis_name: str,
    provenance: object,
) -> bool:
    if not isinstance(provenance, dict):
        return False
    if analysis_name == "external_validation":
        return (
            set(provenance)
            == {
                "validationDesign",
                "sourceRelationship",
                "sampleCount",
                "centerCount",
            }
            and provenance.get("validationDesign")
            in {
                "independent_external_cohort",
                "prospective_external_cohort",
                "independent_multicenter_cohort",
            }
            and provenance.get("sourceRelationship")
            == "distinct_from_development"
            and _publication_positive_integer(provenance.get("sampleCount"), 4)
            and _publication_positive_integer(provenance.get("centerCount"), 1)
        )
    if analysis_name == "radiogenomics":
        return (
            set(provenance)
            == {"linkage", "biologyDataType", "matchedSampleCount"}
            and provenance.get("linkage")
            == "patient_level_anonymized_verified"
            and provenance.get("biologyDataType")
            in {"genomics", "transcriptomics", "pathology", "immune", "multiomics"}
            and _publication_positive_integer(
                provenance.get("matchedSampleCount"),
                4,
            )
        )
    if analysis_name == "subgroup":
        return (
            set(provenance)
            == {
                "subgroupContract",
                "interactionTestReported",
                "subgroupCount",
                "evaluationSampleCount",
            }
            and provenance.get("subgroupContract") == "prespecified"
            and provenance.get("interactionTestReported") is True
            and _publication_positive_integer(provenance.get("subgroupCount"), 1)
            and _publication_positive_integer(
                provenance.get("evaluationSampleCount"),
                4,
            )
        )
    if analysis_name == "reader_study":
        return (
            set(provenance)
            == {
                "referenceStandard",
                "blinding",
                "caseOrder",
                "readerCount",
                "caseCount",
            }
            and provenance.get("referenceStandard") == "documented"
            and provenance.get("blinding") == "documented"
            and provenance.get("caseOrder")
            == "randomized_or_counterbalanced"
            and _publication_positive_integer(provenance.get("readerCount"), 2)
            and _publication_positive_integer(provenance.get("caseCount"), 4)
        )
    return False


def _publication_sha256_value(value: object) -> str:
    digest = str(value or "").strip().lower()
    if len(digest) != 64 or any(
        character not in "0123456789abcdef" for character in digest
    ):
        return ""
    return digest


def _publication_external_aggregate_evidence(
    base_output: Path,
    entry: Dict[str, object],
    provenance: Dict[str, object],
):
    """Validate a current-Output, per-center aggregate external evaluation.

    The publication manifest is an index, not proof that a cohort was external.
    This companion CSV therefore has one aggregate row per center.  Counts are
    recomputed from those rows, fingerprints must be stable SHA-256 values, and
    the external cohort fingerprint must differ from the development cohort.
    Patient identifiers, paths and patient-level predictions are not accepted.
    """

    specification = PUBLICATION_DATA_GATE_SPECS["external_validation"]
    fixed_path = str(specification["aggregateEvidencePath"])
    path_value = str(entry.get("aggregateEvidencePath", "") or "").strip()
    if path_value != fixed_path:
        return None, "external_aggregate_evidence_path_not_fixed"
    expected_sha256 = _publication_sha256_value(
        entry.get("aggregateEvidenceSha256")
    )
    if not expected_sha256:
        return None, "invalid_external_aggregate_evidence_sha256"
    snapshot, _ = _snapshot_current_output_figure(path_value, base_output)
    if (
        snapshot is None
        or snapshot.relative_path != fixed_path
        or snapshot.sha256 != expected_sha256
        or snapshot.suffix != ".csv"
    ):
        return None, "external_aggregate_evidence_missing_or_sha256_mismatch"
    try:
        reader = csv.DictReader(
            io.StringIO(snapshot.data.decode("utf-8-sig"), newline="")
        )
        rows = list(reader)
    except (UnicodeError, csv.Error):
        return None, "invalid_external_aggregate_evidence_csv"
    expected_headers = tuple(EXTERNAL_VALIDATION_AGGREGATE_EVIDENCE_HEADERS)
    if tuple(reader.fieldnames or ()) != expected_headers or not 1 <= len(rows) <= 128:
        return None, "invalid_external_aggregate_evidence_schema"

    cohort_fingerprints = set()
    development_fingerprints = set()
    center_fingerprints = set()
    metrics = set()
    total_samples = 0
    expected_keys = set(expected_headers)
    try:
        for row in rows:
            if set(row) != expected_keys or any(value is None for value in row.values()):
                return None, "invalid_external_aggregate_evidence_schema"
            if (
                str(row["schema"]).strip()
                != specification["aggregateEvidenceSchema"]
                or str(row["producer"]).strip()
                != EXTERNAL_VALIDATION_AGGREGATE_EVIDENCE_PRODUCER
                or str(row["validationDesign"]).strip()
                != str(provenance.get("validationDesign", "") or "")
                or str(row["sourceRelationship"]).strip()
                != "distinct_from_development"
            ):
                return None, "external_aggregate_evidence_provenance_mismatch"
            cohort_fingerprint = _publication_sha256_value(
                row["cohortFingerprint"]
            )
            development_fingerprint = _publication_sha256_value(
                row["developmentFingerprint"]
            )
            center_fingerprint = _publication_sha256_value(
                row["centerFingerprint"]
            )
            if (
                not cohort_fingerprint
                or not development_fingerprint
                or not center_fingerprint
                or cohort_fingerprint == development_fingerprint
                or center_fingerprint == development_fingerprint
                or center_fingerprint in center_fingerprints
            ):
                return None, "invalid_or_non_external_cohort_fingerprint"
            center_sample_count_text = str(row["centerSampleCount"]).strip()
            if not center_sample_count_text.isdigit():
                return None, "invalid_external_aggregate_sample_count"
            center_sample_count = int(center_sample_count_text)
            if center_sample_count < 1:
                return None, "invalid_external_aggregate_sample_count"
            metric = str(row["evaluationMetric"]).strip().casefold()
            if metric not in {"auc", "c_index"}:
                return None, "invalid_external_aggregate_metric"
            estimate = float(row["metricEstimate"])
            lower = float(row["ci95Lower"])
            upper = float(row["ci95Upper"])
            if (
                not all(math.isfinite(value) for value in (estimate, lower, upper))
                or not 0.0 <= lower <= estimate <= upper <= 1.0
            ):
                return None, "invalid_external_aggregate_metric"
            cohort_fingerprints.add(cohort_fingerprint)
            development_fingerprints.add(development_fingerprint)
            center_fingerprints.add(center_fingerprint)
            metrics.add(metric)
            total_samples += center_sample_count
    except (KeyError, TypeError, ValueError, OverflowError):
        return None, "invalid_external_aggregate_evidence_csv"

    if (
        len(cohort_fingerprints) != 1
        or len(development_fingerprints) != 1
        or len(center_fingerprints) != len(rows)
        or len(metrics) != 1
        or total_samples != int(provenance.get("sampleCount", 0) or 0)
        or len(center_fingerprints)
        != int(provenance.get("centerCount", 0) or 0)
    ):
        return None, "external_aggregate_evidence_count_or_fingerprint_mismatch"
    return snapshot, ""


def _publication_data_gate_evidence(
    base_output: Path,
    base_summary: Dict[str, object],
):
    """Validate high-claim figures against the current run and fixed paths."""

    reasons = {
        analysis_name: "missing_trusted_evidence_manifest_entry"
        for analysis_name in PUBLICATION_DATA_GATE_SPECS
    }
    manifest_value = str(
        base_summary.get("publicationEvidenceManifestPath", "") or ""
    ).strip()
    manifest_path = (
        manifest_value
        if manifest_value
        else str(Path("analysis") / PUBLICATION_EVIDENCE_MANIFEST)
    )
    manifest_snapshot, _ = _snapshot_current_output_figure(
        manifest_path,
        base_output,
    )
    if (
        manifest_snapshot is None
        or manifest_snapshot.relative_path
        != str(Path("analysis") / PUBLICATION_EVIDENCE_MANIFEST).replace("\\", "/")
    ):
        return {}, reasons, None
    analysis_summary_snapshot, _ = _snapshot_current_output_figure(
        "analysis/analysis_summary.json",
        base_output,
    )
    if analysis_summary_snapshot is None:
        reasons = {
            analysis_name: "missing_current_analysis_summary_binding"
            for analysis_name in PUBLICATION_DATA_GATE_SPECS
        }
        return {}, reasons, None
    try:
        manifest = json.loads(manifest_snapshot.data.decode("utf-8-sig"))
        analysis_summary_payload = json.loads(
            analysis_summary_snapshot.data.decode("utf-8-sig")
        )
    except (UnicodeError, json.JSONDecodeError):
        return {}, reasons, None
    analysis_summary_sha256 = str(
        manifest.get("analysisSummarySha256", "")
        if isinstance(manifest, dict)
        else ""
    ).strip().lower()
    if (
        not isinstance(manifest, dict)
        or set(manifest) != {"schema", "analysisSummarySha256", "analyses"}
        or manifest.get("schema")
        != "huangsir.radiomics.publication_evidence_manifest.v1"
        or len(analysis_summary_sha256) != 64
        or any(
            character not in "0123456789abcdef"
            for character in analysis_summary_sha256
        )
        or analysis_summary_sha256 != analysis_summary_snapshot.sha256
        or not isinstance(analysis_summary_payload, dict)
        or not isinstance(manifest.get("analyses"), dict)
        or set(manifest["analyses"]) - set(PUBLICATION_DATA_GATE_SPECS)
    ):
        if (
            isinstance(manifest, dict)
            and analysis_summary_sha256
            and analysis_summary_sha256 != analysis_summary_snapshot.sha256
        ):
            reasons = {
                analysis_name: "analysis_summary_sha256_mismatch"
                for analysis_name in PUBLICATION_DATA_GATE_SPECS
            }
        return {}, reasons, None
    valid = {}
    analyses = manifest["analyses"]
    manifest_entries_all_valid = bool(analyses)
    for analysis_name, specification in PUBLICATION_DATA_GATE_SPECS.items():
        entry = analyses.get(analysis_name)
        if entry is None:
            continue
        expected_entry_keys = {
            "schema",
            "status",
            "figurePath",
            "figureSha256",
            "provenance",
        }
        if analysis_name == "external_validation":
            aggregate_binding_keys = {
                "aggregateEvidencePath",
                "aggregateEvidenceSha256",
            }
            if not isinstance(entry, dict) or not aggregate_binding_keys.issubset(
                set(entry)
            ):
                reasons[analysis_name] = (
                    "missing_external_aggregate_evidence_binding"
                )
                manifest_entries_all_valid = False
                continue
            expected_entry_keys.update(aggregate_binding_keys)
        if (
            not isinstance(entry, dict)
            or set(entry) != expected_entry_keys
            or entry.get("schema") != specification["schema"]
            or entry.get("status") != "completed"
            or not _publication_gate_provenance_is_valid(
                analysis_name,
                entry.get("provenance"),
            )
        ):
            reasons[analysis_name] = "invalid_evidence_schema_or_provenance"
            manifest_entries_all_valid = False
            continue
        aggregate_evidence_snapshot = None
        if analysis_name == "external_validation":
            aggregate_evidence_snapshot, aggregate_issue = (
                _publication_external_aggregate_evidence(
                    base_output,
                    entry,
                    entry["provenance"],
                )
            )
            if aggregate_evidence_snapshot is None:
                reasons[analysis_name] = aggregate_issue
                manifest_entries_all_valid = False
                continue
        fixed_figure_path = str(entry.get("figurePath", "") or "").strip()
        if fixed_figure_path not in set(specification["allowedFigurePaths"]):
            reasons[analysis_name] = "figure_path_not_fixed_anonymous_output"
            manifest_entries_all_valid = False
            continue
        expected_sha256 = str(entry.get("figureSha256", "") or "").strip().lower()
        if len(expected_sha256) != 64 or any(
            character not in "0123456789abcdef"
            for character in expected_sha256
        ):
            reasons[analysis_name] = "invalid_figure_sha256"
            manifest_entries_all_valid = False
            continue
        figure_snapshot, _ = _snapshot_current_output_figure(
            fixed_figure_path,
            base_output,
        )
        raster_data_uri, _ = _html_figure_data_uri(figure_snapshot)
        if (
            figure_snapshot is None
            or figure_snapshot.relative_path != fixed_figure_path
            or raster_data_uri is None
            or figure_snapshot.sha256 != expected_sha256
        ):
            reasons[analysis_name] = "figure_missing_or_sha256_mismatch"
            manifest_entries_all_valid = False
            continue
        valid[analysis_name] = {
            "analysisName": analysis_name,
            "figureKey": str(specification["figureKey"]),
            "title": str(specification["title"]),
            "entry": entry,
            "figureSnapshot": figure_snapshot,
            "aggregateEvidenceSnapshot": aggregate_evidence_snapshot,
            "manifestSnapshot": manifest_snapshot,
        }
        reasons.pop(analysis_name, None)
    # The original manifest is copied only when every entry it contains has
    # passed run binding, fixed-path, provenance, SHA and raster validation.
    copyable_manifest_snapshot = (
        manifest_snapshot if manifest_entries_all_valid else None
    )
    if copyable_manifest_snapshot is None:
        for gate in valid.values():
            gate["manifestSnapshot"] = None
    return valid, reasons, copyable_manifest_snapshot


def _publication_cluster_metadata_is_anonymous(payload: bytes) -> bool:
    try:
        value = json.loads(payload.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError):
        return False
    if not isinstance(value, dict):
        return False
    allowed_keys = {
        "ok",
        "fitScope",
        "developmentSamples",
        "clinicalAnnotationColumns",
        "clinicalAnnotationStatus",
        "patientIdentifiersExported",
        "featureCount",
        "clusteringMethod",
        "featureOrder",
        "reason",
    }
    if set(value) - allowed_keys or value.get("patientIdentifiersExported") is not False:
        return False
    if str(value.get("fitScope", "") or "") != "development_only":
        return False
    for list_key in ("clinicalAnnotationColumns", "featureOrder"):
        entries = value.get(list_key, [])
        if not isinstance(entries, list) or len(entries) > 128:
            return False
        if any(not _publication_cell_is_safe(item) for item in entries):
            return False
    return all(
        _publication_cell_is_safe(value.get(key, ""))
        for key in ("clinicalAnnotationStatus", "clusteringMethod", "reason")
    )


def _publication_summary_table_specs(
    base_summary: Dict[str, object],
    manifest: Optional[Dict[str, object]] = None,
):
    """Return explicitly recorded aggregate CSVs; never scan arbitrary outputs."""

    specs = []
    task = str(base_summary.get("task", "") or "").strip().lower()
    route_profile = _publication_route_profile(manifest or {})
    feature_label = str(route_profile.get("featureLabel", "本路线特征") or "本路线特征")
    penalty_path = str(base_summary.get("penaltyValidationPath", "") or "").strip()
    if penalty_path:
        if task == "survival":
            penalty_required = {
                "penalizer",
                "meanCIndex",
                "validFolds",
                "preprocessingScope",
            }
            penalty_title = "惩罚 Cox 内层交叉验证参数表"
            penalty_source = "cox_penalty_validation"
        else:
            penalty_required = {
                "C",
                "meanScore",
                "stdScore",
                "validFolds",
                "preprocessingScope",
            }
            penalty_title = "LASSO 内层交叉验证惩罚参数表"
            penalty_source = "penalty_validation"
        specs.append(
            (
                penalty_title,
                penalty_source,
                penalty_path,
                penalty_required,
                penalty_required,
                200,
            )
        )
    coefficient_path = str(
        base_summary.get("lassoCoefficientTablePath", "") or ""
    ).strip()
    if coefficient_path:
        specs.append(
            (
                "LASSO 系数路径数据",
                "lasso_coefficient_path",
                coefficient_path,
                {"C", "lambda", "log10Lambda", "feature", "coefficient", "fitScope"},
                {"C", "lambda", "log10Lambda", "feature", "coefficient", "selectedC", "selectedLambda", "fitScope"},
                10000,
            )
        )
    comparison_figure = str(base_summary.get("modelComparisonPath", "") or "").strip()
    comparison_table = str(base_summary.get("modelComparisonTablePath", "") or "").strip()
    if not comparison_table and comparison_figure:
        comparison_table = str(Path(comparison_figure).with_suffix(".csv"))
    if comparison_table:
        if task == "survival":
            survival_headers = {
                "model",
                "features",
                "cIndex",
                "ci95Lower",
                "ci95Upper",
                "validation",
                "riskScale",
            }
            specs.append(
                (
                    "临床、%s与联合模型内部 OOF C-index 比较" % feature_label,
                    "oof_survival_model_comparison",
                    comparison_table,
                    survival_headers,
                    survival_headers,
                    20,
                )
            )
        else:
            specs.append(
                (
                    "临床、%s与联合模型开发集表观及锁定验证比较" % feature_label,
                    "locked_model_comparison",
                    comparison_table,
                    {
                        "model",
                        "features",
                        "candidateFeatures",
                        "selectedFeatures",
                        "nonzeroFeatures",
                        "cohort",
                        "auc",
                        "evaluationSamples",
                        "preprocessingScope",
                        "modelFitScope",
                    },
                    {
                        "model",
                        "features",
                        "candidateFeatures",
                        "selectedFeatures",
                        "nonzeroFeatures",
                        "cohort",
                        "auc",
                        "aucCi95Lower",
                        "aucCi95Upper",
                        "ciMethod",
                        "evaluationSamples",
                        "developmentSamples",
                        "validationSamples",
                        "preprocessingScope",
                        "modelFitScope",
                    },
                    20,
                )
            )
    formula_path = str(
        base_summary.get("radiomicsScoreFormulaPath", "") or ""
    ).strip()
    if formula_path:
        formula_headers = {
            "schema",
            "scoreName",
            "positiveClassCode",
            "fitScope",
            "penalty",
            "penaltySelection",
            "C",
            "feature",
            "imputationMedian",
            "standardizationMean",
            "standardizationScale",
            "coefficient",
            "intercept",
            "candidateFeatures",
            "selectedFeatures",
            "nonzeroFeatures",
            "scoreDefinition",
            "formulaDefinitionSha256",
        }
        specs.append(
            (
                "次要锁定 holdout 比较模型的开发集冻结 Radiomics 线性评分公式",
                "radiomics_score_formula",
                formula_path,
                formula_headers,
                formula_headers,
                128,
            )
        )
    delong_path = str(base_summary.get("modelComparisonDelongPath", "") or "").strip()
    if delong_path:
        specs.append(
            (
                "联合模型与%s模型 DeLong 比较" % feature_label,
                "delong_model_comparison",
                delong_path,
                {"comparison", "aucCombined", "aucReference", "deltaAUC", "delongP", "validation"},
                {"comparison", "aucCombined", "aucReference", "deltaAUC", "delongP", "delongStatus", "validation", "inferenceScope"},
                20,
            )
        )
    roc_table_path = str(base_summary.get("modelComparisonRocPath", "") or "").strip()
    if roc_table_path:
        roc_headers = {
            "model",
            "cohort",
            "falsePositiveRate",
            "truePositiveRate",
            "threshold",
            "auc",
            "aucCi95Lower",
            "aucCi95Upper",
            "modelFitScope",
        }
        specs.append(
            (
                "临床、%s与联合模型 ROC 逐点汇总" % feature_label,
                "locked_model_comparison_roc",
                roc_table_path,
                roc_headers,
                roc_headers,
                5000,
            )
        )
    hosmer_lemeshow_path = str(
        base_summary.get("calibrationHosmerLemeshowPath", "") or ""
    ).strip()
    if hosmer_lemeshow_path:
        hosmer_headers = {
            "status",
            "statistic",
            "pValue",
            "degreesOfFreedom",
            "groups",
            "reason",
            "role",
            "cohort",
            "samples",
            "positiveClass",
            "modelFitScope",
            "minimumExpectedCell",
            "fractionExpectedCellsBelowFive",
        }
        specs.append(
            (
                "校准 Hosmer-Lemeshow 兼容性检验",
                "calibration_hosmer_lemeshow",
                hosmer_lemeshow_path,
                hosmer_headers,
                hosmer_headers,
                10,
            )
        )
    shap_headers = {
        "rank",
        "feature",
        "contribution",
        "absoluteContribution",
        "baseValue",
        "finalLogit",
        "finalProbability",
        "explanationCohort",
        "selectionRule",
        "patientIdentifierExported",
        "backgroundScope",
    }
    for title, source, field in (
        ("匿名代表病例 SHAP 瀑布图贡献汇总", "shap_waterfall", "shapWaterfallTablePath"),
        ("匿名代表病例 SHAP 力图贡献汇总", "shap_force", "shapForceTablePath"),
    ):
        source_path = str(base_summary.get(field, "") or "").strip()
        if source_path:
            specs.append(
                (
                    title,
                    source,
                    source_path,
                    shap_headers,
                    shap_headers,
                    64,
                )
            )
    return specs


def _publication_figure_title(
    record: Dict[str, object],
    route_profile: Dict[str, object],
) -> str:
    """Make modality-specific figure titles without relabeling actual evidence."""

    key = str(record.get("key", "") or "")
    source_label = str(record.get("sourceLabel", record.get("source", "analysis")) or "analysis")
    feature_label = str(route_profile.get("featureLabel", "本路线特征") or "本路线特征")
    if key == "modelComparisonPath":
        if str(record.get("task", "") or "").strip().lower() == "survival":
            return "%s：内部 OOF：临床、%s与联合模型 C-index 及 bootstrap 95%% CI" % (
                source_label,
                feature_label,
            )
        return "%s：开发集表观与锁定验证：临床、%s与联合模型 ROC、AUC 95%% CI 及 DeLong 比较" % (
            source_label,
            feature_label,
        )
    if key in {"radiomicsValidationProbabilityPath", "modalityValidationProbabilityPath"}:
        return "%s：锁定验证：%s模型预测概率分布（不含标识符）" % (
            source_label,
            feature_label,
        )
    if key == "radiomicsScoreDistributionPath":
        contract = record.get("_radScoreContract", {})
        contract = contract if isinstance(contract, dict) else {}
        positive_class = str(contract.get("positiveClass", "") or "").strip()
        positive_text = (
            "正类 %s" % positive_class
            if positive_class
            else "正类标签未记录"
        )
        return (
            "%s：次要锁定 holdout 比较模型的 Radiomics 冻结线性 Rad-score 分布（%s；不含标识符）"
            % (source_label, positive_text)
        )
    return str(record.get("title", "结果图") or "结果图")


def _publication_figure_filename_key(
    key: object,
    route_profile: Dict[str, object],
) -> str:
    value = str(key or "figure")
    if (
        value == "radiomicsValidationProbabilityPath"
        and route_profile.get("radiomicsEvidence") is not True
    ):
        return "validationProbabilityPath"
    return value


def _publication_modality_specific_figures_are_labeled(
    base_summary: Dict[str, object],
    route_profile: Dict[str, object],
) -> bool:
    """Require an explicit upstream contract before exporting relabeled plots."""

    expected_label = str(route_profile.get("modelFigureLabel", "") or "").strip()
    actual_label = str(base_summary.get("modelFigureModalityLabel", "") or "").strip()
    contract = str(base_summary.get("modelFigureLabelContract", "") or "").strip()
    return bool(
        expected_label
        and actual_label == expected_label
        and contract == "huangsir.modality_label.v1"
    )


def _write_deterministic_zip(package_dir: Path, zip_path: Path) -> None:
    with zipfile.ZipFile(str(zip_path), "w", compression=zipfile.ZIP_DEFLATED) as archive:
        files = sorted(
            iter_files_no_reparse(package_dir),
            key=lambda item: str(item.relative_to(package_dir)).casefold(),
        )
        for path in files:
            relative = str(path.relative_to(package_dir)).replace("\\", "/")
            info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.flag_bits |= 0x800
            archive.writestr(info, path.read_bytes())


def build_publication_package(
    base_output: Path,
    report_dir: Path,
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    report_identity_value: Dict[str, object],
    figures_value: Iterable[Dict[str, object]],
    report_artifacts: Optional[List[Dict[str, object]]] = None,
) -> Dict[str, object]:
    """Build a patient-safe, deterministic publication handoff package.

    Only immutable report/figure/table snapshots and a strict method-field
    allow-list enter the package.  Arbitrary result CSVs, predictions, risk
    scores, model weights and original manifests are never copied.
    """

    package_dir = report_dir / "publication_package"
    temporary_dir = report_dir / "publication_package.tmp"
    zip_path = report_dir / "publication_results.zip"
    temporary_zip = report_dir / "publication_results.zip.tmp"
    _clear_publication_outputs(report_dir)
    temporary_dir.mkdir(parents=True, exist_ok=False)
    manifest_rows: List[Dict[str, str]] = []
    route_profile = _publication_route_profile(manifest)
    route_label = str(route_profile.get("label", "未记录路线") or "未记录路线")
    feature_label = str(route_profile.get("featureLabel", "本路线特征") or "本路线特征")
    modality_specific_labeled = _publication_modality_specific_figures_are_labeled(
        base_summary,
        route_profile,
    )
    omitted_publication_items: List[Dict[str, str]] = []
    validated_data_gates, data_gate_reasons, evidence_manifest_snapshot = (
        _publication_data_gate_evidence(base_output, base_summary)
    )
    for analysis_name, reason in data_gate_reasons.items():
        specification = PUBLICATION_DATA_GATE_SPECS[analysis_name]
        omitted_publication_items.append(
            {
                "artifact": str(specification["figureKey"]),
                "analysis": analysis_name,
                "reason": str(reason),
                "requiredEvidence": (
                    "pipeline-produced fixed-schema aggregate evaluation CSV with "
                    "recomputed counts and distinct cohort fingerprints, plus the "
                    "current-output figure SHA-256"
                ),
            }
        )
    rad_score_contract = _publication_rad_score_contract(
        base_output,
        base_summary,
    )
    figure_records_value = [
        record for record in figures_value if isinstance(record, dict)
    ]
    existing_figure_keys = {
        str(record.get("key", "") or "") for record in figure_records_value
    }
    for gate in validated_data_gates.values():
        gate_key = str(gate["figureKey"])
        if gate_key in existing_figure_keys:
            continue
        figure_records_value.append(
            {
                "key": gate_key,
                "path": gate["figureSnapshot"].path,
                "outputRoot": Path(os.path.abspath(str(base_output))),
                "source": "base",
                "sourceLabel": "主模型评估",
                "title": "主模型评估：%s" % gate["title"],
                "task": str(base_summary.get("task", "") or "").strip().lower(),
                "_figureSnapshot": gate["figureSnapshot"],
                "_publicationEvidenceEntry": gate["entry"],
                "_publicationEvidenceManifestSnapshot": gate[
                    "manifestSnapshot"
                ],
            }
        )
        existing_figure_keys.add(gate_key)
    report_title = str(report_identity_value.get("title", STANDARD_REPORT_TITLE) or STANDARD_REPORT_TITLE)
    if route_profile.get("radiomicsEvidence") is not True:
        report_title = "%s%s" % (
            route_label,
            "探索性研究报告（非正式验证）"
            if report_identity_value.get("exploratory") is True
            else "研究报告",
        )
    cohort = validation_mode_text(base_summary)
    expected_reports = {}
    if report_artifacts is not None:
        normalized_reports = _normalized_report_artifacts(report_artifacts)
        if {item["format"] for item in normalized_reports} != {"html", "docx", "pdf"}:
            raise PipelineInputError("论文交付包缺少三种正式报告的已知 SHA-256 绑定。")
        expected_reports = {item["format"]: item for item in normalized_reports}

    for report_format in ("html", "docx", "pdf"):
        source_path = report_dir / ("formal_report." + report_format)
        snapshot, issue = _snapshot_current_output_figure(source_path, base_output)
        if snapshot is None:
            raise PipelineInputError("论文交付包无法冻结 %s 报告：%s" % (report_format.upper(), issue))
        expected = expected_reports.get(report_format)
        if expected and (
            snapshot.relative_path != str(expected.get("path", "") or "").replace("\\", "/")
            or snapshot.sha256 != expected.get("sha256")
            or snapshot.size_bytes != int(expected.get("sizeBytes", -1))
        ):
            raise PipelineInputError(
                "论文交付包中的 %s 报告与已知 SHA-256 快照不一致。" % report_format.upper()
            )
        relative = "formal_report." + report_format
        _write_publication_bytes(temporary_dir, relative, snapshot.data)
        manifest_rows.append(
            _publication_file_row(
                report_title + "（" + report_format.upper() + "）",
                "formal_report",
                cohort,
                "本次运行生成的正式研究报告。",
                relative,
                snapshot.data,
            )
        )

    figure_index = 0
    table_index = 0
    anonymous_representative_explanation_included = False
    for record in figure_records_value:
        record_key = str(record.get("key", "") or "")
        if record_key in {
            "modelComparisonPath",
            "radiomicsValidationProbabilityPath",
            "modalityValidationProbabilityPath",
            "nomogramPath",
        } and not modality_specific_labeled:
            omitted_publication_items.append(
                {
                    "artifact": record_key,
                    "reason": "missing_route_modality_label_contract",
                }
            )
            continue
        if record_key == "radiomicsScoreDistributionPath":
            contract_snapshot = rad_score_contract.get("figureSnapshot")
            record_snapshot = record.get("_figureSnapshot")
            if (
                not isinstance(contract_snapshot, ReportFigureSnapshot)
                or not isinstance(record_snapshot, ReportFigureSnapshot)
                or contract_snapshot.sha256 != record_snapshot.sha256
                or contract_snapshot.relative_path != record_snapshot.relative_path
            ):
                omitted_publication_items.append(
                    {
                        "artifact": record_key,
                        "reason": "missing_or_invalid_secondary_rad_score_formula_contract",
                        "requiredEvidence": (
                            "secondary holdout role plus frozen formula CSV and matching SHA-256"
                        ),
                    }
                )
                continue
            record["_radScoreContract"] = dict(rad_score_contract)
        if record_key in PUBLICATION_DATA_GATE_FIGURE_KEYS:
            gate = next(
                (
                    value
                    for value in validated_data_gates.values()
                    if str(value.get("figureKey", "")) == record_key
                ),
                None,
            )
            snapshot = record.get("_figureSnapshot")
            if (
                gate is None
                or not isinstance(snapshot, ReportFigureSnapshot)
                or snapshot.sha256 != gate["figureSnapshot"].sha256
                or snapshot.relative_path
                != gate["figureSnapshot"].relative_path
            ):
                continue
            record["_publicationEvidenceEntry"] = gate["entry"]
            record["_publicationEvidenceManifestSnapshot"] = gate[
                "manifestSnapshot"
            ]
        snapshot = record.get("_figureSnapshot")
        if (
            not isinstance(snapshot, ReportFigureSnapshot)
            or str(record.get("key", "") or "") not in FIGURE_KEYS
            or not _snapshot_bound_to_record(snapshot, record, base_output)
        ):
            continue
        suffix = snapshot.suffix if snapshot.suffix in {".png", ".jpg", ".jpeg", ".svg", ".pdf", ".tif", ".tiff"} else ""
        if not suffix:
            continue
        figure_index += 1
        key = "".join(
            character if character.isalnum() else "_"
            for character in _publication_figure_filename_key(
                record.get("key", "figure"),
                route_profile,
            )
        ).strip("_")[:48] or "figure"
        relative = "figures/FIG{0:02d}_{1}{2}".format(figure_index, key, suffix)
        _write_publication_bytes(temporary_dir, relative, snapshot.data)
        source_summary = advanced_summary if record.get("source") == "advanced" else base_summary
        is_anonymous_local_explanation_figure = record_key in {
            "shapWaterfallPath",
            "shapForcePath",
        }
        if is_anonymous_local_explanation_figure:
            anonymous_representative_explanation_included = True
        manifest_rows.append(
            _publication_file_row(
                _publication_figure_title(record, route_profile),
                str(record.get("sourceLabel", record.get("source", "analysis")) or "analysis"),
                validation_mode_text(source_summary),
                (
                    "一例无标识符匿名代表病例的局部 SHAP 解释图；图像内容来自本次运行冻结快照。"
                    if is_anonymous_local_explanation_figure
                    else "聚合科研结果图；图像内容来自本次运行冻结快照。"
                ),
                relative,
                snapshot.data,
            )
        )
        # A sibling Table 1 CSV has no producer-authenticated row-role
        # contract. Header/value heuristics cannot distinguish aggregate labels
        # from pseudonymous case codes (for example A001/B002), so the
        # publication handoff retains only the rendered figure/formal reports.

    for title, source, source_path, required, allowed, max_rows in _publication_summary_table_specs(
        base_summary,
        manifest=manifest,
    ):
        if source == "radiomics_score_formula" and not rad_score_contract:
            omitted_publication_items.append(
                {
                    "artifact": source,
                    "reason": "missing_or_invalid_secondary_rad_score_formula_contract",
                    "requiredEvidence": (
                        "secondary holdout role plus frozen formula CSV and matching SHA-256"
                    ),
                }
            )
            continue
        if source in {
            "locked_model_comparison",
            "locked_model_comparison_roc",
            "delong_model_comparison",
        } and not modality_specific_labeled:
            omitted_publication_items.append(
                {
                    "artifact": source,
                    "reason": "missing_route_modality_label_contract",
                }
            )
            continue
        snapshot, issue = _snapshot_current_output_figure(source_path, base_output)
        if snapshot is None:
            raise PipelineInputError("论文聚合表无法形成稳定快照：%s（%s）" % (title, issue))
        if not _publication_csv_is_aggregate(
            snapshot.data,
            required,
            allowed,
            max_rows=max_rows,
        ):
            raise PipelineInputError("论文聚合表 schema 或隐私筛选未通过：%s" % title)
        if source in {"shap_waterfall", "shap_force"} and not _publication_shap_explanation_is_anonymous(
            snapshot.data
        ):
            raise PipelineInputError("SHAP 解释表未通过匿名性声明复核：%s" % title)
        if source == "radiomics_score_formula" and not _publication_rad_score_formula_is_valid(
            snapshot.data,
            base_summary.get("radiomicsScoreFormulaSha256"),
        ):
            raise PipelineInputError("Rad-score 冻结公式 hash 或公式合同复核失败。")
        is_anonymous_local_explanation = source in {"shap_waterfall", "shap_force"}
        if is_anonymous_local_explanation:
            anonymous_representative_explanation_included = True
        table_index += 1
        table_relative = "tables/TAB{0:02d}_{1}.csv".format(table_index, source)
        _write_publication_bytes(temporary_dir, table_relative, snapshot.data)
        manifest_rows.append(
            _publication_file_row(
                title,
                source,
                cohort,
                (
                    "一例无标识符匿名代表病例的局部 SHAP 贡献、log-odds 与最终概率；"
                    "不含患者 ID、原始路径或批量预测。"
                    if is_anonymous_local_explanation
                    else "仅含聚合方法或性能统计；已按固定 schema 拒绝患者标识、预测行、风险评分和原始路径。"
                ),
                table_relative,
                snapshot.data,
            )
        )

    cluster_metadata_path = str(
        base_summary.get("annotatedFeatureClusterMetadataPath", "") or ""
    ).strip()
    if cluster_metadata_path:
        metadata_snapshot, issue = _snapshot_current_output_figure(
            cluster_metadata_path,
            base_output,
        )
        if metadata_snapshot is None:
            raise PipelineInputError("特征聚类元数据无法形成稳定快照：%s" % issue)
        if not _publication_cluster_metadata_is_anonymous(metadata_snapshot.data):
            raise PipelineInputError("特征聚类元数据 schema 或匿名性筛选未通过。")
        metadata_relative = "manifest/annotated_feature_cluster_metadata.json"
        _write_publication_bytes(
            temporary_dir,
            metadata_relative,
            metadata_snapshot.data,
        )
        manifest_rows.append(
            _publication_file_row(
                "带临床注释的特征聚类元数据",
                "annotated_feature_cluster",
                cohort,
                "仅含开发集范围、匿名性声明、特征顺序与聚类方法；不含患者标识。",
                metadata_relative,
                metadata_snapshot.data,
            )
        )

    if validated_data_gates and isinstance(
        evidence_manifest_snapshot,
        ReportFigureSnapshot,
    ):
        evidence_relative = "manifest/publication_evidence_manifest.json"
        _write_publication_bytes(
            temporary_dir,
            evidence_relative,
            evidence_manifest_snapshot.data,
        )
        manifest_rows.append(
            _publication_file_row(
                "高阶分析数据门控证据清单",
                "fixed_schema_publication_evidence",
                cohort,
                "仅含固定枚举、聚合计数、相对图路径与当前运行 SHA-256；不含患者标识。",
                evidence_relative,
                evidence_manifest_snapshot.data,
            )
        )

    external_gate = validated_data_gates.get("external_validation")
    external_aggregate_snapshot = (
        external_gate.get("aggregateEvidenceSnapshot")
        if isinstance(external_gate, dict)
        else None
    )
    if isinstance(external_aggregate_snapshot, ReportFigureSnapshot):
        aggregate_relative = (
            "manifest/external_validation_aggregate_evidence.csv"
        )
        _write_publication_bytes(
            temporary_dir,
            aggregate_relative,
            external_aggregate_snapshot.data,
        )
        manifest_rows.append(
            _publication_file_row(
                "独立外部验证聚合评估证据",
                "fixed_schema_external_validation_aggregate_evidence",
                cohort,
                "每个中心一行的聚合样本计数、队列指纹与性能区间；不含患者标识或逐例预测。",
                aggregate_relative,
                external_aggregate_snapshot.data,
            )
        )

    checklist_path = report_dir / "reporting_checklist.csv"
    if checklist_path.exists():
        checklist_snapshot, issue = _snapshot_current_output_figure(
            checklist_path,
            base_output,
        )
        if checklist_snapshot is None:
            raise PipelineInputError("报告检查表无法形成稳定快照：%s" % issue)
        checklist_payload = checklist_snapshot.data
        if not _publication_checklist_is_aggregate(checklist_payload):
            raise PipelineInputError("报告检查表 schema 或隐私筛选未通过。")
        table_index += 1
        relative = "tables/TAB{0:02d}_reporting_checklist.csv".format(table_index)
        _write_publication_bytes(temporary_dir, relative, checklist_payload)
        manifest_rows.append(
            _publication_file_row(
                "报告规范检查表",
                "reporting_checklist",
                cohort,
                "聚合报告规范检查结果；不含患者级记录。",
                relative,
                checklist_payload,
            )
        )

    runtime_evidence = _publication_runtime_evidence(base_output)
    methods_markdown = _publication_methods_markdown(
        manifest,
        protocol_config,
        base_summary,
        advanced_summary,
        runtime_evidence=runtime_evidence,
    )
    for relative, payload, title in (
        ("methods/Methods.md", methods_markdown.encode("utf-8"), "论文 Methods 素材（Markdown）"),
        ("methods/Methods.html", _publication_methods_html(methods_markdown).encode("utf-8"), "论文 Methods 素材（HTML）"),
    ):
        _write_publication_bytes(temporary_dir, relative, payload)
        manifest_rows.append(
            _publication_file_row(
                title,
                "runtime_config_allowlist",
                cohort,
                "仅转写本次运行已记录的方法参数；未记录字段不补写。",
                relative,
                payload,
            )
        )

    reproducibility = {
        "schema": "huangsir.radiomics.publication_reproducibility.v1",
        "taskId": _publication_scalar(manifest.get("taskId")),
        "experimentId": (
            str(manifest.get("experimentId", "") or "").strip()
            if str(manifest.get("experimentId", "") or "").strip()
            in PUBLICATION_ROUTE_PROFILES
            else "未记录"
        ),
        "experimentLabel": route_label,
        "featureModality": feature_label,
        "protocolId": _publication_scalar(protocol_config.get("protocolId")),
        "pythonVersion": platform.python_version(),
        "researchReadiness": _publication_scalar(
            report_identity_value.get("researchReadiness")
        ),
        "formalValidationEligible": (
            report_identity_value.get("formalValidationEligible")
            if isinstance(
                report_identity_value.get("formalValidationEligible"),
                bool,
            )
            else None
        ),
        "methodFields": [
            {"name": label, "value": _publication_scalar(value)}
            for label, value in _publication_methods_fields(
                manifest,
                protocol_config,
                base_summary,
                advanced_summary,
                runtime_evidence=runtime_evidence,
            )
        ],
        "includedFigureCount": int(figure_index),
        "includedTableCount": int(table_index),
        "privacy": {
            "patientLevelRowsIncluded": bool(anonymous_representative_explanation_included),
            "anonymousRepresentativeCaseExplanationIncluded": bool(
                anonymous_representative_explanation_included
            ),
            "identifiablePatientRowsIncluded": False,
            "bulkPatientLevelPredictionsIncluded": False,
            "predictionsIncluded": bool(anonymous_representative_explanation_included),
            "predictionScope": (
                "anonymous_representative_case_explanation_only"
                if anonymous_representative_explanation_included
                else "none"
            ),
            "riskScoresIncluded": False,
            "modelWeightsIncluded": False,
            "rawPathsIncluded": False,
        },
        "omittedArtifacts": omitted_publication_items,
    }
    reproducibility_payload = json.dumps(
        reproducibility,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")
    reproducibility_relative = "manifest/reproducibility_manifest.json"
    _write_publication_bytes(temporary_dir, reproducibility_relative, reproducibility_payload)
    manifest_rows.append(
        _publication_file_row(
            "可复现性清单",
            "runtime_config_allowlist",
            cohort,
            "非患者级运行配置与交付范围声明。",
            reproducibility_relative,
            reproducibility_payload,
        )
    )

    omission_payload = json.dumps(
        {
            "schema": "huangsir.radiomics.publication_omissions.v1",
            "experimentId": (
                str(manifest.get("experimentId", "") or "").strip()
                if str(manifest.get("experimentId", "") or "").strip()
                in PUBLICATION_ROUTE_PROFILES
                else "未记录"
            ),
            "experimentLabel": route_label,
            "items": omitted_publication_items,
            "policy": (
                "External validation, radiogenomics, subgroup and reader-study figures require "
                "fixed-schema provenance plus a current-output figure SHA-256. Route-specific "
                "model figures also require a matching upstream modality-label contract."
            ),
        },
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")
    omission_relative = "manifest/omitted_artifacts.json"
    _write_publication_bytes(temporary_dir, omission_relative, omission_payload)
    manifest_rows.append(
        _publication_file_row(
            "未收录产物与原因",
            "publication_safety_policy",
            cohort,
            "列出因缺少可信数据门控或路线模态标签契约而未收录的图表；不包含源路径。",
            omission_relative,
            omission_payload,
        )
    )

    omission_note = (
        "本次有 %d 项候选图表因缺少可信数据门控或与当前路线一致的上游模态标签契约而未收录；详见 `manifest/omitted_artifacts.json`。"
        % len(omitted_publication_items)
        if omitted_publication_items
        else "本次没有因数据门控或路线模态标签契约而省略候选图表。"
    )
    readme_markdown = """# 论文结果交付包

本目录汇总本次“{route_label}”路线运行中可直接审阅的正式报告、聚合科研图、汇总表和 Methods 素材。图表名称按“{feature_label}”标记；只收录本次运行实际登记并通过快照校验的结果。

{omission_note}

## 目录

- `formal_report.html/.docx/.pdf`：同一报告的三种格式。
- `figures/`：按 FIG 编号排列的本次运行聚合科研结果图。
- `tables/`：仅包含通过固定 schema 的聚合统计与报告规范检查表；Table 1 保留在结果图和正式报告中，不复制可能含患者代号的 sibling CSV。
- `methods/`：由真实运行配置转写的 Methods 素材；未记录字段明确标注。
- `manifest/deliverable_manifest.csv`：每项交付物的标题、来源、队列、图注、相对路径与 SHA-256。
- `manifest/reproducibility_manifest.json`：不含患者数据的可复现配置清单。

## 隐私与解释边界

本包不包含批量患者级 predictions、risk_scores、患者 ID 表、原始输入路径、模型权重、密钥或授权材料。若生成 SHAP 局部解释，包内会包含一例无标识符匿名代表病例的贡献、log-odds 与最终概率；它不是批量患者预测表。结果解释与投稿表述应以正式报告中的证据状态和警告为准。
""".format(
        route_label=route_label,
        feature_label=feature_label,
        omission_note=omission_note,
    )
    readme_html = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>论文结果交付包</title><style>body{{font-family:Arial,'Microsoft YaHei',sans-serif;max-width:920px;margin:36px auto;padding:0 20px;color:#203047;line-height:1.7}}code{{background:#eef4fa;padding:2px 5px;border-radius:4px}}</style></head><body><h1>论文结果交付包</h1><p>本目录汇总本次“{route_label}”路线运行的正式报告、聚合科研图、汇总表和 Methods 素材；图表按“{feature_label}”诚实标记。</p><p>{omission_note}</p><ul><li>正式报告：HTML / DOCX / PDF</li><li>figures：FIG 编号的聚合科研结果图</li><li>tables：仅固定 schema 聚合表；Table 1 sibling CSV 不进入交付包</li><li>methods：真实运行配置转写</li><li>manifest：交付与可复现性清单</li></ul><p><strong>隐私边界：</strong>不含批量患者级预测、风险评分、患者 ID 表、原始输入路径、模型权重、密钥或授权材料。若生成 SHAP 局部解释，可包含一例无标识符匿名代表病例的贡献、log-odds 与最终概率。</p></body></html>""".format(
        route_label=html.escape(route_label),
        feature_label=html.escape(feature_label),
        omission_note=html.escape(omission_note),
    )
    for relative, payload, title in (
        ("README.md", readme_markdown.encode("utf-8"), "交付包说明（Markdown）"),
        ("README.html", readme_html.encode("utf-8"), "交付包说明（HTML）"),
    ):
        _write_publication_bytes(temporary_dir, relative, payload)
        manifest_rows.append(
            _publication_file_row(
                title,
                "publication_package",
                cohort,
                "交付目录与隐私边界说明。",
                relative,
                payload,
            )
        )

    deliverable_manifest = temporary_dir / "manifest" / "deliverable_manifest.csv"
    deliverable_manifest.parent.mkdir(parents=True, exist_ok=True)
    with deliverable_manifest.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["title", "source", "cohort", "caption", "path", "sha256"],
        )
        writer.writeheader()
        writer.writerows(manifest_rows)

    temporary_dir.replace(package_dir)
    _write_deterministic_zip(package_dir, temporary_zip)
    temporary_zip.replace(zip_path)
    return {
        "packagePath": str(package_dir),
        "zipPath": str(zip_path),
        "deliverableManifestPath": str(package_dir / "manifest" / "deliverable_manifest.csv"),
        "reproducibilityManifestPath": str(package_dir / reproducibility_relative),
        "figureCount": int(figure_index),
        "tableCount": int(table_index),
        "fileCount": int(len(list(iter_files_no_reparse(package_dir)))),
        "zipSha256": file_digest(zip_path),
    }


def _manifest_output_root(manifest: Dict[str, object]):
    outputs = manifest.get("outputs", {})
    outputs = outputs if isinstance(outputs, dict) else {}
    output_root_text = str(outputs.get("outputDir", "") or "").strip()
    return Path(output_root_text) if output_root_text else None


def _filter_current_output_figures(
    records: Iterable[Dict[str, object]],
    output_root: Optional[Path],
    warnings: Optional[List[str]] = None,
) -> List[Dict[str, object]]:
    safe_records = []
    for record in records:
        if not isinstance(record, dict):
            continue
        snapshot = record.get("_figureSnapshot")
        if not _snapshot_bound_to_record(snapshot, record, output_root):
            snapshot, issue = _snapshot_current_output_figure(
                record.get("path", ""),
                output_root,
            )
        else:
            issue = ""
        if snapshot is None:
            if warnings is not None:
                _append_warning(
                    warnings,
                    "报告拒绝嵌入未绑定当前 Output 的图像：{0}（{1}）。".format(
                        str(record.get("title", "结果图")),
                        issue,
                    ),
                )
            continue
        safe_record = dict(record)
        safe_record["path"] = snapshot.path
        safe_record["outputRoot"] = Path(os.path.abspath(str(output_root)))
        safe_record["_figureSnapshot"] = snapshot
        if str(safe_record.get("key", "") or "") == "tableOnePath":
            table_state = str(record.get("_tableSnapshotState", "") or "").strip()
            table_snapshot = record.get("_tableSnapshot")
            table_issue = str(record.get("_tableSnapshotIssue", "") or "").strip()
            if table_state == "captured":
                if not _table_snapshot_bound_to_record(
                    table_snapshot,
                    safe_record,
                    safe_record["outputRoot"],
                ):
                    table_snapshot = None
                    table_state = "rejected"
                    table_issue = "Table 1 快照与当前记录绑定不一致"
            elif table_state in {"absent", "rejected"}:
                table_snapshot = None
            else:
                table_snapshot, table_issue = _snapshot_table_one_csv(
                    snapshot,
                    safe_record["outputRoot"],
                )
                table_state = (
                    "captured"
                    if table_snapshot is not None
                    else ("rejected" if table_issue else "absent")
                )
            safe_record["_tableSnapshot"] = table_snapshot
            safe_record["_tableSnapshotState"] = table_state
            safe_record["_tableSnapshotIssue"] = table_issue
            if table_state == "rejected" and warnings is not None:
                _append_warning(
                    warnings,
                    "Table 1 sibling CSV 未形成稳定快照，三个报告格式统一回退到冻结 PNG：{0}。".format(
                        table_issue or "未知快照错误"
                    ),
                )
        safe_records.append(safe_record)
    return safe_records


def is_independent_external(summary: Dict[str, object]) -> bool:
    """Self-asserted summary flags cannot establish independent provenance."""

    del summary
    return False


def validation_mode_text(summary: Dict[str, object]) -> str:
    mode = str(summary.get("validationMode", "") or "")
    if mode == "external_center":
        return "独立外部验证" if is_independent_external(summary) else "内部-外部/按中心留出验证（同一来源）"
    labels = {
        "nested_cv": "嵌套交叉验证",
        "repeated_nested_cv": "重复嵌套交叉验证",
        "stratified_holdout": "分层留出验证",
        "apparent_small_sample": "小样本表观评估",
    }
    if mode.startswith("out_of_fold_"):
        return "OOF 交叉验证"
    return labels.get(mode, value_text(mode))


CLASSIFICATION_CONTRACT_KEYS = {
    "targetColumn",
    "positiveClass",
    "positiveClassSource",
    "decisionThreshold",
    "thresholdSource",
}


def _is_classification_summary(summary: Dict[str, object]) -> bool:
    task = str(summary.get("task", "") or "").strip().casefold()
    if task:
        return task == "classification"
    classes = summary.get("classes")
    return bool(
        isinstance(classes, (list, tuple))
        or any(key in summary for key in CLASSIFICATION_CONTRACT_KEYS)
    )


def _is_multiclass_summary(summary: Dict[str, object]) -> bool:
    classes = summary.get("classes")
    return isinstance(classes, (list, tuple)) and len(classes) > 2


def classification_contract_value(summary: Dict[str, object], key: str) -> Optional[str]:
    """Render one outcome-contract value without inventing a binary contract.

    Multiclass runs deliberately show an explicit not-applicable marker instead
    of leaving blank cells that could be mistaken for a missing positive-class
    declaration.  Survival summaries return ``None`` so these rows disappear.
    """

    if not _is_classification_summary(summary):
        return None
    if _is_multiclass_summary(summary):
        return "不适用（多分类）"
    value = summary.get(key)
    if key == "positiveClassSource" and value not in (None, ""):
        text = str(value).strip()
        return POSITIVE_CLASS_SOURCE_LABELS.get(text, text)
    if key == "thresholdSource" and value not in (None, ""):
        text = str(value).strip()
        return THRESHOLD_SOURCE_LABELS.get(text, text)
    return value_text(value)


def classification_outcome_contract(
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    task_id: str = "",
    manifest: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Return the classification outcome binding used by every report format.

    Model summaries can prove which column the code executed against, but they
    cannot prove that the source label is a valid clinical reference standard.
    Keep those claims separate and never reconstruct a missing queue target
    from a downstream result file.
    """

    summaries = [base_summary or {}, advanced_summary or {}]
    explicitly_classification = str(task_id or "").strip().casefold() == "classification"
    if not explicitly_classification and not any(
        _is_classification_summary(summary) for summary in summaries
    ):
        return {
            "applicable": False,
            "status": "not_applicable_non_classification",
            "isBinary": False,
        }

    manifest_value = manifest if isinstance(manifest, dict) else {}
    clinical_schema = manifest_value.get("clinicalSchema", {})
    clinical_schema = clinical_schema if isinstance(clinical_schema, dict) else {}
    manifest_target = str(clinical_schema.get("classificationTarget", "") or "").strip()
    target_bindings = []
    missing_target_sources = []
    execution_keys = {
        "task",
        "classes",
        "samples",
        "auc",
        "validationMode",
        "positiveClass",
        "decisionThreshold",
        "targetColumn",
        "target",
    }
    for source, summary in (("base", summaries[0]), ("advanced", summaries[1])):
        has_execution_evidence = any(
            key in summary and summary.get(key) not in (None, "")
            for key in execution_keys
        )
        value = summary.get("targetColumn")
        key = "targetColumn"
        if value in (None, ""):
            value = summary.get("target")
            key = "target"
        target = str(value or "").strip()
        if target:
            target_bindings.append(
                {
                    "source": source,
                    "field": key,
                    "targetColumn": target,
                }
            )
        elif has_execution_evidence:
            missing_target_sources.append(source)
    observed_targets = []
    for binding in target_bindings:
        target = str(binding["targetColumn"])
        if target not in observed_targets:
            observed_targets.append(target)
    target_conflict = bool(
        len(observed_targets) > 1
        or (
            manifest_target
            and any(target != manifest_target for target in observed_targets)
        )
    )
    target_missing = bool(
        not manifest_target
        or not observed_targets
        or missing_target_sources
    )
    if target_conflict:
        target_status = "conflict"
    elif target_missing:
        target_status = "missing"
    else:
        target_status = "bound"
    target_column = manifest_target if target_status == "bound" else None
    contract_warnings = []
    if target_status == "conflict":
        contract_warnings.append(
            "分类目标列在队列清单、主模型或高级验证之间冲突；本报告不得解释分类方向、性能或临床效用。"
        )
    elif target_status == "missing":
        contract_warnings.append(
            "分类目标列未同时绑定队列清单与实际模型摘要；本报告不得宣称分类结局已被系统验证。"
        )
    contract_warnings.append(
        "系统未验证分类参考标准定义、判定时间窗与盲法；正式解释前必须由研究者人工核验。"
    )

    classes = next(
        (
            list(summary.get("classes", []))
            for summary in summaries
            if isinstance(summary.get("classes"), (list, tuple))
            and summary.get("classes")
        ),
        [],
    )

    def first_value(key: str):
        for summary in summaries:
            value = summary.get(key)
            if value not in (None, ""):
                return value
        return None

    positive_class = first_value("positiveClass")
    positive_source = first_value("positiveClassSource")
    decision_threshold = first_value("decisionThreshold")
    threshold_source = first_value("thresholdSource")
    observed_positive_classes = []
    for summary in summaries:
        value = summary.get("positiveClass")
        text = str(value or "").strip()
        if text and text not in observed_positive_classes:
            observed_positive_classes.append(text)
    positive_class_conflict = len(observed_positive_classes) > 1
    binary_complete = bool(
        positive_class not in (None, "")
        and positive_source not in (None, "")
        and decision_threshold is not None
        and threshold_source not in (None, "")
        and not positive_class_conflict
    )
    if target_conflict or positive_class_conflict:
        status = "conflict"
    elif target_status != "bound":
        status = "incomplete"
    elif len(classes) > 2:
        status = "not_applicable_multiclass"
    else:
        status = "bound" if binary_complete else "incomplete"

    common = {
        "status": status,
        "classes": classes,
        "targetColumn": target_column,
        "manifestTargetColumn": manifest_target or None,
        "targetColumnsObserved": observed_targets,
        "targetBindings": target_bindings,
        "missingTargetSources": missing_target_sources,
        "targetStatus": target_status,
        "targetBoundToExecution": target_status == "bound",
        "targetConflict": target_conflict,
        "referenceStandardStatus": "not_verified_by_system",
        "outcomeDefinitionComplete": False,
        "warnings": contract_warnings,
    }
    if len(classes) > 2:
        common.update(
            {
                "applicable": False,
                "isBinary": False,
                "positiveClass": None,
                "positiveClassSource": "not_applicable_multiclass",
                "decisionThreshold": None,
                "thresholdSource": "not_applicable_multiclass",
            }
        )
        return common

    common.update(
        {
            "applicable": True,
            "isBinary": True,
            "positiveClassesObserved": observed_positive_classes,
            "positiveClassConflict": positive_class_conflict,
            "positiveClass": positive_class,
            "positiveClassSource": positive_source,
            "decisionThreshold": decision_threshold,
            "thresholdSource": threshold_source,
            "thresholdTargetClass": first_value("thresholdTargetClass") or positive_class,
            "validationMode": str(base_summary.get("validationMode", "") or ""),
        }
    )
    return common


def classification_outcome_rows(contract: Dict[str, object]) -> List[Dict[str, str]]:
    """Return target/reference-standard rows for classification reports only."""

    if not isinstance(contract, dict) or "targetStatus" not in contract:
        return []
    target_status = str(contract.get("targetStatus", "") or "")
    if target_status == "bound":
        target_text = value_text(contract.get("targetColumn"))
    elif target_status == "conflict":
        manifest_target = value_text(contract.get("manifestTargetColumn"))
        observed = contract.get("targetColumnsObserved", [])
        observed = observed if isinstance(observed, list) else []
        target_text = "冲突（manifest={0}；执行={1}）".format(
            manifest_target,
            "、".join(str(value) for value in observed) or "未提供",
        )
    else:
        target_text = "未提供（未完成执行绑定）"
    reference_text = "not_verified_by_system（系统未验证参考标准定义、判定时间窗与盲法）"
    return [
        {"label": "分类目标列", "base": target_text, "advanced": target_text},
        {"label": "参考标准状态", "base": reference_text, "advanced": reference_text},
    ]


def metric_rows(base_summary: Dict[str, object], advanced_summary: Dict[str, object]) -> List[Dict[str, str]]:
    def class_counts_text(value: object) -> str:
        if not isinstance(value, dict) or not value:
            return "未提供"
        rows = []
        for label, count in sorted(value.items(), key=lambda item: str(item[0])):
            rows.append("{0}={1}".format(value_text(label), value_text(count)))
        return "；".join(rows)

    rows = []
    for key, label in SUMMARY_KEYS:
        base = base_summary.get(key)
        advanced = advanced_summary.get(key)
        if key in CLASSIFICATION_CONTRACT_KEYS:
            base_text = classification_contract_value(base_summary, key)
            advanced_text = classification_contract_value(advanced_summary, key)
            if base_text is None and advanced_text is None:
                continue
            base_text = base_text or "未提供"
            advanced_text = advanced_text or "未提供"
        else:
            if base in (None, "") and advanced in (None, ""):
                continue
            if key == "validationMode":
                base_text = validation_mode_text(base_summary)
                advanced_text = validation_mode_text(advanced_summary)
            elif key == "classCounts":
                base_text = class_counts_text(base)
                advanced_text = class_counts_text(advanced)
            else:
                base_text = value_text(base)
                advanced_text = value_text(advanced)
        rows.append(
            {
                "label": label,
                "base": base_text,
                "advanced": advanced_text,
            }
        )
    ci = advanced_summary.get("bootstrap95CI", {})
    if isinstance(ci, dict) and ci.get("lower95") is not None:
        lower = value_text(ci.get("lower95"))
        upper = value_text(ci.get("upper95"))
        rows.append(
            {
                "label": "Bootstrap 95% CI",
                "base": "-",
                "advanced": "{0} - {1}".format(lower, upper) if "不可计算" not in {lower, upper} else "不可计算",
            }
        )
    return rows


def _figure_summary_with_bound_siblings(summary: Dict[str, object]) -> Dict[str, object]:
    """Expose only aggregate siblings bound to a recorded modeling artifact.

    Some older analysis summaries predate dedicated fields for these two real
    figures.  We may recover them beside an explicitly recorded artifact from
    the same run, but never scan the analysis directory or collect a schematic
    or patient-level CSV by filename.
    """

    enriched = dict(summary)

    def add_sibling(target_key: str, source_keys: Iterable[str], filename: str) -> None:
        if str(enriched.get(target_key, "") or "").strip():
            return
        for source_key in source_keys:
            source_text = str(enriched.get(source_key, "") or "").strip()
            if source_text:
                enriched[target_key] = str(Path(source_text).parent / filename)
                return

    add_sibling(
        "featureCorrelationPath",
        ("lassoCoefficientPath", "selectedFeaturesPath"),
        "feature_correlation_heatmap.png",
    )
    add_sibling(
        "radiomicsValidationProbabilityPath",
        ("modelComparisonPath",),
        "radiomics_holdout_probability_distribution.png",
    )
    return enriched


def _figure_label_for_summary(
    key: str,
    summary: Dict[str, object],
    output_dir: Optional[Path],
) -> str:
    """Return a route- and evidence-aware title for formal report figures."""

    if key == "annotatedFeatureClusterPath":
        metadata_path = str(
            summary.get("annotatedFeatureClusterMetadataPath", "") or ""
        ).strip()
        if metadata_path and output_dir is not None:
            snapshot, _ = _snapshot_current_output_figure(
                metadata_path,
                output_dir,
            )
            if snapshot is not None:
                try:
                    payload = json.loads(snapshot.data.decode("utf-8-sig"))
                except (UnicodeError, json.JSONDecodeError):
                    payload = {}
                columns = (
                    payload.get("clinicalAnnotationColumns", [])
                    if isinstance(payload, dict)
                    else []
                )
                if (
                    isinstance(payload, dict)
                    and str(payload.get("clinicalAnnotationStatus", "") or "")
                    == "available"
                    and isinstance(columns, list)
                    and bool(columns)
                ):
                    return "带临床注释的特征层次聚类热图"
                if isinstance(payload, dict):
                    return "特征层次聚类热图（无可用临床注释条）"
        return "特征层次聚类热图（临床注释状态未证实）"

    modality_label = str(
        summary.get("modelFigureModalityLabel", "") or ""
    ).strip()
    modality_contract = str(
        summary.get("modelFigureLabelContract", "") or ""
    ).strip()
    trusted_modality_label = (
        modality_label
        if modality_label
        and modality_contract == "huangsir.modality_label.v1"
        else "路线特征"
    )
    if key == "modelComparisonPath":
        if str(summary.get("task", "") or "").strip().lower() == "survival":
            return (
                "内部 OOF：临床、%s与联合模型 C-index 及 bootstrap 95%% CI"
                % trusted_modality_label
            )
        return (
            "开发集（apparent）与锁定验证：临床、%s与联合模型 ROC、AUC 95%% CI 及 DeLong 比较"
            % trusted_modality_label
        )
    if key == "modalityValidationProbabilityPath":
        return "锁定验证 %s 模型预测概率分布（不含标识符）" % trusted_modality_label
    return FIGURE_LABELS.get(key, "结果图")


def _snapshot_base_curve_table(
    figure_snapshot: object,
    summary: Dict[str, object],
    key: str,
    output_dir: Optional[Path],
):
    """Validate the aggregate CSV bound to a base calibration/DCA figure.

    This is intentionally weaker than advanced point-level recomputation, but
    stronger than trusting a PNG.  It lets the formal report show the real base
    curve with an explicit aggregate-evidence label while the checklist keeps
    advanced validation as the higher evidentiary tier.
    """

    snapshot, issue = _snapshot_table_one_csv(figure_snapshot, output_dir)
    if snapshot is None:
        return None, {}, issue or "缺少同名聚合曲线 CSV"
    headers = set(snapshot.headers)
    forbidden = {
        "id",
        "patientid",
        "patient_id",
        "path",
        "filepath",
        "filename",
        "probabilitypositive",
        "target",
    }
    if {str(value).strip().casefold() for value in headers} & forbidden:
        return None, {}, "聚合曲线 CSV 含患者级、路径或逐病例预测字段"
    try:
        rows = list(
            csv.DictReader(
                io.StringIO(snapshot.data.decode("utf-8-sig"), newline="")
            )
        )
    except (UnicodeError, csv.Error):
        return None, {}, "聚合曲线 CSV 无法稳定解析"
    if not rows or len(rows) > 200:
        return None, {}, "聚合曲线 CSV 为空或行数超出聚合上限"

    mode = str(summary.get("validationMode", "") or "").strip()
    positive = str(summary.get("positiveClass", "") or "").strip()
    if not mode or not positive:
        return None, {}, "主模型摘要缺少验证模式或二分类正类绑定"

    def finite(row, column):
        try:
            value = float(row.get(column, ""))
        except (TypeError, ValueError):
            raise ValueError(column)
        if not math.isfinite(value):
            raise ValueError(column)
        return value

    try:
        if key == "calibrationPath":
            required = {
                "cohort",
                "bin",
                "samples",
                "observedEvents",
                "expectedEvents",
                "meanPredictedProbability",
                "observedFrequency",
                "positiveClass",
                "modelFitScope",
            }
            if not required.issubset(headers):
                return None, {}, "校准 CSV 缺少固定聚合 schema"
            cohorts = {str(row.get("cohort", "") or "").strip() for row in rows}
            expected_cohorts = (
                {"development_apparent", "locked_validation"}
                if mode == "stratified_holdout"
                else {"out_of_fold_exploratory"}
            )
            if cohorts != expected_cohorts:
                return None, {}, "校准 CSV 队列与主模型验证模式不一致"
            for row in rows:
                samples = finite(row, "samples")
                observed = finite(row, "observedEvents")
                expected = finite(row, "expectedEvents")
                mean_probability = finite(row, "meanPredictedProbability")
                observed_frequency = finite(row, "observedFrequency")
                if (
                    samples <= 0
                    or observed < 0
                    or expected < 0
                    or observed > samples
                    or expected > samples
                    or not 0.0 <= mean_probability <= 1.0
                    or not 0.0 <= observed_frequency <= 1.0
                    or str(row.get("positiveClass", "") or "").strip() != positive
                ):
                    return None, {}, "校准 CSV 的分组数值或正类绑定无效"
            if mode == "stratified_holdout":
                declared_samples = int(summary.get("validationSamples", 0) or 0)
                locked_samples = sum(
                    int(float(row["samples"]))
                    for row in rows
                    if row.get("cohort") == "locked_validation"
                )
                if declared_samples <= 0 or locked_samples != declared_samples:
                    return None, {}, "校准 CSV 的锁定验证样本数与摘要不一致"
            contract = {
                "task": "classification",
                "positiveClass": positive,
                "evaluationCohort": (
                    "locked_validation"
                    if mode == "stratified_holdout"
                    else "out_of_fold_exploratory"
                ),
                "validationMode": mode,
            }
        else:
            required = {
                "threshold",
                "modelNetBenefit",
                "treatAllNetBenefit",
                "treatNoneNetBenefit",
                "positiveClass",
                "evaluationCohort",
                "validationMode",
                "curveThresholdRole",
                "thresholdTargetClass",
            }
            if not required.issubset(headers):
                return None, {}, "DCA CSV 缺少固定聚合 schema"
            expected_cohort = "test" if mode == "stratified_holdout" else "oof"
            for row in rows:
                threshold = finite(row, "threshold")
                finite(row, "modelNetBenefit")
                finite(row, "treatAllNetBenefit")
                treat_none = finite(row, "treatNoneNetBenefit")
                if (
                    not 0.0 < threshold < 1.0
                    or abs(treat_none) > 1e-12
                    or str(row.get("positiveClass", "") or "").strip() != positive
                    or str(row.get("thresholdTargetClass", "") or "").strip()
                    != positive
                    or str(row.get("evaluationCohort", "") or "").strip()
                    != expected_cohort
                    or str(row.get("validationMode", "") or "").strip() != mode
                    or str(row.get("curveThresholdRole", "") or "").strip()
                    != "dca_threshold_probability_grid"
                ):
                    return None, {}, "DCA CSV 的阈值、队列或正类绑定无效"
            contract = {
                "task": "classification",
                "positiveClass": positive,
                "evaluationCohort": expected_cohort,
                "validationMode": mode,
            }
    except (TypeError, ValueError, OverflowError):
        return None, {}, "聚合曲线 CSV 含无效数值"
    return snapshot, contract, ""


def figure_records(
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    warnings: Optional[List[str]] = None,
    output_dir: Optional[Path] = None,
) -> List[Dict[str, object]]:
    result: List[Dict[str, object]] = []
    seen = set()
    snapshot_cache = {}
    configured = 0
    publication_gates = {}
    rad_score_contract = {}
    if output_dir is not None:
        publication_gates, _, _ = _publication_data_gate_evidence(
            Path(output_dir),
            base_summary,
        )
        rad_score_contract = _publication_rad_score_contract(
            Path(output_dir),
            base_summary,
        )
    source_summaries = []
    if is_completed_advanced_validation(advanced_summary):
        source_summaries.append(("advanced", "高级验证", advanced_summary))
    else:
        rejected_count = sum(
            1 for key in FIGURE_KEYS if str(advanced_summary.get(key, "") or "").strip()
        )
        if rejected_count:
            configured += rejected_count
            if warnings is not None:
                rejected_curves = any(
                    str(advanced_summary.get(key, "") or "").strip()
                    for key in ("calibrationPath", "decisionCurvePath")
                )
                message = "高级验证摘要未达到严格完成态，已拒绝嵌入其登记的结果图。"
                if rejected_curves:
                    message += " 校准/DCA 因此也未进入逐点重算合同复核。"
                _append_warning(warnings, message)
    source_summaries.append(("base", "主模型评估", base_summary))
    for source, source_label, raw_summary in source_summaries:
        summary = _figure_summary_with_bound_siblings(raw_summary)
        if source == "base":
            summary = dict(summary)
            for data_gate_key in PUBLICATION_DATA_GATE_FIGURE_KEYS:
                summary.pop(data_gate_key, None)
            for gate in publication_gates.values():
                summary[str(gate["figureKey"])] = str(
                    gate["figureSnapshot"].path
                )
            if not rad_score_contract:
                summary.pop("radiomicsScoreDistributionPath", None)
        for key in FIGURE_KEYS:
            value = str(summary.get(key, "") or "")
            if not value:
                continue
            figure_label = _figure_label_for_summary(key, summary, output_dir)
            configured += 1
            candidate = Path(value)
            if output_dir is not None and not candidate.is_absolute():
                candidate = Path(output_dir) / candidate
            snapshot_key = os.path.normcase(os.path.abspath(str(candidate)))
            figure_snapshot = snapshot_cache.get(snapshot_key)
            path_issue = ""
            if figure_snapshot is None:
                figure_snapshot, path_issue = _snapshot_current_output_figure(
                    value,
                    output_dir,
                )
                if figure_snapshot is not None:
                    snapshot_cache[snapshot_key] = figure_snapshot
            if figure_snapshot is None:
                if warnings is not None:
                    _append_warning(
                        warnings,
                        "结果图已拒绝：{0}的“{1}”{2}。".format(
                            source_label,
                            figure_label,
                            path_issue,
                        ),
                    )
                continue
            path = figure_snapshot.path
            curve_evidence = None
            base_curve_table_snapshot = None
            if source == "base" and key in {
                "calibrationPath",
                "decisionCurvePath",
            }:
                (
                    base_curve_table_snapshot,
                    base_curve_contract,
                    base_curve_issue,
                ) = _snapshot_base_curve_table(
                    figure_snapshot,
                    summary,
                    key,
                    output_dir,
                )
                if base_curve_table_snapshot is None:
                    if warnings is not None:
                        _append_warning(
                            warnings,
                            "主模型评估的{0}缺少通过 schema 与队列绑定复核的聚合曲线 CSV，"
                            "也未达到逐点重算合同，已拒绝嵌入正式报告：{1}。".format(
                                figure_label,
                                base_curve_issue,
                            ),
                        )
                    continue
                curve_evidence = {
                    "valid": True,
                    "contract": base_curve_contract,
                    "evidenceLevel": "aggregate_curve_table_not_pointwise_recomputed",
                }
                if warnings is not None:
                    _append_warning(
                        warnings,
                        "主模型评估的{0}已按冻结 PNG + 聚合曲线 CSV 嵌入；"
                        "该证据未达到高级验证逐病例预测重算层级。".format(figure_label),
                    )
            if source == "advanced" and key in {
                "calibrationPath",
                "decisionCurvePath",
            }:
                if output_dir is None:
                    if warnings is not None:
                        _append_warning(
                            warnings,
                            "高级验证的{0}缺少当前 Output 上下文，无法核对同队列预测契约，已拒绝嵌入。".format(
                                figure_label
                            ),
                        )
                    continue
                curve_evidence = validate_advanced_curve_evidence(
                    output_dir,
                    advanced_summary,
                    "calibration" if key == "calibrationPath" else "decisionCurve",
                )
                if curve_evidence.get("valid") is not True:
                    if warnings is not None:
                        _append_warning(
                            warnings,
                            "高级验证的{0}未通过同队列证据复核，已拒绝嵌入：{1}".format(
                                figure_label,
                                str(curve_evidence.get("reason", "证据无效")),
                            ),
                        )
                    continue
            dedupe_key = os.path.normcase(os.path.abspath(str(path)))
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            title = "{0}：{1}".format(
                source_label,
                figure_label,
            )
            if key in {"calibrationPath", "decisionCurvePath"}:
                if curve_evidence is not None:
                    contract = curve_evidence.get("contract", {})
                    contract = contract if isinstance(contract, dict) else {}
                    cohort = str(contract.get("evaluationCohort", "") or "").replace(
                        "_", "-"
                    )
                    if str(contract.get("task", "") or "") == "classification":
                        title += " · P({0}) · {1}".format(
                            str(contract.get("positiveClass", "") or "未声明正类"),
                            cohort or "队列未声明",
                        )
                    else:
                        try:
                            landmark_text = "{0:.3g}".format(
                                float(contract.get("horizon"))
                            )
                        except (TypeError, ValueError):
                            landmark_text = "未声明"
                        title += " · IPCW t={0} {1} · {2}".format(
                            landmark_text,
                            str(contract.get("timeUnit", "") or "unit not declared"),
                            cohort or "队列未声明",
                        )
                elif source == "base":
                    positive = str(summary.get("positiveClass", "") or "").strip()
                    if positive:
                        title += " · P({0}) · {1}".format(
                            positive,
                            validation_mode_text(summary),
                        )
            record = {
                "key": key,
                "path": path,
                "outputRoot": Path(os.path.abspath(str(output_dir))),
                "source": source,
                "sourceLabel": source_label,
                "title": title,
                "task": str(summary.get("task", "") or "").strip().lower(),
                "_figureSnapshot": figure_snapshot,
            }
            if key in PUBLICATION_DATA_GATE_FIGURE_KEYS:
                matching_gate = next(
                    (
                        gate
                        for gate in publication_gates.values()
                        if str(gate.get("figureKey", "")) == key
                    ),
                    None,
                )
                if matching_gate is None:
                    continue
                record["_publicationEvidenceEntry"] = matching_gate["entry"]
                record["_publicationEvidenceManifestSnapshot"] = matching_gate[
                    "manifestSnapshot"
                ]
            if key == "radiomicsScoreDistributionPath":
                record["_radScoreContract"] = dict(rad_score_contract)
            if base_curve_table_snapshot is not None:
                record["_tableSnapshot"] = base_curve_table_snapshot
                record["_tableSnapshotIssue"] = ""
                record["_tableSnapshotState"] = "captured"
            if key == "tableOnePath":
                table_snapshot, table_issue = _snapshot_table_one_csv(
                    figure_snapshot,
                    output_dir,
                )
                record["_tableSnapshot"] = table_snapshot
                record["_tableSnapshotIssue"] = table_issue
                record["_tableSnapshotState"] = (
                    "captured"
                    if table_snapshot is not None
                    else ("rejected" if table_issue else "absent")
                )
                if table_issue and warnings is not None:
                    _append_warning(
                        warnings,
                        "Table 1 sibling CSV 未形成稳定快照，三个报告格式统一回退到冻结 PNG：{0}。".format(
                            table_issue
                        ),
                    )
            result.append(record)
    if output_dir is not None:
        for manifest_key, source_label in (
            ("habitatSpatialFigureManifest", "生境空间分析"),
            ("habitatModelFigureManifest", "生境模型分析"),
        ):
            figure_manifest = base_summary.get(manifest_key, {})
            if not isinstance(figure_manifest, dict):
                continue
            figure_entries = figure_manifest.get("figures", [])
            if not isinstance(figure_entries, list):
                continue
            for entry in figure_entries:
                if not isinstance(entry, dict):
                    continue
                status = str(entry.get("status", "") or "").strip().lower()
                value = str(entry.get("path", entry.get("outputPath", "")) or "").strip()
                if status not in {"generated", "completed"} or not value:
                    continue
                configured += 1
                figure_snapshot, path_issue = _snapshot_current_output_figure(
                    value,
                    output_dir,
                )
                if figure_snapshot is None:
                    if warnings is not None:
                        _append_warning(
                            warnings,
                            "结果图已拒绝：{0}的“{1}”{2}。".format(
                                source_label,
                                str(entry.get("titleZh", entry.get("title", "结果图")) or "结果图"),
                                path_issue,
                            ),
                        )
                    continue
                dedupe_key = os.path.normcase(os.path.abspath(str(figure_snapshot.path)))
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                result.append(
                    {
                        "key": str(
                            entry.get(
                                "figureId",
                                entry.get("key", manifest_key),
                            )
                            or manifest_key
                        ),
                        "path": figure_snapshot.path,
                        "outputRoot": Path(os.path.abspath(str(output_dir))),
                        "source": "base",
                        "sourceLabel": source_label,
                        "title": "{0}：{1}".format(
                            source_label,
                            str(entry.get("titleZh", entry.get("title", "结果图")) or "结果图"),
                        ),
                        "caption": str(entry.get("caption", "") or ""),
                        "caveats": list(entry.get("caveats", []) or []),
                        "_figureSnapshot": figure_snapshot,
                    }
                )
    if not result and warnings is not None:
        if configured:
            _append_warning(warnings, "已登记的结果图均不可读取，正式报告未嵌入任何图像。")
        else:
            _append_warning(warnings, "本次运行未登记可嵌入的结果图，需核对上游绘图步骤与报告输入。")
    return result


def figure_paths(
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    output_dir: Optional[Path] = None,
) -> List[Path]:
    """Backward-compatible path-only view used by external callers."""
    return [
        record["path"]
        for record in figure_records(
            base_summary,
            advanced_summary,
            output_dir=output_dir,
        )
    ]


def combined_warnings(advanced_summary: Dict[str, object], report_warnings: Optional[List[str]] = None) -> List[str]:
    result: List[str] = []
    values = advanced_summary.get("warnings", [])
    if not isinstance(values, list):
        values = [values] if values else []
    for value in list(values) + list(report_warnings or []):
        _append_warning(result, value_text(value))
    if str(advanced_summary.get("validationMode", "") or "") == "external_center" and not is_independent_external(advanced_summary):
        _append_warning(
            result,
            "按中心留出队列来自同一数据来源，仅属于内部-外部验证，不能表述为独立外部验证。",
        )
    return result


def _checklist_source_lines(checklist: Dict[str, object]) -> List[str]:
    lines = []
    sources = checklist.get("sources", [])
    sources = sources if isinstance(sources, list) else []
    for source in sources:
        if not isinstance(source, dict):
            continue
        label = str(source.get("label", "") or "").strip()
        url = str(source.get("url", "") or "").strip()
        if label and url:
            lines.append("{0}: {1}".format(label, url))
    return lines


def table_one_data(
    record: Dict[str, object],
    max_rows: int = 200,
    report_warnings: Optional[List[str]] = None,
):
    if str(record.get("key", "")) != "tableOnePath":
        return [], []
    output_root_value = record.get("outputRoot")
    if output_root_value in (None, ""):
        if report_warnings is not None:
            _append_warning(
                report_warnings,
                "Table 1 结构化 CSV 缺少当前 Output 绑定，已拒绝读取。",
            )
        return [], []
    output_root = Path(str(output_root_value))
    snapshot = record.get("_tableSnapshot")
    if not _table_snapshot_bound_to_record(snapshot, record, output_root):
        issue = str(record.get("_tableSnapshotIssue", "") or "").strip()
        if issue and report_warnings is not None:
            _append_warning(
                report_warnings,
                "Table 1 结构化 CSV 快照不可用，已回退冻结 PNG：{0}。".format(issue),
            )
        return [], []
    row_limit = max(0, int(max_rows))
    return (
        list(snapshot.headers),
        [list(row) for row in snapshot.rows[:row_limit]],
    )


def build_html(
    output_path: Path,
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    artifacts: List[Dict[str, object]],
    checklist: Optional[Dict[str, object]] = None,
    figures_value: Optional[List[Dict[str, object]]] = None,
    report_warnings: Optional[List[str]] = None,
    report_identity_value: Optional[Dict[str, object]] = None,
    consumed_figures: Optional[List[Dict[str, object]]] = None,
    consumed_tables: Optional[List[Dict[str, object]]] = None,
) -> None:
    identity = report_identity_value or resolve_report_identity(manifest, base_summary, advanced_summary)
    report_title = str(identity.get("title", STANDARD_REPORT_TITLE))
    report_eyebrow = str(identity.get("eyebrow", "Research Evidence Report"))
    protocol = protocol_config.get("protocol", {}) if isinstance(protocol_config.get("protocol", {}), dict) else {}
    survival_contract = build_survival_outcome_contract(
        manifest,
        protocol_config,
        base_summary,
        advanced_summary,
        str(manifest.get("taskId", "") or ""),
    )
    classification_contract = classification_outcome_contract(
        base_summary,
        advanced_summary,
        task_id=str(manifest.get("taskId", "") or ""),
        manifest=manifest,
    )
    rows = (
        classification_outcome_rows(classification_contract)
        + survival_outcome_rows(survival_contract)
        + metric_rows(base_summary, advanced_summary)
    )
    metric_html = "".join(
        f"<tr><th>{html.escape(row['label'])}</th><td>{html.escape(row['base'])}</td><td>{html.escape(row['advanced'])}</td></tr>"
        for row in rows
    )
    output_root = _manifest_output_root(manifest)
    figures = []
    figure_values = (
        figures_value
        if figures_value is not None
        else figure_records(base_summary, advanced_summary, output_dir=output_root)
    )
    figure_values = _filter_current_output_figures(
        figure_values,
        output_root,
        report_warnings,
    )
    consumed_figure_records = []
    consumed_table_records = []
    for record in figure_values:
        title = str(record.get("title", "结果图"))
        headers, table_rows = table_one_data(
            record,
            report_warnings=report_warnings,
        )
        if headers and table_rows:
            table_head = "".join(
                "<th>{0}</th>".format(html.escape(str(value))) for value in headers
            )
            table_body = "".join(
                "<tr>{0}</tr>".format(
                    "".join(
                        "<td>{0}</td>".format(
                            html.escape(str(row[index] if index < len(row) else ""))
                        )
                        for index in range(len(headers))
                    )
                )
                for row in table_rows
            )
            figures.append(
                '<figure class="table-figure"><div class="table-scroll">'
                '<table class="table-one"><thead><tr>{0}</tr></thead><tbody>{1}</tbody></table>'
                '</div><figcaption>{2}；完整表格同时保存在结构化 CSV 产物中。</figcaption></figure>'.format(
                    table_head,
                    table_body,
                    html.escape(title),
                )
            )
            consumed_table_records.append(record)
            continue
        snapshot = record.get("_figureSnapshot")
        data_uri, image_issue = _html_figure_data_uri(snapshot)
        if data_uri is None:
            if report_warnings is not None:
                _append_warning(
                    report_warnings,
                    "HTML 未能嵌入“{0}”：{1}。".format(title, image_issue),
                )
            continue
        figures.append(
            f'<figure><img src="{data_uri}" alt="{html.escape(title)}"><figcaption>{html.escape(title)}</figcaption></figure>'
        )
        consumed_figure_records.append(record)
    warning_values = combined_warnings(advanced_summary, report_warnings)
    warnings_html = "".join(f"<li>{html.escape(str(item))}</li>" for item in warning_values) or "<li>本次运行未记录验证降级警告。</li>"
    reliability = str(base_summary.get("reliabilityNote", "") or "")
    checklist_section = ""
    if checklist:
        try:
            from medradiomics.pipeline.step6_reporting.reporting_checklist import checklist_html

            checklist_section = f'<section><h2>运行证据主题映射（非官方 18 项）</h2>{checklist_html(checklist)}</section>'
        except Exception:  # noqa: BLE001
            checklist_section = ""
    subtitle = report_subtitle(manifest, protocol)
    generated = datetime.now().isoformat(timespec="seconds")
    hash_coverage = artifact_hash_coverage(artifacts)
    if hash_coverage["status"] == "complete_sha256":
        traceability_text = (
            "共记录 {0} 个文件；全部产物的相对路径、大小、修改时间与 SHA-256 均已记录于清单。"
        ).format(hash_coverage["artifactCount"])
    elif hash_coverage["status"] == "no_artifacts":
        traceability_text = "本次未记录可追溯产物，不能宣称存在文件哈希覆盖。"
    else:
        traceability_text = (
            "共记录 {0} 个文件；其中 {1} 个具有 SHA-256，{2} 个仅记录 metadata_only，"
            "另有 {3} 个未完成哈希。清单仅表示实际覆盖范围，不代表全量哈希。"
        ).format(
            hash_coverage["artifactCount"],
            hash_coverage["sha256Count"],
            hash_coverage["metadataOnlyCount"],
            hash_coverage["unverifiedCount"],
        )
    document = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(report_title)}</title>
<style>
:root{{--ink:#28322f;--muted:#68736f;--paper:#fbfaf7;--line:#dfe3de;--blue:#52798a;--green:#6e8d7f;--red:#a76769;--gold:#b49755}}
*{{box-sizing:border-box}} body{{margin:0;background:#eef1ee;color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;line-height:1.6}}
.page{{max-width:1180px;margin:32px auto;background:var(--paper);border:1px solid var(--line);box-shadow:0 20px 60px rgba(35,49,43,.08)}}
header{{padding:46px 52px 38px;background:linear-gradient(135deg,#355962,#627e71 58%,#8b7366);color:white}}
.eyebrow{{font-size:13px;font-weight:700;letter-spacing:0;text-transform:uppercase;opacity:.76}} h1{{margin:8px 0 4px;font-size:36px;letter-spacing:0}} .subtitle{{opacity:.82}}
main{{padding:36px 52px 52px}} section{{padding:26px 0;border-bottom:1px solid var(--line)}} section:last-child{{border:0}} h2{{margin:0 0 14px;font-size:22px;letter-spacing:0}}
.facts{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}} .fact{{padding:16px;border:1px solid var(--line);background:white}} .fact span{{display:block;color:var(--muted);font-size:13px}} .fact strong{{display:block;margin-top:5px;font-size:18px}}
table{{width:100%;border-collapse:collapse;background:white}} th,td{{padding:12px 14px;border-bottom:1px solid var(--line);text-align:left}} thead th{{background:#f0f3ef;font-size:13px}} tbody th{{width:28%;font-weight:650}}
  .figures{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}} figure{{margin:0;padding:12px;background:white;border:1px solid var(--line)}} img{{display:block;width:100%;max-height:430px;object-fit:contain}} figcaption{{padding-top:8px;color:var(--muted);font-size:13px}}
  .table-figure{{grid-column:1/-1}} .table-scroll{{max-height:640px;overflow:auto;border:1px solid var(--line)}} .table-one{{font-size:13px}} .table-one th{{position:sticky;top:0;background:#355962;color:white;z-index:1}} .table-one td,.table-one th{{padding:8px 10px;vertical-align:top}}
.note{{padding:16px 18px;border-left:4px solid var(--gold);background:#f5f1e7}} code{{font-family:Consolas,monospace;font-size:12px}} footer{{padding:18px 52px;background:#f0f3ef;color:var(--muted);font-size:12px}}
@media(max-width:760px){{.page{{margin:0}}header,main,footer{{padding-left:22px;padding-right:22px}}.facts,.figures{{grid-template-columns:1fr}}}}
@media print{{body{{background:white}}.page{{margin:0;max-width:none;box-shadow:none;border:0}}}}
</style>
</head>
<body><article class="page">
<header><div class="eyebrow">{html.escape(report_eyebrow)}</div><h1>{html.escape(report_title)}</h1><div class="subtitle">{html.escape(subtitle)}</div></header>
<main>
<section><h2>研究配置</h2><div class="facts">
<div class="fact"><span>研究方案</span><strong>{html.escape(str(protocol.get('code','-')))}</strong></div>
<div class="fact"><span>服务等级</span><strong>{html.escape(str(protocol.get('tier','-')))}</strong></div>
<div class="fact"><span>中心字段</span><strong>{html.escape(str(advanced_summary.get('centerColumn','未识别') or '未识别'))}</strong></div>
<div class="fact"><span>生成时间</span><strong>{html.escape(generated)}</strong></div>
</div><p>{html.escape(str(protocol.get('caption','')))}</p></section>
<section><h2>核心结果</h2><table><thead><tr><th>指标</th><th>主模型</th><th>高级验证</th></tr></thead><tbody>{metric_html}</tbody></table></section>
<section><h2>可信度与边界</h2><div class="note">{html.escape(reliability or '本报告记录算法输出，不替代独立临床验证与统计审阅。')}</div><ul>{warnings_html}</ul></section>
{checklist_section}
<section><h2>结果图</h2><div class="figures">{''.join(figures) if figures else '<p>本次运行未发现可嵌入的结果图。</p>'}</div></section>
<section><h2>可追溯产物</h2><p>{html.escape(traceability_text)}详情位于 <code>artifact_manifest.csv</code> 和 <code>report_provenance.json</code>。</p></section>
</main><footer>黄老师影像组学系统 · 自动生成研究记录 · 结果需结合研究设计、样本质量与外部验证解释</footer>
</article></body></html>"""
    temporary = output_path.with_name(
        ".{0}.{1}.tmp".format(output_path.name, os.getpid())
    )
    try:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            handle.write(document)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temporary), str(output_path))
    finally:
        try:
            if temporary.exists():
                temporary.unlink()
        except OSError:
            pass
    for record in consumed_figure_records:
        _record_consumed_figure(consumed_figures, record)
    for record in consumed_table_records:
        _record_consumed_table(consumed_tables, record)
    _prune_html_figure_assets(
        output_path.parent,
        [],
        report_warnings,
    )


def build_docx(
    output_path: Path,
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    checklist: Optional[Dict[str, object]] = None,
    figures_value: Optional[List[Dict[str, object]]] = None,
    report_warnings: Optional[List[str]] = None,
    report_identity_value: Optional[Dict[str, object]] = None,
    consumed_figures: Optional[List[Dict[str, object]]] = None,
    consumed_tables: Optional[List[Dict[str, object]]] = None,
) -> str:
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.image.image import Image as DocxImage
        from docx.shared import Inches, Pt
    except Exception as exc:  # noqa: BLE001
        return "python-docx unavailable: " + str(exc)
    protocol = protocol_config.get("protocol", {}) if isinstance(protocol_config.get("protocol", {}), dict) else {}
    identity = report_identity_value or resolve_report_identity(manifest, base_summary, advanced_summary)
    report_title = str(identity.get("title", STANDARD_REPORT_TITLE))
    document = Document()
    document.core_properties.title = report_title
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.78)
    section.right_margin = Inches(0.78)
    title = document.add_heading(report_title, level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = document.add_paragraph(report_subtitle(manifest, protocol))
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    document.add_heading("研究配置", level=1)
    document.add_paragraph(str(protocol.get("caption", "")))
    config_table = document.add_table(rows=0, cols=2)
    config_table.style = "Light Shading Accent 1"
    for label, value in (
        ("研究方案", protocol.get("code", "")),
        ("服务等级", protocol.get("tier", "")),
        (
            "验证模式",
            validation_mode_text(advanced_summary) if advanced_summary.get("validationMode") else validation_mode_text(base_summary),
        ),
        ("中心字段", advanced_summary.get("centerColumn", "未识别")),
    ):
        cells = config_table.add_row().cells
        cells[0].text = str(label)
        cells[1].text = value_text(value)
    survival_contract = build_survival_outcome_contract(
        manifest,
        protocol_config,
        base_summary,
        advanced_summary,
        str(manifest.get("taskId", "") or ""),
    )
    classification_contract = classification_outcome_contract(
        base_summary,
        advanced_summary,
        task_id=str(manifest.get("taskId", "") or ""),
        manifest=manifest,
    )
    document.add_heading("核心结果", level=1)
    table = document.add_table(rows=1, cols=3)
    table.style = "Light Shading Accent 1"
    table.rows[0].cells[0].text = "指标"
    table.rows[0].cells[1].text = "主模型"
    table.rows[0].cells[2].text = "高级验证"
    for row in (
        classification_outcome_rows(classification_contract)
        + survival_outcome_rows(survival_contract)
        + metric_rows(base_summary, advanced_summary)
    ):
        cells = table.add_row().cells
        cells[0].text = row["label"]
        cells[1].text = row["base"]
        cells[2].text = row["advanced"]
    document.add_heading("可信度与边界", level=1)
    document.add_paragraph(str(base_summary.get("reliabilityNote", "本报告记录算法输出，不替代独立临床验证。")))
    for warning in combined_warnings(advanced_summary, report_warnings):
        document.add_paragraph(str(warning), style="List Bullet")
    if checklist:
        try:
            from medradiomics.pipeline.step6_reporting.reporting_checklist import checklist_docx

            document.add_heading("运行证据主题映射（非官方 18 项）", level=1)
            checklist_docx(document, checklist)
        except Exception:  # noqa: BLE001
            pass
    figure_values = (
        figures_value
        if figures_value is not None
        else figure_records(
            base_summary,
            advanced_summary,
            output_dir=_manifest_output_root(manifest),
        )
    )
    figure_values = _filter_current_output_figures(
        figure_values,
        _manifest_output_root(manifest),
        report_warnings,
    )
    if figure_values:
        document.add_heading("结果图", level=1)
    consumed_records = []
    consumed_table_records = []
    for figure_index, record in enumerate(figure_values):
        figure_snapshot = record.get("_figureSnapshot")
        title_text = str(record.get("title", "结果图"))
        try:
            heading = document.add_heading(title_text, level=2)
            heading.paragraph_format.page_break_before = bool(figure_index)
            heading.paragraph_format.keep_with_next = True
            headers, table_rows = table_one_data(
                record,
                report_warnings=report_warnings,
            )
            if headers and table_rows:
                table_one = document.add_table(rows=1, cols=len(headers))
                try:
                    table_one.style = "Light Shading Accent 1"
                    table_one.autofit = True
                except Exception:  # noqa: BLE001
                    pass
                for column_index, header in enumerate(headers):
                    table_one.rows[0].cells[column_index].text = header
                for source_row in table_rows:
                    cells = table_one.add_row().cells
                    for column_index in range(len(headers)):
                        cells[column_index].text = source_row[column_index] if column_index < len(source_row) else ""
                table_note = document.add_paragraph("完整表格同时保存在结构化 CSV 产物中。")
                table_note.paragraph_format.keep_together = True
                consumed_table_records.append(record)
                continue
            if not isinstance(figure_snapshot, ReportFigureSnapshot):
                raise ValueError("report figure snapshot missing")
            image_metadata = DocxImage.from_blob(figure_snapshot.data)
            width_to_height = float(image_metadata.width) / float(image_metadata.height)
            render_width_inches = min(6.25, max(1.0, 8.0 * width_to_height))
            document.add_picture(
                io.BytesIO(figure_snapshot.data),
                width=Inches(render_width_inches),
            )
            consumed_records.append(record)
            paragraph = document.paragraphs[-1]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.keep_with_next = True
            paragraph.paragraph_format.keep_together = True
            caption = document.add_paragraph(title_text)
            caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
            caption.paragraph_format.keep_together = True
        except Exception:  # noqa: BLE001
            if report_warnings is not None:
                _append_warning(report_warnings, "DOCX 未能嵌入“{0}”：图像文件无法解码或格式不受支持。".format(title_text))
            continue
    for style in document.styles:
        try:
            style.font.name = "Microsoft YaHei"
            style.font.size = Pt(10.5)
        except Exception:  # noqa: BLE001
            continue
    document.save(str(output_path))
    for record in consumed_records:
        _record_consumed_figure(consumed_figures, record)
    for record in consumed_table_records:
        _record_consumed_table(consumed_tables, record)
    return "ok"


def build_pdf(
    output_path: Path,
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    checklist: Optional[Dict[str, object]] = None,
    figures_value: Optional[List[Dict[str, object]]] = None,
    report_warnings: Optional[List[str]] = None,
    report_identity_value: Optional[Dict[str, object]] = None,
    consumed_figures: Optional[List[Dict[str, object]]] = None,
    consumed_tables: Optional[List[Dict[str, object]]] = None,
) -> str:
    identity = report_identity_value or resolve_report_identity(manifest, base_summary, advanced_summary)
    report_title = str(identity.get("title", STANDARD_REPORT_TITLE))
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Image, LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except Exception:  # noqa: BLE001
        if report_warnings is not None:
            _append_warning(report_warnings, "当前环境未启用排版增强组件，PDF 已使用兼容渲染器生成。")
        return build_pdf_with_matplotlib(
            output_path,
            manifest,
            protocol_config,
            base_summary,
            advanced_summary,
            checklist=checklist,
            figures_value=figures_value,
            report_warnings=report_warnings,
            report_identity_value=identity,
            consumed_figures=consumed_figures,
            consumed_tables=consumed_tables,
        )
    font_name = "Helvetica"
    for candidate in (Path(r"C:\Windows\Fonts\msyh.ttc"), Path(r"C:\Windows\Fonts\simhei.ttf")):
        if candidate.exists():
            try:
                pdfmetrics.registerFont(TTFont("ReportChinese", str(candidate)))
                font_name = "ReportChinese"
                break
            except Exception:  # noqa: BLE001
                continue
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName=font_name,
        fontSize=23,
        leading=31,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#355962"),
        spaceAfter=7 * mm,
        wordWrap="CJK",
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["BodyText"],
        fontName=font_name,
        fontSize=10,
        leading=16,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#68736F"),
        spaceAfter=5 * mm,
        wordWrap="CJK",
    )
    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=14,
        leading=20,
        textColor=colors.HexColor("#355962"),
        spaceBefore=5 * mm,
        spaceAfter=3 * mm,
        wordWrap="CJK",
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontName=font_name,
        fontSize=9.3,
        leading=14.5,
        wordWrap="CJK",
    )
    small_style = ParagraphStyle(
        "ReportSmall",
        parent=body_style,
        fontSize=7.7,
        leading=10.5,
        textColor=colors.HexColor("#55635E"),
    )
    cell_style = ParagraphStyle(
        "ReportCell",
        parent=body_style,
        fontSize=8.1,
        leading=11.2,
        wordWrap="CJK",
    )
    document = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=report_title,
        author="黄老师影像组学系统",
    )
    protocol = protocol_config.get("protocol", {}) if isinstance(protocol_config.get("protocol", {}), dict) else {}

    def paragraph(value: object, style=body_style):
        escaped = html.escape(value_text(value)).replace("\n", "<br/>")
        return Paragraph(escaped, style)

    figure_values = (
        figures_value
        if figures_value is not None
        else figure_records(
            base_summary,
            advanced_summary,
            output_dir=_manifest_output_root(manifest),
        )
    )
    figure_values = _filter_current_output_figures(
        figure_values,
        _manifest_output_root(manifest),
        report_warnings,
    )
    figure_story = []
    consumed_records = []
    consumed_table_records = []
    # ReportLab may defer stream reads until ``document.build``.  Keep strong
    # references to every immutable BytesIO for the complete build lifetime.
    figure_streams = []
    for record in figure_values:
        title_text = str(record.get("title", "结果图"))
        figure_story.extend([PageBreak(), paragraph(title_text, heading_style)])
        headers, table_rows = table_one_data(
            record,
            report_warnings=report_warnings,
        )
        if headers and table_rows:
            table_data = [[paragraph(item, cell_style) for item in headers]]
            for row in table_rows:
                table_data.append(
                    [paragraph(row[index] if index < len(row) else "", cell_style) for index in range(len(headers))]
                )
            available_width = 162 * mm
            if len(headers) == 1:
                column_widths = [available_width]
            else:
                first_width = min(58 * mm, max(42 * mm, available_width * 0.34))
                remaining = (available_width - first_width) / max(1, len(headers) - 1)
                column_widths = [first_width] + [remaining] * (len(headers) - 1)
            table_one = LongTable(table_data, colWidths=column_widths, repeatRows=1, splitByRow=1)
            table_one.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#DCE2DE")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#355962")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            figure_story.extend(
                [table_one, Spacer(1, 2 * mm), paragraph("完整表格同时保存在结构化 CSV 产物中。", small_style)]
            )
            consumed_table_records.append(record)
            continue
        figure = Path(str(record["path"]))
        figure_snapshot = record.get("_figureSnapshot")
        try:
            if not isinstance(figure_snapshot, ReportFigureSnapshot):
                raise ValueError("report figure snapshot missing")
            image_stream = io.BytesIO(figure_snapshot.data)
            figure_streams.append(image_stream)
            image_value = Image(image_stream)
            image_value._restrictSize(162 * mm, 225 * mm)
            image_value.hAlign = "CENTER"
            figure_story.extend([image_value, Spacer(1, 2 * mm), paragraph("图：" + title_text, small_style)])
            consumed_records.append(record)
        except Exception:  # noqa: BLE001
            if report_warnings is not None:
                _append_warning(report_warnings, "PDF 未能嵌入“{0}”：图像文件无法解码或格式不受支持。".format(title_text))

    story = [
        Paragraph(html.escape(report_title), title_style),
        paragraph(report_subtitle(manifest, protocol), subtitle_style),
        paragraph("研究配置", heading_style),
        paragraph(protocol.get("caption", ""), body_style),
        Spacer(1, 2 * mm),
    ]
    config_data = [
        [paragraph("研究方案", body_style), paragraph(protocol.get("code"), body_style)],
        [paragraph("服务等级", body_style), paragraph(protocol.get("tier"), body_style)],
        [
            paragraph("验证模式", body_style),
            paragraph(
                validation_mode_text(advanced_summary)
                if advanced_summary.get("validationMode")
                else validation_mode_text(base_summary),
                body_style,
            ),
        ],
        [paragraph("中心字段", body_style), paragraph(advanced_summary.get("centerColumn") or "未识别", body_style)],
    ]
    config_table = Table(config_data, colWidths=[42 * mm, 120 * mm])
    config_table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DCE2DE")), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2EF")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    survival_contract = build_survival_outcome_contract(
        manifest,
        protocol_config,
        base_summary,
        advanced_summary,
        str(manifest.get("taskId", "") or ""),
    )
    classification_contract = classification_outcome_contract(
        base_summary,
        advanced_summary,
        task_id=str(manifest.get("taskId", "") or ""),
        manifest=manifest,
    )
    story.extend([config_table, paragraph("核心结果", heading_style)])
    result_data = [[paragraph("指标", cell_style), paragraph("主模型", cell_style), paragraph("高级验证", cell_style)]]
    for row in (
        classification_outcome_rows(classification_contract)
        + survival_outcome_rows(survival_contract)
        + metric_rows(base_summary, advanced_summary)
    ):
        result_data.append([paragraph(row["label"], cell_style), paragraph(row["base"], cell_style), paragraph(row["advanced"], cell_style)])
    result_table = Table(result_data, colWidths=[56 * mm, 53 * mm, 53 * mm], repeatRows=1)
    result_table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DCE2DE")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#355962")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.extend(
        [
            result_table,
            paragraph("可信度与边界", heading_style),
            paragraph(
                base_summary.get("reliabilityNote", "本报告记录算法输出，不替代独立临床验证与统计审阅。"),
                body_style,
            ),
        ]
    )
    for warning in combined_warnings(advanced_summary, report_warnings):
        story.append(paragraph("• " + warning, body_style))
    if checklist:
        story.extend([PageBreak(), paragraph("运行证据主题映射（非官方 18 项）", heading_style)])
        story.append(paragraph("非官方清单：" + str(checklist.get("note", "")), body_style))
        counts = checklist.get("counts", {}) if isinstance(checklist.get("counts", {}), dict) else {}
        story.append(
            paragraph(
                "运行证据标签：满足 {0} · 部分 {1} · 待补充 {2} · 不适用 {3}".format(
                    counts.get("满足", 0), counts.get("部分", 0), counts.get("待补充", 0), counts.get("不适用", 0)
                ),
                body_style,
            )
        )
        mapping_data = [
            [paragraph("编号", cell_style), paragraph("主题", cell_style), paragraph("状态", cell_style), paragraph("运行证据与队列绑定", cell_style)]
        ]
        for item in checklist.get("items", []):
            evidence = str(item.get("evidence", ""))
            if item.get("evidenceBinding"):
                evidence += "\n证据绑定：" + str(item.get("evidenceBinding", ""))
            mapping_data.append(
                [
                    paragraph(item.get("mappingId", ""), cell_style),
                    paragraph(item.get("requirement", ""), cell_style),
                    paragraph(item.get("status", ""), cell_style),
                    paragraph(evidence, cell_style),
                ]
            )
        mapping_table = LongTable(mapping_data, colWidths=[16 * mm, 51 * mm, 18 * mm, 77 * mm], repeatRows=1, splitByRow=1)
        mapping_table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#DCE2DE")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#355962")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.extend([Spacer(1, 2 * mm), mapping_table])
        source_lines = _checklist_source_lines(checklist)
        if source_lines:
            story.extend(
                [
                    Spacer(1, 3 * mm),
                    paragraph("主题参考来源（完整 URL）", heading_style),
                    paragraph("\n".join(source_lines), small_style),
                    paragraph(
                        "免责声明：以上 18 项是非官方运行证据主题映射，不是任何官方清单，"
                        "不能据此宣称报告合规、偏倚风险低、IBSI 合规或临床可用。",
                        small_style,
                    ),
                ]
            )
    story.extend(figure_story)

    def draw_page(canvas, doc):
        canvas.saveState()
        canvas.setFont(font_name, 7.5)
        canvas.setFillColor(colors.HexColor("#7A8580"))
        canvas.drawString(18 * mm, 10 * mm, report_title)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, "第 {0} 页".format(doc.page))
        canvas.restoreState()

    document.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    for record in consumed_records:
        _record_consumed_figure(consumed_figures, record)
    for record in consumed_table_records:
        _record_consumed_table(consumed_tables, record)
    return "ok"


def build_pdf_with_matplotlib(
    output_path: Path,
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    checklist: Optional[Dict[str, object]] = None,
    figures_value: Optional[List[Dict[str, object]]] = None,
    report_warnings: Optional[List[str]] = None,
    report_identity_value: Optional[Dict[str, object]] = None,
    consumed_figures: Optional[List[Dict[str, object]]] = None,
    consumed_tables: Optional[List[Dict[str, object]]] = None,
) -> str:
    """Create a dependency-light multipage PDF with the existing plot stack."""
    consumed_records = []
    consumed_table_records = []
    try:
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib import font_manager
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_pdf import PdfPages
    except Exception as exc:  # noqa: BLE001
        return "matplotlib PDF unavailable: " + str(exc)
    font_family = "DejaVu Sans"
    for candidate in (Path(r"C:\Windows\Fonts\msyh.ttc"), Path(r"C:\Windows\Fonts\simhei.ttf")):
        if candidate.exists():
            try:
                font_manager.fontManager.addfont(str(candidate))
                font_family = font_manager.FontProperties(fname=str(candidate)).get_name()
                break
            except Exception:  # noqa: BLE001
                continue
    matplotlib.rcParams["font.sans-serif"] = [font_family, "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    protocol = protocol_config.get("protocol", {}) if isinstance(protocol_config.get("protocol", {}), dict) else {}
    identity = report_identity_value or resolve_report_identity(manifest, base_summary, advanced_summary)
    report_title = str(identity.get("title", STANDARD_REPORT_TITLE))
    report_eyebrow = str(identity.get("eyebrow", "Research Evidence Report"))
    survival_contract = build_survival_outcome_contract(
        manifest,
        protocol_config,
        base_summary,
        advanced_summary,
        str(manifest.get("taskId", "") or ""),
    )
    classification_contract = classification_outcome_contract(
        base_summary,
        advanced_summary,
        task_id=str(manifest.get("taskId", "") or ""),
        manifest=manifest,
    )
    rows = (
        classification_outcome_rows(classification_contract)
        + survival_outcome_rows(survival_contract)
        + metric_rows(base_summary, advanced_summary)
    )
    figure_values = (
        figures_value
        if figures_value is not None
        else figure_records(
            base_summary,
            advanced_summary,
            output_dir=_manifest_output_root(manifest),
        )
    )
    figure_values = _filter_current_output_figures(
        figure_values,
        _manifest_output_root(manifest),
        report_warnings,
    )

    def wrapped(value: object, width: int = 68) -> str:
        text = value_text(value)
        return "\n".join(textwrap.wrap(text, width=width, break_long_words=True, break_on_hyphens=False))

    def new_page():
        figure = plt.figure(figsize=(8.27, 11.69), dpi=150)
        figure.patch.set_facecolor("#FBFAF7")
        figure.text(0.08, 0.035, "黄老师影像组学系统 · 自动生成研究记录", fontsize=7.5, color="#7A8580")
        return figure

    try:
        with PdfPages(str(output_path)) as pdf:
            pdf_metadata = pdf.infodict()
            pdf_metadata["Title"] = report_title
            pdf_metadata["Author"] = "黄老师影像组学系统"
            fig = new_page()
            fig.text(0.08, 0.93, report_eyebrow, fontsize=9, color="#6C7974", fontweight="bold")
            fig.text(0.08, 0.865, report_title, fontsize=25, color="#355962", fontweight="bold")
            fig.text(0.08, 0.815, report_subtitle(manifest, protocol), fontsize=10.5, color="#6C7974")
            fig.text(0.08, 0.745, "研究配置", fontsize=15, color="#355962", fontweight="bold")
            # CJK glyphs occupy substantially more horizontal space than the
            # Latin-width estimate used by textwrap.  Keep the first-page
            # narrative within the A4 content box even for long protocol copy.
            fig.text(
                0.08,
                0.705,
                wrapped(protocol.get("caption", ""), 48),
                fontsize=9.2,
                color="#37443F",
                linespacing=1.45,
                va="top",
            )
            config_lines = [
                f"研究方案：{value_text(protocol.get('code'))}",
                f"服务等级：{value_text(protocol.get('tier'))}",
                "验证模式：{0}".format(
                    validation_mode_text(advanced_summary)
                    if advanced_summary.get("validationMode")
                    else validation_mode_text(base_summary)
                ),
                f"中心字段：{value_text(advanced_summary.get('centerColumn') or '未识别')}",
            ]
            fig.text(0.08, 0.56, "\n".join(config_lines), fontsize=10, color="#2C3834", linespacing=1.65)
            reliability = base_summary.get("reliabilityNote", "本报告记录算法输出，不替代独立临床验证与统计审阅。")
            fig.text(0.08, 0.405, "可信度与边界", fontsize=14, color="#355962", fontweight="bold")
            fig.text(0.08, 0.365, wrapped(reliability, 50), fontsize=9, color="#4D5955", linespacing=1.45)
            warnings_values = combined_warnings(advanced_summary, report_warnings)
            warning_lines = []
            for warning in warnings_values:
                warning_lines.extend(textwrap.wrap("• " + warning, width=50, break_long_words=True) or ["• " + warning])
            if len(warning_lines) > 8:
                warning_lines = warning_lines[:7] + ["• 其余提醒见 HTML/DOCX 与 formal_report_summary.json。"]
            if warning_lines:
                fig.text(0.08, 0.27, "\n".join(warning_lines), fontsize=8.2, color="#8B5F43", linespacing=1.45)
            pdf.savefig(fig)
            plt.close(fig)

            fig = new_page()
            fig.text(0.08, 0.91, "核心结果", fontsize=16, color="#355962", fontweight="bold")
            table_data = [["指标", "主模型", "高级验证"]]
            table_line_counts = [1]
            for row in rows:
                rendered_row = [
                    wrapped(row["label"], 18),
                    wrapped(row["base"], 24),
                    wrapped(row["advanced"], 28),
                ]
                table_data.append(rendered_row)
                table_line_counts.append(
                    max(value.count("\n") + 1 for value in rendered_row)
                )
            axis = fig.add_axes([0.075, 0.20, 0.85, 0.66])
            axis.axis("off")
            table = axis.table(cellText=table_data, loc="upper left", cellLoc="left", colWidths=[0.34, 0.28, 0.38])
            table.auto_set_font_size(False)
            table.set_fontsize(8.0)
            table.scale(1, 1.25)
            for row_index, line_count in enumerate(table_line_counts):
                current_height = table[(row_index, 0)].get_height()
                adjusted_height = current_height * (1.0 + 0.72 * (line_count - 1))
                for column_index in range(3):
                    table[(row_index, column_index)].set_height(adjusted_height)
            for (row_index, _), cell in table.get_celld().items():
                cell.set_edgecolor("#DCE2DE")
                cell.set_linewidth(0.5)
                cell.set_facecolor("#355962" if row_index == 0 else "#FFFFFF")
                cell.get_text().set_color("#FFFFFF" if row_index == 0 else "#26332F")
                if row_index == 0:
                    cell.get_text().set_weight("bold")
            pdf.savefig(fig)
            plt.close(fig)

            if checklist:
                fig = new_page()
                fig.text(0.08, 0.93, "运行证据主题映射（非官方 18 项）", fontsize=15, color="#355962", fontweight="bold")
                fig.text(0.08, 0.875, wrapped("非官方清单：" + str(checklist.get("note", "")), 76), fontsize=8.2, color="#8B5F43", linespacing=1.35)
                mapping_rows = [["编号", "自动检查点", "状态"]]
                for item in checklist.get("items", []):
                    mapping_rows.append(
                        [
                            str(item.get("mappingId", "")),
                            wrapped(item.get("requirement", ""), 34),
                            str(item.get("status", "")),
                        ]
                    )
                axis = fig.add_axes([0.075, 0.08, 0.85, 0.72])
                axis.axis("off")
                table = axis.table(cellText=mapping_rows, loc="upper left", cellLoc="left", colWidths=[0.13, 0.68, 0.19])
                table.auto_set_font_size(False)
                table.set_fontsize(6.8)
                table.scale(1, 1.25)
                for (row_index, _), cell in table.get_celld().items():
                    cell.set_edgecolor("#DCE2DE")
                    cell.set_linewidth(0.4)
                    cell.set_facecolor("#355962" if row_index == 0 else "#FFFFFF")
                    cell.get_text().set_color("#FFFFFF" if row_index == 0 else "#26332F")
                    if row_index == 0:
                        cell.get_text().set_weight("bold")
                pdf.savefig(fig)
                plt.close(fig)

                source_lines = _checklist_source_lines(checklist)
                if source_lines:
                    fig = new_page()
                    fig.text(
                        0.08,
                        0.93,
                        "主题参考来源与免责声明",
                        fontsize=15,
                        color="#355962",
                        fontweight="bold",
                    )
                    fig.text(
                        0.08,
                        0.875,
                        wrapped(
                            "免责声明：以上 18 项是非官方运行证据主题映射，不是任何官方清单，"
                            "不能据此宣称报告合规、偏倚风险低、IBSI 合规或临床可用。",
                            74,
                        ),
                        fontsize=8.4,
                        color="#8B5F43",
                        linespacing=1.35,
                    )
                    source_y = 0.78
                    for source_line in source_lines:
                        fig.text(
                            0.08,
                            source_y,
                            wrapped(source_line, 92),
                            fontsize=8.1,
                            color="#4D5955",
                            linespacing=1.25,
                        )
                        source_y -= 0.075
                    pdf.savefig(fig)
                    plt.close(fig)

            for record in figure_values:
                figure_path = Path(str(record["path"]))
                figure_snapshot = record.get("_figureSnapshot")
                title_text = str(record.get("title", "结果图"))
                headers, table_rows = table_one_data(
                    record,
                    report_warnings=report_warnings,
                )
                if headers and table_rows:
                    for offset in range(0, len(table_rows), 18):
                        chunk = table_rows[offset : offset + 18]
                        rendered = [
                            [wrapped(value, 24 if index == 0 else 15) for index, value in enumerate(headers)]
                        ]
                        for source_row in chunk:
                            rendered.append(
                                [
                                    wrapped(source_row[index] if index < len(source_row) else "", 24 if index == 0 else 15)
                                    for index in range(len(headers))
                                ]
                            )
                        fig = new_page()
                        suffix = "（续）" if offset else ""
                        fig.text(0.08, 0.93, title_text + suffix, fontsize=13, color="#355962", fontweight="bold")
                        axis = fig.add_axes([0.055, 0.08, 0.89, 0.80])
                        axis.axis("off")
                        first_width = 0.32
                        remaining = (1.0 - first_width) / max(1, len(headers) - 1)
                        widths = [first_width] + [remaining] * (len(headers) - 1) if len(headers) > 1 else [1.0]
                        table = axis.table(cellText=rendered, loc="upper left", cellLoc="left", colWidths=widths)
                        table.auto_set_font_size(False)
                        table.set_fontsize(6.1)
                        table.scale(1, 1.33)
                        for (row_index, _), cell in table.get_celld().items():
                            cell.set_edgecolor("#DCE2DE")
                            cell.set_linewidth(0.35)
                            cell.set_facecolor("#355962" if row_index == 0 else "#FFFFFF")
                            cell.get_text().set_color("#FFFFFF" if row_index == 0 else "#26332F")
                        for row_index in range(len(rendered)):
                            line_count = max(
                                rendered[row_index][column_index].count("\n") + 1
                                for column_index in range(len(headers))
                            )
                            row_height = max(0.036, 0.019 * line_count)
                            for column_index in range(len(headers)):
                                table[(row_index, column_index)].set_height(row_height)
                        pdf.savefig(fig)
                        plt.close(fig)
                    consumed_table_records.append(record)
                    continue
                try:
                    if not isinstance(figure_snapshot, ReportFigureSnapshot):
                        raise ValueError("report figure snapshot missing")
                    image = plt.imread(
                        io.BytesIO(figure_snapshot.data),
                        format=figure_snapshot.suffix.lstrip(".") or None,
                    )
                    fig, axis = plt.subplots(figsize=(8.27, 11.69), dpi=150)
                    axis.imshow(image)
                    axis.axis("off")
                    axis.set_title(title_text, fontsize=13, color="#355962", pad=14)
                    fig.tight_layout(rect=(0.04, 0.04, 0.96, 0.95))
                    pdf.savefig(fig)
                    plt.close(fig)
                    consumed_records.append(record)
                except Exception:  # noqa: BLE001
                    if report_warnings is not None:
                        _append_warning(report_warnings, "兼容 PDF 未能嵌入“{0}”：图像文件无法解码或格式不受支持。".format(title_text))
                    continue
        for record in consumed_records:
            _record_consumed_figure(consumed_figures, record)
        for record in consumed_table_records:
            _record_consumed_table(consumed_tables, record)
        return "ok_matplotlib_pdf"
    except Exception as exc:  # noqa: BLE001
        return "matplotlib PDF failed: " + str(exc)


REPORT_PROGRESS_STEP_TOTAL = 3


def generate_research_report(
    manifest_path: object,
    output_dir: Optional[object] = None,
    base_summary: Optional[Dict[str, object]] = None,
    advanced_summary: Optional[Dict[str, object]] = None,
    protocol_config: Optional[Dict[str, object]] = None,
    report_progress: Optional[Callable[[int, int], None]] = None,
) -> Dict[str, object]:
    def _emit_report_progress(step: int) -> None:
        # Sub-step progress is best-effort UI feedback only: a misbehaving
        # callback must never break or slow report generation itself.
        if report_progress is None:
            return
        try:
            report_progress(int(step), REPORT_PROGRESS_STEP_TOTAL)
        except Exception:  # noqa: BLE001 - progress is advisory, never fatal
            pass

    manifest_file = Path(str(manifest_path))
    manifest = read_json(manifest_file)
    if not manifest:
        raise PipelineInputError(f"正式报告无法读取队列清单：{manifest_file}")
    outputs = manifest.get("outputs", {}) if isinstance(manifest.get("outputs", {}), dict) else {}
    base_output = Path(str(output_dir)) if output_dir else Path(str(outputs.get("outputDir", manifest_file.parent)))
    validate_manifest_output_binding(
        manifest_file,
        manifest,
        base_output,
        operation="正式报告生成",
    )
    base_output.mkdir(parents=True, exist_ok=True)
    task_id = "classification" if str(manifest.get("taskId", "")) == "classification" else "survival"
    experiment_id = str(manifest.get("experimentId", "clinical_radiomics") or "clinical_radiomics")
    protocol = protocol_config or load_protocol_config(base_output, task_id, experiment_id, create_default=True)
    base_source = (
        base_summary
        if base_summary is not None
        else read_json(base_output / "analysis" / "analysis_summary.json")
    )
    advanced_source = (
        advanced_summary
        if advanced_summary is not None
        else read_json(
            base_output / "advanced_validation" / "advanced_validation_summary.json"
        )
    )
    base = dict(base_source) if isinstance(base_source, dict) else {}
    advanced = dict(advanced_source) if isinstance(advanced_source, dict) else {}
    pathology_contract_value: Optional[Dict[str, object]] = None
    if experiment_id == "clinical_he":
        # Never allow a stale analysis summary (or an advanced-summary key) to
        # revive pathology PNGs.  Only the current fixed manifest may register
        # these paths for the formal report.
        base, advanced, pathology_contract_value = bind_pathology_result_figures(
            base,
            advanced,
            base_output,
        )
    report_dir = base_output / "formal_report"
    report_dir.mkdir(parents=True, exist_ok=True)
    # Stale delivery files from any one-click route must not leak into the
    # point-in-time report inventory assembled before current reports rebuild.
    _clear_publication_outputs(report_dir)
    summary_path = report_dir / "formal_report_summary.json"
    # The queue manifest is part of the evidence inventory.  Persist its final
    # report pointer before hashing it so the snapshot describes final bytes.
    manifest.setdefault("outputs", {})["formalReport"] = str(summary_path)
    manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    identity = resolve_report_identity(manifest, base, advanced)
    outcome_contract = classification_outcome_contract(
        base,
        advanced,
        task_id=task_id,
        manifest=manifest,
    )
    survival_contract = build_survival_outcome_contract(
        manifest,
        protocol,
        base,
        advanced,
        task_id,
    )
    report_warnings: List[str] = []
    for readiness_warning in identity.get("readinessWarnings", []):
        _append_warning(report_warnings, str(readiness_warning))
    if pathology_contract_value is not None:
        for pathology_warning in pathology_contract_value.get("warnings", []):
            _append_warning(report_warnings, str(pathology_warning))
        if (
            str(
                pathology_contract_value.get("pathologistReviewStatus", "pending")
                or "pending"
            )
            .strip()
            .casefold()
            == "pending"
        ):
            _append_warning(
                report_warnings,
                PATHOLOGIST_REVIEW_PENDING_WARNING,
            )
    if task_id == "classification":
        for contract_warning in outcome_contract.get("warnings", []):
            _append_warning(report_warnings, str(contract_warning))
    binary_interpretation_incomplete = bool(
        task_id == "classification"
        and outcome_contract.get("isBinary") is True
        and (
            outcome_contract.get("positiveClass") in (None, "")
            or outcome_contract.get("positiveClassSource") in (None, "")
            or outcome_contract.get("decisionThreshold") is None
            or outcome_contract.get("thresholdSource") in (None, "")
        )
    )
    if binary_interpretation_incomplete:
        _append_warning(
            report_warnings,
            "二分类正类或锁定决策阈值证据不完整；敏感度、特异度、PPV、NPV、校准和 DCA 必须人工核对后解释。",
        )
    if task_id == "classification" and outcome_contract.get("positiveClassConflict") is True:
        _append_warning(
            report_warnings,
            "主模型与高级验证记录的二分类正类冲突；本报告不得据此解释分类方向或临床效用。",
        )
    if task_id == "survival":
        for contract_warning in survival_contract.get("warnings", []):
            _append_warning(report_warnings, str(contract_warning))
    style_render = read_json(base_output / "figure_style_render_manifest.json")
    style_errors = style_render.get("errors", []) if isinstance(style_render, dict) else []
    for style_error in style_errors if isinstance(style_errors, list) else []:
        if not isinstance(style_error, dict) or style_error.get("kind") != "invalid_figure_evidence":
            continue
        stage = str(style_error.get("stage", "statistical figure") or "statistical figure")
        detail = str(style_error.get("error", "evidence contract failed") or "evidence contract failed")
        _append_warning(
            report_warnings,
            "图形证据无效已隔离（%s）：%s" % (stage, detail),
        )
    publication_figures_value = figure_records(
        base,
        advanced,
        report_warnings,
        output_dir=base_output,
    )
    report_route_profile = _publication_route_profile(manifest)
    report_modality_specific_labeled = _publication_modality_specific_figures_are_labeled(
        base,
        report_route_profile,
    )
    figures_value = list(publication_figures_value)
    if not report_modality_specific_labeled:
        risky_keys = {
            "modelComparisonPath",
            "radiomicsValidationProbabilityPath",
            "modalityValidationProbabilityPath",
            "nomogramPath",
        }
        rejected_keys = sorted(
            {
                str(record.get("key", "") or "")
                for record in figures_value
                if isinstance(record, dict)
                and str(record.get("key", "") or "") in risky_keys
            }
        )
        figures_value = [
            record
            for record in figures_value
            if not isinstance(record, dict)
            or str(record.get("key", "") or "") not in risky_keys
        ]
        if rejected_keys:
            _append_warning(
                report_warnings,
                "路线模态标签契约缺失或与当前路线不一致；正式报告与论文交付包未嵌入可能含错误模态名称的图：%s。"
                % "、".join(rejected_keys),
            )
    figure_snapshots = _figure_snapshot_evidence(figures_value)
    table_snapshots = _table_snapshot_evidence(figures_value)
    embedded_figures = {"html": [], "docx": [], "pdf": []}
    embedded_tables = {"html": [], "docx": [], "pdf": []}
    report_artifacts: List[Dict[str, object]] = []
    checklist = None
    checklist_path = report_dir / "reporting_checklist.csv"
    if checklist_path.exists():
        checklist_path.unlink()
    # Give the checklist a current, machine-verifiable hash inventory to score.
    # A later snapshot adds the checklist itself; report/provenance files are
    # excluded from their own inventory, so this does not create a hash cycle.
    write_artifact_evidence(
        manifest_file,
        base_output,
        report_dir,
        report_identity_value=identity,
        figure_snapshots=figure_snapshots,
        embedded_figures=embedded_figures,
        table_snapshots=table_snapshots,
        embedded_tables=embedded_tables,
        report_artifacts=report_artifacts,
    )
    try:
        from medradiomics.pipeline.step6_reporting.reporting_checklist import build_reporting_checklist, write_checklist_csv

        checklist = build_reporting_checklist(manifest, protocol, base, advanced, experiment_id, task_id)
        write_checklist_csv(checklist, checklist_path)
    except Exception:  # noqa: BLE001
        _append_warning(report_warnings, "运行证据主题映射生成失败，需查看运行日志并人工复核正式报告。")
        checklist = None
    # The checklist is itself run evidence.  Create it before taking the first
    # snapshot so a first-time direct API/CLI invocation cannot omit it.
    artifacts, artifact_path, provenance_path = write_artifact_evidence(
        manifest_file,
        base_output,
        report_dir,
        report_identity_value=identity,
        figure_snapshots=figure_snapshots,
        embedded_figures=embedded_figures,
        table_snapshots=table_snapshots,
        embedded_tables=embedded_tables,
        report_artifacts=report_artifacts,
    )
    html_path = report_dir / "formal_report.html"
    docx_path = report_dir / "formal_report.docx"
    pdf_path = report_dir / "formal_report.pdf"
    for stale_path in (html_path, docx_path, pdf_path):
        if stale_path.exists():
            stale_path.unlink()
    docx_status = build_docx(
        docx_path,
        manifest,
        protocol,
        base,
        advanced,
        checklist,
        figures_value=figures_value,
        report_warnings=report_warnings,
        report_identity_value=identity,
        consumed_figures=embedded_figures["docx"],
        consumed_tables=embedded_tables["docx"],
    )
    if not str(docx_status).startswith("ok"):
        _append_warning(report_warnings, "DOCX 生成未完成：{0}".format(value_text(docx_status)))
    _emit_report_progress(1)
    pdf_status = build_pdf(
        pdf_path,
        manifest,
        protocol,
        base,
        advanced,
        checklist=checklist,
        figures_value=figures_value,
        report_warnings=report_warnings,
        report_identity_value=identity,
        consumed_figures=embedded_figures["pdf"],
        consumed_tables=embedded_tables["pdf"],
    )
    if not str(pdf_status).startswith("ok"):
        _append_warning(report_warnings, "PDF 生成未完成：{0}".format(value_text(pdf_status)))
    _emit_report_progress(2)
    # HTML is written last so it includes any image-rendering warnings raised by
    # the DOCX/PDF builders instead of silently losing them.
    build_html(
        html_path,
        manifest,
        protocol,
        base,
        advanced,
        artifacts,
        checklist,
        figures_value=figures_value,
        report_warnings=report_warnings,
        report_identity_value=identity,
        consumed_figures=embedded_figures["html"],
        consumed_tables=embedded_tables["html"],
    )
    report_artifacts = _report_artifact_evidence(
        base_output,
        (
            ("html", html_path),
            ("docx", docx_path),
            ("pdf", pdf_path),
        ),
        report_warnings,
    )
    publication_package: Dict[str, object] = {}
    try:
        publication_package = build_publication_package(
            base_output,
            report_dir,
            manifest,
            protocol,
            base,
            advanced,
            identity,
            publication_figures_value,
            report_artifacts=report_artifacts,
        )
        # The package introduces a stable set of additional evidence paths.
        # Re-render HTML with that final inventory, then rebuild the package so
        # its copied HTML and SHA manifest bind to the same bytes.
        publication_artifacts, artifact_path, provenance_path = write_artifact_evidence(
            manifest_file,
            base_output,
            report_dir,
            report_identity_value=identity,
            figure_snapshots=figure_snapshots,
            embedded_figures=embedded_figures,
            table_snapshots=table_snapshots,
            embedded_tables=embedded_tables,
            report_artifacts=report_artifacts,
        )
        build_html(
            html_path,
            manifest,
            protocol,
            base,
            advanced,
            publication_artifacts,
            checklist,
            figures_value=figures_value,
            report_warnings=report_warnings,
            report_identity_value=identity,
            consumed_figures=embedded_figures["html"],
            consumed_tables=embedded_tables["html"],
        )
        report_artifacts = _report_artifact_evidence(
            base_output,
            (
                ("html", html_path),
                ("docx", docx_path),
                ("pdf", pdf_path),
            ),
            report_warnings,
        )
        publication_package = build_publication_package(
            base_output,
            report_dir,
            manifest,
            protocol,
            base,
            advanced,
            identity,
            publication_figures_value,
            report_artifacts=report_artifacts,
        )
        _emit_report_progress(3)
    except (OSError, PipelineInputError, UnsafePathError, zipfile.BadZipFile) as exc:
        # Never leave a partial package that might be mistaken for a complete
        # publication handoff on a later checkpoint refresh.
        _clear_publication_outputs(report_dir)
        _append_warning(
            report_warnings,
            "论文结果交付包生成失败：{0}".format(value_text(exc)),
        )
    all_warnings = combined_warnings(advanced, report_warnings)
    report_formats = {
        str(record.get("format", "") or "")
        for record in report_artifacts
        if isinstance(record, dict)
    }
    report_ok = bool(
        html_path.is_file()
        and docx_path.is_file()
        and pdf_path.is_file()
        and str(docx_status).startswith("ok")
        and str(pdf_status).startswith("ok")
        and report_formats == {"html", "docx", "pdf"}
    )
    if report_ok and identity.get("exploratory"):
        report_status = "exploratory_not_formal"
    elif report_ok and all_warnings:
        report_status = "ready_with_warnings"
    else:
        report_status = "ready" if report_ok else "failed"
    summary = {
        "schema": "huangsir.radiomics.formal_report_summary.v1",
        "ok": report_ok,
        "status": report_status,
        "title": identity.get("title", STANDARD_REPORT_TITLE),
        "reportKind": identity.get("reportKind", "research_evidence_report"),
        "researchReadiness": identity.get("researchReadiness", "not_declared"),
        "formalValidationEligible": identity.get("formalValidationEligible"),
        "readinessGate": identity.get("readinessGate", ""),
        "readinessGates": identity.get("readinessGates", []),
        "readinessWarnings": identity.get("readinessWarnings", []),
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "reportDir": str(report_dir),
        "htmlPath": str(html_path),
        "docxPath": str(docx_path) if docx_path.exists() else "",
        "pdfPath": str(pdf_path) if pdf_path.exists() else "",
        "docxStatus": docx_status,
        "pdfStatus": pdf_status,
        "artifactManifestPath": str(artifact_path),
        "provenancePath": str(provenance_path),
        "checklistPath": str(checklist_path) if checklist_path.exists() else "",
        "checklistCounts": checklist.get("counts", {}) if isinstance(checklist, dict) else {},
        "checklistKind": checklist.get("kind", "") if isinstance(checklist, dict) else "",
        "checklistIsOfficial": bool(checklist.get("isOfficialChecklist", False)) if isinstance(checklist, dict) else False,
        "figureCount": int(len(figures_value)),
        "figureSnapshots": figure_snapshots,
        "embeddedFigures": embedded_figures,
        "tableSnapshots": table_snapshots,
        "embeddedTables": embedded_tables,
        "reportArtifacts": report_artifacts,
        "publicationPackagePath": str(publication_package.get("packagePath", "") or ""),
        "publicationZipPath": str(publication_package.get("zipPath", "") or ""),
        "publicationDeliverableManifestPath": str(
            publication_package.get("deliverableManifestPath", "") or ""
        ),
        "publicationReproducibilityManifestPath": str(
            publication_package.get("reproducibilityManifestPath", "") or ""
        ),
        "publicationFigureCount": int(publication_package.get("figureCount", 0) or 0),
        "publicationTableCount": int(publication_package.get("tableCount", 0) or 0),
        "publicationFileCount": int(publication_package.get("fileCount", 0) or 0),
        "publicationZipSha256": str(publication_package.get("zipSha256", "") or ""),
        "warnings": all_warnings,
        "artifactCount": int(len(artifacts)),
    }
    if task_id == "classification":
        summary.update(
            {
                "classificationOutcomeContract": outcome_contract,
                "targetColumn": outcome_contract.get("targetColumn"),
                "referenceStandardStatus": outcome_contract.get("referenceStandardStatus"),
                "positiveClass": outcome_contract.get("positiveClass"),
                "positiveClassSource": outcome_contract.get("positiveClassSource"),
                "decisionThreshold": outcome_contract.get("decisionThreshold"),
                "thresholdSource": outcome_contract.get("thresholdSource"),
            }
        )
    elif task_id == "survival":
        summary["survivalOutcomeContract"] = survival_contract
    if pathology_contract_value is not None:
        summary.update(
            {
                "pathologyResultManifestPath": pathology_contract_value.get(
                    "manifestPath", ""
                ),
                "pathologyResultManifestValid": bool(
                    pathology_contract_value.get("validManifest", False)
                ),
                "pathologistReviewStatus": pathology_contract_value.get(
                    "pathologistReviewStatus", "pending"
                ),
                "pathologyFigureEvidence": pathology_contract_value.get(
                    "figures", {}
                ),
            }
        )
    write_json(summary_path, summary)
    # Refresh after every mutable upstream artifact has reached its final
    # bytes.  The report files, summary, CSV and provenance are excluded from
    # their own inventory, so this is stable and idempotent on repeat runs.
    refreshed = refresh_report_provenance(
        manifest_file,
        base_output,
        report_identity_value=identity,
        figure_snapshots=figure_snapshots,
        embedded_figures=embedded_figures,
        table_snapshots=table_snapshots,
        embedded_tables=embedded_tables,
        report_artifacts=report_artifacts,
    )
    summary["artifactCount"] = refreshed["artifactCount"]
    summary["artifactManifestPath"] = refreshed["artifactManifestPath"]
    summary["provenancePath"] = refreshed["provenancePath"]
    write_json(summary_path, summary)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate HTML, DOCX, PDF and provenance report.")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-dir", default="")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        summary = generate_research_report(args.manifest, args.output_dir or None)
    except PipelineInputError as exc:
        print("正式报告生成失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
