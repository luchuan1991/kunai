from __future__ import annotations

import hashlib
import json
import math
import os
import uuid
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

# Windows/Python 3.7 can resolve Pillow/FreeType against a different DLL set
# after sklearn, lxml or domain text dependencies have already initialized.
# Prime the complete plotting stack when this modeling module is imported;
# both the CLI and Streamlit import it before route-specific extraction starts.
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as _preloaded_pyplot
from lxml import etree as _preloaded_etree
from docx import Document as _PreloadedDocument

from medradiomics.pipeline.core.dependency_compat import ensure_lifelines_formulaic_compatibility
from medradiomics.pipeline.core.manifest_output_binding import validate_manifest_output_binding
from medradiomics.pipeline.core.queue_match import (
    CLASSIFICATION_TARGET_ALIASES,
    ID_COLUMN,
    PipelineInputError,
    classification_target_candidates,
    infer_safe_positive_class,
    resolve_manifest_survival_columns,
    resolve_manifest_survival_time_unit,
    validate_selected_survival_outcome,
)
from medradiomics.pipeline.core.research_readiness import (
    mark_exploratory_readiness,
    merge_exploratory_readiness,
)


RANDOM_STATE = 42
MAX_PREFILTER_FEATURES = 64
MAX_REPORTED_FEATURES = 24
# Morandi bright palette: soft, luminous, low-glare tones that read well on white.
DEFAULT_COLORS = ["#8AAAC4", "#E5AB8E", "#A6C4A6", "#E4CB92", "#C3A6BE"]
FOLD_PERCENTILE_RISK_SCALE = "fold_local_midrank_percentile"
FOLD_PERCENTILE_RISK_DEFINITION = (
    "Each held-out fold's Cox partial hazards are converted to empirical "
    "mid-rank percentiles (average ranks for ties; higher means higher "
    "predicted hazard). Concordance is evaluated within each held-out fold; "
    "scores from different fitted Cox models are never compared pairwise."
)
ANALYSIS_SUMMARY_SCHEMA = "huangsir.radiomics.analysis_summary.v2"
ADVANCED_SUMMARY_SCHEMA = "huangsir.radiomics.advanced_validation_summary.v1"
ANALYSIS_RESUME_BINDING_SCHEMA = "huangsir.radiomics.analysis_resume_binding.v1"

ProgressCallback = Callable[[int, int, str], None]
MODEL_PROGRESS_DETAILS = (
    "数据合同",
    "开发/验证划分",
    "模型拟合/调参",
    "核心图",
    "解释/比较",
    "验证",
)
# Ordered labels for the formal-report sub-steps.  The first three are emitted
# from within generate_research_report (document / PDF / publication package);
# "正式报告" stays the terminal report milestone the UI maps to "done".
REPORT_STEP_LABELS = ("报告·文档", "报告·PDF", "报告·论文结果包")
REPORT_PROGRESS_DETAILS = REPORT_STEP_LABELS + ("正式报告",)
DOWNSTREAM_PROGRESS_DETAILS = MODEL_PROGRESS_DETAILS + ("高级验证",) + REPORT_PROGRESS_DETAILS
MODELING_WORKERS_ENV = "HUANGSIR_MODELING_WORKERS"
DEFAULT_MODELING_WORKERS = 2
MAX_MODELING_WORKERS = 4


def resolve_modeling_workers(value: Optional[object] = None) -> int:
    """Resolve conservative thread-level parallelism for inner model search."""

    raw = os.environ.get(MODELING_WORKERS_ENV, "") if value is None else value
    if raw is None or str(raw).strip() == "":
        return DEFAULT_MODELING_WORKERS
    try:
        workers = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise PipelineInputError(
            "%s 必须是 1-%d 的整数。"
            % (MODELING_WORKERS_ENV, MAX_MODELING_WORKERS)
        ) from exc
    if workers < 1:
        return 1
    return min(workers, MAX_MODELING_WORKERS)


def classification_grid_search_parallelism(
    analysis_config: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Return the deterministic, Windows-safe GridSearchCV execution contract."""

    config = dict(analysis_config or {})
    configured = config.get("gridSearchWorkerCount")
    if configured is not None and str(configured).strip() != "":
        source = "protocol.analysis.gridSearchWorkerCount"
    elif str(os.environ.get(MODELING_WORKERS_ENV, "") or "").strip():
        configured = None
        source = "environment.%s" % MODELING_WORKERS_ENV
    else:
        configured = None
        source = "default"
    return {
        "schema": "huangsir.modeling.parallelism.v1",
        "configuredWorkerCount": int(resolve_modeling_workers(configured)),
        "backend": "threading",
        "scope": "classification_inner_grid_search",
        "source": source,
        "deterministicOrdering": True,
        "nativeThreadsPerWorker": 1,
        "orderContract": "parameter_grid_then_cv_split_order",
    }


def _model_progress_emitter(
    progress_callback: Optional[ProgressCallback],
    total: int,
    allowed_details: Sequence[str],
) -> Callable[[int, str], None]:
    """Build a monotonic milestone emitter with a path/identifier-free vocabulary."""

    last_completed = 0
    allowed = {str(value) for value in allowed_details}

    def emit(completed: int, detail: str) -> None:
        nonlocal last_completed
        value = int(completed)
        label = str(detail)
        if value < last_completed or value < 1 or value > int(total):
            raise RuntimeError("建模进度里程碑不单调或越界。")
        if label not in allowed:
            raise RuntimeError("建模进度使用了未批准的阶段标签。")
        last_completed = value
        if progress_callback is not None:
            progress_callback(value, int(total), label)

    return emit
DEEP_RESULT_FIGURE_FILES = {
    "deepPerformanceDashboardPath": "deep_performance_dashboard.png",
    "deepFeatureDiagnosticsPath": "deep_feature_diagnostics.png",
    "deepEmbeddingProjectionPath": "deep_embedding_projection.png",
    "deepShapExplanationPath": "deep_shap_explanation.png",
    "deepPredictionConsistencyPath": "deep_prediction_consistency.png",
    "deepAttentionAtlasPath": "deep_attention_atlas.png",
    "deepPatchAttributionPath": "deep_patch_attribution.png",
    "deepPatientExplanationPath": "deep_patient_explanations.png",
}
DEEP_RESULT_FIGURE_KEYS = tuple(DEEP_RESULT_FIGURE_FILES)
PATHOLOGY_RESULT_FIGURE_FILES = {
    "pathologyMilAttentionPath": "pathology_mil_attention_atlas.png",
    "pathologyTopPatchPath": "pathology_top_patch_gallery.png",
    "pathologyEmbeddingPath": "pathology_embedding.png",
    "pathologyLassoPath": "pathology_lasso_path.png",
    "pathologyClusterHeatmapPath": "pathology_feature_cluster_heatmap.png",
    "pathologyTmeSpatialPath": "pathology_tme_spatial_atlas.png",
    "pathologyScoreDistributionPath": "pathology_score_distribution.png",
    "pathologyScoreWaterfallPath": "pathology_score_waterfall.png",
    "modelComparisonPath": "model_comparison.png",
    "modelComparisonCalibrationPath": "model_comparison_calibration.png",
    "modelComparisonDcaPath": "model_comparison_dca.png",
    "nomogramPath": "nomogram.png",
}
PATHOLOGY_RESULT_FIGURE_KEYS = tuple(PATHOLOGY_RESULT_FIGURE_FILES)


def read_json(path: Path, label: str) -> Dict[str, object]:
    if not path.exists():
        raise PipelineInputError(f"{label} 不存在：{path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PipelineInputError(f"{label} 格式错误：{path}") from exc


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json_with_sha256(
    path: Path,
    label: str,
) -> Tuple[Dict[str, object], str]:
    if not path.is_file():
        raise PipelineInputError("%s 不存在：%s" % (label, path))
    try:
        first = path.read_bytes()
        second = path.read_bytes()
    except OSError as exc:
        raise PipelineInputError("%s 无法稳定读取：%s" % (label, path)) from exc
    if first != second:
        raise PipelineInputError("%s 在读取期间发生变化，已拒绝恢复。" % label)
    try:
        payload = json.loads(first.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PipelineInputError("%s 格式错误：%s" % (label, path)) from exc
    if not isinstance(payload, dict):
        raise PipelineInputError("%s 顶层必须是对象。" % label)
    return payload, hashlib.sha256(first).hexdigest()


def _analysis_resume_binding(
    summary_path: Path,
    manifest: Dict[str, object],
    digest: Optional[str] = None,
) -> Dict[str, object]:
    return {
        "schema": ANALYSIS_RESUME_BINDING_SCHEMA,
        "analysisSummarySha256": str(digest or _file_sha256(summary_path)),
        "taskId": str(manifest.get("taskId", "") or ""),
        "experimentId": str(manifest.get("experimentId", "") or ""),
    }


def _stage_result(
    summary: Dict[str, object],
    summary_path: Path,
    manifest: Dict[str, object],
    **stage_values: object,
) -> Dict[str, object]:
    """Return a convenient stage view without mutating the scientific summary."""

    result = dict(summary)
    result.update(stage_values)
    result["resumeBinding"] = _analysis_resume_binding(summary_path, manifest)
    return result


def _validate_analysis_summary_identity(
    summary: Dict[str, object],
    manifest: Dict[str, object],
) -> None:
    task_id = str(manifest.get("taskId", "") or "")
    experiment_id = str(manifest.get("experimentId", "") or "")
    if str(summary.get("schema", "") or "") != ANALYSIS_SUMMARY_SCHEMA:
        raise PipelineInputError("基础分析摘要 schema 不受支持，不能恢复后续阶段。")
    if summary.get("ok") is not True:
        raise PipelineInputError("基础分析摘要未完成，不能恢复后续阶段。")
    if str(summary.get("task", "") or "") != task_id:
        raise PipelineInputError("基础分析摘要与当前任务不一致，不能恢复。")
    if str(summary.get("taskId", "") or "") != task_id:
        raise PipelineInputError("基础分析摘要缺少当前任务绑定，不能恢复。")
    if str(summary.get("experimentId", "") or "") != experiment_id:
        raise PipelineInputError("基础分析摘要与当前实验路线不一致，不能恢复。")


def _validate_supplied_analysis_summary(
    supplied: Optional[Dict[str, object]],
    persisted: Dict[str, object],
    summary_path: Path,
    manifest: Dict[str, object],
    persisted_digest: str,
) -> None:
    if supplied is None:
        return
    if not isinstance(supplied, dict):
        raise PipelineInputError("基础分析摘要必须是对象。")
    # A stage result may add display-only downstream fields, but every
    # persisted scientific field must still match byte-bound Output state.
    for key, value in persisted.items():
        if key not in supplied or supplied.get(key) != value:
            raise PipelineInputError("调用方基础分析摘要与当前 Output 不一致，已拒绝恢复。")
    binding = supplied.get("resumeBinding")
    if binding is not None:
        expected = _analysis_resume_binding(
            summary_path,
            manifest,
            digest=persisted_digest,
        )
        if not isinstance(binding, dict) or binding != expected:
            raise PipelineInputError("调用方基础分析摘要 digest 绑定无效，已拒绝恢复。")


def _validate_protocol_identity(
    protocol: Dict[str, object],
    manifest: Dict[str, object],
) -> None:
    if str(protocol.get("schema", "") or "") not in {
        "huangsir.radiomics.research_protocol.v1",
        "huangsir.radiomics.research_protocol.expert.v1",
    }:
        raise PipelineInputError("研究方案 schema 不受支持，不能恢复分析阶段。")
    if str(protocol.get("taskId", "") or "") != str(
        manifest.get("taskId", "") or ""
    ):
        raise PipelineInputError("研究方案与当前任务不一致，不能恢复。")
    if str(protocol.get("experimentId", "") or "") != str(
        manifest.get("experimentId", "") or ""
    ):
        raise PipelineInputError("研究方案与当前实验路线不一致，不能恢复。")
    if not str(protocol.get("protocolId", "") or ""):
        raise PipelineInputError("研究方案缺少 protocolId，不能恢复。")


def _persisted_advanced_summary(
    path: Path,
    supplied: Optional[Dict[str, object]],
    manifest: Dict[str, object],
) -> Dict[str, object]:
    if not path.is_file():
        if supplied:
            raise PipelineInputError("调用方高级验证摘要没有当前 Output 持久化依据。")
        return {}
    persisted, _ = _read_json_with_sha256(path, "高级验证摘要")
    if str(persisted.get("schema", "") or "") != ADVANCED_SUMMARY_SCHEMA:
        raise PipelineInputError("高级验证摘要 schema 不受支持，不能生成报告。")
    if str(persisted.get("taskId", "") or "") != str(
        manifest.get("taskId", "") or ""
    ):
        raise PipelineInputError("高级验证摘要与当前任务不一致。")
    if str(persisted.get("experimentId", "") or "") != str(
        manifest.get("experimentId", "") or ""
    ):
        raise PipelineInputError("高级验证摘要与当前实验路线不一致。")
    if supplied is not None:
        if not isinstance(supplied, dict) or supplied != persisted:
            raise PipelineInputError("调用方高级验证摘要与当前 Output 不一致，已拒绝恢复。")
    return persisted


def _apply_figure_style_preserving_base_analysis(
    base_output_dir: Path,
    task_id: str,
    experiment_id: str,
    manifest: Dict[str, object],
    style_manifest: Dict[str, object],
) -> Dict[str, object]:
    """Style advanced evidence only; base artifacts and reports are out of scope."""

    from medradiomics.visualization.renderer import apply_figure_style

    return apply_figure_style(
        output_dir=base_output_dir,
        task_id=task_id,
        experiment_id=experiment_id,
        style_id=str(
            style_manifest.get("styleId", "radiology_series")
            or "radiology_series"
        ),
        palette_id=str(style_manifest.get("paletteId", "") or ""),
        experiment_code=str(manifest.get("experimentCode", "") or ""),
        refresh_report=False,
        render_scope="advanced_validation",
    )


def _advanced_not_ready_summary(
    protocol_config: Dict[str, object],
    reason: object,
) -> Dict[str, object]:
    """Return the fixed, machine-readable outcome for an unmet validation gate."""

    reason_text = str(reason)
    return {
        "schema": "huangsir.radiomics.advanced_validation_summary.v1",
        "ok": False,
        "status": "not_ready",
        "outcome": "not_ready",
        "stageCompleted": False,
        "baseModelRefit": False,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "protocolId": protocol_config.get("protocolId", ""),
        "protocolLabel": protocol_config.get("protocolLabel", ""),
        "reason": reason_text,
        "warnings": ["高级验证未执行：" + reason_text],
        "note": "基础模型结果已保留；该提示不能被解释为完成了嵌套或外部验证。",
    }


def _advanced_stage_outcome(
    advanced_summary: Dict[str, object],
) -> Dict[str, object]:
    ready = bool(advanced_summary.get("ok", False)) and str(
        advanced_summary.get("status", "") or ""
    ).casefold() != "not_ready"
    return {
        "schema": "huangsir.radiomics.stage_outcome.v1",
        "stage": "advanced_validation",
        "outcome": "completed" if ready else "not_ready",
        "completed": ready,
        "baseModelRefit": False,
    }


def read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        if suffix == ".xlsx":
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".xls":
            return pd.read_excel(path, engine="xlrd")
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"分析表读取失败：{path}；{exc}") from exc
    raise PipelineInputError(f"分析表只支持 .csv / .xlsx / .xls：{path}")


def output_dir_from_manifest(manifest: Dict[str, object]) -> Path:
    outputs = manifest.get("outputs", {})
    value = outputs.get("outputDir") if isinstance(outputs, dict) else ""
    if not value:
        raise PipelineInputError("队列清单缺少 outputs.outputDir。")
    return Path(str(value))


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def source_paths(manifest: Dict[str, object], output_dir: Path) -> Dict[str, Path]:
    outputs = manifest.get("outputs", {})
    matched_value = outputs.get("matchedClinical", "") if isinstance(outputs, dict) else ""
    if not matched_value:
        raise PipelineInputError("队列清单缺少 matchedClinical 输出路径。")
    paths = {
        "matchedClinical": Path(str(matched_value)),
        "fusion": output_dir / "fusion_table.csv",
    }
    for label, path in paths.items():
        if not path.exists() or not path.is_file():
            raise PipelineInputError(f"分析缺少 {label}：{path}")
    return paths


def outcome_columns_from_manifest(manifest: Dict[str, object]) -> List[str]:
    schema = manifest.get("clinicalSchema", {})
    if not isinstance(schema, dict):
        return []
    columns: List[str] = []
    survival = schema.get("survivalColumns", {})
    if isinstance(survival, dict):
        columns.extend(str(value) for value in survival.values() if value)
    target = str(schema.get("classificationTarget", "") or "")
    if target:
        columns.append(target)
    return list(dict.fromkeys(columns))


def load_modeling_table(manifest: Dict[str, object], output_dir: Path) -> pd.DataFrame:
    paths = source_paths(manifest, output_dir)
    fusion = read_table(paths["fusion"])
    clinical = read_table(paths["matchedClinical"])
    if ID_COLUMN not in fusion.columns or ID_COLUMN not in clinical.columns:
        raise PipelineInputError("融合表或临床结局表缺少 ID 列。")
    fusion = fusion.copy()
    clinical = clinical.copy()
    fusion[ID_COLUMN] = fusion[ID_COLUMN].map(normalize_id)
    clinical[ID_COLUMN] = clinical[ID_COLUMN].map(normalize_id)
    outcome_columns = [column for column in outcome_columns_from_manifest(manifest) if column in clinical.columns]
    if not outcome_columns:
        fallback_names = {
            "os",
            "os status",
            "os_time",
            "os_event",
            "pfs",
            "pfs status",
            "pfs_time",
            "pfs_event",
            "dfs",
            "dfs status",
            "dfs_time",
            "dfs_event",
            "label",
            "target",
        }
        fallback = [
            column
            for column in clinical.columns
            if str(column).lower() in fallback_names
        ]
        outcome_columns = fallback
    return fusion.merge(clinical[[ID_COLUMN] + outcome_columns], on=ID_COLUMN, how="left", suffixes=("", "__outcome"))


def survival_outcome_columns(manifest: Dict[str, object], table: pd.DataFrame) -> Tuple[str, str]:
    return resolve_manifest_survival_columns(manifest, table.columns)


def classification_target_column(manifest: Dict[str, object], table: pd.DataFrame) -> str:
    schema = manifest.get("clinicalSchema", {})
    configured = str(
        schema.get("classificationTarget", "") if isinstance(schema, dict) else ""
    ).strip()
    if configured:
        matches = [
            str(column).strip()
            for column in table.columns
            if str(column).strip().casefold() == configured.casefold()
        ]
        if len(matches) != 1:
            raise PipelineInputError(
                "manifest 显式分类目标列 %s 不在建模表中，或大小写归一后不唯一。"
                % configured
            )
        column = matches[0]
        values = table[column].dropna().astype(str).str.strip()
        values = values[values != ""]
        if values.nunique() >= 2:
            return column
        raise PipelineInputError(
            "manifest 显式分类目标列 %s 至少需要两个非空类别。" % configured
        )
    candidates = classification_target_candidates(table)
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        raise PipelineInputError(
            "建模表存在多个分类结局候选（%s），manifest.clinicalSchema.classificationTarget "
            "必须显式选择，禁止按 alias 顺序静默首选。" % "、".join(candidates)
        )
    raise PipelineInputError("没有找到至少包含两个类别的分类结局列。")


def classification_outcome_candidates(table: pd.DataFrame) -> List[str]:
    """Return all alias-backed outcome columns that must not become features."""

    aliases = {
        str(value).strip().casefold()
        for value in CLASSIFICATION_TARGET_ALIASES
    }
    candidates = []
    for column in table.columns:
        if raw_feature_name(column).casefold() not in aliases:
            continue
        values = table[column].dropna().astype(str).str.strip()
        values = values[values != ""]
        if int(values.nunique()) >= 2:
            candidates.append(str(column))
    return candidates


def resolve_binary_positive_class(
    manifest: Dict[str, object],
    classes: Sequence[object],
    analysis_config: Optional[Dict[str, object]] = None,
    validation_config: Optional[Dict[str, object]] = None,
) -> Tuple[str, str]:
    """Resolve an explicit, auditable positive class for binary outcomes.

    LabelEncoder ordering is an implementation detail and must never decide
    which clinical state sensitivity, PPV, calibration, and threshold metrics
    describe.  Explicit manifest/protocol values take priority.  Automatic
    inference is deliberately limited to unambiguous conventional pairs.
    """

    labels = [str(value).strip() for value in classes]
    if len(labels) != 2:
        raise PipelineInputError("正类契约只适用于恰好两个类别的分类任务。")
    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, dict) else {}
    schema_positive_source = str(schema.get("positiveClassSource", "") or "").strip()
    analysis = analysis_config if isinstance(analysis_config, dict) else {}
    validation = validation_config if isinstance(validation_config, dict) else {}
    candidates = [
        (
            schema_positive_source or "manifest.clinicalSchema.positiveClass",
            schema.get("positiveClass"),
        ),
        ("manifest.clinicalSchema.positiveLabel", schema.get("positiveLabel")),
        ("manifest.positiveClass", manifest.get("positiveClass")),
        ("manifest.positiveLabel", manifest.get("positiveLabel")),
        ("protocol.analysis.positiveClass", analysis.get("positiveClass")),
        ("protocol.analysis.positiveLabel", analysis.get("positiveLabel")),
        ("protocol.validation.positiveClass", validation.get("positiveClass")),
        ("protocol.validation.positiveLabel", validation.get("positiveLabel")),
    ]
    normalized_labels: Dict[str, List[str]] = {}
    for label in labels:
        normalized_labels.setdefault(label.casefold(), []).append(label)
    for source, configured in candidates:
        if configured is None or not str(configured).strip():
            continue
        requested = str(configured).strip()
        exact = [label for label in labels if label == requested]
        matches = exact or normalized_labels.get(requested.casefold(), [])
        if len(matches) != 1:
            raise PipelineInputError(
                "显式正类 %s 与实际类别不唯一匹配；实际类别：%s。"
                % (requested, "、".join(labels))
            )
        return str(matches[0]), source

    inferred_positive, inferred_source = infer_safe_positive_class(labels)
    if inferred_positive:
        return inferred_positive, inferred_source
    raise PipelineInputError(
        "二分类未明确正类，且类别不能安全推断：%s。请在 clinicalSchema 或研究方案的 "
        "analysis/validation 中设置 positiveClass；系统仅自动识别 0/1、False/True、"
        "Negative/Positive、Neg/Pos 与 阴性/阳性。" % "、".join(labels)
    )


def stratified_holdout_indices(
    labels,
    test_fraction: float,
    random_state: int,
    minimum_training_per_class: int = 2,
):
    """Return a capacity-checked stratified split or a clear fallback reason."""

    import numpy as np
    from sklearn.model_selection import train_test_split

    fraction = float(test_fraction)
    if not 0.0 < fraction < 1.0:
        raise PipelineInputError("留出比例必须严格位于 0 和 1 之间。")
    y = np.asarray(labels)
    unique = set(y.tolist())
    if len(unique) < 2:
        return None, "分类留出至少需要两个类别。"
    try:
        train_index, test_index = train_test_split(
            np.arange(len(y)),
            test_size=fraction,
            random_state=int(random_state),
            stratify=y,
        )
    except ValueError as exc:
        return None, "分层留出容量不足：%s" % exc
    train_counts = pd.Series(y[train_index]).value_counts()
    test_counts = pd.Series(y[test_index]).value_counts()
    if len(train_counts) != len(unique) or len(test_counts) != len(unique):
        return None, "分层留出后训练集或验证集缺失类别。"
    if int(train_counts.min()) < int(minimum_training_per_class):
        return None, (
            "分层留出后训练集最小类别仅 %d 例，少于内层验证所需的 %d 例。"
            % (int(train_counts.min()), int(minimum_training_per_class))
        )
    return (train_index, test_index), ""


def raw_feature_name(column: object) -> str:
    text = str(column).strip()
    return text.split("__", 1)[-1].strip().lower()


def endpoint_like(column: object) -> bool:
    name = raw_feature_name(column)
    exact = {
        "os", "os status", "pfs", "pfs status", "dfs", "dfs status", "lrrfs", "lrrfs status",
        "dmfs", "dmfs status", "mortality status", "time of death", "cause of death",
        "progression status", "time to progression", "recurrence status", "time to recurrence",
        "recurrence event", "recurrence event.1", "metastasis status", "time to metastasis", "metastasis event",
    }
    if name in exact:
        return True
    compact = name.replace("-", "_").replace(" ", "_")
    endpoint_prefixes = (
        "os",
        "pfs",
        "dfs",
        "lrrfs",
        "dmfs",
        "efs",
        "rfs",
        "css",
        "dss",
        "mortality",
        "progression",
        "recurrence",
        "metastasis",
    )
    endpoint_suffixes = ("time", "event", "status", "outcome", "survival")
    if compact in {"followup_time", "follow_up_time", "time_to_event", "event_time"}:
        return True
    if any(
        compact == prefix or compact.startswith(prefix + "_")
        for prefix in endpoint_prefixes
    ) and any(
        compact == suffix or compact.endswith("_" + suffix)
        for suffix in endpoint_suffixes
    ):
        return True
    if compact.endswith(("_event", "_survival", "_survival_time", "_survival_status", "_outcome")):
        return True
    return False


def identifier_like(column: object, values: pd.Series) -> bool:
    name = raw_feature_name(column)
    non_missing = values.dropna()
    if non_missing.empty:
        return False
    unique_ratio = float(non_missing.astype(str).nunique()) / max(1, len(non_missing))
    compact = name.replace("-", "_").replace(" ", "_").strip("_")
    id_named = (
        compact == "id"
        or compact.startswith("id_")
        or compact.endswith("_id")
        or "_id_" in compact
        or compact in {"patientid", "patient_id", "subjectid", "subject_id", "caseid", "case_id"}
        or "病历号" in name
        or "影像号" in name
        or "患者编号" in name
    )
    return id_named and unique_ratio > 0.75


def prepare_feature_matrix(
    table: pd.DataFrame,
    excluded: Iterable[str],
    fit_indices: Optional[Sequence[int]] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    import numpy as np

    excluded_set = {str(item) for item in excluded}
    numeric: Dict[str, pd.Series] = {}
    categorical: Dict[str, pd.Series] = {}
    skipped_leakage: List[str] = []
    skipped_identifier: List[str] = []
    skipped_quality: List[str] = []
    fit_positions = list(fit_indices) if fit_indices is not None else list(range(len(table)))
    if not fit_positions:
        raise PipelineInputError("特征工程没有可用于拟合的训练样本。")
    fit_table = table.iloc[fit_positions]

    for column in table.columns:
        if column == ID_COLUMN or column in excluded_set:
            continue
        series = table[column].replace([np.inf, -np.inf], np.nan)
        fit_series = fit_table[column].replace([np.inf, -np.inf], np.nan)
        if endpoint_like(column):
            skipped_leakage.append(str(column))
            continue
        if identifier_like(column, fit_series):
            skipped_identifier.append(str(column))
            continue
        non_missing = fit_series.dropna()
        if len(non_missing) < max(4, int(len(fit_series) * 0.1)) or float(fit_series.isna().mean()) > 0.95:
            skipped_quality.append(str(column))
            continue

        converted_fit = pd.to_numeric(fit_series, errors="coerce")
        conversion_ratio = float(converted_fit.notna().sum()) / max(1, int(fit_series.notna().sum()))
        if conversion_ratio >= 0.8:
            if converted_fit.nunique(dropna=True) > 1:
                numeric[str(column)] = pd.to_numeric(series, errors="coerce").astype(float)
            else:
                skipped_quality.append(str(column))
            continue

        fit_text = fit_series.astype("object").where(fit_series.notna(), "Missing").astype(str).str.strip()
        fit_text = fit_text.replace({"": "Missing", "nan": "Missing", "NaT": "Missing"})
        unique_count = int(fit_text.nunique())
        if 2 <= unique_count <= 20:
            categories = sorted(str(value) for value in fit_text.unique())
            text = series.astype("object").where(series.notna(), "Missing").astype(str).str.strip()
            text = text.replace({"": "Missing", "nan": "Missing", "NaT": "Missing"})
            categorical[str(column)] = pd.Series(
                pd.Categorical(text, categories=categories),
                index=table.index,
            )
        else:
            skipped_quality.append(str(column))

    frames: List[pd.DataFrame] = []
    if numeric:
        frames.append(pd.DataFrame(numeric, index=table.index))
    if categorical:
        category_frame = pd.DataFrame(categorical, index=table.index)
        frames.append(pd.get_dummies(category_frame, prefix_sep="=", dummy_na=False, dtype=float))
    if not frames:
        raise PipelineInputError("融合表中没有足够的数值或低基数分类特征可用于建模。")

    matrix = pd.concat(frames, axis=1)
    matrix = matrix.loc[:, ~matrix.columns.duplicated()].astype(float)
    matrix = matrix.replace([np.inf, -np.inf], np.nan)
    fit_matrix = matrix.iloc[fit_positions]
    non_constant = [column for column in matrix.columns if fit_matrix[column].nunique(dropna=True) > 1]
    matrix = matrix[non_constant]
    if matrix.empty:
        raise PipelineInputError("特征清洗后没有保留可建模特征。")
    return matrix, {
        "rawNumericFeatures": int(len(numeric)),
        "rawCategoricalFeatures": int(len(categorical)),
        "engineeredFeatures": int(len(matrix.columns)),
        "schemaFitSamples": int(len(fit_positions)),
        "schemaFitScope": "training_only" if fit_indices is not None else "full_cohort",
        "excludedLeakageFeatures": skipped_leakage,
        "excludedIdentifierFeatures": skipped_identifier,
        "excludedLowQualityFeatures": skipped_quality,
    }


def import_plotting():
    try:
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib import font_manager

        font_names = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"]
        for font_path in [Path(r"C:\Windows\Fonts\msyh.ttc"), Path(r"C:\Windows\Fonts\simhei.ttf")]:
            if font_path.exists():
                try:
                    font_manager.fontManager.addfont(str(font_path))
                    detected_name = font_manager.FontProperties(fname=str(font_path)).get_name()
                    font_names.insert(0, detected_name)
                    break
                except Exception:  # noqa: BLE001
                    continue
        matplotlib.rcParams["font.sans-serif"] = font_names
        matplotlib.rcParams["axes.unicode_minus"] = False
        # Publication-friendly axis styling: larger, bold axis labels/titles and
        # pure-black coordinate text (ticks + tick numbers) for readability.
        matplotlib.rcParams.update(
            {
                "font.size": 10.5,
                "axes.titlesize": 13.0,
                "axes.titleweight": "bold",
                "axes.labelsize": 13.0,
                "axes.labelweight": "bold",
                "axes.labelcolor": "#000000",
                "xtick.color": "#000000",
                "ytick.color": "#000000",
                "xtick.labelsize": 11.5,
                "ytick.labelsize": 11.5,
            }
        )
        import matplotlib.pyplot as plt
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(
            "结果图引擎初始化失败：%s：%s。请重新运行环境自检。" % (exc.__class__.__name__, exc)
        ) from exc
    return plt


def figure_colors(output_dir: Path) -> List[str]:
    try:
        from medradiomics.visualization.theme import colors_for_output

        return colors_for_output(output_dir)
    except Exception:
        return list(DEFAULT_COLORS)


def compact_feature_label(value: object, max_length: int = 34) -> str:
    raw = str(value)
    if raw.startswith("rad__"):
        parts = raw.split("__")
        if len(parts) >= 4:
            channel = str(parts[1] or "default")
            roi = str(parts[2] or "ROI").replace("roi_", "ROI").replace("roi", "ROI")
            tokens = [token for token in str(parts[3]).split("_") if token]
            transform = ""
            if tokens and tokens[0].casefold() == "original":
                tokens = tokens[1:]
            elif tokens and tokens[0].casefold() == "wavelet":
                transform = "Wavelet"
                if len(tokens) > 1 and len(tokens[1]) <= 4:
                    transform += "-" + tokens.pop(1)
                tokens = tokens[1:]
            elif tokens:
                transform = tokens.pop(0)
            family_lookup = {
                "firstorder": "First-order",
                "shape": "Shape",
                "shape2D": "Shape2D",
                "glcm": "GLCM",
                "glrlm": "GLRLM",
                "glszm": "GLSZM",
                "gldm": "GLDM",
                "ngtdm": "NGTDM",
            }
            family = family_lookup.get(tokens[0], tokens[0]) if tokens else ""
            feature = " ".join(tokens[1:]) if len(tokens) > 1 else family
            if len(tokens) <= 1:
                family = ""
            scope = roi if channel.casefold() == "default" else "%s/%s" % (channel, roi)
            detail = " ".join(item for item in (transform, family, feature) if item)
            text = "Rad · %s · %s" % (scope, detail)
        else:
            text = raw
    else:
        text = raw
    replacements = {
        "clinic__": "Clinical · ",
        "rad__": "Rad · ",
        "deep__": "Deep · ",
        "habitat__": "Habitat · ",
        "he__": "HE · ",
        "report__": "Report · ",
        "twin__": "Twin · ",
        "original_firstorder_": "First-order · ",
        "original_shape_": "Shape · ",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    text = text.replace("_", " ").strip()
    if len(text) <= max_length:
        return text
    head = max(10, max_length // 2 - 2)
    tail = max(10, max_length - head - 3)
    return text[:head].rstrip() + "..." + text[-tail:].lstrip()


def plot_feature_ranking(selected: pd.DataFrame, output_path: Path, colors: Sequence[str]) -> None:
    plt = import_plotting()
    data = selected.head(MAX_REPORTED_FEATURES).sort_values("score", ascending=True).copy()
    data["label"] = data["feature"].map(lambda value: compact_feature_label(value, 44))
    fig, ax = plt.subplots(figsize=(8.2, max(3.4, 0.34 * len(data) + 1.4)), dpi=180)
    ax.barh(data["label"], data["score"], color=colors[0])
    ax.set_xlabel("selection score")
    ax.set_title("Feature selection ranking")
    ax.grid(axis="x", color="#E5E1D8", linewidth=0.8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def plot_logistic_lasso_path(
    transformed_train,
    y_train,
    feature_names: Sequence[str],
    c_values: Sequence[float],
    selected_c: float,
    output_path: Path,
    table_path: Path,
    colors: Sequence[str],
    random_state: int = RANDOM_STATE,
) -> bool:
    """Plot real L1-logistic coefficient paths on the fitted training schema."""

    import numpy as np
    from sklearn.linear_model import LogisticRegression

    matrix = np.asarray(transformed_train, dtype=float)
    labels = np.asarray(y_train)
    names = [str(value) for value in feature_names]
    if matrix.ndim != 2 or matrix.shape[1] != len(names) or len(set(labels.tolist())) != 2:
        return False
    rows = []
    for c_value in sorted({float(value) for value in c_values if float(value) > 0.0}):
        try:
            estimator = LogisticRegression(
                C=c_value,
                penalty="l1",
                solver="liblinear",
                class_weight="balanced",
                max_iter=5000,
                random_state=random_state,
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                estimator.fit(matrix, labels)
            coefficients = np.asarray(estimator.coef_, dtype=float).reshape(-1)
        except Exception:  # noqa: BLE001 - optional supporting visual
            continue
        if len(coefficients) != len(names):
            continue
        penalty = 1.0 / c_value
        rows.extend(
            {
                "C": c_value,
                "lambda": penalty,
                "log10Lambda": math.log10(penalty),
                "feature": name,
                "coefficient": float(coefficient),
                "selectedC": float(selected_c),
                "selectedLambda": 1.0 / float(selected_c),
                "fitScope": "development_training_schema",
            }
            for name, coefficient in zip(names, coefficients)
        )
    path_table = pd.DataFrame(rows)
    if path_table.empty:
        return False
    strengths = (
        path_table.groupby("feature")["coefficient"]
        .apply(lambda values: float(values.abs().max()))
        .sort_values(ascending=False)
    )
    visible = list(strengths.head(12).index)
    if not visible:
        return False
    path_table.to_csv(table_path, index=False, encoding="utf-8-sig")
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(7.6, 5.0), dpi=180)
    for index, feature in enumerate(visible):
        data = path_table[path_table["feature"] == feature].sort_values("log10Lambda")
        ax.plot(
            data["log10Lambda"],
            data["coefficient"],
            marker="o",
            linewidth=1.6,
            markersize=3.2,
            color=colors[index % len(colors)],
            label=compact_feature_label(feature, 30),
        )
    selected_lambda = 1.0 / float(selected_c)
    ax.axvline(
        math.log10(selected_lambda),
        color="#3B3B38",
        linestyle="--",
        linewidth=1.2,
        label="selected lambda",
    )
    ax.axhline(0.0, color="#9A9992", linewidth=0.9)
    ax.set_xlabel("log10(lambda), lambda = 1 / C")
    ax.set_ylabel("Coefficient")
    ax.set_title("L1 logistic coefficient paths")
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False, fontsize=6.5, ncol=2)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_logistic_penalty_validation(
    search_table: pd.DataFrame,
    selected_c: float,
    output_path: Path,
    colors: Sequence[str],
) -> bool:
    """Plot the real fold-local GridSearchCV penalty scores when estimable."""

    import numpy as np

    if search_table is None or search_table.empty:
        return False
    data = search_table.copy()
    data["C"] = pd.to_numeric(data.get("C"), errors="coerce")
    data["meanScore"] = pd.to_numeric(data.get("meanScore"), errors="coerce")
    if "stdScore" in data.columns:
        data["stdScore"] = pd.to_numeric(data["stdScore"], errors="coerce").fillna(0.0)
    else:
        data["stdScore"] = 0.0
    data = data[(data["C"] > 0.0) & np.isfinite(data["meanScore"])].copy()
    if len(data) < 2:
        return False
    data["log10Lambda"] = np.log10(1.0 / data["C"])
    data = data.sort_values("log10Lambda")
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(6.8, 4.8), dpi=180)
    ax.errorbar(
        data["log10Lambda"],
        data["meanScore"],
        yerr=data["stdScore"],
        color=colors[0],
        marker="o",
        linewidth=2.0,
        capsize=3,
    )
    ax.axvline(
        math.log10(1.0 / float(selected_c)),
        color=colors[4 % len(colors)],
        linestyle="--",
        linewidth=1.4,
        label="selected lambda",
    )
    ax.set_xlabel("log10(lambda), lambda = 1 / C")
    ax.set_ylabel("Mean inner-fold ROC AUC")
    ax.set_title("L1 penalty selection (fold-local cross-validation)")
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_correlation(matrix: pd.DataFrame, feature_names: Sequence[str], output_path: Path) -> None:
    import numpy as np

    names = list(feature_names)[:14]
    if len(names) < 2:
        return
    values = matrix[names].copy()
    values = values.fillna(values.median(numeric_only=True)).fillna(0.0)
    corr = values.corr().fillna(0.0)
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(8.0, 6.2), dpi=180)
    image = ax.imshow(corr.values, vmin=-1, vmax=1, cmap="RdBu_r")
    labels = [compact_feature_label(item, 30) for item in names]
    ax.set_xticks(np.arange(len(labels)))
    ax.set_yticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, rotation=65, ha="right", fontsize=7.5)
    ax.set_yticklabels(labels, fontsize=7.5)
    ax.set_title("Selected feature correlation")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def plot_annotated_feature_cluster_heatmap(
    matrix: pd.DataFrame,
    feature_names: Sequence[str],
    output_path: Path,
    metadata_path: Path,
    clinical_columns: Optional[Sequence[str]] = None,
    fit_indices: Optional[Sequence[int]] = None,
) -> Dict[str, object]:
    """Render a development-only hierarchical patient/feature heatmap.

    The optional left annotation strip is derived only from numeric clinical
    columns in the same development cohort.  No patient identifier or source
    row number is written to the figure or metadata.  A figure is still
    produced when no clinical annotation is usable, but the missing strip is
    stated explicitly instead of being silently implied.
    """

    import numpy as np
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import pdist

    indices = (
        np.asarray(list(fit_indices), dtype=int)
        if fit_indices is not None
        else np.arange(len(matrix), dtype=int)
    )
    indices = indices[(indices >= 0) & (indices < len(matrix))]
    names = []
    for value in feature_names:
        name = str(value)
        if name in matrix.columns and name not in names:
            names.append(name)
        if len(names) >= 16:
            break
    result: Dict[str, object] = {
        "ok": False,
        "fitScope": "development_only",
        "developmentSamples": int(len(indices)),
        "clinicalAnnotationColumns": [],
        "clinicalAnnotationStatus": "not_available",
        "patientIdentifiersExported": False,
    }
    if len(indices) < 2 or len(names) < 2:
        result["reason"] = "insufficient_development_samples_or_features"
        write_json(metadata_path, result)
        return result

    values = matrix.iloc[indices][names].apply(pd.to_numeric, errors="coerce")
    medians = values.median(axis=0, numeric_only=True)
    values = values.fillna(medians).fillna(0.0)
    variable_names = [
        name
        for name in names
        if float(pd.to_numeric(values[name], errors="coerce").std(ddof=0)) > 1e-12
    ]
    if len(variable_names) < 2:
        result["reason"] = "fewer_than_two_variable_features"
        write_json(metadata_path, result)
        return result
    values = values[variable_names]
    array = values.to_numpy(dtype=float)
    means = np.nanmean(array, axis=0)
    stds = np.nanstd(array, axis=0)
    stds[stds <= 1e-12] = 1.0
    standardized = np.clip((array - means) / stds, -3.0, 3.0)

    def cluster_order(data) -> np.ndarray:
        if len(data) < 2:
            return np.arange(len(data), dtype=int)
        distances = pdist(data, metric="euclidean")
        if not len(distances) or not np.isfinite(distances).all() or float(np.max(distances)) <= 1e-12:
            return np.arange(len(data), dtype=int)
        return np.asarray(leaves_list(linkage(distances, method="average")), dtype=int)

    patient_order = cluster_order(standardized)
    feature_order = cluster_order(standardized.T)
    ordered = standardized[patient_order][:, feature_order]
    ordered_names = [variable_names[int(index)] for index in feature_order]

    annotation_names = []
    annotation_columns = []
    for value in clinical_columns or []:
        name = str(value)
        if (
            name not in matrix.columns
            or name in annotation_names
        ):
            continue
        column = pd.to_numeric(matrix.iloc[indices][name], errors="coerce")
        if int(column.notna().sum()) < 2 or int(column.nunique(dropna=True)) < 2:
            continue
        median = float(column.median())
        numeric = column.fillna(median).to_numpy(dtype=float)
        low = float(np.min(numeric))
        high = float(np.max(numeric))
        normalized = (numeric - low) / (high - low) if high > low else np.zeros(len(numeric))
        annotation_names.append(name)
        annotation_columns.append(normalized[patient_order])
        if len(annotation_names) >= 3:
            break

    plt = import_plotting()
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(10.2, max(5.0, min(9.0, 2.6 + 0.055 * len(indices)))),
        dpi=180,
        gridspec_kw={"width_ratios": [max(0.8, 0.45 * max(1, len(annotation_names))), 8.0]},
        sharey=True,
    )
    annotation_ax, heatmap_ax = axes
    if annotation_columns:
        annotation_array = np.column_stack(annotation_columns)
        annotation_ax.imshow(annotation_array, aspect="auto", cmap="viridis", vmin=0.0, vmax=1.0)
        annotation_ax.set_xticks(range(len(annotation_names)))
        annotation_ax.set_xticklabels(
            [compact_feature_label(name, 22) for name in annotation_names],
            rotation=65,
            ha="right",
            fontsize=7,
        )
        annotation_ax.set_title("Clinical\nannotation", fontsize=9)
        result["clinicalAnnotationColumns"] = list(annotation_names)
        result["clinicalAnnotationStatus"] = "available"
    else:
        annotation_ax.set_facecolor("#F5F4EF")
        annotation_ax.text(
            0.5,
            0.5,
            "No clinical\nannotation\navailable",
            ha="center",
            va="center",
            fontsize=8,
            color="#66645F",
            transform=annotation_ax.transAxes,
        )
        annotation_ax.set_xticks([])
        annotation_ax.set_title("Clinical annotation", fontsize=9)
    annotation_ax.set_yticks([])
    image = heatmap_ax.imshow(ordered, aspect="auto", cmap="RdBu_r", vmin=-2.5, vmax=2.5)
    heatmap_ax.set_xticks(range(len(ordered_names)))
    heatmap_ax.set_xticklabels(
        [compact_feature_label(name, 30) for name in ordered_names],
        rotation=65,
        ha="right",
        fontsize=7,
    )
    heatmap_ax.set_yticks([])
    heatmap_ax.set_ylabel("Development cases (clustered; identifiers hidden)")
    heatmap_ax.set_title("Development-only hierarchical feature clustering")
    fig.colorbar(image, ax=heatmap_ax, fraction=0.025, pad=0.02, label="Development z-score")
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)

    result.update(
        {
            "ok": True,
            "featureCount": int(len(ordered_names)),
            "clusteringMethod": "average_linkage_euclidean_on_development_z_scores",
            "featureOrder": ordered_names,
        }
    )
    write_json(metadata_path, result)
    return result


def plot_feature_matrix(matrix: pd.DataFrame, feature_names: Sequence[str], output_path: Path) -> None:
    import numpy as np

    names = list(feature_names)[:16]
    if not names:
        return
    values = matrix[names].copy().fillna(matrix[names].median(numeric_only=True)).fillna(0.0)
    values = values.head(80)
    array = values.values.astype(float)
    mean = np.nanmean(array, axis=0)
    std = np.nanstd(array, axis=0)
    std[std <= 1e-12] = 1.0
    array = (array - mean) / std
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(9.0, 5.2), dpi=180)
    image = ax.imshow(array, aspect="auto", cmap="RdBu_r", vmin=-2.5, vmax=2.5)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels([compact_feature_label(item, 28) for item in names], rotation=65, ha="right", fontsize=7.5)
    ax.set_ylabel("Patients")
    ax.set_title("Patient-feature matrix")
    fig.colorbar(image, ax=ax, fraction=0.025, pad=0.02)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def decision_curve_points(
    y_true,
    probabilities,
    sample_weight=None,
    normalization_count: Optional[int] = None,
):
    import numpy as np

    y = np.asarray(y_true).astype(int)
    p = np.asarray(probabilities).astype(float)
    if len(y) != len(p):
        raise PipelineInputError("决策曲线的标签与预测概率长度不一致。")
    if sample_weight is None:
        weights = np.ones(len(y), dtype=float)
    else:
        weights = np.asarray(sample_weight).astype(float)
        if len(weights) != len(y):
            raise PipelineInputError("决策曲线的 IPCW 权重与标签长度不一致。")
        if not np.isfinite(weights).all() or (weights < 0).any():
            raise PipelineInputError("决策曲线的 IPCW 权重必须为有限非负数。")
    denominator = int(normalization_count) if normalization_count is not None else len(y)
    if denominator <= 0:
        raise PipelineInputError("决策曲线缺少可用的归一化样本数。")
    thresholds = np.linspace(0.05, 0.90, 36)
    weighted_positive = float(weights[y == 1].sum())
    weighted_negative = float(weights[y == 0].sum())
    model_values = []
    all_values = []
    for threshold in thresholds:
        predicted = p >= threshold
        tp = float(weights[(predicted == 1) & (y == 1)].sum())
        fp = float(weights[(predicted == 1) & (y == 0)].sum())
        weight = threshold / max(1e-8, 1.0 - threshold)
        model_values.append((tp / denominator) - (fp / denominator) * weight)
        all_values.append(
            (weighted_positive / denominator)
            - (weighted_negative / denominator) * weight
        )
    return thresholds, model_values, all_values


def _decision_curve_display_geometry(
    model_values: Sequence[float],
    all_values: Sequence[float],
) -> Dict[str, object]:
    """Keep DCA plots readable without silently dropping an extreme tail.

    Exact net benefits remain in the companion CSV.  The plot is inclusive
    unless a high-threshold treat-all tail would compress the model/zero region;
    that tail is then pinned to an explicitly labelled display floor.
    """
    finite_model = [float(value) for value in model_values if math.isfinite(float(value))]
    finite_all = [float(value) for value in all_values if math.isfinite(float(value))]
    if not finite_model or not finite_all:
        raise PipelineInputError("决策曲线缺少可绘制的有限净获益值。")

    raw_values = finite_model + finite_all + [0.0]
    raw_min = min(raw_values)
    raw_max = max(raw_values)
    model_min = min(finite_model + [0.0])
    body_span = max(0.15, raw_max - model_min)
    readable_extra_depth = max(0.25, min(0.75, body_span * 2.0))
    readable_floor = model_min - readable_extra_depth
    clip_floor = readable_floor if raw_min < readable_floor else None

    if clip_floor is None:
        display_all = [float(value) for value in all_values]
        displayed_min = raw_min
    else:
        display_all = [
            max(float(value), clip_floor) if math.isfinite(float(value)) else float("nan")
            for value in all_values
        ]
        displayed_min = min(
            finite_model
            + [value for value in display_all if math.isfinite(value)]
            + [0.0]
        )

    displayed_max = max(raw_max, 0.15)
    displayed_span = max(0.15, displayed_max - displayed_min)
    padding = max(0.02, min(0.08, displayed_span * 0.08))
    return {
        "modelValues": [float(value) for value in model_values],
        "treatAllValues": display_all,
        "yLimits": (displayed_min - padding, displayed_max + padding),
        "clipFloor": clip_floor,
    }


def plot_decision_curve(
    y_true,
    probabilities,
    output_path: Path,
    colors: Sequence[str],
    sample_weight=None,
    normalization_count: Optional[int] = None,
    curve_metadata: Optional[Dict[str, object]] = None,
    title: str = "Decision curve analysis",
) -> None:
    thresholds, model_values, all_values = decision_curve_points(
        y_true,
        probabilities,
        sample_weight=sample_weight,
        normalization_count=normalization_count,
    )
    curve_table = pd.DataFrame(
        {
            "threshold": thresholds,
            "modelNetBenefit": model_values,
            "treatAllNetBenefit": all_values,
            "treatNoneNetBenefit": [0.0] * len(thresholds),
        }
    )
    for key, value in (curve_metadata or {}).items():
        curve_table[str(key)] = value
    curve_table.to_csv(output_path.with_suffix(".csv"), index=False, encoding="utf-8-sig")
    display = _decision_curve_display_geometry(model_values, all_values)
    clip_floor = display["clipFloor"]
    treat_all_label = "Treat all"
    if clip_floor is not None:
        treat_all_label = "Treat all (display clipped below %.2f)" % float(clip_floor)
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(6.2, 4.4), dpi=180)
    ax.plot(thresholds, display["modelValues"], color=colors[0], linewidth=2.3, label="Model")
    ax.plot(
        thresholds,
        display["treatAllValues"],
        color=colors[4],
        linewidth=1.8,
        label=treat_all_label,
    )
    ax.axhline(0.0, color="#737A79", linewidth=1.2, linestyle="--", label="Treat none")
    ax.set_xlabel("Threshold probability")
    ax.set_ylabel("Net benefit")
    ax.set_title(str(title))
    ax.set_ylim(*display["yLimits"])
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    if clip_floor is not None:
        fig.text(
            0.5,
            0.012,
            "Treat-all values below %.2f are pinned to the display floor; exact values remain in CSV."
            % float(clip_floor),
            ha="center",
            va="bottom",
            fontsize=7.0,
            color="#555555",
        )
        fig.tight_layout(rect=(0.0, 0.055, 1.0, 1.0))
    else:
        fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _nomogram_axis_step(span: float) -> float:
    import math as _math

    if span <= 0 or not math.isfinite(span):
        return 1.0
    raw = span / 6.0
    magnitude = 10.0 ** _math.floor(_math.log10(raw)) if raw > 0 else 1.0
    for factor in (1.0, 2.0, 2.5, 5.0, 10.0):
        step = factor * magnitude
        if span / step <= 8.0:
            return step
    return magnitude * 10.0


def _nomogram_risk_mapping(
    total_points: Sequence[float],
    risk_values: Sequence[float],
) -> Optional[Tuple[Any, Any, List[float]]]:
    """Return a validated points-to-probability mapping for a nomogram.

    A risk axis is only honest when it is supported by enough finite observations,
    has a material probability range, and preserves the fitted model's monotone
    points-to-risk relationship.  Returning ``None`` keeps callers fail-closed.
    """
    import numpy as np

    try:
        point_array = np.asarray(total_points, dtype=float).reshape(-1)
        risk_array = np.asarray(risk_values, dtype=float).reshape(-1)
    except (TypeError, ValueError):
        return None
    if point_array.size != risk_array.size or point_array.size < 3:
        return None
    finite = np.isfinite(point_array) & np.isfinite(risk_array)
    if int(finite.sum()) < 3:
        return None
    points = point_array[finite]
    risks = risk_array[finite]
    if float(np.min(risks)) < -1e-9 or float(np.max(risks)) > 1.0 + 1e-9:
        return None
    if int(np.unique(points).size) < 3 or int(np.unique(risks).size) < 3:
        return None
    risk_span = float(np.max(risks) - np.min(risks))
    # Sub-basis-point variation cannot support a readable or scientifically useful
    # probability scale, even if floating-point noise makes its standard deviation
    # technically non-zero.
    if risk_span < 1e-4 or float(np.std(risks)) < 1e-5:
        return None

    order = np.argsort(points, kind="mergesort")
    ordered_points = points[order]
    ordered_risks = risks[order]
    unique_points, inverse = np.unique(ordered_points, return_inverse=True)
    risk_sums = np.zeros(len(unique_points), dtype=float)
    risk_counts = np.zeros(len(unique_points), dtype=float)
    np.add.at(risk_sums, inverse, ordered_risks)
    np.add.at(risk_counts, inverse, 1.0)
    mapped_risks = risk_sums / risk_counts
    monotone_tolerance = max(1e-10, risk_span * 1e-6)
    if np.any(np.diff(mapped_risks) < -monotone_tolerance):
        return None

    # Collapse tied risks so np.interp receives a strictly increasing probability
    # axis.  Averaging their point locations preserves the observed model mapping.
    unique_risks, risk_inverse = np.unique(mapped_risks, return_inverse=True)
    if len(unique_risks) < 3:
        return None
    point_sums = np.zeros(len(unique_risks), dtype=float)
    point_counts = np.zeros(len(unique_risks), dtype=float)
    np.add.at(point_sums, risk_inverse, unique_points)
    np.add.at(point_counts, risk_inverse, 1.0)
    mapped_points = point_sums / point_counts

    low, high = float(unique_risks[0]), float(unique_risks[-1])
    step = _nomogram_axis_step(high - low)
    start = math.ceil((low - 1e-12) / step) * step
    ticks: List[float] = []
    tick = start
    while tick <= high + 1e-12:
        if low - 1e-12 <= tick <= high + 1e-12:
            ticks.append(float(min(1.0, max(0.0, tick))))
        tick += step
    if len(ticks) < 3:
        ticks = [low, (low + high) / 2.0, high]
    ticks = sorted(set(round(value, 12) for value in ticks))
    if len(ticks) < 3:
        return None
    return unique_risks, mapped_points, ticks


def _nomogram_formula_risk_mapping(
    total_span: float,
    points_scale: float,
    base_contribution: float,
    linear_intercept: float,
    risk_transform: str,
    baseline_survival: Optional[float] = None,
) -> Optional[Tuple[Any, Any, List[float]]]:
    """Map nomogram points through the fitted model's exact analytic formula."""

    import numpy as np

    try:
        span = float(total_span)
        scale = float(points_scale)
        offset = float(base_contribution) + float(linear_intercept)
    except (TypeError, ValueError):
        return None
    if (
        not math.isfinite(span)
        or not math.isfinite(scale)
        or not math.isfinite(offset)
        or span <= 1e-9
        or scale <= 1e-12
    ):
        return None
    points = np.linspace(0.0, span, 257)
    linear_predictor = points / scale + offset
    transform = str(risk_transform or "").strip().lower()
    if transform == "logistic":
        clipped = np.clip(linear_predictor, -700.0, 700.0)
        risks = 1.0 / (1.0 + np.exp(-clipped))
    elif transform == "cox_landmark":
        try:
            baseline = float(baseline_survival)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(baseline) or not 0.0 < baseline < 1.0:
            return None
        relative_hazard = np.exp(np.clip(linear_predictor, -50.0, 50.0))
        risks = 1.0 - np.exp(math.log(baseline) * relative_hazard)
    else:
        return None
    return _nomogram_risk_mapping(points, risks)


def _remove_nomogram_output(output_path: Path) -> None:
    """Remove a stale nomogram when the current inputs cannot support one."""
    try:
        output_path.unlink()
    except FileNotFoundError:
        pass


def _nomogram_title(experiment_id: str) -> str:
    if str(experiment_id or "").strip().casefold() == "clinical_he":
        return "Clinical + pathology nomogram"
    return "Radiomics nomogram"


SHARED_MODELING_ARTIFACT_FILENAMES = (
    "analysis_summary.json",
    "analysis_report.xlsx",
    "selected_features.csv",
    "lasso_feature_selection.png",
    "feature_correlation_heatmap.png",
    "annotated_feature_cluster_heatmap.png",
    "annotated_feature_cluster_heatmap.json",
    "feature_matrix_heatmap.png",
    "calibration_curve.png",
    "calibration_curve.csv",
    "calibration_hosmer_lemeshow.csv",
    "decision_curve.png",
    "decision_curve.csv",
    "nomogram.png",
    "shap_values.csv",
    "shap_summary.png",
    "shap_waterfall.png",
    "shap_waterfall.csv",
    "shap_force.png",
    "shap_force.csv",
    "model_comparison.csv",
    "model_comparison.png",
    "model_comparison_roc.csv",
    "model_comparison_delong.csv",
    "radiomics_score_distribution.png",
    "radiomics_score_formula.csv",
    "radiomics_holdout_probability_distribution.png",
    "modality_holdout_probability_distribution.png",
    "cox_linear_predictor_formula.csv",
    "cox_linear_predictor_distribution.png",
    "publication_evidence_manifest.json",
    "external_validation.png",
    "external_multicenter_performance.png",
    "radiogenomics_association.png",
    "subgroup_forest.png",
    "reader_study.png",
    "model_comparison_predictions.csv",
    "model_comparison_bootstrap.csv",
    "model_comparison_calibration.png",
    "model_comparison_calibration.csv",
    "model_comparison_dca.png",
    "model_comparison_dca.csv",
    "table_one.csv",
    "table_one.png",
    "cohort_flow.png",
    "deep_training_curve.png",
    "deep_embedding.png",
    "deep_explainability_manifest.json",
    "deep_explainability_cases.csv",
    "deep_result_manifest.json",
    "deep_result_manifest.json.tmp",
    "deep_embedding_coordinates.csv",
    "deep_feature_matrix.csv",
    "deep_performance_dashboard.png",
    "deep_feature_diagnostics.png",
    "deep_embedding_projection.png",
    "deep_shap_explanation.png",
    "deep_prediction_consistency.png",
    "deep_attention_atlas.png",
    "deep_patch_attribution.png",
    "deep_patient_explanations.png",
    "pathology_result_manifest.json",
    "pathology_result_manifest.json.tmp",
    "pathology_mil_attention_atlas.png",
    "pathology_top_patch_gallery.png",
    "pathology_embedding.png",
    "pathology_lasso_path.png",
    "pathology_feature_cluster_heatmap.png",
    "pathology_tme_spatial_atlas.png",
    "pathology_score_distribution.png",
    "pathology_score_waterfall.png",
    # visualization/renderer.py writes these derived replacements directly
    # into the same analysis directory after modeling completes.
    "feature_type_distribution.png",
    "feature_selection_top_features.png",
    "risk_distribution.png",
    "cox_coefficients.png",
)

CLASSIFICATION_ARTIFACT_FILENAMES = (
    "classifier.pkl",
    "classification_penalty_validation.csv",
    "lasso_logistic_path.csv",
    "lasso_logistic_path.png",
    "lasso_logistic_cv.png",
    "classification_predictions.csv",
    "final_model_apparent_predictions.csv",
    "roc_curve.png",
    "roc_curve.csv",
    "confusion_matrix.png",
    "confusion_matrix.csv",
    "precision_recall_curve.png",
    "precision_recall_curve.csv",
)

SURVIVAL_ARTIFACT_FILENAMES = (
    "cox_model.pkl",
    "cox_coefficients.csv",
    "cox_forest_plot.png",
    "cox_penalty_validation.csv",
    "cox_ph_assumption.csv",
    "lasso_cox_path.png",
    "lasso_cox_path.csv",
    "lasso_cox_cv.png",
    "risk_scores.csv",
    "survival_evaluation_predictions.csv",
    "km_risk_stratification.png",
    "km_risk_stratification.csv",
    "training_censoring_km.csv",
    "time_dependent_auc.png",
    "time_dependent_auc.csv",
)

MODELING_ANALYSIS_ARTIFACT_FILENAMES = tuple(
    dict.fromkeys(
        SHARED_MODELING_ARTIFACT_FILENAMES
        + CLASSIFICATION_ARTIFACT_FILENAMES
        + SURVIVAL_ARTIFACT_FILENAMES
    )
)


def _clear_modeling_analysis_artifacts(analysis_dir: Path) -> None:
    """Clear only known pipeline-owned analysis files before a model rerun.

    Both same-task corrections and classification/survival task switches may fail
    before producing replacement files.  A fixed allow-list prevents stale model
    evidence from entering provenance without recursively deleting the directory
    or touching an unknown user-created file.
    """

    root = Path(analysis_dir)
    for filename in MODELING_ANALYSIS_ARTIFACT_FILENAMES:
        _remove_nomogram_output(root / filename)


def _render_nomogram(
    coefficients_df: pd.DataFrame,
    scaled_values: pd.DataFrame,
    raw_values: pd.DataFrame,
    linear_intercept: float,
    output_path: Path,
    colors: Sequence[str],
    title: str = "Nomogram",
    risk_label: str = "Predicted risk",
    risk_transform: str = "logistic",
    baseline_survival: Optional[float] = None,
    max_features: int = 32,
) -> bool:
    """Draw a complete points nomogram from a fitted linear/Cox model.

    ``coefficients_df`` carries signed coefficients on the standardized scale;
    ``scaled_values`` are development-only covariates used to define readable
    feature ranges.  Every non-zero model coefficient must be displayed; models
    beyond the explicit readability limit fail closed instead of silently showing
    only a top-feature approximation.  The risk axis is evaluated from the exact
    fitted logit or Cox landmark formula, never from an empirical patient scatter.
    """
    import numpy as np

    if coefficients_df is None or coefficients_df.empty:
        _remove_nomogram_output(output_path)
        return False
    data = coefficients_df.copy()
    data["__abs"] = data["coefficient"].astype(float).abs()
    data = data[data["__abs"] > 1e-9].sort_values("__abs", ascending=False)
    if len(data) > int(max_features):
        _remove_nomogram_output(output_path)
        return False
    coefs = {
        str(row["feature"]): float(row["coefficient"])
        for _, row in data.iterrows()
        if str(row["feature"]) in scaled_values.columns
    }
    if not coefs:
        _remove_nomogram_output(output_path)
        return False

    features = list(coefs.keys())
    contributions: Dict[str, pd.Series] = {}
    bases: Dict[str, float] = {}
    ranges: Dict[str, float] = {}
    for feature in features:
        scaled = pd.to_numeric(scaled_values[feature], errors="coerce").fillna(0.0).astype(float)
        contribution = coefs[feature] * scaled
        contributions[feature] = contribution
        bases[feature] = float(contribution.min())
        ranges[feature] = float(contribution.max() - contribution.min())
    max_range = max((value for value in ranges.values()), default=0.0)
    if not math.isfinite(max_range) or max_range <= 1e-9:
        _remove_nomogram_output(output_path)
        return False
    scale = 100.0 / max_range

    total_span = float(sum(ranges[feature] for feature in features) * scale)
    if not math.isfinite(total_span) or total_span <= 1e-9:
        _remove_nomogram_output(output_path)
        return False

    risk_mapping = _nomogram_formula_risk_mapping(
        total_span,
        scale,
        sum(bases.values()),
        linear_intercept,
        risk_transform,
        baseline_survival=baseline_survival,
    )
    if risk_mapping is None:
        _remove_nomogram_output(output_path)
        return False
    mapped_risks, mapped_points, risk_ticks = risk_mapping

    plt = import_plotting()
    row_count = len(features)
    fig_height = max(3.6, 1.2 + 0.62 * row_count + 1.8)
    fig, ax = plt.subplots(figsize=(9.4, fig_height), dpi=180)
    axis_max = max(100.0, total_span)
    label_x = -0.035 * axis_max
    ax.set_xlim(label_x - 0.01 * axis_max, axis_max * 1.025)
    ax.set_ylim(-1.6, row_count + 3.6)
    ax.axis("off")

    y_points = row_count + 2.6
    ax.hlines(y_points, 0, 100, color="#3A3A3A", linewidth=1.4)
    for point in range(0, 101, 10):
        ax.vlines(point, y_points - 0.12, y_points + 0.12, color="#3A3A3A", linewidth=1.0)
        ax.text(point, y_points + 0.34, str(point), ha="center", va="bottom", fontsize=7)
    ax.text(label_x, y_points, "Points", ha="right", va="center", fontsize=9, fontweight="bold")

    for index, feature in enumerate(features):
        y = row_count + 1.5 - index
        scaled = pd.to_numeric(scaled_values[feature], errors="coerce").fillna(0.0).astype(float)
        raw = pd.to_numeric(raw_values[feature], errors="coerce") if feature in raw_values.columns else scaled
        # The plotted point locations come from the development values after
        # median imputation.  Apply the same development-only imputation before
        # deriving raw-value tick labels, otherwise missing values make the raw
        # quantiles drift away from their positions on the standardized axis.
        if feature in raw_values.columns:
            raw_median = float(raw.median()) if raw.notna().any() else float("nan")
            raw = raw.fillna(raw_median) if math.isfinite(raw_median) else scaled
        line_points = (contributions[feature].values - bases[feature]) * scale
        low, high = float(np.min(line_points)), float(np.max(line_points))
        ax.hlines(y, low, high, color=colors[0], linewidth=1.4)
        for quantile in (0.0, 0.25, 0.5, 0.75, 1.0):
            scaled_q = float(scaled.quantile(quantile))
            point = (coefs[feature] * scaled_q - bases[feature]) * scale
            ax.vlines(point, y - 0.1, y + 0.1, color=colors[0], linewidth=0.9)
            raw_q = float(raw.quantile(quantile)) if hasattr(raw, "quantile") else scaled_q
            ax.text(point, y - 0.3, f"{raw_q:.3g}", ha="center", va="top", fontsize=6.2)
        ax.text(label_x, y, compact_feature_label(feature, 38), ha="right", va="center", fontsize=8)

    y_total = 0.7
    ax.hlines(y_total, 0, total_span, color="#3A3A3A", linewidth=1.4)
    step = _nomogram_axis_step(total_span)
    tick = 0.0
    while tick <= total_span + 1e-6:
        ax.vlines(tick, y_total - 0.12, y_total + 0.12, color="#3A3A3A", linewidth=1.0)
        ax.text(tick, y_total + 0.32, str(int(round(tick))), ha="center", va="bottom", fontsize=7)
        tick += step
    ax.text(label_x, y_total, "Total Points", ha="right", va="center", fontsize=9, fontweight="bold")

    y_risk = -0.7
    risk_color = colors[4 % len(colors)]
    ax.hlines(y_risk, 0, total_span, color=risk_color, linewidth=1.4)
    risk_span = float(mapped_risks[-1] - mapped_risks[0])
    risk_decimals = max(1, min(6, int(max(0.0, -math.floor(math.log10(risk_span)))) + 2))
    for risk_tick in risk_ticks:
        mapped = float(np.interp(risk_tick, mapped_risks, mapped_points))
        if 0.0 <= mapped <= total_span:
            ax.vlines(mapped, y_risk - 0.12, y_risk + 0.12, color=risk_color, linewidth=1.0)
            label = ("%.*f" % (risk_decimals, risk_tick)).rstrip("0").rstrip(".")
            ax.text(mapped, y_risk - 0.3, label, ha="center", va="top", fontsize=7)
    ax.text(label_x, y_risk, risk_label, ha="right", va="center", fontsize=9, fontweight="bold")

    ax.set_title(title, fontsize=11)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fig.savefig(output_path, bbox_inches="tight")
    finally:
        plt.close(fig)
    return True


def plot_nomogram(
    coefficients_df: pd.DataFrame,
    scaled_values: pd.DataFrame,
    raw_values: pd.DataFrame,
    linear_intercept: float,
    output_path: Path,
    colors: Sequence[str],
    title: str = "Nomogram",
    risk_label: str = "Predicted risk",
    risk_transform: str = "logistic",
    baseline_survival: Optional[float] = None,
    max_features: int = 32,
) -> bool:
    """Atomically publish an honest nomogram, or leave no nomogram at all.

    Rendering happens beside the destination and is atomically replaced only
    after a non-empty figure exists.  Clearing the destination before any input
    conversion also prevents a stale figure from being collected as provenance
    when coefficient conversion, plotting, or saving fails.
    """

    output_path = Path(output_path)
    temporary_path = output_path.with_name(
        ".%s.%s%s"
        % (output_path.stem, uuid.uuid4().hex, output_path.suffix or ".png")
    )
    published = False
    _remove_nomogram_output(output_path)
    try:
        rendered = _render_nomogram(
            coefficients_df=coefficients_df,
            scaled_values=scaled_values,
            raw_values=raw_values,
            linear_intercept=linear_intercept,
            output_path=temporary_path,
            colors=colors,
            title=title,
            risk_label=risk_label,
            risk_transform=risk_transform,
            baseline_survival=baseline_survival,
            max_features=max_features,
        )
        if (
            not rendered
            or not temporary_path.is_file()
            or temporary_path.stat().st_size <= 0
        ):
            return False
        temporary_path.replace(output_path)
        published = True
        return True
    except Exception:  # noqa: BLE001 - supporting visual must fail closed
        return False
    finally:
        _remove_nomogram_output(temporary_path)
        if not published:
            _remove_nomogram_output(output_path)


def compute_linear_shap(
    scaled_values: pd.DataFrame,
    coefficients: Dict[str, float],
    background_values: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Exact interventional SHAP values for a linear margin (Cox linear predictor
    or logistic logit): phi_ij = coef_j * (x_ij - mean_j). For a linear model this
    equals ``shap.LinearExplainer`` with the default interventional perturbation,
    so it is a faithful SHAP decomposition, and it works for Cox where the shap
    library has no native explainer."""
    features = [str(feature) for feature in coefficients if str(feature) in scaled_values.columns]
    if not features:
        return pd.DataFrame(index=scaled_values.index)
    frame = scaled_values[features].apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(float)
    background = background_values if isinstance(background_values, pd.DataFrame) else frame
    if any(feature not in background.columns for feature in features) or background.empty:
        return pd.DataFrame(index=scaled_values.index)
    background = background[features].apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(float)
    means = background.mean()
    contributions = {feature: float(coefficients[feature]) * (frame[feature] - float(means[feature])) for feature in features}
    return pd.DataFrame(contributions, index=scaled_values.index)


def plot_shap_summary(
    shap_df: pd.DataFrame,
    scaled_values: pd.DataFrame,
    output_path: Path,
    colors: Sequence[str],
    title: str = "SHAP summary",
    max_features: int = 14,
) -> bool:
    """Beeswarm SHAP summary: one row per feature (ranked by mean |SHAP|), each
    point a patient positioned by SHAP value and colored by that patient's feature
    value (low → high)."""
    import numpy as np

    if shap_df is None or shap_df.empty or shap_df.shape[1] == 0:
        return False
    importance = shap_df.abs().mean().sort_values(ascending=True)
    features = [str(feature) for feature in importance.index][-max_features:]
    if not features:
        return False

    plt = import_plotting()
    try:
        cmap = plt.cm.get_cmap("coolwarm")
    except Exception:  # noqa: BLE001
        cmap = plt.get_cmap("coolwarm")
    fig, ax = plt.subplots(figsize=(8.6, max(3.4, 0.44 * len(features) + 1.3)), dpi=180)
    rng = np.random.RandomState(RANDOM_STATE)
    for row, feature in enumerate(features):
        shap_column = shap_df[feature].astype(float).values
        raw_values = pd.to_numeric(scaled_values[feature], errors="coerce").astype(float).values if feature in scaled_values.columns else np.zeros(len(shap_column))
        low, high = float(np.nanpercentile(raw_values, 5)), float(np.nanpercentile(raw_values, 95))
        spread = (high - low) or 1.0
        normalized = np.clip((raw_values - low) / spread, 0.0, 1.0)
        jitter = (rng.rand(len(shap_column)) - 0.5) * 0.62
        ax.scatter(shap_column, np.full(len(shap_column), row) + jitter, c=normalized, cmap=cmap, s=11, alpha=0.72, linewidths=0)
    ax.axvline(0.0, color="#8C8C86", linewidth=1.0)
    ax.set_yticks(range(len(features)))
    ax.set_yticklabels([compact_feature_label(feature, 42) for feature in features], fontsize=8)
    ax.set_xlabel("SHAP value (impact on model output)")
    ax.set_title(title)
    ax.grid(axis="x", color="#EBE7DE", linewidth=0.8)
    scalar = plt.cm.ScalarMappable(cmap=cmap)
    scalar.set_array([])
    bar = fig.colorbar(scalar, ax=ax, fraction=0.024, pad=0.02)
    bar.set_ticks([0.0, 1.0])
    bar.set_ticklabels(["Low", "High"])
    bar.set_label("Feature value", fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_shap_waterfall(
    shap_values: pd.Series,
    base_value: float,
    output_path: Path,
    colors: Sequence[str],
    title: str,
    selection_rule: str,
    max_features: int = 12,
    output_label: str = "Logit model output",
    prediction_label: str = "Final probability",
    prediction_transform: str = "logistic",
) -> bool:
    """Plot an exact additive linear-output waterfall for one anonymous case."""

    import numpy as np

    values = pd.to_numeric(shap_values, errors="coerce").dropna().astype(float)
    if values.empty or not math.isfinite(float(base_value)):
        return False
    ordered = values.reindex(values.abs().sort_values(ascending=False).index)
    visible = ordered.head(max_features).copy()
    if len(ordered) > len(visible):
        visible.loc["Other features"] = float(ordered.iloc[len(visible):].sum())
    # Draw contributions from the background logit to the anonymous case logit.
    starts = []
    current = float(base_value)
    for contribution in visible.values:
        starts.append(current)
        current += float(contribution)
    final_value = float(base_value + values.sum())
    if str(prediction_transform) == "exponential":
        prediction = float(math.exp(max(-50.0, min(50.0, final_value))))
    else:
        prediction = float(
            1.0 / (1.0 + math.exp(-max(-700.0, min(700.0, final_value))))
        )

    plt = import_plotting()
    fig, ax = plt.subplots(
        figsize=(8.8, max(4.4, 0.43 * len(visible) + 2.0)),
        dpi=180,
    )
    positions = np.arange(len(visible))
    positive_color = colors[4 % len(colors)]
    negative_color = colors[0]
    for position, (feature, contribution, start) in enumerate(
        zip(visible.index, visible.values, starts)
    ):
        ax.barh(
            position,
            float(contribution),
            left=float(start),
            color=positive_color if float(contribution) >= 0 else negative_color,
            alpha=0.88,
        )
        ax.text(
            float(start) + float(contribution),
            position,
            "%+.3f" % float(contribution),
            ha="left" if float(contribution) >= 0 else "right",
            va="center",
            fontsize=7,
        )
    ax.axvline(float(base_value), color="#8C8C86", linestyle="--", linewidth=1.0, label="development background")
    ax.axvline(final_value, color="#252522", linewidth=1.2, label="anonymous case")
    ax.set_yticks(positions)
    ax.set_yticklabels(
        [compact_feature_label(feature, 42) for feature in visible.index],
        fontsize=8,
    )
    ax.invert_yaxis()
    ax.set_xlabel(str(output_label))
    ax.set_title("%s\n%s %.3f" % (title, str(prediction_label), prediction))
    ax.grid(axis="x", color="#EBE7DE", linewidth=0.8)
    ax.legend(frameon=False, fontsize=8)
    fig.text(
        0.01,
        0.01,
        "Selection: %s; patient identifier not exported." % selection_rule,
        fontsize=7,
        color="#66645F",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_shap_force(
    shap_values: pd.Series,
    base_value: float,
    output_path: Path,
    colors: Sequence[str],
    title: str,
    selection_rule: str,
    max_features: int = 10,
    output_label: str = "Linear-model log-odds",
    prediction_label: str = "p",
    prediction_transform: str = "logistic",
) -> bool:
    """Plot an exact static SHAP force bridge on a linear model output."""

    import numpy as np

    values = pd.to_numeric(shap_values, errors="coerce").dropna().astype(float)
    if values.empty or not math.isfinite(float(base_value)):
        return False
    ordered = values.reindex(values.abs().sort_values(ascending=False).index)
    visible = ordered.head(max_features).copy()
    if len(ordered) > len(visible):
        visible.loc["Other features"] = float(ordered.iloc[len(visible):].sum())
    final_value = float(base_value + values.sum())
    if str(prediction_transform) == "exponential":
        prediction = float(math.exp(max(-50.0, min(50.0, final_value))))
    else:
        prediction = float(
            1.0 / (1.0 + math.exp(-max(-700.0, min(700.0, final_value))))
        )
    points = [float(base_value)]
    for contribution in visible.values:
        points.append(points[-1] + float(contribution))
    all_points = points + [final_value]
    spread = max(0.5, float(max(all_points) - min(all_points)))

    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(11.0, 4.3), dpi=180)
    positive_color = colors[4 % len(colors)]
    negative_color = colors[0]
    for index, (feature, contribution) in enumerate(visible.items()):
        start = points[index]
        end = points[index + 1]
        level = 0.18 if index % 2 == 0 else -0.18
        ax.annotate(
            "",
            xy=(end, 0.0),
            xytext=(start, 0.0),
            arrowprops={
                "arrowstyle": "-|>",
                "color": positive_color if contribution >= 0 else negative_color,
                "linewidth": 5.0,
                "shrinkA": 0,
                "shrinkB": 0,
                "alpha": 0.86,
            },
        )
        ax.text(
            (start + end) / 2.0,
            level,
            "%s\n%+.3f" % (compact_feature_label(feature, 24), contribution),
            ha="center",
            va="center",
            fontsize=7,
            color=positive_color if contribution >= 0 else negative_color,
        )
    ax.axvline(float(base_value), color="#8C8C86", linestyle="--", linewidth=1.2)
    ax.axvline(final_value, color="#252522", linewidth=1.4)
    ax.text(float(base_value), 0.42, "baseline\n%.3f" % float(base_value), ha="center", va="bottom", fontsize=8)
    ax.text(
        final_value,
        0.42,
        "anonymous output\n%.3f (%s=%.3f)"
        % (final_value, str(prediction_label), prediction),
        ha="center",
        va="bottom",
        fontsize=8,
    )
    ax.set_xlim(min(all_points) - 0.12 * spread, max(all_points) + 0.12 * spread)
    ax.set_ylim(-0.55, 0.75)
    ax.set_yticks([])
    ax.set_xlabel(
        "%s; arrows are exact additive SHAP contributions" % str(output_label)
    )
    ax.set_title(title)
    ax.grid(axis="x", color="#EBE7DE", linewidth=0.8)
    for side in ("left", "right", "top"):
        ax.spines[side].set_visible(False)
    fig.text(
        0.01,
        0.01,
        "Selection: %s; patient identifier not exported." % selection_rule,
        fontsize=7,
        color="#66645F",
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def _compute_midrank(values):
    import numpy as np

    order = np.argsort(values)
    sorted_values = values[order]
    n = len(values)
    midrank = np.zeros(n, dtype=float)
    i = 0
    while i < n:
        j = i
        while j < n and sorted_values[j] == sorted_values[i]:
            j += 1
        midrank[i:j] = 0.5 * (i + j - 1) + 1
        i = j
    result = np.empty(n, dtype=float)
    result[order] = midrank
    return result


def delong_roc_test(y_true, prob_a, prob_b) -> Tuple[float, float, float]:
    """Return (AUC_a, AUC_b, p_value) for two correlated ROC curves via the fast
    DeLong method (Sun & Xu 2014). p tests H0: AUC_a == AUC_b on the same cohort."""
    import numpy as np
    from scipy import stats

    y = np.asarray(y_true, dtype=int)
    positive_count = int(y.sum())
    negative_count = int(len(y) - positive_count)
    if positive_count < 1 or negative_count < 1:
        return float("nan"), float("nan"), float("nan")
    order = (-y).argsort(kind="mergesort")
    predictions = np.vstack((np.asarray(prob_a, dtype=float), np.asarray(prob_b, dtype=float)))[:, order]
    m, n = positive_count, negative_count
    positive = predictions[:, :m]
    negative = predictions[:, m:]
    tx = np.vstack([_compute_midrank(positive[r]) for r in range(2)])
    ty = np.vstack([_compute_midrank(negative[r]) for r in range(2)])
    tz = np.vstack([_compute_midrank(predictions[r]) for r in range(2)])
    aucs = tz[:, :m].sum(axis=1) / m / n - (m + 1.0) / 2.0 / n
    v01 = (tz[:, :m] - tx) / n
    v10 = 1.0 - (tz[:, m:] - ty) / m
    covariance = np.cov(v01) / m + np.cov(v10) / n
    contrast = np.array([[1.0, -1.0]])
    variance = float(contrast.dot(covariance).dot(contrast.T)[0, 0])
    if variance <= 0 or not math.isfinite(variance):
        return float(aucs[0]), float(aucs[1]), float("nan")
    z = (aucs[0] - aucs[1]) / math.sqrt(variance)
    p_value = float(2.0 * (1.0 - stats.norm.cdf(abs(z))))
    return float(aucs[0]), float(aucs[1]), p_value


def calibration_groups(y_true, probability, cohort: str) -> pd.DataFrame:
    """Build adaptive quantile calibration groups without changing predictions."""

    import numpy as np

    labels = np.asarray(y_true, dtype=int).reshape(-1)
    probabilities = np.asarray(probability, dtype=float).reshape(-1)
    if (
        len(labels) != len(probabilities)
        or len(labels) < 4
        or len(set(labels.tolist())) != 2
        or not np.isfinite(probabilities).all()
    ):
        return pd.DataFrame()
    unique_probability_count = int(pd.Series(probabilities).nunique(dropna=True))
    desired_groups = min(10, max(3, int(len(labels) // 5)), unique_probability_count)
    if desired_groups < 2:
        return pd.DataFrame()
    frame = pd.DataFrame({"observed": labels, "probability": probabilities})
    try:
        frame["bin"] = pd.qcut(
            frame["probability"],
            q=desired_groups,
            labels=False,
            duplicates="drop",
        )
    except (ValueError, TypeError):
        return pd.DataFrame()
    frame = frame.dropna(subset=["bin"])
    if frame.empty:
        return pd.DataFrame()
    frame["bin"] = frame["bin"].astype(int) + 1
    grouped = (
        frame.groupby("bin", as_index=False)
        .agg(
            samples=("observed", "size"),
            observedEvents=("observed", "sum"),
            expectedEvents=("probability", "sum"),
            meanPredictedProbability=("probability", "mean"),
            observedFrequency=("observed", "mean"),
        )
        .sort_values("bin")
        .reset_index(drop=True)
    )
    grouped.insert(0, "cohort", str(cohort))
    return grouped


def hosmer_lemeshow_test(grouped: pd.DataFrame) -> Dict[str, object]:
    """Return a compatibility HL statistic, or an explicit non-estimable state.

    Calibration plots and the Brier score remain the primary evidence.  HL is
    included because many clinical manuscripts request it, but small or
    degenerate grouped data are never coerced into a p-value.
    """

    from scipy import stats

    result: Dict[str, object] = {
        "status": "not_estimable",
        "statistic": None,
        "pValue": None,
        "degreesOfFreedom": None,
        "groups": int(len(grouped)) if isinstance(grouped, pd.DataFrame) else 0,
        "reason": "insufficient_or_degenerate_calibration_groups",
        "role": "compatibility_only_not_primary_calibration_evidence",
        "minimumExpectedCell": None,
        "fractionExpectedCellsBelowFive": None,
    }
    if not isinstance(grouped, pd.DataFrame) or len(grouped) < 3:
        return result
    statistic = 0.0
    expected_cells = []
    for _, row in grouped.iterrows():
        samples = float(row["samples"])
        observed_events = float(row["observedEvents"])
        expected_events = float(row["expectedEvents"])
        expected_nonevents = samples - expected_events
        observed_nonevents = samples - observed_events
        if samples <= 0.0 or expected_events <= 1e-9 or expected_nonevents <= 1e-9:
            return result
        expected_cells.extend([expected_events, expected_nonevents])
        statistic += (observed_events - expected_events) ** 2 / expected_events
        statistic += (observed_nonevents - expected_nonevents) ** 2 / expected_nonevents
    minimum_expected = min(expected_cells) if expected_cells else 0.0
    below_five_fraction = (
        float(sum(value < 5.0 for value in expected_cells))
        / float(len(expected_cells))
        if expected_cells
        else 1.0
    )
    result["minimumExpectedCell"] = float(minimum_expected)
    result["fractionExpectedCellsBelowFive"] = float(below_five_fraction)
    # Apply the conventional Pearson chi-square adequacy screen: no expected
    # cell may be below 1 and at most 20% may be below 5.  HL is already a
    # compatibility-only statistic; emitting a small-sample p-value outside
    # these limits would be more misleading than reporting it as unavailable.
    if minimum_expected < 1.0:
        result["reason"] = "expected_cell_below_one"
        return result
    if below_five_fraction > 0.20:
        result["reason"] = "more_than_twenty_percent_expected_cells_below_five"
        return result
    degrees_of_freedom = int(len(grouped) - 2)
    if degrees_of_freedom < 1 or not math.isfinite(statistic):
        return result
    p_value = float(stats.chi2.sf(statistic, degrees_of_freedom))
    if not math.isfinite(p_value):
        return result
    result.update(
        {
            "status": "estimated",
            "statistic": float(statistic),
            "pValue": p_value,
            "degreesOfFreedom": degrees_of_freedom,
            "reason": "",
        }
    )
    return result


def model_figure_modality(manifest: Dict[str, object]) -> Tuple[str, str]:
    """Return the user-facing non-clinical signature label for model figures."""

    experiment_id = str(
        manifest.get("experimentId", "clinical_radiomics")
        or "clinical_radiomics"
    )
    labels = {
        "clinical_radiomics": ("Radiomics", "radiomics"),
        "clinical_radiomics_dl": (
            "Radiomics + Deep Learning",
            "radiomics_deep_learning",
        ),
        "clinical_he": ("HE pathology", "he_pathology"),
        "clinical_habitat": ("Habitat", "habitat"),
        "clinical_report": ("Structured report", "structured_report"),
        "clinical_twin": ("Digital twin", "digital_twin"),
        "digital_twin": ("Digital twin", "digital_twin"),
    }
    return labels.get(experiment_id, ("Imaging signature", "imaging_signature"))


def _source_feature_groups(
    columns: Sequence[str],
    modality_label: str = "Radiomics",
    experiment_id: str = "",
) -> Dict[str, List[str]]:
    names = [str(column) for column in columns]
    clinical = [column for column in names if column.startswith("clinic__")]
    deep = [column for column in names if column.startswith("deep__")]
    groups: Dict[str, List[str]] = {}

    if str(experiment_id or "").strip().casefold() == "clinical_he":
        # The tabular + HE route owns a slide branch, not a radiomics
        # branch.  Older fused tables may contain unprefixed HE features, so the
        # experiment contract is the authoritative discriminator while current
        # ``he__`` columns remain the normal representation.
        pathology = [column for column in names if not column.startswith("clinic__")]
        if clinical:
            groups["Clinical"] = clinical
        if pathology:
            groups["Pathology"] = pathology
        if clinical and pathology:
            groups["Fusion"] = list(clinical) + list(pathology)
        return groups

    # The historical two-branch routes may expose unprefixed imaging features,
    # so preserve their Clinical/Radiomics/Combined contract exactly.  A true
    # Deep Learning route is identifiable by ``deep__`` columns; in that case
    # deep embeddings must never be relabelled as Radiomics.
    if not deep:
        imaging = [column for column in names if not column.startswith("clinic__")]
        if clinical:
            groups["Clinical"] = clinical
        if imaging:
            groups[str(modality_label or "Imaging signature")] = imaging
        if clinical and imaging:
            groups["Combined"] = list(clinical) + list(imaging)
        return groups

    radiomics = [column for column in names if column.startswith("rad__")]
    radiomics.extend(
        column
        for column in names
        if not column.startswith(("clinic__", "rad__", "deep__"))
    )
    if clinical:
        groups["Clinical"] = clinical
    if radiomics:
        groups["Radiomics"] = radiomics
    if deep:
        groups["Deep"] = deep
    source_blocks = [block for block in (clinical, radiomics, deep) if block]
    if len(source_blocks) >= 2:
        groups["Fusion"] = [column for block in source_blocks for column in block]
    return groups


def _compare_models_classification_oof(
    X: pd.DataFrame,
    y,
    analysis_dir: Path,
    colors: Sequence[str],
    random_state: int = RANDOM_STATE,
    modality_label: str = "Radiomics",
    folds: int = 5,
    bootstrap_iterations: int = 500,
    sample_ids: Optional[Sequence[object]] = None,
    positive_class: str = "",
    positive_class_source: str = "",
    negative_class: str = "",
    experiment_id: str = "",
) -> Dict[str, object]:
    """Build shared-fold OOF evidence for contract-level direct callers.

    Product runs provide immutable development/validation indices and therefore
    use the locked-holdout branch below.  The public evidence contract also
    supports direct analysis calls without such a split; those calls must use
    one shared fold assignment for every source model so predictions, paired
    bootstrap estimates, and DeLong comparisons remain aligned by patient.
    """

    import numpy as np
    from sklearn.calibration import calibration_curve
    from sklearn.feature_selection import SelectKBest, VarianceThreshold, f_classif
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score, roc_curve
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    groups = _source_feature_groups(
        X.columns,
        modality_label=modality_label,
        experiment_id=experiment_id,
    )
    if ("Fusion" not in groups and "Combined" not in groups) or len(groups) < 3:
        return {}
    y = np.asarray(y, dtype=int)
    if len(set(y.tolist())) != 2:
        return {}
    minimum_class = int(pd.Series(y).value_counts().min())
    if minimum_class < 2:
        return {}
    fold_count = max(2, min(int(folds), minimum_class))
    validation_mode = "out_of_fold_%dfold" % fold_count
    splitter = StratifiedKFold(
        n_splits=fold_count,
        shuffle=True,
        random_state=random_state,
    )
    shared_splits = list(splitter.split(X, y))
    fold_labels = np.full(len(X), "", dtype=object)
    for fold_index, (_, test_index) in enumerate(shared_splits, 1):
        fold_labels[test_index] = "fold_%d" % fold_index

    if sample_ids is None:
        patient_ids = [str(value) for value in X.index]
    else:
        patient_ids = [str(value) for value in sample_ids]
        if len(patient_ids) != len(X):
            raise PipelineInputError("模型比较的患者 ID 数量与特征矩阵不一致。")

    def oof_probability(columns: Sequence[str]):
        subset = X[list(columns)]
        k = min(30, max(2, int(len(subset) * 0.5)), subset.shape[1])
        pipeline = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("variance", VarianceThreshold()),
                ("select", SelectKBest(score_func=f_classif, k=k)),
                ("scale", StandardScaler()),
                (
                    "model",
                    LogisticRegression(
                        penalty="l1",
                        solver="liblinear",
                        C=0.3,
                        class_weight="balanced",
                        max_iter=4000,
                        random_state=random_state,
                    ),
                ),
            ]
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            proba = cross_val_predict(
                pipeline,
                subset,
                y,
                cv=shared_splits,
                method="predict_proba",
                n_jobs=1,
            )
        return np.asarray(proba[:, 1], dtype=float)

    probabilities = {
        name: oof_probability(columns) for name, columns in groups.items()
    }
    aucs = {
        name: float(roc_auc_score(y, probability))
        for name, probability in probabilities.items()
    }
    combined_name = "Fusion" if "Fusion" in groups else "Combined"

    target_classes = [
        positive_class if int(value) == 1 else negative_class for value in y
    ]
    prediction_frames = []
    for name, probability in probabilities.items():
        prediction_frames.append(
            pd.DataFrame(
                {
                    ID_COLUMN: patient_ids,
                    "rowIndex": [str(value) for value in X.index],
                    "task": ["classification"] * len(X),
                    "model": [name] * len(X),
                    "split": ["oof"] * len(X),
                    "fold": fold_labels,
                    "target": target_classes,
                    "targetBinary": y,
                    "score": probability,
                    "predictedClass": [
                        positive_class if float(value) >= 0.5 else negative_class
                        for value in probability
                    ],
                    "scoreRole": ["positive_probability"] * len(X),
                    "positiveClass": [positive_class] * len(X),
                    "positiveClassSource": [positive_class_source] * len(X),
                    "decisionThreshold": [0.5] * len(X),
                    "thresholdSource": [
                        "predefined_0.5_for_model_comparison"
                    ]
                    * len(X),
                    "evaluationCohort": ["oof"] * len(X),
                    "validation": ["%d-fold OOF" % fold_count] * len(X),
                    "validationMode": [validation_mode] * len(X),
                    "predictionSource": ["out_of_fold_only"] * len(X),
                }
            )
        )
    prediction_table = pd.concat(prediction_frames, ignore_index=True)
    prediction_path = analysis_dir / "model_comparison_predictions.csv"
    prediction_table.to_csv(
        prediction_path,
        index=False,
        encoding="utf-8-sig",
    )

    rng = np.random.RandomState(random_state)
    bootstrap_rows = []
    for bootstrap_index in range(1, max(1, int(bootstrap_iterations)) + 1):
        sample = rng.randint(0, len(y), len(y))
        retry_count = 0
        while len(set(y[sample].tolist())) < 2 and retry_count < 100:
            sample = rng.randint(0, len(y), len(y))
            retry_count += 1
        if len(set(y[sample].tolist())) < 2:
            continue
        for name, probability in probabilities.items():
            bootstrap_rows.append(
                {
                    "iteration": bootstrap_index,
                    "task": "classification",
                    "model": name,
                    "metric": "auc",
                    "value": float(
                        roc_auc_score(y[sample], probability[sample])
                    ),
                    "sampleSize": int(len(sample)),
                    "seed": int(random_state),
                    "resampledUniquePatients": int(len(np.unique(sample))),
                    "resampleRetries": int(retry_count),
                    "positiveClass": positive_class,
                    "positiveClassSource": positive_class_source,
                    "evaluationCohort": "oof",
                    "validation": "%d-fold OOF" % fold_count,
                    "validationMode": validation_mode,
                    "predictionSource": (
                        "bootstrap_of_out_of_fold_predictions"
                    ),
                }
            )
    bootstrap_path = analysis_dir / "model_comparison_bootstrap.csv"
    pd.DataFrame(bootstrap_rows).to_csv(
        bootstrap_path,
        index=False,
        encoding="utf-8-sig",
    )

    rows = [
        {
            "model": name,
            "features": len(groups[name]),
            "auc": aucs[name],
            "validation": "%d-fold OOF" % fold_count,
            "validationMode": validation_mode,
            "positiveClass": positive_class,
            "positiveClassSource": positive_class_source,
        }
        for name in groups
    ]
    comparison_rows = []
    for reference in [name for name in groups if name != combined_name]:
        _, _, p_value = delong_roc_test(
            y,
            probabilities[combined_name],
            probabilities[reference],
        )
        comparison_rows.append(
            {
                "comparison": "%s vs %s" % (combined_name, reference),
                "aucCombined": aucs[combined_name],
                "aucReference": aucs[reference],
                "deltaAUC": aucs[combined_name] - aucs[reference],
                "delongP": (
                    p_value if math.isfinite(float(p_value)) else None
                ),
                "delongStatus": (
                    "estimated"
                    if math.isfinite(float(p_value))
                    else "not_estimable_degenerate_predictions"
                ),
                "positiveClass": positive_class,
                "positiveClassSource": positive_class_source,
                "evaluationCohort": "oof",
                "validationMode": validation_mode,
                "predictionSource": "out_of_fold_only",
            }
        )
    table_path = analysis_dir / "model_comparison.csv"
    pd.DataFrame(rows).to_csv(table_path, index=False, encoding="utf-8-sig")
    delong_path = analysis_dir / "model_comparison_delong.csv"
    pd.DataFrame(comparison_rows).to_csv(
        delong_path,
        index=False,
        encoding="utf-8-sig",
    )

    palette = {
        "Clinical": colors[1 % len(colors)],
        "Radiomics": colors[3 % len(colors)],
        "Pathology": colors[3 % len(colors)],
        "Deep": colors[2 % len(colors)],
        "Fusion": colors[0],
        "Combined": colors[0],
    }
    for position, name in enumerate(groups):
        palette.setdefault(name, colors[position % len(colors)])

    calibration_rows: List[Dict[str, object]] = []
    plt = import_plotting()
    calibration_figure, calibration_axis = plt.subplots(
        figsize=(6.6, 5.2), dpi=180
    )
    calibration_axis.plot(
        [0, 1],
        [0, 1],
        color="#B8B6AF",
        linestyle="--",
        linewidth=1.2,
        label="Perfect calibration",
    )
    calibration_bins = min(8, max(3, len(y) // 8))
    for name, probability in probabilities.items():
        observed, predicted = calibration_curve(
            y,
            probability,
            n_bins=calibration_bins,
            strategy="quantile",
        )
        for bin_index, (predicted_value, observed_value) in enumerate(
            zip(predicted, observed),
            1,
        ):
            calibration_rows.append(
                {
                    "model": name,
                    "bin": int(bin_index),
                    "meanPredictedProbability": float(predicted_value),
                    "observedFrequency": float(observed_value),
                    "positiveClass": positive_class,
                    "positiveClassSource": positive_class_source,
                    "evaluationCohort": "oof",
                    "validationMode": validation_mode,
                    "predictionSource": "out_of_fold_only",
                    "samples": int(len(y)),
                }
            )
        calibration_axis.plot(
            predicted,
            observed,
            marker="o",
            color=palette[name],
            linewidth=2.0,
            label=name,
        )
    calibration_axis.set_xlabel("Predicted probability")
    calibration_axis.set_ylabel("Observed frequency")
    calibration_axis.set_title(
        "OOF model calibration: "
        + " vs ".join(name.lower() for name in groups)
    )
    calibration_axis.grid(color="#E9E4DA", linewidth=0.8)
    calibration_axis.legend(frameon=False)
    calibration_figure.tight_layout()
    calibration_path = analysis_dir / "model_comparison_calibration.png"
    calibration_figure.savefig(calibration_path, bbox_inches="tight")
    plt.close(calibration_figure)
    calibration_table_path = calibration_path.with_suffix(".csv")
    pd.DataFrame(calibration_rows).to_csv(
        calibration_table_path,
        index=False,
        encoding="utf-8-sig",
    )

    dca_rows: List[Dict[str, object]] = []
    dca_curves: Dict[str, Tuple[Sequence[float], Sequence[float]]] = {}
    treat_all_values: Sequence[float] = []
    thresholds: Sequence[float] = []
    for name, probability in probabilities.items():
        model_thresholds, model_values, model_treat_all = decision_curve_points(
            y,
            probability,
        )
        thresholds = model_thresholds
        treat_all_values = model_treat_all
        dca_curves[name] = (model_thresholds, model_values)
        for threshold, net_benefit, treat_all in zip(
            model_thresholds,
            model_values,
            model_treat_all,
        ):
            dca_rows.append(
                {
                    "model": name,
                    "threshold": float(threshold),
                    "modelNetBenefit": float(net_benefit),
                    "treatAllNetBenefit": float(treat_all),
                    "treatNoneNetBenefit": 0.0,
                    "positiveClass": positive_class,
                    "positiveClassSource": positive_class_source,
                    "evaluationCohort": "oof",
                    "validationMode": validation_mode,
                    "predictionSource": "out_of_fold_only",
                    "samples": int(len(y)),
                }
            )
    all_model_values = [
        float(value)
        for _, model_values in dca_curves.values()
        for value in model_values
    ]
    dca_display = _decision_curve_display_geometry(
        all_model_values,
        treat_all_values,
    )
    dca_figure, dca_axis = plt.subplots(figsize=(6.8, 5.0), dpi=180)
    for name, (model_thresholds, model_values) in dca_curves.items():
        dca_axis.plot(
            model_thresholds,
            model_values,
            color=palette[name],
            linewidth=2.1,
            label=name,
        )
    treat_all_label = "Treat all"
    clip_floor = dca_display["clipFloor"]
    if clip_floor is not None:
        treat_all_label = "Treat all (display clipped below %.2f)" % float(
            clip_floor
        )
    dca_axis.plot(
        thresholds,
        dca_display["treatAllValues"],
        color=colors[4 % len(colors)],
        linewidth=1.7,
        label=treat_all_label,
    )
    dca_axis.axhline(
        0.0,
        color="#737A79",
        linewidth=1.2,
        linestyle="--",
        label="Treat none",
    )
    dca_axis.set_xlabel("Threshold probability")
    dca_axis.set_ylabel("Net benefit")
    dca_axis.set_title(
        "OOF decision curves: "
        + " vs ".join(name.lower() for name in groups)
    )
    dca_axis.set_ylim(*dca_display["yLimits"])
    dca_axis.grid(color="#E9E4DA", linewidth=0.8)
    dca_axis.legend(frameon=False)
    if clip_floor is not None:
        dca_figure.text(
            0.5,
            0.012,
            "Treat-all values below %.2f are pinned to the display floor; exact values remain in CSV."
            % float(clip_floor),
            ha="center",
            va="bottom",
            fontsize=7.0,
            color="#555555",
        )
        dca_figure.tight_layout(rect=(0.0, 0.055, 1.0, 1.0))
    else:
        dca_figure.tight_layout()
    dca_path = analysis_dir / "model_comparison_dca.png"
    dca_figure.savefig(dca_path, bbox_inches="tight")
    plt.close(dca_figure)
    dca_table_path = dca_path.with_suffix(".csv")
    pd.DataFrame(dca_rows).to_csv(
        dca_table_path,
        index=False,
        encoding="utf-8-sig",
    )

    fig, ax = plt.subplots(figsize=(6.6, 5.2), dpi=180)
    for name in groups:
        false_positive, true_positive, _ = roc_curve(y, probabilities[name])
        ax.plot(
            false_positive,
            true_positive,
            color=palette.get(name, colors[3 % len(colors)]),
            linewidth=2.3,
            label="%s (AUC %.3f)" % (name, aucs[name]),
        )
    ax.plot(
        [0, 1],
        [0, 1],
        color="#B8B6AF",
        linestyle="--",
        linewidth=1.2,
    )
    annotation_lines = []
    for row in comparison_rows:
        p_value = row.get("delongP")
        p_text = "not estimable" if p_value is None else "%.3g" % float(p_value)
        annotation_lines.append(
            "%s: delta AUC=%+.3f, DeLong p=%s"
            % (row["comparison"], row["deltaAUC"], p_text)
        )
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_title(
        "Model comparison: " + " vs ".join(name.lower() for name in groups)
    )
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    # DeLong comparisons live as a caption UNDER the plot so they never sit on
    # top of the legend.
    caption = "DeLong 检验：  " + "；  ".join(annotation_lines)
    fig.tight_layout(rect=[0, 0.10, 1, 1])
    fig.text(
        0.5,
        0.02,
        caption,
        ha="center",
        va="bottom",
        fontsize=8,
        color="#333333",
        bbox=dict(boxstyle="round", facecolor="white", edgecolor="#DDD", alpha=0.9),
    )
    figure_path = analysis_dir / "model_comparison.png"
    fig.savefig(figure_path, bbox_inches="tight")
    plt.close(fig)
    return {
        "figurePath": str(figure_path),
        "tablePath": str(table_path),
        "delongPath": str(delong_path),
        "calibrationPath": str(calibration_path),
        "calibrationTablePath": str(calibration_table_path),
        "dcaPath": str(dca_path),
        "dcaTablePath": str(dca_table_path),
        "decisionCurvePath": str(dca_path),
        "decisionCurveTablePath": str(dca_table_path),
        "predictionPath": str(prediction_path),
        "bootstrapPath": str(bootstrap_path),
        "validationMode": validation_mode,
        "evaluationCohort": "oof",
        "predictionSource": "out_of_fold_only",
        "positiveClass": positive_class,
        "positiveClassSource": positive_class_source,
        "aucs": aucs,
        "delong": comparison_rows,
    }


def compare_models_classification(
    X: pd.DataFrame,
    y,
    analysis_dir: Path,
    colors: Sequence[str],
    development_indices=None,
    validation_indices=None,
    random_state: int = RANDOM_STATE,
    modality_label: str = "Radiomics",
    modality_slug: str = "radiomics",
    negative_class_label: str = "0",
    positive_class_label: str = "1",
    folds: int = 5,
    bootstrap_iterations: int = 500,
    sample_ids: Optional[Sequence[object]] = None,
    positive_class: str = "",
    positive_class_source: str = "",
    negative_class: str = "",
    experiment_id: str = "",
) -> Dict[str, object]:
    import numpy as np
    from sklearn.feature_selection import SelectKBest, VarianceThreshold, f_classif
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score, roc_curve
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    modality_label = str(modality_label or "Imaging signature")
    modality_slug = str(modality_slug or "imaging_signature")
    negative_class_label = str(negative_class or negative_class_label)
    positive_class_label = str(positive_class or positive_class_label)
    if development_indices is None or validation_indices is None:
        return _compare_models_classification_oof(
            X,
            y,
            analysis_dir,
            colors,
            random_state=random_state,
            modality_label=modality_label,
            folds=folds,
            bootstrap_iterations=bootstrap_iterations,
            sample_ids=sample_ids,
            positive_class=positive_class_label,
            positive_class_source=positive_class_source,
            negative_class=negative_class_label,
            experiment_id=experiment_id,
        )
    groups = _source_feature_groups(
        X.columns,
        modality_label=modality_label,
        experiment_id=experiment_id,
    )
    combined_name = "Fusion" if "Fusion" in groups else "Combined"
    if "Clinical" not in groups or combined_name not in groups or len(groups) < 3:
        return {}
    y = np.asarray(y, dtype=int)
    if len(set(y.tolist())) != 2:
        return {}
    development_indices = np.asarray(development_indices, dtype=int)
    validation_indices = np.asarray(validation_indices, dtype=int)
    if (
        development_indices.size < 4
        or validation_indices.size < 4
        or np.intersect1d(development_indices, validation_indices).size
        or len(set(y[development_indices].tolist())) != 2
        or len(set(y[validation_indices].tolist())) != 2
    ):
        return {}
    y_validation = y[validation_indices]
    if sample_ids is None:
        patient_ids = [str(value) for value in X.index]
    else:
        patient_ids = [str(value) for value in sample_ids]
        if len(patient_ids) != len(X):
            raise PipelineInputError("模型比较的患者 ID 数量与特征矩阵不一致。")
    validation_mode = "stratified_locked_holdout"
    model_order = list(groups)
    signature_candidates = [
        name for name in model_order if name not in {"Clinical", combined_name}
    ]
    signature_name = (
        modality_label
        if modality_label in groups
        else "Radiomics"
        if modality_slug == "radiomics" and "Radiomics" in groups
        else "Deep"
        if "Deep" in groups
        else signature_candidates[0]
    )

    def fit_development_model(columns: Sequence[str]):
        subset = X[list(columns)]
        development_imputed = SimpleImputer(strategy="median").fit_transform(
            subset.iloc[development_indices]
        )
        nonconstant_count = int(
            np.sum(np.nanvar(np.asarray(development_imputed, dtype=float), axis=0) > 0.0)
        )
        if nonconstant_count < 1:
            raise PipelineInputError("开发集没有可用于模型比较的非恒定特征。")
        k = min(
            30,
            max(2, int(len(development_indices) * 0.5)),
            subset.shape[1],
            nonconstant_count,
        )
        pipeline = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("variance", VarianceThreshold()),
                ("select", SelectKBest(score_func=f_classif, k=k)),
                ("scale", StandardScaler()),
                ("model", LogisticRegression(penalty="l1", solver="liblinear", C=0.3, class_weight="balanced", max_iter=4000, random_state=random_state)),
            ]
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pipeline.fit(subset.iloc[development_indices], y[development_indices])
            development_proba = pipeline.predict_proba(
                subset.iloc[development_indices]
            )[:, 1]
            validation_proba = pipeline.predict_proba(
                subset.iloc[validation_indices]
            )[:, 1]
        original_names = np.asarray([str(value) for value in columns], dtype=object)
        variance_names = original_names[
            np.asarray(pipeline.named_steps["variance"].get_support(), dtype=bool)
        ]
        selected_names = variance_names[
            np.asarray(pipeline.named_steps["select"].get_support(), dtype=bool)
        ]
        coefficients = np.asarray(
            pipeline.named_steps["model"].coef_,
            dtype=float,
        ).reshape(-1)
        return {
            "probabilities": {
                "development_apparent": np.asarray(development_proba, dtype=float),
                "locked_validation": np.asarray(validation_proba, dtype=float),
            },
            "decisionScores": {
                "development_apparent": np.asarray(
                    pipeline.decision_function(subset.iloc[development_indices]),
                    dtype=float,
                ).reshape(-1),
                "locked_validation": np.asarray(
                    pipeline.decision_function(subset.iloc[validation_indices]),
                    dtype=float,
                ).reshape(-1),
            },
            "pipeline": pipeline,
            "candidateFeatures": int(len(columns)),
            "selectedFeatures": int(len(selected_names)),
            "nonzeroFeatures": int(np.sum(np.abs(coefficients) > 1e-9)),
            "selectedFeatureNames": [str(value) for value in selected_names],
        }

    fitted_models = {
        name: fit_development_model(columns)
        for name, columns in groups.items()
    }
    probabilities = {
        name: dict(result["probabilities"])
        for name, result in fitted_models.items()
    }
    decision_scores = {
        name: dict(result["decisionScores"])
        for name, result in fitted_models.items()
    }
    cohort_labels = {
        "development_apparent": y[development_indices],
        "locked_validation": y_validation,
    }

    def stratified_bootstrap_auc(labels, probability, iterations: int = 500):
        labels = np.asarray(labels, dtype=int)
        probability = np.asarray(probability, dtype=float)
        positive = np.flatnonzero(labels == 1)
        negative = np.flatnonzero(labels == 0)
        if len(positive) < 2 or len(negative) < 2:
            return float("nan"), float("nan")
        rng = np.random.RandomState(random_state)
        estimates = []
        for _ in range(max(200, int(iterations))):
            sample = np.concatenate(
                [
                    rng.choice(positive, size=len(positive), replace=True),
                    rng.choice(negative, size=len(negative), replace=True),
                ]
            )
            estimates.append(
                float(roc_auc_score(labels[sample], probability[sample]))
            )
        return (
            float(np.percentile(estimates, 2.5)),
            float(np.percentile(estimates, 97.5)),
        )

    aucs = {
        cohort: {
            name: float(roc_auc_score(cohort_labels[cohort], probabilities[name][cohort]))
            for name in groups
        }
        for cohort in cohort_labels
    }
    auc_intervals = {
        cohort: {
            name: stratified_bootstrap_auc(
                cohort_labels[cohort],
                probabilities[name][cohort],
            )
            for name in groups
        }
        for cohort in cohort_labels
    }

    rows = []
    roc_rows = []
    for cohort in ("development_apparent", "locked_validation"):
        labels = cohort_labels[cohort]
        for name in model_order:
            probability = probabilities[name][cohort]
            lower, upper = auc_intervals[cohort][name]
            rows.append(
                {
                    "model": name,
                    "features": fitted_models[name]["nonzeroFeatures"],
                    "candidateFeatures": fitted_models[name]["candidateFeatures"],
                    "selectedFeatures": fitted_models[name]["selectedFeatures"],
                    "nonzeroFeatures": fitted_models[name]["nonzeroFeatures"],
                    "cohort": cohort,
                    "auc": aucs[cohort][name],
                    "aucCi95Lower": lower,
                    "aucCi95Upper": upper,
                    "ciMethod": (
                        "stratified_case_bootstrap_500_conditional_fixed_development_model"
                    ),
                    "evaluationSamples": int(len(labels)),
                    "developmentSamples": int(len(development_indices)),
                    "validationSamples": int(len(validation_indices)),
                    "preprocessingScope": "development_only",
                    "modelFitScope": "development_only",
                }
            )
            fpr, tpr, thresholds = roc_curve(labels, probability)
            roc_rows.extend(
                {
                    "model": name,
                    "cohort": cohort,
                    "falsePositiveRate": float(false_positive),
                    "truePositiveRate": float(true_positive),
                    "threshold": (
                        float(threshold)
                        if math.isfinite(float(threshold))
                        else None
                    ),
                    "auc": aucs[cohort][name],
                    "aucCi95Lower": lower,
                    "aucCi95Upper": upper,
                    "modelFitScope": "development_only",
                }
                for false_positive, true_positive, threshold in zip(
                    fpr, tpr, thresholds
                )
            )
    comparison_rows = []
    for reference in [name for name in model_order if name != combined_name]:
        _, _, p_value = delong_roc_test(
            y_validation,
            probabilities[combined_name]["locked_validation"],
            probabilities[reference]["locked_validation"],
        )
        comparison_rows.append(
            {
                "comparison": f"{combined_name} vs {reference}",
                "aucCombined": aucs["locked_validation"][combined_name],
                "aucReference": aucs["locked_validation"][reference],
                "deltaAUC": (
                    aucs["locked_validation"][combined_name]
                    - aucs["locked_validation"][reference]
                ),
                "delongP": p_value if math.isfinite(float(p_value)) else None,
                "delongStatus": "estimated" if math.isfinite(float(p_value)) else "not_estimable_degenerate_predictions",
                "validation": "locked_holdout",
                "inferenceScope": "conditional_on_development_fits",
            }
        )
    table = pd.DataFrame(rows)
    table_path = analysis_dir / "model_comparison.csv"
    table.to_csv(table_path, index=False, encoding="utf-8-sig")
    roc_table_path = analysis_dir / "model_comparison_roc.csv"
    pd.DataFrame(roc_rows).to_csv(
        roc_table_path,
        index=False,
        encoding="utf-8-sig",
    )
    delong_table = pd.DataFrame(comparison_rows)
    delong_path = analysis_dir / "model_comparison_delong.csv"
    delong_table.to_csv(delong_path, index=False, encoding="utf-8-sig")

    cohort_indices = {
        "development_apparent": development_indices,
        "locked_validation": validation_indices,
    }
    prediction_frames = []
    for cohort, indices in cohort_indices.items():
        labels = cohort_labels[cohort]
        for name in model_order:
            probability = probabilities[name][cohort]
            prediction_frames.append(
                pd.DataFrame(
                    {
                        ID_COLUMN: [patient_ids[int(index)] for index in indices],
                        "rowIndex": [str(X.index[int(index)]) for index in indices],
                        "task": ["classification"] * len(indices),
                        "model": [name] * len(indices),
                        "split": [cohort] * len(indices),
                        "fold": [
                            "development_fit"
                            if cohort == "development_apparent"
                            else "locked_holdout"
                        ]
                        * len(indices),
                        "target": [
                            positive_class_label if int(value) == 1 else negative_class_label
                            for value in labels
                        ],
                        "targetBinary": labels,
                        "score": probability,
                        "predictedClass": [
                            positive_class_label
                            if float(value) >= 0.5
                            else negative_class_label
                            for value in probability
                        ],
                        "scoreRole": ["positive_probability"] * len(indices),
                        "positiveClass": [positive_class_label] * len(indices),
                        "positiveClassSource": [positive_class_source] * len(indices),
                        "decisionThreshold": [0.5] * len(indices),
                        "thresholdSource": [
                            "predefined_0.5_for_model_comparison"
                        ]
                        * len(indices),
                        "evaluationCohort": [cohort] * len(indices),
                        "validation": [validation_mode] * len(indices),
                        "validationMode": [validation_mode] * len(indices),
                        "predictionSource": [
                            "fixed_development_model"
                            if cohort == "locked_validation"
                            else "development_apparent"
                        ]
                        * len(indices),
                    }
                )
            )
    prediction_path = analysis_dir / "model_comparison_predictions.csv"
    pd.concat(prediction_frames, ignore_index=True).to_csv(
        prediction_path,
        index=False,
        encoding="utf-8-sig",
    )

    bootstrap_rows = []
    bootstrap_rng = np.random.RandomState(random_state)
    for cohort in ("development_apparent", "locked_validation"):
        labels = np.asarray(cohort_labels[cohort], dtype=int)
        positive_indices = np.flatnonzero(labels == 1)
        negative_indices = np.flatnonzero(labels == 0)
        if not len(positive_indices) or not len(negative_indices):
            continue
        for bootstrap_index in range(1, max(1, int(bootstrap_iterations)) + 1):
            sample = np.concatenate(
                [
                    bootstrap_rng.choice(
                        positive_indices,
                        size=len(positive_indices),
                        replace=True,
                    ),
                    bootstrap_rng.choice(
                        negative_indices,
                        size=len(negative_indices),
                        replace=True,
                    ),
                ]
            )
            for name in model_order:
                bootstrap_rows.append(
                    {
                        "iteration": bootstrap_index,
                        "task": "classification",
                        "model": name,
                        "metric": "auc",
                        "value": float(
                            roc_auc_score(
                                labels[sample],
                                probabilities[name][cohort][sample],
                            )
                        ),
                        "sampleSize": int(len(sample)),
                        "seed": int(random_state),
                        "resampledUniquePatients": int(len(np.unique(sample))),
                        "positiveClass": positive_class_label,
                        "positiveClassSource": positive_class_source,
                        "evaluationCohort": cohort,
                        "validation": validation_mode,
                        "validationMode": validation_mode,
                        "predictionSource": "bootstrap_of_fixed_development_model_predictions",
                    }
                )
    bootstrap_path = analysis_dir / "model_comparison_bootstrap.csv"
    pd.DataFrame(bootstrap_rows).to_csv(
        bootstrap_path,
        index=False,
        encoding="utf-8-sig",
    )

    plt = import_plotting()
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.2), dpi=180, sharex=True, sharey=True)
    # Vivid, colorblind-safe (Okabe-Ito) hues so each model curve is easy to
    # tell apart even when several overlap near the top-left of the ROC.
    palette = {
        "Clinical": "#0072B2",   # blue
        "Radiomics": "#E69F00",  # orange
        "Pathology": "#D55E00",  # vermillion
        "Deep": "#009E73",       # green
        "Fusion": "#CC79A7",     # reddish purple
        "Combined": "#CC79A7",   # reddish purple
        str(modality_label): "#E69F00",  # orange (distinct from the blue Clinical curve)
    }
    for ax, cohort, title in zip(
        axes,
        ("development_apparent", "locked_validation"),
        ("Development (apparent)", "Locked internal validation"),
    ):
        labels = cohort_labels[cohort]
        for name in model_order:
            fpr, tpr, _ = roc_curve(labels, probabilities[name][cohort])
            lower, upper = auc_intervals[cohort][name]
            ax.plot(
                fpr,
                tpr,
                color=palette[name],
                linewidth=2.3,
                label=(
                    "%s (AUC %.3f, 95%% CI %.3f-%.3f)"
                    % (name, aucs[cohort][name], lower, upper)
                ),
            )
        ax.plot([0, 1], [0, 1], color="#B8B6AF", linestyle="--", linewidth=1.2)
        ax.set_xlabel("False positive rate")
        ax.set_ylabel("True positive rate")
        ax.set_title(title)
        ax.grid(color="#E9E4DA", linewidth=0.8)
        ax.legend(frameon=False, loc="lower right", fontsize=7)
    annotation_lines = []
    for row in comparison_rows:
        p_value = row.get("delongP")
        p_text = "not estimable" if p_value is None else "%.3g" % float(p_value)
        annotation_lines.append(
            "%s: ΔAUC=%+.3f, DeLong p=%s"
            % (row["comparison"], row["deltaAUC"], p_text)
        )
    # DeLong comparisons live as a caption UNDER the figure so they never sit on
    # top of the in-panel legends (which stay at lower-right of each ROC).
    annotation = "锁定内部验证 DeLong 检验：  " + "；  ".join(annotation_lines)
    fig.suptitle(
        "Model comparison: %s (all fits development-only)"
        % " vs ".join(model_order)
    )
    fig.tight_layout(rect=[0, 0.09, 1, 0.96])
    fig.text(
        0.5,
        0.02,
        annotation,
        ha="center",
        va="bottom",
        fontsize=8,
        color="#333333",
        bbox=dict(boxstyle="round", facecolor="white", edgecolor="#DDD", alpha=0.9),
    )
    figure_path = analysis_dir / "model_comparison.png"
    fig.savefig(figure_path, bbox_inches="tight")
    plt.close(fig)
    score_path = analysis_dir / (
        "radiomics_holdout_probability_distribution.png"
        if modality_slug == "radiomics"
        else "modality_holdout_probability_distribution.png"
    )
    radiomics_probability = np.asarray(
        probabilities[signature_name]["locked_validation"],
        dtype=float,
    )
    order = np.argsort(radiomics_probability)
    fig, ax = plt.subplots(figsize=(7.4, 4.2), dpi=180)
    bar_colors = np.where(
        y_validation[order] == 1,
        colors[4 % len(colors)],
        colors[1 % len(colors)],
    )
    ax.bar(
        np.arange(len(order)),
        radiomics_probability[order],
        color=bar_colors,
        width=0.9,
        linewidth=0,
    )
    ax.axhline(0.5, color="#3B3B38", linestyle="--", linewidth=1.0, label="reference 0.5")
    ax.set_xlabel(
        "Locked validation patients ranked by %s probability (identifiers hidden)"
        % signature_name
    )
    ax.set_ylabel("Validation %s probability" % signature_name)
    ax.set_title("Locked holdout %s probability distribution" % signature_name)
    ax.set_ylim(0.0, 1.0)
    ax.grid(axis="y", color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(score_path, bbox_inches="tight")
    plt.close(fig)

    radiomics_score_path = None
    radiomics_formula_path = None
    radiomics_formula_sha256 = ""
    if modality_slug == "radiomics" and "Radiomics" in groups:
        # This is the frozen development-model linear predictor, not the
        # post-sigmoid probability above.  Validation labels are used only to
        # group the anonymous distribution for visualization; they never
        # participate in fitting or threshold selection.
        validation_scores = np.asarray(
            decision_scores["Radiomics"]["locked_validation"],
            dtype=float,
        )
        score_groups = [
            validation_scores[y_validation == class_index]
            for class_index in (0, 1)
        ]
        if all(len(values) > 0 for values in score_groups):
            fig, ax = plt.subplots(figsize=(6.8, 4.6), dpi=180)
            boxes = ax.boxplot(
                score_groups,
                labels=[
                    "%s (negative; n=%d)"
                    % (negative_class_label, len(score_groups[0])),
                    "%s (positive; n=%d)"
                    % (positive_class_label, len(score_groups[1])),
                ],
                widths=0.52,
                patch_artist=True,
                showfliers=False,
            )
            for patch, color in zip(
                boxes["boxes"],
                (colors[1 % len(colors)], colors[4 % len(colors)]),
            ):
                patch.set_facecolor(color)
                patch.set_alpha(0.62)
            rng = np.random.RandomState(random_state)
            for class_position, (values, color) in enumerate(
                zip(
                    score_groups,
                    (colors[1 % len(colors)], colors[4 % len(colors)]),
                ),
                start=1,
            ):
                jitter = rng.uniform(-0.08, 0.08, size=len(values))
                ax.scatter(
                    class_position + jitter,
                    values,
                    s=18,
                    color=color,
                    edgecolors="white",
                    linewidths=0.35,
                    alpha=0.82,
                    zorder=3,
                )
            ax.axhline(0.0, color="#3B3B38", linestyle="--", linewidth=1.0)
            ax.set_ylabel("Frozen Radiomics decision score (log-odds)")
            ax.set_title("Locked holdout Rad-score distribution")
            ax.grid(axis="y", color="#E9E4DA", linewidth=0.8)
            fig.tight_layout()
            radiomics_score_path = analysis_dir / "radiomics_score_distribution.png"
            fig.savefig(radiomics_score_path, bbox_inches="tight")
            plt.close(fig)
        formula_pipeline = fitted_models["Radiomics"]["pipeline"]
        formula_features = list(
            fitted_models["Radiomics"]["selectedFeatureNames"]
        )
        original_names = [str(value) for value in groups["Radiomics"]]
        original_positions = {
            name: index for index, name in enumerate(original_names)
        }
        medians = np.asarray(
            formula_pipeline.named_steps["imputer"].statistics_,
            dtype=float,
        )
        means = np.asarray(
            formula_pipeline.named_steps["scale"].mean_,
            dtype=float,
        )
        scales = np.asarray(
            formula_pipeline.named_steps["scale"].scale_,
            dtype=float,
        )
        coefficients = np.asarray(
            formula_pipeline.named_steps["model"].coef_,
            dtype=float,
        ).reshape(-1)
        intercept = float(
            np.asarray(
                formula_pipeline.named_steps["model"].intercept_,
                dtype=float,
            ).reshape(-1)[0]
        )
        formula_rows = []
        for index, feature in enumerate(formula_features):
            formula_rows.append(
                {
                    "schema": "huangsir.radiomics.rad_score_formula.v1",
                    "scoreName": "Radiomics linear decision score (log-odds)",
                    "negativeClassLabel": negative_class_label,
                    "positiveClassLabel": positive_class_label,
                    "positiveClassCode": 1,
                    "fitScope": "development_only",
                    "penalty": "l1_logistic",
                    "penaltySelection": "prespecified_C_0.3_comparison_protocol",
                    "C": 0.3,
                    "modelRole": "secondary_model_comparison_not_primary_model",
                    "fixedCRole": "prespecified_secondary_comparison_only",
                    "feature": feature,
                    "imputationMedian": float(medians[original_positions[feature]]),
                    "standardizationMean": float(means[index]),
                    "standardizationScale": float(scales[index]),
                    "coefficient": float(coefficients[index]),
                    "intercept": intercept,
                    "candidateFeatures": int(
                        fitted_models["Radiomics"]["candidateFeatures"]
                    ),
                    "selectedFeatures": int(
                        fitted_models["Radiomics"]["selectedFeatures"]
                    ),
                    "nonzeroFeatures": int(
                        fitted_models["Radiomics"]["nonzeroFeatures"]
                    ),
                    "scoreDefinition": "intercept + sum(coefficient * ((x_or_imputation_median - standardization_mean) / standardization_scale))",
                }
            )
        if formula_rows:
            # Keep the v1 hash contract stable: publication validation
            # canonicalizes these original scientific fields.  The additional
            # human-readable class labels and secondary-model role remain in
            # the CSV but do not silently change the established digest.
            canonical_fields = (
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
            )
            canonical_formula_rows = [
                {field: row[field] for field in canonical_fields}
                for row in formula_rows
            ]
            canonical_formula = json.dumps(
                canonical_formula_rows,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            radiomics_formula_sha256 = hashlib.sha256(canonical_formula).hexdigest()
            formula_table = pd.DataFrame(formula_rows)
            formula_table["formulaDefinitionSha256"] = radiomics_formula_sha256
            radiomics_formula_path = analysis_dir / "radiomics_score_formula.csv"
            formula_table.to_csv(
                radiomics_formula_path,
                index=False,
                encoding="utf-8-sig",
            )
    return {
        "figurePath": str(figure_path),
        "tablePath": str(table_path),
        "rocTablePath": str(roc_table_path),
        "delongPath": str(delong_path),
        "radiomicsScoreDistributionPath": (
            str(radiomics_score_path) if radiomics_score_path is not None else ""
        ),
        "radiomicsScoreFormulaPath": (
            str(radiomics_formula_path) if radiomics_formula_path is not None else ""
        ),
        "radiomicsScoreFormulaSha256": radiomics_formula_sha256,
        "modalityScoreDistributionPath": str(score_path),
        "evidenceRole": "secondary_locked_holdout_model_comparison",
        "aucCiMethod": "stratified_case_bootstrap_500_conditional_fixed_development_model",
        "delongInferenceScope": "paired_locked_validation_conditional_on_development_fits",
        "radiomicsScorePenaltySelection": (
            "prespecified_C_0.3_comparison_protocol"
            if modality_slug == "radiomics"
            else ""
        ),
        "radiomicsScoreFixedC": 0.3 if modality_slug == "radiomics" else None,
        "radiomicsScoreFixedCRole": (
            "prespecified_secondary_comparison_only"
            if modality_slug == "radiomics"
            else ""
        ),
        "radiomicsScoreModelRole": (
            "secondary_model_comparison_not_primary_model"
            if modality_slug == "radiomics"
            else ""
        ),
        "negativeClassLabel": negative_class_label,
        "positiveClassLabel": positive_class_label,
        "developmentSamples": int(len(development_indices)),
        "validationSamples": int(len(validation_indices)),
        "aucs": aucs,
        "aucBootstrap95CI": {
            cohort: {
                name: {"lower95": interval[0], "upper95": interval[1]}
                for name, interval in intervals.items()
            }
            for cohort, intervals in auc_intervals.items()
        },
        "delong": comparison_rows,
        "modalityLabel": modality_label,
        "predictionPath": str(prediction_path),
        "bootstrapPath": str(bootstrap_path),
        "validationMode": validation_mode,
        "evaluationCohort": "locked_validation",
        "predictionSource": "fixed_development_model",
        "positiveClass": positive_class_label,
        "positiveClassSource": positive_class_source,
    }


def fold_percentile_risk(values):
    """Return a fold-local empirical percentile while preserving risk order.

    Cox partial hazards from separately fitted outer-fold models have arbitrary
    multiplicative baselines and therefore cannot be pooled on their raw scale.
    Average ranks give tied hazards the same score; subtracting half a rank
    yields empirical mid-rank percentiles strictly between zero and one.  Any
    positive rescaling within a fold leaves these scores unchanged.
    """
    import numpy as np

    raw = np.asarray(values, dtype=float).reshape(-1)
    if raw.size == 0:
        return raw.copy()
    if not np.isfinite(raw).all():
        raise PipelineInputError("Cox 外层折风险包含非有限值，无法生成可比较的 OOF 百分位风险。")
    ranks = pd.Series(raw).rank(method="average", ascending=True).values.astype(float)
    return (ranks - 0.5) / float(raw.size)


def compare_models_survival(
    X: pd.DataFrame,
    times,
    events,
    analysis_dir: Path,
    colors: Sequence[str],
    random_state: int = RANDOM_STATE,
    folds: int = 5,
    bootstrap_iterations: int = 500,
    modality_label: str = "Radiomics",
    modality_slug: str = "radiomics",
    sample_ids: Optional[Sequence[object]] = None,
    experiment_id: str = "",
) -> Dict[str, object]:
    import numpy as np
    from sklearn.model_selection import StratifiedKFold

    modality_label = str(modality_label or "Imaging signature")
    modality_slug = str(modality_slug or "imaging_signature")
    groups = _source_feature_groups(
        X.columns,
        modality_label=modality_label,
        experiment_id=experiment_id,
    )
    combined_name = "Fusion" if "Fusion" in groups else "Combined"
    if "Clinical" not in groups or combined_name not in groups or len(groups) < 3:
        return {}
    times = np.asarray(times, dtype=float)
    events = np.asarray(events, dtype=int)
    event_count = int(events.sum())
    censor_count = int((events == 0).sum())
    if min(event_count, censor_count) < 3:
        return {}
    fold_count = max(2, min(int(folds), event_count, censor_count))
    validation_mode = "out_of_fold_%dfold" % fold_count
    splitter = StratifiedKFold(
        n_splits=fold_count,
        shuffle=True,
        random_state=random_state,
    )
    outer_splits = list(splitter.split(X, events))
    fold_labels = np.full(len(X), "", dtype=object)
    for fold_index, (_, test_index) in enumerate(outer_splits, 1):
        fold_labels[test_index] = "fold_%d" % fold_index
    if sample_ids is None:
        patient_ids = [str(value) for value in X.index]
    else:
        patient_ids = [str(value) for value in sample_ids]
        if len(patient_ids) != len(X):
            raise PipelineInputError("模型比较的患者 ID 数量与特征矩阵不一致。")

    def oof_risk(columns: Sequence[str]):
        subset = X[list(columns)]
        risk = np.full(len(subset), np.nan, dtype=float)
        fold_ids = np.full(len(subset), -1, dtype=int)
        for fold_id, (train_index, test_index) in enumerate(outer_splits):
            fold_ids[test_index] = int(fold_id)
            screen = rank_survival_features(
                subset.iloc[train_index].reset_index(drop=True),
                pd.Series(times[train_index]),
                pd.Series(events[train_index]),
                min(24, subset.shape[1]),
            )["feature"].tolist()
            train_scaled, all_scaled, _, _, _ = standardize_frames(subset.iloc[train_index], subset, screen)
            fit_frame = train_scaled.reset_index(drop=True).copy()
            fit_frame["__time"] = times[train_index]
            fit_frame["__event"] = events[train_index]
            try:
                model, _ = fit_penalized_cox(fit_frame, "__time", "__event", [0.1, 0.3, 1.0])
                raw_risk = model.predict_partial_hazard(all_scaled.iloc[test_index][screen]).values.reshape(-1)
                risk[test_index] = fold_percentile_risk(raw_risk)
            except PipelineInputError:
                continue
        return risk, fold_ids

    risk_results = {name: oof_risk(columns) for name, columns in groups.items()}
    risks = {name: value[0] for name, value in risk_results.items()}
    fold_assignments = next(iter(risk_results.values()))[1]
    if any(
        not np.array_equal(value[1], fold_assignments)
        for value in risk_results.values()
    ):
        raise PipelineInputError("模型比较的外层折身份不一致，无法聚合 C-index。")
    valid = np.ones(len(times), dtype=bool)
    for risk in risks.values():
        valid &= np.isfinite(risk)
    if int(valid.sum()) < 8:
        return {}

    def fold_components(name: str, sampled_by_fold=None):
        concordant_total = 0.0
        comparable_total = 0.0
        details = []
        for fold_id in range(fold_count):
            indices = np.where(valid & (fold_assignments == fold_id))[0]
            if sampled_by_fold is not None:
                indices = sampled_by_fold.get(fold_id, np.asarray([], dtype=int))
            concordant, comparable = concordance_components_fast(
                times[indices],
                events[indices],
                risks[name][indices],
            )
            concordant_total += concordant
            comparable_total += comparable
            details.append(
                {
                    "fold": int(fold_id + 1),
                    "samples": int(len(indices)),
                    "comparablePairs": int(comparable),
                    "cIndex": (
                        float(concordant / comparable)
                        if comparable > 0.0
                        else None
                    ),
                }
            )
        aggregate = (
            float(concordant_total / comparable_total)
            if comparable_total > 0.0
            else 0.5
        )
        return aggregate, int(comparable_total), details

    aggregate_results = {name: fold_components(name) for name in groups}
    c_indices = {name: value[0] for name, value in aggregate_results.items()}

    valid_indices = np.where(valid)[0]
    prediction_frames = []
    for name, risk in risks.items():
        prediction_frames.append(
            pd.DataFrame(
                {
                    ID_COLUMN: [patient_ids[index] for index in valid_indices],
                    "rowIndex": [str(X.index[index]) for index in valid_indices],
                    "task": ["survival"] * int(valid.sum()),
                    "model": [name] * int(valid.sum()),
                    "split": ["oof"] * int(valid.sum()),
                    "fold": fold_labels[valid],
                    "time": times[valid],
                    "event": events[valid],
                    "score": risk[valid],
                    "scoreRole": ["fold_percentile_risk"] * int(valid.sum()),
                    "positiveClass": [""] * int(valid.sum()),
                    "evaluationCohort": ["oof"] * int(valid.sum()),
                    "validation": ["%d-fold OOF" % fold_count] * int(valid.sum()),
                    "validationMode": [validation_mode] * int(valid.sum()),
                    "predictionSource": ["out_of_fold_only"] * int(valid.sum()),
                    "riskScale": [FOLD_PERCENTILE_RISK_SCALE] * int(valid.sum()),
                    "riskScoreDefinition": [FOLD_PERCENTILE_RISK_DEFINITION] * int(valid.sum()),
                }
            )
        )
    prediction_table = pd.concat(prediction_frames, ignore_index=True)
    prediction_path = analysis_dir / "model_comparison_predictions.csv"
    prediction_table.to_csv(prediction_path, index=False, encoding="utf-8-sig")

    rng = np.random.RandomState(random_state)
    boot = {name: [] for name in groups}
    bootstrap_rows = []
    for bootstrap_index in range(1, max(100, int(bootstrap_iterations)) + 1):
        sampled_by_fold = {}
        for fold_id in range(fold_count):
            indices = np.where(valid & (fold_assignments == fold_id))[0]
            if len(indices):
                sampled_by_fold[fold_id] = indices[
                    rng.randint(0, len(indices), len(indices))
                ]
        for name in groups:
            value, comparable, _ = fold_components(name, sampled_by_fold)
            if comparable > 0:
                boot[name].append(value)
                sampled_indices = np.concatenate(
                    list(sampled_by_fold.values())
                ) if sampled_by_fold else np.asarray([], dtype=int)
                bootstrap_rows.append(
                    {
                        "iteration": bootstrap_index,
                        "task": "survival",
                        "model": name,
                        "metric": "c_index",
                        "value": value,
                        "sampleSize": int(len(sampled_indices)),
                        "seed": int(random_state),
                        "resampledUniquePatients": int(
                            len(np.unique(sampled_indices))
                        ),
                        "evaluationCohort": "oof",
                        "validation": "%d-fold OOF" % fold_count,
                        "validationMode": validation_mode,
                        "predictionSource": "paired_within_outer_fold_patient_bootstrap",
                        "riskScale": FOLD_PERCENTILE_RISK_SCALE,
                        "riskScoreDefinition": FOLD_PERCENTILE_RISK_DEFINITION,
                        "cIndexAggregation": "outer_fold_comparable_pair_weighted",
                        "comparablePairs": int(comparable),
                    }
                )
    bootstrap_path = analysis_dir / "model_comparison_bootstrap.csv"
    pd.DataFrame(bootstrap_rows).to_csv(bootstrap_path, index=False, encoding="utf-8-sig")
    rows = []
    for name in groups:
        if boot[name]:
            lower = float(np.percentile(boot[name], 2.5))
            upper = float(np.percentile(boot[name], 97.5))
        else:
            lower = upper = float(c_indices[name])
        rows.append(
            {
                "model": name,
                "features": len(groups[name]),
                "cIndex": c_indices[name],
                "ci95Lower": lower,
                "ci95Upper": upper,
                "validation": f"{fold_count}-fold OOF",
                "validationMode": validation_mode,
                "riskScale": FOLD_PERCENTILE_RISK_SCALE,
                "cIndexAggregation": "outer_fold_comparable_pair_weighted",
                "comparablePairs": aggregate_results[name][1],
                "foldCIndicesJson": json.dumps(
                    aggregate_results[name][2],
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                "bootstrapMethod": "paired_within_outer_fold_patient_bootstrap",
            }
        )
    table = pd.DataFrame(rows)
    table_path = analysis_dir / "model_comparison.csv"
    table.to_csv(table_path, index=False, encoding="utf-8-sig")

    plt = import_plotting()
    order = list(groups)
    fig, ax = plt.subplots(figsize=(7.0, 3.6), dpi=180)
    # Vivid, colorblind-safe (Okabe-Ito) hues so each model curve is easy to
    # tell apart even when several overlap near the top-left of the ROC.
    palette = {
        "Clinical": "#0072B2",   # blue
        "Radiomics": "#E69F00",  # orange
        "Pathology": "#D55E00",  # vermillion
        "Deep": "#009E73",       # green
        "Fusion": "#CC79A7",     # reddish purple
        "Combined": "#CC79A7",   # reddish purple
        str(modality_label): "#E69F00",  # orange (distinct from the blue Clinical curve)
    }
    for position, name in enumerate(order):
        row = table[table["model"] == name].iloc[0]
        ax.errorbar(row["cIndex"], position, xerr=[[row["cIndex"] - row["ci95Lower"]], [row["ci95Upper"] - row["cIndex"]]], fmt="o", color=palette[name], ecolor=palette[name], capsize=4, markersize=8)
        ax.text(row["ci95Upper"] + 0.01, position, f"{row['cIndex']:.3f}", va="center", fontsize=8)
    ax.axvline(0.5, color="#B8B6AF", linestyle="--", linewidth=1.1)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels(order)
    ax.set_xlim(0.4, 1.0)
    ax.set_xlabel("C-index (95% bootstrap CI)")
    ax.set_title("Model comparison: " + " vs ".join(name.lower() for name in order))
    ax.grid(axis="x", color="#E9E4DA", linewidth=0.8)
    fig.tight_layout()
    figure_path = analysis_dir / "model_comparison.png"
    fig.savefig(figure_path, bbox_inches="tight")
    plt.close(fig)
    return {
        "figurePath": str(figure_path),
        "tablePath": str(table_path),
        "predictionPath": str(prediction_path),
        "bootstrapPath": str(bootstrap_path),
        "validationMode": validation_mode,
        "evaluationCohort": "oof",
        "predictionSource": "out_of_fold_only",
        "cIndices": c_indices,
        "riskScale": FOLD_PERCENTILE_RISK_SCALE,
        "riskScoreDefinition": FOLD_PERCENTILE_RISK_DEFINITION,
        "cIndexAggregation": "outer_fold_comparable_pair_weighted",
        "cIndexFoldMetrics": {
            name: aggregate_results[name][2] for name in groups
        },
        "cIndexBootstrapMethod": "paired_within_outer_fold_patient_bootstrap",
        "modalityLabel": modality_label,
        "modalitySlug": modality_slug,
    }


def _table_one_to_frame(table_spec: Dict[str, object]) -> pd.DataFrame:
    columns = table_spec.get("columns", [])
    col_keys = [str(column["key"]) for column in columns]
    col_labels = [str(column["label"]) for column in columns]
    data = []
    for row in table_spec.get("rows", []):
        cells = row.get("cells", {})
        indent = "  " * int(row.get("indent", 0))
        record = {}
        for key, label_text in zip(col_keys, col_labels):
            value = cells.get(key, "")
            value = "" if value is None else str(value)
            if key == "variable":
                value = indent + value
            record[label_text] = value
        data.append(record)
    return pd.DataFrame(data)


def render_table_one_figure(table_spec: Dict[str, object], output_path: Path, colors: Sequence[str], max_rows: int = 20) -> bool:
    columns = table_spec.get("columns", [])
    rows = table_spec.get("rows", [])
    if not columns or not rows:
        return False
    col_keys = [str(column["key"]) for column in columns]
    col_labels = [str(column["label"]) for column in columns]
    shown = rows[:max_rows]
    cell_text = []
    for row in shown:
        cells = row.get("cells", {})
        indent = "   " * int(row.get("indent", 0))
        line = []
        for key in col_keys:
            value = cells.get(key, "")
            value = "" if value is None else str(value)
            if key == "variable":
                value = indent + value
            line.append(value)
        cell_text.append(line)
    if not cell_text:
        return False
    plt = import_plotting()
    figure_width = min(13.5, 2.4 + 1.8 * len(col_labels))
    figure_height = max(2.4, 0.34 * len(cell_text) + 1.1)
    fig, ax = plt.subplots(figsize=(figure_width, figure_height), dpi=180)
    ax.axis("off")
    table_artist = ax.table(cellText=cell_text, colLabels=col_labels, loc="center", cellLoc="left")
    table_artist.auto_set_font_size(False)
    table_artist.set_fontsize(7.5)
    table_artist.scale(1, 1.28)
    try:
        table_artist.auto_set_column_width(col=list(range(len(col_labels))))
    except Exception:  # noqa: BLE001
        pass
    for column_index in range(len(col_labels)):
        header_cell = table_artist[0, column_index]
        header_cell.set_facecolor(colors[0])
        header_cell.set_text_props(color="white", fontweight="bold")
    title = str(table_spec.get("title", "Table 1"))
    if len(rows) > max_rows:
        title += f"（图示前 {max_rows} 行，完整见 CSV）"
    ax.set_title(title, fontsize=10, pad=12)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def build_and_render_table_one(
    table: pd.DataFrame,
    split_values: Sequence[str],
    analysis_dir: Path,
    colors: Sequence[str],
) -> Dict[str, object]:
    """Baseline-characteristics Table 1 over the clinical (``clinic__``) variables,
    grouped by the development/validation split when one exists. Reuses the audited
    ``build_table_one`` statistics from the stats workbench."""
    try:
        from medradiomics.pipeline.step_stats_workbench.table_one import build_table_one
        from medradiomics.pipeline.step_stats_workbench.errors import StatsInputError
    except Exception:  # noqa: BLE001
        return {}

    clinical_columns = [column for column in table.columns if str(column).startswith("clinic__")]
    if not clinical_columns:
        return {}
    rename: Dict[str, str] = {}
    seen = set()
    for column in clinical_columns:
        name = str(column)[len("clinic__"):] or str(column)
        if name in seen:
            name = str(column)
        seen.add(name)
        rename[column] = name
    sub = table[clinical_columns].rename(columns=rename).copy()
    variables = list(rename.values())
    split_series = pd.Series(list(split_values), index=table.index).astype(str)
    group_column = ""
    if split_series.nunique() >= 2:
        sub["Cohort"] = split_series.values
        group_column = "Cohort"
    try:
        spec = build_table_one(
            sub,
            variables=variables,
            group_column=group_column,
            show_missing=True,
            show_smd=(group_column != "" and split_series.nunique() == 2),
        )
    except StatsInputError:
        return {}
    except Exception:  # noqa: BLE001
        return {}
    table_path = analysis_dir / "table_one.csv"
    _table_one_to_frame(spec).to_csv(table_path, index=False, encoding="utf-8-sig")
    figure_path = analysis_dir / "table_one.png"
    drew = render_table_one_figure(spec, figure_path, colors)
    return {"figurePath": str(figure_path) if drew else "", "tablePath": str(table_path)}


def build_cohort_stages(manifest: Dict[str, object], analyzed_n: int, train_n: int, test_n: int) -> List[Dict[str, object]]:
    counts = manifest.get("counts", {}) if isinstance(manifest.get("counts", {}), dict) else {}
    stages: List[Dict[str, object]] = []
    clinical_rows = counts.get("clinicalRows")
    matched = counts.get("matched")
    unmatched = counts.get("unmatched")
    if clinical_rows:
        stages.append({"label": "临床记录 Clinical records", "n": int(clinical_rows)})
    if matched is not None:
        excluded = {"label": "影像/掩膜未匹配\nUnmatched", "n": int(unmatched)} if unmatched else None
        stages.append({"label": "影像+掩膜匹配\nImage + mask matched", "n": int(matched), "excluded": excluded})
    if analyzed_n is not None:
        reference = int(matched) if matched is not None else None
        excluded = None
        if reference is not None and int(analyzed_n) < reference:
            excluded = {"label": "结局缺失/时间无效\n或抽样限额", "n": reference - int(analyzed_n)}
        stages.append({"label": "结局可评估 分析队列\nAnalyzable cohort", "n": int(analyzed_n), "excluded": excluded})
    if train_n and test_n:
        stages.append({"label": f"训练/验证划分\nTrain {int(train_n)} / Test {int(test_n)}", "n": int(train_n) + int(test_n)})
    return stages


def plot_cohort_flow(stages: Sequence[Dict[str, object]], output_path: Path, colors: Sequence[str], title: str = "队列筛选流程 Cohort selection") -> bool:
    from matplotlib.patches import FancyBboxPatch

    stages = list(stages)
    n = len(stages)
    if n == 0:
        return False
    box_w, box_h, gap = 4.8, 1.05, 0.95
    height = n * box_h + (n - 1) * gap
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(9.0, max(3.2, 0.92 * height + 0.6)), dpi=180)
    ax.set_xlim(0, 11.5)
    ax.set_ylim(-0.3, height + 0.5)
    ax.axis("off")
    x_main = 1.1
    for index, stage in enumerate(stages):
        top = height - index * (box_h + gap)
        y = top - box_h
        ax.add_patch(FancyBboxPatch((x_main, y), box_w, box_h, boxstyle="round,pad=0.02,rounding_size=0.12", facecolor=colors[0], edgecolor=colors[0], alpha=0.16, linewidth=1.4))
        ax.text(x_main + box_w / 2, y + box_h / 2, f"{stage['label']}\n(n = {stage['n']})", ha="center", va="center", fontsize=8.4)
        excluded = stage.get("excluded")
        if excluded:
            ex_x = x_main + box_w + 0.9
            ex_y = y - gap * 0.1
            ax.add_patch(FancyBboxPatch((ex_x, ex_y), 3.6, box_h * 0.82, boxstyle="round,pad=0.02,rounding_size=0.1", facecolor=colors[4 % len(colors)], edgecolor=colors[4 % len(colors)], alpha=0.14, linewidth=1.1))
            ax.text(ex_x + 1.8, ex_y + box_h * 0.41, f"排除 Excluded: {excluded['label']}\n(n = {excluded['n']})", ha="center", va="center", fontsize=7.2)
            ax.annotate("", xy=(ex_x, ex_y + box_h * 0.41), xytext=(x_main + box_w, y + box_h / 2), arrowprops=dict(arrowstyle="->", color="#999", linewidth=1.1))
        if index < n - 1:
            next_top = height - (index + 1) * (box_h + gap)
            ax.annotate("", xy=(x_main + box_w / 2, next_top), xytext=(x_main + box_w / 2, y), arrowprops=dict(arrowstyle="->", color="#555", linewidth=1.5))
    ax.set_title(title, fontsize=10)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def save_excel_report(path: Path, summary: Dict[str, object], tables: Dict[str, pd.DataFrame]) -> None:
    scalar_rows = []
    for key, value in summary.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            scalar_rows.append({"metric": key, "value": value})
    try:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            pd.DataFrame(scalar_rows).to_excel(writer, sheet_name="Summary", index=False)
            for name, table in tables.items():
                table.to_excel(writer, sheet_name=name[:31], index=False)
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"分析报告写入失败：{path}；{exc}") from exc


def selected_feature_table(feature_names: Sequence[str], scores: Sequence[float], coefficients: Sequence[float]) -> pd.DataFrame:
    rows = []
    score_map = {str(name): float(score) for name, score in zip(feature_names, scores)}
    for name, coefficient in zip(feature_names, coefficients):
        rows.append({"feature": str(name), "score": score_map.get(str(name), abs(float(coefficient))), "coefficient": float(coefficient)})
    return pd.DataFrame(rows).sort_values(["coefficient", "score"], key=lambda item: item.abs(), ascending=False).reset_index(drop=True)


def _center_column_for_cohort_split(table: pd.DataFrame, validation_config: Dict[str, object]) -> str:
    """Detect the center column used for development/external cohort splitting."""
    try:
        from medradiomics.pipeline.core.harmonization import detect_center_column
    except Exception:  # noqa: BLE001
        return ""
    aliases: List[str] = []
    harmonization = validation_config.get("harmonization", {}) if isinstance(validation_config, dict) else {}
    if isinstance(harmonization, dict):
        aliases = [str(item) for item in (harmonization.get("centerColumnAliases", []) or [])]
    try:
        return str(detect_center_column(table, aliases) or "")
    except Exception:  # noqa: BLE001
        return ""


def _requested_development_center(validation_config: Dict[str, object]) -> str:
    split_config = validation_config.get("cohortSplit", {}) if isinstance(validation_config, dict) else {}
    if isinstance(split_config, dict):
        return str(split_config.get("developmentCenter", "") or "").strip()
    return ""


def resolve_modeling_cohort(
    table: pd.DataFrame,
    labels,
    validation_config: Dict[str, object],
) -> Dict[str, object]:
    """Resolve the development/external split, degrading safely to a single cohort
    when there is no center column or the development cohort is not trainable."""
    import numpy as np
    from medradiomics.pipeline.core.cohort_split import CENTER_HOLDOUT, resolve_cohort_assignment

    center_column = _center_column_for_cohort_split(table, validation_config)
    cohort = resolve_cohort_assignment(
        table,
        center_column,
        development_center=_requested_development_center(validation_config) or None,
    )
    if str(cohort["mode"]) == CENTER_HOLDOUT:
        development_positions = np.asarray(cohort["developmentIndices"], dtype=int)
        development_labels = pd.Series(np.asarray(labels)[development_positions])
        class_counts = development_labels.value_counts()
        if len(class_counts) < 2 or int(class_counts.min()) < 2:
            cohort = resolve_cohort_assignment(table, None)
            cohort["warnings"] = list(cohort.get("warnings", [])) + [
                "开发中心内结局类别不足，已退回单队列随机切分（本次未做中心外部验证）。"
            ]
    return cohort


def plot_external_validation_roc(y_binary, positive_probability, output_path: Path, colors: Sequence[str], title: str, auc: float) -> None:
    from sklearn.metrics import roc_curve

    plt = import_plotting()
    fpr, tpr, _ = roc_curve(y_binary, positive_probability)
    fig, ax = plt.subplots(figsize=(6.2, 4.8), dpi=180)
    ax.plot(fpr, tpr, color=colors[4 % len(colors)], linewidth=2.5, label="External AUC %.3f" % float(auc))
    ax.plot([0, 1], [0, 1], color="#B8B6AF", linestyle="--", linewidth=1.2)
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_title(title)
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def external_classification_evaluation(
    all_probabilities,
    labels,
    external_positions,
    classes: Sequence[str],
    binary: bool,
    positive_class_index: Optional[int],
    decision_threshold: float,
    cohort: Dict[str, object],
    analysis_dir: Path,
    colors: Sequence[str],
) -> Dict[str, object]:
    """Evaluate the locked model on the external-center cohort (leakage-free: the
    model never saw these centers). Best-effort; returns a status block."""
    import numpy as np
    from sklearn.metrics import accuracy_score, confusion_matrix, roc_auc_score

    positions = np.asarray(external_positions, dtype=int)
    block: Dict[str, object] = {
        "status": "evaluated",
        "developmentCenter": str(cohort.get("developmentCenter", "")),
        "externalCenters": list(cohort.get("externalCenters", [])),
        "samples": int(len(positions)),
        "note": "外部验证队列（开发中心以外的全部中心）在锁定模型上的独立评估。",
    }
    if len(positions) < 8:
        block["status"] = "insufficient_samples"
        return block
    probabilities = np.asarray(all_probabilities)[positions]
    outcome = np.asarray(labels)[positions]
    if binary:
        y_binary = (outcome == int(positive_class_index)).astype(int)
        if len(set(y_binary.tolist())) < 2:
            block["status"] = "insufficient_outcome_classes"
            return block
        positive_probability = probabilities[:, int(positive_class_index)]
        auc = float(roc_auc_score(y_binary, positive_probability))
        predicted = (positive_probability >= float(decision_threshold)).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_binary, predicted, labels=[0, 1]).ravel()
        block.update(
            {
                "auc": auc,
                "accuracy": float(accuracy_score(y_binary, predicted)),
                "sensitivity": float(tp / max(1, tp + fn)),
                "specificity": float(tn / max(1, tn + fp)),
                "events": int(y_binary.sum()),
                "decisionThreshold": float(decision_threshold),
            }
        )
        roc_file = analysis_dir / "external_validation_roc.png"
        plot_external_validation_roc(
            y_binary,
            positive_probability,
            roc_file,
            colors,
            "External validation ROC · P(%s)" % str(classes[int(positive_class_index)]),
            auc,
        )
        block["rocPath"] = str(roc_file)
    else:
        from sklearn.preprocessing import label_binarize

        y_binary = label_binarize(outcome, classes=np.arange(len(classes)))
        if y_binary.shape[1] < 2 or bool((y_binary.sum(axis=0) == 0).any()):
            block["status"] = "insufficient_outcome_classes"
            return block
        block["aucOvR"] = float(roc_auc_score(y_binary, probabilities, average="weighted", multi_class="ovr"))
    return block


def external_survival_evaluation(
    risk_values,
    times,
    events,
    external_positions,
    train_cutoff: float,
    cohort: Dict[str, object],
    analysis_dir: Path,
    colors: Sequence[str],
) -> Dict[str, object]:
    """External-center C-index (and a KM stratified by the development-derived
    risk cutoff) for the locked Cox model. Best-effort; returns a status block."""
    import numpy as np

    positions = np.asarray(external_positions, dtype=int)
    block: Dict[str, object] = {
        "status": "evaluated",
        "developmentCenter": str(cohort.get("developmentCenter", "")),
        "externalCenters": list(cohort.get("externalCenters", [])),
        "samples": int(len(positions)),
        "note": "外部验证队列（开发中心以外的全部中心）在锁定 Cox 模型上的独立 C-index。",
    }
    if len(positions) < 8:
        block["status"] = "insufficient_samples"
        return block
    external_times = np.asarray(times, dtype=float)[positions]
    external_events = (np.asarray(events, dtype=float)[positions] > 0).astype(int)
    external_risk = np.asarray(risk_values, dtype=float)[positions]
    if int(external_events.sum()) < 2:
        block["status"] = "insufficient_events"
        return block
    block["cIndex"] = float(concordance_index_fast(external_times, external_events, external_risk))
    block["events"] = int(external_events.sum())
    try:
        ensure_lifelines_formulaic_compatibility()
        from lifelines import KaplanMeierFitter
        from lifelines.statistics import logrank_test

        groups = np.where(external_risk >= float(train_cutoff), "High", "Low")
        plt = import_plotting()
        fig, ax = plt.subplots(figsize=(6.4, 4.8), dpi=180)
        for group, color in (("Low", colors[0]), ("High", colors[4 % len(colors)])):
            mask = groups == group
            if int(mask.sum()) == 0:
                continue
            fitter = KaplanMeierFitter(label="%s risk" % group)
            fitter.fit(external_times[mask], event_observed=external_events[mask])
            fitter.plot_survival_function(ax=ax, ci_show=True, color=color, linewidth=2.2)
        low = groups == "Low"
        high = groups == "High"
        p_value = None
        if low.any() and high.any():
            result = logrank_test(
                external_times[low], external_times[high],
                event_observed_A=external_events[low], event_observed_B=external_events[high],
            )
            p_value = float(result.p_value)
        ax.text(
            0.98, 0.96,
            ("log-rank p=%.3g" % p_value) if p_value is not None else "log-rank unavailable",
            ha="right", va="top", transform=ax.transAxes,
        )
        ax.set_title("External validation KM (development risk cutoff)")
        ax.set_xlabel("Time")
        ax.set_ylabel("Survival probability")
        ax.grid(color="#E9E4DA", linewidth=0.8)
        fig.tight_layout()
        km_path = analysis_dir / "external_validation_km.png"
        km_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(km_path, bbox_inches="tight")
        plt.close(fig)
        block["kmPath"] = str(km_path)
        if p_value is not None:
            block["logrankP"] = p_value
    except Exception:  # noqa: BLE001
        pass
    return block


def run_classification(
    table: pd.DataFrame,
    manifest: Dict[str, object],
    analysis_dir: Path,
    colors: Sequence[str],
    analysis_config: Optional[Dict[str, object]] = None,
    validation_config: Optional[Dict[str, object]] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    # This directory can be deliberately reused for a corrected rerun.  Remove
    # binary-only evidence before even resolving the new outcome cardinality so
    # a later multiclass run (or an early failure) cannot inherit old binary
    # curves in its report provenance.
    _clear_modeling_analysis_artifacts(analysis_dir)
    emit_progress = _model_progress_emitter(
        progress_callback,
        len(MODEL_PROGRESS_DETAILS),
        MODEL_PROGRESS_DETAILS,
    )

    import joblib
    import numpy as np
    from threadpoolctl import threadpool_limits
    from sklearn.feature_selection import SelectKBest, VarianceThreshold, f_classif
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        balanced_accuracy_score,
        brier_score_loss,
        confusion_matrix,
        precision_recall_curve,
        roc_auc_score,
        roc_curve,
    )
    from sklearn.model_selection import GridSearchCV, StratifiedKFold
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import LabelEncoder, StandardScaler, label_binarize

    analysis_config = dict(analysis_config or {})
    validation_config = dict(validation_config or {})
    configured_parallelism = classification_grid_search_parallelism(
        analysis_config
    )
    modality_label, modality_slug = model_figure_modality(manifest)
    experiment_id = str(manifest.get("experimentId", "") or "")
    max_prefilter_features = int(analysis_config.get("maxPrefilterFeatures", MAX_PREFILTER_FEATURES) or MAX_PREFILTER_FEATURES)
    max_reported_features = int(analysis_config.get("maxReportedFeatures", MAX_REPORTED_FEATURES) or MAX_REPORTED_FEATURES)
    c_grid = [float(value) for value in analysis_config.get("classificationCGrid", []) or []]
    if not c_grid:
        c_grid = list(np.logspace(-3, 2, 8))
    test_fraction = float(validation_config.get("testFraction", 0.25) or 0.25)
    random_state = int(validation_config.get("randomSeed", RANDOM_STATE) or RANDOM_STATE)
    inner_folds = int(validation_config.get("innerFolds", 5) or 5)
    if not 0.0 < test_fraction < 1.0:
        raise PipelineInputError("留出比例必须严格位于 0 和 1 之间。")
    if inner_folds < 2:
        raise PipelineInputError("内层交叉验证至少需要 2 折。")

    target_col = classification_target_column(manifest, table)
    excluded_outcome_columns = list(
        dict.fromkeys([target_col] + classification_outcome_candidates(table))
    )
    valid = table[target_col].notna() & (table[target_col].astype(str).str.strip() != "")
    table = table.loc[valid].reset_index(drop=True)
    y_raw = table[target_col].astype(str).str.strip()
    encoder = LabelEncoder()
    y = encoder.fit_transform(y_raw)
    classes = [str(item) for item in encoder.classes_]
    if len(classes) < 2:
        raise PipelineInputError(f"分类结局列只有一个类别：{target_col}")
    class_counts = pd.Series(y).value_counts()
    if int(class_counts.min()) < 2:
        raise PipelineInputError("分类任务每个类别至少需要 2 例。")

    binary = len(classes) == 2
    positive_class = ""
    positive_class_source = "not_applicable_multiclass"
    positive_class_index = None
    negative_class = ""
    negative_class_index = None
    if binary:
        positive_class, positive_class_source = resolve_binary_positive_class(
            manifest,
            classes,
            analysis_config=analysis_config,
            validation_config=validation_config,
        )
        positive_class_index = classes.index(positive_class)
        negative_class_index = 1 - int(positive_class_index)
        negative_class = classes[int(negative_class_index)]
    emit_progress(1, "数据合同")

    cohort = resolve_modeling_cohort(table, y, validation_config)
    development_positions = np.asarray(cohort["developmentIndices"], dtype=int)
    external_positions = np.asarray(cohort["externalIndices"], dtype=int)
    cohort_mode = str(cohort["mode"])
    # The center column defines the cohort split; it must never become a model
    # feature (it would leak the split and is constant within development).
    center_column_name = str(cohort.get("centerColumn", "") or "")
    if center_column_name and center_column_name in table.columns:
        excluded_outcome_columns = list(
            dict.fromkeys(list(excluded_outcome_columns) + [center_column_name])
        )
    # All modeling (selection, tuning, fit) happens inside the development cohort;
    # for a single-center dataset development_positions == every row, so this is
    # byte-for-byte the previous behavior.
    y_development = y[development_positions]
    development_min_class = int(pd.Series(y_development).value_counts().min())
    holdout_candidate = len(development_positions) >= 30 and development_min_class >= 8
    holdout_fallback_reason = ""
    holdout_split = None
    if holdout_candidate:
        sub_split, holdout_fallback_reason = stratified_holdout_indices(
            y_development,
            test_fraction=test_fraction,
            random_state=random_state,
            minimum_training_per_class=2,
        )
        if sub_split is not None:
            train_sub, test_sub = sub_split
            holdout_split = (development_positions[train_sub], development_positions[test_sub])
    holdout_ready = holdout_split is not None
    if holdout_ready:
        train_indices, test_indices = holdout_split
    else:
        train_indices = development_positions
        test_indices = np.array([], dtype=int)
    X, feature_meta = prepare_feature_matrix(
        table,
        excluded=excluded_outcome_columns,
        fit_indices=train_indices if holdout_ready else None,
    )
    k = min(max_prefilter_features, max(2, int(len(X) * 0.5)), int(X.shape[1]))

    effective_inner_folds = 0
    if holdout_ready:
        training_class_counts = pd.Series(y[train_indices]).value_counts()
        effective_inner_folds = min(inner_folds, int(training_class_counts.min()))
        if effective_inner_folds < 2:
            raise PipelineInputError(
                "分层留出后的训练集无法支持至少 2 折内层交叉验证。"
            )
    emit_progress(2, "开发/验证划分")

    def make_pipeline(
        use_cv: bool,
        feature_count: Optional[int] = None,
        cv_folds: int = 0,
    ):
        selected_feature_count = int(feature_count if feature_count is not None else k)
        if use_cv and int(cv_folds) < 2:
            raise PipelineInputError("内层交叉验证至少需要 2 折。")
        estimator = LogisticRegression(
            C=float(min(c_grid, key=lambda value: abs(math.log10(value) + 1.0))),
            penalty="l1",
            solver="liblinear",
            class_weight="balanced",
            multi_class="ovr",
            max_iter=5000,
            random_state=random_state,
        )
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("variance", VarianceThreshold()),
                ("select", SelectKBest(score_func=f_classif, k=selected_feature_count)),
                ("scale", StandardScaler()),
                ("model", estimator),
            ]
        )

    classification_penalty_path = ""
    classification_penalty_table = None
    grid_search_parallelism = dict(configured_parallelism)
    grid_search_parallelism.update(
        {
            "workerCount": 1,
            "backend": "sequential",
            "used": False,
        }
    )
    if holdout_ready:
        # Search C around the *whole* preprocessing pipeline.  GridSearchCV
        # clones and fits imputation, variance filtering, feature selection and
        # scaling inside each inner training fold; LogisticRegressionCV nested
        # as only the final estimator would expose those transforms to its
        # validation folds.
        search_pipeline = make_pipeline(
            use_cv=True,
            cv_folds=effective_inner_folds,
        )
        inner_splitter = StratifiedKFold(
            n_splits=effective_inner_folds,
            shuffle=True,
            random_state=random_state,
        )
        search = GridSearchCV(
            search_pipeline,
            param_grid={"model__C": [float(value) for value in c_grid]},
            scoring="roc_auc" if binary else "roc_auc_ovr_weighted",
            cv=inner_splitter,
            refit=True,
            n_jobs=int(configured_parallelism["configuredWorkerCount"]),
            error_score=float("nan"),
            return_train_score=False,
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            warnings.simplefilter("ignore", UserWarning)
            # A thread backend avoids Windows process-spawn re-entry into the
            # Streamlit launcher while still evaluating independent CV fits in
            # parallel.  Estimator random seeds and GridSearchCV candidate
            # ordering remain fixed, so worker count does not change results.
            configured_workers = int(configured_parallelism["configuredWorkerCount"])
            with threadpool_limits(limits=1):
                if configured_workers > 1:
                    with joblib.parallel_backend(
                        "threading",
                        n_jobs=configured_workers,
                    ):
                        search.fit(X.iloc[train_indices], y[train_indices])
                else:
                    search.fit(X.iloc[train_indices], y[train_indices])
        grid_search_parallelism.update(
            {
                "workerCount": int(configured_workers),
                "backend": "threading" if configured_workers > 1 else "sequential",
                "used": bool(configured_workers > 1),
            }
        )
        if not hasattr(search, "best_estimator_"):
            raise PipelineInputError("分类内层调参没有形成可用的 fold-local 模型。")
        pipeline = search.best_estimator_
        search_rows = []
        for candidate_index, parameter in enumerate(search.cv_results_["param_model__C"]):
            mean_score = float(search.cv_results_["mean_test_score"][candidate_index])
            valid_folds = sum(
                int(math.isfinite(float(search.cv_results_["split%d_test_score" % fold][candidate_index])))
                for fold in range(effective_inner_folds)
            )
            search_rows.append(
                {
                    "C": float(parameter),
                    "meanScore": mean_score,
                    "stdScore": float(search.cv_results_["std_test_score"][candidate_index]),
                    "validFolds": int(valid_folds),
                    "preprocessingScope": "inner_training_fold",
                }
            )
        search_table = pd.DataFrame(search_rows)
        classification_penalty_table = search_table.copy()
        if (
            search_table.empty
            or not search_table["meanScore"].map(math.isfinite).any()
        ):
            raise PipelineInputError("分类内层调参没有有限的验证折评分。")
        classification_penalty_file = analysis_dir / "classification_penalty_validation.csv"
        search_table.to_csv(
            classification_penalty_file,
            index=False,
            encoding="utf-8-sig",
        )
        classification_penalty_path = str(classification_penalty_file)
        evaluation_indices = np.asarray(test_indices)
        evaluation_probabilities = pipeline.predict_proba(X.iloc[evaluation_indices])
        validation_mode = "stratified_holdout"
    else:
        folds = max(2, min(int(validation_config.get("outerFolds", 5) or 5), int(development_min_class)))
        cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=random_state)
        evaluation_probabilities = np.zeros((len(table), len(classes)), dtype=float)
        fold_schema_records = []
        for fold_index, (fold_train_sub, fold_test_sub) in enumerate(
            cv.split(np.zeros(len(development_positions)), y_development), 1
        ):
            fold_train = development_positions[fold_train_sub]
            fold_test = development_positions[fold_test_sub]
            fold_matrix, fold_meta = prepare_feature_matrix(
                table,
                excluded=excluded_outcome_columns,
                fit_indices=fold_train,
            )
            fold_k = min(
                max_prefilter_features,
                max(2, int(len(fold_matrix) * 0.5)),
                int(fold_matrix.shape[1]),
            )
            fold_pipeline = make_pipeline(use_cv=False, feature_count=fold_k)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                warnings.simplefilter("ignore", UserWarning)
                fold_pipeline.fit(fold_matrix.iloc[fold_train], y[fold_train])
                evaluation_probabilities[fold_test] = fold_pipeline.predict_proba(fold_matrix.iloc[fold_test])
            fold_schema_records.append(
                {
                    "fold": int(fold_index),
                    "trainingSamples": int(len(fold_train)),
                    "validationSamples": int(len(fold_test)),
                    "candidateFeatures": int(fold_matrix.shape[1]),
                    "schemaFitScope": str(fold_meta.get("schemaFitScope", "")),
                }
            )
        feature_meta["oofPreprocessing"] = "fold_local"
        feature_meta["oofFoldSchemas"] = fold_schema_records
        if holdout_fallback_reason:
            feature_meta["holdoutFallbackReason"] = holdout_fallback_reason
        pipeline = make_pipeline(use_cv=False)
        evaluation_indices = development_positions
        # Only development rows are scored out-of-fold; align the evaluation
        # probabilities to that cohort. External centers are scored separately.
        evaluation_probabilities = evaluation_probabilities[development_positions]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            warnings.simplefilter("ignore", UserWarning)
            pipeline.fit(X.iloc[development_positions], y[development_positions])
        validation_mode = f"out_of_fold_{folds}fold"

    emit_progress(3, "模型拟合/调参")

    selector = pipeline.named_steps["select"]
    variance = pipeline.named_steps["variance"]
    estimator = pipeline.named_steps["model"]
    variance_names = list(X.columns[variance.get_support()])
    selected_names = [name for name, keep in zip(variance_names, selector.get_support()) if keep]
    selector_scores = np.nan_to_num(selector.scores_[selector.get_support()], nan=0.0, posinf=0.0, neginf=0.0)
    coefficient_matrix = np.asarray(estimator.coef_)
    coefficient_strength = np.max(np.abs(coefficient_matrix), axis=0)
    nonzero = coefficient_strength > 1e-8
    if nonzero.any():
        report_names = [name for name, keep in zip(selected_names, nonzero) if keep]
        report_scores = [score for score, keep in zip(selector_scores, nonzero) if keep]
        report_coefficients = [coef for coef, keep in zip(coefficient_strength, nonzero) if keep]
    else:
        order = np.argsort(selector_scores)[::-1][: min(8, len(selected_names))]
        report_names = [selected_names[index] for index in order]
        report_scores = [selector_scores[index] for index in order]
        report_coefficients = [0.0 for _ in order]
    selected = pd.DataFrame(
        {"feature": report_names, "score": report_scores, "coefficient": report_coefficients}
    ).sort_values("score", ascending=False).head(max_reported_features).reset_index(drop=True)
    selected_path = analysis_dir / "selected_features.csv"
    selected.to_csv(selected_path, index=False, encoding="utf-8-sig")
    descriptive_development_indices = np.asarray(
        train_indices if holdout_ready else development_positions,
        dtype=int,
    )
    descriptive_development_matrix = X.iloc[descriptive_development_indices]
    plot_feature_ranking(selected, analysis_dir / "lasso_feature_selection.png", colors)
    plot_correlation(
        descriptive_development_matrix,
        selected_names,
        analysis_dir / "feature_correlation_heatmap.png",
    )
    clustered_heatmap_path = analysis_dir / "annotated_feature_cluster_heatmap.png"
    clustered_heatmap_metadata_path = analysis_dir / "annotated_feature_cluster_heatmap.json"
    clustered_heatmap = plot_annotated_feature_cluster_heatmap(
        X,
        selected_names,
        clustered_heatmap_path,
        clustered_heatmap_metadata_path,
        clinical_columns=[
            str(column)
            for column in X.columns
            if str(column).startswith("clinic__")
        ],
        fit_indices=descriptive_development_indices,
    )
    plot_feature_matrix(
        descriptive_development_matrix,
        selected_names,
        analysis_dir / "feature_matrix_heatmap.png",
    )
    lasso_path = ""
    lasso_path_table = ""
    lasso_cv_path = ""
    if binary:
        path_indices = np.asarray(train_indices if holdout_ready else development_positions)
        path_png = analysis_dir / "lasso_logistic_path.png"
        path_csv = analysis_dir / "lasso_logistic_path.csv"
        cv_png = analysis_dir / "lasso_logistic_cv.png"
        try:
            path_values = pipeline.named_steps["imputer"].transform(X.iloc[path_indices])
            path_values = pipeline.named_steps["variance"].transform(path_values)
            path_values = pipeline.named_steps["select"].transform(path_values)
            path_values = pipeline.named_steps["scale"].transform(path_values)
            if plot_logistic_lasso_path(
                path_values,
                y[path_indices],
                selected_names,
                c_grid,
                float(estimator.C),
                path_png,
                path_csv,
                colors,
                random_state=random_state,
            ):
                lasso_path = str(path_png)
                lasso_path_table = str(path_csv)
            if plot_logistic_penalty_validation(
                classification_penalty_table,
                float(estimator.C),
                cv_png,
                colors,
            ):
                lasso_cv_path = str(cv_png)
        except Exception:  # noqa: BLE001 - optional figures fail closed
            for optional_path in (path_png, path_csv, cv_png):
                try:
                    optional_path.unlink()
                except FileNotFoundError:
                    pass

    all_probabilities = pipeline.predict_proba(X)
    y_eval = y[evaluation_indices]
    y_eval_binary = (
        (y_eval == int(positive_class_index)).astype(int)
        if binary
        else None
    )
    decision_threshold = 0.5
    threshold_source = "predefined_0.5"
    if binary and holdout_ready:
        train_probabilities = pipeline.predict_proba(X.iloc[train_indices])[:, int(positive_class_index)]
        train_binary = (y[train_indices] == int(positive_class_index)).astype(int)
        train_fpr, train_tpr, train_thresholds = roc_curve(train_binary, train_probabilities)
        finite = np.isfinite(train_thresholds) & (train_thresholds > 0.0) & (train_thresholds < 1.0)
        if finite.any():
            candidates = np.where(finite)[0]
            best = int(candidates[np.argmax((train_tpr - train_fpr)[candidates])])
            decision_threshold = float(train_thresholds[best])
            threshold_source = "training_youden"
    if binary:
        predicted_eval = np.where(
            evaluation_probabilities[:, int(positive_class_index)] >= decision_threshold,
            int(positive_class_index),
            int(negative_class_index),
        )
        all_predicted = np.where(
            all_probabilities[:, int(positive_class_index)] >= decision_threshold,
            int(positive_class_index),
            int(negative_class_index),
        )
    else:
        predicted_eval = np.argmax(evaluation_probabilities, axis=1)
        all_predicted = np.argmax(all_probabilities, axis=1)
    split = np.array(["development"] * len(table), dtype=object)
    if holdout_ready:
        split[:] = "train"
        split[test_indices] = "test"
    apparent_predictions = pd.DataFrame(
        {
            ID_COLUMN: table[ID_COLUMN],
            "split": split,
            "target": y_raw,
            "predicted_class": encoder.inverse_transform(all_predicted),
        }
    )
    for class_index, class_label in enumerate(classes):
        apparent_predictions[f"prob_{class_label}"] = all_probabilities[:, class_index]
    if binary:
        apparent_predictions["positive_class"] = positive_class
        apparent_predictions["probability_positive"] = all_probabilities[:, int(positive_class_index)]
    apparent_prediction_path = analysis_dir / "final_model_apparent_predictions.csv"
    apparent_predictions.to_csv(apparent_prediction_path, index=False, encoding="utf-8-sig")

    evaluation_predictions = pd.DataFrame(
        {
            ID_COLUMN: table.iloc[evaluation_indices][ID_COLUMN].reset_index(drop=True),
            "split": ["test" if holdout_ready else "oof"] * len(evaluation_indices),
            "target": y_raw.iloc[evaluation_indices].reset_index(drop=True),
            "predicted_class": encoder.inverse_transform(predicted_eval),
        }
    )
    for class_index, class_label in enumerate(classes):
        evaluation_predictions[f"prob_{class_label}"] = evaluation_probabilities[:, class_index]
    if binary:
        evaluation_predictions["positive_class"] = positive_class
        evaluation_predictions["probability_positive"] = evaluation_probabilities[:, int(positive_class_index)]
    prediction_path = analysis_dir / "classification_predictions.csv"
    evaluation_predictions.to_csv(prediction_path, index=False, encoding="utf-8-sig")

    accuracy = float(accuracy_score(y_eval, predicted_eval))
    balanced_accuracy = float(balanced_accuracy_score(y_eval, predicted_eval))
    auc = None
    auc_ovr = None
    average_precision = None
    brier_score = None
    roc_path = analysis_dir / "roc_curve.png"
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(6.2, 4.8), dpi=180)
    roc_rows = []
    if binary:
        positive_probability = evaluation_probabilities[:, int(positive_class_index)]
        auc = float(roc_auc_score(y_eval_binary, positive_probability))
        fpr, tpr, roc_thresholds = roc_curve(y_eval_binary, positive_probability)
        roc_rows.extend(
            {
                "class": positive_class,
                "positiveClassSource": positive_class_source,
                "falsePositiveRate": float(false_positive),
                "truePositiveRate": float(true_positive),
                "threshold": float(threshold) if math.isfinite(float(threshold)) else None,
                "auc": auc,
                "evaluationCohort": "test" if holdout_ready else "oof",
            }
            for false_positive, true_positive, threshold in zip(fpr, tpr, roc_thresholds)
        )
        ax.plot(fpr, tpr, color=colors[0], linewidth=2.5, label=f"Validation AUC {auc:.3f}")
    else:
        y_binary = label_binarize(y_eval, classes=np.arange(len(classes)))
        auc_ovr = float(roc_auc_score(y_binary, evaluation_probabilities, average="weighted", multi_class="ovr"))
        for class_index, class_label in enumerate(classes):
            fpr, tpr, roc_thresholds = roc_curve(y_binary[:, class_index], evaluation_probabilities[:, class_index])
            roc_rows.extend(
                {
                    "class": class_label,
                    "falsePositiveRate": float(false_positive),
                    "truePositiveRate": float(true_positive),
                    "threshold": float(threshold) if math.isfinite(float(threshold)) else None,
                    "auc": float(roc_auc_score(y_binary[:, class_index], evaluation_probabilities[:, class_index])),
                    "evaluationCohort": "test" if holdout_ready else "oof",
                }
                for false_positive, true_positive, threshold in zip(fpr, tpr, roc_thresholds)
            )
            ax.plot(fpr, tpr, color=colors[class_index % len(colors)], linewidth=1.9, label=str(class_label))
    ax.plot([0, 1], [0, 1], color="#B8B6AF", linestyle="--", linewidth=1.2)
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    evaluation_cohort_label = "held-out" if holdout_ready else "out-of-fold"
    if binary:
        ax.set_title(
            "ROC for P(%s) · %s" % (positive_class, evaluation_cohort_label)
        )
    else:
        ax.set_title("Multiclass ROC · %s" % evaluation_cohort_label)
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(roc_path, bbox_inches="tight")
    plt.close(fig)
    pd.DataFrame(roc_rows).to_csv(roc_path.with_suffix(".csv"), index=False, encoding="utf-8-sig")

    confusion_order = (
        [int(negative_class_index), int(positive_class_index)]
        if binary
        else list(range(len(classes)))
    )
    confusion_labels = [classes[index] for index in confusion_order]
    confusion = confusion_matrix(y_eval, predicted_eval, labels=confusion_order)
    confusion_table = pd.DataFrame(
        confusion,
        index=confusion_labels,
        columns=confusion_labels,
    ).reset_index().rename(columns={"index": "actual"})
    confusion_path = analysis_dir / "confusion_matrix.png"
    confusion_table.to_csv(confusion_path.with_suffix(".csv"), index=False, encoding="utf-8-sig")
    fig, ax = plt.subplots(figsize=(5.2, 4.5), dpi=180)
    image = ax.imshow(confusion, cmap="Blues")
    for row_index in range(confusion.shape[0]):
        for column_index in range(confusion.shape[1]):
            ax.text(column_index, row_index, str(int(confusion[row_index, column_index])), ha="center", va="center")
    ax.set_xticks(range(len(confusion_labels)))
    ax.set_yticks(range(len(confusion_labels)))
    ax.set_xticklabels(confusion_labels)
    ax.set_yticklabels(confusion_labels)
    ax.set_xlabel("Predicted class")
    ax.set_ylabel("Actual class")
    ax.set_title("Confusion matrix at locked threshold")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(confusion_path, bbox_inches="tight")
    plt.close(fig)
    calibration_path = ""
    calibration_hl_path = ""
    calibration_hl_details: List[Dict[str, object]] = []
    dca_path = ""
    precision_recall_path = ""
    sensitivity = None
    specificity = None
    ppv = None
    npv = None
    if binary:
        tn, fp, fn, tp = confusion.ravel()
        sensitivity = float(tp / max(1, tp + fn))
        specificity = float(tn / max(1, tn + fp))
        ppv = float(tp / max(1, tp + fp))
        npv = float(tn / max(1, tn + fn))
        average_precision = float(average_precision_score(y_eval_binary, positive_probability))
        brier_score = float(brier_score_loss(y_eval_binary, positive_probability))
        precision_values, recall_values, pr_thresholds = precision_recall_curve(
            y_eval_binary,
            positive_probability,
        )
        pr_table = pd.DataFrame(
            {
                "recall": recall_values,
                "precision": precision_values,
                "threshold": list(pr_thresholds) + [None],
                "averagePrecision": [average_precision] * len(precision_values),
                "positiveClass": [positive_class] * len(precision_values),
                "evaluationCohort": ["test" if holdout_ready else "oof"] * len(precision_values),
            }
        )
        precision_recall_file = analysis_dir / "precision_recall_curve.png"
        pr_table.to_csv(precision_recall_file.with_suffix(".csv"), index=False, encoding="utf-8-sig")
        fig, ax = plt.subplots(figsize=(5.8, 4.4), dpi=180)
        ax.plot(recall_values, precision_values, color=colors[3 % len(colors)], linewidth=2.2)
        ax.set_xlabel("Recall")
        ax.set_ylabel("Precision")
        ax.set_title(
            "Precision-recall for P(%s) · %s (AP %.3f)"
            % (positive_class, evaluation_cohort_label, average_precision)
        )
        ax.grid(color="#E9E4DA", linewidth=0.8)
        fig.tight_layout()
        fig.savefig(precision_recall_file, bbox_inches="tight")
        plt.close(fig)
        precision_recall_path = str(precision_recall_file)
        if holdout_ready:
            calibration_cohorts = [
                (
                    "development_apparent",
                    (y[train_indices] == int(positive_class_index)).astype(int),
                    all_probabilities[train_indices, int(positive_class_index)],
                ),
                (
                    "locked_validation",
                    y_eval_binary,
                    positive_probability,
                ),
            ]
        else:
            calibration_cohorts = [
                (
                    "out_of_fold_exploratory",
                    y_eval_binary,
                    positive_probability,
                )
            ]
        calibration_tables = []
        for cohort_name, cohort_y, cohort_probability in calibration_cohorts:
            grouped = calibration_groups(cohort_y, cohort_probability, cohort_name)
            if grouped.empty:
                continue
            grouped["positiveClass"] = positive_class
            grouped["modelFitScope"] = (
                "development_only"
                if holdout_ready
                else "fold_local_out_of_fold"
            )
            calibration_tables.append(grouped)
            hl_result = hosmer_lemeshow_test(grouped)
            hl_result.update(
                {
                    "cohort": cohort_name,
                    "samples": int(len(cohort_y)),
                    "positiveClass": positive_class,
                    "modelFitScope": (
                        "development_only"
                        if holdout_ready
                        else "fold_local_out_of_fold"
                    ),
                }
            )
            calibration_hl_details.append(hl_result)
        if calibration_tables:
            calibration_table = pd.concat(calibration_tables, ignore_index=True)
            calibration_file = analysis_dir / "calibration_curve.png"
            calibration_table.to_csv(
                calibration_file.with_suffix(".csv"),
                index=False,
                encoding="utf-8-sig",
            )
            calibration_hl_file = analysis_dir / "calibration_hosmer_lemeshow.csv"
            pd.DataFrame(calibration_hl_details).to_csv(
                calibration_hl_file,
                index=False,
                encoding="utf-8-sig",
            )
            fig, axes = plt.subplots(
                1,
                len(calibration_tables),
                figsize=(6.0 * len(calibration_tables), 4.7),
                dpi=180,
                squeeze=False,
                sharex=True,
                sharey=True,
            )
            for ax, grouped, hl_result in zip(
                axes.ravel(),
                calibration_tables,
                calibration_hl_details,
            ):
                ax.plot([0, 1], [0, 1], color="#B8B6AF", linestyle="--", linewidth=1.2)
                ax.plot(
                    grouped["meanPredictedProbability"],
                    grouped["observedFrequency"],
                    marker="o",
                    color=colors[2],
                    linewidth=2.2,
                )
                p_value = hl_result.get("pValue")
                hl_label = (
                    "HL χ²=%.3f, df=%d, p=%.3g"
                    % (
                        float(hl_result["statistic"]),
                        int(hl_result["degreesOfFreedom"]),
                        float(p_value),
                    )
                    if hl_result.get("status") == "estimated"
                    else "HL not estimable"
                )
                cohort_name = str(grouped["cohort"].iloc[0])
                ax.set_xlabel("Predicted probability")
                ax.set_ylabel("Observed frequency")
                ax.set_title("%s\n%s" % (cohort_name.replace("_", " ").title(), hl_label))
                ax.grid(color="#E9E4DA", linewidth=0.8)
            fig.suptitle(
                "Calibration of P(%s); HL is compatibility-only"
                % positive_class
            )
            fig.tight_layout()
            fig.savefig(calibration_file, bbox_inches="tight")
            plt.close(fig)
            calibration_path = str(calibration_file)
            calibration_hl_path = str(calibration_hl_file)
        dca_file = analysis_dir / "decision_curve.png"
        plot_decision_curve(
            y_eval_binary,
            positive_probability,
            dca_file,
            colors,
            curve_metadata={
                "positiveClass": positive_class,
                "positiveClassSource": positive_class_source,
                "evaluationCohort": "test" if holdout_ready else "oof",
                "validationMode": validation_mode,
                # The DCA threshold column is the plotted threshold-probability
                # grid.  Keep the separately locked operating threshold beside
                # it so downstream readers cannot confuse the two concepts.
                "curveThresholdRole": "dca_threshold_probability_grid",
                "classificationDecisionThreshold": decision_threshold,
                "classificationThresholdSource": threshold_source,
                "thresholdTargetClass": positive_class,
            },
            title="Decision curve for P(%s) · %s"
            % (positive_class, evaluation_cohort_label),
        )
        dca_path = str(dca_file)

    nomogram_path = ""
    if binary:
        try:
            coefficient_vector = np.asarray(estimator.coef_)[0]
            linear_intercept = float(np.asarray(estimator.intercept_).reshape(-1)[0])
            if int(positive_class_index) == 0:
                coefficient_vector = -coefficient_vector
                linear_intercept = -linear_intercept
            transformed = X
            for step_name in ("imputer", "variance", "select", "scale"):
                transformed = pipeline.named_steps[step_name].transform(transformed)
            scaled_selected = pd.DataFrame(np.asarray(transformed), columns=selected_names, index=X.index)
            nomogram_coefficients = pd.DataFrame({"feature": selected_names, "coefficient": coefficient_vector})
            nomogram_file = analysis_dir / "nomogram.png"
            development_indices = np.asarray(
                train_indices if holdout_ready else development_positions,
                dtype=int,
            )
            if plot_nomogram(
                coefficients_df=nomogram_coefficients,
                scaled_values=scaled_selected.iloc[development_indices],
                raw_values=X.iloc[development_indices],
                linear_intercept=linear_intercept,
                output_path=nomogram_file,
                colors=colors,
                title=_nomogram_title(experiment_id),
                risk_label=f"P({positive_class})",
            ):
                nomogram_path = str(nomogram_file)
        except Exception:  # noqa: BLE001
            # A nomogram is a supporting visual; never let it abort the core model.
            nomogram_path = ""

    emit_progress(4, "核心图")

    shap_path = ""
    shap_waterfall_path = ""
    shap_waterfall_table_path = ""
    shap_force_path = ""
    shap_force_table_path = ""
    shap_background_scope = ""
    shap_explanation_cohort = ""
    shap_selection_rule = ""
    if binary:
        try:
            shap_coefficients = np.asarray(estimator.coef_)[0]
            shap_intercept = float(np.asarray(estimator.intercept_).reshape(-1)[0])
            if int(positive_class_index) == 0:
                shap_coefficients = -shap_coefficients
                shap_intercept = -shap_intercept
            shap_transformed = X
            for step_name in ("imputer", "variance", "select", "scale"):
                shap_transformed = pipeline.named_steps[step_name].transform(shap_transformed)
            shap_scaled = pd.DataFrame(np.asarray(shap_transformed), columns=selected_names, index=X.index)
            coefficient_map = {str(name): float(value) for name, value in zip(selected_names, shap_coefficients)}
            background_indices = np.asarray(
                train_indices if holdout_ready else development_positions,
                dtype=int,
            )
            explanation_indices = np.asarray(
                test_indices if holdout_ready else np.arange(len(X)),
                dtype=int,
            )
            background_scaled = shap_scaled.iloc[background_indices].copy()
            explanation_scaled = shap_scaled.iloc[explanation_indices].copy()
            shap_frame = compute_linear_shap(
                explanation_scaled,
                coefficient_map,
                background_values=background_scaled,
            )
            if not shap_frame.empty:
                shap_evidence = shap_frame.copy()
                shap_evidence.insert(
                    0,
                    "rowIndex",
                    list(range(len(shap_evidence))),
                )
                shap_evidence.insert(
                    0,
                    ID_COLUMN,
                    table.loc[shap_evidence.index, ID_COLUMN].astype(str).values,
                )
                shap_evidence.to_csv(
                    analysis_dir / "shap_values.csv",
                    index=False,
                    encoding="utf-8-sig",
                )
                shap_file = analysis_dir / "shap_summary.png"
                shap_explanation_cohort = (
                    "locked_validation"
                    if holdout_ready
                    else "development_apparent_exploratory"
                )
                shap_background_scope = (
                    "development_only"
                    if holdout_ready
                    else "development_cohort_no_holdout"
                )
                if plot_shap_summary(
                    shap_frame,
                    explanation_scaled,
                    shap_file,
                    colors,
                    title=(
                        "SHAP summary (logit; %s; development background)"
                        % shap_explanation_cohort.replace("_", " ")
                    ),
                ):
                    shap_path = str(shap_file)
                explanation_probability = all_probabilities[
                    explanation_indices,
                    int(positive_class_index),
                ]
                median_probability = float(np.median(explanation_probability))
                representative_position = int(
                    np.argmin(np.abs(explanation_probability - median_probability))
                )
                representative_shap = shap_frame.iloc[representative_position]
                shap_selection_rule = (
                    "%s_probability_nearest_cohort_median_no_identifier"
                    % shap_explanation_cohort
                )
                background_means = background_scaled[selected_names].mean(axis=0)
                base_logit = float(
                    shap_intercept
                    + sum(
                        float(coefficient_map[name]) * float(background_means[name])
                        for name in selected_names
                    )
                )
                final_logit = float(base_logit + representative_shap.sum())
                final_probability = float(
                    1.0
                    / (
                        1.0
                        + math.exp(
                            -max(-700.0, min(700.0, final_logit))
                        )
                    )
                )
                contribution_table = pd.DataFrame(
                    {
                        "feature": [str(name) for name in representative_shap.index],
                        "contribution": [float(value) for value in representative_shap.values],
                    }
                )
                contribution_table["absoluteContribution"] = contribution_table[
                    "contribution"
                ].abs()
                contribution_table = contribution_table.sort_values(
                    ["absoluteContribution", "feature"],
                    ascending=[False, True],
                ).reset_index(drop=True)
                contribution_table.insert(0, "rank", np.arange(1, len(contribution_table) + 1))
                contribution_table["baseValue"] = base_logit
                contribution_table["finalLogit"] = final_logit
                contribution_table["finalProbability"] = final_probability
                contribution_table["explanationCohort"] = shap_explanation_cohort
                contribution_table["selectionRule"] = shap_selection_rule
                contribution_table["patientIdentifierExported"] = False
                contribution_table["backgroundScope"] = shap_background_scope
                waterfall_file = analysis_dir / "shap_waterfall.png"
                if plot_shap_waterfall(
                    representative_shap,
                    base_logit,
                    waterfall_file,
                    colors,
                    title="Anonymous representative-case SHAP waterfall",
                    selection_rule=shap_selection_rule,
                ):
                    waterfall_table_file = analysis_dir / "shap_waterfall.csv"
                    contribution_table.to_csv(
                        waterfall_table_file,
                        index=False,
                        encoding="utf-8-sig",
                    )
                    shap_waterfall_path = str(waterfall_file)
                    shap_waterfall_table_path = str(waterfall_table_file)
                force_file = analysis_dir / "shap_force.png"
                if plot_shap_force(
                    representative_shap,
                    base_logit,
                    force_file,
                    colors,
                    title="Anonymous linear-model SHAP force plot",
                    selection_rule=shap_selection_rule,
                ):
                    force_table_file = analysis_dir / "shap_force.csv"
                    contribution_table.to_csv(
                        force_table_file,
                        index=False,
                        encoding="utf-8-sig",
                    )
                    shap_force_path = str(force_file)
                    shap_force_table_path = str(force_table_file)
        except Exception:  # noqa: BLE001
            shap_path = ""
            shap_waterfall_path = ""
            shap_waterfall_table_path = ""
            shap_force_path = ""
            shap_force_table_path = ""

    model_comparison_path = ""
    model_comparison_table_path = ""
    model_comparison_delong_path = ""
    model_comparison_calibration_path = ""
    model_comparison_calibration_table_path = ""
    model_comparison_dca_path = ""
    model_comparison_dca_table_path = ""
    model_comparison_prediction_path = ""
    model_comparison_bootstrap_path = ""
    model_comparison_validation_mode = ""
    model_comparison_roc_path = ""
    model_comparison_delong_path = ""
    radiomics_score_distribution_path = ""
    radiomics_score_formula_path = ""
    radiomics_score_formula_sha256 = ""
    radiomics_validation_probability_path = ""
    modality_validation_probability_path = ""
    model_comparison_evidence_role = ""
    model_comparison_auc_ci_method = ""
    model_comparison_delong_scope = ""
    radiomics_score_penalty_selection = ""
    radiomics_score_fixed_c = None
    radiomics_score_fixed_c_role = ""
    radiomics_score_model_role = ""
    if binary and holdout_ready:
        try:
            comparison = compare_models_classification(
                X,
                (y == int(positive_class_index)).astype(int),
                analysis_dir,
                colors,
                train_indices,
                test_indices,
                random_state=random_state,
                modality_label=modality_label,
                modality_slug=modality_slug,
                negative_class_label=negative_class,
                positive_class_label=positive_class,
                folds=int(validation_config.get("outerFolds", 5) or 5),
                bootstrap_iterations=int(
                    validation_config.get("bootstrapIterations", 500) or 500
                ),
                sample_ids=table[ID_COLUMN].tolist(),
                positive_class=positive_class,
                positive_class_source=positive_class_source,
                negative_class=negative_class,
                experiment_id=experiment_id,
            )
            if comparison:
                model_comparison_path = str(comparison.get("figurePath", "") or "")
                model_comparison_table_path = str(comparison.get("tablePath", "") or "")
                model_comparison_calibration_path = str(
                    comparison.get("calibrationPath", "") or ""
                )
                model_comparison_calibration_table_path = str(
                    comparison.get("calibrationTablePath", "") or ""
                )
                model_comparison_dca_path = str(
                    comparison.get("dcaPath", "") or ""
                )
                model_comparison_dca_table_path = str(
                    comparison.get("dcaTablePath", "") or ""
                )
                model_comparison_prediction_path = str(
                    comparison.get("predictionPath", "") or ""
                )
                model_comparison_bootstrap_path = str(
                    comparison.get("bootstrapPath", "") or ""
                )
                model_comparison_validation_mode = str(
                    comparison.get("validationMode", "") or ""
                )
                model_comparison_roc_path = str(
                    comparison.get("rocTablePath", "") or ""
                )
                model_comparison_delong_path = str(comparison.get("delongPath", "") or "")
                radiomics_score_distribution_path = str(
                    comparison.get("radiomicsScoreDistributionPath", "") or ""
                )
                radiomics_score_formula_path = str(
                    comparison.get("radiomicsScoreFormulaPath", "") or ""
                )
                radiomics_score_formula_sha256 = str(
                    comparison.get("radiomicsScoreFormulaSha256", "") or ""
                )
                modality_validation_probability_path = str(
                    comparison.get("modalityScoreDistributionPath", "") or ""
                )
                radiomics_validation_probability_path = (
                    modality_validation_probability_path
                    if modality_slug == "radiomics"
                    else ""
                )
                model_comparison_evidence_role = str(
                    comparison.get("evidenceRole", "") or ""
                )
                model_comparison_auc_ci_method = str(
                    comparison.get("aucCiMethod", "") or ""
                )
                model_comparison_delong_scope = str(
                    comparison.get("delongInferenceScope", "") or ""
                )
                radiomics_score_penalty_selection = str(
                    comparison.get("radiomicsScorePenaltySelection", "") or ""
                )
                radiomics_score_fixed_c = comparison.get("radiomicsScoreFixedC")
                radiomics_score_fixed_c_role = str(
                    comparison.get("radiomicsScoreFixedCRole", "") or ""
                )
                radiomics_score_model_role = str(
                    comparison.get("radiomicsScoreModelRole", "") or ""
                )
        except Exception:  # noqa: BLE001
            model_comparison_path = ""
            model_comparison_roc_path = ""
            model_comparison_delong_path = ""
            radiomics_score_distribution_path = ""
            radiomics_score_formula_path = ""
            radiomics_score_formula_sha256 = ""
            radiomics_validation_probability_path = ""
            modality_validation_probability_path = ""
            model_comparison_evidence_role = ""
            model_comparison_auc_ci_method = ""
            model_comparison_delong_scope = ""
            radiomics_score_penalty_selection = ""
            radiomics_score_fixed_c = None
            radiomics_score_fixed_c_role = ""
            radiomics_score_model_role = ""
            model_comparison_table_path = ""
            model_comparison_delong_path = ""
            model_comparison_calibration_path = ""
            model_comparison_calibration_table_path = ""
            model_comparison_dca_path = ""
            model_comparison_dca_table_path = ""
            model_comparison_prediction_path = ""
            model_comparison_bootstrap_path = ""
            model_comparison_validation_mode = ""

    table_one_path = ""
    try:
        table_one_result = build_and_render_table_one(table, split, analysis_dir, colors)
        table_one_path = str(table_one_result.get("figurePath", "")) if table_one_result else ""
    except Exception:  # noqa: BLE001
        table_one_path = ""

    cohort_flow_path = ""
    try:
        cohort_stages = build_cohort_stages(
            manifest,
            len(table),
            len(train_indices) if holdout_ready else 0,
            len(test_indices) if holdout_ready else 0,
        )
        cohort_flow_file = analysis_dir / "cohort_flow.png"
        if plot_cohort_flow(cohort_stages, cohort_flow_file, colors):
            cohort_flow_path = str(cohort_flow_file)
    except Exception:  # noqa: BLE001
        cohort_flow_path = ""

    emit_progress(5, "解释/比较")

    model_path = analysis_dir / "classifier.pkl"
    development_indices = train_indices if holdout_ready else np.arange(len(table))
    validation_indices = test_indices if holdout_ready else np.arange(len(table))
    development_counts_encoded = pd.Series(y[development_indices]).value_counts()
    validation_counts_encoded = pd.Series(y[validation_indices]).value_counts()
    development_class_counts = {
        classes[index]: int(development_counts_encoded.get(index, 0))
        for index in range(len(classes))
    }
    validation_class_counts = {
        classes[index]: int(validation_counts_encoded.get(index, 0))
        for index in range(len(classes))
    }
    joblib.dump(
        {
            "schema": "huangsir.radiomics.classifier.v1",
            "pipeline": pipeline,
            "featureColumns": list(X.columns),
            "classes": classes,
            "positiveClass": positive_class if binary else "",
            "positiveClassIndex": int(positive_class_index) if binary else None,
            "positiveClassSource": positive_class_source,
            "negativeClass": negative_class if binary else "",
            "targetColumn": target_col,
            "validationMode": validation_mode,
            "decisionThreshold": decision_threshold if binary else None,
            "thresholdTargetClass": positive_class if binary else "",
        },
        model_path,
    )
    if binary and holdout_ready:
        research_readiness = "internal_validation"
        formal_validation_eligible = None
        readiness_gates: List[str] = []
        readiness_warnings: List[str] = []
    elif binary:
        # OOF estimates remain useful for debugging and early research, but the
        # small-cohort fallback has no independent holdout and does not perform
        # fold-local hyperparameter selection.  Never let a technically valid
        # OOF ROC/calibration plot promote such a run to formal validation.
        research_readiness = "exploratory_only"
        formal_validation_eligible = False
        readiness_gates = ["classification_small_cohort_oof_only"]
        readiness_warnings = [
            "分类样本不足以形成预设的分层留出与内层调参；OOF 结果仅作探索，不能作为正式验证证据。"
        ]
    else:
        research_readiness = "exploratory_multiclass"
        formal_validation_eligible = False
        readiness_gates = ["multiclass_validation_not_formalized"]
        readiness_warnings = [
            "多分类路线尚未形成完整的正类、阈值、校准与临床效用正式验证契约。"
        ]

    selected_c = float(getattr(estimator, "C", 1.0))
    modeling_methods = {
        "schema": "huangsir.radiomics.classification_methods.v1",
        "estimator": "LogisticRegression",
        "penalty": "l1",
        "selectedC": selected_c,
        "cCandidates": [float(value) for value in c_grid],
        "cSelection": (
            "development_only_inner_grid_search"
            if holdout_ready
            else "prespecified_fixed_C_small_sample_oof"
        ),
        "imputer": "SimpleImputer(strategy=median)",
        "imputerFitScope": "development_only" if holdout_ready else "fold_local_oof_then_all_development",
        "varianceFilter": "VarianceThreshold(threshold=0.0)",
        "featureSelector": "SelectKBest(score_func=f_classif)",
        "featureSelectorK": int(getattr(selector, "k", len(selected_names))),
        "scaler": "StandardScaler",
        "solver": str(getattr(estimator, "solver", "liblinear")),
        "classWeight": str(getattr(estimator, "class_weight", "balanced")),
        "multiClass": str(getattr(estimator, "multi_class", "ovr")),
        "maximumIterations": int(getattr(estimator, "max_iter", 5000)),
        "splitStrategy": validation_mode,
        "testFraction": float(test_fraction),
        "randomSeed": int(random_state),
        "innerFoldsRequested": int(inner_folds),
        "innerFoldsEffective": int(effective_inner_folds),
        "preprocessingScope": (
            "inner_training_fold" if holdout_ready else "fold_local_oof"
        ),
    }

    external_validation: Dict[str, object] = {"status": "not_applicable", "mode": cohort_mode}
    if cohort_mode == "center_holdout":
        try:
            external_validation = external_classification_evaluation(
                all_probabilities,
                y,
                external_positions,
                classes,
                binary,
                positive_class_index,
                decision_threshold,
                cohort,
                analysis_dir,
                colors,
            )
        except Exception as exc:  # noqa: BLE001
            external_validation = {"status": "error", "mode": cohort_mode, "message": str(exc)}
    cohort_split_summary = {
        key: cohort[key]
        for key in (
            "mode",
            "developmentCenter",
            "externalCenters",
            "centerCounts",
            "developmentSamples",
            "externalSamples",
            "note",
            "warnings",
        )
        if key in cohort
    }

    metrics: Dict[str, object] = {
        "task": "classification",
        "target": target_col,
        "targetColumn": target_col,
        "classes": classes,
        "samples": int(len(table)),
        "classCounts": {classes[int(key)]: int(value) for key, value in class_counts.items()},
        "developmentClassCounts": development_class_counts,
        "validationClassCounts": validation_class_counts,
        "positiveClass": positive_class if binary else None,
        "negativeClass": negative_class if binary else None,
        "positiveClassIndex": int(positive_class_index) if binary else None,
        "positiveClassSource": positive_class_source,
        "selectedFeatures": int(len(selected)),
        "modelStatus": "l1_logistic_regression",
        "validationMode": validation_mode,
        "effectiveInnerFolds": int(effective_inner_folds),
        "selectedC": selected_c,
        "modelingMethods": modeling_methods,
        "innerPreprocessingScope": (
            "inner_training_fold" if holdout_ready else "not_applicable_fixed_oof_model"
        ),
        "modelingParallelism": grid_search_parallelism,
        "gridSearchWorkerCount": int(grid_search_parallelism["workerCount"]),
        "gridSearchBackend": str(grid_search_parallelism["backend"]),
        "gridSearchScope": str(grid_search_parallelism["scope"]),
        "gridSearchParallelismUsed": bool(grid_search_parallelism["used"]),
        "penaltyValidationPath": classification_penalty_path,
        "lassoCoefficientPath": lasso_path,
        "lassoCoefficientTablePath": lasso_path_table,
        "lassoCrossValidationPath": lasso_cv_path,
        "holdoutFallbackReason": holdout_fallback_reason,
        "cohortSplitMode": cohort_mode,
        "cohortSplit": cohort_split_summary,
        "externalValidation": external_validation,
        "externalValidationRocPath": str(external_validation.get("rocPath", "") or ""),
        "validationSamples": int(len(evaluation_indices)),
        "accuracy": accuracy,
        "balancedAccuracy": balanced_accuracy,
        "sensitivity": sensitivity,
        "specificity": specificity,
        "ppv": ppv,
        "npv": npv,
        "auc": auc,
        "aucOvR": auc_ovr,
        "averagePrecision": average_precision,
        "brierScore": brier_score,
        "decisionThreshold": decision_threshold if binary else None,
        "thresholdSource": threshold_source if binary else "not_applicable_multiclass",
        "thresholdTargetClass": positive_class if binary else None,
        "researchReadiness": research_readiness,
        "formalValidationEligible": formal_validation_eligible,
        "readinessGate": readiness_gates[0] if readiness_gates else "",
        "readinessGates": readiness_gates,
        "readinessWarnings": readiness_warnings,
        "featureEngineering": feature_meta,
        "selectedFeaturesPath": str(selected_path),
        "annotatedFeatureClusterPath": (
            str(clustered_heatmap_path)
            if bool(clustered_heatmap.get("ok", False))
            else ""
        ),
        "annotatedFeatureClusterMetadataPath": str(
            clustered_heatmap_metadata_path
        ),
        "predictionPath": str(prediction_path),
        "evaluationPredictionPath": str(prediction_path),
        "apparentPredictionPath": str(apparent_prediction_path),
        "modelPath": str(model_path),
        "nomogramPath": nomogram_path,
        "shapSummaryPath": shap_path,
        "shapWaterfallPath": shap_waterfall_path,
        "shapWaterfallTablePath": shap_waterfall_table_path,
        "shapForcePath": shap_force_path,
        "shapForceTablePath": shap_force_table_path,
        "shapBackgroundScope": shap_background_scope,
        "shapExplanationCohort": shap_explanation_cohort,
        "shapAnonymousSelectionRule": shap_selection_rule,
        "modelComparisonPath": model_comparison_path,
        "modelComparisonTablePath": model_comparison_table_path,
        "modelComparisonDelongPath": model_comparison_delong_path,
        "modelComparisonCalibrationPath": model_comparison_calibration_path,
        "modelComparisonCalibrationTablePath": model_comparison_calibration_table_path,
        "modelComparisonDcaPath": model_comparison_dca_path,
        "modelComparisonDcaTablePath": model_comparison_dca_table_path,
        "modelComparisonDecisionCurvePath": model_comparison_dca_path,
        "modelComparisonDecisionCurveTablePath": model_comparison_dca_table_path,
        "modelComparisonPredictionPath": model_comparison_prediction_path,
        "modelComparisonBootstrapPath": model_comparison_bootstrap_path,
        "modelComparisonValidationMode": model_comparison_validation_mode,
        "modelComparisonRocPath": model_comparison_roc_path,
        "modelComparisonDelongPath": model_comparison_delong_path,
        "radiomicsScoreDistributionPath": radiomics_score_distribution_path,
        "radiomicsScoreFormulaPath": radiomics_score_formula_path,
        "radiomicsScoreFormulaSha256": radiomics_score_formula_sha256,
        "radiomicsValidationProbabilityPath": radiomics_validation_probability_path,
        "modelComparisonEvidenceRole": model_comparison_evidence_role,
        "modelComparisonAucCiMethod": model_comparison_auc_ci_method,
        "modelComparisonDelongScope": model_comparison_delong_scope,
        "radiomicsScorePenaltySelection": radiomics_score_penalty_selection,
        "radiomicsScoreFixedC": radiomics_score_fixed_c,
        "radiomicsScoreFixedCRole": radiomics_score_fixed_c_role,
        "radiomicsScoreModelRole": radiomics_score_model_role,
        "modalityValidationProbabilityPath": modality_validation_probability_path,
        "modelFigureModalityLabel": modality_label,
        "modelFigureLabelContract": "huangsir.modality_label.v1",
        "tableOnePath": table_one_path,
        "cohortFlowPath": cohort_flow_path,
        "rocPath": str(roc_path),
        "precisionRecallPath": precision_recall_path,
        "confusionMatrixPath": str(confusion_path),
        "calibrationPath": calibration_path,
        "calibrationHosmerLemeshowPath": calibration_hl_path,
        "calibrationHosmerLemeshowDetails": calibration_hl_details,
        "calibrationHosmerLemeshowRole": "compatibility_only_not_primary_calibration_evidence",
        "calibrationHosmerLemeshowAdequacyRule": "no_expected_cell_below_1_and_at_most_20_percent_below_5",
        "decisionCurvePath": dca_path,
        "decisionCurveThresholdGrid": "0.05-0.90_exploratory_not_preregistered_clinical_range",
    }
    report_path = analysis_dir / "analysis_report.xlsx"
    save_excel_report(
        report_path,
        metrics,
        {
            "Selected Features": selected,
            "Evaluation Predictions": evaluation_predictions,
            "Apparent Predictions": apparent_predictions,
            "Confusion": confusion_table,
        },
    )
    metrics["reportPath"] = str(report_path)
    emit_progress(6, "验证")
    return metrics


def concordance_components_fast(times, events, risks) -> Tuple[float, float]:
    import numpy as np

    times = np.asarray(times).astype(float)
    events = np.asarray(events).astype(float)
    risks = np.asarray(risks).astype(float)
    permissible = 0.0
    concordant = 0.0
    for i in range(len(times)):
        for j in range(i + 1, len(times)):
            if times[i] == times[j]:
                continue
            if times[i] < times[j] and events[i] > 0:
                permissible += 1.0
                concordant += 1.0 if risks[i] > risks[j] else 0.5 if risks[i] == risks[j] else 0.0
            elif times[j] < times[i] and events[j] > 0:
                permissible += 1.0
                concordant += 1.0 if risks[j] > risks[i] else 0.5 if risks[i] == risks[j] else 0.0
    return float(concordant), float(permissible)


def concordance_index_fast(times, events, risks) -> float:
    concordant, permissible = concordance_components_fast(times, events, risks)
    return float(concordant / permissible) if permissible else 0.5


def rank_survival_features(X: pd.DataFrame, times: pd.Series, events: pd.Series, limit: int) -> pd.DataFrame:
    import numpy as np

    scores = []
    for column in X.columns:
        values = pd.to_numeric(X[column], errors="coerce")
        median = float(values.median()) if values.notna().any() else 0.0
        risk = values.fillna(median).astype(float).values
        c_index = concordance_index_fast(times, events, risk)
        score = abs(c_index - 0.5) * 2.0
        if not math.isfinite(score):
            score = 0.0
        scores.append({"feature": str(column), "score": float(score), "univariateCIndex": float(c_index)})
    return pd.DataFrame(scores).sort_values(["score", "feature"], ascending=[False, True]).head(limit).reset_index(drop=True)


def standardize_frames(X_train: pd.DataFrame, X_all: pd.DataFrame, columns: Sequence[str]):
    import numpy as np

    train = X_train[list(columns)].copy()
    all_values = X_all[list(columns)].copy()
    medians = train.median(numeric_only=True).fillna(0.0)
    train = train.fillna(medians).fillna(0.0)
    all_values = all_values.fillna(medians).fillna(0.0)
    means = train.mean()
    stds = train.std(ddof=0).replace(0.0, 1.0).fillna(1.0)
    train_scaled = (train - means) / stds
    all_scaled = (all_values - means) / stds
    return train_scaled.replace([np.inf, -np.inf], 0.0), all_scaled.replace([np.inf, -np.inf], 0.0), medians, means, stds


def fit_penalized_cox(frame: pd.DataFrame, time_col: str, event_col: str, penalties: Sequence[float]):
    ensure_lifelines_formulaic_compatibility()
    try:
        from lifelines import CoxPHFitter
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("真实 Cox 建模需要 lifelines，请重新运行一键部署环境。") from exc
    last_error = None
    for penalizer in penalties:
        try:
            model = CoxPHFitter(penalizer=float(penalizer), l1_ratio=1.0)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model.fit(frame, duration_col=time_col, event_col=event_col, show_progress=False)
            return model, float(penalizer)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise PipelineInputError(f"惩罚 Cox 模型未能收敛：{last_error}")


def choose_cox_penalty(
    X_train: pd.DataFrame,
    times: pd.Series,
    events: pd.Series,
    candidates: Optional[Sequence[float]] = None,
    random_state: int = RANDOM_STATE,
    max_folds: int = 5,
    prefilter_limit: Optional[int] = None,
) -> Tuple[float, pd.DataFrame]:
    import numpy as np
    from sklearn.model_selection import StratifiedKFold

    candidates = [float(value) for value in (candidates or [0.01, 0.03, 0.1, 0.3, 1.0])]
    event_count = int((events > 0).sum())
    censor_count = int((events <= 0).sum())
    if len(X_train) < 30 or min(event_count, censor_count) < 5:
        fallback = min(candidates, key=lambda value: abs(math.log10(value) - math.log10(0.3)))
        return fallback, pd.DataFrame(
            {
                "penalizer": candidates,
                "meanCIndex": [np.nan] * len(candidates),
                "validFolds": [0] * len(candidates),
                "preprocessingScope": ["not_estimable"] * len(candidates),
            }
        )
    folds = min(max(2, int(max_folds)), event_count, censor_count)
    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=random_state)
    rows = []
    for penalty in candidates:
        fold_scores = []
        for train_index, valid_index in splitter.split(X_train, events.astype(int)):
            fold_train_raw = X_train.iloc[train_index].reset_index(drop=True)
            fold_valid_raw = X_train.iloc[valid_index].reset_index(drop=True)
            fold_times = times.iloc[train_index].reset_index(drop=True)
            fold_events = events.iloc[train_index].reset_index(drop=True)
            fold_limit = min(
                int(prefilter_limit or X_train.shape[1]),
                int(fold_train_raw.shape[1]),
            )
            fold_ranking = rank_survival_features(
                fold_train_raw,
                fold_times,
                fold_events,
                fold_limit,
            )
            fold_names = [str(value) for value in fold_ranking["feature"].tolist()]
            if not fold_names:
                continue
            fold_train, fold_valid, _, _, _ = standardize_frames(
                fold_train_raw,
                fold_valid_raw,
                fold_names,
            )
            fit_frame = fold_train.reset_index(drop=True).copy()
            fit_frame["__time"] = times.iloc[train_index].values
            fit_frame["__event"] = events.iloc[train_index].values
            try:
                model, _ = fit_penalized_cox(fit_frame, "__time", "__event", [penalty])
                risk = model.predict_partial_hazard(
                    fold_valid.reset_index(drop=True)
                ).values.reshape(-1)
                score = concordance_index_fast(times.iloc[valid_index], events.iloc[valid_index], risk)
                fold_scores.append(score)
            except PipelineInputError:
                continue
        rows.append(
            {
                "penalizer": penalty,
                "meanCIndex": float(np.mean(fold_scores)) if fold_scores else np.nan,
                "validFolds": int(len(fold_scores)),
                "preprocessingScope": "inner_training_fold",
            }
        )
    table = pd.DataFrame(rows)
    valid = table.dropna(subset=["meanCIndex"])
    if valid.empty:
        fallback = min(candidates, key=lambda value: abs(math.log10(value) - math.log10(0.3)))
        return fallback, table
    best = valid.sort_values(["meanCIndex", "penalizer"], ascending=[False, True]).iloc[0]
    return float(best["penalizer"]), table


def plot_cox_forest(coefficients: pd.DataFrame, output_path: Path, colors: Sequence[str]) -> None:
    import numpy as np

    if coefficients.empty:
        return
    data = coefficients.head(MAX_REPORTED_FEATURES).sort_values("hazardRatio", ascending=True).copy()
    y = np.arange(len(data))
    lower_error = np.maximum(0.0, data["hazardRatio"].values - data["ciLower"].values)
    upper_error = np.maximum(0.0, data["ciUpper"].values - data["hazardRatio"].values)
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(8.2, max(3.6, 0.38 * len(data) + 1.5)), dpi=180)
    ax.errorbar(data["hazardRatio"], y, xerr=[lower_error, upper_error], fmt="o", color=colors[0], ecolor=colors[1], capsize=3)
    ax.axvline(1.0, color="#8C8C86", linestyle="--", linewidth=1.1)
    ax.set_yticks(y)
    ax.set_yticklabels([compact_feature_label(item, 42) for item in data["feature"]], fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("Hazard ratio (95% CI)")
    ax.set_title("Penalized Cox forest plot")
    ax.grid(axis="x", color="#E9E4DA", linewidth=0.8)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def plot_cox_path(
    X_train: pd.DataFrame,
    times: pd.Series,
    events: pd.Series,
    output_path: Path,
    table_path: Path,
    colors: Sequence[str],
    penalties: Optional[Sequence[float]] = None,
    selected_penalty: Optional[float] = None,
) -> bool:
    """Export and plot the real development-only LASSO-Cox path."""

    import numpy as np

    penalties = [float(value) for value in (penalties or [0.01, 0.03, 0.1, 0.3, 1.0])]
    rows = []
    frame = X_train.copy()
    frame["__time"] = times.values
    frame["__event"] = events.values
    for penalty in penalties:
        try:
            model, _ = fit_penalized_cox(frame, "__time", "__event", [penalty])
            for feature, coefficient in model.params_.items():
                rows.append(
                    {
                        "penalizer": penalty,
                        "lambda": penalty,
                        "log10Lambda": math.log10(penalty),
                        "feature": str(feature),
                        "coefficient": float(coefficient),
                        "selectedPenalizer": (
                            float(selected_penalty)
                            if selected_penalty is not None
                            else None
                        ),
                        "fitScope": "development_only",
                    }
                )
        except PipelineInputError:
            continue
    path_table = pd.DataFrame(rows)
    if path_table.empty:
        return False
    table_path.parent.mkdir(parents=True, exist_ok=True)
    path_table.to_csv(table_path, index=False, encoding="utf-8-sig")
    strengths = path_table.groupby("feature")["coefficient"].apply(lambda values: float(values.abs().max())).sort_values(ascending=False)
    features = list(strengths.head(10).index)
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(7.2, 4.8), dpi=180)
    for index, feature in enumerate(features):
        data = path_table[path_table["feature"] == feature].sort_values("penalizer")
        ax.plot(np.log10(data["penalizer"]), data["coefficient"], marker="o", linewidth=1.7, color=colors[index % len(colors)], label=compact_feature_label(feature, 28))
    if selected_penalty is not None and float(selected_penalty) > 0.0:
        ax.axvline(
            math.log10(float(selected_penalty)),
            color="#3B3B38",
            linestyle="--",
            linewidth=1.2,
            label="selected lambda",
        )
    ax.axhline(0.0, color="#9A9992", linewidth=1.0)
    ax.set_xlabel("log10(lambda), lambda = Cox L1 penalizer")
    ax.set_ylabel("Coefficient")
    ax.set_title("LASSO-Cox coefficient paths")
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False, fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_cox_penalty_validation(
    penalty_table: pd.DataFrame,
    selected_penalty: float,
    output_path: Path,
    colors: Sequence[str],
) -> bool:
    """Plot development-only inner-fold Cox penalty selection when estimable."""

    import numpy as np

    if penalty_table is None or penalty_table.empty:
        return False
    data = penalty_table.copy()
    data["penalizer"] = pd.to_numeric(data.get("penalizer"), errors="coerce")
    data["meanCIndex"] = pd.to_numeric(data.get("meanCIndex"), errors="coerce")
    data = data[
        (data["penalizer"] > 0.0)
        & np.isfinite(data["meanCIndex"])
        & (pd.to_numeric(data.get("validFolds"), errors="coerce") >= 2)
    ].copy()
    if len(data) < 2:
        return False
    data["log10Lambda"] = np.log10(data["penalizer"])
    data = data.sort_values("log10Lambda")
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(6.8, 4.8), dpi=180)
    ax.plot(
        data["log10Lambda"],
        data["meanCIndex"],
        color=colors[0],
        marker="o",
        linewidth=2.0,
    )
    ax.axvline(
        math.log10(float(selected_penalty)),
        color=colors[4 % len(colors)],
        linestyle="--",
        linewidth=1.4,
        label="selected lambda",
    )
    ax.set_xlabel("log10(lambda), lambda = Cox L1 penalizer")
    ax.set_ylabel("Mean inner-fold concordance index")
    ax.set_title("LASSO-Cox penalty selection (development-only CV)")
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def survival_binary_at_horizon(times, events, horizon: float):
    import numpy as np

    times_array = np.asarray(times).astype(float)
    events_array = np.asarray(events).astype(float)
    valid = (times_array > horizon) | ((events_array > 0) & (times_array <= horizon))
    labels = ((events_array > 0) & (times_array <= horizon)).astype(int)
    return valid, labels


IPCW_MIN_CENSORING_SURVIVAL = 1e-12


def fit_training_censoring_km(training_times, training_events) -> Dict[str, object]:
    """Fit the censoring survival distribution on development data only.

    Outcome events are treated as censored observations for the censoring KM;
    actual right-censoring observations are the KM events.  The returned
    timeline stores post-step probabilities so callers can query either G(t)
    or the left limit G(t-) required for event-case weights.
    """

    import numpy as np

    times = np.asarray(training_times, dtype=float).reshape(-1)
    events = np.asarray(training_events, dtype=float).reshape(-1)
    if len(times) != len(events) or len(times) == 0:
        raise PipelineInputError("训练删失模型的 time/event 长度不一致或为空。")
    if not np.isfinite(times).all() or not np.isfinite(events).all() or (times <= 0).any():
        raise PipelineInputError("训练删失模型要求有限且大于 0 的随访时间。")

    timeline_times = []
    survival_after = []
    at_risk_values = []
    censoring_events = []
    survival = 1.0
    for point in np.unique(times):
        at_risk = int((times >= point).sum())
        censored = int(((times == point) & (events <= 0)).sum())
        if at_risk <= 0 or censored > at_risk:
            raise PipelineInputError("训练删失 Kaplan-Meier 风险集无效。")
        if censored:
            survival *= 1.0 - (float(censored) / float(at_risk))
        timeline_times.append(float(point))
        survival_after.append(float(max(0.0, survival)))
        at_risk_values.append(at_risk)
        censoring_events.append(censored)

    return {
        "estimator": "kaplan_meier_censoring",
        "source": "training",
        "trainingSamples": int(len(times)),
        "trainingOutcomeEvents": int((events > 0).sum()),
        "trainingCensoringEvents": int((events <= 0).sum()),
        "maxTrainingTime": float(times.max()),
        "timelineTimes": timeline_times,
        "survivalAfter": survival_after,
        "atRisk": at_risk_values,
        "censoringEvents": censoring_events,
        "minimumSupportedSurvival": float(IPCW_MIN_CENSORING_SURVIVAL),
    }


def censoring_km_probability(
    censoring_model: Dict[str, object],
    query_times,
    left_limit: bool = False,
):
    import numpy as np

    timeline = np.asarray(censoring_model.get("timelineTimes", []), dtype=float)
    survival = np.asarray(censoring_model.get("survivalAfter", []), dtype=float)
    query = np.asarray(query_times, dtype=float).reshape(-1)
    if len(timeline) == 0 or len(timeline) != len(survival):
        raise PipelineInputError("训练删失 Kaplan-Meier 模型缺少有效时间线。")
    if not np.isfinite(query).all():
        raise PipelineInputError("IPCW 查询时间必须为有限数值。")
    side = "left" if left_limit else "right"
    positions = np.searchsorted(timeline, query, side=side) - 1
    result = np.ones(query.shape, dtype=float)
    available = positions >= 0
    result[available] = survival[positions[available]]
    return result


def ipcw_landmark_weights(
    evaluation_times,
    evaluation_events,
    horizon: float,
    censoring_model: Dict[str, object],
):
    """Return cumulative/dynamic labels and IPCW weights at one horizon.

    Cases are observed events by the horizon and receive 1/G(T-). Controls
    remain event-free beyond the horizon and receive 1/G(t). Subjects censored
    by the horizon have weight zero. No complete-case or unweighted fallback is
    permitted when the training censoring KM has exhausted its support.
    """

    import numpy as np

    times = np.asarray(evaluation_times, dtype=float).reshape(-1)
    events = np.asarray(evaluation_events, dtype=float).reshape(-1)
    horizon = float(horizon)
    if len(times) != len(events) or len(times) == 0:
        raise PipelineInputError("IPCW 评估的 time/event 长度不一致或为空。")
    if not math.isfinite(horizon) or horizon <= 0:
        raise PipelineInputError("IPCW 评估地平线必须为有限正数。")
    if not np.isfinite(times).all() or not np.isfinite(events).all() or (times <= 0).any():
        raise PipelineInputError("IPCW 评估要求有限且大于 0 的随访时间。")
    max_training_time = float(censoring_model.get("maxTrainingTime", 0.0) or 0.0)
    if horizon > max_training_time:
        raise PipelineInputError(
            "IPCW 地平线 %.6g 超出训练删失模型最大随访 %.6g，指标不可估计。"
            % (horizon, max_training_time)
        )

    observed_event = events > 0
    cases = observed_event & (times <= horizon)
    controls = times > horizon
    early_censored = (~observed_event) & (times <= horizon)
    labels = cases.astype(int)
    weights = np.zeros(len(times), dtype=float)
    minimum = float(
        censoring_model.get(
            "minimumSupportedSurvival",
            IPCW_MIN_CENSORING_SURVIVAL,
        )
        or IPCW_MIN_CENSORING_SURVIVAL
    )
    horizon_survival = float(
        censoring_km_probability(censoring_model, [horizon], left_limit=False)[0]
    )
    if not math.isfinite(horizon_survival) or horizon_survival <= minimum:
        raise PipelineInputError(
            "训练删失 Kaplan-Meier 在地平线 %.6g 的 G(t)=%.6g，"
            "缺少正概率支持，IPCW 指标已停止而不会回退到 complete-case。"
            % (horizon, horizon_survival)
        )
    if cases.any():
        case_survival = censoring_km_probability(
            censoring_model,
            times[cases],
            left_limit=True,
        )
        if (case_survival <= minimum).any() or not np.isfinite(case_survival).all():
            raise PipelineInputError(
                "训练删失 Kaplan-Meier 在至少一个事件时间的 G(T-) 为零，IPCW 指标不可估计。"
            )
        weights[cases] = 1.0 / case_survival
    weights[controls] = 1.0 / horizon_survival
    effective = weights > 0
    metadata = {
        "status": "estimated",
        "estimator": "ipcw_training_km",
        "censoringModel": "kaplan_meier",
        "censoringModelSource": "training",
        "horizon": horizon,
        "evaluationSamples": int(len(times)),
        "effectiveSamples": int(effective.sum()),
        "caseSamples": int(cases.sum()),
        "controlSamples": int(controls.sum()),
        "excludedEarlyCensored": int(early_censored.sum()),
        "caseWeight": float(weights[cases].sum()),
        "controlWeight": float(weights[controls].sum()),
        "totalWeight": float(weights.sum()),
        "maximumWeight": float(weights.max()) if len(weights) else 0.0,
        "censoringSurvivalAtHorizon": horizon_survival,
        "normalizationSamples": int(len(times)),
    }
    return labels, weights, metadata


def cumulative_dynamic_auc_ipcw(
    evaluation_times,
    evaluation_events,
    risks,
    horizon: float,
    censoring_model: Dict[str, object],
):
    import numpy as np
    from sklearn.metrics import roc_auc_score, roc_curve

    risk_values = np.asarray(risks, dtype=float).reshape(-1)
    labels, weights, metadata = ipcw_landmark_weights(
        evaluation_times,
        evaluation_events,
        horizon,
        censoring_model,
    )
    if len(risk_values) != len(labels) or not np.isfinite(risk_values).all():
        raise PipelineInputError("累计/动态 AUC 的风险值长度不一致或包含非有限数值。")
    effective = weights > 0
    if int(effective.sum()) < 2 or len(set(labels[effective].tolist())) < 2:
        raise PipelineInputError("累计/动态 AUC 在该地平线缺少同时存在的病例和对照。")
    auc = float(
        roc_auc_score(
            labels[effective],
            risk_values[effective],
            sample_weight=weights[effective],
        )
    )
    false_positive, true_positive, thresholds = roc_curve(
        labels[effective],
        risk_values[effective],
        sample_weight=weights[effective],
    )
    metadata = dict(metadata)
    metadata.update(
        {
            "definition": "cumulative_dynamic_auc_ipcw",
            "auc": auc,
        }
    )
    return auc, false_positive, true_positive, thresholds, metadata


def landmark_brier_score_ipcw(
    evaluation_times,
    evaluation_events,
    event_probabilities,
    horizon: float,
    censoring_model: Dict[str, object],
):
    import numpy as np

    probabilities = np.asarray(event_probabilities, dtype=float).reshape(-1)
    labels, weights, metadata = ipcw_landmark_weights(
        evaluation_times,
        evaluation_events,
        horizon,
        censoring_model,
    )
    if len(probabilities) != len(labels) or not np.isfinite(probabilities).all():
        raise PipelineInputError("Landmark Brier 的预测概率长度不一致或包含非有限数值。")
    if ((probabilities < -1e-8) | (probabilities > 1.0 + 1e-8)).any():
        raise PipelineInputError("Landmark Brier 的预测概率必须位于 0 到 1。")
    probabilities = np.clip(probabilities, 0.0, 1.0)
    score = float(
        np.sum(weights * ((probabilities - labels) ** 2))
        / float(len(labels))
    )
    metadata = dict(metadata)
    metadata.update(
        {
            "definition": "landmark_brier_ipcw",
            "normalization": "evaluation_cohort_n",
            "brierScore": score,
        }
    )
    return score, labels, weights, metadata


def derived_ipcw_metric_metadata(
    metadata: Dict[str, object],
    estimator: str,
    definition: str,
    **updates: object,
) -> Dict[str, object]:
    """Retag shared IPCW weights without inheriting another metric's result."""

    result = {
        key: value
        for key, value in dict(metadata).items()
        if key not in {"brierScore", "definition", "normalization"}
    }
    result.update(
        {
            "estimator": estimator,
            "definition": definition,
        }
    )
    result.update(updates)
    return result


def landmark_calibration_ipcw(
    event_probabilities,
    labels,
    weights,
    horizon: float,
    evaluation_cohort: str,
) -> pd.DataFrame:
    import numpy as np

    probabilities = np.asarray(event_probabilities, dtype=float).reshape(-1)
    labels_array = np.asarray(labels, dtype=int).reshape(-1)
    weight_array = np.asarray(weights, dtype=float).reshape(-1)
    if not (len(probabilities) == len(labels_array) == len(weight_array)):
        raise PipelineInputError("IPCW 校准的概率、标签与权重长度不一致。")
    effective = weight_array > 0
    if int(effective.sum()) < 2:
        raise PipelineInputError("IPCW 校准缺少足够的有效病例。")
    effective_probability = probabilities[effective]
    effective_labels = labels_array[effective]
    effective_weights = weight_array[effective]
    bin_count = min(5, max(2, int(effective.sum()) // 5))
    bins = pd.qcut(
        pd.Series(effective_probability).rank(method="first"),
        q=bin_count,
        labels=False,
        duplicates="drop",
    )
    calibration = pd.DataFrame(
        {
            "probability": effective_probability,
            "label": effective_labels,
            "weight": effective_weights,
            "bin": bins,
        }
    )
    rows = []
    for bin_value, subset in calibration.groupby("bin"):
        total_weight = float(subset["weight"].sum())
        if total_weight <= 0:
            continue
        rows.append(
            {
                "bin": int(bin_value),
                "predicted": float(
                    (subset["probability"] * subset["weight"]).sum()
                    / total_weight
                ),
                "observed": float(
                    (subset["label"] * subset["weight"]).sum()
                    / total_weight
                ),
                "effectiveSamples": int(len(subset)),
                "totalWeight": total_weight,
                "horizon": float(horizon),
                "evaluationCohort": str(evaluation_cohort),
                "estimator": "landmark_calibration_ipcw",
                "censoringModelSource": "training",
            }
        )
    result = pd.DataFrame(rows)
    if result.empty:
        raise PipelineInputError("IPCW 校准未形成任何有效分组。")
    return result


def plot_survival_roc(
    times,
    events,
    risks,
    output_path: Path,
    colors: Sequence[str],
    horizons: Sequence[float],
    censoring_model: Dict[str, object],
    diagnostics: Optional[Dict[str, object]] = None,
    time_unit: str = "",
    evaluation_cohort: str = "",
) -> Dict[str, float]:
    # A rerun with exhausted censoring support must not leave a previously
    # generated (possibly naive) curve looking current.
    for artifact in (output_path, output_path.with_suffix(".csv")):
        if artifact.exists():
            artifact.unlink()
    horizons = sorted(set(float(value) for value in horizons if math.isfinite(float(value)) and float(value) > 0))
    diagnostic_payload = diagnostics if diagnostics is not None else {}
    diagnostic_payload.update(
        {
            "status": "not_estimable",
            "estimator": "cumulative_dynamic_auc_ipcw",
            "censoringModel": "kaplan_meier",
            "censoringModelSource": "training",
            "horizons": {},
        }
    )
    if not horizons:
        diagnostic_payload["reason"] = "no_training_event_horizons"
        return {}
    metrics: Dict[str, float] = {}
    curve_rows = []
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(6.2, 4.8), dpi=180)
    for index, horizon in enumerate(horizons):
        key = "%.2f" % horizon
        try:
            auc, fpr, tpr, thresholds, metadata = cumulative_dynamic_auc_ipcw(
                times,
                events,
                risks,
                horizon,
                censoring_model,
            )
        except PipelineInputError as exc:
            diagnostic_payload["horizons"][key] = {
                "status": "not_estimable",
                "horizon": horizon,
                "timeUnit": time_unit,
                "reason": str(exc),
                "estimator": "cumulative_dynamic_auc_ipcw",
                "censoringModelSource": "training",
            }
            continue
        if int(metadata.get("effectiveSamples", 0) or 0) < 6:
            metadata = dict(metadata)
            metadata.pop("auc", None)
            metadata.update(
                {
                    "status": "not_estimable",
                    "reason": "fewer_than_6_ipcw_effective_samples",
                }
            )
            diagnostic_payload["horizons"][key] = metadata
            continue
        metrics[f"aucAt_{horizon:.2f}"] = auc
        diagnostic_payload["horizons"][key] = metadata
        curve_rows.extend(
            {
                "horizon": horizon,
                "falsePositiveRate": float(false_positive),
                "truePositiveRate": float(true_positive),
                "threshold": float(threshold) if math.isfinite(float(threshold)) else None,
                "auc": auc,
                "timeUnit": time_unit,
                "estimator": "cumulative_dynamic_auc_ipcw",
                "censoringModelSource": "training",
                "effectiveSamples": int(metadata["effectiveSamples"]),
                "caseWeight": float(metadata["caseWeight"]),
                "controlWeight": float(metadata["controlWeight"]),
                "totalWeight": float(metadata["totalWeight"]),
                "censoringSurvivalAtHorizon": float(
                    metadata["censoringSurvivalAtHorizon"]
                ),
            }
            for false_positive, true_positive, threshold in zip(fpr, tpr, thresholds)
        )
        horizon_label = (
            "t=%.1f %s" % (horizon, time_unit)
            if time_unit
            else "t=%.1f [unit not declared]" % horizon
        )
        ax.plot(
            fpr,
            tpr,
            color=colors[index % len(colors)],
            linewidth=2.0,
            label="%s, AUC=%.3f" % (horizon_label, auc),
        )
    if not metrics:
        plt.close(fig)
        diagnostic_payload["reason"] = "no_horizon_with_ipcw_support_and_both_classes"
        return {}
    diagnostic_payload["status"] = "estimated"
    ax.plot([0, 1], [0, 1], color="#B8B6AF", linestyle="--", linewidth=1.2)
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_title(
        "IPCW cumulative/dynamic ROC (time: %s) · %s"
        % (
            time_unit or "unit not declared",
            evaluation_cohort or "evaluation cohort",
        )
    )
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    pd.DataFrame(curve_rows).to_csv(output_path.with_suffix(".csv"), index=False, encoding="utf-8-sig")
    return metrics


def run_survival(
    table: pd.DataFrame,
    manifest: Dict[str, object],
    analysis_dir: Path,
    colors: Sequence[str],
    analysis_config: Optional[Dict[str, object]] = None,
    validation_config: Optional[Dict[str, object]] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    # A failed rerun must not leave a previous task's nomogram available for the
    # artifact collector, even when validation fails before plotting is reached.
    _clear_modeling_analysis_artifacts(analysis_dir)
    emit_progress = _model_progress_emitter(
        progress_callback,
        len(MODEL_PROGRESS_DETAILS),
        MODEL_PROGRESS_DETAILS,
    )

    import joblib
    import numpy as np
    ensure_lifelines_formulaic_compatibility()
    from lifelines import KaplanMeierFitter
    from lifelines.plotting import add_at_risk_counts
    from lifelines.statistics import logrank_test
    from sklearn.model_selection import train_test_split

    analysis_config = dict(analysis_config or {})
    validation_config = dict(validation_config or {})
    modality_label, modality_slug = model_figure_modality(manifest)
    experiment_id = str(manifest.get("experimentId", "") or "")
    max_prefilter_features = int(analysis_config.get("maxPrefilterFeatures", MAX_PREFILTER_FEATURES) or MAX_PREFILTER_FEATURES)
    max_reported_features = int(analysis_config.get("maxReportedFeatures", MAX_REPORTED_FEATURES) or MAX_REPORTED_FEATURES)
    event_feature_multiplier = float(analysis_config.get("eventFeatureMultiplier", 3.0) or 3.0)
    cox_penalties = [float(value) for value in analysis_config.get("coxPenalties", []) or []]
    if not cox_penalties:
        cox_penalties = [0.01, 0.03, 0.1, 0.3, 1.0]
    test_fraction = float(validation_config.get("testFraction", 0.25) or 0.25)
    random_state = int(validation_config.get("randomSeed", RANDOM_STATE) or RANDOM_STATE)
    inner_folds = int(validation_config.get("innerFolds", 5) or 5)

    table = table.copy()
    schema = manifest.get("clinicalSchema", {})
    time_unit = resolve_manifest_survival_time_unit(manifest)
    time_axis_label = (
        "Time (%s)" % time_unit if time_unit else "Time (unit not declared)"
    )
    time_col, event_col, validated_time, validated_event = (
        validate_selected_survival_outcome(table, schema)
    )
    table[time_col] = validated_time
    table[event_col] = validated_event
    table = table.dropna(subset=[time_col, event_col])
    table = table.reset_index(drop=True)
    if len(table) < 8:
        raise PipelineInputError("可用于生存建模的样本少于 8 例。")
    table[event_col] = table[event_col].astype(int)
    event_count = int(table[event_col].sum())
    censor_count = int(len(table) - event_count)
    if event_count < 2:
        raise PipelineInputError("生存任务至少需要 2 个结局事件。")
    emit_progress(1, "数据合同")

    cohort = resolve_modeling_cohort(table, table[event_col].values, validation_config)
    development_positions = np.asarray(cohort["developmentIndices"], dtype=int)
    external_positions = np.asarray(cohort["externalIndices"], dtype=int)
    cohort_mode = str(cohort["mode"])
    center_column_name = str(cohort.get("centerColumn", "") or "")
    survival_excluded = [time_col, event_col]
    if center_column_name and center_column_name in table.columns:
        survival_excluded = list(dict.fromkeys(survival_excluded + [center_column_name]))
    # All Cox fitting/standardization/selection stays inside the development
    # cohort; for a single-center dataset development_positions == every row.
    indices = development_positions
    development_events = table[event_col].values[development_positions]
    development_event_count = int(development_events.sum())
    development_censor_count = int(len(development_positions) - development_event_count)
    holdout_ready = len(development_positions) >= 40 and min(development_event_count, development_censor_count) >= 10
    if holdout_ready:
        train_sub, test_sub = train_test_split(
            np.arange(len(development_positions)),
            test_size=test_fraction,
            random_state=random_state,
            stratify=development_events,
        )
        train_indices = development_positions[train_sub]
        test_indices = development_positions[test_sub]
        validation_mode = "stratified_holdout"
    else:
        train_indices = development_positions
        test_indices = np.array([], dtype=int)
        validation_mode = "apparent_small_sample"
    survival_evaluation_label = (
        "held-out" if holdout_ready else "development-apparent"
    )

    if holdout_ready:
        survival_fit_indices = train_indices
    elif cohort_mode == "center_holdout":
        survival_fit_indices = development_positions
    else:
        survival_fit_indices = None
    X, feature_meta = prepare_feature_matrix(
        table,
        excluded=survival_excluded,
        fit_indices=survival_fit_indices,
    )
    emit_progress(2, "开发/验证划分")

    X_train = X.iloc[train_indices]
    times_train = table.loc[train_indices, time_col].reset_index(drop=True)
    events_train = table.loc[train_indices, event_col].reset_index(drop=True)
    prefilter_limit = min(
        max_prefilter_features,
        max(4, int(float(events_train.sum()) * event_feature_multiplier)),
        X.shape[1],
    )
    chosen_penalty, penalty_table = choose_cox_penalty(
        X_train.reset_index(drop=True),
        times_train,
        events_train,
        candidates=cox_penalties,
        random_state=random_state,
        max_folds=inner_folds,
        prefilter_limit=prefilter_limit,
    )
    ranking = rank_survival_features(
        X_train.reset_index(drop=True),
        times_train,
        events_train,
        prefilter_limit,
    )
    candidate_names = ranking["feature"].tolist()
    train_scaled, all_scaled, medians, means, stds = standardize_frames(
        X_train,
        X,
        candidate_names,
    )
    train_scaled = train_scaled.reset_index(drop=True)
    fit_frame = train_scaled.copy()
    fit_frame["__time"] = times_train.values
    fit_frame["__event"] = events_train.values
    fallback_penalties = list(dict.fromkeys([chosen_penalty] + cox_penalties + [0.3, 1.0, 3.0]))
    cph, effective_penalty = fit_penalized_cox(fit_frame, "__time", "__event", fallback_penalties)
    emit_progress(3, "模型拟合/调参")
    coefficients_raw = cph.params_.sort_values(key=lambda values: values.abs(), ascending=False)
    nonzero_names = [str(name) for name, value in coefficients_raw.items() if abs(float(value)) > 1e-7]
    if not nonzero_names:
        nonzero_names = [str(coefficients_raw.index[0])]
    reported_nonzero_names = nonzero_names[:max_reported_features]
    complete_nomogram_coefficients = pd.DataFrame(
        {
            "feature": nonzero_names,
            "coefficient": [float(coefficients_raw.loc[name]) for name in nonzero_names],
        }
    )

    summary_frame = cph.summary.copy()
    coefficients = []
    for feature in reported_nonzero_names:
        row = summary_frame.loc[feature]
        coefficients.append(
            {
                "feature": feature,
                "coefficient": float(row.get("coef", coefficients_raw.loc[feature])),
                "hazardRatio": float(row.get("exp(coef)", math.exp(float(coefficients_raw.loc[feature])))),
                "ciLower": float(row.get("exp(coef) lower 95%", math.exp(float(coefficients_raw.loc[feature])))),
                "ciUpper": float(row.get("exp(coef) upper 95%", math.exp(float(coefficients_raw.loc[feature])))),
                "pValue": float(row.get("p", float("nan"))),
                "score": float(ranking.set_index("feature").loc[feature, "score"]) if feature in set(ranking["feature"]) else abs(float(coefficients_raw.loc[feature])),
            }
        )
    coefficient_table = pd.DataFrame(coefficients)
    coefficient_path = analysis_dir / "cox_coefficients.csv"
    coefficient_table.to_csv(coefficient_path, index=False, encoding="utf-8-sig")
    selected = coefficient_table[["feature", "score", "coefficient"]].copy()
    selected_path = analysis_dir / "selected_features.csv"
    selected.to_csv(selected_path, index=False, encoding="utf-8-sig")

    descriptive_development_indices = np.asarray(train_indices, dtype=int)
    descriptive_development_matrix = X.iloc[descriptive_development_indices]
    plot_feature_ranking(selected, analysis_dir / "lasso_feature_selection.png", colors)
    plot_correlation(
        descriptive_development_matrix,
        selected["feature"].tolist(),
        analysis_dir / "feature_correlation_heatmap.png",
    )
    clustered_heatmap_path = analysis_dir / "annotated_feature_cluster_heatmap.png"
    clustered_heatmap_metadata_path = analysis_dir / "annotated_feature_cluster_heatmap.json"
    clustered_heatmap = plot_annotated_feature_cluster_heatmap(
        X,
        selected["feature"].tolist(),
        clustered_heatmap_path,
        clustered_heatmap_metadata_path,
        clinical_columns=[
            str(column)
            for column in X.columns
            if str(column).startswith("clinic__")
        ],
        fit_indices=descriptive_development_indices,
    )
    plot_feature_matrix(
        descriptive_development_matrix,
        selected["feature"].tolist(),
        analysis_dir / "feature_matrix_heatmap.png",
    )
    plot_cox_forest(coefficient_table, analysis_dir / "cox_forest_plot.png", colors)
    lasso_cox_path = analysis_dir / "lasso_cox_path.png"
    lasso_cox_table = analysis_dir / "lasso_cox_path.csv"
    lasso_cox_cv = analysis_dir / "lasso_cox_cv.png"
    lasso_cox_path_ok = plot_cox_path(
        train_scaled,
        times_train,
        events_train,
        lasso_cox_path,
        lasso_cox_table,
        colors,
        penalties=cox_penalties,
        selected_penalty=effective_penalty,
    )
    lasso_cox_cv_ok = plot_cox_penalty_validation(
        penalty_table,
        effective_penalty,
        lasso_cox_cv,
        colors,
    )

    risk_values = cph.predict_partial_hazard(all_scaled[candidate_names]).values.reshape(-1)
    development_scaled = all_scaled.iloc[train_indices][candidate_names]
    complete_coefficient_map = {
        str(feature): float(coefficients_raw.loc[feature])
        for feature in candidate_names
    }
    formula_margin = np.asarray(
        development_scaled[candidate_names].values,
        dtype=float,
    ).dot(
        np.asarray(
            [complete_coefficient_map[feature] for feature in candidate_names],
            dtype=float,
        )
    )
    fitted_log_hazard = np.log(
        np.asarray(
            cph.predict_partial_hazard(development_scaled[candidate_names]),
            dtype=float,
        ).reshape(-1)
    )
    cox_linear_offset = float(np.median(fitted_log_hazard - formula_margin))
    has_clinical_features = any(
        str(feature).startswith("clinic__") for feature in candidate_names
    )
    has_nonclinical_features = any(
        not str(feature).startswith("clinic__") for feature in candidate_names
    )
    if has_clinical_features and has_nonclinical_features:
        cox_linear_predictor_role = "primary_combined_cox_linear_predictor"
        cox_linear_predictor_name = "Combined Cox linear predictor"
    elif has_nonclinical_features:
        cox_linear_predictor_role = "primary_%s_cox_linear_predictor" % modality_slug
        cox_linear_predictor_name = "%s Cox linear predictor" % modality_label
    else:
        cox_linear_predictor_role = "primary_clinical_cox_linear_predictor"
        cox_linear_predictor_name = "Clinical Cox linear predictor"
    cox_formula_rows = []
    for feature in candidate_names:
        cox_formula_rows.append(
            {
                "schema": "huangsir.radiomics.cox_linear_predictor_formula.v1",
                "scoreName": cox_linear_predictor_name,
                "modelRole": cox_linear_predictor_role,
                "fitScope": "development_only",
                "penalty": "l1_cox",
                "selectedPenalizer": float(effective_penalty),
                "feature": str(feature),
                "imputationMedian": float(medians.get(feature, 0.0)),
                "standardizationMean": float(means.get(feature, 0.0)),
                "standardizationScale": float(stds.get(feature, 1.0)),
                "coefficient": float(complete_coefficient_map[feature]),
                "linearOffset": float(cox_linear_offset),
                "candidateFeatures": int(len(candidate_names)),
                "nonzeroFeatures": int(len(nonzero_names)),
                "timeColumn": str(time_col),
                "eventColumn": str(event_col),
                "timeUnit": str(time_unit),
                "scoreDefinition": "linear_offset + sum(coefficient * ((x_or_imputation_median - standardization_mean) / standardization_scale))",
            }
        )
    cox_formula_sha256 = ""
    cox_formula_path = analysis_dir / "cox_linear_predictor_formula.csv"
    if cox_formula_rows:
        canonical_formula = json.dumps(
            cox_formula_rows,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        cox_formula_sha256 = hashlib.sha256(canonical_formula).hexdigest()
        cox_formula_table = pd.DataFrame(cox_formula_rows)
        cox_formula_table["formulaDefinitionSha256"] = cox_formula_sha256
        cox_formula_table.to_csv(
            cox_formula_path,
            index=False,
            encoding="utf-8-sig",
        )
    train_cutoff = float(np.median(risk_values[train_indices]))
    risk_group = np.where(risk_values >= train_cutoff, "High", "Low")
    split = np.array(["development"] * len(table), dtype=object)
    if holdout_ready:
        split[:] = "train"
        split[test_indices] = "test"
    risk_scores = pd.DataFrame(
        {
            ID_COLUMN: table[ID_COLUMN],
            "split": split,
            "time": table[time_col],
            "timeUnit": [time_unit] * len(table),
            "event": table[event_col],
            "risk_score": risk_values,
            "risk_group": risk_group,
        }
    )
    risk_path = analysis_dir / "risk_scores.csv"
    risk_scores.to_csv(risk_path, index=False, encoding="utf-8-sig")

    evaluation_indices = test_indices if holdout_ready else indices
    cox_linear_predictor_distribution_path = ""
    try:
        evaluation_linear_predictor = np.log(
            np.asarray(risk_values[evaluation_indices], dtype=float)
        )
        evaluation_event_labels = table.loc[evaluation_indices, event_col].to_numpy(
            dtype=int
        )
        distribution_file = analysis_dir / "cox_linear_predictor_distribution.png"
        plt = import_plotting()
        fig, ax = plt.subplots(figsize=(7.2, 4.7), dpi=180)
        groups = [
            evaluation_linear_predictor[evaluation_event_labels == code]
            for code in (0, 1)
        ]
        if all(len(values) > 0 for values in groups):
            boxes = ax.boxplot(
                groups,
                labels=[
                    "Censored (n=%d)" % len(groups[0]),
                    "Observed event (n=%d)" % len(groups[1]),
                ],
                widths=0.52,
                patch_artist=True,
                showfliers=False,
            )
            for patch, color in zip(
                boxes["boxes"],
                (colors[1 % len(colors)], colors[4 % len(colors)]),
            ):
                patch.set_facecolor(color)
                patch.set_alpha(0.62)
            rng = np.random.RandomState(random_state)
            for position, (values, color) in enumerate(
                zip(
                    groups,
                    (colors[1 % len(colors)], colors[4 % len(colors)]),
                ),
                start=1,
            ):
                ax.scatter(
                    position + rng.uniform(-0.08, 0.08, size=len(values)),
                    values,
                    s=18,
                    color=color,
                    edgecolors="white",
                    linewidths=0.35,
                    alpha=0.82,
                    zorder=3,
                )
        else:
            order = np.argsort(evaluation_linear_predictor)
            colors_by_event = np.where(
                evaluation_event_labels[order] > 0,
                colors[4 % len(colors)],
                colors[1 % len(colors)],
            )
            ax.bar(
                np.arange(len(order)),
                evaluation_linear_predictor[order],
                color=colors_by_event,
                width=0.9,
            )
            ax.set_xlabel("Anonymous evaluation cases ranked by linear predictor")
        ax.axhline(0.0, color="#3B3B38", linestyle="--", linewidth=1.0)
        ax.set_ylabel("Frozen Cox linear predictor (log partial hazard)")
        ax.set_title(
            "%s distribution · %s"
            % (cox_linear_predictor_name, survival_evaluation_label)
        )
        ax.grid(axis="y", color="#E9E4DA", linewidth=0.8)
        fig.tight_layout()
        fig.savefig(distribution_file, bbox_inches="tight")
        plt.close(fig)
        cox_linear_predictor_distribution_path = str(distribution_file)
    except Exception:  # noqa: BLE001 - supporting visual fails closed
        cox_linear_predictor_distribution_path = ""
    c_index = concordance_index_fast(
        table.loc[evaluation_indices, time_col],
        table.loc[evaluation_indices, event_col],
        risk_values[evaluation_indices],
    )
    evaluation_scores = risk_scores.iloc[evaluation_indices].copy().reset_index(drop=True)
    evaluation_risk_path = analysis_dir / "survival_evaluation_predictions.csv"
    evaluation_scores.to_csv(evaluation_risk_path, index=False, encoding="utf-8-sig")
    low = evaluation_scores["risk_group"] == "Low"
    high = evaluation_scores["risk_group"] == "High"
    logrank_p = None
    if low.any() and high.any():
        result = logrank_test(
            evaluation_scores.loc[low, "time"],
            evaluation_scores.loc[high, "time"],
            event_observed_A=evaluation_scores.loc[low, "event"],
            event_observed_B=evaluation_scores.loc[high, "event"],
        )
        logrank_p = float(result.p_value)

    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(6.6, 5.6), dpi=180)
    fitted_groups = []
    km_rows = []
    for group, color in [("Low", colors[0]), ("High", colors[4])]:
        subset = evaluation_scores[evaluation_scores["risk_group"] == group]
        if subset.empty:
            continue
        fitter = KaplanMeierFitter(label=f"{group} risk")
        fitter.fit(subset["time"], event_observed=subset["event"])
        fitter.plot_survival_function(ax=ax, ci_show=True, color=color, linewidth=2.2)
        fitted_groups.append(fitter)
        survival_values = fitter.survival_function_.reset_index()
        survival_values.columns = ["time", "survivalProbability"]
        confidence = fitter.confidence_interval_.reset_index()
        confidence.columns = ["time", "ciLower", "ciUpper"]
        group_curve = survival_values.merge(confidence, on="time", how="left")
        group_curve["riskGroup"] = group
        group_curve["timeUnit"] = time_unit
        group_curve["evaluationCohort"] = "test" if holdout_ready else "development_apparent"
        km_rows.extend(group_curve.to_dict("records"))
    if fitted_groups:
        add_at_risk_counts(*fitted_groups, ax=ax)
    p_text = f"log-rank p={logrank_p:.3g}" if logrank_p is not None else "log-rank unavailable"
    # Keep the significance annotation out of the data and legend area.  The
    # previous top-right overlay collided with the automatically placed legend
    # in both the on-screen figure and the compatibility PDF renderer.
    ax.set_title(
        "Kaplan-Meier risk stratification (time: %s) · %s\n%s"
        % (
            time_unit or "unit not declared",
            survival_evaluation_label,
            p_text,
        )
    )
    ax.set_xlabel(time_axis_label)
    ax.set_ylabel("Survival probability")
    ax.grid(color="#E9E4DA", linewidth=0.8)
    fig.tight_layout()
    km_path = analysis_dir / "km_risk_stratification.png"
    fig.savefig(km_path, bbox_inches="tight")
    plt.close(fig)
    pd.DataFrame(km_rows).to_csv(km_path.with_suffix(".csv"), index=False, encoding="utf-8-sig")

    evaluation_times = table.loc[evaluation_indices, time_col].values
    evaluation_events = table.loc[evaluation_indices, event_col].values
    censoring_model = fit_training_censoring_km(times_train.values, events_train.values)
    censoring_path = analysis_dir / "training_censoring_km.csv"
    pd.DataFrame(
        {
            "time": censoring_model["timelineTimes"],
            "censoringSurvival": censoring_model["survivalAfter"],
            "atRisk": censoring_model["atRisk"],
            "censoringEvents": censoring_model["censoringEvents"],
            "timeUnit": [time_unit] * len(censoring_model["timelineTimes"]),
            "estimator": ["kaplan_meier_censoring"]
            * len(censoring_model["timelineTimes"]),
            "source": ["training"] * len(censoring_model["timelineTimes"]),
        }
    ).to_csv(censoring_path, index=False, encoding="utf-8-sig")
    censoring_summary = {
        key: censoring_model[key]
        for key in (
            "estimator",
            "source",
            "trainingSamples",
            "trainingOutcomeEvents",
            "trainingCensoringEvents",
            "maxTrainingTime",
            "minimumSupportedSurvival",
        )
    }
    censoring_summary["timeUnit"] = time_unit

    roc_path = analysis_dir / "time_dependent_auc.png"
    training_event_times = table.loc[train_indices][table.loc[train_indices, event_col] > 0][time_col]
    training_horizons = (
        sorted(set(float(value) for value in np.quantile(training_event_times, [0.33, 0.5, 0.67])))
        if len(training_event_times) >= 2
        else []
    )
    landmark_auc_details: Dict[str, object] = {}
    landmark_auc = plot_survival_roc(
        evaluation_times,
        evaluation_events,
        risk_values[evaluation_indices],
        roc_path,
        colors,
        training_horizons,
        censoring_model,
        diagnostics=landmark_auc_details,
        time_unit=time_unit,
        evaluation_cohort=survival_evaluation_label,
    )
    calibration_path = ""
    dca_path = ""
    for stale_name in (
        "calibration_curve.png",
        "calibration_curve.csv",
        "decision_curve.png",
        "decision_curve.csv",
    ):
        stale_path = analysis_dir / stale_name
        if stale_path.exists():
            stale_path.unlink()
    landmark_brier_score = None
    landmark_brier_details: Dict[str, object] = {
        "status": "not_estimable",
        "estimator": "landmark_brier_ipcw",
        "censoringModelSource": "training",
        "reason": "fewer_than_2_training_events",
    }
    landmark_calibration_details: Dict[str, object] = {
        "status": "not_estimable",
        "estimator": "landmark_calibration_ipcw",
        "censoringModelSource": "training",
        "reason": "fewer_than_2_training_events",
    }
    landmark_dca_details: Dict[str, object] = {
        "status": "not_estimable",
        "estimator": "landmark_decision_curve_ipcw",
        "censoringModelSource": "training",
        "reason": "fewer_than_2_training_events",
    }
    event_times = table.loc[train_indices][table.loc[train_indices, event_col] > 0][time_col]
    if len(event_times) >= 2:
        horizon = float(event_times.median())
        eval_scaled = all_scaled.iloc[evaluation_indices][candidate_names]
        survival_functions = cph.predict_survival_function(eval_scaled, times=[horizon])
        event_probability = 1.0 - survival_functions.iloc[0].values
        try:
            brier_value, labels_horizon, ipcw_weights, brier_metadata = (
                landmark_brier_score_ipcw(
                    evaluation_times,
                    evaluation_events,
                    event_probability,
                    horizon,
                    censoring_model,
                )
            )
        except PipelineInputError as exc:
            failure = {
                "status": "not_estimable",
                "horizon": horizon,
                "reason": str(exc),
                "censoringModelSource": "training",
            }
            landmark_brier_details = dict(
                failure,
                estimator="landmark_brier_ipcw",
            )
            landmark_calibration_details = dict(
                failure,
                estimator="landmark_calibration_ipcw",
            )
            landmark_dca_details = dict(
                failure,
                estimator="landmark_decision_curve_ipcw",
            )
        else:
            effective_horizon = ipcw_weights > 0
            brier_metadata = dict(brier_metadata)
            if int(effective_horizon.sum()) < 6:
                brier_metadata.pop("brierScore", None)
                brier_metadata.update(
                    {
                        "status": "not_estimable",
                        "reason": "fewer_than_6_ipcw_effective_samples",
                    }
                )
                landmark_brier_details = brier_metadata
                landmark_calibration_details = derived_ipcw_metric_metadata(
                    brier_metadata,
                    "landmark_calibration_ipcw",
                    "weighted_observed_event_frequency_ipcw",
                )
                landmark_dca_details = derived_ipcw_metric_metadata(
                    brier_metadata,
                    "landmark_decision_curve_ipcw",
                    "net_benefit_ipcw",
                )
            else:
                landmark_brier_score = brier_value
                landmark_brier_details = brier_metadata
                has_both_classes = len(
                    set(labels_horizon[effective_horizon].tolist())
                ) >= 2
                if not has_both_classes:
                    class_failure = dict(
                        brier_metadata,
                        status="not_estimable",
                        reason="ipcw_effective_samples_do_not_include_both_classes",
                    )
                    landmark_calibration_details = derived_ipcw_metric_metadata(
                        class_failure,
                        "landmark_calibration_ipcw",
                        "weighted_observed_event_frequency_ipcw",
                    )
                    landmark_dca_details = derived_ipcw_metric_metadata(
                        class_failure,
                        "landmark_decision_curve_ipcw",
                        "net_benefit_ipcw",
                    )
                else:
                    evaluation_cohort = (
                        "test" if holdout_ready else "development_apparent"
                    )
                    grouped = landmark_calibration_ipcw(
                        event_probability,
                        labels_horizon,
                        ipcw_weights,
                        horizon,
                        evaluation_cohort,
                    )
                    landmark_calibration_details = derived_ipcw_metric_metadata(
                        brier_metadata,
                        "landmark_calibration_ipcw",
                        "weighted_observed_event_frequency_ipcw",
                        status="estimated",
                        calibrationBins=int(len(grouped)),
                    )
                    landmark_dca_details = derived_ipcw_metric_metadata(
                        brier_metadata,
                        "landmark_decision_curve_ipcw",
                        "net_benefit_ipcw",
                        status="estimated",
                        normalization="evaluation_cohort_n",
                    )
                    fig, ax = plt.subplots(figsize=(5.8, 4.4), dpi=180)
                    ax.plot([0, 1], [0, 1], color="#B8B6AF", linestyle="--", linewidth=1.2)
                    ax.plot(grouped["predicted"], grouped["observed"], marker="o", color=colors[2], linewidth=2.2)
                    horizon_label = (
                        "t=%.1f %s" % (horizon, time_unit)
                        if time_unit
                        else "t=%.1f [unit not declared]" % horizon
                    )
                    grouped["timeUnit"] = time_unit
                    ax.set_xlabel(
                        "Predicted event probability at %s" % horizon_label
                    )
                    ax.set_ylabel("IPCW observed event frequency")
                    ax.set_title(
                        "IPCW landmark calibration (%s) · %s"
                        % (horizon_label, survival_evaluation_label)
                    )
                    ax.grid(color="#E9E4DA", linewidth=0.8)
                    fig.tight_layout()
                    calibration_file = analysis_dir / "calibration_curve.png"
                    fig.savefig(calibration_file, bbox_inches="tight")
                    plt.close(fig)
                    grouped.to_csv(calibration_file.with_suffix(".csv"), index=False, encoding="utf-8-sig")
                    calibration_path = str(calibration_file)
                    dca_file = analysis_dir / "decision_curve.png"
                    plot_decision_curve(
                        labels_horizon,
                        event_probability,
                        dca_file,
                        colors,
                        sample_weight=ipcw_weights,
                        normalization_count=len(labels_horizon),
                        curve_metadata={
                            "horizon": horizon,
                            "timeUnit": time_unit,
                            "estimator": "landmark_decision_curve_ipcw",
                            "censoringModelSource": "training",
                            "effectiveSamples": int(
                                brier_metadata["effectiveSamples"]
                            ),
                            "totalWeight": float(brier_metadata["totalWeight"]),
                        },
                        title="IPCW landmark decision curve (%s) · %s"
                        % (horizon_label, survival_evaluation_label),
                    )
                    dca_path = str(dca_file)

    nomogram_path = ""
    try:
        train_event_times = table.loc[train_indices][table.loc[train_indices, event_col] > 0][time_col]
        if len(train_event_times) >= 2 and not coefficient_table.empty:
            landmark = float(train_event_times.median())
            development_scaled = all_scaled.iloc[train_indices][candidate_names]
            baseline_frame = cph.baseline_survival_
            baseline_survival = float(
                np.interp(
                    landmark,
                    np.asarray(baseline_frame.index, dtype=float),
                    np.asarray(baseline_frame.iloc[:, 0], dtype=float),
                )
            )
            nomogram_file = analysis_dir / "nomogram.png"
            if plot_nomogram(
                coefficients_df=complete_nomogram_coefficients,
                scaled_values=development_scaled,
                raw_values=X.iloc[train_indices],
                linear_intercept=cox_linear_offset,
                output_path=nomogram_file,
                colors=colors,
                title=_nomogram_title(experiment_id),
                risk_label=(
                    "Event risk @ t=%.0f %s" % (landmark, time_unit)
                    if time_unit
                    else "Event risk @ t=%.0f [unit not declared]" % landmark
                ),
                risk_transform="cox_landmark",
                baseline_survival=baseline_survival,
            ):
                nomogram_path = str(nomogram_file)
    except Exception:  # noqa: BLE001
        # A nomogram is a supporting visual; never let it abort the core model.
        nomogram_path = ""

    emit_progress(4, "核心图")

    shap_path = ""
    shap_waterfall_path = ""
    shap_waterfall_table_path = ""
    shap_force_path = ""
    shap_force_table_path = ""
    shap_background_scope = ""
    shap_explanation_cohort = ""
    shap_selection_rule = ""
    try:
        coefficient_map = dict(complete_coefficient_map)
        background_scaled = all_scaled.iloc[train_indices][candidate_names].copy()
        explanation_indices = np.asarray(
            test_indices if holdout_ready else train_indices,
            dtype=int,
        )
        explanation_scaled = all_scaled.iloc[explanation_indices][candidate_names].copy()
        shap_frame = compute_linear_shap(
            explanation_scaled,
            coefficient_map,
            background_values=background_scaled,
        )
        if not shap_frame.empty:
            shap_evidence = shap_frame.copy()
            shap_evidence.insert(
                0,
                "rowIndex",
                list(range(len(shap_evidence))),
            )
            shap_evidence.insert(
                0,
                ID_COLUMN,
                table.loc[shap_evidence.index, ID_COLUMN].astype(str).values,
            )
            shap_evidence.to_csv(
                analysis_dir / "shap_values.csv",
                index=False,
                encoding="utf-8-sig",
            )
            shap_file = analysis_dir / "shap_summary.png"
            shap_background_scope = "development_only"
            shap_explanation_cohort = (
                "locked_validation" if holdout_ready else "development_apparent"
            )
            if plot_shap_summary(
                shap_frame,
                explanation_scaled,
                shap_file,
                colors,
                title="SHAP summary (Cox log partial hazard; %s)"
                % shap_explanation_cohort.replace("_", " "),
            ):
                shap_path = str(shap_file)
            background_means = background_scaled[list(coefficient_map)].mean()
            shap_base_value = float(
                cox_linear_offset
                + sum(
                    float(coefficient_map[feature])
                    * float(background_means[feature])
                    for feature in coefficient_map
                )
            )
            explanation_outputs = np.log(
                np.asarray(risk_values[explanation_indices], dtype=float)
            )
            representative_position = int(
                np.argmin(
                    np.abs(
                        explanation_outputs
                        - float(np.median(explanation_outputs))
                    )
                )
            )
            representative_shap = shap_frame.iloc[representative_position]
            final_linear_predictor = float(
                shap_base_value + representative_shap.sum()
            )
            final_relative_hazard = float(
                math.exp(max(-50.0, min(50.0, final_linear_predictor)))
            )
            shap_selection_rule = (
                "anonymous_case_nearest_median_cox_linear_predictor_in_%s"
                % shap_explanation_cohort
            )
            contribution_table = pd.DataFrame(
                {
                    "feature": [str(name) for name in representative_shap.index],
                    "contribution": [float(value) for value in representative_shap.values],
                }
            )
            contribution_table["absoluteContribution"] = contribution_table[
                "contribution"
            ].abs()
            contribution_table = contribution_table.sort_values(
                ["absoluteContribution", "feature"],
                ascending=[False, True],
            ).reset_index(drop=True)
            contribution_table.insert(0, "rank", np.arange(1, len(contribution_table) + 1))
            contribution_table["baseValue"] = shap_base_value
            contribution_table["finalLinearPredictor"] = final_linear_predictor
            contribution_table["finalRelativeHazard"] = final_relative_hazard
            contribution_table["explanationCohort"] = shap_explanation_cohort
            contribution_table["selectionRule"] = shap_selection_rule
            contribution_table["patientIdentifierExported"] = False
            contribution_table["backgroundScope"] = shap_background_scope
            contribution_table["modelRole"] = cox_linear_predictor_role
            waterfall_file = analysis_dir / "shap_waterfall.png"
            if plot_shap_waterfall(
                representative_shap,
                shap_base_value,
                waterfall_file,
                colors,
                title="Anonymous Cox SHAP waterfall",
                selection_rule=shap_selection_rule,
                output_label="Cox log partial hazard",
                prediction_label="Relative hazard",
                prediction_transform="exponential",
            ):
                waterfall_table_file = analysis_dir / "shap_waterfall.csv"
                contribution_table.to_csv(
                    waterfall_table_file,
                    index=False,
                    encoding="utf-8-sig",
                )
                shap_waterfall_path = str(waterfall_file)
                shap_waterfall_table_path = str(waterfall_table_file)
            force_file = analysis_dir / "shap_force.png"
            if plot_shap_force(
                representative_shap,
                shap_base_value,
                force_file,
                colors,
                title="Anonymous Cox SHAP force plot",
                selection_rule=shap_selection_rule,
                output_label="Cox log partial hazard",
                prediction_label="relative hazard",
                prediction_transform="exponential",
            ):
                force_table_file = analysis_dir / "shap_force.csv"
                contribution_table.to_csv(
                    force_table_file,
                    index=False,
                    encoding="utf-8-sig",
                )
                shap_force_path = str(force_file)
                shap_force_table_path = str(force_table_file)
    except Exception:  # noqa: BLE001
        shap_path = ""
        shap_waterfall_path = ""
        shap_waterfall_table_path = ""
        shap_force_path = ""
        shap_force_table_path = ""

    model_comparison_path = ""
    model_comparison_table_path = ""
    model_comparison_prediction_path = ""
    model_comparison_bootstrap_path = ""
    model_comparison_validation_mode = ""
    try:
        comparison = compare_models_survival(
            X,
            table[time_col].values,
            table[event_col].values,
            analysis_dir,
            colors,
            random_state=random_state,
            modality_label=modality_label,
            modality_slug=modality_slug,
            folds=int(validation_config.get("outerFolds", 5) or 5),
            bootstrap_iterations=int(
                validation_config.get("bootstrapIterations", 500) or 500
            ),
            sample_ids=table[ID_COLUMN].tolist(),
            experiment_id=experiment_id,
        )
        model_comparison_path = str(comparison.get("figurePath", "")) if comparison else ""
        model_comparison_table_path = (
            str(comparison.get("tablePath", "")) if comparison else ""
        )
        model_comparison_prediction_path = (
            str(comparison.get("predictionPath", "")) if comparison else ""
        )
        model_comparison_bootstrap_path = (
            str(comparison.get("bootstrapPath", "")) if comparison else ""
        )
        model_comparison_validation_mode = (
            str(comparison.get("validationMode", "")) if comparison else ""
        )
    except Exception:  # noqa: BLE001
        model_comparison_path = ""
        model_comparison_table_path = ""
        model_comparison_prediction_path = ""
        model_comparison_bootstrap_path = ""
        model_comparison_validation_mode = ""

    table_one_path = ""
    try:
        table_one_result = build_and_render_table_one(table, split, analysis_dir, colors)
        table_one_path = str(table_one_result.get("figurePath", "")) if table_one_result else ""
    except Exception:  # noqa: BLE001
        table_one_path = ""

    cohort_flow_path = ""
    try:
        cohort_stages = build_cohort_stages(
            manifest,
            len(table),
            len(train_indices) if holdout_ready else 0,
            len(test_indices) if holdout_ready else 0,
        )
        cohort_flow_file = analysis_dir / "cohort_flow.png"
        if plot_cohort_flow(cohort_stages, cohort_flow_file, colors):
            cohort_flow_path = str(cohort_flow_file)
    except Exception:  # noqa: BLE001
        cohort_flow_path = ""

    emit_progress(5, "解释/比较")

    model_path = analysis_dir / "cox_model.pkl"
    joblib.dump(
        {
            "schema": "huangsir.radiomics.penalized_cox.v1",
            "model": cph,
            "candidateFeatures": candidate_names,
            "selectedFeatures": nonzero_names,
            "medians": medians.to_dict(),
            "means": means.to_dict(),
            "stds": stds.to_dict(),
            "linearOffset": cox_linear_offset,
            "linearPredictorRole": cox_linear_predictor_role,
            "linearPredictorFormulaSha256": cox_formula_sha256,
            "riskCutoff": train_cutoff,
            "timeColumn": time_col,
            "eventColumn": event_col,
            "timeUnit": time_unit,
            "survivalTimeUnit": time_unit,
            "survivalMetricEstimator": "ipcw_training_km",
            "censoringModel": censoring_model,
        },
        model_path,
    )
    penalty_path = analysis_dir / "cox_penalty_validation.csv"
    penalty_table.to_csv(penalty_path, index=False, encoding="utf-8-sig")
    ph_assumption_path = analysis_dir / "cox_ph_assumption.csv"
    ph_assumption_status = "not_evaluated"
    try:
        from lifelines.statistics import proportional_hazard_test

        ph_result = proportional_hazard_test(cph, fit_frame, time_transform="rank")
        ph_table = ph_result.summary.reset_index().rename(columns={"index": "feature"})
        ph_table.to_csv(ph_assumption_path, index=False, encoding="utf-8-sig")
        minimum_ph_p = float(pd.to_numeric(ph_table.get("p"), errors="coerce").min())
        ph_assumption_status = "warning_possible_violation" if minimum_ph_p < 0.05 else "passed"
    except Exception as exc:  # noqa: BLE001
        pd.DataFrame([{"status": "not_evaluated", "reason": str(exc)}]).to_csv(
            ph_assumption_path,
            index=False,
            encoding="utf-8-sig",
        )
    model_status = "lasso_penalized_cox" if holdout_ready else "lasso_penalized_cox_small_sample"
    reliability_note = "同一来源队列内的分层留出测试集评估；不等同于独立外部验证。" if holdout_ready else "样本量或事件数不足以留出验证，当前指标为开发集表观结果，正式研究需扩大样本或外部验证。"
    external_validation: Dict[str, object] = {"status": "not_applicable", "mode": cohort_mode}
    if cohort_mode == "center_holdout":
        try:
            external_validation = external_survival_evaluation(
                risk_values,
                table[time_col].values,
                table[event_col].values,
                external_positions,
                train_cutoff,
                cohort,
                analysis_dir,
                colors,
            )
        except Exception as exc:  # noqa: BLE001
            external_validation = {"status": "error", "mode": cohort_mode, "message": str(exc)}
    cohort_split_summary = {
        key: cohort[key]
        for key in (
            "mode",
            "developmentCenter",
            "externalCenters",
            "centerCounts",
            "developmentSamples",
            "externalSamples",
            "note",
            "warnings",
        )
        if key in cohort
    }

    metrics: Dict[str, object] = {
        "task": "survival",
        "timeColumn": time_col,
        "eventColumn": event_col,
        "timeUnit": time_unit,
        "survivalTimeUnit": time_unit,
        "samples": int(len(table)),
        "events": event_count,
        "selectedFeatures": int(len(nonzero_names)),
        "reportedFeatures": int(len(reported_nonzero_names)),
        "candidateFeatures": int(len(candidate_names)),
        "modelStatus": model_status,
        "validationMode": validation_mode,
        "cohortSplitMode": cohort_mode,
        "cohortSplit": cohort_split_summary,
        "externalValidation": external_validation,
        "externalValidationKmPath": str(external_validation.get("kmPath", "") or ""),
        "validationSamples": int(len(evaluation_indices)),
        "cIndex": float(c_index),
        "logrankP": logrank_p,
        "penalizer": effective_penalty,
        "innerPreprocessingScope": (
            "inner_training_fold" if holdout_ready else "not_estimable_small_sample"
        ),
        "landmarkAUC": landmark_auc,
        "landmarkAUCDetails": landmark_auc_details,
        "landmarkHorizonSource": "training_event_time_quantiles",
        "landmarkBrierScore": landmark_brier_score,
        "landmarkBrierDetails": landmark_brier_details,
        "landmarkCalibrationDetails": landmark_calibration_details,
        "landmarkDecisionCurveDetails": landmark_dca_details,
        "survivalMetricEstimator": "ipcw_training_km",
        "censoringModelSource": "training",
        "censoringModel": censoring_summary,
        "censoringModelPath": str(censoring_path),
        "integratedBrierScoreStatus": "not_implemented",
        "integratedBrierScoreReason": "time_integrated_ipcw_estimator_not_implemented",
        "phAssumptionStatus": ph_assumption_status,
        "phAssumptionPath": str(ph_assumption_path),
        "reliabilityNote": reliability_note,
        "researchReadiness": (
            "internal_validation" if holdout_ready else "exploratory_only"
        ),
        "featureEngineering": feature_meta,
        "selectedFeaturesPath": str(selected_path),
        "annotatedFeatureClusterPath": (
            str(clustered_heatmap_path)
            if bool(clustered_heatmap.get("ok", False))
            else ""
        ),
        "annotatedFeatureClusterMetadataPath": str(
            clustered_heatmap_metadata_path
        ),
        "lassoCoefficientPath": (
            str(lasso_cox_path) if lasso_cox_path_ok else ""
        ),
        "lassoCoefficientTablePath": (
            str(lasso_cox_table) if lasso_cox_path_ok else ""
        ),
        "lassoCrossValidationPath": (
            str(lasso_cox_cv) if lasso_cox_cv_ok else ""
        ),
        "riskScoresPath": str(risk_path),
        "evaluationPredictionPath": str(evaluation_risk_path),
        "kmEvaluationCohort": "test" if holdout_ready else "development_apparent",
        "kmEvaluationSamples": int(len(evaluation_scores)),
        "kmPath": str(km_path),
        "coxCoefficientsPath": str(coefficient_path),
        "coxCoefficientPlotPath": str(analysis_dir / "cox_forest_plot.png"),
        "nomogramPath": nomogram_path,
        "shapSummaryPath": shap_path,
        "shapWaterfallPath": shap_waterfall_path,
        "shapWaterfallTablePath": shap_waterfall_table_path,
        "shapForcePath": shap_force_path,
        "shapForceTablePath": shap_force_table_path,
        "shapBackgroundScope": shap_background_scope,
        "shapExplanationCohort": shap_explanation_cohort,
        "shapAnonymousSelectionRule": shap_selection_rule,
        "coxLinearPredictorFormulaPath": (
            str(cox_formula_path) if cox_formula_sha256 else ""
        ),
        "coxLinearPredictorFormulaSha256": cox_formula_sha256,
        "coxLinearPredictorDistributionPath": cox_linear_predictor_distribution_path,
        "coxLinearPredictorRole": cox_linear_predictor_role,
        "coxLinearPredictorName": cox_linear_predictor_name,
        "modelComparisonPath": model_comparison_path,
        "modelFigureModalityLabel": modality_label,
        "modelFigureLabelContract": "huangsir.modality_label.v1",
        "modelComparisonTablePath": model_comparison_table_path,
        "modelComparisonPredictionPath": model_comparison_prediction_path,
        "modelComparisonBootstrapPath": model_comparison_bootstrap_path,
        "modelComparisonValidationMode": model_comparison_validation_mode,
        "tableOnePath": table_one_path,
        "cohortFlowPath": cohort_flow_path,
        "modelPath": str(model_path),
        "timeDependentAUCPath": str(roc_path) if roc_path.exists() else "",
        "calibrationPath": calibration_path,
        "decisionCurvePath": dca_path,
        "decisionCurveThresholdGrid": "0.05-0.90_exploratory_not_preregistered_clinical_range",
        "penaltyValidationPath": str(penalty_path),
    }
    if not holdout_ready:
        mark_exploratory_readiness(
            metrics,
            "survival_development_apparent_only",
            reliability_note,
        )
    report_path = analysis_dir / "analysis_report.xlsx"
    save_excel_report(report_path, metrics, {"Selected Features": selected, "Cox Coefficients": coefficient_table, "Risk Scores": risk_scores, "Penalty CV": penalty_table})
    metrics["reportPath"] = str(report_path)
    emit_progress(6, "验证")
    return metrics


def _build_deep_result_overlay(
    manifest_file: Path,
    manifest: Dict[str, object],
    base_output_dir: Path,
    table: pd.DataFrame,
    analysis_summary: Dict[str, object],
    colors: Sequence[str],
) -> Dict[str, object]:
    """Build the DL evidence layer without mutating the base analysis summary."""

    task_id = str(manifest.get("taskId", "") or "")
    experiment_id = str(manifest.get("experimentId", "") or "")
    analysis_dir = base_output_dir / "analysis"
    explainability_manifest_path = (
        analysis_dir / "deep_explainability_manifest.json"
    )
    try:
        # Keep this optional layer lazy: installations without the image
        # explainability runtime must still retain the statistical DL
        # dashboards and an explicit reason for the unavailable panels.
        from medradiomics.pipeline.step_deep_learning.deep_explainability import (
            build_deep_explainability,
        )

        explainability_summary = build_deep_explainability(
            manifest_path=manifest_file,
            output_dir=base_output_dir,
            fused_table=table,
            analysis_summary=analysis_summary,
            colors=colors,
            max_cases=8,
        )
        if not isinstance(explainability_summary, dict):
            raise TypeError("deep explainability returned a non-object result")
    except Exception as exc:  # noqa: BLE001 - optional, fail-closed layer
        for stale_name in (
            "deep_attention_atlas.png",
            "deep_patch_attribution.png",
            "deep_patient_explanations.png",
            "deep_explainability_cases.csv",
        ):
            stale_path = analysis_dir / stale_name
            try:
                if stale_path.is_file():
                    stale_path.unlink()
            except OSError:
                pass
        explainability_reason = (
            "Deep explainability could not be built by the optional API "
            "(%s)." % type(exc).__name__
        )
        explainability_summary = {
            "schema": "huangsir.radiomics.deep_explainability.v1",
            "status": "unavailable_with_reason",
            "task": task_id,
            "modelId": "",
            "reasonCode": "deep_explainability_api_unavailable",
            "reason": explainability_reason,
            "figures": {
                key: {
                    "status": "unavailable_with_reason",
                    # A deliberately nonexistent sentinel prevents an old,
                    # locked PNG from being revived if Windows could not
                    # remove it above.
                    "path": "analysis/%s.unavailable"
                    % DEEP_RESULT_FIGURE_FILES[key],
                    "reason": explainability_reason,
                    "sources": [],
                }
                for key in (
                    "deepAttentionAtlasPath",
                    "deepPatchAttributionPath",
                    "deepPatientExplanationPath",
                )
            },
            "artifacts": {},
            "deidentification": (
                "No patient identifiers or source paths are written."
            ),
        }
        write_json(explainability_manifest_path, explainability_summary)
        explainability_summary["manifestPath"] = str(
            explainability_manifest_path
        )

    deep_result_manifest_path = analysis_dir / "deep_result_manifest.json"
    try:
        from medradiomics.pipeline.step_deep_learning.deep_result_analysis import (
            build_deep_result_analysis,
        )

        deep_result_manifest = build_deep_result_analysis(
            output_dir=base_output_dir,
            fused_table=table,
            analysis_summary=analysis_summary,
            colors=colors,
            explainability_summary=explainability_summary,
        )
        if not isinstance(deep_result_manifest, dict):
            raise TypeError("deep result analysis returned a non-object result")
    except Exception as exc:  # noqa: BLE001 - retain the base analysis
        for stale_name in DEEP_RESULT_FIGURE_FILES.values():
            stale_path = analysis_dir / stale_name
            try:
                if stale_path.is_file():
                    stale_path.unlink()
            except OSError:
                pass
        unavailable_reason = (
            "Deep result analysis could not be built (%s)."
            % type(exc).__name__
        )
        figure_statuses = {
            key: {
                "status": "unavailable_with_reason",
                "path": "",
                "relativePath": "",
                "reason": unavailable_reason,
                "sources": [],
            }
            for key in DEEP_RESULT_FIGURE_KEYS
        }
        deep_result_manifest = {
            "schema": "huangsir.radiomics.deep_result_manifest.v1",
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "task": task_id,
            "experimentId": experiment_id,
            "status": "unavailable_with_reason",
            "reasonCode": "deep_result_analysis_api_unavailable",
            "reason": unavailable_reason,
            "figures": figure_statuses,
        }
        deep_result_manifest.update(
            {key: "" for key in DEEP_RESULT_FIGURE_KEYS}
        )
        write_json(deep_result_manifest_path, deep_result_manifest)
        deep_result_manifest["manifestPath"] = str(deep_result_manifest_path)

    outputs = manifest.setdefault("outputs", {})
    overlay: Dict[str, object] = {
        "deepExplainability": explainability_summary,
        "deepResultManifest": deep_result_manifest,
    }
    explainability_path = str(
        explainability_summary.get("manifestPath", "") or ""
    )
    if explainability_path:
        overlay["deepExplainabilityPath"] = explainability_path
        outputs["deepExplainability"] = explainability_path
    else:
        outputs.pop("deepExplainability", None)

    result_manifest_path = str(
        deep_result_manifest.get("manifestPath", "")
        or deep_result_manifest_path
    )
    overlay["deepResultManifestPath"] = result_manifest_path
    outputs["deepResultManifest"] = result_manifest_path
    for key in DEEP_RESULT_FIGURE_KEYS:
        value = str(deep_result_manifest.get(key, "") or "")
        overlay[key] = value
        outputs[key] = value
    write_json(manifest_file, manifest)
    return overlay


def _bound_deep_result_overlay(
    supplied: Optional[Dict[str, object]],
    manifest: Dict[str, object],
) -> Dict[str, object]:
    """Accept only a DL stage overlay bound to the current queue pointers."""

    if not isinstance(supplied, dict):
        return {}
    if str(manifest.get("experimentId", "") or "") != "clinical_radiomics_dl":
        return {}
    outputs = manifest.get("outputs", {})
    if not isinstance(outputs, dict):
        return {}
    deep_manifest = supplied.get("deepResultManifest")
    explainability = supplied.get("deepExplainability")
    if not isinstance(deep_manifest, dict) or str(
        deep_manifest.get("schema", "") or ""
    ) != "huangsir.radiomics.deep_result_manifest.v1":
        return {}
    if not isinstance(explainability, dict) or str(
        explainability.get("schema", "") or ""
    ) != "huangsir.radiomics.deep_explainability.v1":
        return {}
    result_path = str(supplied.get("deepResultManifestPath", "") or "")
    if not result_path or result_path != str(
        outputs.get("deepResultManifest", "") or ""
    ):
        return {}
    if str(deep_manifest.get("manifestPath", "") or "") != result_path:
        return {}
    explainability_path = str(
        supplied.get("deepExplainabilityPath", "") or ""
    )
    if explainability_path != str(outputs.get("deepExplainability", "") or ""):
        return {}
    if explainability_path and str(
        explainability.get("manifestPath", "") or ""
    ) != explainability_path:
        return {}
    overlay: Dict[str, object] = {
        "deepExplainability": explainability,
        "deepResultManifest": deep_manifest,
        "deepResultManifestPath": result_path,
    }
    if explainability_path:
        overlay["deepExplainabilityPath"] = explainability_path
    for key in DEEP_RESULT_FIGURE_KEYS:
        value = str(supplied.get(key, "") or "")
        if value != str(outputs.get(key, "") or "") or value != str(
            deep_manifest.get(key, "") or ""
        ):
            return {}
        overlay[key] = value
    return overlay


def run_downstream_analysis(
    manifest_path: object,
    output_dir: Optional[object] = None,
    run_advanced: bool = True,
    generate_formal_report: bool = True,
    progress_callback: Optional[ProgressCallback] = None,
    resume_stage: Optional[str] = None,
    phase: Optional[str] = None,
    analysis_summary: Optional[Dict[str, object]] = None,
    advanced_summary: Optional[Dict[str, object]] = None,
    protocol_config: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    requested_stage = str(resume_stage or phase or "").strip().casefold()
    if resume_stage and phase and str(resume_stage).strip().casefold() != str(phase).strip().casefold():
        raise PipelineInputError("resume_stage 与 phase 不能指定不同阶段。")
    aliases = {
        "base": "basic",
        "modeling": "basic",
        "advanced_validation": "advanced",
        "report": "formal_report",
        "formal": "formal_report",
    }
    requested_stage = aliases.get(requested_stage, requested_stage)
    if requested_stage and requested_stage not in {
        "basic",
        "advanced",
        "formal_report",
    }:
        raise PipelineInputError("resume_stage/phase 仅支持 basic、advanced、formal_report。")
    if requested_stage == "advanced":
        return run_advanced_validation_stage(
            manifest_path=manifest_path,
            output_dir=output_dir,
            analysis_summary=analysis_summary,
            protocol_config=protocol_config,
            progress_callback=progress_callback,
        )
    if requested_stage == "formal_report":
        return run_formal_report_stage(
            manifest_path=manifest_path,
            output_dir=output_dir,
            analysis_summary=analysis_summary,
            advanced_summary=advanced_summary,
            protocol_config=protocol_config,
            progress_callback=progress_callback,
        )
    if requested_stage == "basic":
        # Continue through the existing implementation directly.  Calling the
        # public basic wrapper here would recurse back into this dispatcher.
        run_advanced = False
        generate_formal_report = False
    downstream_total = (
        len(MODEL_PROGRESS_DETAILS)
        + int(bool(run_advanced))
        + (len(REPORT_PROGRESS_DETAILS) if generate_formal_report else 0)
    )
    emit_progress = _model_progress_emitter(
        progress_callback,
        downstream_total,
        DOWNSTREAM_PROGRESS_DETAILS,
    )

    def emit_model_progress(completed: int, _total: int, detail: str) -> None:
        emit_progress(completed, detail)

    manifest_file = Path(str(manifest_path))
    manifest = read_json(manifest_file, "队列清单")
    base_output_dir = Path(str(output_dir)) if output_dir else output_dir_from_manifest(manifest)
    # Validate the run identity before mkdir, table loading, stale-artifact cleanup,
    # plotting imports, or any other operation that can mutate the target Output.
    validate_manifest_output_binding(
        manifest_file,
        manifest,
        base_output_dir,
        operation="分析",
    )
    analysis_dir = base_output_dir / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    table = load_modeling_table(manifest, base_output_dir)
    colors = figure_colors(base_output_dir)
    # On the pinned Windows/Python 3.7 stack, importing lifelines before Pillow
    # can resolve an incompatible image DLL. Load the plotting stack first.
    import_plotting()
    try:
        from medradiomics.visualization.theme import configure_matplotlib

        configure_matplotlib(base_output_dir)
    except RuntimeError as exc:
        raise PipelineInputError(str(exc)) from exc

    from medradiomics.pipeline.core.protocols import load_protocol_config

    task_id = str(manifest.get("taskId", "survival"))
    experiment_id = str(manifest.get("experimentId", "clinical_radiomics") or "clinical_radiomics")
    report_time_zero_contract = (
        manifest.get("reportTimeZeroContract", {})
        if isinstance(manifest.get("reportTimeZeroContract", {}), dict)
        else {}
    )
    report_time_zero_verified = bool(
        str(report_time_zero_contract.get("status", "") or "") == "verified"
        and report_time_zero_contract.get("temporalOrderingVerified") is True
        and report_time_zero_contract.get("timeZeroEvidenceEligible") is True
    )
    exploratory_report_route = bool(
        experiment_id == "clinical_report" and not report_time_zero_verified
    )
    exploratory_report_warning = (
        "报告相对 time zero 的可用性未验证；本次结果仅限探索性分析，"
        "不得表述为正式验证、无泄漏性能、临床可用或可发表结论。"
    )
    fusion_summary: Dict[str, object] = {}
    fusion_summary_path = base_output_dir / "fusion_summary.json"
    if fusion_summary_path.is_file():
        try:
            loaded_fusion_summary = json.loads(
                fusion_summary_path.read_text(encoding="utf-8")
            )
            if isinstance(loaded_fusion_summary, dict):
                fusion_summary = loaded_fusion_summary
        except (OSError, json.JSONDecodeError):
            fusion_summary = {}
    if exploratory_report_route:
        mark_exploratory_readiness(
            manifest,
            "report_time_zero_unverified",
            exploratory_report_warning,
        )
    merge_exploratory_readiness(
        manifest,
        fusion_summary,
    )
    protocol_config = load_protocol_config(base_output_dir, task_id, experiment_id, create_default=True)
    protocol_payload = protocol_config.get("protocol", {}) if isinstance(protocol_config.get("protocol", {}), dict) else {}
    analysis_config = protocol_payload.get("analysis", {}) if isinstance(protocol_payload.get("analysis", {}), dict) else {}
    validation_config = protocol_payload.get("validation", {}) if isinstance(protocol_payload.get("validation", {}), dict) else {}
    try:
        if task_id == "classification":
            metrics = run_classification(
                table,
                manifest,
                analysis_dir,
                colors,
                analysis_config=analysis_config,
                validation_config=validation_config,
                progress_callback=emit_model_progress,
            )
        else:
            metrics = run_survival(
                table,
                manifest,
                analysis_dir,
                colors,
                analysis_config=analysis_config,
                validation_config=validation_config,
                progress_callback=emit_model_progress,
            )
    except PipelineInputError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"建模与验证发生异常：{exc}") from exc

    summary = {
        "schema": ANALYSIS_SUMMARY_SCHEMA,
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "taskId": task_id,
        "experimentId": experiment_id,
        "analysisDir": str(analysis_dir),
        "figureColors": colors,
        "protocolId": protocol_config.get("protocolId", ""),
        "protocolLabel": protocol_config.get("protocolLabel", ""),
        "protocolCode": protocol_config.get("protocolCode", ""),
        "effectiveAnalysisConfig": analysis_config,
        "effectiveValidationConfig": validation_config,
        **metrics,
    }
    summary_readiness = merge_exploratory_readiness(
        summary,
        manifest,
        fusion_summary,
    )
    if summary_readiness:
        existing_reliability = str(summary.get("reliabilityNote", "") or "").strip()
        readiness_warnings = list(
            summary_readiness.get("readinessWarnings", []) or []
        )
        if not readiness_warnings:
            readiness_warnings = [
                "本次运行包含仅限探索性使用的来源特征，不可表述为正式验证、临床可用或可发表结论。"
            ]
        readiness_text = " ".join(str(value) for value in readiness_warnings)
        summary["reliabilityNote"] = readiness_text + (
            (" " + existing_reliability) if existing_reliability else ""
        )
        if exploratory_report_route:
            summary["reportTimeZeroContract"] = report_time_zero_contract
        merge_exploratory_readiness(manifest, summary)
    summary_path = analysis_dir / "analysis_summary.json"
    if experiment_id == "clinical_habitat":
        habitat_summary_file = base_output_dir / "habitat_feature_summary.json"
        habitat_summary: Dict[str, object] = {}
        if habitat_summary_file.exists():
            try:
                habitat_summary = json.loads(habitat_summary_file.read_text(encoding="utf-8"))
                for figure_key in ("habitatCompositionPath", "habitatKSelectionPath", "habitatDeltaHeatmapPath", "habitatTimepointCompositionPath"):
                    value = habitat_summary.get(figure_key)
                    if value:
                        summary[figure_key] = value
            except (OSError, json.JSONDecodeError):
                habitat_summary = {}
        if task_id == "classification":
            try:
                from medradiomics.pipeline.step_habitat.habitat_model_figures import render_habitat_model_figures

                model_figure_manifest = render_habitat_model_figures(
                    base_output_dir,
                    summary,
                    colors=colors,
                )
                summary["habitatModelFigureManifest"] = model_figure_manifest
                summary["habitatModelFigureManifestPath"] = str(
                    base_output_dir
                    / "analysis"
                    / "habitat_figures"
                    / "habitat_model_figure_manifest.json"
                )
            except Exception as exc:  # noqa: BLE001 - base analysis remains usable
                summary["habitatModelFigureWarning"] = (
                    "Habitat 专属模型图未完成，未用合成结果替代：%s" % exc
                )
        try:
            from medradiomics.pipeline.step_habitat.habitat_spatial_figures import render_habitat_spatial_figures

            spatial_figure_paths = render_habitat_spatial_figures(
                base_output_dir,
                habitat_summary,
                clinical_table=table,
                colors=colors,
            )
            for key, value in spatial_figure_paths.items():
                if key != "habitatSpatialFigureManifestPath" and value:
                    summary[key] = value
            spatial_manifest_path = spatial_figure_paths.get(
                "habitatSpatialFigureManifestPath",
                "",
            )
            if spatial_manifest_path:
                spatial_path = Path(str(spatial_manifest_path))
                if not spatial_path.is_absolute():
                    spatial_path = base_output_dir / spatial_path
                spatial_path = spatial_path.resolve()
                spatial_path.relative_to(base_output_dir.resolve())
                if not spatial_path.is_file():
                    raise ValueError("Habitat 空间图 manifest 不存在或不是文件。")
                spatial_payload = json.loads(spatial_path.read_text(encoding="utf-8"))
                if not isinstance(spatial_payload, dict):
                    raise ValueError("Habitat 空间图 manifest 不是 JSON object。")
                summary["habitatSpatialFigureManifest"] = spatial_payload
                summary["habitatSpatialFigureManifestPath"] = str(spatial_path)
        except Exception as exc:  # noqa: BLE001 - every missing figure is explicit
            summary["habitatSpatialFigureWarning"] = (
                "Habitat 空间图组未完成，未用合成结果替代：%s" % exc
            )
        write_json(summary_path, summary)
    if experiment_id == "clinical_radiomics_dl":
        try:
            from medradiomics.pipeline.step_deep_learning.deep_figures import plot_embedding_projection, plot_training_history

            history_path = base_output_dir / "deep_training" / "training_history.csv"
            if history_path.exists():
                training_curve_file = analysis_dir / "deep_training_curve.png"
                if plot_training_history(read_table(history_path), training_curve_file, colors):
                    summary["deepTrainingCurvePath"] = str(training_curve_file)
            deep_columns = [column for column in table.columns if str(column).startswith("deep__")]
            if len(deep_columns) >= 3:
                projection_labels = None
                projection_label_name = ""
                try:
                    if task_id == "classification":
                        target_column = classification_target_column(manifest, table)
                        projection_labels = table[target_column].astype(str).tolist()
                        projection_label_name = str(target_column)
                    else:
                        _, event_column = survival_outcome_columns(manifest, table)
                        events = pd.to_numeric(table[event_column], errors="coerce").fillna(0)
                        projection_labels = ["Event" if float(value) > 0 else "Censored" for value in events]
                        projection_label_name = "Outcome"
                except PipelineInputError:
                    projection_labels = None
                embedding_file = analysis_dir / "deep_embedding.png"
                if plot_embedding_projection(table[deep_columns], embedding_file, colors, labels=projection_labels, label_name=projection_label_name):
                    summary["deepEmbeddingPath"] = str(embedding_file)
        except Exception:  # noqa: BLE001
            pass
    # This is the only persisted scientific summary.  Later phases own their
    # own files and return overlay views, so publication evidence can bind this
    # immutable byte sequence without a hash cycle.
    write_json(summary_path, summary)
    manifest.setdefault("outputs", {})["analysisDir"] = str(analysis_dir)
    manifest.setdefault("outputs", {})["analysisSummary"] = str(summary_path)
    manifest.setdefault("outputs", {})["analysisReport"] = str(analysis_dir / "analysis_report.xlsx")
    manifest.setdefault("outputs", {})["researchProtocol"] = str(base_output_dir / "research_protocol.json")
    write_json(manifest_file, manifest)
    result_summary = _stage_result(summary, summary_path, manifest)

    advanced_summary: Dict[str, object] = {}
    completed_downstream_stages = len(MODEL_PROGRESS_DETAILS)
    if run_advanced:
        from medradiomics.pipeline.step5_advanced_validation import run_advanced_validation

        try:
            advanced_summary = run_advanced_validation(
                manifest_path=manifest_file,
                output_dir=base_output_dir,
                protocol_config=protocol_config,
            )
        except PipelineInputError as exc:
            # Base analysis remains a valid deliverable when a tiny or
            # single-center cohort cannot support the selected validation
            # design. Record the unmet requirement instead of discarding all
            # preceding outputs or silently substituting an apparent metric.
            advanced_dir = base_output_dir / "advanced_validation"
            advanced_dir.mkdir(parents=True, exist_ok=True)
            advanced_summary = _advanced_not_ready_summary(protocol_config, exc)
            write_json(advanced_dir / "advanced_validation_summary.json", advanced_summary)
        advanced_stage_outcome = _advanced_stage_outcome(advanced_summary)
        advanced_summary["schema"] = ADVANCED_SUMMARY_SCHEMA
        advanced_summary["taskId"] = task_id
        advanced_summary["experimentId"] = experiment_id
        advanced_summary["outcome"] = advanced_stage_outcome["outcome"]
        advanced_summary["stageCompleted"] = advanced_stage_outcome["completed"]
        advanced_summary["baseModelRefit"] = False
        advanced_validation_path = str(
            base_output_dir / "advanced_validation" / "advanced_validation_summary.json"
        )
        manifest.setdefault("outputs", {})["advancedValidation"] = advanced_validation_path
        advanced_readiness = merge_exploratory_readiness(
            advanced_summary,
            summary,
            manifest,
        )
        if advanced_readiness:
            warning_values = advanced_summary.get("warnings", [])
            if not isinstance(warning_values, list):
                warning_values = [str(warning_values)] if warning_values else []
            readiness_warnings = list(
                advanced_readiness.get("readinessWarnings", []) or []
            ) or [
                "本次高级验证使用了仅限探索性的来源特征；数值仅供流程调试，不可升格为正式验证证据。"
            ]
            advanced_summary["warnings"] = readiness_warnings + [
                str(value)
                for value in warning_values
                if str(value).strip() and str(value).strip() not in readiness_warnings
            ]
            write_json(
                base_output_dir
                / "advanced_validation"
                / "advanced_validation_summary.json",
                advanced_summary,
            )
        write_json(
            base_output_dir
            / "advanced_validation"
            / "advanced_validation_summary.json",
            advanced_summary,
        )
        result_summary.update(
            {
                "advancedValidation": advanced_summary,
                "advancedValidationStage": advanced_stage_outcome,
                "advancedValidationPath": advanced_validation_path,
            }
        )
        write_json(manifest_file, manifest)
        if bool(advanced_stage_outcome["completed"]):
            completed_downstream_stages += 1
            emit_progress(completed_downstream_stages, "高级验证")

    if experiment_id == "clinical_radiomics_dl" and run_advanced:
        result_summary.update(
            _build_deep_result_overlay(
                manifest_file=manifest_file,
                manifest=manifest,
                base_output_dir=base_output_dir,
                table=table,
                analysis_summary=summary,
                colors=colors,
            )
        )

    if experiment_id == "clinical_he":
        pathology_result_manifest_path = (
            analysis_dir / "pathology_result_manifest.json"
        )
        try:
            # Slide evidence is an optional, route-specific layer.  Keep the
            # import lazy so a missing WSI/cellular runtime cannot invalidate the
            # already completed statistical model and validation artifacts.
            from medradiomics.pipeline.step_pathology.pathology_result_analysis import (
                build_pathology_result_analysis,
            )

            pathology_result_manifest = build_pathology_result_analysis(
                output_dir=base_output_dir,
                fused_table=table,
                analysis_summary=summary,
                colors=colors,
                manifest=manifest,
            )
            if not isinstance(pathology_result_manifest, dict):
                raise TypeError("pathology result analysis returned a non-object result")
            if str(pathology_result_manifest.get("schema", "") or "") != (
                "huangsir.radiomics.pathology_result_manifest.v1"
            ):
                raise ValueError("pathology result analysis returned an unsupported schema")
            if str(pathology_result_manifest.get("experimentId", "") or "") != (
                "clinical_he"
            ):
                raise ValueError("pathology result analysis returned the wrong experiment")
            returned_manifest_path = Path(
                str(
                    pathology_result_manifest.get("manifestPath", "")
                    or pathology_result_manifest_path
                )
            )
            if not returned_manifest_path.is_absolute():
                returned_manifest_path = base_output_dir / returned_manifest_path
            if returned_manifest_path.resolve() != pathology_result_manifest_path.resolve():
                raise ValueError("pathology result manifest escaped its fixed analysis path")
            pathology_result_manifest["manifestPath"] = str(
                pathology_result_manifest_path
            )
            # The builder normally publishes this file itself.  Writing the
            # returned object here also supports a pure builder implementation
            # while keeping one canonical artifact for the UI/report readers.
            write_json(pathology_result_manifest_path, pathology_result_manifest)
        except Exception as exc:  # noqa: BLE001 - optional, fail-closed layer
            import hashlib

            unavailable_reason = (
                "Pathology result analysis could not be built (%s)."
                % type(exc).__name__
            )
            figure_statuses: Dict[str, Dict[str, object]] = {}
            fallback_paths: Dict[str, str] = {}
            for key, filename in PATHOLOGY_RESULT_FIGURE_FILES.items():
                figure_path = analysis_dir / filename
                if key.startswith("pathology"):
                    try:
                        if figure_path.is_file():
                            figure_path.unlink()
                    except OSError:
                        pass
                    figure_statuses[key] = {
                        "status": "unavailable_with_reason",
                        "path": "",
                        "relativePath": "",
                        "sha256": "",
                        "sources": [],
                        "reason": unavailable_reason,
                    }
                    fallback_paths[key] = ""
                elif figure_path.is_file():
                    try:
                        digest = hashlib.sha256(figure_path.read_bytes()).hexdigest()
                    except OSError:
                        digest = ""
                    if digest:
                        figure_statuses[key] = {
                            "status": "generated",
                            "path": str(figure_path),
                            "relativePath": str(
                                figure_path.relative_to(base_output_dir)
                            ),
                            "sha256": digest,
                            "sources": [
                                str(
                                    analysis_dir
                                    / "model_comparison_predictions.csv"
                                )
                            ],
                            "reason": "",
                        }
                        fallback_paths[key] = str(figure_path)
                    else:
                        figure_statuses[key] = {
                            "status": "unavailable_with_reason",
                            "path": "",
                            "relativePath": "",
                            "sha256": "",
                            "sources": [],
                            "reason": unavailable_reason,
                        }
                        fallback_paths[key] = ""
                else:
                    figure_statuses[key] = {
                        "status": "unavailable_with_reason",
                        "path": "",
                        "relativePath": "",
                        "sha256": "",
                        "sources": [],
                        "reason": unavailable_reason,
                    }
                    fallback_paths[key] = ""
            pathology_result_manifest = {
                "schema": "huangsir.radiomics.pathology_result_manifest.v1",
                "generatedAt": datetime.now().isoformat(timespec="seconds"),
                "task": task_id,
                "experimentId": experiment_id,
                "status": "unavailable_with_reason",
                "reasonCode": "pathology_result_analysis_api_unavailable",
                "reason": unavailable_reason,
                "manifestPath": str(pathology_result_manifest_path),
                "figures": figure_statuses,
                "pathologistReview": {
                    "status": "pending",
                    "reason": (
                        "Pathologist interpretation is not available because the "
                        "pathology result layer did not complete."
                    ),
                },
                **fallback_paths,
            }
            write_json(pathology_result_manifest_path, pathology_result_manifest)

        outputs = manifest.setdefault("outputs", {})
        pathology_overlay: Dict[str, object] = {
            "pathologyResultManifest": pathology_result_manifest,
            "pathologyResultManifestPath": str(pathology_result_manifest_path),
        }
        outputs["pathologyResultManifest"] = str(pathology_result_manifest_path)
        result_path_keys = set(PATHOLOGY_RESULT_FIGURE_KEYS)
        result_path_keys.update(
            key
            for key, value in pathology_result_manifest.items()
            if key != "manifestPath"
            and str(key).endswith("Path")
            and isinstance(value, str)
        )
        for key in sorted(result_path_keys):
            value = str(pathology_result_manifest.get(key, "") or "")
            pathology_overlay[key] = value
            outputs[key] = value
        # Slide evidence is a downstream overlay, like Deep evidence. Keep
        # the persisted base analysis summary immutable so its publication
        # binding SHA remains valid across advanced/report resume stages.
        result_summary.update(pathology_overlay)
        write_json(manifest_file, manifest)

    style_manifest_path = base_output_dir / "figure_style.json"
    if run_advanced and style_manifest_path.exists():
        try:
            style_manifest = json.loads(style_manifest_path.read_text(encoding="utf-8"))
            style_result = _apply_figure_style_preserving_base_analysis(
                base_output_dir=base_output_dir,
                task_id=task_id,
                experiment_id=experiment_id,
                manifest=manifest,
                style_manifest=style_manifest,
            )
            result_summary["figureStyleRender"] = style_result
            result_summary["figureStyleRenderPath"] = str(
                base_output_dir / "figure_style_render_manifest.json"
            )
            advanced_summary = _persisted_advanced_summary(
                base_output_dir
                / "advanced_validation"
                / "advanced_validation_summary.json",
                None,
                manifest,
            )
            result_summary["advancedValidation"] = advanced_summary
        except Exception as exc:  # noqa: BLE001
            result_summary["figureStyleWarning"] = (
                "结果已完成，但图像风格自动重绘失败：%s" % exc
            )

    # Apply optional figure styling before report rendering so the PDF/DOCX and
    # the exported PNG files describe the same final visual evidence.
    if generate_formal_report:
        from medradiomics.pipeline.step6_reporting import generate_research_report, refresh_report_provenance
        from medradiomics.pipeline.step6_reporting.research_report import EXPLORATORY_REPORT_TITLE

        report_base_index = len(MODEL_PROGRESS_DETAILS) + int(bool(run_advanced))

        def _emit_report_substep(step: int, _total: int) -> None:
            # Map generate_research_report's positional (step, 3) into the global
            # monotonic downstream sequence so the UI advances during rendering.
            index = int(step)
            if 1 <= index <= len(REPORT_STEP_LABELS):
                emit_progress(report_base_index + index, REPORT_STEP_LABELS[index - 1])

        report_summary = generate_research_report(
            manifest_path=manifest_file,
            output_dir=base_output_dir,
            # The renderer may consume verified downstream pointers from the
            # in-memory overlay without mutating the persisted base summary.
            base_summary=result_summary,
            advanced_summary=advanced_summary,
            protocol_config=protocol_config,
            report_progress=_emit_report_substep,
        )
        generated_exploratory_identity = bool(
            str(report_summary.get("researchReadiness", "") or "")
            .strip()
            .casefold()
            .startswith("exploratory")
            or report_summary.get("formalValidationEligible") is False
        )
        report_readiness = merge_exploratory_readiness(
            report_summary,
            summary,
            manifest,
        )
        if report_readiness:
            report_warnings = report_summary.get("warnings", [])
            if not isinstance(report_warnings, list):
                report_warnings = [str(report_warnings)] if report_warnings else []
            readiness_warnings = list(
                report_readiness.get("readinessWarnings", []) or []
            ) or [
                "本次报告包含仅限探索性的来源特征，不可用于正式验证。"
            ]
            if not generated_exploratory_identity:
                # Compatibility fallback for a mocked or older report
                # generator.  The current generator resolves this identity
                # before rendering every format, so its canonical values must
                # be preserved instead of being replaced after the files exist.
                report_summary["title"] = EXPLORATORY_REPORT_TITLE
                report_summary["reportKind"] = "exploratory_analysis"
            report_summary.setdefault("title", EXPLORATORY_REPORT_TITLE)
            report_summary.setdefault("reportKind", "exploratory_analysis")
            report_summary.update(
                {
                    "status": "exploratory_not_formal",
                    "timeZeroContractStatus": str(
                        report_time_zero_contract.get("status", "unverified")
                        or "unverified"
                    ) if experiment_id == "clinical_report" else "not_applicable",
                    "warnings": readiness_warnings + [
                        str(value)
                        for value in report_warnings
                        if str(value).strip()
                        and str(value).strip() not in readiness_warnings
                    ],
                }
            )
            write_json(
                base_output_dir / "formal_report" / "formal_report_summary.json",
                report_summary,
            )
        result_summary["formalReport"] = report_summary
        result_summary["formalReportPath"] = str(
            base_output_dir / "formal_report" / "formal_report_summary.json"
        )
        result_summary["formalReportStage"] = {
            "schema": "huangsir.radiomics.stage_outcome.v1",
            "stage": "formal_report",
            "outcome": "completed",
            "completed": True,
            "baseModelRefit": False,
        }
        # The immutable analysis summary is already final.  Refresh provenance
        # only after report/package bytes have settled.
        refresh_report_provenance(manifest_file, base_output_dir)
        report_stage_index = report_base_index + len(REPORT_PROGRESS_DETAILS)
        completed_downstream_stages = report_stage_index
        emit_progress(report_stage_index, "正式报告")
    return result_summary


def run_basic_modeling_stage(
    manifest_path: object,
    output_dir: Optional[object] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    """Run only the base model stage and persist its resumable summary.

    This public stage is intentionally a thin compatibility wrapper: the base
    model is fit exactly once by ``run_downstream_analysis`` and neither
    advanced validation nor formal reporting is entered.
    """

    return run_downstream_analysis(
        manifest_path=manifest_path,
        output_dir=output_dir,
        run_advanced=False,
        generate_formal_report=False,
        progress_callback=progress_callback,
    )


def _existing_analysis_stage_context(
    manifest_path: object,
    output_dir: Optional[object],
    analysis_summary: Optional[Dict[str, object]],
    protocol_config: Optional[Dict[str, object]],
) -> Tuple[Path, Dict[str, object], Path, Path, Dict[str, object], Dict[str, object]]:
    """Resolve a previously completed base-model stage without refitting it."""

    manifest_file = Path(str(manifest_path))
    manifest = read_json(manifest_file, "队列清单")
    base_output_dir = (
        Path(str(output_dir)) if output_dir else output_dir_from_manifest(manifest)
    )
    validate_manifest_output_binding(
        manifest_file,
        manifest,
        base_output_dir,
        operation="恢复分析阶段",
    )
    summary_path = base_output_dir / "analysis" / "analysis_summary.json"
    summary, summary_digest = _read_json_with_sha256(
        summary_path,
        "基础分析摘要",
    )
    _validate_analysis_summary_identity(summary, manifest)
    _validate_supplied_analysis_summary(
        analysis_summary,
        summary,
        summary_path,
        manifest,
        summary_digest,
    )
    from medradiomics.pipeline.core.protocols import load_protocol_config

    task_id = str(manifest.get("taskId", "") or "")
    experiment_id = str(manifest.get("experimentId", "") or "")
    protocol_path = base_output_dir / "research_protocol.json"
    if not protocol_path.is_file():
        raise PipelineInputError("当前 Output 缺少持久化研究方案，不能恢复分析阶段。")
    protocol = load_protocol_config(
        base_output_dir,
        task_id,
        experiment_id,
        create_default=False,
    )
    _validate_protocol_identity(protocol, manifest)
    if protocol_config is not None:
        if not isinstance(protocol_config, dict) or protocol_config != protocol:
            raise PipelineInputError("调用方研究方案与当前 Output 不一致，已拒绝恢复。")
    return (
        manifest_file,
        manifest,
        base_output_dir,
        summary_path,
        summary,
        protocol,
    )


def run_advanced_validation_stage(
    manifest_path: object,
    output_dir: Optional[object] = None,
    analysis_summary: Optional[Dict[str, object]] = None,
    protocol_config: Optional[Dict[str, object]] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    """Resume advanced validation from an existing analysis summary.

    A readiness failure is a fixed ``not_ready`` outcome and deliberately does
    not emit a completion callback.  Retrying this service never refits the
    base classification or survival model.
    """

    (
        manifest_file,
        manifest,
        base_output_dir,
        summary_path,
        summary,
        protocol,
    ) = _existing_analysis_stage_context(
        manifest_path,
        output_dir,
        analysis_summary,
        protocol_config,
    )
    from medradiomics.pipeline.step5_advanced_validation import run_advanced_validation

    advanced_dir = base_output_dir / "advanced_validation"
    advanced_path = advanced_dir / "advanced_validation_summary.json"
    try:
        advanced_summary = run_advanced_validation(
            manifest_path=manifest_file,
            output_dir=base_output_dir,
            protocol_config=protocol,
        )
    except PipelineInputError as exc:
        advanced_dir.mkdir(parents=True, exist_ok=True)
        advanced_summary = _advanced_not_ready_summary(protocol, exc)
    advanced_summary["schema"] = ADVANCED_SUMMARY_SCHEMA
    advanced_summary["taskId"] = str(manifest.get("taskId", "") or "")
    advanced_summary["experimentId"] = str(
        manifest.get("experimentId", "") or ""
    )
    outcome = _advanced_stage_outcome(advanced_summary)
    advanced_summary["outcome"] = outcome["outcome"]
    advanced_summary["stageCompleted"] = outcome["completed"]
    advanced_summary["baseModelRefit"] = False
    advanced_readiness = merge_exploratory_readiness(
        advanced_summary,
        summary,
        manifest,
    )
    if advanced_readiness:
        existing_warnings = advanced_summary.get("warnings", [])
        if not isinstance(existing_warnings, list):
            existing_warnings = [str(existing_warnings)] if existing_warnings else []
        readiness_warnings = list(
            advanced_readiness.get("readinessWarnings", []) or []
        ) or [
            "本次高级验证使用了仅限探索性的来源特征；数值仅供流程调试，不可升格为正式验证证据。"
        ]
        advanced_summary["warnings"] = readiness_warnings + [
            str(value)
            for value in existing_warnings
            if str(value).strip() and str(value).strip() not in readiness_warnings
        ]
    write_json(advanced_path, advanced_summary)
    manifest.setdefault("outputs", {})["advancedValidation"] = str(advanced_path)
    write_json(manifest_file, manifest)
    result = _stage_result(
        summary,
        summary_path,
        manifest,
        advancedValidation=advanced_summary,
        advancedValidationStage=outcome,
        advancedValidationPath=str(advanced_path),
    )
    if str(manifest.get("experimentId", "") or "") == "clinical_radiomics_dl":
        result.update(
            _build_deep_result_overlay(
                manifest_file=manifest_file,
                manifest=manifest,
                base_output_dir=base_output_dir,
                table=load_modeling_table(manifest, base_output_dir),
                analysis_summary=summary,
                colors=figure_colors(base_output_dir),
            )
        )
    style_manifest_path = base_output_dir / "figure_style.json"
    if style_manifest_path.is_file():
        try:
            style_manifest = read_json(style_manifest_path, "图像风格清单")
            style_result = _apply_figure_style_preserving_base_analysis(
                base_output_dir=base_output_dir,
                task_id=str(manifest.get("taskId", "") or ""),
                experiment_id=str(manifest.get("experimentId", "") or ""),
                manifest=manifest,
                style_manifest=style_manifest,
            )
            result["figureStyleRender"] = style_result
            result["figureStyleRenderPath"] = str(
                base_output_dir / "figure_style_render_manifest.json"
            )
            advanced_summary = _persisted_advanced_summary(
                advanced_path,
                None,
                manifest,
            )
            result["advancedValidation"] = advanced_summary
        except Exception as exc:  # noqa: BLE001
            result["figureStyleWarning"] = (
                "高级验证已完成，但图像风格自动重绘失败：%s" % exc
            )
    if bool(outcome["completed"]) and progress_callback is not None:
        progress_callback(1, 1, "高级验证")
    return result


def run_formal_report_stage(
    manifest_path: object,
    output_dir: Optional[object] = None,
    analysis_summary: Optional[Dict[str, object]] = None,
    advanced_summary: Optional[Dict[str, object]] = None,
    protocol_config: Optional[Dict[str, object]] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    """Generate a formal report from persisted summaries without model refit."""

    (
        manifest_file,
        manifest,
        base_output_dir,
        summary_path,
        summary,
        protocol,
    ) = _existing_analysis_stage_context(
        manifest_path,
        output_dir,
        analysis_summary,
        protocol_config,
    )
    # The immutable base summary is restored from disk; downstream Deep
    # evidence travels as a queue-bound stage overlay into report rendering.
    summary.update(_bound_deep_result_overlay(analysis_summary, manifest))
    advanced_path = (
        base_output_dir
        / "advanced_validation"
        / "advanced_validation_summary.json"
    )
    advanced = _persisted_advanced_summary(
        advanced_path,
        advanced_summary,
        manifest,
    )

    from medradiomics.pipeline.step6_reporting import generate_research_report, refresh_report_provenance
    from medradiomics.pipeline.step6_reporting.research_report import EXPLORATORY_REPORT_TITLE

    report_total = len(REPORT_PROGRESS_DETAILS)

    def _emit_report_substep(step: int, _total: int) -> None:
        # Resume path: only the report runs, so its sub-steps are the whole
        # progress budget.  Forward the raw callback with report-local counts.
        index = int(step)
        if progress_callback is not None and 1 <= index <= len(REPORT_STEP_LABELS):
            progress_callback(index, report_total, REPORT_STEP_LABELS[index - 1])

    report_summary = generate_research_report(
        manifest_path=manifest_file,
        output_dir=base_output_dir,
        base_summary=summary,
        advanced_summary=advanced,
        protocol_config=protocol,
        report_progress=_emit_report_substep,
    )
    generated_exploratory_identity = bool(
        str(report_summary.get("researchReadiness", "") or "")
        .strip()
        .casefold()
        .startswith("exploratory")
        or report_summary.get("formalValidationEligible") is False
    )
    report_readiness = merge_exploratory_readiness(
        report_summary,
        summary,
        manifest,
    )
    if report_readiness:
        report_warnings = report_summary.get("warnings", [])
        if not isinstance(report_warnings, list):
            report_warnings = [str(report_warnings)] if report_warnings else []
        readiness_warnings = list(
            report_readiness.get("readinessWarnings", []) or []
        ) or ["本次报告包含仅限探索性的来源特征，不可用于正式验证。"]
        if not generated_exploratory_identity:
            report_summary["title"] = EXPLORATORY_REPORT_TITLE
            report_summary["reportKind"] = "exploratory_analysis"
        report_summary.setdefault("title", EXPLORATORY_REPORT_TITLE)
        report_summary.setdefault("reportKind", "exploratory_analysis")
        report_time_zero_contract = (
            manifest.get("reportTimeZeroContract", {})
            if isinstance(manifest.get("reportTimeZeroContract", {}), dict)
            else {}
        )
        experiment_id = str(
            manifest.get("experimentId", "clinical_radiomics")
            or "clinical_radiomics"
        )
        report_summary.update(
            {
                "status": "exploratory_not_formal",
                "timeZeroContractStatus": (
                    str(report_time_zero_contract.get("status", "unverified") or "unverified")
                    if experiment_id == "clinical_report"
                    else "not_applicable"
                ),
                "warnings": readiness_warnings
                + [
                    str(value)
                    for value in report_warnings
                    if str(value).strip()
                    and str(value).strip() not in readiness_warnings
                ],
            }
        )
        write_json(
            base_output_dir / "formal_report" / "formal_report_summary.json",
            report_summary,
        )
    formal_report_path = str(
        base_output_dir / "formal_report" / "formal_report_summary.json"
    )
    formal_report_stage = {
        "schema": "huangsir.radiomics.stage_outcome.v1",
        "stage": "formal_report",
        "outcome": "completed",
        "completed": True,
        "baseModelRefit": False,
    }
    refresh_report_provenance(manifest_file, base_output_dir)
    if progress_callback is not None:
        progress_callback(report_total, report_total, "正式报告")
    return _stage_result(
        summary,
        summary_path,
        manifest,
        formalReport=report_summary,
        formalReportPath=formal_report_path,
        formalReportStage=formal_report_stage,
        advancedValidation=advanced,
        advancedValidationPath=str(advanced_path) if advanced else "",
    )
