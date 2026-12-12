from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import multiprocessing
import os
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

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
        # This executes before pandas/NumPy/SimpleITK imports in a Windows
        # spawned worker, so native libraries cannot create nested pools.
        os.environ[_thread_env_name] = "1"

import pandas as pd

from medradiomics.pipeline.core.feature_registry import (
    RADIOMICS_FEATURE_CLASSES,
    feature_family_counts,
    feature_family_key,
)
from medradiomics.pipeline.core.imaging_profile import (
    ImagingProfileError,
    resolve_channel_spatial_adapter,
)
from medradiomics.pipeline.core.queue_match import PipelineInputError


ProgressCallback = Callable[[int, int, str], None]
RADIOMICS_WORKERS_ENV = "HUANGSIR_RADIOMICS_WORKERS"
RADIOMICS_TASK_TIMEOUT_ENV = "HUANGSIR_RADIOMICS_TASK_TIMEOUT_SECONDS"
DEFAULT_RADIOMICS_WORKERS = 2
MAX_RADIOMICS_WORKERS = 4
DEFAULT_RADIOMICS_TASK_TIMEOUT_SECONDS = 6 * 60 * 60
MAX_PARALLEL_TASK_TIMEOUT_SECONDS = 24 * 60 * 60
RADIOMICS_MEMORY_PER_WORKER_BYTES = 1536 * 1024 * 1024
PARALLEL_MEMORY_FRACTION = 0.5
FEATURE_CLASSES = list(RADIOMICS_FEATURE_CLASSES)
RADIOMICS_PROFILE_FILES = {
    "ct_fixed_bin_width_25_v1": "params_ct_fixed_bin_width_25_v1.yaml",
    "normalized_fixed_bin_width_0_25_v1": "params_normalized_fixed_bin_width_0_25_v1.yaml",
}


def resolve_radiomics_workers(value: Optional[object] = None) -> int:
    """Resolve a conservative process count for memory-heavy 3D extraction."""

    raw = os.environ.get(RADIOMICS_WORKERS_ENV, "") if value is None else value
    if raw is None or str(raw).strip() == "":
        return DEFAULT_RADIOMICS_WORKERS
    try:
        workers = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise PipelineInputError(
            "%s 必须是 1-%d 的整数。" % (RADIOMICS_WORKERS_ENV, MAX_RADIOMICS_WORKERS)
        ) from exc
    if workers < 1:
        return 1
    return min(workers, MAX_RADIOMICS_WORKERS)


def resolve_radiomics_task_timeout(value: Optional[object] = None) -> float:
    raw = os.environ.get(RADIOMICS_TASK_TIMEOUT_ENV, "") if value is None else value
    if raw is None or str(raw).strip() == "":
        return float(DEFAULT_RADIOMICS_TASK_TIMEOUT_SECONDS)
    try:
        seconds = float(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise PipelineInputError(
            "%s 必须是大于 0 且不超过 %d 的秒数。"
            % (RADIOMICS_TASK_TIMEOUT_ENV, MAX_PARALLEL_TASK_TIMEOUT_SECONDS)
        ) from exc
    if not math.isfinite(seconds) or seconds <= 0 or seconds > MAX_PARALLEL_TASK_TIMEOUT_SECONDS:
        raise PipelineInputError(
            "%s 必须是大于 0 且不超过 %d 的秒数。"
            % (RADIOMICS_TASK_TIMEOUT_ENV, MAX_PARALLEL_TASK_TIMEOUT_SECONDS)
        )
    return float(seconds)


def _available_memory_bytes() -> Optional[int]:
    """Best-effort available physical memory without adding a runtime dependency."""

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
        page_size = int(os.sysconf("SC_PAGE_SIZE"))
        available_pages = int(os.sysconf("SC_AVPHYS_PAGES"))
        return max(0, page_size * available_pages)
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def radiomics_parallelism_contract(
    patient_count: int,
    configured_value: Optional[object] = None,
    timeout_value: Optional[object] = None,
) -> Dict[str, object]:
    configured = resolve_radiomics_workers(configured_value)
    if configured_value is not None and str(configured_value).strip() != "":
        source = "argument"
    elif str(os.environ.get(RADIOMICS_WORKERS_ENV, "") or "").strip():
        source = "environment.%s" % RADIOMICS_WORKERS_ENV
    else:
        source = "default"
    count = max(0, int(patient_count))
    cpu_limit = max(1, int(os.cpu_count() or 1))
    available_memory = _available_memory_bytes()
    if available_memory is None:
        memory_limit = MAX_RADIOMICS_WORKERS
    else:
        memory_budget = int(max(0, available_memory) * PARALLEL_MEMORY_FRACTION)
        memory_limit = max(0, int(memory_budget // RADIOMICS_MEMORY_PER_WORKER_BYTES))
    task_limit = max(1, count)
    memory_capacity_sufficient = bool(memory_limit >= 1)
    effective = (
        max(1, min(configured, task_limit, cpu_limit, memory_limit))
        if count > 0 and memory_capacity_sufficient
        else 0
    )
    reasons = []
    if not memory_capacity_sufficient:
        reasons.append("insufficient_available_memory")
    if effective < configured:
        if task_limit < configured:
            reasons.append("patient_count")
        if cpu_limit < configured:
            reasons.append("cpu_count")
        if memory_limit < configured:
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
        "backend": "process",
        "scope": "pyradiomics_patient_tasks",
        "nativeThreadsPerWorker": 1,
        "orderContract": "manifest_order",
        "taskCount": int(count),
        "cpuWorkerLimit": int(cpu_limit),
        "memoryWorkerLimit": int(memory_limit),
        "memoryCapacitySufficient": memory_capacity_sufficient,
        "memoryPerWorkerBytes": int(RADIOMICS_MEMORY_PER_WORKER_BYTES),
        "availableMemoryBytes": int(available_memory) if available_memory is not None else None,
        "taskTimeoutSeconds": float(resolve_radiomics_task_timeout(timeout_value)),
    }


def _limit_native_worker_threads() -> None:
    """Prevent each process from starting another native thread pool."""

    for name in _NATIVE_THREAD_ENV_VARS:
        os.environ[name] = "1"


def stable_payload_hash(payload: object) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def parameter_payload_hash(payload: Dict[str, object]) -> str:
    canonical = json.loads(json.dumps(payload, ensure_ascii=False, default=str))
    canonical.pop("parameterHash", None)
    canonical.pop("settingsPath", None)
    for profile in canonical.get("profiles", []) if isinstance(canonical.get("profiles"), list) else []:
        if isinstance(profile, dict):
            profile.pop("parameterHash", None)
            profile.pop("settingsPath", None)
    return stable_payload_hash(canonical)


def load_manifest(manifest_path: object) -> Dict[str, object]:
    path = Path(str(manifest_path))
    if not path.exists():
        raise PipelineInputError(f"没有找到队列清单：{path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PipelineInputError(f"队列清单格式错误：{path}") from exc


def default_pyradiomics_settings_path() -> Path:
    return Path(__file__).resolve().parent / "params_default.yaml"


def profile_settings_path(profile_id: object) -> Path:
    resolved_id = str(profile_id or "normalized_fixed_bin_width_0_25_v1")
    filename = RADIOMICS_PROFILE_FILES.get(resolved_id)
    if not filename:
        raise PipelineInputError(
            "未知 radiomics_profile_id：%s；可选 %s。"
            % (resolved_id, "、".join(sorted(RADIOMICS_PROFILE_FILES)))
        )
    return Path(__file__).resolve().parent / filename


def json_safe(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    cleaned = clean_feature_value(value)
    if isinstance(cleaned, float) and not math.isfinite(cleaned):
        return None
    return cleaned


def extractor_snapshot(extractor, profile_id: str, settings_path: Path, source: str) -> Dict[str, object]:
    snapshot = {
        "profileId": profile_id,
        "settingsPath": str(settings_path),
        "settingsSource": source,
        "settings": json_safe(dict(getattr(extractor, "settings", {}) or {})),
        "enabledImageTypes": json_safe(dict(getattr(extractor, "enabledImagetypes", {}) or {})),
        "enabledFeatures": json_safe(dict(getattr(extractor, "enabledFeatures", {}) or {})),
    }
    snapshot["parameterHash"] = parameter_payload_hash(snapshot)
    return snapshot


def clean_feature_value(value: object) -> object:
    try:
        import numpy as np

        if isinstance(value, np.generic):
            return value.item()
        if isinstance(value, np.ndarray):
            return value.tolist()
    except Exception:  # noqa: BLE001
        pass
    return value


def feature_type_from_name(name: object) -> str:
    """Backward-compatible name for the canonical feature-family resolver."""

    return feature_family_key(name)


def feature_type_counts(columns: List[object]) -> Dict[str, int]:
    """Backward-compatible name for canonical family counts."""

    return feature_family_counts(columns)


def safe_feature_prefix(sequence: object) -> str:
    text = str(sequence or "image").strip()
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^0-9A-Za-z_\-]+", "_", text).strip("_-")
    return text or "image"


def parse_channel_mapping(row: pd.Series, mapping_column: str, fallback_column: str, fallback_sequence: str) -> Dict[str, str]:
    try:
        from medradiomics.pipeline.core.imaging_profile import parse_channel_mapping as parse_mapping

        return parse_mapping(row, mapping_column, fallback_column, fallback_sequence)
    except ImportError:
        pass
    if mapping_column in row.index:
        value = row.get(mapping_column)
        if not pd.isna(value):
            text = str(value).strip()
            if text and text not in {"{}", "nan"}:
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return {str(key): str(path) for key, path in parsed.items() if str(path).strip()}
                except json.JSONDecodeError:
                    pass
    fallback = str(row.get(fallback_column, "") or "").strip()
    return {fallback_sequence: fallback} if fallback else {}


def ordered_sequences(image_channels: Dict[str, str], mask_channels: Dict[str, str]) -> List[str]:
    try:
        from medradiomics.pipeline.core.imaging_profile import ordered_sequences as order_channels

        return order_channels(image_channels, mask_channels)
    except ImportError:
        pass
    rank = {"t1ce": 0, "t1c": 0, "t1wi": 1, "t1": 1, "t2wi": 2, "t2": 2, "flair": 3}

    def key(sequence: str):
        lower = sequence.lower()
        modality = 9
        for token, value in rank.items():
            if token in lower:
                modality = min(modality, value)
        return (modality, lower)

    return [sequence for sequence in sorted(image_channels.keys(), key=key) if sequence in mask_channels]


def parsed_json(value: object) -> object:
    if isinstance(value, (dict, list)):
        return value
    if value is None or (not isinstance(value, (dict, list)) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "null"}:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def channel_plan_for_row(row: pd.Series) -> List[Dict[str, object]]:
    try:
        from medradiomics.pipeline.core.imaging_profile import parse_channel_plan

        plan = parse_channel_plan(row)
        if plan:
            return [dict(item) for item in plan]
    except ImagingProfileError as exc:
        raise PipelineInputError("队列中的 channel_plan 已损坏或不受支持：%s" % exc) from exc
    except ImportError:
        plan = parsed_json(row.get("channel_plan"))
        if isinstance(plan, list):
            return [dict(item) for item in plan if isinstance(item, dict)]

    image_channels = parse_channel_mapping(row, "image_channels", "image_path", "image")
    mask_channels = parse_channel_mapping(row, "mask_channels", "mask_path", "image")
    plan = []
    for sequence in ordered_sequences(image_channels, mask_channels):
        mask_key = sequence if sequence in mask_channels else ("default" if "default" in mask_channels else next(iter(mask_channels), ""))
        if not mask_key:
            continue
        plan.append(
            {
                "channel_id": sequence,
                "image_path": image_channels[sequence],
                "mask_path": mask_channels[mask_key],
                "modality": "unknown",
                "radiomics_profile_id": "normalized_fixed_bin_width_0_25_v1",
                "roi_labels": [],
                "mask_binding": "exact" if mask_key == sequence else "broadcast_default",
            }
        )
    return plan


def labels_in_mask(mask_path: object) -> List[int]:
    try:
        import numpy as np
        import SimpleITK as sitk
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"读取 ROI label 需要 SimpleITK/NumPy。原始错误：{exc}") from exc
    try:
        mask = sitk.ReadImage(str(mask_path))
        values = sitk.GetArrayViewFromImage(mask)
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"读取 Mask labelmap 失败：{mask_path}") from exc
    if not bool(np.isfinite(values).all()):
        raise PipelineInputError(f"Mask 含 NaN/Inf：{mask_path}")
    rounded = np.rint(values)
    if not bool(np.allclose(values, rounded, atol=1e-6)):
        raise PipelineInputError(f"Mask 必须是整数 labelmap：{mask_path}")
    if bool(np.any(rounded < 0)):
        raise PipelineInputError(f"Mask label 必须为 0 或正整数：{mask_path}")
    labels = sorted(int(item) for item in np.unique(rounded) if int(item) > 0)
    if not labels:
        raise PipelineInputError(f"Mask 没有正整数 ROI label：{mask_path}")
    return labels


def requested_labels(channel: Dict[str, object], explicit_label: Optional[int]) -> List[int]:
    available = channel.get("roi_labels")
    if isinstance(available, str):
        available = parsed_json(available)
    labels = sorted({int(item) for item in (available or []) if int(item) > 0})
    if not labels:
        labels = labels_in_mask(channel.get("mask_path"))
    if explicit_label is not None:
        if int(explicit_label) not in labels:
            raise PipelineInputError(
                f"Mask {channel.get('mask_path')} 没有找到 label={int(explicit_label)}。"
            )
        return [int(explicit_label)]
    return labels


def _spatial_adapter_signature(adapter: Dict[str, object]) -> Tuple[object, ...]:
    return (
        int(adapter.get("sourceSpatialDimension", 0) or 0),
        int(adapter.get("effectiveSpatialDimension", 0) or 0),
        bool(adapter.get("force2D", False)),
        adapter.get("force2DDimension"),
        adapter.get("singletonSitkAxis"),
    )


def validate_materialized_channel(channel: Dict[str, object]) -> Dict[str, object]:
    channel_id = str(channel.get("channel_id") or "image")
    selectors = {
        key: channel.get(key)
        for key in ("image_frame", "image_component", "mask_frame", "mask_component")
        if channel.get(key) is not None and str(channel.get(key)).strip() != ""
    }
    if selectors:
        raise PipelineInputError(
            f"逻辑通道 {channel_id} 尚未物化（{selectors}）；请先运行 step0 image preprocess。"
        )
    try:
        import SimpleITK as sitk
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"通道物化检查需要 SimpleITK。原始错误：{exc}") from exc
    adapters: Dict[str, Dict[str, object]] = {}
    for kind, path_value in (("Image", channel.get("image_path")), ("Mask", channel.get("mask_path"))):
        path = Path(str(path_value or ""))
        if not path.exists():
            raise PipelineInputError(f"{kind} 不存在：{path}")
        try:
            materialized = sitk.ReadImage(str(path))
            dimension = int(materialized.GetDimension())
            components = int(materialized.GetNumberOfComponentsPerPixel())
        except Exception as exc:  # noqa: BLE001
            raise PipelineInputError(f"无法读取 {kind} NIfTI：{path}") from exc
        if dimension not in {2, 3} or components != 1:
            raise PipelineInputError(
                f"{kind} 仍是 {dimension}D/{components} component：{path}；"
                "step1 只接受 step0 物化后的 2D/3D scalar NIfTI。"
            )
        try:
            adapters[kind] = resolve_channel_spatial_adapter(
                channel,
                materialized.GetSize(),
                sitk.GetArrayViewFromImage(materialized).shape,
            )
        except ImagingProfileError as exc:
            raise PipelineInputError(
                f"{kind} 的空间适配声明与物化 NIfTI 不一致：{channel_id} / {exc}"
            ) from exc
    if _spatial_adapter_signature(adapters["Image"]) != _spatial_adapter_signature(adapters["Mask"]):
        raise PipelineInputError(
            f"逻辑通道 {channel_id} 的 Image/Mask 空间适配不一致："
            f"{adapters['Image'].get('spatialAdapter')} vs {adapters['Mask'].get('spatialAdapter')}"
        )
    channel["_validated_spatial_adapter"] = adapters["Image"]
    return adapters["Image"]


def _collapse_pseudo_2d_image(sitk: object, image: object, singleton_sitk_axis: int) -> object:
    size = [int(value) for value in image.GetSize()]
    axis = int(singleton_sitk_axis)
    if int(image.GetDimension()) != 3 or axis not in {0, 1, 2} or size[axis] != 1:
        raise PipelineInputError(
            f"无法把伪 2D 通道安全折叠为真 2D：size={tuple(size)} / singleton_sitk_axis={axis}"
        )
    extraction_size = list(size)
    extraction_size[axis] = 0
    extractor = sitk.ExtractImageFilter()
    extractor.SetSize(extraction_size)
    extractor.SetIndex([0, 0, 0])
    # SimpleITK 2.0.x (the Python 3.7 production environment) exposes only
    # the strategy setter, while newer releases also provide convenience
    # methods such as SetDirectionCollapseToSubmatrix().  The enum-backed API
    # is stable across both generations.
    extractor.SetDirectionCollapseToStrategy(
        extractor.DIRECTIONCOLLAPSETOSUBMATRIX
    )
    try:
        collapsed = extractor.Execute(image)
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("伪 2D NIfTI 的物理方向无法安全折叠为二维子矩阵。") from exc
    if int(collapsed.GetDimension()) != 2 or any(int(value) <= 1 for value in collapsed.GetSize()):
        raise PipelineInputError(f"伪 2D 折叠后平面退化：size={collapsed.GetSize()}")
    return collapsed


def pyradiomics_execution_inputs(
    sitk: object,
    channel: Dict[str, object],
    image_path: str,
    mask_path: str,
) -> Tuple[object, object]:
    adapter = channel.get("_validated_spatial_adapter") or {}
    if not bool(adapter.get("force2D", channel.get("force_2d", False))):
        return image_path, mask_path
    singleton_axis = adapter.get("singletonSitkAxis")
    if singleton_axis is None:
        raise PipelineInputError("伪 2D 通道缺少已验证的 singleton SimpleITK 轴。")
    try:
        image = sitk.ReadImage(image_path)
        mask = sitk.ReadImage(mask_path)
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("PyRadiomics 无法读取伪 2D Image/Mask。") from exc
    image_2d = _collapse_pseudo_2d_image(sitk, image, int(singleton_axis))
    mask_2d = _collapse_pseudo_2d_image(sitk, mask, int(singleton_axis))
    if (
        image_2d.GetSize() != mask_2d.GetSize()
        or tuple(round(float(value), 6) for value in image_2d.GetSpacing())
        != tuple(round(float(value), 6) for value in mask_2d.GetSpacing())
        or tuple(round(float(value), 6) for value in image_2d.GetOrigin())
        != tuple(round(float(value), 6) for value in mask_2d.GetOrigin())
        or tuple(round(float(value), 6) for value in image_2d.GetDirection())
        != tuple(round(float(value), 6) for value in mask_2d.GetDirection())
    ):
        raise PipelineInputError("伪 2D Image/Mask 折叠后的物理网格不一致；请重新运行 step0。")
    return image_2d, mask_2d


def validate_requested_image_types(
    extractor: object,
    extracted: Dict[str, object],
    patient_id: str,
    channel_id: str,
) -> None:
    enabled = getattr(extractor, "enabledImagetypes", {}) or {}
    keys = [str(key).lower() for key in extracted]
    expected_prefixes = {
        "log": "log-sigma",
        "wavelet": "wavelet-",
    }
    missing = []
    for image_type, prefix in expected_prefixes.items():
        if any(str(name).lower() == image_type for name in enabled) and not any(
            key.startswith(prefix) for key in keys
        ):
            missing.append(image_type)
    if missing:
        raise PipelineInputError(
            f"{patient_id}/{channel_id} 未生成配置声明的图像变换 {missing}；"
            "拒绝静默输出不完整的 Original/LoG/Wavelet 特征列。"
        )


def fast_sequence_features(
    image_path: str,
    mask_path: str,
    label: int = 1,
    effective_spatial_dimension: Optional[int] = None,
    force_2d_dimension: Optional[int] = None,
) -> Dict[str, object]:
    try:
        import numpy as np
        import SimpleITK as sitk
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"Fast 特征引擎需要 SimpleITK/NumPy。原始错误：{exc}") from exc

    try:
        image = sitk.ReadImage(str(image_path))
        mask = sitk.ReadImage(str(mask_path))
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"Fast 特征引擎读取 NIfTI 失败：{image_path}") from exc

    if int(image.GetDimension()) not in {2, 3} or int(image.GetNumberOfComponentsPerPixel()) != 1:
        raise PipelineInputError("Fast 特征引擎只接受 step0 物化后的 2D/3D scalar Image。")
    same_geometry = (
        image.GetSize() == mask.GetSize()
        and tuple(round(float(item), 6) for item in image.GetSpacing())
        == tuple(round(float(item), 6) for item in mask.GetSpacing())
        and tuple(round(float(item), 6) for item in image.GetOrigin())
        == tuple(round(float(item), 6) for item in mask.GetOrigin())
        and tuple(round(float(item), 6) for item in image.GetDirection())
        == tuple(round(float(item), 6) for item in mask.GetDirection())
    )
    if not same_geometry:
        mask = sitk.Resample(mask, image, sitk.Transform(), sitk.sitkNearestNeighbor, 0, mask.GetPixelID())
    image_array = sitk.GetArrayFromImage(image).astype("float32")
    mask_array = sitk.GetArrayFromImage(mask) == int(label)
    effective_dimension = int(effective_spatial_dimension or image.GetDimension())
    spacing = tuple(float(item) for item in image.GetSpacing())
    if effective_dimension == 2 and image_array.ndim == 3:
        squeeze_axis = int(force_2d_dimension if force_2d_dimension is not None else 0)
        if squeeze_axis < 0 or squeeze_axis >= image_array.ndim or int(image_array.shape[squeeze_axis]) != 1:
            raise PipelineInputError("effective 2D 通道没有可安全压缩的 singleton 空间轴。")
        image_array = np.squeeze(image_array, axis=squeeze_axis)
        mask_array = np.squeeze(mask_array, axis=squeeze_axis)
        itk_axis = len(spacing) - 1 - squeeze_axis
        spacing = tuple(value for index, value in enumerate(spacing) if index != itk_axis)
    if int(mask_array.sum()) == 0:
        raise PipelineInputError(f"Fast 特征引擎发现空 Mask label={int(label)}：{mask_path}")
    values = image_array[mask_array]
    if not bool(np.isfinite(values).all()):
        raise PipelineInputError(f"Fast 特征引擎发现 ROI 内 NaN/Inf：{image_path} / label={int(label)}")
    physical_element_measure = float(np.prod(spacing))
    coords = np.argwhere(mask_array)
    bbox_voxels = coords.max(axis=0) - coords.min(axis=0) + 1
    bbox_mm = [float(item) for item in reversed(bbox_voxels.tolist())]
    bbox_mm = [bbox_mm[index] * spacing[index] for index in range(len(bbox_mm))]
    while len(bbox_mm) < 3:
        bbox_mm.append(0.0)
    centered = values - float(np.mean(values))
    std = float(np.std(values))
    skewness = float(np.mean((centered / (std + 1e-8)) ** 3))
    kurtosis = float(np.mean((centered / (std + 1e-8)) ** 4))
    features = {
        "original_firstorder_VoxelCount": int(values.size),
        "original_firstorder_Mean": float(np.mean(values)),
        "original_firstorder_Std": std,
        "original_firstorder_Median": float(np.median(values)),
        "original_firstorder_Minimum": float(np.min(values)),
        "original_firstorder_Maximum": float(np.max(values)),
        "original_firstorder_P10": float(np.percentile(values, 10)),
        "original_firstorder_P90": float(np.percentile(values, 90)),
        "original_firstorder_Energy": float(np.sum(values.astype("float64") ** 2)),
        "original_firstorder_Skewness": skewness,
        "original_firstorder_Kurtosis": kurtosis,
    }
    if effective_dimension == 2:
        features.update(
            {
                "original_shape2D_PixelSurface": float(values.size * physical_element_measure),
                "original_shape2D_BoundingBoxX": bbox_mm[0],
                "original_shape2D_BoundingBoxY": bbox_mm[1],
            }
        )
    else:
        features.update(
            {
                "original_shape_VoxelVolume": float(values.size * physical_element_measure),
                "original_shape_BoundingBoxX": bbox_mm[0],
                "original_shape_BoundingBoxY": bbox_mm[1],
                "original_shape_BoundingBoxZ": bbox_mm[2],
            }
        )
    return features


def sanitize_feature_value(value: object) -> Tuple[object, int]:
    cleaned = clean_feature_value(value)
    if isinstance(cleaned, float):
        if not math.isfinite(cleaned):
            return None, 1
        return cleaned, 0
    if isinstance(cleaned, list):
        values = []
        nonfinite = 0
        for item in cleaned:
            item_cleaned, item_nonfinite = sanitize_feature_value(item)
            values.append(item_cleaned)
            nonfinite += item_nonfinite
        return values, nonfinite
    return cleaned, 0


def _new_extraction_runtime(engine: str) -> Dict[str, object]:
    _limit_native_worker_threads()
    runtime: Dict[str, object] = {
        "engine": engine,
        "extractorCache": {},
        "parameterSnapshots": {},
    }
    if engine != "fast":
        try:
            import SimpleITK as sitk
            from radiomics import featureextractor
        except Exception as exc:  # noqa: BLE001
            raise PipelineInputError(
                f"没有成功导入 PyRadiomics，请先完成环境部署。原始错误：{exc}"
            ) from exc
        runtime["sitk"] = sitk
        runtime["featureextractor"] = featureextractor
    return runtime


def _extractor_for_channel(
    runtime: Dict[str, object],
    channel: Dict[str, object],
    expert_settings: Optional[Path],
    explicit_label: Optional[int],
):
    sitk = runtime["sitk"]
    featureextractor = runtime["featureextractor"]
    extractor_cache = runtime["extractorCache"]
    parameter_snapshots = runtime["parameterSnapshots"]
    profile_id = str(channel.get("radiomics_profile_id") or "normalized_fixed_bin_width_0_25_v1")
    resolved_settings = expert_settings or profile_settings_path(profile_id)
    validated_adapter = channel.get("_validated_spatial_adapter") or {}
    spatial_dimension = int(
        validated_adapter.get("sourceSpatialDimension", channel.get("spatial_dimension", 0)) or 0
    )
    effective_spatial_dimension = int(
        validated_adapter.get(
            "effectiveSpatialDimension",
            channel.get("effective_spatial_dimension", spatial_dimension),
        )
        or spatial_dimension
    )
    force_2d = bool(validated_adapter.get("force2D", channel.get("force_2d", False)))
    force_2d_dimension = validated_adapter.get(
        "force2DDimension", channel.get("force_2d_dimension")
    )
    singleton_sitk_axis = validated_adapter.get(
        "singletonSitkAxis", channel.get("singleton_sitk_axis")
    )
    force_2d_spacing = None
    if force_2d:
        axis = int(singleton_sitk_axis)
        try:
            header = sitk.ImageFileReader()
            header.SetFileName(str(channel.get("image_path") or ""))
            header.ReadImageInformation()
            size = tuple(
                int(header.GetSize()[index]) for index in range(int(header.GetDimension()))
            )
            source_spacing = tuple(
                float(header.GetSpacing()[index])
                for index in range(int(header.GetDimension()))
            )
        except Exception as exc:  # noqa: BLE001
            raise PipelineInputError(
                f"无法读取 force2D 通道 spacing：{channel.get('image_path')}"
            ) from exc
        if axis < 0 or axis >= len(size) or size[axis] != 1:
            raise PipelineInputError(
                f"force2D 通道的声明 singleton 轴无效：{channel.get('channel_id')} / "
                f"axis={axis} / size={size}"
            )
        force_2d_spacing = source_spacing
    if not resolved_settings.exists():
        raise PipelineInputError(f"PyRadiomics 参数文件不存在：{resolved_settings}")
    cache_key = stable_payload_hash(
        {
            "profileId": profile_id,
            "settingsPath": str(resolved_settings.resolve()),
            "settingsSource": "expert" if expert_settings else "profile",
            "spatialDimension": spatial_dimension,
            "effectiveSpatialDimension": effective_spatial_dimension,
            "force2D": force_2d,
            "force2DDimension": force_2d_dimension,
            "singletonSitkAxis": singleton_sitk_axis,
            "force2DSpacing": force_2d_spacing,
            "executionAdapter": "collapse_to_native_2d" if force_2d else "native",
        }
    )
    if cache_key not in extractor_cache:
        extractor = featureextractor.RadiomicsFeatureExtractor(str(resolved_settings))
        if effective_spatial_dimension == 2:
            spacing = extractor.settings.get("resampledPixelSpacing")
            if spatial_dimension == 2 and isinstance(spacing, (list, tuple)) and len(spacing) == 3:
                extractor.settings["resampledPixelSpacing"] = list(spacing[:2])
            if force_2d:
                extractor.settings["force2D"] = False
                extractor.settings.pop("force2Ddimension", None)
                if isinstance(spacing, (list, tuple)) and len(spacing) == spatial_dimension:
                    extractor.settings["resampledPixelSpacing"] = [
                        value
                        for index, value in enumerate(spacing)
                        if index != int(singleton_sitk_axis)
                    ]
            if "shape" in extractor.enabledFeatures and "shape2D" not in extractor.enabledFeatures:
                extractor.enableFeatureClassByName("shape2D")
            extractor.enabledFeatures.pop("shape", None)
        else:
            extractor.enabledFeatures.pop("shape2D", None)
        extractor_cache[cache_key] = extractor
        snapshot = extractor_snapshot(
            extractor,
            profile_id=profile_id,
            settings_path=resolved_settings,
            source="expert" if expert_settings else "profile",
        )
        snapshot["executionLabelPolicy"] = (
            "explicit_single_label" if explicit_label is not None else "all_positive_labels"
        )
        snapshot["expertOverride"] = bool(expert_settings)
        snapshot["spatialAdapter"] = {
            "sourceDimension": spatial_dimension,
            "effectiveDimension": effective_spatial_dimension,
            "force2D": force_2d,
            "force2Ddimension": force_2d_dimension,
            "singletonSitkAxis": singleton_sitk_axis,
            "executionAdapter": "sitk_extract_dimension_collapse" if force_2d else "native",
        }
        snapshot["parameterHash"] = parameter_payload_hash(snapshot)
        parameter_snapshots[cache_key] = snapshot
    return extractor_cache[cache_key]


def _extract_patient(
    runtime: Dict[str, object],
    patient_id: str,
    channel_labels: List[Tuple[Dict[str, object], List[int]]],
    expert_settings: Optional[Path],
    explicit_label: Optional[int],
    progress_callback: Optional[ProgressCallback] = None,
    progress_offset: int = 0,
    progress_total: int = 0,
) -> Dict[str, object]:
    engine = str(runtime["engine"])
    feature_row: Dict[str, object] = {"ID": patient_id}
    shape_masks_seen = set()
    sequence_names = set()
    roi_label_values = set()
    nonfinite_feature_count = 0
    nonfinite_feature_examples: List[str] = []
    progress_names: List[str] = []
    local_completed = 0
    for channel, labels in channel_labels:
        channel_id = str(channel.get("channel_id") or "image")
        sequence_names.add(channel_id)
        image_path = str(channel.get("image_path") or "")
        mask_path = str(channel.get("mask_path") or "")
        if not image_path or not mask_path:
            raise PipelineInputError(
                f"channel_plan 缺少 image_path/mask_path：{patient_id}/{channel_id}"
            )
        execution_image = image_path
        execution_mask = mask_path
        if engine != "fast":
            execution_image, execution_mask = pyradiomics_execution_inputs(
                runtime["sitk"], channel, image_path, mask_path
            )
        for roi_label in labels:
            roi_label_values.add(int(roi_label))
            progress_name = f"{patient_id}/{channel_id}/roi-{int(roi_label)}"
            progress_names.append(progress_name)
            if progress_callback:
                progress_callback(
                    progress_offset + local_completed,
                    progress_total,
                    progress_name,
                )
            if engine == "fast":
                extracted = fast_sequence_features(
                    image_path,
                    mask_path,
                    int(roi_label),
                    effective_spatial_dimension=int(
                        channel.get(
                            "effective_spatial_dimension", channel.get("spatial_dimension", 0)
                        )
                        or 0
                    ),
                    force_2d_dimension=channel.get("force_2d_dimension"),
                )
            else:
                extractor = _extractor_for_channel(
                    runtime, channel, expert_settings, explicit_label
                )
                extracted = extractor.execute(
                    execution_image, execution_mask, label=int(roi_label)
                )
                validate_requested_image_types(
                    extractor, extracted, patient_id, channel_id
                )
            prefix = f"{safe_feature_prefix(channel_id)}__roi_{int(roi_label)}"
            shape_key = (str(Path(mask_path).resolve()).lower(), int(roi_label))
            for key, value in extracted.items():
                key_text = str(key)
                if key_text.startswith("diagnostics_"):
                    continue
                is_shape = "_shape_" in key_text or "_shape2D_" in key_text
                if is_shape and shape_key in shape_masks_seen:
                    continue
                cleaned, nonfinite = sanitize_feature_value(value)
                if nonfinite:
                    nonfinite_feature_count += int(nonfinite)
                    if len(nonfinite_feature_examples) < 50:
                        nonfinite_feature_examples.append(f"{progress_name}/{key_text}")
                feature_row[f"{prefix}__{key_text}"] = cleaned
            shape_masks_seen.add(shape_key)
            local_completed += 1
            if progress_callback:
                progress_callback(
                    progress_offset + local_completed,
                    progress_total,
                    progress_name,
                )
    return {
        "featureRow": feature_row,
        "sequenceNames": sorted(sequence_names),
        "roiLabels": sorted(roi_label_values),
        "nonFiniteFeatureCount": nonfinite_feature_count,
        "nonFiniteFeatureExamples": nonfinite_feature_examples,
        "progressNames": progress_names,
        "parameterSnapshots": dict(runtime["parameterSnapshots"]),
    }


def _extract_patient_worker(payload: Dict[str, object]) -> Dict[str, object]:
    """Spawn-safe entry point; no extractor or SimpleITK object crosses processes."""

    _limit_native_worker_threads()
    try:
        runtime = _new_extraction_runtime(str(payload["engine"]))
        return _extract_patient(
            runtime,
            str(payload["patientId"]),
            payload["channelLabels"],
            Path(str(payload["expertSettings"])) if payload.get("expertSettings") else None,
            payload.get("explicitLabel"),
        )
    except PipelineInputError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(
            "患者 %s 的影像组学特征提取失败：%s"
            % (payload.get("patientId", ""), exc)
        ) from exc


def _abort_process_pool(
    executor: object,
    futures: object,
    join_timeout_seconds: float = 5.0,
    owned_processes: Optional[object] = None,
) -> None:
    """Bounded teardown that only terminates verifiably executor-owned workers.

    A child appearing after a point-in-time ``active_children()`` snapshot is
    not proof that it belongs to this pool: another pipeline or library may
    have started it concurrently.  Callers therefore provide process objects
    captured from this executor, and the executor's own registry is the only
    fallback.  If a wrapper hides both sources we fail safe by cancelling the
    futures and shutting down without terminating an unverified child.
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
        # Without a verified process object there is nothing we can terminate
        # safely.  Do not block forever on a possibly hung hidden executor and
        # never substitute an active_children() scan for ownership proof.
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
    # Python 3.7 owns a QueueManagerThread/QueueFeederThread behind the
    # executor.  Once its workers are stopped, the standard blocking shutdown
    # must consume the sentinels and close those queues before process handles
    # are joined below; wait=False here races handle closure on Windows.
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


def _run_parallel_patient_jobs(
    patient_channels: List[Tuple[object, List[Tuple[Dict[str, object], List[int]]]]],
    engine: str,
    expert_settings: Optional[Path],
    explicit_label: Optional[int],
    worker_count: int,
    total: int,
    progress_callback: Optional[ProgressCallback],
    task_timeout_seconds: Optional[object] = None,
) -> List[Dict[str, object]]:
    """Run spawn-safe patient jobs and return results in manifest order."""

    indexed_results: Dict[int, Dict[str, object]] = {}
    futures: Dict[object, Tuple[int, float]] = {}
    timeout_seconds = resolve_radiomics_task_timeout(task_timeout_seconds)
    if patient_channels and int(worker_count) < 1:
        raise PipelineInputError(
            "当前可用内存不足以安全启动一个 PyRadiomics worker；请释放内存后重试。"
        )
    effective_workers = max(1, min(int(worker_count), len(patient_channels)))
    owned_processes = []
    owned_process_ids = set()
    try:
        executor = concurrent.futures.ProcessPoolExecutor(max_workers=effective_workers)
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("无法启动影像组学并行进程池：%s" % exc) from exc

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
        row, channel_labels = patient_channels[index]
        patient_id = str(row["ID"])
        payload = {
            "engine": engine,
            "patientId": patient_id,
            "channelLabels": channel_labels,
            "expertSettings": str(expert_settings) if expert_settings else "",
            "explicitLabel": explicit_label,
        }
        try:
            future = executor.submit(_extract_patient_worker, payload)
        except Exception as exc:  # noqa: BLE001
            remember_owned_processes()
            raise PipelineInputError("影像组学患者任务提交失败：%s" % exc) from exc
        remember_owned_processes()
        futures[future] = (index, time.monotonic())

    try:
        reported_completed = 0
        if patient_channels and progress_callback:
            row, channel_labels = patient_channels[0]
            patient_id = str(row["ID"])
            first_name = patient_id
            if channel_labels and channel_labels[0][1]:
                first_name = "%s/%s/roi-%d" % (
                    patient_id,
                    channel_labels[0][0].get("channel_id") or "image",
                    int(channel_labels[0][1][0]),
                )
            progress_callback(reported_completed, total, first_name)
        while next_index < len(patient_channels) and len(futures) < effective_workers:
            submit_one(next_index)
            next_index += 1

        while futures:
            now = time.monotonic()
            expired = [
                index
                for _, (index, started_at) in futures.items()
                if now - started_at >= timeout_seconds
            ]
            if expired:
                raise PipelineInputError(
                    "影像组学患者任务超过 %.1f 秒，已终止本次并行进程池。"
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
                names = result["progressNames"]
                reported_completed += len(names)
                if progress_callback and names:
                    progress_callback(reported_completed, total, str(names[-1]))
                if next_index < len(patient_channels):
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
        raise PipelineInputError("并行影像组学特征提取失败：%s" % exc) from exc
    else:
        executor.shutdown(wait=True)
    return [indexed_results[index] for index in range(len(patient_channels))]


def extract_features_from_manifest(
    manifest_path: object,
    output_csv: Optional[object] = None,
    settings_path: Optional[object] = None,
    label: Optional[int] = None,
    progress_callback: Optional[ProgressCallback] = None,
    limit: Optional[int] = None,
    engine: str = "pyradiomics",
    parallel_workers: Optional[object] = None,
    parallel_task_timeout_seconds: Optional[object] = None,
) -> Dict[str, object]:
    engine = str(engine or "pyradiomics").strip().lower()
    explicit_label = int(label) if label is not None and int(label) > 0 else None
    explicit_label_source = "argument" if explicit_label is not None else "all_positive_labels"

    manifest = load_manifest(manifest_path)
    outputs = manifest.get("outputs", {})
    matched_path = Path(str(outputs.get("preprocessedQueue") or outputs.get("matchedCohort", "")))
    if not matched_path.exists():
        raise PipelineInputError(f"没有找到匹配队列表：{matched_path}")

    queue = pd.read_csv(matched_path, encoding="utf-8-sig")
    if "status" in queue.columns:
        queue = queue[queue["status"].isin(["matched", "preprocessed", "copied"])].copy()
    if limit:
        queue = queue.head(int(limit)).copy()
    if queue.empty:
        raise PipelineInputError("匹配队列为空，无法提取影像组学特征。")

    provided_settings = Path(str(settings_path)) if settings_path else None
    expert_settings = provided_settings if engine != "fast" else None
    if provided_settings and not provided_settings.exists():
        raise PipelineInputError(f"PyRadiomics 参数文件不存在：{provided_settings}")
    if expert_settings and explicit_label is None:
        try:
            import yaml

            expert_payload = yaml.safe_load(expert_settings.read_text(encoding="utf-8")) or {}
            configured_label = (expert_payload.get("setting", {}) or {}).get("label")
            if configured_label is not None and int(configured_label) > 0:
                explicit_label = int(configured_label)
                explicit_label_source = "expert_settings"
        except (OSError, TypeError, ValueError):
            # PyRadiomics performs authoritative YAML validation below.  A
            # missing/invalid optional label here must not mask that message.
            pass

    patient_channels = []
    for _, row in queue.iterrows():
        channel_plan = channel_plan_for_row(row)
        if not channel_plan:
            raise PipelineInputError(f"没有可提取的 image/mask 通道：{row.get('ID', '')}")
        safe_ids = [safe_feature_prefix(item.get("channel_id")) for item in channel_plan]
        if len({item.casefold() for item in safe_ids}) != len(safe_ids):
            raise PipelineInputError(f"逻辑通道列名前缀冲突：{row.get('ID', '')} / {safe_ids}")
        for channel in channel_plan:
            validate_materialized_channel(channel)
            profile_settings_path(
                channel.get("radiomics_profile_id") or "normalized_fixed_bin_width_0_25_v1"
            )
        channel_labels = [(channel, requested_labels(channel, explicit_label)) for channel in channel_plan]
        patient_channels.append((row, channel_labels))

    parameter_snapshots: Dict[str, Dict[str, object]] = {}
    rows: List[Dict[str, object]] = []
    total = int(sum(len(labels) for _, channel_labels in patient_channels for _, labels in channel_labels))
    completed = 0
    sequence_names = set()
    roi_label_values = set()
    nonfinite_feature_count = 0
    nonfinite_feature_examples: List[str] = []
    parallelism = radiomics_parallelism_contract(
        len(patient_channels),
        configured_value=parallel_workers,
        timeout_value=parallel_task_timeout_seconds,
    )
    if engine == "fast":
        parallelism.update(
            {
                "effectiveWorkerCount": 1,
                "workerCount": 1,
                "reason": "fast_engine",
                "parallelUsed": False,
                "backend": "sequential",
                "memoryWorkerLimit": 1,
                "memoryCapacitySufficient": True,
            }
        )
    worker_count = int(parallelism["effectiveWorkerCount"])
    if worker_count < 1:
        raise PipelineInputError(
            "当前可用内存不足以安全启动一个 PyRadiomics worker；请释放内存后重试。"
        )
    use_parallel = bool(parallelism["parallelUsed"] and engine != "fast")
    use_isolated_process = bool(engine != "fast")

    def absorb_result(result: Dict[str, object], emit_progress: bool = True) -> None:
        nonlocal completed, nonfinite_feature_count
        rows.append(result["featureRow"])
        sequence_names.update(result["sequenceNames"])
        roi_label_values.update(result["roiLabels"])
        nonfinite_feature_count += int(result["nonFiniteFeatureCount"])
        remaining = max(0, 50 - len(nonfinite_feature_examples))
        nonfinite_feature_examples.extend(result["nonFiniteFeatureExamples"][:remaining])
        parameter_snapshots.update(result["parameterSnapshots"])
        names = result["progressNames"]
        completed += len(names)
        if emit_progress and progress_callback and names:
            progress_callback(completed, total, str(names[-1]))

    if use_isolated_process:
        parallel_results = _run_parallel_patient_jobs(
            patient_channels,
            engine,
            expert_settings,
            explicit_label,
            worker_count,
            total,
            progress_callback,
            task_timeout_seconds=parallelism["taskTimeoutSeconds"],
        )
        completed = 0
        for result in parallel_results:
            absorb_result(result, emit_progress=False)
    else:
        runtime = _new_extraction_runtime(engine)
        for row, channel_labels in patient_channels:
            patient_id = str(row["ID"])
            absorb_result(
                _extract_patient(
                    runtime,
                    patient_id,
                    channel_labels,
                    expert_settings,
                    explicit_label,
                    progress_callback,
                    completed,
                    total,
                ),
                emit_progress=False,
            )

    feature_table = pd.DataFrame(rows)
    output_path = Path(str(output_csv)) if output_csv else Path(str(manifest["outputs"]["outputDir"])) / "features.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    feature_table.to_csv(output_path, index=False, encoding="utf-8-sig")

    settings_payload = {
        "schema": "huangsir.radiomics.feature_extraction_parameters.v1",
        "engine": engine,
        "expertOverride": bool(expert_settings),
        "ignoredSettingsPath": str(provided_settings) if engine == "fast" and provided_settings else "",
        "explicitLabel": explicit_label,
        "explicitLabelSource": explicit_label_source,
        "profiles": list(parameter_snapshots.values()),
    }
    if engine == "fast":
        fast_profile_ids = sorted(
            {
                str(channel.get("radiomics_profile_id") or "normalized_fixed_bin_width_0_25_v1")
                for _, channel_labels in patient_channels
                for channel, _ in channel_labels
            }
        )
        settings_payload["profiles"] = [
            {
                "profileId": profile_id,
                "settingsSource": "fast_engine",
                "executionLabelPolicy": "explicit_single_label" if explicit_label is not None else "all_positive_labels",
                "note": "Fast engine does not discretize; it uses the same per-label ROI semantics as PyRadiomics.",
            }
            for profile_id in fast_profile_ids
        ]
    settings_payload["parameterHash"] = parameter_payload_hash(settings_payload)
    parameter_snapshot_path = output_path.with_name("feature_extraction_parameters.json")
    parameter_snapshot_path.write_text(json.dumps(settings_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    channel_counts = [len(channel_labels) for _, channel_labels in patient_channels]
    summary = {
        "ok": True,
        "output": str(output_path),
        "engine": engine,
        "samples": int(len(feature_table)),
        "features": max(0, int(len(feature_table.columns) - 1)),
        "channelsPerSampleMax": int(max(channel_counts)) if channel_counts else 0,
        "sequenceNames": sorted(sequence_names),
        "roiLabels": sorted(roi_label_values),
        "featureTypeCounts": feature_type_counts(list(feature_table.columns)),
        "settingsPath": str(expert_settings) if expert_settings else "",
        "settingsSource": "expert" if expert_settings else ("profile" if engine != "fast" else "fast_engine"),
        "expertOverride": bool(expert_settings),
        "parameterSnapshotPath": str(parameter_snapshot_path),
        "parameterHash": settings_payload["parameterHash"],
        "profileIds": sorted(
            {
                str(channel.get("radiomics_profile_id") or "normalized_fixed_bin_width_0_25_v1")
                for _, channel_labels in patient_channels
                for channel, _ in channel_labels
            }
        ),
        "nonFiniteFeatureCount": int(nonfinite_feature_count),
        "nonFiniteFeatureExamples": nonfinite_feature_examples,
        "workerCount": int(worker_count if use_parallel else 1),
        "parallelByPatient": bool(use_parallel),
        "parallelism": parallelism,
        "shapeDeduplication": "same materialized mask path and ROI label are emitted once per patient",
        "note": "pyradiomics 按患者进程并行，每个患者任务新建 runtime 并在任务内缓存 channel/profile extractor；fast 使用相同 label 语义，仅用于快速连通测试。",
    }
    summary_path = output_path.with_name("feature_extraction_summary.json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Extract PyRadiomics features from a matched queue manifest.")
    parser.add_argument("--manifest", required=True, help="Path to queue_manifest.json")
    parser.add_argument("--output", default="", help="Feature CSV output path")
    parser.add_argument("--settings", default="", help="Optional PyRadiomics YAML parameter file")
    parser.add_argument("--label", default=0, type=int, help="Optional positive Mask label; 0 extracts every positive label")
    parser.add_argument("--limit", default=0, type=int, help="Fast-mode sample limit")
    parser.add_argument("--engine", default="pyradiomics", choices=["pyradiomics", "fast"], help="Feature extraction engine")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        summary = extract_features_from_manifest(
            manifest_path=args.manifest,
            output_csv=args.output or None,
            settings_path=args.settings or None,
            label=args.label,
            limit=args.limit or None,
            engine=args.engine,
        )
    except PipelineInputError as exc:
        print("特征提取失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
