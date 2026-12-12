"""Reporting-standards self-assessment (METRICS + CLEAR mapping).

This does NOT reproduce the METRICS or CLEAR instruments verbatim — those are
published checklists. Instead it defines an original, domain-organized set of
requirements paraphrased from their themes, and auto-scores each against the
actual pipeline run (which figures/validations were produced), so the report can
carry an honest "what we satisfied / what still needs manual work" self-check.

Sources (cite in the report, do not copy their item text):
- METRICS (EuSoMII 2024): https://doi.org/10.1186/s13244-023-01572-w
- CLEAR (ESR/EuSoMII 2023): https://doi.org/10.1186/s13244-023-01415-8

Research layer: never imports streamlit. Python 3.7 compatible.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Callable, Dict, List, Tuple

from medradiomics.pipeline.core.advanced_validation_evidence import validate_advanced_curve_evidence
from medradiomics.pipeline.core.research_readiness import is_completed_advanced_validation
from medradiomics.pipeline.core.safe_paths import UnsafePathError, require_regular_file_no_reparse
from medradiomics.pipeline.step6_reporting.survival_outcome_contract import (
    build_survival_outcome_contract,
)


STATUS_MET = "满足"
STATUS_PARTIAL = "部分"
STATUS_TODO = "待补充"
STATUS_NA = "不适用"

SOURCES = [
    {"label": "METRICS (EuSoMII 2024)", "url": "https://doi.org/10.1186/s13244-023-01572-w"},
    {"label": "CLEAR (ESR/EuSoMII 2023)", "url": "https://doi.org/10.1186/s13244-023-01415-8"},
    {"label": "IBSI", "url": "https://theibsi.github.io/"},
    {"label": "TRIPOD+AI", "url": "https://www.bmj.com/content/385/bmj-2023-078378"},
    {"label": "PROBAST+AI", "url": "https://www.bmj.com/content/388/bmj-2024-082505"},
    {"label": "FUTURE-AI", "url": "https://www.bmj.com/content/388/bmj-2024-081554"},
    {"label": "RQS 2.0", "url": "https://www.nature.com/articles/s41571-025-01067-1"},
]

RADIOMICS_ROUTES = {"clinical_radiomics", "clinical_radiomics_dl"}
IBSI_BENCHMARK_SCHEMA = "huangsir.radiomics.ibsi_reference_benchmark.v1"
INTERNAL_VALIDATION_MODES = {
    "nested_cv",
    "repeated_nested_cv",
    "stratified_holdout",
    "internal_external_center",
}
CENTER_HOLDOUT_MODES = {"external_center", "internal_external_center"}


def _summary(context: Dict[str, object], name: str) -> Dict[str, object]:
    value = context.get(name, {})
    return value if isinstance(value, dict) else {}


def _completed_advanced_summary(context: Dict[str, object]) -> Dict[str, object]:
    value = _summary(context, "advanced")
    return value if is_completed_advanced_validation(value) else {}


def _is_finite_number(value: object) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError, OverflowError):
        return False


def _output_root(context: Dict[str, object]):
    manifest = context.get("manifest", {})
    manifest = manifest if isinstance(manifest, dict) else {}
    outputs = manifest.get("outputs", {})
    outputs = outputs if isinstance(outputs, dict) else {}
    value = str(outputs.get("outputDir", "") or "").strip()
    return Path(value) if value else None


def _safe_current_output_file(
    context: Dict[str, object],
    summary: Dict[str, object],
    key: str,
):
    """Bind one declared artifact to a safe regular file in this run's Output."""

    value = str(summary.get(key, "") or "").strip()
    output_root = _output_root(context)
    if not value or output_root is None:
        return None
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = output_root / candidate
    candidate = Path(os.path.abspath(str(candidate)))
    try:
        safe_path = require_regular_file_no_reparse(candidate, root_value=output_root)
        stat_result = safe_path.lstat()
        if stat_result.st_size <= 0:
            return None
        if int(getattr(stat_result, "st_nlink", 1) or 0) != 1:
            return None
        return safe_path
    except (OSError, UnsafePathError):
        return None


def _path_exists(context: Dict[str, object], summary: Dict[str, object], key: str) -> bool:
    return _safe_current_output_file(context, summary, key) is not None


def _is_independent_external(summary: Dict[str, object]) -> bool:
    """Do not promote self-asserted booleans to independent external evidence.

    The current pipeline has no canonical two-cohort provenance contract that
    binds a development queue and an independently acquired validation queue.
    Until that contract exists, every center holdout is same-source evidence.
    """

    del summary
    return False


def _evaluation_binding(source: str, summary: Dict[str, object]) -> Dict[str, object]:
    raw_mode = str(summary.get("validationMode", "") or "")
    if raw_mode in CENTER_HOLDOUT_MODES:
        is_independent = raw_mode == "external_center" and _is_independent_external(summary)
        mode = "independent_external" if is_independent else "center_holdout_same_source"
        mode_label = "独立外部验证" if is_independent else "内部-外部/按中心留出验证（同一来源）"
    else:
        mode = raw_mode
        mode_label = raw_mode
    samples = summary.get("validationSamples")
    if not _is_finite_number(samples):
        samples = None
    return {
        "source": source,
        "sourceLabel": "高级验证队列" if source == "advanced" else "主模型评估队列",
        "mode": mode,
        "modeLabel": mode_label,
        "samples": int(float(samples)) if samples is not None else None,
    }


def _binding_text(binding: Dict[str, object]) -> str:
    if not binding:
        return "未绑定评估队列"
    parts = [str(binding.get("sourceLabel", "评估队列")), str(binding.get("modeLabel", "") or binding.get("mode", "") or "模式未记录")]
    if binding.get("samples") is not None:
        parts.append("n={0}".format(binding["samples"]))
    return " · ".join(parts)


def _primary_evaluation(context: Dict[str, object]) -> Tuple[Dict[str, object], Dict[str, object]]:
    """Return one evaluation summary and its binding.

    Advanced validation, when successful, is the report's primary evaluation.
    Base figures are deliberately not used to fill missing diagnostics for that
    different cohort/mode.
    """
    advanced = _completed_advanced_summary(context)
    advanced_mode = str(advanced.get("validationMode", "") or "")
    if advanced_mode:
        return advanced, _evaluation_binding("advanced", advanced)
    base = _summary(context, "base")
    base_mode = str(base.get("validationMode", "") or "")
    if base_mode:
        return base, _evaluation_binding("base", base)
    return {}, {}


def _internal_evaluation(context: Dict[str, object]) -> Tuple[Dict[str, object], Dict[str, object]]:
    advanced = _completed_advanced_summary(context)
    advanced_mode = str(advanced.get("validationMode", "") or "")
    if (
        advanced_mode in INTERNAL_VALIDATION_MODES
        or (advanced_mode == "external_center" and not _is_independent_external(advanced))
    ):
        return advanced, _evaluation_binding("advanced", advanced)
    base = _summary(context, "base")
    base_mode = str(base.get("validationMode", "") or "")
    if base_mode in INTERNAL_VALIDATION_MODES or base_mode.startswith("out_of_fold_"):
        return base, _evaluation_binding("base", base)
    return {}, {}


def _bound(status: str, evidence: str, binding: Dict[str, object]):
    return status, evidence, binding


def _has(context: Dict[str, object], key: str) -> bool:
    base = _summary(context, "base")
    advanced = _completed_advanced_summary(context)
    return _path_exists(context, base, key) or _path_exists(context, advanced, key)


def _validation_mode(context: Dict[str, object]) -> str:
    _, binding = _primary_evaluation(context)
    return str(binding.get("mode", "") or "")


def _assess_design(context):
    task_id = str(context.get("taskId", "") or "")
    if task_id == "classification":
        manifest = context.get("manifest", {})
        manifest = manifest if isinstance(manifest, dict) else {}
        clinical_schema = manifest.get("clinicalSchema", {})
        clinical_schema = clinical_schema if isinstance(clinical_schema, dict) else {}
        manifest_target = str(clinical_schema.get("classificationTarget", "") or "").strip()

        observed_targets = []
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
        for source in ("base", "advanced"):
            summary = _summary(context, source)
            has_execution_evidence = any(
                key in summary and summary.get(key) not in (None, "")
                for key in execution_keys
            )
            value = summary.get("targetColumn")
            if value in (None, ""):
                value = summary.get("target")
            target = str(value or "").strip()
            if target:
                observed_targets.append((source, target))
            elif has_execution_evidence:
                missing_target_sources.append(source)

        observed_text = "、".join(
            "{0}={1}".format(source, target)
            for source, target in observed_targets
        ) or "未记录"
        evidence = "manifest classificationTarget={0}；模型摘要目标={1}".format(
            manifest_target or "未提供",
            observed_text,
        )
        if not manifest_target:
            return (
                STATUS_TODO,
                evidence + "；队列清单未锁定分类目标列，不能证明本次分析结局与研究设计一致。",
            )
        if not observed_targets:
            return (
                STATUS_TODO,
                evidence + "；主模型和高级验证均未记录实际目标列，无法核对执行绑定。",
            )
        if any(target != manifest_target for _, target in observed_targets):
            return (
                STATUS_TODO,
                evidence + "；队列清单与实际模型目标冲突，分类结果必须停止解释并回查。",
            )
        if missing_target_sources:
            return (
                STATUS_TODO,
                evidence
                + "；{0} 已记录分类执行结果却缺少目标列，无法核对全部执行绑定。".format(
                    "、".join(missing_target_sources)
                ),
            )
        return (
            STATUS_PARTIAL,
            evidence
            + "；目标列已与实际执行一致，但参考标准定义、判定时间窗及盲法仍需研究者人工核验。",
        )
    if task_id != "survival":
        return (STATUS_TODO, "任务类型未能绑定为分类或生存分析：{0}".format(task_id or "未提供"))

    contract = build_survival_outcome_contract(
        context.get("manifest", {}) if isinstance(context.get("manifest", {}), dict) else {},
        context.get("protocol", {}) if isinstance(context.get("protocol", {}), dict) else {},
        _summary(context, "base"),
        _summary(context, "advanced"),
        task_id,
    )
    endpoint_id = str(contract.get("endpointId", "") or "未提供")
    time_column = str(contract.get("timeColumn", "") or "未提供")
    event_column = str(contract.get("eventColumn", "") or "未提供")
    time_zero = contract.get("timeZero", {})
    time_zero = time_zero if isinstance(time_zero, dict) else {}
    time_zero_status = str(contract.get("timeZeroStatus", "") or "未提供")
    time_unit = str(contract.get("timeUnit", "") or "").strip()
    time_unit_status = str(contract.get("timeUnitStatus", "") or "").strip()
    if time_unit_status == "conflict":
        time_unit_detail = "冲突"
    elif time_unit and time_unit_status in {"declared", "bound", "verified"}:
        time_unit_detail = time_unit
    else:
        time_unit_detail = "单位未声明"
    time_zero_detail = str(
        contract.get("timeZeroDefinition", "")
        or time_zero.get("currentExecution", "")
        or "未提供"
    )
    evidence = (
        "生存终点 ID={0}；time 列={1}；event 列={2}；"
        "随访时间单位={3}；time-zero 状态={4}（{5}）"
    ).format(
        endpoint_id,
        time_column,
        event_column,
        time_unit_detail,
        time_zero_status,
        time_zero_detail,
    )
    if time_unit_status == "conflict":
        return (
            STATUS_TODO,
            evidence + "；随访时间单位在清单与分析摘要中冲突，必须停止解释并回查。",
        )
    if (
        contract.get("outcomeDefinitionComplete") is True
        and time_unit
        and time_unit_status in {"declared", "bound", "verified"}
    ):
        return (STATUS_MET, evidence)
    if contract.get("columnsBoundToExecution") is True:
        missing_parts = []
        if not time_unit or time_unit_status not in {"declared", "bound", "verified"}:
            missing_parts.append("随访时间单位未声明，系统未猜测")
        if time_zero_status != "verified":
            missing_parts.append("预测起点尚无系统验证的可复现定义")
        if not missing_parts:
            missing_parts.append("结局定义仍有未完成的系统验证项")
        return (
            STATUS_PARTIAL,
            evidence + "；列对已绑定实际分析，但" + "；".join(missing_parts) + "。",
        )
    return (
        STATUS_TODO,
        evidence + "；缺少完整且与实际分析一致的 endpoint/time/event 证据，不能称结局定义已明确。",
    )


def _assess_cohort_flow(context):
    if _has(context, "cohortFlowPath"):
        return (
            STATUS_PARTIAL,
            "当前 Output 的 cohort_flow.png 仅记录技术匹配、缺失与数据划分例数；"
            "尚不能证明研究方案中的完整纳入/排除标准及逐项排除原因",
        )
    return (STATUS_PARTIAL, "建议补充完整研究纳排标准、逐项排除原因与队列流程图")


def _assess_table_one(context):
    if _has(context, "tableOnePath"):
        return (STATUS_MET, "table_one 记录基线特征与组间比较")
    return (STATUS_PARTIAL, "建议补充基线特征表 Table 1")


def _assess_harmonization(context):
    advanced = _completed_advanced_summary(context)
    center = str(advanced.get("centerColumn", "") or "")
    folds = advanced.get("harmonizationFolds", [])
    folds = folds if isinstance(folds, list) else []
    fold_rows = [item for item in folds if isinstance(item, dict)]
    applied = [item for item in fold_rows if str(item.get("status", "")) == "applied"]
    binding = _evaluation_binding("advanced", advanced) if advanced.get("validationMode") else {}
    if fold_rows and len(applied) == len(fold_rows):
        return _bound(
            STATUS_MET,
            "{0} 个评估折均记录训练折拟合、验证折变换的 ComBat 证据".format(len(fold_rows)),
            binding,
        )
    if fold_rows:
        return _bound(
            STATUS_PARTIAL,
            "仅 {0}/{1} 个评估折记录 fold-local ComBat；full-data 模型存档不作为防泄漏证据".format(
                len(applied), len(fold_rows)
            ),
            binding,
        )
    if center:
        return _bound(
            STATUS_PARTIAL,
            "识别到中心字段 {0}，但没有 harmonizationFolds 证据；full-data ComBat 产物不能证明折内处理".format(center),
            binding,
        )
    return (STATUS_NA, "未识别到多中心字段，无需批次校正")


def _assess_feature_reproducibility(context):
    return (STATUS_TODO, "尚未计算分割扰动/重测 ICC，建议补充特征稳健性评估")


def _assess_ibsi(context):
    experiment_id = str(context.get("experimentId", ""))
    if experiment_id in RADIOMICS_ROUTES:
        manifest = context.get("manifest", {}) if isinstance(context.get("manifest", {}), dict) else {}
        outputs = manifest.get("outputs", {}) if isinstance(manifest.get("outputs", {}), dict) else {}
        output_dir = str(outputs.get("outputDir", "") or "").strip()
        output_root = Path(output_dir) if output_dir else None
        canonical_issue = ""

        def _canonical_file(path):
            try:
                path.lstat()
            except FileNotFoundError:
                return None
            except OSError:
                raise UnsafePathError("canonical 证据元数据不可读取：{0}".format(path))
            safe_path = require_regular_file_no_reparse(path, root_value=output_root)
            if safe_path.stat().st_size <= 0:
                return None
            return safe_path

        def _digest(path):
            sha256 = hashlib.sha256()
            try:
                with path.open("rb") as handle:
                    while True:
                        chunk = handle.read(1024 * 1024)
                        if not chunk:
                            break
                        sha256.update(chunk)
            except OSError:
                return ""
            return sha256.hexdigest()

        # Only the canonical parameter snapshot in the current Output can bind
        # a benchmark.  A stale path advertised by a summary must not certify
        # the current run.
        canonical_parameter = (
            output_root / "feature_extraction_parameters.json" if output_root is not None else None
        )
        parameter_paths = []
        if canonical_parameter is not None:
            try:
                parameter_path = _canonical_file(canonical_parameter)
            except UnsafePathError:
                canonical_issue = "当前 Output 的 canonical 参数证据路径不安全"
            else:
                if parameter_path is not None:
                    parameter_paths.append(parameter_path)
        parameter_hashes = {_digest(path) for path in parameter_paths}
        parameter_hashes.discard("")
        benchmark_paths = []
        if output_root is not None:
            for name in (
                "ibsi_benchmark.json",
                "ibsi_benchmark_results.json",
                "ibsi_reference_benchmark.json",
            ):
                try:
                    benchmark_path = _canonical_file(output_root / name)
                except UnsafePathError:
                    canonical_issue = "当前 Output 的 canonical IBSI benchmark 路径不安全"
                    break
                if benchmark_path is not None:
                    benchmark_paths.append(benchmark_path)
                    break

        def _meaningful(value):
            text = str(value or "").strip()
            return text if text.casefold() not in {"", "unknown", "none", "n/a", "na", "未提供"} else ""

        def _coverage_integer(value):
            if isinstance(value, bool) or not _is_finite_number(value):
                return None
            numeric = float(value)
            integer = int(numeric)
            return integer if numeric == integer and integer >= 0 else None

        def _validate_benchmark(path):
            try:
                payload = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                return False, "JSON 无法读取", 0
            if not isinstance(payload, dict) or str(payload.get("schema", "") or "") != IBSI_BENCHMARK_SCHEMA:
                return False, "schema 无效", 0
            if str(payload.get("status", "") or "").strip().casefold() != "passed":
                return False, "status 不是 passed", 0
            software = payload.get("software", {})
            if not isinstance(software, dict) or not _meaningful(software.get("name")) or not _meaningful(software.get("version")):
                return False, "缺少软件名称或版本", 0
            evidence = payload.get("evidence", {})
            if not isinstance(evidence, dict):
                return False, "evidence 不是 object", 0
            reference = payload.get("reference", {})
            reference = reference if isinstance(reference, dict) else {}
            reference_name = _meaningful(
                reference.get("dataset")
                or reference.get("name")
                or evidence.get("referenceDataset")
            )
            reference_version = _meaningful(
                reference.get("version") or evidence.get("referenceVersion")
            )
            if not reference_name or not reference_version:
                return False, "缺少 reference 数据集或版本", 0
            parameter_hash = str(
                payload.get("featureExtractionParametersSha256", "")
                or evidence.get("featureExtractionParametersSha256", "")
                or ""
            ).strip().lower()
            if parameter_hash not in parameter_hashes:
                return False, "未绑定本次 feature_extraction_parameters.json SHA-256", 0
            comparisons = evidence.get("comparisons", evidence.get("featureComparisons", []))
            if not isinstance(comparisons, list) or not comparisons:
                return False, "缺少逐项 comparison", 0
            computed_passes = 0
            for comparison in comparisons:
                if not isinstance(comparison, dict) or not _meaningful(comparison.get("feature")):
                    return False, "comparison 缺少 feature", 0
                actual = comparison.get("actual")
                expected = comparison.get("reference")
                tolerance = comparison.get("tolerance")
                if any(isinstance(value, bool) for value in (actual, expected, tolerance)) or not all(
                    _is_finite_number(value) for value in (actual, expected, tolerance)
                ):
                    return False, "comparison actual/reference/tolerance 必须为有限数值", 0
                actual_value = float(actual)
                expected_value = float(expected)
                tolerance_value = float(tolerance)
                if tolerance_value < 0:
                    return False, "comparison tolerance 不能为负", 0
                difference = abs(actual_value - expected_value)
                declared_difference = comparison.get("absoluteDifference")
                if declared_difference is not None and (
                    not _is_finite_number(declared_difference)
                    or not math.isclose(
                        float(declared_difference),
                        difference,
                        rel_tol=1e-12,
                        abs_tol=1e-12,
                    )
                ):
                    return False, "comparison 差值与 actual/reference 不一致", 0
                within_tolerance = difference < tolerance_value or math.isclose(
                    difference,
                    tolerance_value,
                    rel_tol=1e-12,
                    abs_tol=1e-12,
                )
                if "withinTolerance" in comparison and comparison.get("withinTolerance") is not within_tolerance:
                    return False, "withinTolerance 与重算结果不一致", 0
                computed_passes += int(within_tolerance)
            coverage = payload.get("coverage", evidence.get("coverage", {}))
            if not isinstance(coverage, dict):
                return False, "缺少 coverage", 0
            expected_count = _coverage_integer(coverage.get("expected"))
            evaluated_count = _coverage_integer(coverage.get("evaluated"))
            passed_count = _coverage_integer(coverage.get("passed"))
            comparison_count = len(comparisons)
            if (
                expected_count != comparison_count
                or evaluated_count != comparison_count
                or passed_count != computed_passes
                or computed_passes != comparison_count
            ):
                return False, "coverage 与重算的比较数量/通过数量不一致", 0
            return True, "", comparison_count

        validated_benchmarks = [_validate_benchmark(path) for path in benchmark_paths]
        valid_benchmark = next((item for item in validated_benchmarks if item[0]), None)
        if parameter_paths and valid_benchmark:
            return (
                STATUS_PARTIAL,
                "提取参数 SHA-256 已绑定，且 {0} 项有限数值比较经重算自洽；但 reference bundle "
                "身份仍来自本次运行文件自声明，尚未绑定系统内置或可信官方 IBSI reference bundle，"
                "因此不能认证 IBSI 合规".format(
                    valid_benchmark[2]
                ),
            )
        if parameter_paths:
            if benchmark_paths:
                reasons = sorted({item[1] for item in validated_benchmarks if item[1]})
                return (
                    STATUS_PARTIAL,
                    "提取参数已留档，但 IBSI benchmark 未通过独立校验：{0}".format(
                        "；".join(reasons) if reasons else "证据无效"
                    ),
                )
            return (
                STATUS_PARTIAL,
                "提取参数已留档，但{0}；参数文件本身不能证明 IBSI 一致性".format(
                    canonical_issue
                    or "未找到当前 Output 根目录的 canonical IBSI reference benchmark 结果"
                ),
            )
        if benchmark_paths:
            return (STATUS_PARTIAL, "已找到 IBSI benchmark，但缺少可绑定的本次 feature_extraction_parameters.json")
        if canonical_issue:
            return (STATUS_PARTIAL, canonical_issue + "，拒绝据此认证 IBSI 一致性")
        return (STATUS_TODO, "缺少实际提取参数与 IBSI reference benchmark 证据，不能宣称 IBSI 合规")
    if experiment_id == "clinical_habitat":
        return (STATUS_NA, "生境路线使用体素级多通道描述符与聚类，不将其冒充 IBSI 手工 Radiomics")
    return (STATUS_NA, "本路线使用表征/嵌入特征，非手工 IBSI 特征")


def _base_preprocessing_contract(summary: Dict[str, object], mode: str):
    engineering = summary.get("featureEngineering", {})
    engineering = engineering if isinstance(engineering, dict) else {}
    if mode == "stratified_holdout":
        valid = engineering.get("schemaFitScope") == "training_only"
        return valid, (
            "留出评估的 featureEngineering.schemaFitScope=training_only"
            if valid
            else "留出评估未证明 featureEngineering.schemaFitScope=training_only"
        )
    if mode.startswith("out_of_fold_"):
        fold_schemas = engineering.get("oofFoldSchemas", [])
        fold_schemas = fold_schemas if isinstance(fold_schemas, list) else []
        fold_rows = [item for item in fold_schemas if isinstance(item, dict)]
        valid = bool(
            engineering.get("oofPreprocessing") == "fold_local"
            and fold_rows
            and len(fold_rows) == len(fold_schemas)
            and all(item.get("schemaFitScope") == "training_only" for item in fold_rows)
        )
        return valid, (
            "OOF 评估明确记录 oofPreprocessing=fold_local，且 {0} 个折 schema 均为 training_only".format(
                len(fold_rows)
            )
            if valid
            else "OOF 评估缺少完整折内证据：必须声明 oofPreprocessing=fold_local，且每个 "
            "oofFoldSchemas.schemaFitScope=training_only"
        )
    return False, "当前 base 验证模式没有可机器核验的 training-only/fold-local 预处理证据"


def _assess_leakage(context):
    evaluation, binding = _primary_evaluation(context)
    mode = str(binding.get("mode", "") or "")
    source = str(binding.get("source", "") or "")
    if source == "advanced":
        fold_schemas = evaluation.get("outerFoldSchemas", [])
        fold_schemas = fold_schemas if isinstance(fold_schemas, list) else []
        fold_rows = [item for item in fold_schemas if isinstance(item, dict)]
        valid = bool(
            evaluation.get("evaluationPreprocessing") == "outer_fold_local"
            and fold_rows
            and len(fold_rows) == len(fold_schemas)
            and all(item.get("schemaFitScope") == "training_only" for item in fold_rows)
        )
        if valid:
            return _bound(
                STATUS_MET,
                "高级评估明确记录 evaluationPreprocessing=outer_fold_local，且 {0} 个外层折 schema 均为 training_only".format(
                    len(fold_rows)
                ),
                binding,
            )
        return _bound(
            STATUS_PARTIAL,
            "高级评估缺少完整的 outer-fold-local 预处理证据：必须声明 "
            "evaluationPreprocessing=outer_fold_local，且每个 outerFoldSchemas.schemaFitScope=training_only",
            binding,
        )
    if source == "base":
        valid, detail = _base_preprocessing_contract(evaluation, mode)
        return _bound(STATUS_MET if valid else STATUS_PARTIAL, detail, binding)
    return _bound(
        STATUS_PARTIAL,
        "当前验证模式没有可机器核验的 training-only/fold-local 预处理证据",
        binding,
    )


def _assess_epv(context):
    base = _summary(context, "base")
    if str(context.get("taskId", "")) != "survival":
        source = base
        class_counts = source.get("classCounts", {})
        if not isinstance(class_counts, dict) or not class_counts:
            total_value = source.get("samples")
            total_text = str(int(float(total_value))) if _is_finite_number(total_value) else "未知"
            return (
                STATUS_TODO,
                "分类总 n={0}；每类 n 未记录，无法核对类别承载能力；且当前没有预设样本量论证".format(
                    total_text
                ),
            )
        normalized_counts = []
        for label, raw_count in class_counts.items():
            if isinstance(raw_count, bool) or not _is_finite_number(raw_count):
                return (STATUS_TODO, "分类 classCounts 含非有限数值，无法核对总 n/每类 n")
            numeric = float(raw_count)
            count = int(numeric)
            if numeric != count or count < 1:
                return (STATUS_TODO, "分类 classCounts 必须为正整数，无法核对总 n/每类 n")
            normalized_counts.append((str(label), count))
        observed_total = sum(count for _, count in normalized_counts)
        declared_total = source.get("samples")
        if _is_finite_number(declared_total) and float(declared_total) != float(observed_total):
            return (
                STATUS_TODO,
                "分类总 n={0} 与每类 n 合计 {1} 冲突，必须回查样本统计".format(
                    int(float(declared_total)), observed_total
                ),
            )
        per_class = "、".join(
            "{0}={1}".format(label, count)
            for label, count in sorted(normalized_counts, key=lambda item: item[0])
        )
        minimum_class = min(count for _, count in normalized_counts)
        evidence = "分类总 n={0}；每类 n：{1}".format(observed_total, per_class)
        if observed_total < 30 or minimum_class < 8:
            return (
                STATUS_TODO,
                evidence
                + "；低于本系统分层留出运行基线（总 n≥30 且最小类 n≥8），仅可作探索性分析；"
                "该运行基线不是正式研究样本量论证",
            )
        return (
            STATUS_PARTIAL,
            evidence
            + "；达到本系统分层留出运行基线，但未提供预设的样本量/效能依据，不能视为正式样本量充分性证明",
        )
    events = base.get("events")
    selected = base.get("selectedFeatures")
    try:
        events = float(events)
        selected = max(1.0, float(selected))
    except (TypeError, ValueError):
        return (STATUS_PARTIAL, "事件/特征比未知，建议核对 EPV")
    epv = events / selected
    if epv >= 10:
        return (STATUS_MET, f"事件/入模特征比 EPV≈{epv:.1f}（≥10）")
    return (STATUS_PARTIAL, f"事件/入模特征比 EPV≈{epv:.1f}（<10，建议增强正则或扩样）")


def _assess_modeling(context):
    base_summary = _summary(context, "base")
    advanced_summary = _completed_advanced_summary(context)
    summaries = [base_summary]
    if advanced_summary:
        summaries.append(advanced_summary)
    for summary in summaries:
        if "effectiveInnerFolds" in summary:
            try:
                effective_folds = int(summary.get("effectiveInnerFolds"))
            except (TypeError, ValueError):
                effective_folds = 0
            if effective_folds < 2:
                return (
                    STATUS_PARTIAL,
                    "模型已生成，但 effectiveInnerFolds={0}，未形成可用的内层超参数验证".format(
                        effective_folds
                    ),
                )
        for key in ("use_cv", "useCV"):
            if key not in summary:
                continue
            value = summary.get(key)
            if value is False or str(value).strip().casefold() in {"false", "0", "no"}:
                return (
                    STATUS_PARTIAL,
                    "模型已生成，但 {0}=false，不能宣称完成内层超参数验证".format(key),
                )

    def _validate_search_csv(path, kind):
        try:
            with path.open("r", newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                rows = [
                    row
                    for row in reader
                    if isinstance(row, dict) and any(str(value or "").strip() for value in row.values())
                ]
                headers = list(reader.fieldnames or [])
        except (OSError, UnicodeError, csv.Error):
            return False, 0, "CSV 无法读取"
        if len(rows) < 2:
            return False, len(rows), "搜索 CSV 少于两个候选"
        score_column = next(
            (name for name in ("meanScore", "meanCIndex", "score", "auc", "cIndex") if name in headers),
            "",
        )
        if not score_column:
            return False, len(rows), "搜索 CSV 缺少评分列"
        if kind == "innerSearchPath":
            if "outerFold" not in headers:
                return False, len(rows), "inner_search 缺少 outerFold"
            parameter_columns = [name for name in ("featureCount", "C", "penalizer") if name in headers]
            if "featureCount" not in parameter_columns or not any(
                name in parameter_columns for name in ("C", "penalizer")
            ):
                return False, len(rows), "inner_search 缺少有限调参列"
        elif kind == "classificationPenaltyValidationPath":
            parameter_columns = ["C"] if "C" in headers else []
            if not parameter_columns:
                return False, len(rows), "分类 penalty 搜索缺少 C"
            if "validFolds" not in headers:
                return False, len(rows), "分类 penalty 搜索缺少 validFolds"
            if "preprocessingScope" not in headers:
                return False, len(rows), "分类 penalty 搜索缺少 preprocessingScope"
        else:
            parameter_columns = ["penalizer"] if "penalizer" in headers else []
            if not parameter_columns:
                return False, len(rows), "penalty 搜索缺少 penalizer"
        candidates = set()
        for row in rows:
            if kind == "innerSearchPath":
                outer_fold = str(row.get("outerFold", "") or "").strip()
                if outer_fold.casefold() in {"", "nan", "none", "null"}:
                    return False, len(rows), "inner_search 含无效 outerFold"
            elif kind == "classificationPenaltyValidationPath":
                if str(row.get("preprocessingScope", "") or "").strip() != "inner_training_fold":
                    return False, len(rows), "分类 penalty 搜索未证明 preprocessingScope=inner_training_fold"
            score = row.get(score_column)
            parameters = [row.get(name) for name in parameter_columns]
            if (
                isinstance(score, bool)
                or any(isinstance(value, bool) for value in parameters)
                or not _is_finite_number(score)
                or not all(_is_finite_number(value) for value in parameters)
            ):
                return False, len(rows), "搜索 CSV 含 NaN/Inf 或非数值评分/参数"
            if "validFolds" in headers and (
                not _is_finite_number(row.get("validFolds"))
                or float(row.get("validFolds")) <= 0
            ):
                return False, len(rows), "搜索 CSV 没有有效内层折评分"
            candidates.add(tuple(float(value) for value in parameters))
        if len(candidates) < 2:
            return False, len(rows), "搜索 CSV 没有至少两个不同的有限候选"
        return True, len(candidates), ""

    manifest = context.get("manifest", {}) if isinstance(context.get("manifest", {}), dict) else {}
    outputs = manifest.get("outputs", {}) if isinstance(manifest.get("outputs", {}), dict) else {}
    output_dir = str(outputs.get("outputDir", "") or "").strip()
    output_root = Path(output_dir) if output_dir else None
    classification_task = str(context.get("taskId", "") or "") == "classification"

    candidate_results = []
    canonical_candidates = (
        (
            base_summary,
            "penaltyValidationPath",
            output_root
            / "analysis"
            / (
                "classification_penalty_validation.csv"
                if classification_task
                else "cox_penalty_validation.csv"
            )
            if output_root is not None
            else None,
            "classificationPenaltyValidationPath"
            if classification_task
            else "penaltyValidationPath",
        ),
        (
            advanced_summary,
            "innerSearchPath",
            output_root / "advanced_validation" / "inner_search.csv"
            if output_root is not None
            else None,
            "innerSearchPath",
        ),
    )
    for summary, key, canonical_path, validation_kind in canonical_candidates:
        value = str(summary.get(key, "") or "").strip()
        if not value:
            continue
        if canonical_path is None:
            candidate_results.append((False, 0, "queue_manifest 缺少当前 Output，无法绑定 {0}".format(key)))
            continue
        declared_path = Path(value)
        declared_key = os.path.normcase(os.path.abspath(str(declared_path)))
        canonical_key = os.path.normcase(os.path.abspath(str(canonical_path)))
        if declared_key != canonical_key:
            candidate_results.append(
                (
                    False,
                    0,
                    "{0} 未绑定当前 Output 的 canonical 固定路径".format(key),
                )
            )
            continue
        try:
            safe_path = require_regular_file_no_reparse(
                canonical_path,
                root_value=output_root,
            )
            if safe_path.stat().st_size <= 0:
                raise OSError("empty canonical search CSV")
        except (OSError, UnsafePathError):
            candidate_results.append(
                (
                    False,
                    0,
                    "{0} canonical 文件不存在、为空或路径不安全".format(key),
                )
            )
            continue
        valid, candidates, reason = _validate_search_csv(safe_path, validation_kind)
        candidate_results.append((valid, candidates, reason))
    valid_search = next((result for result in candidate_results if result[0]), None)
    if valid_search:
        return (
            STATUS_MET,
            "已从搜索 CSV 核验 {0} 个不同候选，评分、参数及折绑定均为有限有效值".format(
                valid_search[1]
            ),
        )
    if candidate_results:
        reasons = sorted({result[2] for result in candidate_results if result[2]})
        return (
            STATUS_PARTIAL,
            "内层调参文件未通过内容校验：{0}".format("；".join(reasons)),
        )
    if _has(context, "modelPath"):
        return (STATUS_PARTIAL, "模型对象已存档，但缺少可核验的非空内层搜索 CSV")
    return (STATUS_PARTIAL, "建议记录包含至少两个有限候选的内层搜索 CSV")


def _assess_internal_validation(context):
    evaluation, binding = _internal_evaluation(context)
    if binding:
        readiness = str(evaluation.get("researchReadiness", "") or "").strip()
        if (
            readiness.casefold().startswith("exploratory")
            or evaluation.get("formalValidationEligible") is False
        ):
            return _bound(
                STATUS_PARTIAL,
                "已生成内部评估，但上游将其标记为 {0} / formalValidationEligible=false，"
                "不能认证为正式内部验证".format(readiness or "exploratory"),
                binding,
            )
        if str(binding.get("source", "") or "") == "base":
            valid_preprocessing, preprocessing_detail = _base_preprocessing_contract(
                evaluation,
                str(binding.get("mode", "") or ""),
            )
            if not valid_preprocessing:
                return _bound(
                    STATUS_PARTIAL,
                    "base validationMode 本身不能认证内部验证；{0}".format(
                        preprocessing_detail
                    ),
                    binding,
                )
        return _bound(STATUS_MET, "已完成内部评估", binding)
    _, primary_binding = _primary_evaluation(context)
    return _bound(
        STATUS_PARTIAL,
        "未找到可绑定的嵌套、OOF 或留出内部验证证据",
        primary_binding,
    )


def _assess_external_validation(context):
    advanced = _completed_advanced_summary(context)
    binding = _evaluation_binding("advanced", advanced) if advanced.get("validationMode") else {}
    if str(advanced.get("validationMode", "") or "") in CENTER_HOLDOUT_MODES:
        return _bound(
            STATUS_TODO,
            "当前仅有同一来源数据的内部-外部/按中心留出验证；摘要中的自声明布尔值不能替代 "
            "canonical 双队列 provenance，不能表述为独立外部验证",
            binding,
        )
    return _bound(STATUS_TODO, "建议补充独立外部/跨中心验证队列", binding)


def _assess_discrimination_ci(context):
    evaluation, binding = _primary_evaluation(context)
    ci = evaluation.get("bootstrap95CI", {}) if isinstance(evaluation.get("bootstrap95CI", {}), dict) else {}
    lower = ci.get("lower95")
    estimate = ci.get("estimate")
    upper = ci.get("upper95")
    iterations = ci.get("iterations")
    metric_key = "auc" if str(context.get("taskId", "") or "") == "classification" else "cIndex"
    reported_metric = evaluation.get(metric_key)
    valid_iterations = bool(
        not isinstance(iterations, bool)
        and _is_finite_number(iterations)
        and float(iterations).is_integer()
        and int(float(iterations)) > 0
    )
    valid_values = all(_is_finite_number(value) for value in (lower, estimate, upper, reported_metric))
    valid_order = bool(
        valid_values
        and float(lower) <= float(estimate) <= float(upper)
    )
    bound_estimate = bool(
        valid_values
        and math.isclose(
            float(estimate),
            float(reported_metric),
            rel_tol=1e-12,
            abs_tol=1e-12,
        )
    )
    if valid_iterations and valid_order and bound_estimate and binding:
        return _bound(
            STATUS_MET,
            "同一评估队列的 {0} 与 Bootstrap 95% CI 已绑定；iterations={1}，"
            "estimate/lower/upper 均为有限且有序数值".format(
                metric_key,
                int(float(iterations)),
            ),
            binding,
        )
    return _bound(
        STATUS_PARTIAL,
        "该评估队列的 Bootstrap CI 证据不完整：需正整数 iterations、有限 estimate/lower/upper、"
        "lower≤estimate≤upper，且 estimate 必须等于同队列报告的 {0}".format(metric_key),
        binding,
    )


def _assess_calibration(context):
    evaluation, binding = _primary_evaluation(context)
    if evaluation and str(binding.get("source", "")) == "advanced":
        manifest = context.get("manifest", {})
        manifest = manifest if isinstance(manifest, dict) else {}
        outputs = manifest.get("outputs", {})
        outputs = outputs if isinstance(outputs, dict) else {}
        output_dir = str(outputs.get("outputDir", "") or "").strip()
        if output_dir:
            evidence = validate_advanced_curve_evidence(
                Path(output_dir),
                evaluation,
                "calibration",
            )
            if evidence.get("valid") is True:
                return _bound(
                    STATUS_MET,
                    "同一评估队列的 canonical 预测、SHA-256 与逐点重算均支持校准曲线",
                    binding,
                )
            return _bound(
                STATUS_TODO,
                "高级校准曲线未通过同队列证据复核：{0}".format(
                    str(evidence.get("reason", "证据无效"))
                ),
                binding,
            )
        return _bound(
            STATUS_TODO,
            "高级校准缺少当前 Output，无法核对 canonical 预测证据",
            binding,
        )
    if evaluation and _path_exists(context, evaluation, "calibrationPath"):
        return _bound(
            STATUS_TODO,
            "主模型仅登记了 calibration PNG；尚无 canonical held-out 预测、SHA-256 与逐点重算合同，"
            "不能据图认证校准证据",
            binding,
        )
    return _bound(
        STATUS_TODO,
        "该评估队列没有对应校准结果；不复用其他队列/模式的 calibration 图",
        binding,
    )


def _assess_dca(context):
    evaluation, binding = _primary_evaluation(context)
    if evaluation and str(binding.get("source", "")) == "advanced":
        manifest = context.get("manifest", {})
        manifest = manifest if isinstance(manifest, dict) else {}
        outputs = manifest.get("outputs", {})
        outputs = outputs if isinstance(outputs, dict) else {}
        output_dir = str(outputs.get("outputDir", "") or "").strip()
        if output_dir:
            evidence = validate_advanced_curve_evidence(
                Path(output_dir),
                evaluation,
                "decisionCurve",
            )
            if evidence.get("valid") is True:
                return _bound(
                    STATUS_MET,
                    "同一评估队列的 canonical 预测、SHA-256 与逐点重算均支持 DCA",
                    binding,
                )
            return _bound(
                STATUS_TODO,
                "高级 DCA 未通过同队列证据复核：{0}".format(
                    str(evidence.get("reason", "证据无效"))
                ),
                binding,
            )
        return _bound(
            STATUS_TODO,
            "高级 DCA 缺少当前 Output，无法核对 canonical 预测证据",
            binding,
        )
    if evaluation and _path_exists(context, evaluation, "decisionCurvePath"):
        return _bound(
            STATUS_TODO,
            "主模型仅登记了 DCA PNG；尚无 canonical held-out 预测、SHA-256 与逐点重算合同，"
            "不能据图认证临床净获益",
            binding,
        )
    return _bound(
        STATUS_TODO,
        "该评估队列没有对应 DCA；不复用其他队列/模式的 decision curve",
        binding,
    )


def _assess_uncertainty(context):
    evaluation, binding = _primary_evaluation(context)
    if evaluation and _path_exists(context, evaluation, "conformalPredictionPath"):
        return _bound(STATUS_MET, "同一评估队列的共形预测报告个体级覆盖", binding)
    return _bound(STATUS_TODO, "该评估队列尚未形成个体级不确定性证据", binding)


def _assess_explainability(context):
    if _has(context, "shapSummaryPath") or _has(context, "coxCoefficientsPath") or _has(context, "nomogramPath"):
        return (STATUS_MET, "SHAP/系数/列线图提供可解释性")
    return (STATUS_PARTIAL, "建议补充特征贡献/可解释性")


def _assess_provenance(context):
    manifest = context.get("manifest", {}) if isinstance(context.get("manifest", {}), dict) else {}
    outputs = manifest.get("outputs", {}) if isinstance(manifest.get("outputs", {}), dict) else {}
    output_dir = str(outputs.get("outputDir", "") or "").strip()
    if not output_dir:
        return (STATUS_PARTIAL, "queue_manifest 缺少当前 Output，无法绑定 canonical provenance")
    output_root = Path(output_dir)
    provenance_path = output_root / "formal_report" / "report_provenance.json"
    try:
        require_regular_file_no_reparse(provenance_path, root_value=output_root)
        if provenance_path.stat().st_size <= 0:
            raise OSError("empty provenance")
        payload = json.loads(provenance_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError, UnsafePathError):
        return (STATUS_PARTIAL, "当前 Output 的 canonical report_provenance.json 不可读取或不安全")
    if not isinstance(payload, dict):
        return (STATUS_PARTIAL, "canonical report_provenance.json 根节点无效")
    if str(payload.get("schema", "") or "") != "huangsir.radiomics.report_provenance.v1":
        return (STATUS_PARTIAL, "canonical report_provenance.json schema 无效")
    for field in ("pythonVersion", "platform"):
        value = str(payload.get(field, "") or "").strip()
        if value.casefold() in {"", "unknown", "none", "null", "n/a", "na"}:
            return (STATUS_PARTIAL, "canonical provenance 缺少有效 {0}".format(field))
    for field in ("manifestRef", "protocolRef"):
        value = str(payload.get(field, "") or "").strip()
        relative_ref = Path(value)
        if (
            not value
            or relative_ref.is_absolute()
            or bool(relative_ref.drive)
            or any(part in {"", ".", ".."} for part in relative_ref.parts)
        ):
            return (STATUS_PARTIAL, "canonical provenance 的 {0} 不是安全相对路径".format(field))
        ref_path = output_root / relative_ref
        try:
            safe_ref = require_regular_file_no_reparse(ref_path, root_value=output_root)
            ref_stat = safe_ref.lstat()
            if ref_stat.st_size <= 0 or int(getattr(ref_stat, "st_nlink", 1) or 0) != 1:
                raise OSError("invalid provenance reference")
        except (OSError, UnsafePathError):
            return (
                STATUS_PARTIAL,
                "canonical provenance 的 {0} 未绑定当前 Output 的安全非空普通文件".format(field),
            )
    artifacts = payload.get("artifacts", [])
    if not isinstance(artifacts, list) or not artifacts:
        return (STATUS_PARTIAL, "provenance 清单没有可核验产物，不能宣称全量哈希")
    artifact_count = payload.get("artifactCount")
    if isinstance(artifact_count, bool) or not isinstance(artifact_count, int) or artifact_count != len(artifacts):
        return (STATUS_PARTIAL, "provenance artifactCount 与 artifacts 实际条目数不一致")

    def _digest(path):
        value = hashlib.sha256()
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                value.update(chunk)
        return value.hexdigest()

    metadata_only = 0
    seen_paths = set()
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            return (STATUS_PARTIAL, "provenance 含非 object 产物记录")
        path_text = str(artifact.get("path", "") or "").strip()
        relative_path = Path(path_text)
        if (
            not path_text
            or relative_path.is_absolute()
            or bool(relative_path.drive)
            or any(part in {"", ".", ".."} for part in relative_path.parts)
        ):
            return (STATUS_PARTIAL, "provenance 含绝对路径或不安全相对路径")
        normalized_path = os.path.normcase(str(relative_path)).casefold()
        if normalized_path in seen_paths:
            return (STATUS_PARTIAL, "provenance 含重复产物路径：{0}".format(path_text))
        seen_paths.add(normalized_path)
        artifact_path = output_root / relative_path
        try:
            require_regular_file_no_reparse(artifact_path, root_value=output_root)
            stat_result = artifact_path.stat()
        except (OSError, UnsafePathError):
            return (STATUS_PARTIAL, "provenance 产物不存在、不安全或不是普通文件：{0}".format(path_text))
        size_value = artifact.get("sizeBytes")
        if isinstance(size_value, bool):
            return (STATUS_PARTIAL, "provenance sizeBytes 无效：{0}".format(path_text))
        try:
            recorded_size = int(size_value)
        except (TypeError, ValueError):
            return (STATUS_PARTIAL, "provenance sizeBytes 无效：{0}".format(path_text))
        if recorded_size != int(stat_result.st_size):
            return (STATUS_PARTIAL, "provenance 文件大小与当前产物不一致：{0}".format(path_text))
        status = str(artifact.get("hashStatus", "") or "")
        digest = str(artifact.get("sha256", "") or "").strip().lower()
        if status == "metadata_only":
            metadata_only += 1
            continue
        if status != "sha256" or len(digest) != 64 or not all(
            character in "0123456789abcdef" for character in digest
        ):
            return (STATUS_PARTIAL, "provenance 哈希状态或摘要格式无效：{0}".format(path_text))
        try:
            actual_digest = _digest(artifact_path)
        except OSError:
            return (STATUS_PARTIAL, "provenance 产物无法重新计算 SHA-256：{0}".format(path_text))
        if actual_digest != digest:
            return (STATUS_PARTIAL, "provenance SHA-256 与当前产物不一致：{0}".format(path_text))
    if metadata_only:
        return (
            STATUS_PARTIAL,
            "canonical provenance 已核对，但有 {0} 个产物仅记录 metadata_only，未实现全量 SHA-256".format(
                metadata_only
            ),
        )
    return (
        STATUS_MET,
        "canonical provenance 的 artifactCount、路径、大小及当前文件 SHA-256 均已逐项复核；"
        "本映射不固化会因映射文件自身加入清单而变化的瞬态文件数",
    )


def _assess_model_archive(context):
    if _has(context, "modelPath"):
        return (STATUS_MET, "模型、预处理对象与特征列已存档")
    return (STATUS_PARTIAL, "建议存档模型与预处理对象")


# domain, requirement (paraphrased), standard tag, assessor
_ITEMS: List[Tuple[str, str, str, Callable]] = [
    ("研究设计", "明确研究问题、结局定义与预测时点", "参考 METRICS / CLEAR", _assess_design),
    ("研究设计", "纳入/排除标准与队列流程可追溯", "参考 CLEAR", _assess_cohort_flow),
    ("数据", "训练/验证组基线特征可比", "参考 METRICS", _assess_table_one),
    ("数据", "多中心/批次效应校正", "参考 METRICS", _assess_harmonization),
    ("分割", "分割/ROI 可重复性（扰动或重测 ICC）", "参考 METRICS", _assess_feature_reproducibility),
    ("特征提取", "实际提取参数与 IBSI benchmark 证据留档", "参考 METRICS / IBSI", _assess_ibsi),
    ("特征处理", "特征筛选/预处理仅在训练折内拟合（防泄漏）", "参考 METRICS", _assess_leakage),
    ("特征处理", "事件/特征比或每类样本量受控", "参考 METRICS", _assess_epv),
    ("建模", "算法选择 + 内层超参数验证", "参考 METRICS / CLEAR", _assess_modeling),
    ("验证", "内部（嵌套/留出）验证", "参考 METRICS / CLEAR", _assess_internal_validation),
    ("验证", "独立外部/跨中心验证", "参考 METRICS / CLEAR", _assess_external_validation),
    ("验证", "区分度 + 置信区间", "参考 METRICS / CLEAR", _assess_discrimination_ci),
    ("验证", "校准评估", "参考 METRICS / CLEAR", _assess_calibration),
    ("验证", "临床效用（决策曲线）", "参考 METRICS", _assess_dca),
    ("验证", "个体级预测不确定性", "参考 METRICS", _assess_uncertainty),
    ("可解释", "模型可解释性 / 特征贡献", "参考 CLEAR", _assess_explainability),
    ("透明与复现", "运行环境与版本指纹", "参考 CLEAR", _assess_provenance),
    ("透明与复现", "模型、权重与预处理对象存档", "参考 CLEAR", _assess_model_archive),
]


def build_reporting_checklist(
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    experiment_id: str,
    task_id: str,
) -> Dict[str, object]:
    context = {
        "manifest": manifest,
        "protocol": protocol_config,
        "base": base_summary or {},
        "advanced": advanced_summary or {},
        "experimentId": experiment_id,
        "taskId": task_id,
    }
    items: List[Dict[str, str]] = []
    counts = {STATUS_MET: 0, STATUS_PARTIAL: 0, STATUS_TODO: 0, STATUS_NA: 0}
    for item_index, (domain, requirement, standard, assessor) in enumerate(_ITEMS, 1):
        binding: Dict[str, object] = {}
        try:
            assessment = assessor(context)
            status, evidence = assessment[0], assessment[1]
            if len(assessment) > 2 and isinstance(assessment[2], dict):
                binding = assessment[2]
        except Exception:  # noqa: BLE001
            status, evidence = (STATUS_PARTIAL, "自动判定失败，建议人工复核")
        counts[status] = counts.get(status, 0) + 1
        items.append(
            {
                "mappingId": "AUTO-{0:02d}".format(item_index),
                "domain": domain,
                "requirement": requirement,
                "standard": standard,
                "status": status,
                "evidence": evidence,
                "evidenceSource": str(binding.get("source", "") or ""),
                "evaluationMode": str(binding.get("mode", "") or ""),
                "evaluationSamples": "" if binding.get("samples") is None else str(binding.get("samples")),
                "evidenceBinding": _binding_text(binding) if binding else "",
            }
        )
    scored = counts[STATUS_MET] + counts[STATUS_PARTIAL] + counts[STATUS_TODO]
    _, primary_binding = _primary_evaluation(context)
    return {
        "schema": "huangsir.radiomics.reporting_evidence_mapping.v2",
        "title": "运行证据主题映射（非官方 18 项）",
        "kind": "non_official_run_evidence_mapping",
        "isOfficialChecklist": False,
        "officialChecklistCoverage": "not_assessed",
        "itemCount": int(len(items)),
        "items": items,
        "counts": counts,
        "metRatio": (counts[STATUS_MET] / scored) if scored else 0.0,
        "primaryEvaluationBinding": primary_binding,
        "sources": SOURCES,
        "note": (
            "这 18 项仅是本系统对运行产物的自研主题映射，不是官方清单，不覆盖 CLEAR、METRICS、"
            "TRIPOD+AI 或 PROBAST+AI 的全部条目，也不能据此宣称报告合规或偏倚风险低。"
            "投稿与正式研究审查必须另行使用各官方完整清单逐条人工核对。"
        ),
    }


def write_checklist_csv(checklist: Dict[str, object], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "mappingId",
                "domain",
                "requirement",
                "standard",
                "status",
                "evidence",
                "evidenceSource",
                "evaluationMode",
                "evaluationSamples",
                "evidenceBinding",
            ],
        )
        writer.writeheader()
        for item in checklist.get("items", []):
            writer.writerow(item)


def checklist_html(checklist: Dict[str, object]) -> str:
    import html as html_module

    counts = checklist.get("counts", {})
    badge = {STATUS_MET: "#6e8d7f", STATUS_PARTIAL: "#b49755", STATUS_TODO: "#a76769", STATUS_NA: "#8a8f8b"}
    rows = []
    for item in checklist.get("items", []):
        color = badge.get(str(item.get("status", "")), "#8a8f8b")
        rows.append(
            "<tr><td>{mapping_id}</td><td>{domain}</td><td>{req}</td><td>{std}</td>"
            "<td><span style=\"display:inline-block;padding:2px 9px;border-radius:10px;background:{color};color:white;font-size:12px\">{status}</span></td>"
            "<td style=\"color:#68736f;font-size:13px\">{evi}{binding}</td></tr>".format(
                mapping_id=html_module.escape(str(item.get("mappingId", ""))),
                domain=html_module.escape(str(item.get("domain", ""))),
                req=html_module.escape(str(item.get("requirement", ""))),
                std=html_module.escape(str(item.get("standard", ""))),
                color=color,
                status=html_module.escape(str(item.get("status", ""))),
                evi=html_module.escape(str(item.get("evidence", ""))),
                binding=(
                    "<br><small>证据绑定：{0}</small>".format(
                        html_module.escape(str(item.get("evidenceBinding", "")))
                    )
                    if item.get("evidenceBinding")
                    else ""
                ),
            )
        )
    summary_line = "满足 {met} · 部分 {partial} · 待补充 {todo} · 不适用 {na}".format(
        met=counts.get(STATUS_MET, 0), partial=counts.get(STATUS_PARTIAL, 0), todo=counts.get(STATUS_TODO, 0), na=counts.get(STATUS_NA, 0)
    )
    sources = " · ".join(
        '<a href="{url}">{label}</a>'.format(url=html_module.escape(str(source["url"])), label=html_module.escape(str(source["label"])))
        for source in checklist.get("sources", [])
    )
    note = html_module.escape(str(checklist.get("note", "")))
    return (
        "<p style=\"padding:12px;border-left:4px solid #a76769;background:#fbf1ef\"><strong>非官方清单：</strong>{note}</p>"
        "<p><strong>{summary}</strong></p>"
        "<table><thead><tr><th>编号</th><th>领域</th><th>自动检查点</th><th>参考主题</th><th>状态</th><th>本次运行证据</th></tr></thead>"
        "<tbody>{rows}</tbody></table>"
        "<p style=\"color:#68736f;font-size:12px\">主题参考来源：{sources}</p>"
    ).format(summary=html_module.escape(summary_line), rows="".join(rows), note=note, sources=sources)


def checklist_docx(document, checklist: Dict[str, object]) -> None:
    counts = checklist.get("counts", {})
    document.add_paragraph("非官方清单：" + str(checklist.get("note", "")))
    document.add_paragraph(
        "满足 {met} · 部分 {partial} · 待补充 {todo} · 不适用 {na}".format(
            met=counts.get(STATUS_MET, 0), partial=counts.get(STATUS_PARTIAL, 0), todo=counts.get(STATUS_TODO, 0), na=counts.get(STATUS_NA, 0)
        )
    )
    table = document.add_table(rows=1, cols=6)
    try:
        table.style = "Light Shading Accent 1"
    except Exception:  # noqa: BLE001
        pass
    header = table.rows[0].cells
    for index, label in enumerate(("编号", "领域", "自动检查点", "参考主题", "状态", "证据与绑定")):
        header[index].text = label
    for item in checklist.get("items", []):
        cells = table.add_row().cells
        cells[0].text = str(item.get("mappingId", ""))
        cells[1].text = str(item.get("domain", ""))
        cells[2].text = str(item.get("requirement", ""))
        cells[3].text = str(item.get("standard", ""))
        cells[4].text = str(item.get("status", ""))
        evidence = str(item.get("evidence", ""))
        if item.get("evidenceBinding"):
            evidence += "\n证据绑定：" + str(item.get("evidenceBinding", ""))
        cells[5].text = evidence
    document.add_paragraph("主题参考来源：" + " · ".join(str(source["label"]) + " " + str(source["url"]) for source in checklist.get("sources", [])))


__all__ = ["build_reporting_checklist", "write_checklist_csv", "checklist_html", "checklist_docx"]
