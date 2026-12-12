from __future__ import annotations

import hashlib
import json
import math
import os
import re
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

import pandas as pd

from .imaging_profile import (
    ImagingProfileError,
    build_channel_plan,
    inspect_nifti_channels,
    logical_channel_sort_key,
    parse_channel_plan,
    write_imaging_artifacts,
)
from .tabular_io import TabularImportError, coerce_numeric_columns, read_tabular_file
from .clinical_template import (
    ClinicalTemplateError,
    extract_header_marks,
    resolve_clinical_roles,
)
from .safe_paths import (
    UnsafePathError,
    is_reparse_point,
    iter_files_no_reparse,
    require_directory_no_reparse,
    require_regular_file_no_reparse,
)


ID_COLUMN = "ID"
# New endpoints are appended after OS/PFS/DFS so existing selection order and
# priority stay stable.  This alias/pair vocabulary is kept in lockstep with
# pipeline.core.clinical_template.ENDPOINT_KEYWORDS so a colour-marked endpoint
# the reader detects can also be selected for modelling.
EXPECTED_SURVIVAL_COLUMNS = [
    "OS_time",
    "OS_event",
    "PFS_time",
    "PFS_event",
    "DFS_time",
    "DFS_event",
    "DMFS_time",
    "DMFS_event",
    "LRRFS_time",
    "LRRFS_event",
    "RFS_time",
    "RFS_event",
    "MFS_time",
    "MFS_event",
    "EFS_time",
    "EFS_event",
]
SURVIVAL_ENDPOINT_PAIRS = [
    ("OS", "OS_time", "OS_event"),
    ("PFS", "PFS_time", "PFS_event"),
    ("DFS", "DFS_time", "DFS_event"),
    ("DMFS", "DMFS_time", "DMFS_event"),
    ("LRRFS", "LRRFS_time", "LRRFS_event"),
    ("RFS", "RFS_time", "RFS_event"),
    ("MFS", "MFS_time", "MFS_event"),
    ("EFS", "EFS_time", "EFS_event"),
]
SURVIVAL_TIME_UNITS = ("days", "weeks", "months", "years")
SURVIVAL_COLUMN_ALIASES = {
    "OS_time": ["OS_time", "OS", "os_time", "overall_survival_time"],
    "OS_event": ["OS_event", "OS_status", "OS status", "os_event", "overall_survival_event"],
    "PFS_time": ["PFS_time", "PFS", "pfs_time", "progression_free_survival_time"],
    "PFS_event": ["PFS_event", "PFS_status", "PFS status", "pfs_event", "progression_free_survival_event"],
    "DFS_time": ["DFS_time", "DFS", "dfs_time", "disease_free_survival_time"],
    "DFS_event": ["DFS_event", "DFS_status", "DFS status", "dfs_event", "disease_free_survival_event"],
    "DMFS_time": ["DMFS_time", "DMFS", "dmfs_time", "distant_metastasis_free_survival_time"],
    "DMFS_event": ["DMFS_event", "DMFS_status", "DMFS status", "dmfs_event", "distant_metastasis_free_survival_event"],
    "LRRFS_time": ["LRRFS_time", "LRRFS", "lrrfs_time", "locoregional_recurrence_free_survival_time"],
    "LRRFS_event": ["LRRFS_event", "LRRFS_status", "LRRFS status", "lrrfs_event", "locoregional_recurrence_free_survival_event"],
    "RFS_time": ["RFS_time", "RFS", "rfs_time", "recurrence_free_survival_time"],
    "RFS_event": ["RFS_event", "RFS_status", "RFS status", "rfs_event", "recurrence_free_survival_event"],
    "MFS_time": ["MFS_time", "MFS", "mfs_time", "metastasis_free_survival_time"],
    "MFS_event": ["MFS_event", "MFS_status", "MFS status", "mfs_event", "metastasis_free_survival_event"],
    "EFS_time": ["EFS_time", "EFS", "efs_time", "event_free_survival_time"],
    "EFS_event": ["EFS_event", "EFS_status", "EFS status", "efs_event", "event_free_survival_event"],
}
CLASSIFICATION_TARGET_ALIASES = [
    "label",
    "Label",
    "LABEL",
    "group",
    "Group",
    "class",
    "Class",
    "target",
    "Target",
    "y",
    "Radiation-Induced Brain Injury",
    "Induction Efficacy Evaluation",
    "Progression Status",
    "Recurrence Status",
    "Metastasis Status",
    "Mortality Status",
]
MASK_SUFFIXES = [
    "_mask",
    "-mask",
    "_seg",
    "-seg",
    "_segmentation",
    "-segmentation",
    "_roi",
    "-roi",
    "_label",
    "-label",
    "_labels",
    "-labels",
]
METADATA_ID_VALUES = {"id", "patient id", "patient_id", "case id", "case_id", "病历号", "病例号"}
# Identity-like columns are linkage keys, never model features.  In particular,
# an imaging identifier can remain beside the canonical ``ID`` after a private
# de-identification mapping has been applied.  Treating that source value as a
# categorical feature would both disclose the raw identifier and let a model
# memorise case identity.
IDENTITY_COLUMN_KEYS = {
    "id",
    "patientid",
    "patientidentifier",
    "subjectid",
    "subjectidentifier",
    "caseid",
    "caseidentifier",
    "imagingid",
    "imageid",
    "scanid",
    "studyid",
    "accessionnumber",
    "accessionno",
    "medicalrecordnumber",
    "medicalrecordno",
    "mrn",
    "病历号",
    "病例号",
    "影像号",
    "影像编号",
    "检查号",
    "住院号",
    "门诊号",
}
MAPPING_SOURCE_IDENTITY_KEYS = (
    "imagingid",
    "imageid",
    "影像号",
    "影像编号",
    "scanid",
    "studyid",
    "accessionnumber",
    "accessionno",
    "检查号",
    "patientid",
    "subjectid",
    "caseid",
    "medicalrecordnumber",
    "medicalrecordno",
    "mrn",
    "病历号",
    "病例号",
    "住院号",
    "门诊号",
)
MAPPING_FILENAMES = [
    "deid_mapping_keep_private.csv",
    "deid_mapping.csv",
    "id_mapping.csv",
    "mapping.csv",
]


class PipelineInputError(Exception):
    """Raised when student input data cannot enter the pipeline."""


def as_path(value: object, label: str) -> Path:
    path_text = str(value or "").strip().strip('"')
    if not path_text:
        raise PipelineInputError(f"{label} 路径为空。")
    return Path(path_text).expanduser()


def ensure_file(path: Path, label: str) -> None:
    try:
        require_regular_file_no_reparse(path)
    except UnsafePathError as exc:
        raise PipelineInputError(f"{label} 必须是无链接/junction 的普通文件：{path}。{exc}") from exc


def ensure_folder(path: Path, label: str) -> None:
    try:
        require_directory_no_reparse(path)
    except UnsafePathError as exc:
        raise PipelineInputError(f"{label} 必须是无链接/junction 的普通文件夹：{path}。{exc}") from exc


def is_nii_gz(path: Path) -> bool:
    return path.name.lower().endswith(".nii.gz")


def strip_nii_gz(filename: str) -> str:
    lower_name = filename.lower()
    if lower_name.endswith(".nii.gz"):
        return filename[:-7]
    return Path(filename).stem


def normalize_patient_id(value: object) -> str:
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if text.endswith(".0"):
        prefix = text[:-2]
        if prefix.isdigit():
            return prefix
    return text


def patient_id_filesystem_key(value: object) -> str:
    return unicodedata.normalize("NFKC", str(value or "").strip()).casefold()


def identity_column_key(value: object) -> str:
    """Return a punctuation-insensitive key for recognised identity headers."""

    text = unicodedata.normalize("NFKC", str(value or "").strip()).casefold()
    return re.sub(r"[\W_]+", "", text, flags=re.UNICODE)


def detect_identity_columns(columns: Iterable[object]) -> List[str]:
    """List linkage/identity columns in input order, including canonical ID."""

    return [str(column) for column in columns if identity_column_key(column) in IDENTITY_COLUMN_KEYS]


def identity_hash_preview(values: Iterable[object], limit: int = 8) -> List[str]:
    """Create non-reversible short diagnostics without persisting raw IDs."""

    previews = set()
    for value in values:
        normalized = normalize_patient_id(value)
        if not normalized:
            continue
        digest = hashlib.sha256(
            ("huangsir.queue.identity.v1\0" + normalized).encode("utf-8")
        ).hexdigest()
        previews.add("sha256:" + digest[:16])
    return sorted(previews)[:limit]


def diagnostic_hash_preview(
    values: Iterable[object],
    namespace: str,
    limit: int = 8,
) -> List[str]:
    """Hash sensitive diagnostic values without normalising them into IDs."""

    previews = set()
    prefix = "huangsir.queue.%s.v1\0" % str(namespace or "value")
    for value in values:
        text = str(value or "").strip()
        if not text:
            continue
        previews.add("sha256:" + hashlib.sha256((prefix + text).encode("utf-8")).hexdigest()[:16])
    return sorted(previews)[:limit]


def read_clinical_table(clinic_path: Path) -> pd.DataFrame:
    ensure_file(clinic_path, "Clinic 表")
    if clinic_path.stat().st_size == 0:
        raise PipelineInputError("Clinic 表是空文件，请替换为真实 Excel 或 CSV。")
    try:
        table, import_metadata = read_tabular_file(clinic_path)
    except TabularImportError as exc:
        raise PipelineInputError(str(exc)) from exc

    duplicate_id_headers = [
        entry
        for entry in import_metadata.get("duplicateColumns", [])
        if str(entry.get("normalised", "")).casefold() == "id"
    ]
    if duplicate_id_headers:
        raise PipelineInputError("Clinic 表存在重复 ID 列，请保留唯一一列后再运行。")

    if ID_COLUMN not in table.columns:
        lower_map = {column.lower(): column for column in table.columns}
        if "id" in lower_map:
            table = table.rename(columns={lower_map["id"]: ID_COLUMN})
        else:
            raise PipelineInputError("Clinic 表必须包含固定列名 ID。")

    table[ID_COLUMN] = table[ID_COLUMN].map(normalize_patient_id)
    metadata_mask = table[ID_COLUMN].str.strip().str.lower().isin(METADATA_ID_VALUES)
    if metadata_mask.any():
        table = table.loc[~metadata_mask].copy()
    if (table[ID_COLUMN] == "").any():
        raise PipelineInputError("Clinic 表的 ID 列存在空值，请补齐后再运行。")
    duplicate_ids = sorted(table.loc[table[ID_COLUMN].duplicated(), ID_COLUMN].unique())
    if duplicate_ids:
        preview = "、".join(identity_hash_preview(duplicate_ids, limit=8))
        raise PipelineInputError(f"Clinic 表存在重复 ID（仅显示不可逆哈希）：{preview}")
    folded_ids = table[ID_COLUMN].map(patient_id_filesystem_key)
    folded_duplicates = sorted(table.loc[folded_ids.duplicated(keep=False), ID_COLUMN].unique())
    if folded_duplicates:
        preview = "、".join(identity_hash_preview(folded_duplicates, limit=8))
        raise PipelineInputError(
            "Clinic 表的 ID 在 Windows/Unicode 规范化后冲突（仅显示不可逆哈希）：%s。"
            "请使用不区分大小写也唯一的 ID。" % preview
        )

    # Linkage columns are opaque strings even when a cohort happens to use only
    # digits.  Numeric coercion would turn 001 into 1 before the private mapping
    # can be applied and can also lose precision for long scanner identifiers.
    table = coerce_numeric_columns(
        table,
        exclude_columns=detect_identity_columns(table.columns),
    )

    # Style-aware, empty-column-tolerant role detection under one rule: colour
    # marking is authoritative when it discriminates (xlsx/xlsm only); otherwise
    # canonical names carry the load.  ID plus at least one outcome are mandatory;
    # centre and split are optional.  See pipeline.core.clinical_template.
    try:
        marks = extract_header_marks(
            clinic_path,
            sheet=import_metadata.get("sheet"),
            header_row_number=int(import_metadata.get("headerRow") or 1),
            columns=list(table.columns),
        )
    except Exception:  # noqa: BLE001 - styling is best-effort enrichment
        marks = {"supported": False, "usable": False}
    try:
        roles = resolve_clinical_roles(table, marks)
    except ClinicalTemplateError as exc:
        raise PipelineInputError(str(exc)) from exc

    template_info = {
        "markingSupported": bool(marks.get("supported")),
        "markingUsable": bool(marks.get("usable")),
        "markingReason": str(marks.get("reason", "")),
        "markedHeaders": list(roles.get("markedHeaders", [])),
        "idColumn": roles.get("idColumn", ""),
        "centerColumn": roles.get("centerColumn", ""),
        "groupColumn": roles.get("groupColumn", ""),
        "structuralColumns": list(roles.get("structuralColumns", [])),
        "survivalPairs": list(roles.get("survivalPairs", [])),
        "endpointColumns": list(roles.get("endpointColumns", [])),
        "classificationTargets": list(roles.get("classificationTargets", [])),
        "emptyColumns": list(roles.get("emptyColumns", [])),
        "outcomePresent": bool(roles.get("outcomePresent")),
        "templateConformant": bool(roles.get("templateConformant")),
        "warnings": list(roles.get("warnings", [])),
    }
    import_meta = dict(table.attrs.get("tableImport") or {})
    import_meta_warnings = list(import_meta.get("warnings") or [])
    for warning in template_info["warnings"]:
        if warning not in import_meta_warnings:
            import_meta_warnings.append(warning)
    import_meta["warnings"] = import_meta_warnings
    table.attrs["tableImport"] = import_meta
    table.attrs["clinicalTemplate"] = template_info

    return table


def alias_lookup(columns: Iterable[str]) -> Dict[str, str]:
    return {str(column).strip().lower(): str(column).strip() for column in columns}


def _separator_insensitive_key(value: object) -> str:
    """Fold a column/alias name so spaces, underscores and hyphens don't matter."""

    return re.sub(r"[\s_\-]+", "", str(value or "").strip().lower())


def resolve_columns(columns: Iterable[str], aliases: Dict[str, List[str]]) -> Dict[str, str]:
    """Resolve canonical survival columns, exact match first.

    A member's header often carries a stray space or a swapped separator
    (``"LRRFS _time"`` instead of ``"LRRFS_time"``).  Exact lower-case matching
    is tried first so nothing changes for clean tables; only when that misses do
    we fall back to a separator-insensitive match.
    """

    column_list = [str(column).strip() for column in columns]
    exact = {column.lower(): column for column in column_list}
    fuzzy = {}  # type: Dict[str, str]
    for column in column_list:
        fuzzy.setdefault(_separator_insensitive_key(column), column)

    resolved = {}
    for canonical, candidates in aliases.items():
        match = ""
        for candidate in candidates:
            found = exact.get(str(candidate).strip().lower())
            if found:
                match = found
                break
        if not match:
            for candidate in candidates:
                found = fuzzy.get(_separator_insensitive_key(candidate))
                if found:
                    match = found
                    break
        if match:
            resolved[canonical] = match
    return resolved


def infer_safe_positive_class(classes: Iterable[object]) -> Tuple[str, str]:
    """Infer only conventional binary positive labels; never use sort order."""

    labels = [str(value).strip() for value in classes]
    normalized: Dict[str, List[str]] = {}
    for label in labels:
        normalized.setdefault(label.casefold(), []).append(label)
    conventional_pairs = {
        frozenset(("0", "1")): ("1", "inferred_0_1"),
        frozenset(("0.0", "1.0")): ("1.0", "inferred_0_1"),
        frozenset(("false", "true")): ("true", "inferred_false_true"),
        frozenset(("negative", "positive")): ("positive", "inferred_negative_positive"),
        frozenset(("neg", "pos")): ("pos", "inferred_neg_pos"),
        frozenset(("阴性", "阳性")): ("阳性", "inferred_阴性_阳性"),
    }
    inferred = conventional_pairs.get(frozenset(normalized))
    if inferred is None:
        return "", ""
    normalized_positive, source = inferred
    matches = normalized.get(normalized_positive, [])
    return (str(matches[0]), source) if len(matches) == 1 else ("", "")


def _usable_classification_target(table: pd.DataFrame, column: object) -> bool:
    name = str(column)
    if name not in table.columns:
        return False
    values = table[name].dropna().astype(str).str.strip()
    values = values[values != ""]
    return int(values.nunique()) >= 2


def classification_target_candidates(table: pd.DataFrame) -> List[str]:
    """Return every usable alias-backed classification outcome candidate.

    Candidate discovery is deliberately independent from alias ordering.  The
    caller may auto-select only when this list contains exactly one column.
    """

    alias_names = {
        str(alias).strip().casefold()
        for alias in CLASSIFICATION_TARGET_ALIASES
    }
    return [
        str(column)
        for column in table.columns
        if str(column).strip().casefold() in alias_names
        and _usable_classification_target(table, column)
    ]


def validate_selected_classification_target(
    table: pd.DataFrame,
    schema: Mapping[str, object],
) -> str:
    """Return the selected target or fail closed on missing/ambiguous input."""

    schema_mapping = schema if isinstance(schema, Mapping) else {}
    selection_error = str(
        schema_mapping.get("classificationTargetSelectionError", "") or ""
    ).strip()
    if selection_error:
        raise PipelineInputError(selection_error)
    target = str(schema_mapping.get("classificationTarget", "") or "").strip()
    if not target or target not in table.columns:
        raise PipelineInputError(
            "分类任务没有已确认的目标列；多候选时必须在 UI/CLI/manifest 显式选择 classification target。"
        )
    if not _usable_classification_target(table, target):
        raise PipelineInputError("分类目标列 %s 至少需要两个非空类别。" % target)
    return target


def detect_clinical_schema(
    table: pd.DataFrame,
    task_id: str,
    survival_endpoint: object = "",
    positive_class: object = "",
    classification_target: object = "",
    survival_time_unit: object = "",
) -> Dict[str, object]:
    columns = list(table.columns)
    identity_columns = detect_identity_columns(columns)
    survival_columns = resolve_columns(columns, SURVIVAL_COLUMN_ALIASES)

    # Structural columns (centre / train-test split) come from the style-aware
    # reader in read_clinical_table.  They are linkage/design columns, never
    # model features, and a split column must not double as a classification
    # outcome even though "group" is a target alias.
    template_info = {}
    try:
        template_info = dict(table.attrs.get("clinicalTemplate") or {})
    except Exception:  # noqa: BLE001 - attrs are optional metadata
        template_info = {}
    center_column = str(template_info.get("centerColumn", "") or "")
    group_column = str(template_info.get("groupColumn", "") or "")
    structural_columns = [
        str(column)
        for column in (template_info.get("structuralColumns", []) or [])
        if str(column) in columns and str(column) != ID_COLUMN
    ]
    marking_usable = bool(template_info.get("markingUsable"))
    marked_labels = [
        str(column)
        for column in (template_info.get("classificationTargets", []) or [])
        if str(column) in columns
    ]

    # Colour authority for the classification outcome: when the header marking
    # discriminates, the marked label column(s) are the only candidates -- even
    # if a member renamed "Label", and even when an unmarked column merely looks
    # like an outcome by name.  Naked tables keep the canonical-name alias path.
    if marking_usable:
        available_classification_targets = [
            column
            for column in marked_labels
            if column not in structural_columns
            and _usable_classification_target(table, column)
        ]
    else:
        available_classification_targets = [
            column
            for column in classification_target_candidates(table)
            if column not in structural_columns
        ]
    requested_classification_target = str(classification_target or "").strip()
    target_column = ""
    classification_target_source = "not_applicable"
    classification_target_selection_error = ""
    if requested_classification_target and task_id != "classification":
        raise PipelineInputError("classificationTarget 只适用于 classification 任务。")
    if task_id == "classification":
        if requested_classification_target:
            matches = [
                str(column)
                for column in columns
                if str(column).strip().casefold()
                == requested_classification_target.casefold()
            ]
            if len(matches) != 1:
                classification_target_selection_error = (
                    "显式分类目标列 %s 不存在或大小写归一后不唯一；请按 Clinic 表列名原文选择。"
                    % requested_classification_target
                )
            elif not _usable_classification_target(table, matches[0]):
                classification_target_selection_error = (
                    "显式分类目标列 %s 至少需要两个非空类别。" % matches[0]
                )
            else:
                target_column = matches[0]
                classification_target_source = "explicit_user_input"
        elif len(available_classification_targets) == 1:
            target_column = available_classification_targets[0]
            classification_target_source = "single_candidate"
        elif len(available_classification_targets) > 1:
            classification_target_selection_error = (
                "检测到多个可用分类结局候选（%s），禁止按 alias 顺序静默选择；"
                "请在 UI/CLI/manifest 显式选择本次 classification target。"
                % "、".join(available_classification_targets)
            )

    requested_positive_class = str(positive_class or "").strip()
    resolved_positive_class = ""
    positive_class_source = "not_applicable"
    if requested_positive_class and task_id != "classification":
        raise PipelineInputError("positiveClass 只适用于 classification 任务。")
    if task_id == "classification" and target_column:
        target_values_series = (
            table[target_column]
            .dropna()
            .astype(str)
            .str.strip()
        )
        target_values = sorted(set(target_values_series[target_values_series != ""].tolist()))
        if requested_positive_class:
            if len(target_values) != 2:
                raise PipelineInputError("positiveClass 只适用于恰好两个类别的分类目标列。")
            matched_positive_class = (
                requested_positive_class
                if requested_positive_class in target_values
                else ""
            )
            target_is_numeric = bool(
                pd.api.types.is_numeric_dtype(table[target_column])
                and not pd.api.types.is_bool_dtype(table[target_column])
            )
            if not matched_positive_class and target_is_numeric:
                from decimal import Decimal, InvalidOperation

                try:
                    requested_numeric = Decimal(requested_positive_class)
                except InvalidOperation:
                    requested_numeric = None
                if requested_numeric is not None and requested_numeric.is_finite():
                    numeric_matches = []
                    for actual_label in target_values:
                        try:
                            actual_numeric = Decimal(actual_label)
                        except InvalidOperation:
                            continue
                        if actual_numeric.is_finite() and actual_numeric == requested_numeric:
                            numeric_matches.append(actual_label)
                    if len(numeric_matches) == 1:
                        matched_positive_class = numeric_matches[0]
            if not matched_positive_class:
                raise PipelineInputError(
                    "显式正类 %s 不在分类目标列 %s 的实际取值中；请按 Clinic 表中的标签原文填写。"
                    % (requested_positive_class, target_column)
                )
            resolved_positive_class = matched_positive_class
            positive_class_source = "explicit_user_input"
        elif len(target_values) == 2:
            resolved_positive_class, positive_class_source = infer_safe_positive_class(target_values)
            if not resolved_positive_class:
                raise PipelineInputError(
                    "二分类目标列 %s 的正类不能安全自动推断（类别：%s）。"
                    "请在界面填写“本次二分类正类”，或使用 --positive-class 按标签原文指定。"
                    % (target_column, "、".join(target_values))
                )
        else:
            positive_class_source = "not_applicable_multiclass"
    elif requested_positive_class and not classification_target_selection_error:
        raise PipelineInputError("已指定正类，但 Clinic 表没有可用的分类目标列。")

    available_survival_endpoints = []
    incomplete_survival_endpoints = []
    for endpoint_id, time_key, event_key in SURVIVAL_ENDPOINT_PAIRS:
        time_column = str(survival_columns.get(time_key, "") or "")
        event_column = str(survival_columns.get(event_key, "") or "")
        if time_column and event_column:
            available_survival_endpoints.append(
                {
                    "id": endpoint_id,
                    "timeKey": time_key,
                    "eventKey": event_key,
                    "timeColumn": time_column,
                    "eventColumn": event_column,
                }
            )
        elif time_column or event_column:
            incomplete_survival_endpoints.append(
                {
                    "id": endpoint_id,
                    "missing": [
                        key
                        for key, value in ((time_key, time_column), (event_key, event_column))
                        if not value
                    ],
                }
            )

    required_survival_missing = []
    if task_id == "survival" and not available_survival_endpoints:
        required_survival_missing = [
            column for column in EXPECTED_SURVIVAL_COLUMNS if column not in survival_columns
        ]
    requested_survival_endpoint = str(survival_endpoint or "").strip().upper()
    if requested_survival_endpoint == "AUTO":
        requested_survival_endpoint = ""
    requested_survival_time_unit = str(survival_time_unit or "").strip().casefold()
    if requested_survival_time_unit and task_id != "survival":
        raise PipelineInputError("survivalTimeUnit 只适用于 survival 任务。")
    if (
        requested_survival_time_unit
        and requested_survival_time_unit not in SURVIVAL_TIME_UNITS
    ):
        raise PipelineInputError(
            "生存时间单位必须显式选择 days、weeks、months 或 years；"
            "系统不会根据列名或数值范围猜测。"
        )
    selected_survival_endpoint: Dict[str, object] = {}
    survival_endpoint_selection_error = ""
    if task_id == "survival" and available_survival_endpoints:
        if requested_survival_endpoint:
            selected_survival_endpoint = next(
                (
                    dict(endpoint)
                    for endpoint in available_survival_endpoints
                    if str(endpoint.get("id", "") or "").upper()
                    == requested_survival_endpoint
                ),
                {},
            )
            if not selected_survival_endpoint:
                available_ids = "、".join(
                    str(endpoint.get("id", "") or "")
                    for endpoint in available_survival_endpoints
                )
                survival_endpoint_selection_error = (
                    "显式选择的生存终点 %s 在 Clinic 表中不是完整 time/event 对；可用终点：%s。"
                    % (requested_survival_endpoint, available_ids or "无")
                )
        elif len(available_survival_endpoints) == 1:
            selected_survival_endpoint = dict(available_survival_endpoints[0])
        else:
            available_ids = "、".join(
                str(endpoint.get("id", "") or "")
                for endpoint in available_survival_endpoints
            )
            survival_endpoint_selection_error = (
                "检测到多个完整生存终点（%s），禁止静默默认选择；"
                "请在运行配置中显式选择本次研究终点。" % available_ids
            )
    if selected_survival_endpoint:
        selected_survival_endpoint["timeUnit"] = requested_survival_time_unit
        selected_survival_endpoint["timeUnitStatus"] = (
            "declared" if requested_survival_time_unit else "not_declared"
        )

    reserved = set(identity_columns)
    reserved.add(ID_COLUMN)
    reserved.update(survival_columns.values())
    reserved.update(structural_columns)
    # A colour-marked outcome label is a key column, never a model feature, even
    # on a survival run where it is not the active endpoint.
    reserved.update(marked_labels)
    # Any survival endpoint / time / status / event column is an outcome and must
    # never become a model feature -- in EITHER task.  On a survival run this
    # prevents target leakage from a raw research table that carries other
    # outcome columns beside the selected endpoint (e.g. 死亡时间/死亡状态、
    # 进展时间、复发状态、转移事件、最后随访时间), which otherwise let the model
    # "predict" survival from death status itself.  Previously this reservation
    # ran only for classification, so survival runs leaked silently.
    reserved.update(
        str(column)
        for column in columns
        if survival_endpoint_like(column)
    )
    if task_id == "classification":
        # Every plausible outcome remains reserved, including candidates that
        # were not selected.  This prevents a second endpoint (for example
        # ``group`` beside ``Recurrence Status``) from leaking into features.
        reserved.update(available_classification_targets)
    if target_column:
        reserved.add(target_column)
    feature_columns = [column for column in columns if column not in reserved]
    numeric_features = [
        column for column in feature_columns if pd.api.types.is_numeric_dtype(table[column])
    ]
    categorical_features = [
        column for column in feature_columns if column not in numeric_features
    ]

    return {
        "idColumn": ID_COLUMN,
        "identityColumns": identity_columns,
        "centerColumn": center_column,
        "groupColumn": group_column,
        "structuralColumns": structural_columns,
        "reservedColumns": [column for column in columns if column in reserved],
        "taskId": task_id,
        "survivalColumns": survival_columns,
        "missingSurvivalColumns": required_survival_missing,
        "availableSurvivalEndpoints": available_survival_endpoints,
        "incompleteSurvivalEndpoints": incomplete_survival_endpoints,
        "requestedSurvivalEndpoint": requested_survival_endpoint,
        "requestedSurvivalTimeUnit": requested_survival_time_unit,
        "survivalTimeUnit": requested_survival_time_unit,
        "selectedSurvivalEndpoint": selected_survival_endpoint,
        "survivalEndpointSelectionRequired": bool(
            task_id == "survival"
            and len(available_survival_endpoints) > 1
            and not requested_survival_endpoint
        ),
        "survivalEndpointSelectionError": survival_endpoint_selection_error,
        "availableClassificationTargets": available_classification_targets,
        "requestedClassificationTarget": requested_classification_target,
        "classificationTarget": target_column or "",
        "classificationTargetSource": classification_target_source,
        "classificationTargetSelectionRequired": bool(
            task_id == "classification"
            and len(available_classification_targets) > 1
            and not requested_classification_target
        ),
        "classificationTargetSelectionError": classification_target_selection_error,
        "requestedPositiveClass": requested_positive_class,
        "positiveClass": resolved_positive_class,
        "positiveClassSource": positive_class_source,
        "featureColumns": feature_columns,
        "numericFeatureColumns": numeric_features,
        "categoricalFeatureColumns": categorical_features,
    }


def resolve_manifest_survival_columns(
    manifest: Mapping[str, object],
    available_columns: Optional[Iterable[object]] = None,
    preferred_time: object = "",
    preferred_event: object = "",
) -> Tuple[str, str]:
    """Resolve one auditable survival endpoint from a queue manifest.

    A manifest with ``selectedSurvivalEndpoint`` is authoritative: callers
    must not fall back to OS merely because multiple OS/PFS/DFS pairs happen
    to be present.  Explicit preferences are retained only for legacy
    manifests that predate endpoint selection.
    """

    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, Mapping) else {}
    selected = schema.get("selectedSurvivalEndpoint", {})
    selected = selected if isinstance(selected, Mapping) else {}
    column_names = (
        {str(column) for column in available_columns}
        if available_columns is not None
        else None
    )

    selected_time = str(selected.get("timeColumn", "") or "")
    selected_event = str(selected.get("eventColumn", "") or "")
    if selected_time or selected_event:
        if not selected_time or not selected_event:
            raise PipelineInputError("队列清单中的 selectedSurvivalEndpoint 不完整。")
        if column_names is not None and (
            selected_time not in column_names or selected_event not in column_names
        ):
            raise PipelineInputError(
                "队列清单选择的生存终点列在当前数据中不存在：%s / %s。"
                % (selected_time, selected_event)
            )
        return selected_time, selected_event

    survival = schema.get("survivalColumns", {})
    survival = survival if isinstance(survival, Mapping) else {}
    preferred_time_text = str(preferred_time or "").strip()
    preferred_event_text = str(preferred_event or "").strip()
    candidates = []
    if preferred_time_text or preferred_event_text:
        candidates.append(
            (
                str(survival.get(preferred_time_text) or preferred_time_text),
                str(survival.get(preferred_event_text) or preferred_event_text),
            )
        )
    for endpoint_id, time_key, event_key in SURVIVAL_ENDPOINT_PAIRS:
        candidates.append(
            (str(survival.get(time_key) or ""), str(survival.get(event_key) or ""))
        )
    for endpoint_id, time_key, event_key in SURVIVAL_ENDPOINT_PAIRS:
        candidates.append((time_key, event_key))
    for endpoint_id, time_key, event_key in SURVIVAL_ENDPOINT_PAIRS:
        candidates.append((endpoint_id, "%s status" % endpoint_id))
    for time_column, event_column in candidates:
        if not time_column or not event_column:
            continue
        if column_names is None or (
            time_column in column_names and event_column in column_names
        ):
            return time_column, event_column
    raise PipelineInputError("没有找到与队列清单一致的可用生存 time/event 列。")


def resolve_manifest_survival_time_unit(manifest: Mapping[str, object]) -> str:
    """Return the explicitly declared follow-up unit without guessing.

    New manifests bind the value both to the clinical schema and to the
    selected endpoint.  Legacy manifests may omit both.  Any unsupported or
    conflicting declaration is rejected because silently choosing one would
    change every reported prediction horizon.
    """

    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, Mapping) else {}
    selected = schema.get("selectedSurvivalEndpoint", {})
    selected = selected if isinstance(selected, Mapping) else {}
    declared = [
        str(value or "").strip().casefold()
        for value in (selected.get("timeUnit", ""), schema.get("survivalTimeUnit", ""))
        if str(value or "").strip()
    ]
    invalid = [value for value in declared if value not in SURVIVAL_TIME_UNITS]
    if invalid:
        raise PipelineInputError(
            "队列清单包含不支持的生存时间单位 %s；仅允许 days/weeks/months/years。"
            % invalid[0]
        )
    unique = sorted(set(declared))
    if len(unique) > 1:
        raise PipelineInputError(
            "队列清单的生存时间单位声明冲突（%s）；拒绝继续解释预测时点。"
            % "、".join(unique)
        )
    return unique[0] if unique else ""


def coerce_binary_event_values(
    values: object,
    event_column: object = "event",
) -> pd.Series:
    """Coerce one event column while rejecting every non-binary observation.

    Missing cells retain the existing downstream drop-missing behavior.  Every
    non-missing cell must be numerically equivalent to 0 or 1; arbitrary text,
    booleans, negative values, infinities, and other event codes fail closed.
    """

    series = values.copy() if isinstance(values, pd.Series) else pd.Series(values)
    blank = series.map(lambda value: isinstance(value, str) and not value.strip())
    missing = series.isna() | blank
    boolean = series.map(pd.api.types.is_bool)
    numeric = pd.to_numeric(series.mask(blank), errors="coerce")
    invalid = (~missing) & (boolean | numeric.isna() | ~numeric.isin([0.0, 1.0]))
    if bool(invalid.any()):
        samples = []
        for value in series.loc[invalid].tolist():
            rendered = str(value).strip() or "<空>"
            if rendered not in samples:
                samples.append(rendered)
            if len(samples) >= 5:
                break
        raise PipelineInputError(
            "%s 事件编码只能使用数值 0/1（允许 0.0/1.0）；发现非法值：%s。"
            % (str(event_column or "event"), "、".join(samples))
        )
    return numeric


def coerce_positive_survival_times(
    values: object,
    time_column: object = "time",
) -> pd.Series:
    """Coerce one selected time column without silently dropping bad values."""

    series = values.copy() if isinstance(values, pd.Series) else pd.Series(values)
    blank = series.map(lambda value: isinstance(value, str) and not value.strip())
    missing = series.isna() | blank
    boolean = series.map(pd.api.types.is_bool)
    numeric = pd.to_numeric(series.mask(blank), errors="coerce")
    finite = numeric.map(
        lambda value: True if pd.isna(value) else math.isfinite(float(value))
    )
    invalid = (~missing) & (boolean | numeric.isna() | ~finite | (numeric <= 0))
    if bool(invalid.any()):
        samples = []
        for value in series.loc[invalid].tolist():
            rendered = str(value).strip() or "<空>"
            if rendered not in samples:
                samples.append(rendered)
            if len(samples) >= 5:
                break
        raise PipelineInputError(
            "%s 生存时间必须为大于 0 的有限数值；发现非法值：%s。"
            % (str(time_column or "time"), "、".join(samples))
        )
    return numeric


def validate_selected_survival_outcome(
    table: pd.DataFrame,
    schema: Mapping[str, object],
) -> Tuple[str, str, pd.Series, pd.Series]:
    """Resolve and strictly validate the selected survival time/event pair.

    Every executable route uses this one boundary so a direct module CLI cannot
    silently reinterpret non-binary events or discard invalid survival times.
    Missing cells remain eligible for the documented downstream complete-case
    filter, but each selected column must contain at least one usable value.
    """

    schema_mapping = schema if isinstance(schema, Mapping) else {}
    selection_error = str(
        schema_mapping.get("survivalEndpointSelectionError", "") or ""
    )
    if selection_error:
        raise PipelineInputError(selection_error)
    time_column, event_column = resolve_manifest_survival_columns(
        {"clinicalSchema": schema_mapping},
        available_columns=table.columns,
    )
    errors = []
    validated_time = None
    validated_event = None
    try:
        validated_time = coerce_positive_survival_times(
            table[time_column],
            time_column,
        )
        if int(validated_time.notna().sum()) == 0:
            errors.append("%s 无有效数值" % time_column)
    except PipelineInputError as exc:
        errors.append(str(exc))
    try:
        validated_event = coerce_binary_event_values(
            table[event_column],
            event_column,
        )
        if int(validated_event.notna().sum()) == 0:
            errors.append("%s 无有效数值" % event_column)
    except PipelineInputError as exc:
        errors.append(str(exc))
    if errors:
        raise PipelineInputError("；".join(errors))
    return time_column, event_column, validated_time, validated_event


def survival_endpoint_like(column: object) -> bool:
    """Identify outcome/time columns that must never be causal covariates."""

    name = str(column or "").strip().split("__", 1)[-1].strip().casefold()
    exact = {
        "os",
        "os status",
        "pfs",
        "pfs status",
        "dfs",
        "dfs status",
        "lrrfs",
        "lrrfs status",
        "dmfs",
        "dmfs status",
        "mortality status",
        "time of death",
        "cause of death",
        "progression status",
        "time to progression",
        "recurrence status",
        "time to recurrence",
        "recurrence event",
        "metastasis status",
        "time to metastasis",
        "metastasis event",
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
        "mfs",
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
    if compact.endswith(
        ("_event", "_survival", "_survival_time", "_survival_status", "_outcome")
    ):
        return True

    # Chinese outcome columns never match the English aliases, so a raw research
    # table (e.g. 死亡时间/死亡状态、进展时间、复发状态、转移事件、最后随访时间) would
    # otherwise leak the endpoint into the feature set.  Require an endpoint word
    # *and* a time/status/event suffix so baseline covariates such as 基线转移/
    # M 分期、同期化疗状态、诱导化疗次数 are kept as legitimate features.
    cjk_endpoint_words = (
        "死亡", "进展", "复发", "转移", "无进展", "无病", "无复发", "无转移",
        "疾病进展", "局部复发", "区域复发", "远处转移", "局部区域复发", "随访",
    )
    cjk_outcome_suffixes = ("时间", "状态", "事件", "结局", "日期")
    if any(word in name for word in cjk_endpoint_words) and any(
        suffix in name for suffix in cjk_outcome_suffixes
    ):
        return True
    if any(
        term in name
        for term in ("生存期", "生存时间", "总生存", "无进展生存", "无病生存", "无复发生存")
    ):
        return True
    # 随访 (follow-up) is post-baseline by definition, so any follow-up column
    # (随访并发肿瘤、随访日期、随访方式…) is never a baseline predictor and is
    # excluded to avoid leaking post-baseline information into the model.
    if "随访" in name:
        return True
    return False


def clinical_export_without_identity(
    table: pd.DataFrame,
    schema: Mapping[str, object],
) -> pd.DataFrame:
    """Remove every linkage identity except the canonical deidentified ID."""

    identity_columns = set(str(value) for value in (schema.get("identityColumns", []) or []))
    columns = [
        column
        for column in table.columns
        if str(column) == ID_COLUMN or str(column) not in identity_columns
    ]
    return table.loc[:, columns].copy()


def patient_id_from_image(path: Path) -> str:
    return strip_nii_gz(path.name).strip()


def patient_id_from_mask(path: Path) -> str:
    stem = strip_nii_gz(path.name).strip()
    lower_stem = stem.lower()
    for suffix in MASK_SUFFIXES:
        if lower_stem.endswith(suffix):
            return stem[: -len(suffix)].strip()
    return stem


def clean_sequence_name(value: object, fallback: str) -> str:
    text = str(value or "").strip()
    if not text:
        return fallback
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^0-9A-Za-z_\-]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_-")
    return text or fallback


def infer_sequence_name(root: Path, path: Path, kind: str) -> str:
    root = root.resolve()
    payload_dirs = {"images", "image", "imgs", "masks", "mask", "segs", "labels"}
    try:
        relative = path.relative_to(root)
        folders = [part for part in relative.parts[:-1] if part.lower() not in payload_dirs]
        if folders:
            return clean_sequence_name(folders[0], "default")
    except ValueError:
        pass
    # Files placed directly in independently selected Image and Mask roots must
    # share one sequence name; using "image" vs "mask" made valid pairs miss.
    return "default"


def sequence_allowed(sequence: str, sequence_filter: object = "") -> bool:
    text = str(sequence_filter or "").strip()
    if not text or text.lower() in {"all", "*"}:
        return True
    sequence_lower = sequence.lower()
    filters = [item.strip().lower() for item in re.split(r"[,;|]", text) if item.strip()]
    for item in filters:
        if item.endswith("*") and sequence_lower.startswith(item[:-1]):
            return True
        if sequence_lower.startswith(item) or item in sequence_lower:
            return True
    return False


def should_reject_non_nii(root: Path, path: Path) -> bool:
    if path.suffix.lower() == ".json":
        # Adjacent BIDS/converter sidecars are part of modality inference.
        return False
    payload_dirs = {"images", "image", "imgs", "masks", "mask", "segs", "labels"}
    if path.parent.name.lower() in payload_dirs:
        return True
    if root.name.lower() in payload_dirs and path.parent == root:
        return True
    return False


def path_matches_kind(root: Path, path: Path, kind: str) -> bool:
    image_dirs = {"images", "image", "imgs"}
    mask_dirs = {"masks", "mask", "segs", "labels"}
    parent_name = path.parent.name.lower()
    kind_lower = kind.lower()
    if parent_name in image_dirs:
        return kind_lower == "image"
    if parent_name in mask_dirs:
        return kind_lower == "mask"
    if root.name.lower() in image_dirs:
        return kind_lower == "image"
    if root.name.lower() in mask_dirs:
        return kind_lower == "mask"
    return True


def sequence_sort_key(sequence: str) -> Tuple[int, str]:
    text = sequence.lower()
    modality_rank = 9
    if "t1ce" in text or "t1c" in text or "ce" in text:
        modality_rank = 0
    elif "t1wi" in text or re.search(r"(^|_)t1($|_)", text):
        modality_rank = 1
    elif "t2wi" in text or re.search(r"(^|_)t2($|_)", text):
        modality_rank = 2
    elif "flair" in text:
        modality_rank = 3
    return (modality_rank, text)


ChannelIndex = Dict[str, Dict[str, str]]


def resolve_patient_and_sequence(
    root: Path,
    path: Path,
    kind: str,
    known_patient_ids: Optional[Iterable[object]] = None,
) -> Tuple[str, str, str]:
    """Resolve sequence-first, patient-first, and flat multi-channel layouts.

    Existing ``<sequence>/<ID>.nii.gz`` datasets remain the simplest case.
    When Clinic IDs are available we also accept ``<ID>/<sequence>.nii.gz``
    and flat ``<ID>_<sequence>.nii.gz`` inputs without guessing where an ID
    ends: the longest known Clinic ID wins.
    """

    inferred_sequence = infer_sequence_name(root, path, kind)
    known = [str(value).strip() for value in (known_patient_ids or []) if str(value).strip()]
    known = sorted(set(known), key=lambda value: (-len(value), value.lower()))
    by_lower = {patient_id_filesystem_key(value): value for value in known}
    full_stem = strip_nii_gz(path.name).strip()
    if kind.lower() == "mask" and patient_id_filesystem_key(full_stem) in by_lower:
        # A legitimate case ID may itself end in _mask/_seg/_roi/_label.
        # Prefer an exact Clinic ID before interpreting that suffix as a file
        # naming convention.
        derived_id = full_stem
    else:
        derived_id = patient_id_from_mask(path) if kind.lower() == "mask" else patient_id_from_image(path)

    exact = by_lower.get(patient_id_filesystem_key(derived_id))
    if exact:
        try:
            exact_relative = path.relative_to(root.resolve())
            exact_folders = list(exact_relative.parts[:-1])
        except ValueError:
            exact_folders = []
        patient_folder_indexes = [
            index
            for index, value in enumerate(exact_folders)
            if patient_id_filesystem_key(value) == patient_id_filesystem_key(exact)
        ]
        if patient_folder_indexes:
            payload_dirs = {"images", "image", "imgs", "masks", "mask", "segs", "labels"}
            patient_index = patient_folder_indexes[0]
            sequence_folders = [
                value
                for index, value in enumerate(exact_folders)
                if index != patient_index and str(value).lower() not in payload_dirs
            ]
            sequence = clean_sequence_name(sequence_folders[-1], "default") if sequence_folders else "default"
            return exact, sequence, "patient_folder"
        return exact, inferred_sequence, "filename_exact"

    derived_lower = derived_id.lower()
    for patient_id in known:
        patient_lower = patient_id.casefold()
        if not derived_lower.casefold().startswith(patient_lower) or len(derived_id) <= len(patient_id):
            continue
        separator = derived_id[len(patient_id)]
        if separator not in {"_", "-", "."}:
            continue
        sequence = clean_sequence_name(derived_id[len(patient_id) + 1 :], "default")
        return patient_id, sequence, "flat_filename"

    try:
        relative = path.relative_to(root.resolve())
        folders = list(relative.parts[:-1])
    except ValueError:
        folders = []
    patient_folder_index = -1
    patient_id = ""
    for index, folder in enumerate(folders):
        candidate = by_lower.get(patient_id_filesystem_key(folder))
        if candidate:
            patient_folder_index = index
            patient_id = candidate
            break
    if patient_id:
        payload_dirs = {"images", "image", "imgs", "masks", "mask", "segs", "labels"}
        remaining_folders = [
            value
            for index, value in enumerate(folders)
            if index != patient_folder_index and str(value).lower() not in payload_dirs
        ]
        generic_stems = payload_dirs | {"scan", "volume", "roi", "seg", "label"}
        if remaining_folders:
            sequence = clean_sequence_name(remaining_folders[-1], "default")
        elif derived_lower in generic_stems:
            sequence = "default"
        else:
            sequence = clean_sequence_name(derived_id, "default")
        return patient_id, sequence, "patient_folder"

    return derived_id, inferred_sequence, "legacy_filename"


def collect_nii_gz_files(
    folder: Path,
    kind: str,
    sequence_filter: object = "",
    known_patient_ids: Optional[Iterable[object]] = None,
) -> Tuple[ChannelIndex, Dict[str, object]]:
    ensure_folder(folder, kind)
    id_to_sequences: Dict[str, Dict[str, List[str]]] = defaultdict(lambda: defaultdict(list))
    rejected = []
    skipped_by_filter = []
    header_warnings = []
    layout_counts: Dict[str, int] = defaultdict(int)
    physical_files = 0

    try:
        candidate_paths = iter_files_no_reparse(folder)
        paths = list(candidate_paths)
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    for path in paths:
        if not is_nii_gz(path):
            if should_reject_non_nii(folder, path):
                rejected.append(str(path))
            continue
        if not path_matches_kind(folder, path, kind):
            continue
        physical_files += 1
        patient_id, sequence, layout = resolve_patient_and_sequence(
            folder,
            path,
            kind,
            known_patient_ids=known_patient_ids,
        )
        if not patient_id:
            continue
        layout_counts[layout] += 1
        try:
            logical_sources = inspect_nifti_channels(path, sequence, kind)
        except ImagingProfileError as exc:
            raise PipelineInputError(str(exc)) from exc
        selected = 0
        for source in logical_sources:
            logical_sequence = str(source.descriptor.get("channelId", sequence))
            if not sequence_allowed(logical_sequence, sequence_filter):
                continue
            id_to_sequences[patient_id][logical_sequence].append(source)
            selected += 1
            header_warnings.extend(str(item) for item in source.descriptor.get("warnings", []) or [])
        if selected == 0:
            skipped_by_filter.append(str(path))

    duplicates = {}
    clean_index: ChannelIndex = {}
    for patient_id, sequence_paths in id_to_sequences.items():
        patient_channels = {}
        for sequence, paths in sequence_paths.items():
            if len(paths) > 1:
                duplicates.setdefault(patient_id, {})[sequence] = paths
            else:
                patient_channels[sequence] = paths[0]
        if patient_channels:
            clean_index[patient_id] = dict(
                sorted(
                    patient_channels.items(),
                    key=lambda item: logical_channel_sort_key(
                        item[0],
                        getattr(item[1], "descriptor", {}) or {},
                    ),
                )
            )

    channel_counts = [len(channels) for channels in clean_index.values()]
    sequence_names = []
    seen_sequences = set()
    for patient_id in sorted(clean_index, key=patient_id_filesystem_key):
        for sequence in clean_index[patient_id].keys():
            if sequence not in seen_sequences:
                seen_sequences.add(sequence)
                sequence_names.append(sequence)
    duplicate_diagnostics = {}
    for patient_id, sequence_paths in duplicates.items():
        preview = identity_hash_preview([patient_id], limit=1)
        key = preview[0] if preview else "sha256:empty"
        duplicate_diagnostics[key] = {
            str(sequence): int(len(paths)) for sequence, paths in sequence_paths.items()
        }
    diagnostics = {
        "totalNiiGz": physical_files,
        "totalLogicalChannels": sum(len(paths) for sequence_paths in id_to_sequences.values() for paths in sequence_paths.values()),
        "uniqueIds": len(clean_index),
        "sequenceNames": sequence_names,
        "minChannelsPerId": int(min(channel_counts)) if channel_counts else 0,
        "maxChannelsPerId": int(max(channel_counts)) if channel_counts else 0,
        "duplicateIds": duplicate_diagnostics,
        "rejectedNonNiiGzFileHashes": diagnostic_hash_preview(rejected, "rejected-path", limit=200),
        "rejectedNonNiiGzFileCount": int(len(rejected)),
        "skippedBySequenceFilterHashes": diagnostic_hash_preview(
            skipped_by_filter,
            "filtered-path",
            limit=200,
        ),
        "skippedBySequenceFilterCount": int(len(skipped_by_filter)),
        "sequenceFilter": str(sequence_filter or ""),
        "headerWarnings": list(dict.fromkeys(header_warnings))[:100],
        "layoutCounts": dict(sorted(layout_counts.items())),
    }
    return clean_index, diagnostics


def reject_reparse_ancestors(path: Path, label: str) -> None:
    """Reject lexical paths that traverse a symlink or Windows junction."""

    current = Path(os.path.abspath(str(Path(path).expanduser())))
    while True:
        try:
            current.lstat()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise PipelineInputError("无法读取%s路径元数据：%s" % (label, current)) from exc
        else:
            if current.is_symlink() or is_reparse_point(current):
                raise PipelineInputError("%s路径不能穿过符号链接或 junction：%s" % (label, current))
        if current.parent == current:
            break
        current = current.parent


def find_mapping_file(image_dir: Path, mask_dir: Path, clinic_path: Path) -> Optional[Path]:
    """Find one unambiguous mapping at the three inputs' common dataset root.

    A generic ``mapping.csv`` in an arbitrary parent/ancestor is not evidence
    that it belongs to the selected cohort.  Automatic discovery is therefore
    deliberately narrow: Image and Mask must be the common root itself or one
    direct child of it, Clinic must be stored at that root (or one direct child
    directory), and exactly one recognised filename may exist at the root.
    """

    image_base = Path(image_dir).expanduser()
    mask_base = Path(mask_dir).expanduser()
    clinic_base = Path(clinic_path).expanduser().parent
    for selected_path in (image_base, mask_base, Path(clinic_path).expanduser()):
        reject_reparse_ancestors(selected_path, "输入数据集")
    bases = [image_base, mask_base, clinic_base]
    try:
        absolute_bases = [Path(os.path.abspath(str(base))) for base in bases]
        common_root = Path(os.path.commonpath([str(base) for base in absolute_bases]))
    except (OSError, ValueError):
        return None
    if common_root.parent == common_root:
        return None
    try:
        relative_bases = [base.relative_to(common_root) for base in absolute_bases]
    except ValueError:
        return None
    if any(len(relative.parts) > 1 for relative in relative_bases):
        return None
    if common_root.is_symlink() or is_reparse_point(common_root):
        raise PipelineInputError("共同数据集根不能是符号链接或 junction：%s" % common_root)

    clinic_absolute = Path(os.path.abspath(str(Path(clinic_path).expanduser())))
    candidates = []
    for name in MAPPING_FILENAMES:
        candidate = common_root / name
        try:
            candidate.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise PipelineInputError("无法读取去标识映射路径元数据：%s" % candidate) from exc
        # A cohort table is allowed to be named mapping.csv.  It is an input,
        # not an automatically discovered private sidecar.
        if Path(os.path.abspath(str(candidate))) == clinic_absolute:
            continue
        if candidate.is_symlink() or is_reparse_point(candidate):
            raise PipelineInputError("去标识映射不能是符号链接或 junction：%s" % candidate)
        if not candidate.is_file():
            raise PipelineInputError("识别到的去标识映射名称不是普通文件：%s" % candidate)
        try:
            candidate_resolved = candidate.resolve()
        except OSError as exc:
            raise PipelineInputError("无法解析去标识映射路径：%s" % candidate) from exc
        candidates.append(candidate_resolved)
    if len(candidates) > 1:
        raise PipelineInputError(
            "共同数据集根存在多个去标识映射，无法静默判断应使用哪一个：%s"
            % "、".join(path.name for path in candidates)
        )
    return candidates[0] if candidates else None


def read_deid_mapping(mapping_path: Path) -> Dict[str, str]:
    try:
        safe_files = list(iter_files_no_reparse(mapping_path))
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    if len(safe_files) != 1:
        raise PipelineInputError("去标识映射必须是一个可读取的普通文件：%s" % mapping_path)
    try:
        mapping_table = pd.read_csv(
            mapping_path,
            encoding="utf-8-sig",
            dtype=str,
            keep_default_na=False,
            na_filter=False,
        )
    except UnicodeDecodeError:
        mapping_table = pd.read_csv(
            mapping_path,
            encoding="gbk",
            dtype=str,
            keep_default_na=False,
            na_filter=False,
        )
    mapping_table.columns = [str(column).strip() for column in mapping_table.columns]
    lower_map = {column.lower(): column for column in mapping_table.columns}
    old_col = lower_map.get("old_id") or lower_map.get("oldid") or lower_map.get("source_id")
    new_col = lower_map.get("new_deidentified_id") or lower_map.get("new_id") or lower_map.get("deid")
    if not old_col or not new_col:
        raise PipelineInputError(
            "去标识映射缺少 old_id/source_id 或 new_deidentified_id/new_id/deid 列：%s" % mapping_path
        )
    result = {}
    for old_raw, new_raw in mapping_table[[old_col, new_col]].itertuples(index=False, name=None):
        old_value = normalize_patient_id(old_raw)
        new_value = normalize_patient_id(new_raw)
        if old_value and new_value:
            existing = result.get(old_value)
            if existing and existing != new_value:
                raise PipelineInputError(
                    "去标识映射中同一源 ID 指向多个目标 ID（源哈希：%s）"
                    % "、".join(identity_hash_preview([old_value]))
                )
            result[old_value] = new_value
    if not result:
        raise PipelineInputError("去标识映射没有任何有效 ID 对：%s" % mapping_path)
    normalized_sources = [patient_id_filesystem_key(value) for value in result.keys()]
    if len(normalized_sources) != len(set(normalized_sources)):
        raise PipelineInputError("去标识映射的源 ID 在 Windows/Unicode 规范化后不唯一：%s" % mapping_path)
    normalized_targets = [patient_id_filesystem_key(value) for value in result.values()]
    if len(normalized_targets) != len(set(normalized_targets)):
        raise PipelineInputError("去标识映射的目标 ID 不唯一，不能合并病例：%s" % mapping_path)
    source_target_keys = {
        patient_id_filesystem_key(source): patient_id_filesystem_key(target)
        for source, target in result.items()
    }
    unsafe_overlap = {
        source_key
        for source_key, target_key in source_target_keys.items()
        if target_key in source_target_keys and target_key != source_key
    }
    if unsafe_overlap:
        overlap_values = [
            source for source in result.keys() if patient_id_filesystem_key(source) in unsafe_overlap
        ]
        raise PipelineInputError(
            "去标识映射的源域与目标域重叠，可能形成链或环，已拒绝（重叠 %d 个，哈希：%s）"
            % (len(unsafe_overlap), "、".join(identity_hash_preview(overlap_values)))
        )
    return result


def select_mapping_source_column(table: pd.DataFrame, mapping: Dict[str, str]) -> str:
    """Choose the most specific recognised identity column covered by mapping."""

    candidates = []
    for key in MAPPING_SOURCE_IDENTITY_KEYS:
        candidates.extend(
            str(column) for column in table.columns if identity_column_key(column) == key
        )
    if ID_COLUMN in table.columns:
        candidates.append(ID_COLUMN)
    candidates = list(dict.fromkeys(candidates))
    if not candidates:
        return ID_COLUMN

    mapping_source_keys = {patient_id_filesystem_key(value) for value in mapping.keys()}
    mapping_target_keys = {patient_id_filesystem_key(value) for value in mapping.values()}
    scored = []
    for index, column in enumerate(candidates):
        values = table[column].map(normalize_patient_id).map(patient_id_filesystem_key)
        mapped_count = int(values.isin(mapping_source_keys).sum())
        target_count = int(values.isin(mapping_target_keys).sum())
        scored.append((column, mapped_count, target_count, index))

    row_count = int(len(table))
    fully_raw = [item for item in scored if item[1] == row_count]
    if fully_raw:
        return fully_raw[0][0]
    fully_deidentified = [item for item in scored if item[2] == row_count]
    if fully_deidentified:
        return fully_deidentified[0][0]
    scored.sort(key=lambda item: (-item[1], -item[2], item[3]))
    return scored[0][0]


def apply_deid_mapping_if_available(
    table: pd.DataFrame,
    clinic_path: Path,
    image_dir: Path,
    mask_dir: Path,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    mapping_path = find_mapping_file(image_dir, mask_dir, clinic_path)
    diagnostics = {
        "mappingPath": str(mapping_path) if mapping_path else "",
        "sourceColumn": "",
        "identityColumns": detect_identity_columns(table.columns),
        "mappedRows": 0,
        "alreadyDeidentifiedRows": 0,
        "unmappedRows": 0,
        "missingIdHashPreview": [],
        "status": "not_found",
    }
    if not mapping_path:
        return table, diagnostics
    mapping = read_deid_mapping(mapping_path)

    source_column = select_mapping_source_column(table, mapping)

    source_values = table[source_column].map(normalize_patient_id)
    mapping_by_key = {patient_id_filesystem_key(key): value for key, value in mapping.items()}
    mapped_values = source_values.map(
        lambda value: mapping_by_key.get(patient_id_filesystem_key(value), "")
    )
    mapped_count = int((mapped_values != "").sum())
    mapping_targets = {patient_id_filesystem_key(value) for value in mapping.values()}
    already_mask = source_values.map(
        lambda value: patient_id_filesystem_key(value) in mapping_targets
    )
    already_mapped_count = int(already_mask.sum())
    unresolved_mask = (mapped_values == "") & ~already_mask
    unresolved_count = int(unresolved_mask.sum())
    diagnostics.update(
        {
            "sourceColumn": source_column,
            "mappedRows": mapped_count,
            "alreadyDeidentifiedRows": already_mapped_count,
            "unmappedRows": unresolved_count,
            "status": "applied" if mapped_count == len(table) else "coverage_error",
        }
    )
    if already_mapped_count == len(table) and mapped_count == 0:
        diagnostics.update({"status": "already_deidentified", "unmappedRows": 0})
        return table, diagnostics
    if mapped_count != len(table):
        missing_values = sorted(
            {
                value
                for value, unresolved in zip(source_values.tolist(), unresolved_mask.tolist())
                if unresolved
            }
        )
        missing_hashes = identity_hash_preview(missing_values)
        diagnostics.update(
            {
                "unmappedRows": unresolved_count,
                "missingIdHashPreview": missing_hashes,
            }
        )
        raise PipelineInputError(
            "检测到去标识映射后必须 100%% 覆盖 Clinic 的 %s；当前映射 %d/%d 行，"
            "已是目标域 %d 行，未覆盖 %d 行（未覆盖身份哈希预览：%s）"
            % (
                source_column,
                mapped_count,
                len(table),
                already_mapped_count,
                unresolved_count,
                "、".join(missing_hashes) or "无",
            )
        )

    table = table.copy()
    table[ID_COLUMN] = mapped_values.tolist()
    mapped_keys = table[ID_COLUMN].map(patient_id_filesystem_key)
    conflicting_ids = sorted(table.loc[mapped_keys.duplicated(keep=False), ID_COLUMN].unique())
    if conflicting_ids:
        preview = "、".join(conflicting_ids[:8])
        raise PipelineInputError(
            "去标识映射后的 ID 在 Windows/Unicode 规范化后不唯一：%s。请修复映射表，不能合并病例。"
            % preview
        )
    return table, diagnostics


def to_json_mapping(mapping: Dict[str, str]) -> str:
    return json.dumps(mapping, ensure_ascii=False, sort_keys=True)


def build_match_table(
    clinical_table: pd.DataFrame,
    image_index: ChannelIndex,
    mask_index: ChannelIndex,
    allow_extra_masks: bool = False,
) -> pd.DataFrame:
    rows = []
    for patient_id in clinical_table[ID_COLUMN].tolist():
        image_channels = image_index.get(patient_id, {})
        mask_channels = mask_index.get(patient_id, {})
        try:
            channel_plan, binding = build_channel_plan(image_channels, mask_channels)
        except ImagingProfileError as exc:
            raise PipelineInputError("%s 的 Image/Mask 通道绑定无效：%s" % (patient_id, exc)) from exc
        missing_sequences = list(binding.get("missingMaskChannels", []) or [])
        extra_mask_sequences = list(binding.get("extraMaskChannels", []) or [])
        bound_plan = [item for item in channel_plan if str(item.get("mask_path", ""))]
        if image_channels and not missing_sequences and extra_mask_sequences and not allow_extra_masks:
            status = "extra_mask_channels"
        elif image_channels and not missing_sequences:
            status = "matched"
        elif image_channels and bound_plan:
            status = "incomplete_mask_channels"
        elif image_channels:
            status = "missing_mask"
        elif mask_channels:
            status = "missing_image"
        else:
            status = "missing_image_and_mask"

        planned_image_channels = {
            str(item.get("channel_id", "")): str(item.get("image_path", ""))
            for item in channel_plan
            if str(item.get("image_path", ""))
        }
        planned_mask_channels = {
            str(item.get("channel_id", "")): str(item.get("mask_path", ""))
            for item in channel_plan
            if str(item.get("mask_path", ""))
        }
        planned_sequences = [str(item.get("channel_id", "")) for item in channel_plan]
        primary = bound_plan[0] if bound_plan else (channel_plan[0] if channel_plan else {})
        rows.append(
            {
                "ID": patient_id,
                "image_path": str(primary.get("image_path", "")),
                "mask_path": str(primary.get("mask_path", "")),
                "image_channels": to_json_mapping(planned_image_channels),
                "mask_channels": to_json_mapping(planned_mask_channels),
                "channel_plan": json.dumps(channel_plan, ensure_ascii=False, sort_keys=True),
                "channel_plan_version": 1,
                "image_channel_count": len(channel_plan),
                "matched_channel_count": len(bound_plan),
                "image_sequences": "|".join(planned_sequences),
                "missing_mask_sequences": "|".join(missing_sequences),
                "extra_mask_sequences": "|".join(extra_mask_sequences),
                "status": status,
            }
        )
    return pd.DataFrame(rows)


def write_table(table: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".csv":
        table.to_csv(path, index=False, encoding="utf-8-sig")
    elif path.suffix.lower() in {".xlsx", ".xls"}:
        table.to_excel(path, index=False)
    else:
        raise PipelineInputError(f"不支持的表格输出格式：{path.suffix}")


def manifest_path_for(output_dir: Path) -> Path:
    return output_dir / "queue_manifest.json"


def load_queue_manifest(output_dir: object) -> Optional[Dict[str, object]]:
    path = manifest_path_for(Path(str(output_dir)))
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def run_queue_matching(
    task_id: str,
    experiment_id: str,
    clinic_path: object,
    image_dir: object,
    mask_dir: object,
    output_dir: object,
    sequence_filter: object = "",
    survival_endpoint: object = "",
    positive_class: object = "",
    classification_target: object = "",
    survival_time_unit: object = "",
) -> Dict[str, object]:
    clinic = as_path(clinic_path, "Clinic 表")
    images = as_path(image_dir, "Image 文件夹")
    masks = as_path(mask_dir, "Mask 文件夹")
    out = as_path(output_dir, "输出目录")
    requested_sequence_filter = str(sequence_filter or "")
    auto_sequence_filter = ""
    # Never discard a timepoint merely because T0_/T1_ folders coexist.  A
    # filter is a scientific cohort decision and therefore must be explicit
    # (for example, the dual-timepoint Habitat route passes ``all``).
    sequence_filter = requested_sequence_filter
    out.mkdir(parents=True, exist_ok=True)
    queue_dir = out / "queue_match"
    queue_dir.mkdir(parents=True, exist_ok=True)

    clinical_table = read_clinical_table(clinic)
    clinical_table, mapping_diagnostics = apply_deid_mapping_if_available(clinical_table, clinic, images, masks)
    schema = detect_clinical_schema(
        clinical_table,
        task_id,
        survival_endpoint=survival_endpoint,
        positive_class=positive_class,
        classification_target=classification_target,
        survival_time_unit=survival_time_unit,
    )
    if schema["missingSurvivalColumns"]:
        missing = "、".join(schema["missingSurvivalColumns"])
        raise PipelineInputError(
            "生存任务至少需要一组完整结局对：OS_time + OS_event、"
            "PFS_time + PFS_event，或 DFS_time + DFS_event。当前缺少："
            + missing
            + "。"
        )
    if task_id == "survival":
        validate_selected_survival_outcome(clinical_table, schema)
    else:
        validate_selected_classification_target(clinical_table, schema)

    known_patient_ids = clinical_table[ID_COLUMN].tolist()
    image_index, image_diagnostics = collect_nii_gz_files(
        images,
        "Image",
        sequence_filter=sequence_filter,
        known_patient_ids=known_patient_ids,
    )
    mask_index, mask_diagnostics = collect_nii_gz_files(
        masks,
        "Mask",
        # Preserve a default/shared Mask even when image channels are
        # explicitly filtered (for example T0 only). Binding happens after
        # image selection and records any unused exact masks separately.
        sequence_filter="",
        known_patient_ids=known_patient_ids,
    )
    if image_diagnostics["duplicateIds"]:
        duplicate_preview = "、".join(sorted(image_diagnostics["duplicateIds"].keys())[:8])
        raise PipelineInputError(f"Image 文件夹存在重复患者 ID/序列：{duplicate_preview}")
    if mask_diagnostics["duplicateIds"]:
        duplicate_preview = "、".join(sorted(mask_diagnostics["duplicateIds"].keys())[:8])
        raise PipelineInputError(f"Mask 文件夹存在重复患者 ID/序列：{duplicate_preview}")

    explicit_filter = bool(sequence_filter and str(sequence_filter).strip().lower() not in {"all", "*"})
    match_table = build_match_table(
        clinical_table,
        image_index,
        mask_index,
        allow_extra_masks=explicit_filter,
    )
    unexpected_extra = match_table[match_table["status"] == "extra_mask_channels"]
    if not unexpected_extra.empty:
        preview = "；".join(
            "%s 多出 %s" % (row.ID, row.extra_mask_sequences)
            for row in unexpected_extra.head(8).itertuples(index=False)
        )
        raise PipelineInputError(
            "发现没有对应 Image 通道的额外 Mask，已拒绝静默忽略：%s。"
            "若这是有意的单序列筛选，请显式使用 --sequence-filter。" % preview
        )
    matched_table = match_table[match_table["status"] == "matched"].copy()
    unmatched_table = match_table[match_table["status"] != "matched"].copy()

    if matched_table.empty:
        raise PipelineInputError("Clinic、Image、Mask 没有匹配到任何病例，请检查 ID、映射表和文件命名。")

    matched_ids = set(matched_table[ID_COLUMN].tolist())
    matched_clinical = clinical_table[clinical_table[ID_COLUMN].isin(matched_ids)].copy()
    feature_columns = list(schema["featureColumns"])
    feature_table = matched_clinical[[ID_COLUMN] + feature_columns].copy()
    matched_clinical_export = clinical_export_without_identity(matched_clinical, schema)

    matched_path = queue_dir / "matched_cohort.csv"
    unmatched_path = queue_dir / "unmatched_cohort.csv"
    features_path = queue_dir / "clinical_features.csv"
    matched_clinical_path = queue_dir / "matched_clinical.csv"
    write_table(matched_table, matched_path)
    write_table(unmatched_table, unmatched_path)
    write_table(feature_table, features_path)
    write_table(matched_clinical_export, matched_clinical_path)
    imaging_profile, channel_registry = write_imaging_artifacts(out, match_table)

    clinical_ids = set(clinical_table[ID_COLUMN].tolist())
    orphan_images = sorted(set(image_index.keys()) - clinical_ids)
    orphan_masks = sorted(set(mask_index.keys()) - clinical_ids)
    matched_channel_counts = matched_table["image_channel_count"].astype(int).tolist()
    matched_sequences = []
    seen_matched_sequences = set()
    for row in matched_table.itertuples(index=False):
        for channel in parse_channel_plan(row):
            sequence = str(channel.get("channel_id", ""))
            if sequence and sequence not in seen_matched_sequences:
                seen_matched_sequences.add(sequence)
                matched_sequences.append(sequence)
    counts = {
        "clinicalRows": int(len(clinical_table)),
        "matched": int(len(matched_table)),
        "unmatched": int(len(unmatched_table)),
        "imageFiles": int(image_diagnostics["totalNiiGz"]),
        "maskFiles": int(mask_diagnostics["totalNiiGz"]),
        "orphanImages": int(len(orphan_images)),
        "orphanMasks": int(len(orphan_masks)),
        "clinicalFeatures": int(len(feature_columns)),
        "numericClinicalFeatures": int(len(schema["numericFeatureColumns"])),
        "categoricalClinicalFeatures": int(len(schema["categoricalFeatureColumns"])),
        "minImageChannels": int(min(matched_channel_counts)) if matched_channel_counts else 0,
        "maxImageChannels": int(max(matched_channel_counts)) if matched_channel_counts else 0,
        "sequenceCount": int(len(matched_sequences)),
        "logicalImageChannels": int(image_diagnostics.get("totalLogicalChannels", image_diagnostics["totalNiiGz"])),
        "logicalMaskChannels": int(mask_diagnostics.get("totalLogicalChannels", mask_diagnostics["totalNiiGz"])),
    }
    manifest = {
        "schema": "huangsir.radiomics.queue_manifest.v2",
        "taskId": task_id,
        "experimentId": experiment_id,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "inputs": {
            "clinic": str(clinic),
            "imageDir": str(images),
            "maskDir": str(masks),
            "sequenceFilter": str(sequence_filter or ""),
            "requestedSequenceFilter": requested_sequence_filter,
            "autoSequenceFilter": auto_sequence_filter,
        },
        "outputs": {
            "outputDir": str(out),
            "queueDir": str(queue_dir),
            "matchedCohort": str(matched_path),
            "unmatchedCohort": str(unmatched_path),
            "clinicalFeatures": str(features_path),
            "matchedClinical": str(matched_clinical_path),
            "imagingProfile": str(out / "imaging_profile.json"),
            "channelRegistry": str(out / "channel_registry.json"),
        },
        "counts": counts,
        "clinicalSchema": schema,
        "idMappingDiagnostics": mapping_diagnostics,
        "imageDiagnostics": image_diagnostics,
        "maskDiagnostics": mask_diagnostics,
        "imagingProfile": imaging_profile,
        "channelRegistry": {
            "schema": channel_registry.get("schema", ""),
            "version": channel_registry.get("version", 1),
            "consistent": channel_registry.get("consistent", True),
            "digest": channel_registry.get("digest", ""),
            "channelNames": channel_registry.get("channelNames", []),
        },
        "sequenceNames": matched_sequences,
        "orphanImageIdHashes": identity_hash_preview(orphan_images, limit=100),
        "orphanMaskIdHashes": identity_hash_preview(orphan_masks, limit=100),
        "orphanImageCount": int(len(orphan_images)),
        "orphanMaskCount": int(len(orphan_masks)),
    }
    manifest_path = manifest_path_for(out)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
