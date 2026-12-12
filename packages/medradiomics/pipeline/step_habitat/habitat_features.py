from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import multiprocessing
import os
import time
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

_NATIVE_THREAD_ENV_VARS = (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS",
)
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
for _thread_env_name in _NATIVE_THREAD_ENV_VARS:
    if multiprocessing.current_process().name == "MainProcess":
        os.environ.setdefault(_thread_env_name, "1")
    else:
        os.environ[_thread_env_name] = "1"

import pandas as pd

from medradiomics.pipeline.core.imaging_profile import (
    ImagingProfileError,
    ordered_sequences,
    parse_channel_mapping,
    parse_channel_plan,
    read_nifti_sidecar,
    resolve_channel_spatial_adapter,
)
from medradiomics.pipeline.core.precomputed_provenance import (
    load_precomputed_feature_table,
    resolve_habitat_map_index_dependencies,
    sha256_file,
    validate_precomputed_feature_provenance,
    verify_precomputed_table_snapshot,
)
from medradiomics.pipeline.core.queue_match import ID_COLUMN, PipelineInputError
from medradiomics.pipeline.core.research_readiness import (
    mark_exploratory_readiness,
    merge_exploratory_readiness,
)
from medradiomics.pipeline.core.resilience import atomic_write_json
from medradiomics.pipeline.core.safe_paths import (
    UnsafePathError,
    find_preferred_file_no_reparse,
    inspect_path_no_reparse,
)


ProgressCallback = Callable[[int, int, str], None]

HABITAT_WORKERS_ENV = "HUANGSIR_HABITAT_WORKERS"
HABITAT_TASK_TIMEOUT_ENV = "HUANGSIR_HABITAT_TASK_TIMEOUT_SECONDS"
DEFAULT_HABITAT_WORKERS = 2
MAX_HABITAT_WORKERS = 4
DEFAULT_HABITAT_TASK_TIMEOUT_SECONDS = 6 * 60 * 60
MAX_PARALLEL_TASK_TIMEOUT_SECONDS = 24 * 60 * 60
HABITAT_MEMORY_PER_WORKER_BYTES = 2 * 1024 * 1024 * 1024
PARALLEL_MEMORY_FRACTION = 0.5

DEFAULT_HABITAT_COUNT = 4
DEFAULT_HABITAT_K_RANGE = [2, 3, 4, 5, 6, 7]
HABITAT_VERSION_DIRECTORY = "habitat_versions"
HABITAT_MODE_SINGLE = "single_timepoint_traditional"
HABITAT_MODE_DUAL = "dual_timepoint_delta"
HABITAT_MODES = {
    HABITAT_MODE_SINGLE: {
        "label": "单时间点传统生境",
        "caption": "局部影像组学描述符只计算并落盘一次，再从同一版本重组 K=2-7 亚区；一键流程默认 K=4。",
    },
    HABITAT_MODE_DUAL: {
        "label": "双时间点生境变化",
        "caption": "分别刻画 T0/T1 生境亚区，并输出体积、强度和纹理变化特征。",
    },
}
HABITAT_FEATURES = [
    "volume_ratio",
    "element_count",
    "voxel_count",
    "pixel_count",
    "volume_mm3",
    "area_mm2",
    "mean_intensity",
    "std_intensity",
    "texture_entropy",
    "boundary_contact",
]


def resolve_habitat_workers(value: Optional[object] = None) -> int:
    """Resolve a conservative process count for memory-heavy Habitat jobs."""

    raw = os.environ.get(HABITAT_WORKERS_ENV, "") if value is None else value
    if raw is None or str(raw).strip() == "":
        return DEFAULT_HABITAT_WORKERS
    try:
        workers = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise PipelineInputError(
            "%s 必须是 1-%d 的整数。" % (HABITAT_WORKERS_ENV, MAX_HABITAT_WORKERS)
        ) from exc
    if workers < 1:
        return 1
    return min(workers, MAX_HABITAT_WORKERS)


def resolve_habitat_task_timeout(value: Optional[object] = None) -> float:
    raw = os.environ.get(HABITAT_TASK_TIMEOUT_ENV, "") if value is None else value
    if raw is None or str(raw).strip() == "":
        return float(DEFAULT_HABITAT_TASK_TIMEOUT_SECONDS)
    try:
        seconds = float(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise PipelineInputError(
            "%s 必须是大于 0 且不超过 %d 的秒数。"
            % (HABITAT_TASK_TIMEOUT_ENV, MAX_PARALLEL_TASK_TIMEOUT_SECONDS)
        ) from exc
    if not math.isfinite(seconds) or seconds <= 0 or seconds > MAX_PARALLEL_TASK_TIMEOUT_SECONDS:
        raise PipelineInputError(
            "%s 必须是大于 0 且不超过 %d 的秒数。"
            % (HABITAT_TASK_TIMEOUT_ENV, MAX_PARALLEL_TASK_TIMEOUT_SECONDS)
        )
    return float(seconds)


def _available_memory_bytes() -> Optional[int]:
    if os.name == "nt":
        try:
            import ctypes

            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _MemoryStatusEx()
            status.dwLength = ctypes.sizeof(_MemoryStatusEx)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullAvailPhys)
        except Exception:  # noqa: BLE001
            return None
    try:
        return max(
            0,
            int(os.sysconf("SC_PAGE_SIZE")) * int(os.sysconf("SC_AVPHYS_PAGES")),
        )
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def habitat_parallelism_contract(
    patient_count: int,
    value: Optional[object] = None,
    fast_mode: bool = False,
    paired_timepoints: bool = False,
    timeout_value: Optional[object] = None,
) -> Dict[str, object]:
    configured = resolve_habitat_workers(value)
    if value is not None and str(value).strip() != "":
        source = "argument"
    elif str(os.environ.get(HABITAT_WORKERS_ENV, "") or "").strip():
        source = "environment.%s" % HABITAT_WORKERS_ENV
    else:
        source = "default"
    count = max(0, int(patient_count))
    cpu_limit = max(1, int(os.cpu_count() or 1))
    available_memory = _available_memory_bytes()
    if available_memory is None:
        memory_limit = MAX_HABITAT_WORKERS
    else:
        memory_limit = max(
            0,
            int(
                (int(available_memory) * PARALLEL_MEMORY_FRACTION)
                // HABITAT_MEMORY_PER_WORKER_BYTES
            ),
        )
    task_limit = max(1, count)
    memory_capacity_sufficient = bool(memory_limit >= 1)
    effective = (
        max(1, min(configured, task_limit, cpu_limit, memory_limit))
        if count > 0 and memory_capacity_sufficient
        else 0
    )
    reasons = []
    if fast_mode:
        effective = 1
        reasons.append("fast_mode")
        memory_capacity_sufficient = True
        memory_limit = max(1, memory_limit)
    elif not memory_capacity_sufficient:
        reasons.append("insufficient_available_memory")
    if paired_timepoints:
        effective = min(1, effective)
        reasons.append("paired_timepoints")
    if count <= 1:
        effective = min(1, effective)
        reasons.append("patient_count")
    if effective < configured and not reasons:
        if task_limit < configured:
            reasons.append("patient_count")
        if cpu_limit < configured:
            reasons.append("cpu_count")
        if memory_limit < configured:
            reasons.append("available_memory")
    elif effective < configured:
        if cpu_limit < configured and "cpu_count" not in reasons:
            reasons.append("cpu_count")
        if memory_limit < configured and "available_memory" not in reasons:
            reasons.append("available_memory")
    parallel_used = bool(count > 1 and effective > 1)
    return {
        "schema": "huangsir.radiomics.parallelism.v1",
        "configuredWorkerCount": int(configured),
        "effectiveWorkerCount": int(effective),
        "workerCount": int(effective),
        "source": source,
        "reason": ",".join(reasons) if reasons else "configured_limit",
        "parallelUsed": parallel_used,
        "backend": "sequential" if fast_mode else "process",
        "scope": "habitat_patient_multi_k_tasks",
        "nativeThreadsPerWorker": 1,
        "orderContract": "requested_k_then_manifest_order",
        "taskCount": int(count),
        "cpuWorkerLimit": int(cpu_limit),
        "memoryWorkerLimit": int(memory_limit),
        "memoryCapacitySufficient": memory_capacity_sufficient,
        "memoryPerWorkerBytes": int(HABITAT_MEMORY_PER_WORKER_BYTES),
        "availableMemoryBytes": int(available_memory) if available_memory is not None else None,
        "taskTimeoutSeconds": float(resolve_habitat_task_timeout(timeout_value)),
    }


def habitat_execution_workers(
    patient_count: int,
    value: Optional[object] = None,
    fast_mode: bool = False,
    paired_timepoints: bool = False,
) -> int:
    return int(
        habitat_parallelism_contract(
            patient_count,
            value=value,
            fast_mode=fast_mode,
            paired_timepoints=paired_timepoints,
        )["effectiveWorkerCount"]
    )


def _limit_native_worker_threads() -> None:
    """Avoid nested BLAS/ITK pools inside a patient worker."""

    for name in _NATIVE_THREAD_ENV_VARS:
        os.environ[name] = "1"


def safe_token(value: object, fallback: str = "habitat") -> str:
    text = str(value or "").strip()
    text = "".join(char if char.isalnum() or char in {"_", "-"} else "_" for char in text)
    text = "_".join(part for part in text.replace("-", "_").split("_") if part)
    return text or fallback


def habitat_storage_stem(patient_id: object, map_suffix: object) -> str:
    """Create a short private collision-resistant filename stem.

    Versioned Habitat paths are several directories deep.  Keeping the source
    identifier or a verbose suffix in the filename can exceed the legacy
    Windows path limit used by some SimpleITK/NIfTI builds.  The manifest keeps
    the patient-to-artifact relation, while the on-disk key is an irreversible
    96-bit digest that neither leaks the identifier nor depends on path length.
    """

    identity = json.dumps(
        [str(patient_id or ""), str(map_suffix or "")],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    normalized = unicodedata.normalize("NFKC", identity)
    digest = hashlib.sha256(normalized.encode("utf-8", errors="surrogatepass")).hexdigest()[:24]
    return "h_%s" % digest


def validate_habitat_output_keys(queue: pd.DataFrame, map_suffixes: Iterable[str]) -> None:
    seen: Dict[str, Tuple[str, str]] = {}
    suffixes = [str(value or "") for value in map_suffixes]
    for _, row in queue.iterrows():
        patient_id = str(row[ID_COLUMN])
        for suffix in suffixes:
            stem = habitat_storage_stem(patient_id, suffix)
            previous = seen.get(stem.casefold())
            owner = (patient_id, suffix)
            if previous is not None and previous != owner:
                raise PipelineInputError(
                    "Habitat 输出键重复，拒绝覆盖患者数据：%s/%s 与 %s/%s"
                    % (previous[0], previous[1], patient_id, suffix)
                )
            seen[stem.casefold()] = owner


def owned_habitat_path(root: Path, filename: str) -> Path:
    candidate = root / filename
    try:
        candidate.absolute().relative_to(root.absolute())
    except ValueError as exc:
        raise PipelineInputError("Habitat 输出路径逃逸：%s" % candidate) from exc
    return candidate


def _strict_habitat_count(value: object) -> int:
    if pd.api.types.is_bool(value):
        raise PipelineInputError("Habitat K 必须是 2-10 范围内的有限整数。")
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise PipelineInputError("Habitat K 必须是 2-10 范围内的有限整数。") from exc
    if not math.isfinite(numeric) or not numeric.is_integer():
        raise PipelineInputError("Habitat K 必须是 2-10 范围内的有限整数。")
    count = int(numeric)
    if count < 2 or count > 10:
        raise PipelineInputError("Habitat K 必须是 2-10 范围内的有限整数。")
    return count


def parse_habitat_counts(value: Optional[Iterable[int]] = None, fallback: Optional[int] = None) -> List[int]:
    if value:
        counts = [_strict_habitat_count(item) for item in value]
    elif fallback is not None:
        counts = [_strict_habitat_count(fallback)]
    else:
        counts = list(DEFAULT_HABITAT_K_RANGE)
    clean = sorted(set(counts))
    return clean or list(DEFAULT_HABITAT_K_RANGE)


def timepoint_filter(prefix: str) -> Callable[[object], bool]:
    normalized = str(prefix or "").strip().lower()

    def _matches(channel: object) -> bool:
        if isinstance(channel, dict):
            structured = str(channel.get("timepoint", "") or "").strip().lower()
            if structured:
                return bool(normalized) and structured == normalized
            text = str(channel.get("channel_id", "") or "").strip().lower()
        else:
            text = str(channel or "").strip().lower()
        # Bare T1/T2 are MRI-weighting names, not longitudinal timepoints.
        return bool(normalized) and (
            text.startswith(normalized + "_")
            or text.startswith(normalized + "-")
            or (normalized == "t0" and text == "t0")
        )

    return _matches


def read_json(path: Path, label: str) -> Dict[str, object]:
    if not path.exists():
        raise PipelineInputError(f"{label} 不存在：{path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PipelineInputError(f"{label} 格式错误：{path}") from exc


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_queue_manifest(manifest_path: object) -> Dict[str, object]:
    return read_json(Path(str(manifest_path)), "队列清单")


def output_dir_from_manifest(manifest: Dict[str, object]) -> Path:
    outputs = manifest.get("outputs", {})
    output_dir = outputs.get("outputDir") if isinstance(outputs, dict) else ""
    if not output_dir:
        raise PipelineInputError("队列清单缺少 outputs.outputDir。")
    return Path(str(output_dir))


def normalize_id_series(series: pd.Series) -> pd.Series:
    return series.map(lambda value: str(value).strip()[:-2] if str(value).strip().endswith(".0") else str(value).strip())


def require_unique_patient_ids(table: pd.DataFrame, label: str) -> None:
    duplicate_mask = table[ID_COLUMN].duplicated(keep=False)
    if duplicate_mask.any():
        duplicate_patients = int(table.loc[duplicate_mask, ID_COLUMN].nunique())
        raise PipelineInputError(
            f"{label}存在重复 ID（{duplicate_patients} 个患者）；患者级特征表必须每个 ID 仅一行。"
        )


def _classification_target_from_manifest(manifest: Dict[str, object]) -> str:
    if str(manifest.get("taskId", "") or "").strip().casefold() != "classification":
        return ""
    schema = manifest.get("clinicalSchema", {})
    if not isinstance(schema, dict):
        return ""
    return str(schema.get("classificationTarget", "") or "").strip()


def matched_queue(manifest: Dict[str, object]) -> pd.DataFrame:
    outputs = manifest.get("outputs", {})
    matched_path = Path(str(outputs.get("preprocessedQueue") or outputs.get("matchedCohort", ""))) if isinstance(outputs, dict) else Path("")
    if not matched_path.exists():
        raise PipelineInputError(f"没有找到匹配队列表：{matched_path}")
    table = pd.read_csv(matched_path, encoding="utf-8-sig")
    if "status" in table.columns:
        table = table[table["status"].isin(["matched", "preprocessed", "copied"])].copy()
    if ID_COLUMN not in table.columns:
        raise PipelineInputError("匹配队列表缺少 ID 列。")
    table[ID_COLUMN] = normalize_id_series(table[ID_COLUMN])
    require_unique_patient_ids(table, "Habitat 匹配队列表")
    if table.empty:
        raise PipelineInputError("匹配队列为空，无法生成生境特征。")
    classification_target = _classification_target_from_manifest(manifest)
    if classification_target:
        target_matches = [
            str(column)
            for column in table.columns
            if str(column).strip().casefold() == classification_target.casefold()
        ]
        if len(target_matches) > 1:
            raise PipelineInputError(
                "Habitat 队列中的分类结局列大小写归一后不唯一：%s" % classification_target
            )
        if target_matches:
            if target_matches[0] != classification_target:
                table = table.rename(columns={target_matches[0]: classification_target})
        else:
            outputs = manifest.get("outputs", {})
            clinical_value = outputs.get("matchedClinical", "") if isinstance(outputs, dict) else ""
            clinical_path = Path(str(clinical_value or ""))
            if not clinical_path.exists():
                raise PipelineInputError(
                    "分类 Habitat 需要 matchedClinical 才能建立 development/test split：%s"
                    % clinical_path
                )
            clinical = read_table(clinical_path)
            clinical.columns = [str(column).strip() for column in clinical.columns]
            if ID_COLUMN not in clinical.columns:
                raise PipelineInputError("matchedClinical 缺少 ID 列，无法建立 Habitat split。")
            clinical_target_matches = [
                str(column)
                for column in clinical.columns
                if str(column).strip().casefold() == classification_target.casefold()
            ]
            if len(clinical_target_matches) != 1:
                raise PipelineInputError(
                    "matchedClinical 未唯一包含分类结局列：%s" % classification_target
                )
            source_target = clinical_target_matches[0]
            queue_folded = {str(column).strip().casefold() for column in table.columns}
            clinical_split_columns = [
                str(column)
                for column in clinical.columns
                if str(column).strip().casefold()
                in {"split", "dataset_split", "cohort_role", "cohortrole", "analysis_split"}
                and str(column).strip().casefold() not in queue_folded
            ]
            clinical = clinical[
                list(dict.fromkeys([ID_COLUMN, source_target] + clinical_split_columns))
            ].copy()
            clinical[ID_COLUMN] = normalize_id_series(clinical[ID_COLUMN])
            require_unique_patient_ids(clinical, "Habitat matchedClinical")
            if source_target != classification_target:
                clinical = clinical.rename(columns={source_target: classification_target})
            table = table.merge(clinical, on=ID_COLUMN, how="left", validate="one_to_one")
        split_names = {"split", "dataset_split", "cohort_role", "cohortrole", "analysis_split"}
        recognized_roles = {
            "train", "training", "development", "develop", "derivation", "internal_train",
            "test", "testing", "validation", "heldout", "held-out", "holdout", "external",
            "external_test",
        }
        usable_split_column = any(
            table[column].astype(str).str.strip().str.casefold().isin(recognized_roles).any()
            for column in table.columns
            if str(column).strip().casefold() in split_names
        )
        if not usable_split_column:
            outputs = manifest.get("outputs", {})
            clinical_value = outputs.get("matchedClinical", "") if isinstance(outputs, dict) else ""
            clinical_path = Path(str(clinical_value or ""))
            if clinical_path.exists():
                clinical = read_table(clinical_path)
                clinical.columns = [str(column).strip() for column in clinical.columns]
                split_columns = [
                    str(column)
                    for column in clinical.columns
                    if str(column).strip().casefold() in split_names
                ]
                if split_columns:
                    if ID_COLUMN not in clinical.columns:
                        raise PipelineInputError("matchedClinical 缺少 ID 列，无法复用显式 split。")
                    clinical = clinical[[ID_COLUMN] + split_columns].copy()
                    clinical[ID_COLUMN] = normalize_id_series(clinical[ID_COLUMN])
                    require_unique_patient_ids(clinical, "Habitat matchedClinical split")
                    existing_split_columns = [
                        column
                        for column in table.columns
                        if str(column).strip().casefold() in split_names
                    ]
                    if existing_split_columns:
                        table = table.drop(columns=existing_split_columns)
                    table = table.merge(clinical, on=ID_COLUMN, how="left", validate="one_to_one")
        table.attrs["habitatClassificationTarget"] = classification_target
    return table


def read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    if suffix == ".xlsx":
        return pd.read_excel(path, engine="openpyxl")
    if suffix == ".xls":
        return pd.read_excel(path, engine="xlrd")
    raise PipelineInputError(f"生境预计算特征只支持 .csv / .xlsx / .xls：{path}")


def _evidence_column(table: pd.DataFrame, aliases: Iterable[str], label: str) -> str:
    lower_map = {str(column).strip().lower(): str(column) for column in table.columns}
    for alias in aliases:
        candidate = lower_map.get(str(alias).strip().lower())
        if candidate:
            return candidate
    raise PipelineInputError("%s 缺少字段：%s" % (label, "/".join(str(item) for item in aliases)))


def _evidence_text(value: object) -> str:
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value or "").strip()


def _evidence_truthy(value: object) -> bool:
    return _evidence_text(value).lower() in {"1", "true", "yes", "passed", "completed", "performed"}


def validate_dual_timepoint_evidence(
    queue: pd.DataFrame,
    habitat_count: int,
    registration_evidence: Optional[object],
    label_correspondence_evidence: Optional[object],
) -> Dict[str, object]:
    """Validate declared registration and bijective label-mapping files.

    This validates the evidence tables only.  The current engine does not yet
    apply the transforms to T1 images, so a successful declaration check cannot
    unlock formal longitudinal Delta output.
    """

    if not registration_evidence or not label_correspondence_evidence:
        raise PipelineInputError(
            "双时点 Habitat 声明检查需要纵向注册证据和跨时点 label correspondence 证据。"
            "当前未提供完整文件；且现有引擎尚未应用配准变换，证据检查本身不能解锁正式 Delta。"
            "如仅作方法探索，请显式启用 exploratory。"
        )
    registration_path = Path(str(registration_evidence))
    correspondence_path = Path(str(label_correspondence_evidence))
    if not registration_path.is_file():
        raise PipelineInputError("双时点 Habitat 注册证据文件不存在：%s" % registration_path)
    if not correspondence_path.is_file():
        raise PipelineInputError("双时点 Habitat label correspondence 文件不存在：%s" % correspondence_path)

    registration = read_table(registration_path)
    registration.columns = [str(column).strip() for column in registration.columns]
    registration_id = _evidence_column(registration, [ID_COLUMN, "id", "patient_id"], "注册证据")
    performed_column = _evidence_column(
        registration,
        ["registrationPerformed", "registration_performed", "performed"],
        "注册证据",
    )
    status_column = _evidence_column(
        registration,
        ["registrationStatus", "registration_status", "status"],
        "注册证据",
    )
    transform_column = _evidence_column(
        registration,
        ["transformPath", "transform_path", "registeredTransform"],
        "注册证据",
    )
    registration[registration_id] = normalize_id_series(registration[registration_id])
    registration_statuses = {"passed", "completed", "registered", "success"}
    registered_ids = set()
    for _, row in registration.iterrows():
        patient_id = str(row[registration_id])
        status = _evidence_text(row[status_column]).lower()
        transform_value = _evidence_text(row[transform_column])
        transform_path = Path(transform_value)
        if transform_value and not transform_path.is_absolute():
            transform_path = registration_path.parent / transform_path
        if (
            _evidence_truthy(row[performed_column])
            and status in registration_statuses
            and transform_value
            and transform_path.is_file()
        ):
            registered_ids.add(patient_id)

    correspondence = read_table(correspondence_path)
    correspondence.columns = [str(column).strip() for column in correspondence.columns]
    correspondence_id = _evidence_column(correspondence, [ID_COLUMN, "id", "patient_id"], "label correspondence")
    baseline_label_column = _evidence_column(
        correspondence,
        ["baselineLabel", "baseline_label", "t0Label", "sourceLabel"],
        "label correspondence",
    )
    followup_label_column = _evidence_column(
        correspondence,
        ["followupLabel", "followup_label", "t1Label", "targetLabel"],
        "label correspondence",
    )
    correspondence_status_column = _evidence_column(
        correspondence,
        ["correspondenceStatus", "correspondence_status", "status"],
        "label correspondence",
    )
    correspondence[correspondence_id] = normalize_id_series(correspondence[correspondence_id])
    correspondence_statuses = {"passed", "completed", "matched", "accepted"}
    expected_labels = set(range(1, int(habitat_count) + 1))
    mappings: Dict[str, Dict[int, int]] = {}
    for patient_id, group in correspondence.groupby(correspondence_id, sort=False):
        mapping: Dict[int, int] = {}
        for _, row in group.iterrows():
            if _evidence_text(row[correspondence_status_column]).lower() not in correspondence_statuses:
                continue
            try:
                baseline_label = int(row[baseline_label_column])
                followup_label = int(row[followup_label_column])
            except (TypeError, ValueError):
                continue
            if baseline_label in mapping and mapping[baseline_label] != followup_label:
                raise PipelineInputError(
                    "label correspondence 同一基线标签存在冲突：%s / H%d" % (patient_id, baseline_label)
                )
            mapping[baseline_label] = followup_label
        if set(mapping) == expected_labels and set(mapping.values()) == expected_labels:
            mappings[str(patient_id)] = mapping

    wanted_ids = set(normalize_id_series(queue[ID_COLUMN]).astype(str))
    missing_registration = sorted(wanted_ids - registered_ids)
    missing_correspondence = sorted(wanted_ids - set(mappings))
    if missing_registration or missing_correspondence:
        details = []
        if missing_registration:
            details.append("缺注册=%s" % ",".join(missing_registration[:8]))
        if missing_correspondence:
            details.append("缺完整双射 label mapping=%s" % ",".join(missing_correspondence[:8]))
        raise PipelineInputError("双时点 Habitat 证据未覆盖完整队列：" + "；".join(details))
    return {
        "researchStatus": "evidence_declared_but_transform_not_applied",
        "formalDeltaEligible": False,
        "readinessGate": "registration_transform_application_not_implemented",
        "registrationEvidencePath": str(registration_path),
        "labelCorrespondenceEvidencePath": str(correspondence_path),
        "correspondenceByPatient": mappings,
    }


def find_precomputed_habitat_table(source_path: Optional[object]) -> Optional[Path]:
    if not source_path:
        return None
    path = Path(str(source_path))
    preferred = [
        "habitat_features.csv",
        "habitat_features.xlsx",
        "features.csv",
        "features.xlsx",
    ]
    try:
        return find_preferred_file_no_reparse(
            path,
            preferred,
            ("*habitat*feature*.csv", "*habitat*feature*.xlsx", "*.csv", "*.xlsx"),
            direct_suffixes={".csv", ".xlsx", ".xls"},
            missing_ok=True,
        )
    except UnsafePathError as exc:
        raise PipelineInputError("生境预计算路径不安全：%s" % exc) from exc


def habitat_precomputed_extraction_configuration(
    habitat_mode: str,
    habitat_count: int,
    habitat_counts: Optional[Iterable[int]],
    baseline_prefix: str,
    followup_prefix: str,
) -> Dict[str, object]:
    resolved_counts = (
        parse_habitat_counts([habitat_count], None)
        if habitat_mode == HABITAT_MODE_DUAL
        else parse_habitat_counts(habitat_counts, None)
    )
    configuration: Dict[str, object] = {
        "mode": habitat_mode,
        "habitatCounts": resolved_counts,
        "descriptor": "local_radiomics_intensity_gradient_texture",
        "clustering": "deterministic_kmeans",
        "labelSmoothing": "physical_space_median_filter",
    }
    if habitat_mode == HABITAT_MODE_DUAL:
        configuration["baselinePrefix"] = str(baseline_prefix)
        configuration["followupPrefix"] = str(followup_prefix)
    return configuration


def habitat_precomputed_normalization_configuration() -> Dict[str, object]:
    return {
        "intensityScaling": "per_channel_own_roi_zscore",
        "scope": "per_channel_roi",
    }


def validate_precomputed_habitat_map_index(
    map_index_path: Path,
    queue: pd.DataFrame,
    expected_counts: Iterable[int],
    habitat_mode: str,
    baseline_prefix: str = "T0",
    followup_prefix: str = "T1",
) -> None:
    index = read_table(map_index_path)
    index.columns = [str(column).strip() for column in index.columns]
    resolve_habitat_map_index_dependencies(
        map_index_path,
        verify_content=True,
        label="Habitat map index",
    )
    id_column = _evidence_column(index, [ID_COLUMN, "id", "patient_id"], "Habitat map index")
    count_column = _evidence_column(
        index,
        ["habitatCount", "habitat_count", "habitatK", "habitat_k", "K", "k"],
        "Habitat map index",
    )
    index[id_column] = normalize_id_series(index[id_column])
    numeric_counts = pd.to_numeric(index[count_column], errors="coerce")
    boolean_counts = index[count_column].map(pd.api.types.is_bool)
    finite_counts = numeric_counts.map(
        lambda value: False if pd.isna(value) else math.isfinite(float(value))
    )
    integer_counts = numeric_counts.map(
        lambda value: False if pd.isna(value) else float(value).is_integer()
    )
    invalid_counts = (
        boolean_counts
        | numeric_counts.isna()
        | ~finite_counts
        | ~integer_counts
        | (numeric_counts <= 0)
    )
    if bool(invalid_counts.any()):
        raise PipelineInputError(
            "Habitat map index 的 K/habitatCount 必须全部为大于 0 的有限整数。"
        )
    index["__validated_k"] = numeric_counts.map(lambda value: int(float(value)))
    wanted_ids = set(normalize_id_series(queue[ID_COLUMN]).astype(str))
    if habitat_mode == HABITAT_MODE_DUAL:
        timepoint_column = _evidence_column(
            index,
            ["timepoint", "time_point", "visit", "phase"],
            "Habitat map index",
        )
        index["__validated_timepoint"] = (
            index[timepoint_column].astype(str).str.strip().str.casefold()
        )
        expected_timepoints = {
            str(baseline_prefix or "").strip().casefold(),
            str(followup_prefix or "").strip().casefold(),
        }
        if "" in expected_timepoints or len(expected_timepoints) != 2:
            raise PipelineInputError("双时点 Habitat 的 baseline/followup 标识必须非空且互不相同。")
        expected_keys = {
            (patient_id, int(count), timepoint)
            for patient_id in wanted_ids
            for count in expected_counts
            for timepoint in expected_timepoints
        }
        observed_keys = {
            (
                str(row[id_column]),
                int(row["__validated_k"]),
                str(row["__validated_timepoint"]),
            )
            for _, row in index.iterrows()
        }
        missing_keys = sorted(expected_keys - observed_keys)
        if missing_keys:
            preview = "、".join(
                "%s/K%d/%s" % item for item in missing_keys[:8]
            )
            raise PipelineInputError(
                "双时点 Habitat map index 未覆盖当前队列、K 与 timepoint：%s" % preview
            )
        if index.duplicated(
            [id_column, "__validated_k", "__validated_timepoint"]
        ).any():
            raise PipelineInputError(
                "双时点 Habitat map index 存在重复 ID/K/timepoint，无法唯一绑定患者地图。"
            )
    else:
        expected_pairs = {
            (patient_id, int(count))
            for patient_id in wanted_ids
            for count in expected_counts
        }
        observed_pairs = {
            (str(row[id_column]), int(row["__validated_k"]))
            for _, row in index.iterrows()
        }
        missing_pairs = sorted(expected_pairs - observed_pairs)
        if missing_pairs:
            preview = "、".join("%s/K%d" % item for item in missing_pairs[:8])
            raise PipelineInputError("Habitat map index 未覆盖当前队列与 K 配置：%s" % preview)
        if index.duplicated([id_column, "__validated_k"]).any():
            raise PipelineInputError("单时点 Habitat map index 存在重复 ID/K，无法唯一绑定患者地图。")


def load_precomputed_features(
    path: Path,
    queue: pd.DataFrame,
    habitat_mode: str = HABITAT_MODE_SINGLE,
    habitat_count: int = DEFAULT_HABITAT_COUNT,
    habitat_counts: Optional[Iterable[int]] = None,
    baseline_prefix: str = "T0",
    followup_prefix: str = "T1",
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    table, table_snapshot = load_precomputed_feature_table(
        path,
        label="预计算生境特征",
    )
    table.columns = [str(column).strip() for column in table.columns]
    if ID_COLUMN not in table.columns:
        lower_map = {column.lower(): column for column in table.columns}
        if "id" in lower_map:
            table = table.rename(columns={lower_map["id"]: ID_COLUMN})
        else:
            raise PipelineInputError(f"预计算生境特征缺少 ID 列：{path}")
    table[ID_COLUMN] = normalize_id_series(table[ID_COLUMN])
    require_unique_patient_ids(table, "预计算生境特征表")
    wanted = queue[[ID_COLUMN]].copy()
    require_unique_patient_ids(wanted, "Habitat 匹配队列表")
    extraction_configuration = habitat_precomputed_extraction_configuration(
        habitat_mode,
        habitat_count,
        habitat_counts,
        baseline_prefix,
        followup_prefix,
    )
    provenance = validate_precomputed_feature_provenance(
        path,
        table,
        table_snapshot,
        label="预计算生境特征",
        expected_route="habitat",
        expected_kind="habitat_features",
        expected_extraction_configuration=extraction_configuration,
        expected_normalization=habitat_precomputed_normalization_configuration(),
        required_artifact_field="mapIndex",
        required_asset_field="algorithmAsset",
    )
    validate_precomputed_habitat_map_index(
        Path(str(provenance["mapIndexPath"])),
        wanted,
        extraction_configuration["habitatCounts"],
        habitat_mode,
        baseline_prefix=baseline_prefix,
        followup_prefix=followup_prefix,
    )
    verify_precomputed_table_snapshot(table_snapshot, label="预计算生境特征")
    merged = wanted.merge(table, on=ID_COLUMN, how="left", validate="one_to_one")
    missing = int(merged.drop(columns=[ID_COLUMN]).isna().all(axis=1).sum()) if len(merged.columns) > 1 else len(merged)
    if len(merged.columns) <= 1:
        raise PipelineInputError(f"预计算生境特征没有可用特征列：{path}")
    meta = {
        "mode": "precomputed",
        "source": str(path),
        "missingRows": missing,
        "habitatCount": int(habitat_count),
        "habitatCounts": extraction_configuration["habitatCounts"],
        "note": (
            "已验证外部 Habitat 特征不可变表快照、模式/K 参数、地图索引、"
            "每张 NIfTI 地图 SHA-256/size 及实际算法资产；该完整性证据仅支持探索性运行，"
            "不授予正式验证资格。"
        ),
        **provenance,
    }
    return merged, meta


def channel_entries_from_row(row: pd.Series) -> List[Dict[str, object]]:
    """Resolve the normalized channel plan, with legacy mappings as a fallback."""

    try:
        planned = parse_channel_plan(row)
    except ImagingProfileError as exc:
        raise PipelineInputError(
            f"Habitat 队列中的 channel_plan 已损坏：{row.get(ID_COLUMN, '')} / {exc}"
        ) from exc
    entries = []
    for item in planned:
        if not isinstance(item, dict):
            raise PipelineInputError(f"通道计划包含无效条目：{row.get(ID_COLUMN, '')}")
        image_path = str(item.get("image_path", "") or "").strip()
        mask_path = str(item.get("mask_path", "") or "").strip()
        channel_id = str(item.get("channel_id", "") or "image").strip() or "image"
        if not image_path or not mask_path:
            raise PipelineInputError(f"通道计划缺少 image/mask 路径：{row.get(ID_COLUMN, '')}/{channel_id}")
        entries.append({**item, "channel_id": channel_id, "image_path": image_path, "mask_path": mask_path})
    if planned:
        return entries

    image_channels = parse_channel_mapping(row, "image_channels", "image_path", "image")
    mask_channels = parse_channel_mapping(row, "mask_channels", "mask_path", "image")
    original_image_channels = parse_channel_mapping(
        row,
        "original_image_channels",
        "original_image_path",
        "image",
    )
    broadcast_mask = next(iter(mask_channels.values())) if len(mask_channels) == 1 else ""
    return [
        {
            "channel_id": sequence,
            "image_path": image_channels[sequence],
            "mask_path": mask_channels.get(sequence) or mask_channels.get("default") or broadcast_mask,
            "source_image_path": original_image_channels.get(sequence, image_channels[sequence]),
            "spatial_dimension": 0,
            "roi_labels": [],
            "mask_binding": "legacy_sequence_pair",
        }
        for sequence in ordered_sequences(image_channels, mask_channels)
        if mask_channels.get(sequence) or mask_channels.get("default") or broadcast_mask
    ]


_HEADER_PHYSICAL_EXTENSIONS = (
    ".nii.gz",
    ".nii",
    ".nrrd",
    ".nhdr",
    ".mha",
    ".mhd",
    ".mnc",
    ".dcm",
)
_RASTER_PIXEL_EXTENSIONS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".gif",
    ".tif",
    ".tiff",
)


def _declared_boolean(value: object) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    normalized = str(value or "").strip().casefold()
    if normalized in {"1", "true", "yes", "y"}:
        return True
    if normalized in {"0", "false", "no", "n"}:
        return False
    return None


def _source_spacing_evidence(entry: Dict[str, object]) -> Dict[str, object]:
    source_value = str(entry.get("source_image_path") or entry.get("image_path") or "").strip()
    source_path = Path(source_value)
    lower_name = source_path.name.casefold()
    try:
        sidecar, _sidecar_path = read_nifti_sidecar(source_path)
    except (OSError, ImagingProfileError):
        sidecar = {}
    if isinstance(sidecar, dict) and sidecar:
        known_keys = ("PixelSpacingKnown", "pixelSpacingKnown", "SpacingKnown", "spacingKnown")
        declared_known = next(
            (_declared_boolean(sidecar.get(key)) for key in known_keys if key in sidecar),
            None,
        )
        unit = str(sidecar.get("SpatialUnit", sidecar.get("spatialUnit", "")) or "").strip().casefold()
        if declared_known is False or unit in {"pixel", "pixels", "voxel", "voxels", "unknown", "none"}:
            return {
                "known": False,
                "sourceFormat": "sidecar_declared_pixel_space",
                "provenance": "sidecar_spacing_unavailable",
            }
        if declared_known is True or unit in {"mm", "millimeter", "millimeters", "millimetre", "millimetres"}:
            return {
                "known": True,
                "sourceFormat": "sidecar_declared_physical_space",
                "provenance": "sidecar_spacing_declared",
            }
    if any(lower_name.endswith(extension) for extension in _RASTER_PIXEL_EXTENSIONS):
        return {
            "known": False,
            "sourceFormat": "raster_image",
            "provenance": "source_raster_has_no_verified_physical_spacing",
        }
    if any(lower_name.endswith(extension) for extension in _HEADER_PHYSICAL_EXTENSIONS):
        return {
            "known": True,
            "sourceFormat": "medical_image_header",
            "provenance": "physical_spacing_from_image_header",
        }
    evidence = " ".join(str(value) for value in entry.get("evidence", []) or []).casefold()
    if "dicom" in evidence:
        return {
            "known": True,
            "sourceFormat": "dicom",
            "provenance": "physical_spacing_from_dicom_header",
        }
    return {
        "known": False,
        "sourceFormat": "unknown",
        "provenance": "physical_spacing_not_verified",
    }


def _physical_spacing_contract(entries: List[Dict[str, object]]) -> Dict[str, object]:
    evidence = [_source_spacing_evidence(entry) for entry in entries]
    known = bool(evidence) and all(bool(item["known"]) for item in evidence)
    return {
        "known": known,
        "unit": "mm" if known else "pixel",
        "provenance": sorted(set(str(item["provenance"]) for item in evidence)),
        "sourceFormats": sorted(set(str(item["sourceFormat"]) for item in evidence)),
    }


def import_imaging_stack():
    try:
        import numpy as np
        import SimpleITK as sitk
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"真实生境分区需要 SimpleITK 和 NumPy。原始错误：{exc}") from exc
    return np, sitk


def same_geometry(image, reference, tolerance: float = 1e-6) -> bool:
    if image.GetDimension() != reference.GetDimension() or image.GetSize() != reference.GetSize():
        return False
    for name in ("GetSpacing", "GetOrigin", "GetDirection"):
        left = tuple(float(value) for value in getattr(image, name)())
        right = tuple(float(value) for value in getattr(reference, name)())
        if len(left) != len(right) or any(abs(a - b) > tolerance for a, b in zip(left, right)):
            return False
    return True


def resample_to_reference(sitk, moving, reference, interpolator):
    return sitk.Resample(moving, reference, sitk.Transform(), interpolator, 0, moving.GetPixelID())


def selected_roi_mask(np, sitk, mask, entry: Dict[str, object]):
    raw = sitk.GetArrayFromImage(mask)
    requested = entry.get("roi_labels", [])
    labels = []
    if isinstance(requested, (list, tuple)):
        for value in requested:
            try:
                labels.append(int(value))
            except (TypeError, ValueError):
                continue
    if labels:
        return np.isin(raw, labels), labels
    observed = [int(value) for value in np.unique(raw) if float(value) > 0]
    return raw > 0, observed


def minimum_shared_roi_elements(spatial_dimension: int, habitat_count: int) -> int:
    """Require a minimal shared spatial support and enough samples for clustering."""

    return max(int(habitat_count), 2 ** int(spatial_dimension), 1)


def build_shared_roi(
    np,
    patient_id: str,
    sequences: List[str],
    masks: List[object],
    habitat_count: int,
    spatial_dimension: Optional[int] = None,
):
    """Build the voxelwise habitat domain from aligned per-channel masks."""

    if not masks:
        raise PipelineInputError(f"生境分区没有可用 ROI：{patient_id}")

    channel_counts = []
    for sequence, mask_array in zip(sequences, masks):
        count = int(mask_array.sum())
        channel_counts.append({"channel": sequence, "roiElements": count})
        if count <= 0:
            raise PipelineInputError(f"生境分区通道 Mask 为空：{patient_id}/{sequence}")

    shared_mask = masks[0].astype(bool, copy=True)
    for mask_array in masks[1:]:
        shared_mask = np.logical_and(shared_mask, mask_array)
    shared_count = int(shared_mask.sum())
    effective_dimension = int(spatial_dimension or shared_mask.ndim)
    minimum_count = minimum_shared_roi_elements(effective_dimension, habitat_count)

    channel_overlap = []
    for item in channel_counts:
        count = int(item["roiElements"])
        channel_overlap.append(
            {
                "channel": item["channel"],
                "roiElements": count,
                "sharedElements": shared_count,
                "sharedFractionOfChannel": float(shared_count / max(1, count)),
            }
        )

    pairwise_overlap = []
    for left_index in range(len(masks)):
        for right_index in range(left_index + 1, len(masks)):
            left_mask = masks[left_index]
            right_mask = masks[right_index]
            intersection = int(np.logical_and(left_mask, right_mask).sum())
            union = int(np.logical_or(left_mask, right_mask).sum())
            left_count = int(left_mask.sum())
            right_count = int(right_mask.sum())
            pairwise_overlap.append(
                {
                    "left": sequences[left_index],
                    "right": sequences[right_index],
                    "intersectionElements": intersection,
                    "unionElements": union,
                    "dice": float((2.0 * intersection) / max(1, left_count + right_count)),
                    "jaccard": float(intersection / max(1, union)),
                }
            )

    minimum_pairwise_dice = min(
        (float(item["dice"]) for item in pairwise_overlap),
        default=1.0,
    )
    if len(masks) > 1 and minimum_pairwise_dice < 0.5:
        raise PipelineInputError(
            f"生境分区多通道 ROI 重合不足：{patient_id}，minimum Dice={minimum_pairwise_dice:.3f} < 0.500。"
            "输入仅完成物理坐标网格重采样，未执行影像配准；请先完成并复核跨模态配准。"
        )

    if shared_count < minimum_count:
        counts_text = ", ".join(f"{item['channel']}={item['roiElements']}" for item in channel_counts)
        raise PipelineInputError(
            f"生境分区多通道 ROI 交集过小：{patient_id}，"
            f"shared={shared_count} < {minimum_count}（各通道 {counts_text}）。"
            "输入仅完成物理坐标网格对齐，未执行影像配准；请先确认各通道 ROI 对应关系。"
        )

    return shared_mask, {
        "roiStrategy": "single_channel_whole_roi" if len(masks) == 1 else "aligned_mask_intersection",
        "fusionRoiElements": shared_count,
        "minimumFusionRoiElements": minimum_count,
        "channelRoiElements": channel_counts,
        "channelOverlapWithFusion": channel_overlap,
        "pairwiseRoiOverlap": pairwise_overlap,
        "minimumPairwiseDice": minimum_pairwise_dice,
        "allChannelMasksIdentical": all(bool(np.array_equal(masks[0], item)) for item in masks[1:]),
    }


def fit_habitat_labels(np, feature_matrix, habitat_count: int):
    if feature_matrix.shape[0] < habitat_count:
        raise PipelineInputError(f"ROI 体素数少于 habitat 数量：{feature_matrix.shape[0]} < {habitat_count}")
    fit_matrix = feature_matrix
    if fit_matrix.shape[0] > 12000:
        rng = np.random.RandomState(13)
        fit_matrix = fit_matrix[rng.choice(fit_matrix.shape[0], size=12000, replace=False)]

    score = fit_matrix.mean(axis=1)
    initial_centers = []
    for percentile in np.linspace(5, 95, habitat_count):
        target = np.percentile(score, percentile)
        index = int(np.argmin(np.abs(score - target)))
        initial_centers.append(fit_matrix[index])
    centers = np.vstack(initial_centers).astype("float32")

    for _ in range(24):
        distances = ((fit_matrix[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        sampled_labels = distances.argmin(axis=1)
        next_centers = centers.copy()
        for cluster_index in range(habitat_count):
            cluster_values = fit_matrix[sampled_labels == cluster_index]
            if cluster_values.size:
                next_centers[cluster_index] = cluster_values.mean(axis=0)
        if float(np.max(np.abs(next_centers - centers))) < 1e-4:
            centers = next_centers
            break
        centers = next_centers

    labels = ((feature_matrix[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)

    center_order = sorted(range(habitat_count), key=lambda index: float(np.mean(centers[index])))
    remap = {old_label: new_label + 1 for new_label, old_label in enumerate(center_order)}
    stable_labels = np.array([remap[int(label)] for label in labels], dtype="uint8")
    return stable_labels, centers


def validate_habitat_partition(np, labels, habitat_count: int, stage: str) -> Dict[int, int]:
    positive = np.asarray(labels)[np.asarray(labels) > 0]
    expected = set(range(1, int(habitat_count) + 1))
    observed = {int(item) for item in np.unique(positive)}
    counts = {label: int(np.count_nonzero(positive == label)) for label in sorted(observed)}
    minimum_support = max(2, int(math.ceil(max(1, int(positive.size)) * 0.001)))
    missing = sorted(expected - observed)
    undersupported = {
        label: int(counts.get(label, 0))
        for label in sorted(expected)
        if int(counts.get(label, 0)) < minimum_support
    }
    if missing or undersupported:
        raise PipelineInputError(
            "Habitat 无法形成请求的 K=%d 个有效亚区（%s）：缺失=%s，小簇=%s，最小支持=%d。"
            "常量/低异质 ROI 或过强平滑不能用零值伪装为真实亚区；请选择更小 K 或复核输入。"
            % (habitat_count, stage, missing or "无", undersupported or "无", minimum_support)
        )
    return counts


def entropy_from_values(np, values) -> float:
    if values.size == 0:
        return 0.0
    hist, _ = np.histogram(values.astype("float64"), bins=32)
    total = float(hist.sum())
    if total <= 0:
        return 0.0
    p = hist.astype("float64") / total
    p = p[p > 0]
    return float(-(p * np.log2(p)).sum())


def boundary_contact_ratio(np, labels_array, habitat_label: int) -> float:
    mask = labels_array == habitat_label
    if int(mask.sum()) == 0:
        return 0.0
    same_all = mask.copy()
    for axis in range(mask.ndim):
        forward = np.zeros_like(mask, dtype=bool)
        backward = np.zeros_like(mask, dtype=bool)
        src_forward = [slice(None)] * mask.ndim
        dst_forward = [slice(None)] * mask.ndim
        src_backward = [slice(None)] * mask.ndim
        dst_backward = [slice(None)] * mask.ndim
        src_forward[axis] = slice(1, None)
        dst_forward[axis] = slice(0, -1)
        src_backward[axis] = slice(0, -1)
        dst_backward[axis] = slice(1, None)
        forward[tuple(dst_forward)] = mask[tuple(src_forward)]
        backward[tuple(dst_backward)] = mask[tuple(src_backward)]
        same_all &= forward & backward
    boundary = mask & ~same_all
    return float(boundary.sum() / max(1, mask.sum()))


def _physical_filter_parameters(
    numpy_spacing: Tuple[float, ...],
    sigma_mm: float = 1.0,
    smoothing_radius_mm: float = 1.0,
) -> Tuple[Tuple[float, ...], Tuple[int, ...]]:
    spacing = tuple(float(value) for value in numpy_spacing)
    if not spacing or any((not math.isfinite(value) or value <= 0) for value in spacing):
        raise PipelineInputError(f"Habitat 过滤器收到非法物理 spacing：{spacing}")
    sigma_pixels = tuple(float(sigma_mm) / value for value in spacing)
    kernel_pixels = tuple(
        max(1, 2 * int(math.floor(float(smoothing_radius_mm) / value)) + 1)
        for value in spacing
    )
    return sigma_pixels, kernel_pixels


def smooth_habitat_labels(np, labels_array, mask_array, numpy_spacing: Tuple[float, ...]):
    try:
        from scipy.ndimage import median_filter
    except Exception:
        return labels_array
    _, kernel_pixels = _physical_filter_parameters(numpy_spacing)
    smoothed = median_filter(labels_array, size=kernel_pixels)
    result = labels_array.copy()
    replacement = smoothed[mask_array]
    keep_original = replacement <= 0
    original_values = result[mask_array]
    replacement[keep_original] = original_values[keep_original]
    result[mask_array] = replacement
    result[~mask_array] = 0
    return result.astype("uint8")


def save_habitat_preview(np, image_array, mask_array, labels_array, output_path: Path, title: str) -> Optional[str]:
    if mask_array.ndim == 2:
        base = image_array.astype("float32")
        overlay = labels_array
    elif mask_array.ndim == 3:
        z_counts = mask_array.reshape(mask_array.shape[0], -1).sum(axis=1)
        z_index = int(np.argmax(z_counts))
        base = image_array[z_index].astype("float32")
        overlay = labels_array[z_index]
    else:
        return None
    low, high = np.percentile(base, [1, 99])
    if high <= low:
        high = low + 1.0
    base = np.clip((base - low) / (high - low), 0, 1)
    colors = {
        1: np.array([79, 116, 134], dtype="float32"),
        2: np.array([195, 164, 83], dtype="float32"),
        3: np.array([184, 111, 120], dtype="float32"),
        4: np.array([127, 160, 131], dtype="float32"),
        5: np.array([143, 111, 85], dtype="float32"),
        6: np.array([109, 99, 116], dtype="float32"),
        7: np.array([77, 142, 126], dtype="float32"),
    }
    try:
        from PIL import Image, ImageDraw

        gray = (base * 255).astype("uint8")
        rgb = np.stack([gray, gray, gray], axis=2).astype("float32")
        for label, color in colors.items():
            label_mask = overlay == label
            if label_mask.any():
                rgb[label_mask] = rgb[label_mask] * 0.38 + color * 0.62
        rgb = np.clip(rgb, 0, 255).astype("uint8")
        image = Image.fromarray(rgb, mode="RGB")
        banner_height = 30
        canvas = Image.new("RGB", (image.width, image.height + banner_height), (250, 248, 241))
        canvas.paste(image, (0, banner_height))
        draw = ImageDraw.Draw(canvas)
        draw.text((8, 8), title, fill=(44, 50, 48))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(output_path)
        return str(output_path)
    except Exception:
        pass

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import ListedColormap
    except Exception:
        return None

    fig, ax = plt.subplots(figsize=(5.2, 5.2), dpi=180)
    ax.imshow(base, cmap="gray")
    masked_overlay = np.ma.masked_where(overlay <= 0, overlay)
    habitat_cmap = ListedColormap(["#4F7486", "#C3A453", "#B86F78", "#7FA083", "#8F6F55", "#6D6374", "#4D8E7E"])
    ax.imshow(masked_overlay, cmap=habitat_cmap, alpha=0.62, vmin=1, vmax=max(3, int(labels_array.max())))
    ax.set_title(title, fontsize=11)
    ax.axis("off")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    return str(output_path)


def local_habitat_feature_matrix(
    np,
    channel_arrays: List[Tuple[str, object, object]],
    mask_array,
    numpy_spacing: Tuple[float, ...],
) -> object:
    descriptors = []
    sigma_pixels, _ = _physical_filter_parameters(numpy_spacing)
    if len(numpy_spacing) != int(mask_array.ndim):
        raise PipelineInputError(
            f"Habitat 过滤器 spacing 维数与数组不一致：spacing={numpy_spacing}, ndim={mask_array.ndim}"
        )
    try:
        from scipy.ndimage import gaussian_filter, sobel
    except Exception:
        gaussian_filter = None
        sobel = None

    for _, array, _ in channel_arrays:
        descriptors.append(array[mask_array])
        if gaussian_filter is not None:
            local_mean = gaussian_filter(array, sigma=sigma_pixels)
            descriptors.append(local_mean[mask_array])
        if sobel is not None:
            gradient_sq = None
            for axis in range(array.ndim):
                component = sobel(array, axis=axis) / float(numpy_spacing[axis])
                gradient_sq = component * component if gradient_sq is None else gradient_sq + component * component
            descriptors.append(np.sqrt(np.maximum(gradient_sq, 0))[mask_array])
    return np.stack(descriptors, axis=1).astype("float32")


def resolve_habitat_compute_backend(requested: object = "cpu") -> Dict[str, object]:
    """Resolve the optional accelerator without changing the shared environment.

    ``auto`` is deliberately conservative: CUDA is used only when an already
    installed torch build reports a usable CUDA device.  No dependency is
    installed and a CPU fallback is recorded instead of being hidden.
    """

    normalized = str(requested or "auto").strip().lower()
    if normalized not in {"auto", "cpu", "cuda"}:
        raise PipelineInputError("Habitat compute_backend 仅支持 auto/cpu/cuda。")
    if normalized == "cpu":
        return {"requested": normalized, "used": "cpu", "reason": "explicit_cpu"}
    try:
        import torch

        available = bool(torch.cuda.is_available())
        device_count = int(torch.cuda.device_count()) if available else 0
    except Exception as exc:  # noqa: BLE001 - optional runtime capability
        if normalized == "cuda":
            raise PipelineInputError("请求 CUDA，但当前 radiomics_lab 没有可用的 torch CUDA 运行时。") from exc
        return {
            "requested": normalized,
            "used": "cpu",
            "reason": "torch_cuda_unavailable",
            "cudaDeviceCount": 0,
        }
    if available:
        return {
            "requested": normalized,
            "used": "cuda",
            "reason": "cuda_available",
            "cudaDeviceCount": device_count,
            "torchVersion": str(getattr(torch, "__version__", "")),
        }
    if normalized == "cuda":
        raise PipelineInputError("请求 CUDA，但 torch.cuda.is_available() 为 False。")
    return {
        "requested": normalized,
        "used": "cpu",
        "reason": "cuda_not_available_cpu_fallback",
        "cudaDeviceCount": 0,
        "torchVersion": str(getattr(torch, "__version__", "")),
    }


def _squared_distances(np, matrix, centers, backend: str = "cpu", chunk_size: int = 65536):
    matrix = np.asarray(matrix, dtype="float32")
    centers = np.asarray(centers, dtype="float32")
    if backend != "cuda":
        left = np.sum(matrix * matrix, axis=1, keepdims=True)
        right = np.sum(centers * centers, axis=1, keepdims=True).T
        return np.maximum(left + right - 2.0 * np.matmul(matrix, centers.T), 0.0).astype("float32")

    import torch

    device = torch.device("cuda")
    center_tensor = torch.as_tensor(centers, dtype=torch.float32, device=device)
    center_norm = torch.sum(center_tensor * center_tensor, dim=1).reshape(1, -1)
    chunks = []
    with torch.no_grad():
        for start in range(0, int(matrix.shape[0]), int(chunk_size)):
            values = torch.as_tensor(
                matrix[start : start + int(chunk_size)], dtype=torch.float32, device=device
            )
            distances = (
                torch.sum(values * values, dim=1, keepdim=True)
                + center_norm
                - 2.0 * torch.matmul(values, center_tensor.t())
            )
            chunks.append(torch.clamp(distances, min=0.0).cpu().numpy().astype("float32"))
    return np.concatenate(chunks, axis=0) if chunks else np.empty((0, centers.shape[0]), dtype="float32")


def fit_population_habitat_centers(
    np,
    feature_matrix,
    habitat_count: int,
    backend: str = "cpu",
    random_seed: int = 13,
):
    """Fit one cohort-level vocabulary so H labels mean the same across patients."""

    feature_matrix = np.asarray(feature_matrix, dtype="float32")
    if feature_matrix.ndim != 2 or int(feature_matrix.shape[0]) < int(habitat_count):
        raise PipelineInputError(
            "群体级 Habitat 描述符样本少于 K：%d < %d"
            % (int(feature_matrix.shape[0]), int(habitat_count))
        )
    fit_matrix = feature_matrix
    if int(fit_matrix.shape[0]) > 48000:
        rng = np.random.RandomState(int(random_seed))
        fit_matrix = fit_matrix[rng.choice(fit_matrix.shape[0], size=48000, replace=False)]

    projection = fit_matrix.mean(axis=1)
    initial = []
    for percentile in np.linspace(3, 97, int(habitat_count)):
        target = np.percentile(projection, percentile)
        initial.append(fit_matrix[int(np.argmin(np.abs(projection - target)))])
    centers = np.vstack(initial).astype("float32")
    iterations = 0
    if backend == "cuda":
        import torch

        device = torch.device("cuda")
        values = torch.as_tensor(fit_matrix, dtype=torch.float32, device=device)
        center_values = torch.as_tensor(centers, dtype=torch.float32, device=device)
        with torch.no_grad():
            for iterations in range(1, 65):
                distances = torch.clamp(
                    torch.sum(values * values, dim=1, keepdim=True)
                    + torch.sum(center_values * center_values, dim=1).reshape(1, -1)
                    - 2.0 * torch.matmul(values, center_values.t()),
                    min=0.0,
                )
                labels = torch.argmin(distances, dim=1)
                next_centers = center_values.clone()
                for cluster_index in range(int(habitat_count)):
                    member_mask = labels == int(cluster_index)
                    if bool(torch.any(member_mask).item()):
                        next_centers[cluster_index] = torch.mean(values[member_mask], dim=0)
                    else:
                        nearest = torch.min(distances, dim=1).values
                        next_centers[cluster_index] = values[torch.argmax(nearest)]
                delta = float(torch.max(torch.abs(next_centers - center_values)).item())
                center_values = next_centers
                if delta < 1e-5:
                    break
        centers = center_values.cpu().numpy().astype("float32")
    else:
        for iterations in range(1, 65):
            distances = _squared_distances(np, fit_matrix, centers, backend="cpu")
            labels = distances.argmin(axis=1)
            next_centers = centers.copy()
            for cluster_index in range(int(habitat_count)):
                cluster = fit_matrix[labels == cluster_index]
                if cluster.size:
                    next_centers[cluster_index] = cluster.mean(axis=0)
                else:
                    # Deterministic farthest-point rescue prevents a silent empty centroid.
                    nearest = distances.min(axis=1)
                    next_centers[cluster_index] = fit_matrix[int(np.argmax(nearest))]
            delta = float(np.max(np.abs(next_centers - centers)))
            centers = next_centers
            if delta < 1e-5:
                break

    # H1..HK are a frozen cohort vocabulary ordered by the descriptor profile,
    # never re-numbered inside an individual case.
    center_order = sorted(
        range(int(habitat_count)),
        key=lambda index: (float(np.mean(centers[index])),) + tuple(float(value) for value in centers[index]),
    )
    centers = centers[center_order].astype("float32")
    return centers, {"iterations": int(iterations), "fitSamples": int(fit_matrix.shape[0])}


def habitat_assignment_uncertainty(np, squared_distances):
    """Return operational, non-calibrated assignment uncertainty summaries."""

    distances = np.asarray(squared_distances, dtype="float32")
    if distances.ndim != 2 or int(distances.shape[1]) < 2:
        raise PipelineInputError("Habitat assignment uncertainty 至少需要 K=2。")
    shifted = distances - distances.min(axis=1, keepdims=True)
    positive = shifted[shifted > 0]
    temperature = float(np.median(positive)) if positive.size else 1.0
    if not math.isfinite(temperature) or temperature <= 1e-8:
        temperature = 1.0
    logits = -shifted / temperature
    logits = logits - logits.max(axis=1, keepdims=True)
    weights = np.exp(np.clip(logits, -80.0, 0.0))
    probabilities = weights / np.maximum(weights.sum(axis=1, keepdims=True), 1e-12)
    entropy = -np.sum(probabilities * np.log(np.maximum(probabilities, 1e-12)), axis=1)
    entropy = entropy / float(math.log(int(distances.shape[1])))
    ordered = np.sort(probabilities, axis=1)
    margin = ordered[:, -1] - ordered[:, -2]
    return entropy.astype("float32"), margin.astype("float32"), temperature


def local_neighborhood_consistency(np, labels_array, mask_array):
    labels = np.asarray(labels_array)
    mask = np.asarray(mask_array, dtype=bool)
    same = np.zeros(labels.shape, dtype="float32")
    available = np.zeros(labels.shape, dtype="float32")
    for axis in range(labels.ndim):
        left = [slice(None)] * labels.ndim
        right = [slice(None)] * labels.ndim
        left[axis] = slice(0, -1)
        right[axis] = slice(1, None)
        left_key = tuple(left)
        right_key = tuple(right)
        valid = mask[left_key] & mask[right_key]
        equal = valid & (labels[left_key] == labels[right_key])
        available[left_key] += valid.astype("float32")
        available[right_key] += valid.astype("float32")
        same[left_key] += equal.astype("float32")
        same[right_key] += equal.astype("float32")
    result = np.zeros(labels.shape, dtype="float32")
    result[mask] = same[mask] / np.maximum(available[mask], 1.0)
    return result


def spatial_adjacency_features(np, labels_array, mask_array, habitat_count: int, feature_prefix: str):
    counts = {(left, right): 0 for left in range(1, habitat_count + 1) for right in range(left, habitat_count + 1)}
    total = 0
    labels = np.asarray(labels_array)
    mask = np.asarray(mask_array, dtype=bool)
    for axis in range(labels.ndim):
        left = [slice(None)] * labels.ndim
        right = [slice(None)] * labels.ndim
        left[axis] = slice(0, -1)
        right[axis] = slice(1, None)
        left_values = labels[tuple(left)]
        right_values = labels[tuple(right)]
        valid = mask[tuple(left)] & mask[tuple(right)]
        if not bool(valid.any()):
            continue
        low = np.minimum(left_values[valid], right_values[valid]).astype("int16")
        high = np.maximum(left_values[valid], right_values[valid]).astype("int16")
        total += int(low.size)
        for first, second in counts:
            counts[(first, second)] += int(np.count_nonzero((low == first) & (high == second)))
    result = {}
    for (first, second), count in counts.items():
        result["%s_adjacency_h%d_h%d" % (feature_prefix, first, second)] = float(count / max(1, total))
        result["%s_adjacency_count_h%d_h%d" % (feature_prefix, first, second)] = int(count)
    result["%s_adjacency_total_contacts" % feature_prefix] = int(total)
    return result


def _anonymous_input_fingerprint(entries: List[Dict[str, object]]) -> Dict[str, object]:
    inputs = []
    digest = hashlib.sha256()
    for entry in entries:
        channel = str(entry.get("channel_id", "") or "")
        image_path = Path(str(entry.get("image_path", "") or ""))
        mask_path = Path(str(entry.get("mask_path", "") or ""))
        if not image_path.exists() or not mask_path.exists():
            raise PipelineInputError("Habitat 描述符输入缺失：%s" % channel)
        image_sha = sha256_file(image_path)
        mask_sha = sha256_file(mask_path)
        record = {
            "channelId": channel,
            "imageSha256": image_sha,
            "imageSizeBytes": int(image_path.stat().st_size),
            "maskSha256": mask_sha,
            "maskSizeBytes": int(mask_path.stat().st_size),
            "sourceFileNameExposed": False,
        }
        inputs.append(record)
        digest.update(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return {"inputHash": digest.hexdigest(), "inputs": inputs}


def prepare_habitat_descriptor_artifact(
    row: pd.Series,
    descriptor_dir: Path,
    minimum_habitat_count: int,
    run_id: str,
) -> Dict[str, object]:
    """Compute and persist the per-pixel/voxel descriptor map exactly once."""

    np, sitk = import_imaging_stack()
    patient_id = str(row[ID_COLUMN])
    entries = list(channel_entries_from_row(row))
    if not entries:
        raise PipelineInputError("没有可用于生境分区的 image/mask 通道：%s" % patient_id)
    input_fingerprint = _anonymous_input_fingerprint(entries)
    sequences = [str(entry["channel_id"]) for entry in entries]
    reference_image = sitk.ReadImage(str(entries[0]["image_path"]))
    source_spatial_dimension = int(reference_image.GetDimension())
    if source_spatial_dimension not in {2, 3}:
        raise PipelineInputError("生境分区只支持预处理后的 2D/3D 标量通道：%s" % patient_id)

    aligned_images = []
    masks = []
    geometry_adapters = []
    roi_labels = set()
    roi_labels_by_channel = {}
    roi_label_selection_by_channel = {}
    explicit_roi_labels = False
    spatial_adapter = None
    spatial_adapters_by_channel = {}
    for entry in entries:
        sequence = str(entry["channel_id"])
        image = sitk.ReadImage(str(entry["image_path"]))
        mask = sitk.ReadImage(str(entry["mask_path"]))
        if int(image.GetDimension()) != source_spatial_dimension or int(mask.GetDimension()) != source_spatial_dimension:
            raise PipelineInputError("生境通道空间维度不一致：%s/%s" % (patient_id, sequence))
        if not same_geometry(image, reference_image):
            image = resample_to_reference(sitk, image, reference_image, sitk.sitkBSpline)
            geometry_adapters.append("%s:image_grid_resample_to_reference" % sequence)
        if not same_geometry(mask, reference_image):
            mask = resample_to_reference(sitk, mask, reference_image, sitk.sitkNearestNeighbor)
            geometry_adapters.append("%s:mask_grid_resample_to_reference" % sequence)
        array = sitk.GetArrayFromImage(image).astype("float32")
        channel_mask, selected_labels = selected_roi_mask(np, sitk, mask, entry)
        if array.shape != channel_mask.shape:
            raise PipelineInputError("生境分区发现 image/mask 数组维度不一致：%s/%s" % (patient_id, sequence))
        try:
            image_adapter = resolve_channel_spatial_adapter(entry, image.GetSize(), array.shape)
            mask_adapter = resolve_channel_spatial_adapter(entry, mask.GetSize(), channel_mask.shape)
        except ImagingProfileError as exc:
            raise PipelineInputError("生境空间适配声明无效：%s/%s。%s" % (patient_id, sequence, exc)) from exc
        signature = (
            int(image_adapter["sourceSpatialDimension"]),
            int(image_adapter["effectiveSpatialDimension"]),
            bool(image_adapter["force2D"]),
            image_adapter.get("force2DDimension"),
            image_adapter.get("singletonSitkAxis"),
        )
        mask_signature = (
            int(mask_adapter["sourceSpatialDimension"]),
            int(mask_adapter["effectiveSpatialDimension"]),
            bool(mask_adapter["force2D"]),
            mask_adapter.get("force2DDimension"),
            mask_adapter.get("singletonSitkAxis"),
        )
        if signature != mask_signature:
            raise PipelineInputError("生境 Image/Mask 空间适配不一致：%s/%s" % (patient_id, sequence))
        if spatial_adapter is None:
            spatial_adapter = dict(image_adapter)
            adapter_signature = signature
        elif signature != adapter_signature:
            raise PipelineInputError("生境多通道空间适配轴不一致：%s/%s" % (patient_id, sequence))
        if bool(image_adapter["force2D"]):
            squeeze_axis = int(image_adapter["force2DDimension"])
            array = np.squeeze(array, axis=squeeze_axis)
            channel_mask = np.squeeze(channel_mask, axis=squeeze_axis)
            if array.ndim != 2 or min(int(value) for value in array.shape) <= 1:
                raise PipelineInputError("生境伪 2D 适配生成退化平面：%s/%s" % (patient_id, sequence))
        spatial_adapters_by_channel[sequence] = image_adapter
        masks.append(channel_mask)
        aligned_images.append((sequence, array, channel_mask))
        roi_labels.update(selected_labels)
        has_explicit_labels = bool(entry.get("roi_labels"))
        explicit_roi_labels = explicit_roi_labels or has_explicit_labels
        roi_labels_by_channel[sequence] = selected_labels
        roi_label_selection_by_channel[sequence] = "planned_labels" if has_explicit_labels else "all_positive_labels"

    if spatial_adapter is None:
        raise PipelineInputError("生境没有可验证的空间通道：%s" % patient_id)
    effective_spatial_dimension = int(spatial_adapter["effectiveSpatialDimension"])
    source_spacing = tuple(float(item) for item in reference_image.GetSpacing())
    if effective_spatial_dimension == 2 and bool(spatial_adapter["force2D"]):
        singleton_sitk_axis = int(spatial_adapter["singletonSitkAxis"])
        effective_spacing = tuple(value for index, value in enumerate(source_spacing) if index != singleton_sitk_axis)
    else:
        effective_spacing = source_spacing
    if len(effective_spacing) != effective_spatial_dimension or any(
        (not math.isfinite(value) or value <= 0) for value in effective_spacing
    ):
        raise PipelineInputError(
            "Habitat spacing 与有效空间维度不一致：%s/spacing=%s/dimension=%d"
            % (patient_id, effective_spacing, effective_spatial_dimension)
        )
    spacing_contract = _physical_spacing_contract(entries)
    geometry_numpy_spacing = tuple(reversed(effective_spacing))
    numpy_spacing = (
        geometry_numpy_spacing
        if bool(spacing_contract["known"])
        else tuple(1.0 for _ in range(effective_spatial_dimension))
    )
    filter_sigma_pixels, smoothing_kernel_pixels = _physical_filter_parameters(numpy_spacing)
    mask_array, fusion_meta = build_shared_roi(
        np,
        patient_id,
        sequences,
        masks,
        int(minimum_habitat_count),
        spatial_dimension=effective_spatial_dimension,
    )

    channel_arrays = []
    for sequence, array, channel_mask in aligned_images:
        values = array[channel_mask].astype("float32")
        finite_values = values[np.isfinite(values)]
        if finite_values.size == 0:
            raise PipelineInputError("生境分区通道 ROI 不含有限强度值：%s/%s" % (patient_id, sequence))
        mean = float(finite_values.mean())
        std = float(finite_values.std())
        if std <= 1e-8 or not np.isfinite(std):
            std = 1.0
        normalized = (array - mean) / std
        normalized[~np.isfinite(normalized)] = 0.0
        channel_arrays.append((sequence, normalized.astype("float32"), values))

    feature_matrix = local_habitat_feature_matrix(np, channel_arrays, mask_array, numpy_spacing)
    descriptor_count_per_channel = int(feature_matrix.shape[1] // max(1, len(channel_arrays)))
    suffixes = ["intensity_z"]
    if descriptor_count_per_channel >= 2:
        suffixes.append("local_mean_z")
    if descriptor_count_per_channel >= 3:
        suffixes.append(
            "gradient_per_mm" if bool(spacing_contract["known"]) else "gradient_per_pixel"
        )
    descriptor_names = []
    for sequence in sequences:
        descriptor_names.extend([safe_token(sequence) + "_" + suffix for suffix in suffixes])
    while len(descriptor_names) < int(feature_matrix.shape[1]):
        descriptor_names.append("descriptor_%d" % (len(descriptor_names) + 1))
    descriptor_names = descriptor_names[: int(feature_matrix.shape[1])]

    descriptor_volume = np.zeros((int(feature_matrix.shape[1]),) + tuple(mask_array.shape), dtype="float32")
    for descriptor_index in range(int(feature_matrix.shape[1])):
        descriptor_volume[descriptor_index][mask_array] = feature_matrix[:, descriptor_index]
    channel_stack = np.stack([item[1] for item in channel_arrays], axis=0).astype("float32")
    map_stem = habitat_storage_stem(patient_id, "descriptor_%s" % run_id)
    descriptor_dir.mkdir(parents=True, exist_ok=True)
    npz_path = owned_habitat_path(descriptor_dir, map_stem + "_feature_map.npz")
    np.savez_compressed(
        str(npz_path),
        descriptor_volume=descriptor_volume,
        mask=mask_array.astype("uint8"),
        channel_stack=channel_stack,
        effective_spacing=np.asarray(effective_spacing, dtype="float64"),
        numpy_spacing=np.asarray(numpy_spacing, dtype="float64"),
        geometry_numpy_spacing=np.asarray(geometry_numpy_spacing, dtype="float64"),
        physical_spacing_known=np.asarray([bool(spacing_contract["known"])], dtype="uint8"),
        reference_spacing=np.asarray(reference_image.GetSpacing(), dtype="float64"),
        reference_origin=np.asarray(reference_image.GetOrigin(), dtype="float64"),
        reference_direction=np.asarray(reference_image.GetDirection(), dtype="float64"),
        reference_size=np.asarray(reference_image.GetSize(), dtype="int64"),
    )
    npz_sha256 = sha256_file(npz_path)
    nifti_feature_maps = []
    nifti_dir = descriptor_dir / (map_stem + "_nifti")
    nifti_dir.mkdir(parents=True, exist_ok=True)
    for descriptor_index, descriptor_name in enumerate(descriptor_names):
        descriptor_array = descriptor_volume[descriptor_index]
        if bool(spatial_adapter["force2D"]):
            descriptor_array = np.expand_dims(
                descriptor_array,
                axis=int(spatial_adapter["force2DDimension"]),
            )
        descriptor_image = sitk.GetImageFromArray(descriptor_array.astype("float32"))
        descriptor_image.CopyInformation(reference_image)
        descriptor_image = sitk.Cast(descriptor_image, sitk.sitkFloat32)
        descriptor_path = owned_habitat_path(
            nifti_dir,
            "%02d_%s.nii.gz" % (descriptor_index + 1, safe_token(descriptor_name)),
        )
        sitk.WriteImage(descriptor_image, str(descriptor_path), True)
        nifti_feature_maps.append(
            {
                "index": int(descriptor_index),
                "name": descriptor_name,
                "path": str(descriptor_path),
                "sha256": sha256_file(descriptor_path),
                "pixelType": "float32",
                "geometryPreserved": True,
            }
        )
    parameter_payload = {
        "schema": "huangsir.radiomics.habitat_descriptor_parameters.v1",
        "intensityScaling": "per_channel_own_roi_zscore",
        "localMeanSigmaMm": 1.0 if bool(spacing_contract["known"]) else None,
        "localMeanSigmaPixels": list(filter_sigma_pixels),
        "gradientUnit": "per_mm" if bool(spacing_contract["known"]) else "per_pixel",
        "descriptorNames": descriptor_names,
        "roiStrategy": str(fusion_meta["roiStrategy"]),
        "physicalSpacingKnown": bool(spacing_contract["known"]),
        "physicalSpacingProvenance": spacing_contract["provenance"],
        "sourceFormats": spacing_contract["sourceFormats"],
        "effectiveSpacing": list(effective_spacing),
        "geometryNumpyAxisSpacing": list(geometry_numpy_spacing),
        "analysisNumpyAxisSpacing": list(numpy_spacing),
    }
    parameter_hash = hashlib.sha256(
        json.dumps(parameter_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    manifest_payload = {
        "schema": "huangsir.radiomics.habitat_descriptor_artifact.v1",
        "runId": run_id,
        "patientId": patient_id,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "descriptorMap": str(npz_path),
        "descriptorMapSha256": npz_sha256,
        "niftiFeatureMaps": nifti_feature_maps,
        "interoperability": "NPZ for exact run reassembly plus geometry-preserving float32 NIfTI maps",
        "descriptorMapSizeBytes": int(npz_path.stat().st_size),
        "descriptorNames": descriptor_names,
        "descriptorCount": int(feature_matrix.shape[1]),
        "roiElements": int(mask_array.sum()),
        "arrayShape": [int(value) for value in mask_array.shape],
        "parameters": parameter_payload,
        "parameterHash": parameter_hash,
        "artifactMetadata": {
            "sequences": sequences,
            "sourceSpatialDimension": source_spatial_dimension,
            "effectiveSpatialDimension": effective_spatial_dimension,
            "spatialAdapter": spatial_adapter,
            "spatialAdaptersByChannel": spatial_adapters_by_channel,
            "physicalSpacingKnown": bool(spacing_contract["known"]),
            "physicalSpacingUnit": str(spacing_contract["unit"]),
            "physicalSpacingProvenance": spacing_contract["provenance"],
            "sourceFormats": spacing_contract["sourceFormats"],
            "effectiveSpacing": list(effective_spacing),
            "geometryNumpySpacing": list(geometry_numpy_spacing),
            "analysisNumpySpacing": list(numpy_spacing),
            "filterSigmaPixels": list(filter_sigma_pixels),
            "smoothingKernelPixels": list(smoothing_kernel_pixels),
            "geometryAdapters": geometry_adapters,
            "roiLabels": sorted(roi_labels),
            "roiLabelsByChannel": roi_labels_by_channel,
            "roiLabelSelectionByChannel": roi_label_selection_by_channel,
            "explicitRoiLabels": explicit_roi_labels,
            "fusionMeta": fusion_meta,
            "referenceSpacing": list(reference_image.GetSpacing()),
            "referenceOrigin": list(reference_image.GetOrigin()),
            "referenceDirection": list(reference_image.GetDirection()),
            "referenceSize": list(reference_image.GetSize()),
        },
        **input_fingerprint,
        "automaticReuse": False,
        "reassemblyEligible": True,
        "sourceFileNamesExposed": False,
    }
    manifest_path = npz_path.with_suffix(".manifest.json")
    write_json(manifest_path, manifest_payload)
    return {
        ID_COLUMN: patient_id,
        "descriptorMap": str(npz_path),
        "descriptorManifest": str(manifest_path),
        "descriptorMapSha256": npz_sha256,
        "niftiFeatureMaps": nifti_feature_maps,
        "descriptorParameterHash": parameter_hash,
        "inputHash": input_fingerprint["inputHash"],
        "sequences": sequences,
        "descriptorNames": descriptor_names,
        "sourceSpatialDimension": source_spatial_dimension,
        "effectiveSpatialDimension": effective_spatial_dimension,
        "spatialAdapter": spatial_adapter,
        "spatialAdaptersByChannel": spatial_adapters_by_channel,
        "physicalSpacingKnown": bool(spacing_contract["known"]),
        "physicalSpacingUnit": str(spacing_contract["unit"]),
        "physicalSpacingProvenance": spacing_contract["provenance"],
        "sourceFormats": spacing_contract["sourceFormats"],
        "effectiveSpacing": effective_spacing,
        "numpySpacing": numpy_spacing,
        "geometryNumpySpacing": geometry_numpy_spacing,
        "filterSigmaPixels": filter_sigma_pixels,
        "smoothingKernelPixels": smoothing_kernel_pixels,
        "geometryAdapters": geometry_adapters,
        "roiLabels": sorted(roi_labels),
        "roiLabelsByChannel": roi_labels_by_channel,
        "roiLabelSelectionByChannel": roi_label_selection_by_channel,
        "explicitRoiLabels": explicit_roi_labels,
        "fusionMeta": fusion_meta,
        "referenceSpacing": tuple(float(value) for value in reference_image.GetSpacing()),
        "referenceOrigin": tuple(float(value) for value in reference_image.GetOrigin()),
        "referenceDirection": tuple(float(value) for value in reference_image.GetDirection()),
        "referenceSize": tuple(int(value) for value in reference_image.GetSize()),
    }


def validate_versioned_descriptor_manifest(manifest_path: object) -> Dict[str, object]:
    """Validate a persisted feature-map bundle before an explicit reassembly.

    This function never selects an old run automatically.  A caller must supply
    the exact sidecar path, making checkpoint reuse an explicit, auditable act.
    """

    path = Path(str(manifest_path))
    payload = read_json(path, "Habitat feature-map sidecar")
    if payload.get("schema") != "huangsir.radiomics.habitat_descriptor_artifact.v1":
        raise PipelineInputError("Habitat feature-map sidecar schema 不受支持：%s" % path)
    parameter_payload = payload.get("parameters")
    if not isinstance(parameter_payload, dict):
        raise PipelineInputError("Habitat feature-map sidecar 缺少 parameters：%s" % path)
    observed_parameter_hash = hashlib.sha256(
        json.dumps(parameter_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    if observed_parameter_hash != str(payload.get("parameterHash", "")):
        raise PipelineInputError("Habitat feature-map 参数哈希不一致：%s" % path)
    npz_path = Path(str(payload.get("descriptorMap", "") or ""))
    if not npz_path.exists() or sha256_file(npz_path) != str(payload.get("descriptorMapSha256", "")):
        raise PipelineInputError("Habitat feature-map NPZ 完整性校验失败：%s" % npz_path)
    nifti_maps = payload.get("niftiFeatureMaps", [])
    if not isinstance(nifti_maps, list) or not nifti_maps:
        raise PipelineInputError("Habitat feature-map sidecar 缺少 NIfTI 互操作图：%s" % path)
    for item in nifti_maps:
        if not isinstance(item, dict):
            raise PipelineInputError("Habitat NIfTI feature-map 条目损坏：%s" % path)
        nifti_path = Path(str(item.get("path", "") or ""))
        if not nifti_path.exists() or sha256_file(nifti_path) != str(item.get("sha256", "")):
            raise PipelineInputError("Habitat NIfTI feature-map 完整性校验失败：%s" % nifti_path)
    if payload.get("automaticReuse") is not False:
        raise PipelineInputError("Habitat feature-map sidecar 必须显式声明 automaticReuse=false。")
    return payload


def _load_descriptor_arrays(np, artifact: Dict[str, object]):
    with np.load(str(artifact["descriptorMap"]), allow_pickle=False) as payload:
        descriptor_volume = payload["descriptor_volume"].astype("float32")
        mask_array = payload["mask"].astype(bool)
        channel_stack = payload["channel_stack"].astype("float32")
    matrix = descriptor_volume[:, mask_array].T.astype("float32")
    return descriptor_volume, matrix, mask_array, channel_stack


def _development_split(
    queue: pd.DataFrame,
    classification_target: str = "",
    test_fraction: float = 0.25,
    random_seed: int = 42,
) -> Tuple[set, Dict[str, object], Optional[pd.DataFrame]]:
    development_tokens = {
        "train",
        "training",
        "development",
        "develop",
        "derivation",
        "internal_train",
    }
    test_tokens = {
        "test",
        "testing",
        "validation",
        "heldout",
        "held-out",
        "holdout",
        "external",
        "external_test",
    }
    candidate_columns = [
        column
        for column in ("split", "dataset_split", "cohort_role", "cohortRole", "analysis_split")
        if column in queue.columns
    ]
    for column in candidate_columns:
        normalized = queue[column].astype(str).str.strip().str.lower()
        selected = queue.loc[normalized.isin(development_tokens), ID_COLUMN].astype(str)
        test_ids = queue.loc[normalized.isin(test_tokens), ID_COLUMN].astype(str)
        if not selected.empty:
            recognized = normalized.isin(development_tokens | test_tokens)
            split_table = None
            fixed_ready = bool(not test_ids.empty and recognized.all())
            if fixed_ready:
                split_table = pd.DataFrame(
                    {
                        ID_COLUMN: queue[ID_COLUMN].astype(str),
                        "cohort_role": [
                            "development" if value in development_tokens else "test"
                            for value in normalized
                        ],
                    }
                )
            return set(selected), {
                "scope": "development_only",
                "splitColumn": column,
                "developmentSamples": int(selected.nunique()),
                "testSamples": int(test_ids.nunique()),
                "fixedEvaluationSplit": fixed_ready,
                "splitMethod": "explicit_queue_column",
                "exploratory": not fixed_ready,
                "reason": "" if fixed_ready else "explicit_split_does_not_define_full_development_test_partition",
            }, split_table
        if not test_ids.empty:
            raise PipelineInputError(
                "Habitat 显式 split 列 %s 只声明了 test/validation/external，"
                "没有 development 患者；拒绝把保留队列重新随机划分用于群体词汇拟合。"
                % column
            )

    target = str(classification_target or "").strip()
    if target and target in queue.columns:
        if not 0.0 < float(test_fraction) < 1.0:
            raise PipelineInputError("Habitat test_fraction 必须严格位于 0 和 1 之间。")
        target_text = queue[target].map(
            lambda value: "" if pd.isna(value) else str(value).strip()
        )
        eligible = queue.loc[target_text != "", [ID_COLUMN, target]].copy()
        eligible["__target"] = target_text.loc[target_text != ""].values
        eligible = eligible.sort_values(ID_COLUMN).reset_index(drop=True)
        class_counts = eligible["__target"].value_counts()
        if (
            int(len(eligible)) >= 30
            and int(len(class_counts)) == 2
            and int(class_counts.min()) >= 8
        ):
            import numpy as np
            from sklearn.model_selection import train_test_split

            indices = np.arange(len(eligible))
            try:
                development_index, test_index = train_test_split(
                    indices,
                    test_size=float(test_fraction),
                    random_state=int(random_seed),
                    stratify=eligible["__target"].values,
                )
            except ValueError as exc:
                split_reason = "stratified_split_capacity_error:%s" % exc
            else:
                development_labels = eligible.iloc[development_index]["__target"]
                test_labels = eligible.iloc[test_index]["__target"]
                if development_labels.nunique() == 2 and test_labels.nunique() == 2:
                    roles = pd.Series("development", index=eligible.index, dtype=object)
                    roles.iloc[test_index] = "test"
                    split_table = pd.DataFrame(
                        {
                            ID_COLUMN: eligible[ID_COLUMN].astype(str),
                            "cohort_role": roles,
                        }
                    )
                    development_ids = set(
                        split_table.loc[
                            split_table["cohort_role"] == "development", ID_COLUMN
                        ].astype(str)
                    )
                    return development_ids, {
                        "scope": "development_only",
                        "splitColumn": target,
                        "developmentSamples": int(len(development_index)),
                        "testSamples": int(len(test_index)),
                        "fixedEvaluationSplit": True,
                        "splitMethod": "stratified_holdout",
                        "classificationTarget": target,
                        "testFraction": float(test_fraction),
                        "randomSeed": int(random_seed),
                        "classCounts": {
                            str(label): int(count) for label, count in class_counts.items()
                        },
                        "exploratory": False,
                    }, split_table
                split_reason = "stratified_split_lost_a_class"
        elif int(len(class_counts)) != 2:
            split_reason = "classification_target_is_not_binary"
        elif int(len(eligible)) < 30:
            split_reason = "fewer_than_30_labeled_samples"
        else:
            split_reason = "smallest_class_has_fewer_than_8_samples"
    elif target:
        split_reason = "classification_target_not_available_in_habitat_queue"
    else:
        split_reason = "no_classification_target"
    all_ids = set(queue[ID_COLUMN].astype(str))
    return all_ids, {
        "scope": "all_observed_exploratory",
        "splitColumn": "",
        "developmentSamples": int(len(all_ids)),
        "testSamples": 0,
        "fixedEvaluationSplit": False,
        "splitMethod": "none",
        "exploratory": True,
        "reason": split_reason,
    }, None


def _balanced_population_matrix(np, artifacts: List[Dict[str, object]], development_ids: set):
    eligible_artifacts = [
        artifact
        for artifact in artifacts
        if str(artifact[ID_COLUMN]) in development_ids
    ]
    if not eligible_artifacts:
        raise PipelineInputError("没有可用于群体级 Habitat 词汇学习的 development 描述符。")

    # First pass reads only the compact mask member.  Holding every case's
    # full descriptor matrix at once can exhaust RAM for large ultrasound
    # cohorts; the second pass below loads, samples and releases one case at
    # a time.
    roi_counts = {}
    for artifact in eligible_artifacts:
        patient_id = str(artifact[ID_COLUMN])
        declared = artifact.get("roiElements")
        if declared is not None:
            roi_count = int(declared)
        else:
            with np.load(str(artifact["descriptorMap"]), allow_pickle=False) as payload:
                roi_count = int(payload["mask"].astype(bool).sum())
        roi_counts[patient_id] = roi_count
    common_sample_count = min(6000, min(roi_counts.values()))
    if common_sample_count <= 0:
        raise PipelineInputError("development 患者至少有一例没有可用于 Habitat 的 ROI 描述符。")

    samples = []
    patient_counts = {}
    descriptor_dimension = None
    for artifact in eligible_artifacts:
        patient_id = str(artifact[ID_COLUMN])
        _, matrix, _, _ = _load_descriptor_arrays(np, artifact)
        if descriptor_dimension is None:
            descriptor_dimension = int(matrix.shape[1])
        elif int(matrix.shape[1]) != descriptor_dimension:
            raise PipelineInputError(
                "群体级 Habitat 要求所有患者使用相同描述符通道：%d != %d"
                % (int(matrix.shape[1]), int(descriptor_dimension))
            )
        if int(matrix.shape[0]) > common_sample_count:
            seed_material = "habitat_equal_patient_sampling_v1|%s" % patient_id
            seed = int(hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:8], 16)
            rng = np.random.RandomState(seed)
            matrix = matrix[
                rng.choice(matrix.shape[0], size=common_sample_count, replace=False)
            ]
        samples.append(matrix)
        patient_counts[patient_id] = int(matrix.shape[0])
    sampling_meta = {
        "policy": "equal_unique_elements_per_development_patient",
        "maximumElementsPerPatient": 6000,
        "elementsPerPatient": int(common_sample_count),
        "developmentPatients": int(len(eligible_artifacts)),
        "replacement": False,
        "deterministic": True,
    }
    return (
        np.concatenate(samples, axis=0).astype("float32"),
        patient_counts,
        sampling_meta,
    )


def _write_spatial_map(np, sitk, array, artifact: Dict[str, object], output_path: Path, pixel_id):
    values = np.asarray(array)
    spatial_adapter = artifact["spatialAdapter"]
    if bool(spatial_adapter["force2D"]):
        values = np.expand_dims(values, axis=int(spatial_adapter["force2DDimension"]))
    image = sitk.GetImageFromArray(values)
    if tuple(int(value) for value in image.GetSize()) != tuple(int(value) for value in artifact["referenceSize"]):
        raise PipelineInputError("Habitat 版本图恢复后的几何尺寸与参考图不一致。")
    image.SetSpacing(tuple(float(value) for value in artifact["referenceSpacing"]))
    image.SetOrigin(tuple(float(value) for value in artifact["referenceOrigin"]))
    image.SetDirection(tuple(float(value) for value in artifact["referenceDirection"]))
    image = sitk.Cast(image, pixel_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(image, str(output_path), True)
    if not output_path.exists() or int(output_path.stat().st_size) <= 0:
        raise PipelineInputError("Habitat 版本图写出失败：%s" % output_path)
    return str(output_path), sha256_file(output_path), int(output_path.stat().st_size)


def _relative_core_distance(np, mask_array, numpy_spacing: Tuple[float, ...]):
    try:
        from scipy.ndimage import distance_transform_edt

        distance = distance_transform_edt(mask_array, sampling=numpy_spacing).astype("float32")
        maximum = float(distance[mask_array].max()) if bool(mask_array.any()) else 0.0
        if maximum > 0:
            distance /= maximum
        return distance, "euclidean_distance_to_roi_boundary_normalized"
    except Exception:  # noqa: BLE001 - optional scipy feature
        return np.zeros(mask_array.shape, dtype="float32"), "unavailable_scipy"


def build_versioned_habitat_for_patient(
    artifact: Dict[str, object],
    k_dir: Path,
    habitat_count: int,
    scaler_mean,
    scaler_scale,
    centers,
    compute_backend: str,
) -> Tuple[Dict[str, object], Dict[str, object]]:
    np, sitk = import_imaging_stack()
    patient_id = str(artifact[ID_COLUMN])
    descriptor_volume, matrix, mask_array, channel_stack = _load_descriptor_arrays(np, artifact)
    standardized = (matrix - scaler_mean) / scaler_scale
    distances = _squared_distances(np, standardized, centers, backend=compute_backend)
    labels_flat = distances.argmin(axis=1).astype("uint8") + 1
    raw_cluster_counts = {
        label: int(np.count_nonzero(labels_flat == label)) for label in range(1, int(habitat_count) + 1)
    }
    labels_array = np.zeros(mask_array.shape, dtype="uint8")
    labels_array[mask_array] = labels_flat
    labels_array = smooth_habitat_labels(np, labels_array, mask_array, tuple(artifact["numpySpacing"]))
    smoothed_cluster_counts = {
        label: int(np.count_nonzero(labels_array[mask_array] == label))
        for label in range(1, int(habitat_count) + 1)
    }

    entropy_flat, margin_flat, temperature = habitat_assignment_uncertainty(np, distances)
    entropy_map = np.zeros(mask_array.shape, dtype="float32")
    margin_map = np.zeros(mask_array.shape, dtype="float32")
    entropy_map[mask_array] = entropy_flat
    margin_map[mask_array] = margin_flat
    consistency_map = local_neighborhood_consistency(np, labels_array, mask_array)
    core_distance, core_distance_method = _relative_core_distance(
        np, mask_array, tuple(artifact["numpySpacing"])
    )

    maps_dir = k_dir / "maps"
    figures_dir = k_dir / "figures"
    maps_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    map_stem = habitat_storage_stem(patient_id, "K%d" % int(habitat_count))
    map_path = owned_habitat_path(maps_dir, map_stem + "_habitat.nii.gz")
    entropy_path = owned_habitat_path(maps_dir, map_stem + "_assignment_entropy.nii.gz")
    margin_path = owned_habitat_path(maps_dir, map_stem + "_assignment_margin.nii.gz")
    consistency_path = owned_habitat_path(maps_dir, map_stem + "_local_consistency.nii.gz")
    map_value, map_sha256, map_size = _write_spatial_map(
        np, sitk, labels_array, artifact, map_path, sitk.sitkUInt8
    )
    entropy_value, entropy_sha256, _ = _write_spatial_map(
        np, sitk, entropy_map, artifact, entropy_path, sitk.sitkFloat32
    )
    margin_value, margin_sha256, _ = _write_spatial_map(
        np, sitk, margin_map, artifact, margin_path, sitk.sitkFloat32
    )
    consistency_value, consistency_sha256, _ = _write_spatial_map(
        np, sitk, consistency_map, artifact, consistency_path, sitk.sitkFloat32
    )
    preview_target = owned_habitat_path(figures_dir, map_stem + "_habitat_preview.png")
    preview_path = save_habitat_preview(
        np,
        channel_stack[0],
        mask_array,
        labels_array,
        preview_target,
        "Deidentified habitat regions K=%d" % int(habitat_count),
    )

    roi_elements = int(mask_array.sum())
    effective_dimension = int(artifact["effectiveSpatialDimension"])
    physical_spacing_known = bool(artifact.get("physicalSpacingKnown", False))
    physical_element_measure = (
        float(np.prod(tuple(artifact["effectiveSpacing"])))
        if physical_spacing_known
        else None
    )
    feature_prefix = "habitat_k%d" % int(habitat_count)
    feature_row: Dict[str, object] = {ID_COLUMN: patient_id}
    whole_values = channel_stack[:, mask_array].reshape(-1)
    feature_row[feature_prefix + "_whole_element_count"] = roi_elements
    feature_row[feature_prefix + "_whole_mean_intensity"] = float(whole_values.mean())
    feature_row[feature_prefix + "_whole_std_intensity"] = float(whole_values.std())
    feature_row[feature_prefix + "_whole_texture_entropy"] = entropy_from_values(np, whole_values)
    ratios = []
    descriptor_names = list(artifact["descriptorNames"])
    for descriptor_index, descriptor_name in enumerate(descriptor_names):
        values = descriptor_volume[descriptor_index][mask_array]
        feature_row[feature_prefix + "_whole_" + safe_token(descriptor_name) + "_mean"] = float(values.mean())
        feature_row[feature_prefix + "_whole_" + safe_token(descriptor_name) + "_std"] = float(values.std())

    for habitat_label in range(1, int(habitat_count) + 1):
        habitat_mask = labels_array == habitat_label
        element_count = int(habitat_mask.sum())
        ratio = float(element_count / max(1, roi_elements))
        ratios.append(ratio)
        prefix = "%s_h%d" % (feature_prefix, habitat_label)
        feature_row[prefix + "_volume_ratio"] = ratio
        feature_row[prefix + "_element_count"] = element_count
        feature_row[prefix + "_voxel_count"] = element_count if effective_dimension == 3 else 0
        feature_row[prefix + "_pixel_count"] = element_count if effective_dimension == 2 else 0
        feature_row[prefix + "_volume_mm3"] = (
            float(element_count * physical_element_measure)
            if effective_dimension == 3 and physical_element_measure is not None
            else (float("nan") if effective_dimension == 3 else 0.0)
        )
        feature_row[prefix + "_area_mm2"] = (
            float(element_count * physical_element_measure)
            if effective_dimension == 2 and physical_element_measure is not None
            else (float("nan") if effective_dimension == 2 else 0.0)
        )
        values = channel_stack[:, habitat_mask].reshape(-1)
        feature_row[prefix + "_mean_intensity"] = float(values.mean()) if values.size else 0.0
        feature_row[prefix + "_std_intensity"] = float(values.std()) if values.size else 0.0
        feature_row[prefix + "_texture_entropy"] = entropy_from_values(np, values)
        feature_row[prefix + "_boundary_contact"] = boundary_contact_ratio(np, labels_array, habitat_label)
        feature_row[prefix + "_relative_core_distance_mean"] = float(core_distance[habitat_mask].mean()) if element_count else 0.0
        feature_row[prefix + "_relative_core_distance_std"] = float(core_distance[habitat_mask].std()) if element_count else 0.0
        feature_row[prefix + "_assignment_entropy_mean"] = float(entropy_map[habitat_mask].mean()) if element_count else 0.0
        feature_row[prefix + "_assignment_margin_mean"] = float(margin_map[habitat_mask].mean()) if element_count else 0.0
        feature_row[prefix + "_local_consistency_mean"] = float(consistency_map[habitat_mask].mean()) if element_count else 0.0
        for descriptor_index, descriptor_name in enumerate(descriptor_names):
            descriptor_values = descriptor_volume[descriptor_index][habitat_mask]
            descriptor_key = safe_token(descriptor_name)
            feature_row[prefix + "_" + descriptor_key + "_mean"] = float(descriptor_values.mean()) if descriptor_values.size else 0.0
            feature_row[prefix + "_" + descriptor_key + "_std"] = float(descriptor_values.std()) if descriptor_values.size else 0.0
        for channel_index, sequence in enumerate(artifact["sequences"]):
            channel_values = channel_stack[channel_index][habitat_mask]
            sequence_key = safe_token(sequence)
            feature_row[prefix + "_" + sequence_key + "_mean"] = float(channel_values.mean()) if channel_values.size else 0.0
            feature_row[prefix + "_" + sequence_key + "_std"] = float(channel_values.std()) if channel_values.size else 0.0
    composition = np.asarray(ratios, dtype="float64")
    positive = composition[composition > 0]
    feature_row[feature_prefix + "_whole_habitat_shannon_entropy"] = float(
        -(positive * np.log(positive)).sum()
    ) if positive.size else 0.0
    feature_row.update(
        spatial_adjacency_features(np, labels_array, mask_array, int(habitat_count), feature_prefix)
    )

    fusion_meta = artifact["fusionMeta"]
    diagnostics = {
        "habitatMap": map_value,
        "habitatMapSha256": map_sha256,
        "habitatMapSizeBytes": map_size,
        "assignmentEntropyMap": entropy_value,
        "assignmentEntropyMapSha256": entropy_sha256,
        "assignmentMarginMap": margin_value,
        "assignmentMarginMapSha256": margin_sha256,
        "localConsistencyMap": consistency_value,
        "localConsistencyMapSha256": consistency_sha256,
        "assignmentUncertaintyStatus": "operational_non_calibrated",
        "assignmentMapReference": "nearest_population_centroid_before_spatial_median_smoothing",
        "assignmentSoftmaxTemperature": float(temperature),
        "localConsistencyStatus": "spatial_neighborhood_consistency_not_test_retest_stability",
        "coreDistanceMethod": core_distance_method,
        "preview": preview_path or "",
        "descriptorMap": str(artifact["descriptorMap"]),
        "descriptorMapSha256": str(artifact["descriptorMapSha256"]),
        "descriptorParameterHash": str(artifact["descriptorParameterHash"]),
        "inputHash": str(artifact["inputHash"]),
        "sequences": "|".join(str(value) for value in artifact["sequences"]),
        "usedChannels": "|".join(str(value) for value in artifact["sequences"]),
        "droppedChannels": "",
        "channelAdapter": "physical_coordinate_grid_resample" if artifact["geometryAdapters"] else "identity",
        "geometryAdapters": "|".join(str(value) for value in artifact["geometryAdapters"]),
        "referenceGridChannel": str(artifact["sequences"][0]),
        "gridAlignment": "physical_coordinate_grid_resample" if artifact["geometryAdapters"] else "identity",
        "registrationPerformed": False,
        "intensityScalingPolicy": "per_channel_own_roi_zscore_then_population_descriptor_zscore",
        "roiStrategy": str(fusion_meta["roiStrategy"]),
        "roiLabels": "|".join(str(label) for label in artifact["roiLabels"]),
        "fusionRoiElements": int(fusion_meta["fusionRoiElements"]),
        "minimumFusionRoiElements": int(fusion_meta["minimumFusionRoiElements"]),
        "minimumPairwiseDice": float(fusion_meta["minimumPairwiseDice"]),
        "allChannelMasksIdentical": bool(fusion_meta["allChannelMasksIdentical"]),
        "sourceSpatialDimension": int(artifact["sourceSpatialDimension"]),
        "effectiveSpatialDimension": effective_dimension,
        "spatialDimension": effective_dimension,
        "spatialAdapter": str(artifact["spatialAdapter"]["spatialAdapter"]),
        "force2DDimension": artifact["spatialAdapter"].get("force2DDimension"),
        "singletonSitkAxis": artifact["spatialAdapter"].get("singletonSitkAxis"),
        "physicalSpacingKnown": physical_spacing_known,
        "physicalSpacingProvenance": json.dumps(
            artifact.get("physicalSpacingProvenance", []), ensure_ascii=False
        ),
        "sourceFormats": json.dumps(artifact.get("sourceFormats", []), ensure_ascii=False),
        "physicalMeasureUnit": (
            ("mm2" if effective_dimension == 2 else "mm3")
            if physical_spacing_known
            else ("pixel2" if effective_dimension == 2 else "voxel_count")
        ),
        "physicalElementMeasure": physical_element_measure,
        "effectiveSpacing": json.dumps(tuple(artifact["effectiveSpacing"])),
        "effectiveSpacingUnit": "mm" if physical_spacing_known else "unverified_header_unit",
        "geometryNumpyAxisSpacing": json.dumps(tuple(artifact["geometryNumpySpacing"])),
        "numpyAxisSpacing": json.dumps(tuple(artifact["numpySpacing"])),
        "analysisSpacingUnit": "mm" if physical_spacing_known else "pixel",
        "localFeatureSigmaMm": 1.0 if physical_spacing_known else None,
        "localFeatureSigmaPixels": json.dumps(tuple(artifact["filterSigmaPixels"])),
        "gradientUnit": "per_mm" if physical_spacing_known else "per_pixel",
        "smoothingRadiusMm": 1.0 if physical_spacing_known else None,
        "smoothingRadiusPixels": 1.0 if not physical_spacing_known else None,
        "smoothingKernelPixels": json.dumps(tuple(artifact["smoothingKernelPixels"])),
        "roiElements": roi_elements,
        "roiVoxels": roi_elements if effective_dimension == 3 else 0,
        "roiPixels": roi_elements if effective_dimension == 2 else 0,
        "habitatK": int(habitat_count),
        "clusterElementCountsBeforeSmoothing": json.dumps(raw_cluster_counts, sort_keys=True),
        "clusterElementCountsAfterSmoothing": json.dumps(smoothed_cluster_counts, sort_keys=True),
        "featurePrefix": feature_prefix,
        "computeBackend": compute_backend,
    }
    return feature_row, diagnostics


def build_real_habitat_for_patient(
    row: pd.Series,
    habitat_dir: Path,
    habitat_count: int,
    feature_prefix: str = "habitat",
    map_suffix: str = "",
    sequence_filter: Optional[Callable[[object], bool]] = None,
    title_suffix: str = "",
) -> Tuple[Dict[str, object], Dict[str, object]]:
    np, sitk = import_imaging_stack()
    patient_id = str(row[ID_COLUMN])
    all_entries = channel_entries_from_row(row)
    entries = list(all_entries)
    if sequence_filter:
        entries = [entry for entry in entries if sequence_filter(entry)]
    if not entries:
        raise PipelineInputError(f"没有可用于生境分区的 image/mask 通道：{patient_id}")

    sequences = [str(entry["channel_id"]) for entry in entries]
    dropped_sequences = [str(entry["channel_id"]) for entry in all_entries if entry not in entries]
    reference_image = sitk.ReadImage(str(entries[0]["image_path"]))
    source_spatial_dimension = int(reference_image.GetDimension())
    if source_spatial_dimension not in {2, 3}:
        raise PipelineInputError(f"生境分区只支持预处理后的 2D/3D 标量通道：{patient_id}")

    aligned_images = []
    masks = []
    geometry_adapters = []
    roi_labels = set()
    roi_labels_by_channel = {}
    roi_label_selection_by_channel = {}
    explicit_roi_labels = False
    spatial_adapter = None
    spatial_adapters_by_channel = {}
    for entry in entries:
        sequence = str(entry["channel_id"])
        image = sitk.ReadImage(str(entry["image_path"]))
        mask = sitk.ReadImage(str(entry["mask_path"]))
        if int(image.GetDimension()) != source_spatial_dimension or int(mask.GetDimension()) != source_spatial_dimension:
            raise PipelineInputError(f"生境通道空间维度不一致：{patient_id}/{sequence}")
        if not same_geometry(image, reference_image):
            image = resample_to_reference(sitk, image, reference_image, sitk.sitkBSpline)
            geometry_adapters.append(f"{sequence}:image_grid_resample_to_reference")
        if not same_geometry(mask, reference_image):
            mask = resample_to_reference(sitk, mask, reference_image, sitk.sitkNearestNeighbor)
            geometry_adapters.append(f"{sequence}:mask_grid_resample_to_reference")
        array = sitk.GetArrayFromImage(image).astype("float32")
        channel_mask, selected_labels = selected_roi_mask(np, sitk, mask, entry)
        if array.shape != channel_mask.shape:
            raise PipelineInputError(f"生境分区发现 image/mask 数组维度不一致：{patient_id}/{sequence}")
        try:
            image_adapter = resolve_channel_spatial_adapter(entry, image.GetSize(), array.shape)
            mask_adapter = resolve_channel_spatial_adapter(entry, mask.GetSize(), channel_mask.shape)
        except ImagingProfileError as exc:
            raise PipelineInputError(f"生境空间适配声明无效：{patient_id}/{sequence}。{exc}") from exc
        adapter_signature = (
            int(image_adapter["sourceSpatialDimension"]),
            int(image_adapter["effectiveSpatialDimension"]),
            bool(image_adapter["force2D"]),
            image_adapter.get("force2DDimension"),
            image_adapter.get("singletonSitkAxis"),
        )
        mask_signature = (
            int(mask_adapter["sourceSpatialDimension"]),
            int(mask_adapter["effectiveSpatialDimension"]),
            bool(mask_adapter["force2D"]),
            mask_adapter.get("force2DDimension"),
            mask_adapter.get("singletonSitkAxis"),
        )
        if mask_signature != adapter_signature:
            raise PipelineInputError(f"生境 Image/Mask 空间适配不一致：{patient_id}/{sequence}")
        if spatial_adapter is None:
            spatial_adapter = dict(image_adapter)
        else:
            reference_signature = (
                int(spatial_adapter["sourceSpatialDimension"]),
                int(spatial_adapter["effectiveSpatialDimension"]),
                bool(spatial_adapter["force2D"]),
                spatial_adapter.get("force2DDimension"),
                spatial_adapter.get("singletonSitkAxis"),
            )
            if adapter_signature != reference_signature:
                raise PipelineInputError(
                    f"生境多通道空间适配轴不一致：{patient_id}/{sequence}。"
                    "所有通道必须是同一 2D 平面或同一 3D 网格。"
                )
        if bool(image_adapter["force2D"]):
            squeeze_axis = int(image_adapter["force2DDimension"])
            array = np.squeeze(array, axis=squeeze_axis)
            channel_mask = np.squeeze(channel_mask, axis=squeeze_axis)
            if array.ndim != 2 or min(int(value) for value in array.shape) <= 1:
                raise PipelineInputError(
                    f"生境伪 2D 适配生成退化平面：{patient_id}/{sequence}/shape={array.shape}"
                )
        spatial_adapters_by_channel[sequence] = image_adapter
        masks.append(channel_mask)
        aligned_images.append((sequence, array, channel_mask))
        roi_labels.update(selected_labels)
        has_explicit_labels = bool(entry.get("roi_labels"))
        explicit_roi_labels = explicit_roi_labels or has_explicit_labels
        roi_labels_by_channel[sequence] = selected_labels
        roi_label_selection_by_channel[sequence] = "planned_labels" if has_explicit_labels else "all_positive_labels"

    if spatial_adapter is None:
        raise PipelineInputError(f"生境没有可验证的空间通道：{patient_id}")
    effective_spatial_dimension = int(spatial_adapter["effectiveSpatialDimension"])
    source_spacing = tuple(float(item) for item in reference_image.GetSpacing())
    if effective_spatial_dimension == 2 and bool(spatial_adapter["force2D"]):
        singleton_sitk_axis = int(spatial_adapter["singletonSitkAxis"])
        effective_spacing = tuple(
            value for index, value in enumerate(source_spacing) if index != singleton_sitk_axis
        )
    else:
        effective_spacing = source_spacing
    if len(effective_spacing) != effective_spatial_dimension or any(
        (not math.isfinite(value) or value <= 0) for value in effective_spacing
    ):
        raise PipelineInputError(
            f"Habitat 物理 spacing 与有效空间维度不一致：{patient_id}/"
            f"spacing={effective_spacing}, dimension={effective_spatial_dimension}"
        )
    spacing_contract = _physical_spacing_contract(entries)
    geometry_numpy_spacing = tuple(reversed(effective_spacing))
    numpy_spacing = (
        geometry_numpy_spacing
        if bool(spacing_contract["known"])
        else tuple(1.0 for _ in range(effective_spatial_dimension))
    )
    filter_sigma_pixels, smoothing_kernel_pixels = _physical_filter_parameters(numpy_spacing)
    mask_array, fusion_meta = build_shared_roi(
        np,
        patient_id,
        sequences,
        masks,
        habitat_count,
        spatial_dimension=effective_spatial_dimension,
    )

    channel_arrays = []
    for sequence, array, channel_mask in aligned_images:
        values = array[channel_mask].astype("float32")
        finite_values = values[np.isfinite(values)]
        if finite_values.size == 0:
            raise PipelineInputError(f"生境分区通道 ROI 不含有限强度值：{patient_id}/{sequence}")
        mean = float(finite_values.mean())
        std = float(finite_values.std())
        if std <= 1e-8 or not np.isfinite(std):
            std = 1.0
        normalized = (array - mean) / std
        normalized[~np.isfinite(normalized)] = 0.0
        channel_arrays.append((sequence, normalized.astype("float32"), values))

    feature_matrix = local_habitat_feature_matrix(
        np,
        channel_arrays,
        mask_array,
        numpy_spacing,
    )
    labels_flat, _ = fit_habitat_labels(np, feature_matrix, habitat_count)
    raw_cluster_counts = validate_habitat_partition(np, labels_flat, habitat_count, "聚类后")
    labels_array = np.zeros(mask_array.shape, dtype="uint8")
    labels_array[mask_array] = labels_flat
    labels_array = smooth_habitat_labels(np, labels_array, mask_array, numpy_spacing)
    smoothed_cluster_counts = validate_habitat_partition(
        np,
        labels_array[mask_array],
        habitat_count,
        "平滑后",
    )

    maps_dir = habitat_dir / "maps"
    figures_dir = habitat_dir / "figures"
    maps_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    map_stem = habitat_storage_stem(patient_id, map_suffix)
    map_path = owned_habitat_path(maps_dir, f"{map_stem}_habitat.nii.gz")
    labels_for_write = labels_array
    if bool(spatial_adapter["force2D"]):
        labels_for_write = np.expand_dims(
            labels_array,
            axis=int(spatial_adapter["force2DDimension"]),
        )
    map_image = sitk.GetImageFromArray(labels_for_write)
    if tuple(int(value) for value in map_image.GetSize()) != tuple(int(value) for value in reference_image.GetSize()):
        raise PipelineInputError(
            f"Habitat 标签图恢复后的几何尺寸不一致：{patient_id}/"
            f"map={map_image.GetSize()}, reference={reference_image.GetSize()}"
        )
    map_image.CopyInformation(reference_image)
    map_image = sitk.Cast(map_image, sitk.sitkUInt8)
    sitk.WriteImage(map_image, str(map_path), True)
    try:
        map_size_bytes = int(map_path.stat().st_size)
        map_sha256 = sha256_file(map_path)
    except OSError as exc:
        raise PipelineInputError(f"Habitat 标签图写出后无法读取：{map_path}") from exc
    if map_size_bytes <= 0:
        raise PipelineInputError(f"Habitat 标签图写出后为空：{map_path}")

    preview_target = owned_habitat_path(figures_dir, f"{map_stem}_habitat_preview.png")
    preview_path = save_habitat_preview(
        np,
        channel_arrays[0][1],
        mask_array,
        labels_array,
        preview_target,
        f"{patient_id} habitat regions {title_suffix}".strip(),
    )
    if not preview_path and preview_target.exists():
        preview_path = str(preview_target)

    roi_elements = int(mask_array.sum())
    physical_spacing_known = bool(spacing_contract["known"])
    physical_element_measure = (
        float(np.prod(effective_spacing)) if physical_spacing_known else None
    )
    feature_row: Dict[str, object] = {ID_COLUMN: patient_id}
    diagnostics = {
        "habitatMap": str(map_path),
        "habitatMapSha256": map_sha256,
        "habitatMapSizeBytes": map_size_bytes,
        "preview": preview_path or "",
        "sequences": "|".join(sequences),
        "usedChannels": "|".join(sequences),
        "droppedChannels": "|".join(dropped_sequences),
        "channelAdapter": "physical_coordinate_grid_resample" if geometry_adapters else "identity",
        "geometryAdapters": "|".join(geometry_adapters),
        "referenceGridChannel": sequences[0],
        "gridAlignment": "physical_coordinate_grid_resample" if geometry_adapters else "identity",
        "registrationPerformed": False,
        "intensityScalingPolicy": "per_channel_own_roi_zscore",
        "roiStrategy": str(fusion_meta["roiStrategy"]),
        "roiLabelPolicy": (
            "per_channel_planned_labels_collapsed_to_whole_roi"
            if explicit_roi_labels
            else "per_channel_positive_labels_collapsed_to_whole_roi"
        ),
        "roiLabelSelectionByChannel": json.dumps(
            roi_label_selection_by_channel, ensure_ascii=False, sort_keys=True
        ),
        "roiLabelsByChannel": json.dumps(roi_labels_by_channel, ensure_ascii=False, sort_keys=True),
        "roiLabels": "|".join(str(label) for label in sorted(roi_labels)),
        "fusionRoiElements": int(fusion_meta["fusionRoiElements"]),
        "minimumFusionRoiElements": int(fusion_meta["minimumFusionRoiElements"]),
        "channelRoiElements": json.dumps(fusion_meta["channelRoiElements"], ensure_ascii=False),
        "channelOverlapWithFusion": json.dumps(fusion_meta["channelOverlapWithFusion"], ensure_ascii=False),
        "pairwiseRoiOverlap": json.dumps(fusion_meta["pairwiseRoiOverlap"], ensure_ascii=False),
        "minimumPairwiseDice": float(fusion_meta["minimumPairwiseDice"]),
        "allChannelMasksIdentical": bool(fusion_meta["allChannelMasksIdentical"]),
        "sourceSpatialDimension": source_spatial_dimension,
        "effectiveSpatialDimension": effective_spatial_dimension,
        "spatialDimension": effective_spatial_dimension,
        "spatialAdapter": str(spatial_adapter["spatialAdapter"]),
        "force2DDimension": spatial_adapter.get("force2DDimension"),
        "singletonSitkAxis": spatial_adapter.get("singletonSitkAxis"),
        "spatialAdaptersByChannel": json.dumps(spatial_adapters_by_channel, ensure_ascii=False, sort_keys=True),
        "physicalSpacingKnown": physical_spacing_known,
        "physicalSpacingProvenance": json.dumps(
            spacing_contract["provenance"], ensure_ascii=False
        ),
        "sourceFormats": json.dumps(spacing_contract["sourceFormats"], ensure_ascii=False),
        "physicalMeasureUnit": (
            ("mm2" if effective_spatial_dimension == 2 else "mm3")
            if physical_spacing_known
            else ("pixel2" if effective_spatial_dimension == 2 else "voxel_count")
        ),
        "physicalElementMeasure": physical_element_measure,
        "effectiveSpacing": json.dumps(effective_spacing),
        "effectiveSpacingUnit": "mm" if physical_spacing_known else "unverified_header_unit",
        "geometryNumpyAxisSpacing": json.dumps(geometry_numpy_spacing),
        "numpyAxisSpacing": json.dumps(numpy_spacing),
        "analysisSpacingUnit": "mm" if physical_spacing_known else "pixel",
        "localFeatureSigmaMm": 1.0 if physical_spacing_known else None,
        "localFeatureSigmaPixels": json.dumps(filter_sigma_pixels),
        "gradientUnit": "per_mm" if physical_spacing_known else "per_pixel",
        "smoothingRadiusMm": 1.0 if physical_spacing_known else None,
        "smoothingRadiusPixels": 1.0 if not physical_spacing_known else None,
        "smoothingKernelPixels": json.dumps(smoothing_kernel_pixels),
        "roiElements": roi_elements,
        "roiVoxels": roi_elements if effective_spatial_dimension == 3 else 0,
        "roiPixels": roi_elements if effective_spatial_dimension == 2 else 0,
        "habitatK": int(habitat_count),
        "clusterElementCountsBeforeSmoothing": json.dumps(raw_cluster_counts, sort_keys=True),
        "clusterElementCountsAfterSmoothing": json.dumps(smoothed_cluster_counts, sort_keys=True),
        "clusterVoxelCountsBeforeSmoothing": (
            json.dumps(raw_cluster_counts, sort_keys=True) if effective_spatial_dimension == 3 else "{}"
        ),
        "clusterVoxelCountsAfterSmoothing": (
            json.dumps(smoothed_cluster_counts, sort_keys=True) if effective_spatial_dimension == 3 else "{}"
        ),
        "clusterPixelCountsBeforeSmoothing": (
            json.dumps(raw_cluster_counts, sort_keys=True) if effective_spatial_dimension == 2 else "{}"
        ),
        "clusterPixelCountsAfterSmoothing": (
            json.dumps(smoothed_cluster_counts, sort_keys=True) if effective_spatial_dimension == 2 else "{}"
        ),
        "featurePrefix": safe_token(feature_prefix),
    }
    feature_prefix = safe_token(feature_prefix)
    for habitat_label in range(1, habitat_count + 1):
        habitat_mask = labels_array == habitat_label
        voxel_count = int(habitat_mask.sum())
        prefix = f"{feature_prefix}_h{habitat_label}"
        feature_row[f"{prefix}_volume_ratio"] = float(voxel_count / max(1, roi_elements))
        feature_row[f"{prefix}_element_count"] = voxel_count
        feature_row[f"{prefix}_voxel_count"] = voxel_count if effective_spatial_dimension == 3 else 0
        feature_row[f"{prefix}_pixel_count"] = voxel_count if effective_spatial_dimension == 2 else 0
        feature_row[f"{prefix}_volume_mm3"] = (
            float(voxel_count * physical_element_measure)
            if effective_spatial_dimension == 3 and physical_element_measure is not None
            else (float("nan") if effective_spatial_dimension == 3 else 0.0)
        )
        feature_row[f"{prefix}_area_mm2"] = (
            float(voxel_count * physical_element_measure)
            if effective_spatial_dimension == 2 and physical_element_measure is not None
            else (float("nan") if effective_spatial_dimension == 2 else 0.0)
        )
        all_channel_values = np.concatenate([array[habitat_mask] for _, array, _ in channel_arrays])
        feature_row[f"{prefix}_mean_intensity"] = float(all_channel_values.mean()) if all_channel_values.size else 0.0
        feature_row[f"{prefix}_std_intensity"] = float(all_channel_values.std()) if all_channel_values.size else 0.0
        feature_row[f"{prefix}_texture_entropy"] = entropy_from_values(np, all_channel_values)
        feature_row[f"{prefix}_boundary_contact"] = boundary_contact_ratio(np, labels_array, habitat_label)
        for sequence, array, _ in channel_arrays:
            values = array[habitat_mask]
            sequence_key = sequence.replace(" ", "_")
            feature_row[f"{prefix}_{sequence_key}_mean"] = float(values.mean()) if values.size else 0.0
            feature_row[f"{prefix}_{sequence_key}_std"] = float(values.std()) if values.size else 0.0
    return feature_row, diagnostics


def write_habitat_run_files(
    output_dir: Path,
    mode: str,
    habitat_counts: List[int],
    map_index: pd.DataFrame,
    note: str,
    selected_habitat_count: Optional[int] = None,
    active_run: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    habitat_dir = output_dir / "habitat"
    created_at = datetime.now().isoformat(timespec="seconds")
    map_index_path = habitat_dir / "habitat_map_index.csv"
    map_index_path.parent.mkdir(parents=True, exist_ok=True)
    map_index.to_csv(map_index_path, index=False, encoding="utf-8-sig")

    selected_count = int(
        selected_habitat_count
        if selected_habitat_count is not None
        else (habitat_counts[-1] if habitat_counts else DEFAULT_HABITAT_COUNT)
    )
    config = {
        "schema": "huangsir.radiomics.habitat_backend_config.v2",
        "createdAt": created_at,
        "mode": mode,
        "modeLabel": HABITAT_MODES.get(mode, {}).get("label", mode),
        "habitatCounts": habitat_counts,
        "habitatCount": selected_count,
        "selectedHabitatCount": selected_count,
        "segmentationStrategy": (
            "versioned_population_descriptor_kmeans"
            if active_run is not None
            else "local_radiomics_descriptor_kmeans"
        ),
        "mapIndex": str(map_index_path),
        "notes": note,
    }
    request = {
        "schema": "huangsir.radiomics.habitat_request.v2",
        "action": mode,
        "status": "completed",
        "createdAt": created_at,
        "mapIndex": "habitat/habitat_map_index.csv",
        "habitatCounts": habitat_counts,
        "habitatCount": selected_count,
        "selectedHabitatCount": selected_count,
    }
    config_path = habitat_dir / "habitat_backend_config.json"
    request_path = output_dir / "habitat_request.json"
    write_json(config_path, config)
    write_json(request_path, request)
    active_path = habitat_dir / "active_run.json"
    if active_run is not None:
        atomic_write_json(active_path, active_run)
    return {
        "configPath": str(config_path),
        "requestPath": str(request_path),
        "mapIndexPath": str(map_index_path),
        "activeRunPath": str(active_path) if active_run is not None else "",
    }


def merge_feature_rows(feature_sets: List[pd.DataFrame]) -> pd.DataFrame:
    if not feature_sets:
        return pd.DataFrame(columns=[ID_COLUMN])
    result = feature_sets[0]
    for table in feature_sets[1:]:
        result = result.merge(table, on=ID_COLUMN, how="outer")
    return result


def pipe_separated_values(table: pd.DataFrame, column: str) -> List[str]:
    values = table.get(column, pd.Series(dtype=str)).astype(str)
    return sorted({item for value in values for item in value.split("|") if item})


def distinct_values(table: pd.DataFrame, column: str) -> List[str]:
    return sorted(set(table.get(column, pd.Series(dtype=str)).astype(str)) - {""})


def _build_habitat_patient_worker(payload: Dict[str, object]):
    """Spawn-safe dispatcher for versioned and exploratory Habitat jobs."""

    _limit_native_worker_threads()
    jobs = payload.get("jobs")
    if not isinstance(jobs, list) or not jobs:
        jobs = [payload]
    results = []
    for job in jobs:
        job_payload = dict(job)
        job_type = str(job_payload.get("jobType", "legacy") or "legacy")
        if job_type == "descriptor":
            results.append(
                prepare_habitat_descriptor_artifact(
                    pd.Series(dict(job_payload["row"])),
                    Path(str(job_payload["descriptorDir"])),
                    minimum_habitat_count=int(job_payload["minimumHabitatCount"]),
                    run_id=str(job_payload["runId"]),
                )
            )
            continue
        if job_type == "versioned_assignment":
            results.append(
                build_versioned_habitat_for_patient(
                    dict(job_payload["artifact"]),
                    Path(str(job_payload["kDir"])),
                    int(job_payload["habitatCount"]),
                    job_payload["scalerMean"],
                    job_payload["scalerScale"],
                    job_payload["centers"],
                    str(job_payload["backend"]),
                )
            )
            continue
        if job_type != "legacy":
            raise PipelineInputError("未知 Habitat worker 任务类型：%s" % job_type)
        timepoint_prefix = str(job_payload.get("timepointPrefix", "") or "")
        results.append(
            build_real_habitat_for_patient(
                pd.Series(dict(job_payload["row"])),
                Path(str(job_payload["habitatDir"])),
                int(job_payload["habitatCount"]),
                feature_prefix=str(job_payload["featurePrefix"]),
                map_suffix=str(job_payload["mapSuffix"]),
                sequence_filter=(
                    timepoint_filter(timepoint_prefix) if timepoint_prefix else None
                ),
                title_suffix=str(job_payload.get("titleSuffix", "") or ""),
            )
        )
    return results


def _abort_process_pool(
    executor: object,
    futures: object,
    join_timeout_seconds: float = 5.0,
    owned_processes: Optional[object] = None,
) -> None:
    """Stop only workers whose ownership can be proven by this executor.

    Process start time is not an ownership boundary: another pool may start a
    child concurrently.  Never infer ownership from an ``active_children()``
    delta.  A wrapper that hides both the executor registry and an explicitly
    captured process list is handled conservatively without killing children.
    """

    for future in list(futures):
        try:
            future.cancel()
        except Exception:  # noqa: BLE001
            pass
    processes = []
    seen_processes = set()
    candidates = list((getattr(executor, "_processes", {}) or {}).values())
    candidates.extend(list(owned_processes or []))
    for process in candidates:
        pid = getattr(process, "pid", None)
        identity = ("pid", int(pid)) if isinstance(pid, int) and pid > 0 else ("object", id(process))
        if identity in seen_processes:
            continue
        seen_processes.add(identity)
        processes.append(process)
    if not processes:
        try:
            executor.shutdown(wait=False)
        except Exception:  # noqa: BLE001
            pass
        return
    for process in processes:
        try:
            if process.is_alive():
                process.terminate()
        except Exception:  # noqa: BLE001
            pass
    for process in processes:
        try:
            if process.is_alive():
                kill = getattr(process, "kill", None)
                if callable(kill):
                    kill()
                else:
                    process.terminate()
        except Exception:  # noqa: BLE001
            pass
    # Blocking shutdown is required after owned workers stop so Python 3.7's
    # manager and queue feeder threads can consume sentinels and close handles.
    try:
        executor.shutdown(wait=True)
    except Exception:  # noqa: BLE001
        pass
    deadline = time.monotonic() + max(0.1, float(join_timeout_seconds))
    for process in processes:
        try:
            process.join(max(0.0, deadline - time.monotonic()))
        except Exception:  # noqa: BLE001
            pass


def _run_habitat_patient_jobs(
    payloads: List[Dict[str, object]],
    worker_count: int,
    progress_callback: Optional[ProgressCallback],
    task_timeout_seconds: Optional[object] = None,
    force_process_isolation: bool = False,
) -> List[List[object]]:
    """Run independent jobs and return them in queue/K/timepoint order."""

    total = sum(
        len(payload.get("jobs", [])) if isinstance(payload.get("jobs"), list) else 1
        for payload in payloads
    )
    if payloads and int(worker_count) < 1:
        raise PipelineInputError(
            "当前可用内存不足以安全启动一个 Habitat worker；请释放内存后重试。"
        )
    if (len(payloads) <= 1 or worker_count <= 1) and not force_process_isolation:
        results = []
        completed = 0
        for payload in payloads:
            results.append(_build_habitat_patient_worker(payload))
            completed += len(results[-1])
            if progress_callback:
                progress_callback(completed, total, "生境批次计算")
        return results

    indexed_results: Dict[int, List[object]] = {}
    futures: Dict[object, Tuple[int, float]] = {}
    timeout_seconds = resolve_habitat_task_timeout(task_timeout_seconds)
    effective_workers = max(1, min(int(worker_count), len(payloads)))
    owned_processes = []
    owned_process_ids = set()
    try:
        executor = concurrent.futures.ProcessPoolExecutor(max_workers=effective_workers)
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("无法启动生境并行进程池：%s" % exc) from exc

    next_index = 0

    def remember_owned_processes() -> None:
        candidates = list((getattr(executor, "_processes", {}) or {}).values())
        for process in candidates:
            pid = getattr(process, "pid", None)
            identity = ("pid", int(pid)) if isinstance(pid, int) and pid > 0 else ("object", id(process))
            if identity not in owned_process_ids:
                owned_process_ids.add(identity)
                owned_processes.append(process)

    def submit_one(index: int) -> None:
        try:
            future = executor.submit(_build_habitat_patient_worker, payloads[index])
        except Exception as exc:  # noqa: BLE001
            remember_owned_processes()
            raise PipelineInputError("生境患者任务提交失败：%s" % exc) from exc
        remember_owned_processes()
        futures[future] = (index, time.monotonic())

    try:
        completed = 0
        while next_index < len(payloads) and len(futures) < effective_workers:
            submit_one(next_index)
            next_index += 1
        while futures:
            now = time.monotonic()
            if any(
                now - started_at >= timeout_seconds
                for _, started_at in futures.values()
            ):
                raise PipelineInputError(
                    "生境患者任务超过 %.1f 秒，已终止本次并行进程池。"
                    % timeout_seconds
                )
            remaining = min(
                timeout_seconds - (now - started_at)
                for _, started_at in futures.values()
            )
            done, _ = concurrent.futures.wait(
                list(futures),
                timeout=max(0.001, min(0.25, remaining)),
                return_when=concurrent.futures.FIRST_COMPLETED,
            )
            if not done:
                continue
            for future in sorted(done, key=lambda item: futures[item][0]):
                index, _ = futures.pop(future)
                result = future.result()
                indexed_results[index] = result
                completed += len(result)
                if progress_callback:
                    progress_callback(completed, total, "生境批次计算")
                if next_index < len(payloads):
                    submit_one(next_index)
                    next_index += 1
    except BaseException as exc:  # noqa: BLE001
        remember_owned_processes()
        _abort_process_pool(
            executor,
            futures,
            owned_processes=owned_processes,
        )
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        if isinstance(exc, PipelineInputError):
            raise
        raise PipelineInputError("并行生境特征提取失败：%s" % exc) from exc
    else:
        executor.shutdown(wait=True)
    return [indexed_results[index] for index in range(len(payloads))]


def _persist_habitat_cohort_split(
    split_table: Optional[pd.DataFrame],
    run_dir: Path,
    habitat_dir: Path,
) -> Dict[str, object]:
    compatibility_path = habitat_dir / "habitat_cohort_split.csv"
    if split_table is None:
        if compatibility_path.exists():
            try:
                compatibility_path.unlink()
            except OSError as exc:
                raise PipelineInputError(
                    "无法移除上一轮已失效的 Habitat cohort split：%s" % compatibility_path
                ) from exc
        return {
            "cohortSplit": "",
            "cohortSplitSha256": "",
            "cohortSplitCompatibility": "",
        }
    required = {ID_COLUMN, "cohort_role"}
    if not required.issubset(split_table.columns):
        raise PipelineInputError("Habitat cohort split 必须包含 ID/cohort_role。")
    working = split_table[[ID_COLUMN, "cohort_role"]].copy()
    working[ID_COLUMN] = normalize_id_series(working[ID_COLUMN])
    require_unique_patient_ids(working, "Habitat cohort split")
    roles = set(working["cohort_role"].astype(str).str.strip().str.casefold())
    if roles != {"development", "test"}:
        raise PipelineInputError("Habitat cohort split 必须同时且仅包含 development/test。")
    run_path = run_dir / "habitat_cohort_split.csv"
    working.to_csv(run_path, index=False, encoding="utf-8-sig")
    working.to_csv(compatibility_path, index=False, encoding="utf-8-sig")
    run_hash = sha256_file(run_path)
    compatibility_hash = sha256_file(compatibility_path)
    if run_hash != compatibility_hash:
        raise PipelineInputError("Habitat cohort split 兼容副本哈希不一致。")
    return {
        "cohortSplit": str(run_path),
        "cohortSplitSha256": run_hash,
        "cohortSplitCompatibility": str(compatibility_path),
    }


def build_single_timepoint_habitat_features(
    queue: pd.DataFrame,
    output_dir: Path,
    habitat_counts: List[int],
    selected_habitat_count: int = DEFAULT_HABITAT_COUNT,
    compute_backend: str = "cpu",
    classification_target: str = "",
    split_test_fraction: float = 0.25,
    split_random_seed: int = 42,
    progress_callback: Optional[ProgressCallback] = None,
    parallel_workers: Optional[object] = None,
    fast_mode: bool = False,
    parallel_task_timeout_seconds: Optional[object] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    habitat_dir = output_dir / "habitat"
    habitat_dir.mkdir(parents=True, exist_ok=True)
    selected_count = _strict_habitat_count(selected_habitat_count)
    counts = parse_habitat_counts(habitat_counts, None)
    if selected_count not in counts:
        counts = sorted(set(counts + [selected_count]))
    unsupported_counts = [count for count in counts if count < 2 or count > 7]
    if unsupported_counts:
        raise PipelineInputError(
            "单时间点 Habitat 版本化重组仅支持 K=2-7：%s" % unsupported_counts
        )
    if queue.empty:
        raise PipelineInputError("单时间点 Habitat 队列为空。")
    validate_habitat_output_keys(queue, ["K%d" % count for count in counts])
    backend_meta = resolve_habitat_compute_backend(compute_backend)
    backend_used = str(backend_meta["used"])

    created_at = datetime.now().isoformat(timespec="seconds")
    run_id = datetime.now().strftime("%Y%m%dT%H%M%S%f") + "_" + uuid.uuid4().hex[:10]
    # Immutable histories live outside the checkpoint-owned ``habitat``
    # compatibility directory, so a new run never deletes an older version.
    versions_root = output_dir / HABITAT_VERSION_DIRECTORY
    versions_root.mkdir(parents=True, exist_ok=True)
    try:
        inspect_path_no_reparse(versions_root, root_value=output_dir)
    except UnsafePathError as exc:
        raise PipelineInputError("Habitat 版本目录包含链接或 junction，拒绝写入：%s" % exc) from exc
    run_dir = versions_root / run_id
    run_dir.mkdir(parents=False, exist_ok=False)
    try:
        inspect_path_no_reparse(run_dir, root_value=versions_root)
    except UnsafePathError as exc:
        raise PipelineInputError("Habitat 运行目录不安全，拒绝写入：%s" % exc) from exc
    descriptor_dir = run_dir / "feature_maps"
    descriptor_dir.mkdir(parents=False, exist_ok=False)

    parallelism = habitat_parallelism_contract(
        len(queue),
        value=parallel_workers,
        fast_mode=fast_mode,
        timeout_value=parallel_task_timeout_seconds,
    )
    worker_count = int(parallelism["effectiveWorkerCount"])
    if worker_count < 1:
        raise PipelineInputError(
            "当前可用内存不足以安全启动一个 Habitat worker；请释放内存后重试。"
        )
    total_work = (
        int(len(queue))
        + int(len(counts))
        + int(len(queue)) * int(len(counts))
    )
    descriptor_payloads = [
        {
            "patientId": str(row[ID_COLUMN]),
            "jobs": [
                {
                    "jobType": "descriptor",
                    "row": row.to_dict(),
                    "descriptorDir": str(descriptor_dir),
                    "minimumHabitatCount": max(counts),
                    "runId": run_id,
                }
            ],
        }
        for _, row in queue.iterrows()
    ]
    if progress_callback:
        progress_callback(0, total_work, "准备 Habitat 描述符批次")

    def descriptor_progress(completed: int, _total: int, _name: str) -> None:
        if progress_callback:
            progress_callback(completed, total_work, "计算患者 Habitat 描述符")

    descriptor_results = _run_habitat_patient_jobs(
        descriptor_payloads,
        worker_count,
        descriptor_progress if progress_callback else None,
        task_timeout_seconds=parallelism["taskTimeoutSeconds"],
    )
    artifacts = [patient_results[0] for patient_results in descriptor_results]
    descriptor_index_rows = []
    for artifact in artifacts:
        descriptor_index_rows.append(
            {
                ID_COLUMN: artifact[ID_COLUMN],
                "runId": run_id,
                "descriptorMap": artifact["descriptorMap"],
                "descriptorManifest": artifact["descriptorManifest"],
                "descriptorMapSha256": artifact["descriptorMapSha256"],
                "descriptorParameterHash": artifact["descriptorParameterHash"],
                "inputHash": artifact["inputHash"],
                "status": "completed",
                "automaticReuse": False,
            }
        )
    descriptor_index = pd.DataFrame(descriptor_index_rows)
    descriptor_index_path = run_dir / "descriptor_map_index.csv"
    descriptor_index.to_csv(descriptor_index_path, index=False, encoding="utf-8-sig")
    # Compatibility pointer always represents the latest explicitly completed run.
    descriptor_index.to_csv(habitat_dir / "descriptor_map_index.csv", index=False, encoding="utf-8-sig")

    np, _sitk = import_imaging_stack()
    target = str(
        classification_target
        or queue.attrs.get("habitatClassificationTarget", "")
        or ""
    ).strip()
    development_ids, split_meta, split_table = _development_split(
        queue,
        classification_target=target,
        test_fraction=split_test_fraction,
        random_seed=split_random_seed,
    )
    split_artifacts = _persist_habitat_cohort_split(split_table, run_dir, habitat_dir)
    split_meta.update(split_artifacts)
    population_matrix, patient_sample_counts, patient_sampling_meta = _balanced_population_matrix(
        np, artifacts, development_ids
    )
    scaler_mean = population_matrix.mean(axis=0).astype("float32")
    scaler_scale = population_matrix.std(axis=0).astype("float32")
    scaler_scale[~np.isfinite(scaler_scale) | (scaler_scale <= 1e-8)] = 1.0
    standardized_population = (population_matrix - scaler_mean) / scaler_scale

    feature_tables = []
    feature_paths = {}
    centroid_paths = {}
    diagnostics_rows = []
    selected_table = None
    assignment_specs = []
    for fit_index, habitat_count in enumerate(counts):
        k_dir = run_dir / ("k_%d" % int(habitat_count))
        centroid_dir = k_dir / "centroids"
        feature_dir = k_dir / "features"
        centroid_dir.mkdir(parents=True, exist_ok=True)
        feature_dir.mkdir(parents=True, exist_ok=True)
        centers, fit_meta = fit_population_habitat_centers(
            np,
            standardized_population,
            int(habitat_count),
            backend=backend_used,
        )
        centroid_path = centroid_dir / "population_scaler_centroids.npz"
        np.savez_compressed(
            str(centroid_path),
            scaler_mean=scaler_mean,
            scaler_scale=scaler_scale,
            centers_standardized=centers,
            centers_original=(centers * scaler_scale + scaler_mean).astype("float32"),
        )
        centroid_sha = sha256_file(centroid_path)
        centroid_manifest = {
            "schema": "huangsir.radiomics.habitat_population_vocabulary.v1",
            "runId": run_id,
            "habitatCount": int(habitat_count),
            "descriptorNames": list(artifacts[0]["descriptorNames"]),
            "centroidArtifact": str(centroid_path),
            "centroidArtifactSha256": centroid_sha,
            "cohortFit": split_meta,
            "balancedPatientSampleCounts": patient_sample_counts,
            "patientEqualWeightSampling": patient_sampling_meta,
            "computeBackend": backend_meta,
            "fit": fit_meta,
            "labelSemantics": "H1-HK frozen by ordered cohort centroids; never re-fitted per patient",
        }
        centroid_manifest_path = centroid_dir / "population_scaler_centroids.json"
        write_json(centroid_manifest_path, centroid_manifest)
        centroid_paths[str(habitat_count)] = str(centroid_manifest_path)
        assignment_specs.append(
            {
                "habitatCount": int(habitat_count),
                "kDir": str(k_dir),
                "featureDir": str(feature_dir),
                "scalerMean": scaler_mean,
                "scalerScale": scaler_scale,
                "centers": centers,
                "backend": backend_used,
                "centroidArtifact": str(centroid_path),
                "centroidArtifactSha256": centroid_sha,
            }
        )
        if progress_callback:
            progress_callback(
                int(len(queue)) + fit_index + 1,
                total_work,
                "拟合 development cohort Habitat 群体词汇 K=%d" % habitat_count,
            )

    payloads = []
    for artifact in artifacts:
        jobs = []
        for spec in assignment_specs:
            jobs.append(
                {
                    "jobType": "versioned_assignment",
                    "artifact": artifact,
                    "kDir": spec["kDir"],
                    "habitatCount": spec["habitatCount"],
                    "scalerMean": spec["scalerMean"],
                    "scalerScale": spec["scalerScale"],
                    "centers": spec["centers"],
                    "backend": spec["backend"],
                }
            )
        payloads.append({"patientId": str(artifact[ID_COLUMN]), "jobs": jobs})

    assignment_worker_count = 1 if backend_used == "cuda" else worker_count
    parallelism["descriptorWorkerCount"] = int(worker_count)
    parallelism["assignmentWorkerCount"] = int(assignment_worker_count)
    if backend_used == "cuda" and worker_count > 1:
        parallelism["parallelUsed"] = bool(worker_count > 1)
        parallelism["reason"] = (
            str(parallelism.get("reason", "") or "configured_limit")
            + ",cuda_assignment_single_process"
        )

    assignment_offset = int(len(queue)) + int(len(counts))

    def assignment_progress(completed: int, _total: int, _name: str) -> None:
        if progress_callback:
            progress_callback(
                assignment_offset + completed,
                total_work,
                "应用冻结群体词汇并生成各 K Habitat",
            )

    if progress_callback:
        progress_callback(assignment_offset, total_work, "准备各 K Habitat 赋值批次")
    results = _run_habitat_patient_jobs(
        payloads,
        assignment_worker_count,
        assignment_progress if progress_callback else None,
        task_timeout_seconds=parallelism["taskTimeoutSeconds"],
    )
    for habitat_index, spec in enumerate(assignment_specs):
        habitat_count = int(spec["habitatCount"])
        k_dir = Path(str(spec["kDir"]))
        feature_dir = Path(str(spec["featureDir"]))
        rows = []
        k_diagnostics = []
        for patient_index in range(len(queue)):
            feature_row, diagnostics = results[patient_index][habitat_index]
            rows.append(feature_row)
            diagnostic_row = {
                ID_COLUMN: feature_row[ID_COLUMN],
                **diagnostics,
                "runId": run_id,
                "centroidArtifact": str(spec["centroidArtifact"]),
                "centroidArtifactSha256": str(spec["centroidArtifactSha256"]),
                "cohortFitScope": str(split_meta["scope"]),
                "timepoint": "single",
                "status": "completed",
            }
            diagnostics_rows.append(diagnostic_row)
            k_diagnostics.append(diagnostic_row)
        k_table = pd.DataFrame(rows)
        k_feature_path = feature_dir / "habitat_features.csv"
        k_table.to_csv(k_feature_path, index=False, encoding="utf-8-sig")
        pd.DataFrame(k_diagnostics).to_csv(k_dir / "habitat_map_index.csv", index=False, encoding="utf-8-sig")
        feature_tables.append(k_table)
        feature_paths[str(habitat_count)] = str(k_feature_path)
        if int(habitat_count) == selected_count:
            selected_table = k_table

    if selected_table is None:
        raise PipelineInputError("Selected Habitat K 没有生成特征表：K=%d" % selected_count)
    multik_table = merge_feature_rows(feature_tables)
    multik_path = run_dir / "habitat_multik_features.csv"
    multik_table.to_csv(multik_path, index=False, encoding="utf-8-sig")
    selected_version_path = run_dir / "habitat_features.csv"
    selected_table.to_csv(selected_version_path, index=False, encoding="utf-8-sig")

    map_index = pd.DataFrame(diagnostics_rows)
    run_map_index_path = run_dir / "habitat_map_index.csv"
    map_index.to_csv(run_map_index_path, index=False, encoding="utf-8-sig")
    parameter_payload = {
        "habitatCounts": counts,
        "selectedHabitatCount": selected_count,
        "computeBackendRequested": str(compute_backend),
        "computeBackendUsed": backend_used,
        "descriptorParameterHashes": sorted(set(descriptor_index["descriptorParameterHash"].astype(str))),
        "inputHashes": sorted(descriptor_index["inputHash"].astype(str)),
        "cohortSplitSha256": str(split_meta.get("cohortSplitSha256", "") or ""),
        "patientEqualWeightSampling": patient_sampling_meta,
        "automaticReuse": False,
    }
    parameter_hash = hashlib.sha256(
        json.dumps(parameter_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    selected_feature_sha256 = sha256_file(selected_version_path)
    multik_feature_sha256 = sha256_file(multik_path)
    map_index_sha256 = sha256_file(run_map_index_path)
    descriptor_map_index_sha256 = sha256_file(descriptor_index_path)
    run_manifest = {
        "schema": "huangsir.radiomics.habitat_run.v1",
        "runId": run_id,
        "createdAt": created_at,
        "status": "completed",
        "mode": HABITAT_MODE_SINGLE,
        "runDirectory": str(run_dir),
        "habitatCounts": counts,
        "selectedHabitatCount": selected_count,
        "descriptorMapIndex": str(descriptor_index_path),
        "descriptorMapIndexSha256": descriptor_map_index_sha256,
        "featureMapIndex": str(descriptor_index_path),
        "descriptorComputationCount": int(len(artifacts)),
        "featureMapComputationCount": int(len(artifacts)),
        "descriptorComputationPolicy": "once_per_patient_per_run_then_reassemble_all_k",
        "automaticReuse": False,
        "explicitReassemblyEligible": True,
        "parameterHash": parameter_hash,
        "parameters": parameter_payload,
        "cohortFit": split_meta,
        "cohortSplit": str(split_meta.get("cohortSplit", "") or ""),
        "cohortSplitSha256": str(split_meta.get("cohortSplitSha256", "") or ""),
        "cohortSplitCompatibility": str(split_meta.get("cohortSplitCompatibility", "") or ""),
        "patientEqualWeightSampling": patient_sampling_meta,
        "computeBackend": backend_meta,
        "parallelism": parallelism,
        "featureTablesByK": feature_paths,
        "centroidsByK": centroid_paths,
        "selectedFeatureTable": str(selected_version_path),
        "selectedFeatureTableSha256": selected_feature_sha256,
        "multiKFeatureTable": str(multik_path),
        "multiKFeatureTableSha256": multik_feature_sha256,
        "mapIndex": str(run_map_index_path),
        "mapIndexSha256": map_index_sha256,
        "uncertaintySemantics": "distance-softmax operational assignment entropy/margin; not calibrated probability",
        "localConsistencySemantics": "within-map neighborhood agreement; not test-retest stability",
    }
    run_manifest_path = run_dir / "run_manifest.json"
    write_json(run_manifest_path, run_manifest)
    active_run = {
        "schema": "huangsir.radiomics.habitat_active_run.v1",
        "runId": run_id,
        "createdAt": created_at,
        "runDirectory": str(run_dir),
        "runManifest": str(run_manifest_path),
        "habitatCounts": counts,
        "habitatCount": selected_count,
        "selectedHabitatCount": selected_count,
        "descriptorMapIndex": str(descriptor_index_path),
        "descriptorMapIndexSha256": descriptor_map_index_sha256,
        "featureMapIndex": str(descriptor_index_path),
        "mapIndex": str(run_map_index_path),
        "mapIndexSha256": map_index_sha256,
        "selectedFeatureTable": str(selected_version_path),
        "selectedFeatureTableSha256": selected_feature_sha256,
        "multiKFeatureTable": str(multik_path),
        "multiKFeatureTableSha256": multik_feature_sha256,
        "cohortSplit": str(split_meta.get("cohortSplit", "") or ""),
        "cohortSplitSha256": str(split_meta.get("cohortSplitSha256", "") or ""),
        "cohortSplitCompatibility": str(split_meta.get("cohortSplitCompatibility", "") or ""),
        "automaticReuse": False,
    }
    file_meta = write_habitat_run_files(
        output_dir,
        HABITAT_MODE_SINGLE,
        counts,
        map_index,
        "单时间点版本化生境：每名患者先计算并持久化一次描述符图，再从同一版本重组 K=2-7；"
        "各 K 的 mask、图、特征和群体级中心分别存放，一键流程默认使用 K=4。",
        selected_habitat_count=selected_count,
        active_run=active_run,
    )

    meta = {
        "mode": HABITAT_MODE_SINGLE,
        "modeLabel": HABITAT_MODES[HABITAT_MODE_SINGLE]["label"],
        "runId": run_id,
        "runDirectory": str(run_dir),
        "runManifest": str(run_manifest_path),
        "habitatCounts": counts,
        "habitatCount": selected_count,
        "selectedHabitatCount": selected_count,
        "descriptorMapIndex": str(descriptor_index_path),
        "descriptorMapIndexSha256": descriptor_map_index_sha256,
        "featureMapIndex": str(descriptor_index_path),
        "descriptorComputationCount": int(len(artifacts)),
        "featureMapComputationCount": int(len(artifacts)),
        "descriptorComputationPolicy": "once_per_patient_per_run_then_reassemble_all_k",
        "automaticReuse": False,
        "multiKFeatureTable": str(multik_path),
        "multiKFeatureTableSha256": multik_feature_sha256,
        "selectedVersionFeatureTable": str(selected_version_path),
        "selectedFeatureTableSha256": selected_feature_sha256,
        "mapIndexSha256": map_index_sha256,
        "featureTablesByK": feature_paths,
        "centroidsByK": centroid_paths,
        "cohortFit": split_meta,
        "cohortSplit": str(split_meta.get("cohortSplit", "") or ""),
        "cohortSplitSha256": str(split_meta.get("cohortSplitSha256", "") or ""),
        "cohortSplitCompatibility": str(split_meta.get("cohortSplitCompatibility", "") or ""),
        "patientEqualWeightSampling": patient_sampling_meta,
        "computeBackend": backend_meta,
        **file_meta,
        "mapCount": int(len(map_index)),
        "previewCount": int((map_index["preview"].astype(str) != "").sum()) if "preview" in map_index.columns else 0,
        "usedChannels": pipe_separated_values(map_index, "usedChannels"),
        "droppedChannels": pipe_separated_values(map_index, "droppedChannels"),
        "channelAdapters": distinct_values(map_index, "channelAdapter"),
        "roiStrategies": distinct_values(map_index, "roiStrategy"),
        "workerCount": int(worker_count if payloads else 1),
        "parallelism": parallelism,
        "note": "已生成独立 run 版本；主表只包含 selected K，其他 K 特征保存在 run 的多 K 表中。",
    }
    return selected_table, meta


def build_dual_timepoint_habitat_features(
    queue: pd.DataFrame,
    output_dir: Path,
    habitat_count: int,
    baseline_prefix: str = "T0",
    followup_prefix: str = "T1",
    longitudinal_evidence: Optional[Dict[str, object]] = None,
    exploratory: bool = False,
    progress_callback: Optional[ProgressCallback] = None,
    parallel_workers: Optional[object] = None,
    fast_mode: bool = False,
    parallel_task_timeout_seconds: Optional[object] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    if not exploratory:
        raise PipelineInputError(
            "双时点 Habitat 尚未实现把配准变换应用到随访影像，不能生成正式 Delta；"
            "如仅做方法探索，请显式启用 exploratory。"
        )
    habitat_dir = output_dir / "habitat"
    rows = []
    diagnostics_rows = []
    validate_habitat_output_keys(
        queue,
        [
            "%s_K%d" % (safe_token(baseline_prefix), habitat_count),
            "%s_K%d" % (safe_token(followup_prefix), habitat_count),
        ],
    )

    payloads = []
    for _, row in queue.iterrows():
        jobs = []
        for timepoint_prefix in (baseline_prefix, followup_prefix):
            jobs.append(
                {
                    "row": row.to_dict(),
                    "habitatDir": str(habitat_dir),
                    "habitatCount": int(habitat_count),
                    "featurePrefix": "habitat_%s_k%d"
                    % (safe_token(timepoint_prefix.lower()), habitat_count),
                    "mapSuffix": "%s_K%d"
                    % (safe_token(timepoint_prefix), habitat_count),
                    "timepointPrefix": str(timepoint_prefix),
                    "titleSuffix": "%s K=%d" % (timepoint_prefix, habitat_count),
                }
            )
        payloads.append({"patientId": str(row[ID_COLUMN]), "jobs": jobs})
    # Dual-timepoint output is an explicitly paired exploratory contract.  Keep
    # each case's T0/T1 pair serial until executable registration and label
    # correspondence make independent timepoint scheduling scientifically safe.
    parallelism = habitat_parallelism_contract(
        len(queue),
        value=parallel_workers,
        fast_mode=fast_mode,
        paired_timepoints=True,
        timeout_value=parallel_task_timeout_seconds,
    )
    worker_count = int(parallelism["effectiveWorkerCount"])
    if worker_count < 1:
        raise PipelineInputError(
            "当前可用内存不足以安全启动一个 Habitat worker；请释放内存后重试。"
        )
    if progress_callback:
        progress_callback(0, len(payloads) * 2, "准备双时点生境批次")
    results = _run_habitat_patient_jobs(
        payloads,
        worker_count,
        progress_callback,
        task_timeout_seconds=parallelism["taskTimeoutSeconds"],
        force_process_isolation=not fast_mode,
    )

    for row_index in range(len(queue)):
        baseline_row, baseline_diag = results[row_index][0]
        followup_row, followup_diag = results[row_index][1]

        patient_id = baseline_row[ID_COLUMN]
        merged: Dict[str, object] = {ID_COLUMN: patient_id}
        merged.update({key: value for key, value in baseline_row.items() if key != ID_COLUMN})
        merged.update({key: value for key, value in followup_row.items() if key != ID_COLUMN})
        base_prefix = f"habitat_{safe_token(baseline_prefix.lower())}_k{habitat_count}"
        follow_prefix = f"habitat_{safe_token(followup_prefix.lower())}_k{habitat_count}"
        delta_scope = "exploratory_delta"
        delta_prefix = f"habitat_{delta_scope}_{safe_token(baseline_prefix.lower())}_{safe_token(followup_prefix.lower())}_k{habitat_count}"
        for habitat_label in range(1, habitat_count + 1):
            followup_label = habitat_label
            for feature_name in HABITAT_FEATURES:
                base_key = f"{base_prefix}_h{habitat_label}_{feature_name}"
                follow_key = f"{follow_prefix}_h{followup_label}_{feature_name}"
                if base_key in baseline_row and follow_key in followup_row:
                    merged[f"{delta_prefix}_h{habitat_label}_{feature_name}"] = float(followup_row[follow_key]) - float(baseline_row[base_key])
        rows.append(merged)
        diagnostics_rows.append({
            ID_COLUMN: patient_id,
            **baseline_diag,
            "timepoint": baseline_prefix,
            "status": "completed",
            "longitudinalRegistrationEvidence": False,
            "labelCorrespondenceEvidence": False,
        })
        diagnostics_rows.append({
            ID_COLUMN: patient_id,
            **followup_diag,
            "timepoint": followup_prefix,
            "status": "completed",
            "longitudinalRegistrationEvidence": False,
            "labelCorrespondenceEvidence": False,
        })

    map_index = pd.DataFrame(diagnostics_rows)
    file_meta = write_habitat_run_files(
        output_dir,
        HABITAT_MODE_DUAL,
        [habitat_count],
        map_index,
        "双时间点生境探索：当前未应用配准变换，独立聚类标签没有跨时点语义，"
        "只输出明确标记的 exploratory delta。",
    )

    table = pd.DataFrame(rows)
    meta = {
        "mode": HABITAT_MODE_DUAL,
        "modeLabel": HABITAT_MODES[HABITAT_MODE_DUAL]["label"],
        "habitatCounts": [habitat_count],
        "habitatCount": habitat_count,
        "baselinePrefix": baseline_prefix,
        "followupPrefix": followup_prefix,
        "researchStatus": "exploratory_only",
        "formalDeltaEligible": False,
        "registrationEvidencePath": "",
        "labelCorrespondenceEvidencePath": "",
        **file_meta,
        "mapCount": int(len(map_index)),
        "previewCount": int((map_index["preview"].astype(str) != "").sum()) if "preview" in map_index.columns else 0,
        "usedChannels": pipe_separated_values(map_index, "usedChannels"),
        "droppedChannels": pipe_separated_values(map_index, "droppedChannels"),
        "channelAdapters": distinct_values(map_index, "channelAdapter"),
        "roiStrategies": distinct_values(map_index, "roiStrategy"),
        "workerCount": int(worker_count if payloads else 1),
        "parallelism": parallelism,
        "note": (
            "探索性输出：当前流程未把配准变换应用到 T1；T0/T1 独立聚类标签没有正式跨时点语义，"
            "delta 列已显式命名为 habitat_exploratory_delta，不得作为正式纵向验证。"
        ),
    }
    return table, meta


def build_real_habitat_features(queue: pd.DataFrame, output_dir: Path, habitat_count: int) -> Tuple[pd.DataFrame, Dict[str, object]]:
    habitat_counts = [_strict_habitat_count(habitat_count)]
    table, meta = build_single_timepoint_habitat_features(
        queue,
        output_dir,
        habitat_counts,
        selected_habitat_count=habitat_count,
    )
    meta["mode"] = "real_kmeans"
    meta["note"] = "已生成真实 habitat NIfTI 标签图、预览图和区域特征。"
    return table, meta


def _habitat_classification_split_settings(
    manifest: Dict[str, object],
    output_dir: Path,
) -> Tuple[str, float, int]:
    target = _classification_target_from_manifest(manifest)
    test_fraction = 0.25
    random_seed = 42
    protocol_config = manifest.get("researchProtocol", {})
    if not isinstance(protocol_config, dict) or not protocol_config:
        protocol_path = output_dir / "research_protocol.json"
        if protocol_path.is_file():
            protocol_config = read_json(protocol_path, "研究方案")
    if isinstance(protocol_config, dict) and protocol_config:
        protocol_task = str(protocol_config.get("taskId", "") or "").strip()
        protocol_experiment = str(protocol_config.get("experimentId", "") or "").strip()
        manifest_task = str(manifest.get("taskId", "") or "").strip()
        manifest_experiment = str(manifest.get("experimentId", "") or "").strip()
        if protocol_task and protocol_task != manifest_task:
            raise PipelineInputError("Habitat split 研究方案 taskId 与队列清单不一致。")
        if protocol_experiment and protocol_experiment != manifest_experiment:
            raise PipelineInputError("Habitat split 研究方案 experimentId 与队列清单不一致。")
        protocol = protocol_config.get("protocol", {})
        validation = protocol.get("validation", {}) if isinstance(protocol, dict) else {}
        if isinstance(validation, dict):
            try:
                test_fraction = float(validation.get("testFraction", test_fraction) or test_fraction)
                random_seed = int(validation.get("randomSeed", random_seed) or random_seed)
            except (TypeError, ValueError) as exc:
                raise PipelineInputError("研究方案中的 Habitat split 参数不是有效数值。") from exc
    if not 0.0 < test_fraction < 1.0:
        raise PipelineInputError("研究方案中的 Habitat testFraction 必须严格位于 0 和 1 之间。")
    return target, test_fraction, random_seed


def extract_habitat_features_from_manifest(
    manifest_path: object,
    output_csv: Optional[object] = None,
    source_path: Optional[object] = None,
    habitat_count: int = DEFAULT_HABITAT_COUNT,
    habitat_counts: Optional[Iterable[int]] = None,
    habitat_mode: str = HABITAT_MODE_SINGLE,
    baseline_prefix: str = "T0",
    followup_prefix: str = "T1",
    registration_evidence: Optional[object] = None,
    label_correspondence_evidence: Optional[object] = None,
    exploratory: bool = False,
    compute_backend: str = "cpu",
    progress_callback: Optional[ProgressCallback] = None,
    parallel_workers: Optional[object] = None,
    fast_mode: bool = False,
    parallel_task_timeout_seconds: Optional[object] = None,
) -> Dict[str, object]:
    manifest = load_queue_manifest(manifest_path)
    output_dir = output_dir_from_manifest(manifest)
    output_dir.mkdir(parents=True, exist_ok=True)
    queue = matched_queue(manifest)
    classification_target, split_test_fraction, split_random_seed = (
        _habitat_classification_split_settings(manifest, output_dir)
    )
    habitat_count = _strict_habitat_count(habitat_count)
    habitat_mode = str(habitat_mode or HABITAT_MODE_SINGLE).strip()
    if habitat_mode not in HABITAT_MODES:
        habitat_mode = HABITAT_MODE_SINGLE

    longitudinal_evidence: Optional[Dict[str, object]] = None
    if habitat_mode == HABITAT_MODE_DUAL:
        if exploratory:
            longitudinal_evidence = {
                "researchStatus": "exploratory_only",
                "formalDeltaEligible": False,
                "registrationEvidencePath": "",
                "labelCorrespondenceEvidencePath": "",
                "correspondenceByPatient": {},
            }
        else:
            raise PipelineInputError(
                "双时点 Habitat 正式 Delta 尚未实现配准变换应用与重采样核验；"
                "请提供显式 exploratory 选择后仅作探索性分析。"
            )

    precomputed = find_precomputed_habitat_table(source_path)
    if precomputed:
        if progress_callback:
            progress_callback(0, 1, "读取预计算生境特征")
        if habitat_mode == HABITAT_MODE_DUAL and not exploratory:
            raise PipelineInputError(
                "当前引擎尚未把配准变换应用到双时点 Habitat，预计算表也不能解锁正式 Delta；"
                "如仅做方法探索，请显式启用 exploratory。"
            )
        feature_table, meta = load_precomputed_features(
            precomputed,
            queue,
            habitat_mode=habitat_mode,
            habitat_count=habitat_count,
            habitat_counts=habitat_counts,
            baseline_prefix=baseline_prefix,
            followup_prefix=followup_prefix,
        )
        parallelism = habitat_parallelism_contract(
            len(queue),
            value=parallel_workers,
            fast_mode=True,
            paired_timepoints=(habitat_mode == HABITAT_MODE_DUAL),
            timeout_value=parallel_task_timeout_seconds,
        )
        parallelism["reason"] = "precomputed_features"
        meta["workerCount"] = 1
        meta["parallelism"] = parallelism
        meta["mode"] = f"precomputed_{habitat_mode}"
        if habitat_mode == HABITAT_MODE_DUAL:
            feature_table = feature_table.rename(
                columns={
                    column: "exploratory__" + str(column)
                    for column in feature_table.columns
                    if column != ID_COLUMN
                }
            )
            meta.update(
                {
                    "researchStatus": "exploratory_only",
                    "formalDeltaEligible": False,
                    "note": "预计算双时点特征缺少可执行 correspondence 契约，全部特征已标记 exploratory。",
                }
            )
        if progress_callback:
            progress_callback(1, 1, "预计算生境特征已校验")
    else:
        if habitat_mode == HABITAT_MODE_DUAL:
            feature_table, meta = build_dual_timepoint_habitat_features(
                queue,
                output_dir,
                habitat_count=habitat_count,
                baseline_prefix=baseline_prefix,
                followup_prefix=followup_prefix,
                longitudinal_evidence=longitudinal_evidence,
                exploratory=exploratory,
                progress_callback=progress_callback,
                parallel_workers=parallel_workers,
                fast_mode=fast_mode,
                parallel_task_timeout_seconds=parallel_task_timeout_seconds,
            )
        else:
            feature_table, meta = build_single_timepoint_habitat_features(
                queue,
                output_dir,
                parse_habitat_counts(habitat_counts, None),
                selected_habitat_count=habitat_count,
                compute_backend=compute_backend,
                classification_target=classification_target,
                split_test_fraction=split_test_fraction,
                split_random_seed=split_random_seed,
                progress_callback=progress_callback,
                parallel_workers=parallel_workers,
                fast_mode=fast_mode,
                parallel_task_timeout_seconds=parallel_task_timeout_seconds,
            )

    output_path = Path(str(output_csv)) if output_csv else output_dir / "habitat_features.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    feature_table.to_csv(output_path, index=False, encoding="utf-8-sig")

    summary = {
        "schema": "huangsir.radiomics.habitat_feature_summary.v2",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "output": str(output_path),
        "samples": int(len(feature_table)),
        "features": max(0, int(len(feature_table.columns) - 1)),
        **meta,
    }
    if (
        meta.get("formalDeltaEligible") is False
        or str(meta.get("researchStatus", "") or "") == "exploratory_only"
    ):
        mark_exploratory_readiness(
            summary,
            "habitat_exploratory_delta",
            "当前引擎未把配准变换应用到 T1，跨时点标签没有正式纵向身份；"
            "Delta 特征仅限探索性使用，不可用于正式验证。",
        )
    cohort_fit = meta.get("cohortFit", {})
    if isinstance(cohort_fit, dict) and (
        bool(cohort_fit.get("exploratory", False))
        or str(cohort_fit.get("scope", "") or "") != "development_only"
    ):
        mark_exploratory_readiness(
            summary,
            "habitat_population_vocabulary_exploratory",
            "当前单时间点 Habitat 未建立可验证的完整 development/test 划分；"
            "群体 scaler/centroids 不是可用于正式独立验证的 development-only 冻结词汇。",
        )
    try:
        from medradiomics.pipeline.step_habitat.habitat_figures import render_habitat_figures

        versioned_figure_dir = (
            Path(str(meta["runDirectory"])) / "figures"
            if meta.get("runDirectory")
            else output_dir / "habitat" / "figures"
        )
        figure_paths = {}
        multik_path = Path(str(meta.get("multiKFeatureTable", "") or ""))
        if multik_path.is_file():
            multik_table = pd.read_csv(multik_path, encoding="utf-8-sig")
            figure_paths.update(render_habitat_figures(multik_table, versioned_figure_dir))
        # Render selected K last so the primary composition figure reflects
        # the modelled K=4 default while the multi-K diagnostic remains beside it.
        figure_paths.update(render_habitat_figures(feature_table, versioned_figure_dir))
        summary.update(figure_paths)
    except Exception:  # noqa: BLE001
        # Summary figures are supporting artifacts; never abort feature extraction.
        pass

    summary_path = output_path.with_name("habitat_feature_summary.json")
    write_json(summary_path, summary)
    if meta.get("runDirectory"):
        versioned_summary_path = Path(str(meta["runDirectory"])) / "habitat_feature_summary.json"
        versioned_summary = dict(summary)
        immutable_output = str(meta.get("selectedVersionFeatureTable", "") or "").strip()
        if immutable_output:
            versioned_summary["output"] = immutable_output
        versioned_summary["versionedSummary"] = str(versioned_summary_path)
        write_json(versioned_summary_path, versioned_summary)
        summary["versionedSummary"] = str(versioned_summary_path)
        # Re-write the compatibility copy with the immutable summary pointer;
        # its own output remains the current top-level compatibility table.
        write_json(summary_path, summary)

    manifest.setdefault("outputs", {})["habitatFeatures"] = str(output_path)
    manifest["habitatSummary"] = str(summary_path)
    merge_exploratory_readiness(manifest, summary)
    write_json(Path(str(manifest_path)), manifest)
    return summary


def load_habitat_feature_summary(output_dir: object) -> Optional[Dict[str, object]]:
    path = Path(str(output_dir)) / "habitat_feature_summary.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare habitat feature table from a queue manifest.")
    parser.add_argument("--manifest", required=True, help="Path to queue_manifest.json")
    parser.add_argument("--source", default="", help="Optional precomputed habitat feature table or folder")
    parser.add_argument("--output", default="", help="Output habitat_features.csv")
    parser.add_argument("--habitats", default=DEFAULT_HABITAT_COUNT, type=int, help="Number of habitat regions")
    parser.add_argument("--mode", default=HABITAT_MODE_SINGLE, choices=list(HABITAT_MODES.keys()), help="Habitat workflow mode")
    parser.add_argument("--habitat-range", default="2,3,4,5,6,7", help="Comma-separated K values for single-timepoint mode")
    parser.add_argument(
        "--compute-backend",
        default="cpu",
        choices=["auto", "cpu", "cuda"],
        help="Distance/K-means backend; defaults to CPU, explicit auto may use available CUDA",
    )
    parser.add_argument("--baseline-prefix", default="T0", help="Baseline timepoint prefix for dual mode")
    parser.add_argument("--followup-prefix", default="T1", help="Follow-up timepoint prefix for dual mode")
    parser.add_argument("--registration-evidence", default="", help="Per-patient completed registration evidence table")
    parser.add_argument("--label-correspondence", default="", help="Per-patient T0/T1 habitat label correspondence table")
    parser.add_argument(
        "--exploratory",
        action="store_true",
        help="Allow clearly labelled exploratory dual-timepoint output without formal evidence",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        summary = extract_habitat_features_from_manifest(
            manifest_path=args.manifest,
            source_path=args.source or None,
            output_csv=args.output or None,
            habitat_count=args.habitats,
            habitat_counts=[item.strip() for item in str(args.habitat_range).split(",") if item.strip()],
            habitat_mode=args.mode,
            baseline_prefix=args.baseline_prefix,
            followup_prefix=args.followup_prefix,
            registration_evidence=args.registration_evidence or None,
            label_correspondence_evidence=args.label_correspondence or None,
            exploratory=bool(args.exploratory),
            compute_backend=args.compute_backend,
        )
    except PipelineInputError as exc:
        print("生境接口失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
