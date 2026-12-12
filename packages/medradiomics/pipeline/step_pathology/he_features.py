from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import multiprocessing
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

_NATIVE_THREAD_ENV_VARS = (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
for _thread_env_name in _NATIVE_THREAD_ENV_VARS:
    if multiprocessing.current_process().name == "MainProcess":
        os.environ.setdefault(_thread_env_name, "1")
    else:
        os.environ[_thread_env_name] = "1"

import pandas as pd

from medradiomics.pipeline.core.ai_runtime import run_ai_action
from medradiomics.pipeline.core.precomputed_provenance import (
    load_precomputed_feature_table,
    validate_precomputed_feature_provenance,
    verify_precomputed_table_snapshot,
)
from medradiomics.pipeline.core.protocols import load_protocol_config
from medradiomics.pipeline.core.research_readiness import merge_exploratory_readiness
from medradiomics.pipeline.core.queue_match import (
    ID_COLUMN,
    SURVIVAL_TIME_UNITS,
    PipelineInputError,
    clinical_export_without_identity,
    detect_clinical_schema,
    read_clinical_table,
    validate_selected_classification_target,
    validate_selected_survival_outcome,
)
from medradiomics.pipeline.core.safe_paths import (
    UnsafePathError,
    find_preferred_file_no_reparse,
    is_reparse_point,
    iter_files_no_reparse,
)
from medradiomics.pipeline.step_pathology.cellular_pathomics import (
    CELLULAR_PATHOMICS_FEATURE_COLUMNS,
    CELLULAR_PATHOMICS_VERSION,
    extract_cellular_pathomics_row,
)


HE_EXTENSIONS = {".svs", ".tif", ".tiff", ".ndpi", ".mrxs", ".scn", ".png", ".jpg", ".jpeg", ".bmp"}
TABLE_EXTENSIONS = {".csv", ".xlsx", ".xls"}

try:
    from PIL import Image as _PILImage

    _DECOMPRESSION_BOMB_ERRORS = (_PILImage.DecompressionBombError,)
except Exception:  # noqa: BLE001
    _DECOMPRESSION_BOMB_ERRORS = ()

# Per-slide feature extraction must record failures instead of aborting the whole
# stage.  ``DecompressionBombError`` is a direct ``Exception`` subclass (not
# OSError/ValueError/RuntimeError), so it has to be listed explicitly; otherwise a
# single oversized slide read through the PIL fallback crashes the entire run.
_SLIDE_FEATURE_ERRORS = (
    OSError,
    RuntimeError,
    ValueError,
    PipelineInputError,
) + _DECOMPRESSION_BOMB_ERRORS


def _describe_slide_feature_error(exc: BaseException) -> str:
    if _DECOMPRESSION_BOMB_ERRORS and isinstance(exc, _DECOMPRESSION_BOMB_ERRORS):
        return (
            "切片过大且未能用 OpenSlide 分层读取，触发 PIL 解码保护。"
            "请提供带金字塔的 WSI（如 .svs/.ndpi）或确认 OpenSlide 原生库可用。"
            "原始信息：%s" % exc
        )
    return str(exc)
ProgressCallback = Callable[[int, int, str], None]
HE_WORKERS_ENV = "HUANGSIR_HE_WORKERS"
HE_TASK_TIMEOUT_ENV = "HUANGSIR_HE_TASK_TIMEOUT_SECONDS"
DEFAULT_HE_WORKERS = 2
MAX_HE_WORKERS = 4
DEFAULT_HE_TASK_TIMEOUT_SECONDS = 2 * 60 * 60
MAX_PARALLEL_TASK_TIMEOUT_SECONDS = 24 * 60 * 60
HE_MIN_MEMORY_PER_WORKER_BYTES = 512 * 1024 * 1024
HE_BYTES_PER_THUMBNAIL_PIXEL_ESTIMATE = 160
PARALLEL_MEMORY_FRACTION = 0.5
PATHOMICS_ENGINE = "handcrafted_pathomics"
PATHOMICS_ALGORITHM_VERSION = "thumbnail_color_texture_v1"
PATHOMICS_FEATURE_FAMILIES = (
    "tissue_morphology",
    "rgb_distribution",
    "hed_stain",
    "grayscale_texture",
    "edge_structure",
)
PATHOMICS_FEATURE_COLUMNS = (
    "he_pathomics_slide_width",
    "he_pathomics_slide_height",
    "he_pathomics_slide_aspect_ratio",
    "he_pathomics_tissue_fraction",
    "he_pathomics_tissue_log_pixels",
    "he_pathomics_tissue_boundary_fraction",
    "he_pathomics_rgb_r_mean",
    "he_pathomics_rgb_g_mean",
    "he_pathomics_rgb_b_mean",
    "he_pathomics_rgb_r_std",
    "he_pathomics_rgb_g_std",
    "he_pathomics_rgb_b_std",
    "he_pathomics_rgb_r_p10",
    "he_pathomics_rgb_g_p10",
    "he_pathomics_rgb_b_p10",
    "he_pathomics_rgb_r_p50",
    "he_pathomics_rgb_g_p50",
    "he_pathomics_rgb_b_p50",
    "he_pathomics_rgb_r_p90",
    "he_pathomics_rgb_g_p90",
    "he_pathomics_rgb_b_p90",
    "he_pathomics_hematoxylin_mean",
    "he_pathomics_hematoxylin_std",
    "he_pathomics_eosin_mean",
    "he_pathomics_eosin_std",
    "he_pathomics_gray_mean",
    "he_pathomics_gray_std",
    "he_pathomics_gray_p10",
    "he_pathomics_gray_p50",
    "he_pathomics_gray_p90",
    "he_pathomics_gray_entropy",
    "he_pathomics_glcm_contrast",
    "he_pathomics_glcm_homogeneity",
    "he_pathomics_glcm_energy",
    "he_pathomics_glcm_entropy",
    "he_pathomics_edge_mean",
    "he_pathomics_edge_std",
    "he_pathomics_edge_high_fraction",
)


def resolve_he_workers(value: Optional[object] = None) -> int:
    """Resolve a conservative process count for independent slide thumbnails."""

    raw = os.environ.get(HE_WORKERS_ENV, "") if value is None else value
    if raw is None or str(raw).strip() == "":
        return DEFAULT_HE_WORKERS
    try:
        workers = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise PipelineInputError(
            "%s 必须是 1-%d 的整数。" % (HE_WORKERS_ENV, MAX_HE_WORKERS)
        ) from exc
    if workers < 1:
        return 1
    return min(workers, MAX_HE_WORKERS)


def resolve_he_task_timeout(value: Optional[object] = None) -> float:
    raw = os.environ.get(HE_TASK_TIMEOUT_ENV, "") if value is None else value
    if raw is None or str(raw).strip() == "":
        return float(DEFAULT_HE_TASK_TIMEOUT_SECONDS)
    try:
        seconds = float(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise PipelineInputError(
            "%s 必须是大于 0 且不超过 %d 的秒数。"
            % (HE_TASK_TIMEOUT_ENV, MAX_PARALLEL_TASK_TIMEOUT_SECONDS)
        ) from exc
    if not math.isfinite(seconds) or seconds <= 0 or seconds > MAX_PARALLEL_TASK_TIMEOUT_SECONDS:
        raise PipelineInputError(
            "%s 必须是大于 0 且不超过 %d 的秒数。"
            % (HE_TASK_TIMEOUT_ENV, MAX_PARALLEL_TASK_TIMEOUT_SECONDS)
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


def estimate_he_worker_memory_bytes(thumbnail_max_side: int) -> int:
    side = max(256, int(thumbnail_max_side))
    estimated = int(side * side * HE_BYTES_PER_THUMBNAIL_PIXEL_ESTIMATE)
    return max(HE_MIN_MEMORY_PER_WORKER_BYTES, estimated)


def he_parallelism_contract(
    slide_count: int,
    value: Optional[object] = None,
    fast_mode: bool = False,
    thumbnail_max_side: int = 1200,
    timeout_value: Optional[object] = None,
) -> Dict[str, object]:
    configured = resolve_he_workers(value)
    if value is not None and str(value).strip() != "":
        source = "argument"
    elif str(os.environ.get(HE_WORKERS_ENV, "") or "").strip():
        source = "environment.%s" % HE_WORKERS_ENV
    else:
        source = "default"
    count = max(0, int(slide_count))
    side = max(256, int(thumbnail_max_side))
    cpu_limit = max(1, int(os.cpu_count() or 1))
    available_memory = _available_memory_bytes()
    memory_per_worker = estimate_he_worker_memory_bytes(side)
    if available_memory is None:
        memory_limit = MAX_HE_WORKERS
    else:
        memory_limit = max(
            0,
            int(
                (int(available_memory) * PARALLEL_MEMORY_FRACTION)
                // memory_per_worker
            ),
        )
    thumbnail_limit = 1 if side >= 4096 else (2 if side >= 2048 else MAX_HE_WORKERS)
    task_limit = max(1, count)
    memory_capacity_sufficient = bool(memory_limit >= 1)
    effective = (
        max(
            1,
            min(configured, task_limit, cpu_limit, memory_limit, thumbnail_limit),
        )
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
    if count <= 1:
        effective = min(1, effective)
        reasons.append("slide_count")
    if thumbnail_limit < configured:
        reasons.append("thumbnail_memory_guard")
    if effective < configured:
        if task_limit < configured and "slide_count" not in reasons:
            reasons.append("slide_count")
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
        "reason": ",".join(dict.fromkeys(reasons)) if reasons else "configured_limit",
        "parallelUsed": parallel_used,
        "backend": "sequential" if fast_mode else "process",
        "scope": "he_slide_thumbnail_tasks",
        "nativeThreadsPerWorker": 1,
        "orderContract": "clinical_manifest_order",
        "taskCount": int(count),
        "cpuWorkerLimit": int(cpu_limit),
        "memoryWorkerLimit": int(memory_limit),
        "memoryCapacitySufficient": memory_capacity_sufficient,
        "thumbnailWorkerLimit": int(thumbnail_limit),
        "thumbnailMaxSide": int(side),
        "memoryPerWorkerBytes": int(memory_per_worker),
        "availableMemoryBytes": int(available_memory) if available_memory is not None else None,
        "taskTimeoutSeconds": float(resolve_he_task_timeout(timeout_value)),
    }


def he_execution_workers(
    slide_count: int,
    value: Optional[object] = None,
    fast_mode: bool = False,
    thumbnail_max_side: int = 1200,
) -> int:
    return int(
        he_parallelism_contract(
            slide_count,
            value=value,
            fast_mode=fast_mode,
            thumbnail_max_side=thumbnail_max_side,
        )["effectiveWorkerCount"]
    )


def _limit_native_worker_threads() -> None:
    for name in _NATIVE_THREAD_ENV_VARS:
        os.environ[name] = "1"


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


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
    raise PipelineInputError(f"HE 特征表只支持 .csv / .xlsx / .xls：{path}")


def _pathomics_integer_config(
    pathology_config: Dict[str, object],
    key: str,
    default: int,
) -> int:
    raw_value = pathology_config.get(key, default)
    if raw_value in (None, ""):
        raw_value = default
    if isinstance(raw_value, bool):
        raise PipelineInputError("HE 病理组学 %s 必须是整数。" % key)
    try:
        numeric = float(raw_value)
    except (TypeError, ValueError):
        raise PipelineInputError("HE 病理组学 %s 必须是整数。" % key)
    if not math.isfinite(numeric) or numeric != math.floor(numeric):
        raise PipelineInputError("HE 病理组学 %s 必须是整数。" % key)
    return int(numeric)


def pathomics_extraction_configuration(
    pathology_config: Dict[str, object]
) -> Dict[str, object]:
    """Return the exact non-DL extraction contract bound to provenance."""

    engine = str(pathology_config.get("engine", "") or "")
    if engine != PATHOMICS_ENGINE:
        raise PipelineInputError("HE 病理组学配置必须使用 handcrafted_pathomics 引擎。")
    algorithm_version = str(
        pathology_config.get("algorithmVersion", PATHOMICS_ALGORITHM_VERSION)
        or PATHOMICS_ALGORITHM_VERSION
    )
    if algorithm_version != PATHOMICS_ALGORITHM_VERSION:
        raise PipelineInputError(
            "HE 病理组学算法版本不受支持：%s" % algorithm_version
        )
    families_value = pathology_config.get(
        "featureFamilies", list(PATHOMICS_FEATURE_FAMILIES)
    )
    if not isinstance(families_value, (list, tuple)):
        raise PipelineInputError("HE 病理组学 featureFamilies 必须是固定有序数组。")
    families = [str(value) for value in families_value]
    if families != list(PATHOMICS_FEATURE_FAMILIES):
        raise PipelineInputError(
            "HE 病理组学 v1 必须使用完整固定 featureFamilies，不能删减或重排。"
        )
    max_side = _pathomics_integer_config(pathology_config, "thumbnailMaxSide", 1200)
    gray_levels = _pathomics_integer_config(pathology_config, "grayLevels", 16)
    min_tissue_pixels = _pathomics_integer_config(
        pathology_config, "minTissuePixels", 256
    )
    if max_side < 256 or max_side > 4096:
        raise PipelineInputError("HE 病理组学 thumbnailMaxSide 必须在 256-4096。")
    if gray_levels < 8 or gray_levels > 64:
        raise PipelineInputError("HE 病理组学 grayLevels 必须在 8-64。")
    if min_tissue_pixels < 32 or min_tissue_pixels > max_side * max_side:
        raise PipelineInputError("HE 病理组学 minTissuePixels 超出有效范围。")
    return {
        "engine": engine,
        "algorithmVersion": algorithm_version,
        "thumbnailMaxSide": max_side,
        "grayLevels": gray_levels,
        "minTissuePixels": min_tissue_pixels,
        "featureFamilies": families,
    }


def pathomics_normalization_configuration(
    pathology_config: Dict[str, object]
) -> Dict[str, object]:
    stain_normalization = str(
        pathology_config.get("stainNormalization", "none") or "none"
    ).lower()
    if stain_normalization != "none":
        raise PipelineInputError(
            "HE 病理组学 v1 仅支持 stainNormalization=none。"
        )
    return {
        "stainNormalization": stain_normalization,
        "scope": "wsi_thumbnail_tissue_pixels",
        "colorSpace": "RGB+HED",
    }


def _pathomics_glcm(gray, tissue_mask, gray_levels: int) -> Tuple[float, float, float, float]:
    import numpy as np

    quantized = np.minimum(
        gray_levels - 1,
        np.floor(np.asarray(gray, dtype=float) * float(gray_levels) / 256.0).astype(int),
    )
    pairs: List[Tuple[object, object]] = []
    horizontal = tissue_mask[:, :-1] & tissue_mask[:, 1:]
    vertical = tissue_mask[:-1, :] & tissue_mask[1:, :]
    if bool(horizontal.any()):
        pairs.append((quantized[:, :-1][horizontal], quantized[:, 1:][horizontal]))
    if bool(vertical.any()):
        pairs.append((quantized[:-1, :][vertical], quantized[1:, :][vertical]))
    matrix = np.zeros((gray_levels, gray_levels), dtype=float)
    for left, right in pairs:
        np.add.at(matrix, (left, right), 1.0)
        np.add.at(matrix, (right, left), 1.0)
    total = float(matrix.sum())
    if total <= 0:
        return 0.0, 0.0, 0.0, 0.0
    probability = matrix / total
    row, column = np.indices(probability.shape)
    difference = np.abs(row - column).astype(float)
    nonzero = probability > 0
    contrast = float(((difference ** 2) * probability).sum())
    homogeneity = float((probability / (1.0 + difference ** 2)).sum())
    energy = float(np.sqrt((probability ** 2).sum()))
    entropy = float(-(probability[nonzero] * np.log2(probability[nonzero])).sum())
    return contrast, homogeneity, energy, entropy


def _pathomics_hed_concentrations(tissue_rgb):
    """Return non-negative Ruifrok H/E/D concentrations for RGB pixels."""

    import numpy as np

    optical_density = -np.log((np.asarray(tissue_rgb, dtype=float) + 1.0) / 256.0)
    # Inverse of the row-wise H/E/D stain matrix.  Multiplication is not
    # transposed: each RGB optical-density row maps directly to H/E/D.
    hed_from_rgb = np.asarray(
        [
            [1.87798274, -1.00767869, -0.55611582],
            [-0.06590806, 1.13473037, -0.13552180],
            [-0.60190736, -0.48041419, 1.57358807],
        ],
        dtype=float,
    )
    return np.maximum(optical_density.dot(hed_from_rgb), 0.0)


def extract_handcrafted_pathomics_row(
    patient_id: str,
    slide_path: Path,
    pathology_config: Dict[str, object],
) -> Dict[str, object]:
    """Extract bounded thumbnail-level colour, stain, texture and shape features.

    This path deliberately contains no neural-network inference.  It is a
    classical, reproducible baseline and does not claim cellular segmentation,
    MIL, foundation embeddings or diagnostic-grade WSI interpretation.
    """

    import numpy as np

    from medradiomics.models.pathology.wsi_foundation import SlideReader, tissue_mask_from_thumbnail

    config = pathomics_extraction_configuration(pathology_config)
    max_side = int(config["thumbnailMaxSide"])
    gray_levels = int(config["grayLevels"])
    min_tissue_pixels = int(config["minTissuePixels"])

    reader = SlideReader(slide_path)
    try:
        slide_width, slide_height = reader.dimensions
        thumbnail = reader.thumbnail(max_side)
        rgb, tissue_mask = tissue_mask_from_thumbnail(thumbnail)
    finally:
        reader.close()

    tissue_count = int(tissue_mask.sum())
    if tissue_count < min_tissue_pixels:
        raise PipelineInputError(
            "HE 切片可识别组织像素不足（%d < %d）：%s"
            % (tissue_count, min_tissue_pixels, slide_path.name)
        )
    tissue_rgb = np.asarray(rgb[tissue_mask], dtype=float)
    gray_image = (
        np.asarray(rgb[:, :, 0], dtype=float) * 0.299
        + np.asarray(rgb[:, :, 1], dtype=float) * 0.587
        + np.asarray(rgb[:, :, 2], dtype=float) * 0.114
    )
    gray_values = gray_image[tissue_mask]

    interior = tissue_mask.copy()
    interior[0, :] = False
    interior[-1, :] = False
    interior[:, 0] = False
    interior[:, -1] = False
    if tissue_mask.shape[0] > 2 and tissue_mask.shape[1] > 2:
        core = tissue_mask[1:-1, 1:-1]
        interior[1:-1, 1:-1] = (
            core
            & tissue_mask[:-2, 1:-1]
            & tissue_mask[2:, 1:-1]
            & tissue_mask[1:-1, :-2]
            & tissue_mask[1:-1, 2:]
        )
    boundary_fraction = float((tissue_mask & ~interior).sum()) / float(tissue_count)

    # Only H and E are reported because DAB is not part of ordinary H&E.
    hed = _pathomics_hed_concentrations(tissue_rgb)

    gray_histogram = np.bincount(
        np.clip(np.floor(gray_values), 0, 255).astype(int), minlength=256
    ).astype(float)
    gray_probability = gray_histogram / max(float(gray_histogram.sum()), 1.0)
    gray_nonzero = gray_probability > 0
    gray_entropy = float(
        -(gray_probability[gray_nonzero] * np.log2(gray_probability[gray_nonzero])).sum()
    )
    glcm_contrast, glcm_homogeneity, glcm_energy, glcm_entropy = _pathomics_glcm(
        gray_image, tissue_mask, gray_levels
    )
    gradient_y, gradient_x = np.gradient(gray_image)
    edge_values = np.sqrt(gradient_x ** 2 + gradient_y ** 2)[tissue_mask]

    rgb_mean = tissue_rgb.mean(axis=0)
    rgb_std = tissue_rgb.std(axis=0)
    rgb_p10 = np.percentile(tissue_rgb, 10, axis=0)
    rgb_p50 = np.percentile(tissue_rgb, 50, axis=0)
    rgb_p90 = np.percentile(tissue_rgb, 90, axis=0)
    gray_p10, gray_p50, gray_p90 = np.percentile(gray_values, [10, 50, 90])

    values = [
        float(slide_width),
        float(slide_height),
        float(slide_width) / float(max(1, slide_height)),
        float(tissue_count) / float(max(1, tissue_mask.size)),
        float(np.log1p(tissue_count)),
        boundary_fraction,
        float(rgb_mean[0]),
        float(rgb_mean[1]),
        float(rgb_mean[2]),
        float(rgb_std[0]),
        float(rgb_std[1]),
        float(rgb_std[2]),
        float(rgb_p10[0]),
        float(rgb_p10[1]),
        float(rgb_p10[2]),
        float(rgb_p50[0]),
        float(rgb_p50[1]),
        float(rgb_p50[2]),
        float(rgb_p90[0]),
        float(rgb_p90[1]),
        float(rgb_p90[2]),
        float(hed[:, 0].mean()),
        float(hed[:, 0].std()),
        float(hed[:, 1].mean()),
        float(hed[:, 1].std()),
        float(gray_values.mean()),
        float(gray_values.std()),
        float(gray_p10),
        float(gray_p50),
        float(gray_p90),
        gray_entropy,
        glcm_contrast,
        glcm_homogeneity,
        glcm_energy,
        glcm_entropy,
        float(edge_values.mean()),
        float(edge_values.std()),
        float((edge_values > 20.0).mean()),
    ]
    if len(values) != len(PATHOMICS_FEATURE_COLUMNS):
        raise PipelineInputError("HE 病理组学特征契约内部维度不一致。")
    if not bool(np.isfinite(np.asarray(values, dtype=float)).all()):
        raise PipelineInputError("HE 病理组学特征包含 NaN 或 Inf：%s" % slide_path.name)
    return {ID_COLUMN: patient_id, **dict(zip(PATHOMICS_FEATURE_COLUMNS, values))}


def _extract_pathomics_worker(payload: Dict[str, object]) -> Dict[str, object]:
    """Spawn-safe slide worker returning an explicit success/failure outcome."""

    _limit_native_worker_threads()
    patient_id = str(payload["patientId"])
    slide_path = str(payload["slidePath"])
    try:
        return {
            "ok": True,
            "featureRow": extract_handcrafted_pathomics_row(
                patient_id,
                Path(slide_path),
                dict(payload["pathologyConfig"]),
            ),
            "patientId": patient_id,
            "slidePath": slide_path,
        }
    except _SLIDE_FEATURE_ERRORS as exc:
        return {
            "ok": False,
            "patientId": patient_id,
            "slidePath": slide_path,
            "reason": _describe_slide_feature_error(exc),
        }


def _abort_process_pool(
    executor: object,
    futures: object,
    join_timeout_seconds: float = 5.0,
    owned_processes: Optional[object] = None,
) -> None:
    """Stop only workers whose ownership can be proven by this executor.

    A child that appears after a baseline snapshot may belong to another pool,
    so an ``active_children()`` delta is intentionally never used as evidence.
    If private executor state is hidden and no process objects were explicitly
    captured, teardown fails safe without terminating an unverified child.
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
    # Let the executor's own manager/feeder threads close their queues before
    # joining process handles; Python 3.7 wait=False can race WinError 6.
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


def _run_pathomics_jobs(
    matched_rows: List[Dict[str, object]],
    pathology_config: Dict[str, object],
    worker_count: int,
    progress_callback: Optional[ProgressCallback],
    task_timeout_seconds: Optional[object] = None,
    force_process_isolation: bool = False,
) -> List[Dict[str, object]]:
    payloads = [
        {
            "patientId": str(row[ID_COLUMN]),
            "slidePath": str(row["he_path"]),
            "pathologyConfig": dict(pathology_config),
        }
        for row in matched_rows
    ]
    total = len(payloads)
    if payloads and int(worker_count) < 1:
        raise PipelineInputError(
            "当前可用内存不足以安全启动一个 HE worker；请释放内存后重试。"
        )
    if progress_callback:
        progress_callback(0, total, "准备 HE 切片特征批次")
    if (total <= 1 or worker_count <= 1) and not force_process_isolation:
        outcomes = []
        for completed, payload in enumerate(payloads, start=1):
            outcomes.append(_extract_pathomics_worker(payload))
            if progress_callback:
                progress_callback(completed, total, "HE 切片特征计算")
        return outcomes

    indexed_outcomes: Dict[int, Dict[str, object]] = {}
    futures: Dict[object, Tuple[int, float]] = {}
    timeout_seconds = resolve_he_task_timeout(task_timeout_seconds)
    effective_workers = max(1, min(int(worker_count), total))
    owned_processes = []
    owned_process_ids = set()
    try:
        executor = concurrent.futures.ProcessPoolExecutor(max_workers=effective_workers)
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("无法启动 HE 并行进程池：%s" % exc) from exc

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
            future = executor.submit(_extract_pathomics_worker, payloads[index])
        except Exception as exc:  # noqa: BLE001
            remember_owned_processes()
            raise PipelineInputError("HE 切片任务提交失败：%s" % exc) from exc
        remember_owned_processes()
        futures[future] = (index, time.monotonic())

    try:
        completed = 0
        while next_index < total and len(futures) < effective_workers:
            submit_one(next_index)
            next_index += 1
        while futures:
            now = time.monotonic()
            if any(
                now - started_at >= timeout_seconds
                for _, started_at in futures.values()
            ):
                raise PipelineInputError(
                    "HE 切片任务超过 %.1f 秒，已终止本次并行进程池。"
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
                indexed_outcomes[index] = future.result()
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, "HE 切片特征计算")
                if next_index < total:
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
        raise PipelineInputError("并行 HE 特征提取失败：%s" % exc) from exc
    else:
        executor.shutdown(wait=True)
    return [indexed_outcomes[index] for index in range(total)]


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def require_unique_patient_ids(table: pd.DataFrame, label: str) -> None:
    duplicate_mask = table[ID_COLUMN].duplicated(keep=False)
    if duplicate_mask.any():
        duplicate_patients = int(table.loc[duplicate_mask, ID_COLUMN].nunique())
        raise PipelineInputError(
            f"{label}存在重复 ID（{duplicate_patients} 个患者）；患者级特征表必须每个 ID 仅一行。"
        )


def patient_id_from_slide(path: Path) -> str:
    stem = path.stem.strip()
    lower = stem.lower()
    for suffix in ("_he", "-he", "_h&e", "-h&e", "_slide", "-slide", "_wsi", "-wsi"):
        if lower.endswith(suffix):
            return stem[: -len(suffix)].strip()
    return stem


def collect_he_slides(he_path: Path) -> Dict[str, Path]:
    if he_path.exists() and (he_path.is_symlink() or is_reparse_point(he_path)):
        raise PipelineInputError(f"HE 输入不能是符号链接或 junction：{he_path}")
    if he_path.is_file():
        if he_path.suffix.lower() not in HE_EXTENSIONS:
            raise PipelineInputError(f"HE 文件类型不支持：{he_path.suffix}")
        return {patient_id_from_slide(he_path): he_path}
    if not he_path.exists() or not he_path.is_dir():
        raise PipelineInputError(f"HE 路径不存在：{he_path}")
    slides = {}
    duplicates = {}
    try:
        candidates = iter_files_no_reparse(he_path)
        paths = list(candidates)
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    for path in paths:
        if path.suffix.lower() not in HE_EXTENSIONS:
            continue
        patient_id = patient_id_from_slide(path)
        if not patient_id:
            continue
        if patient_id in slides:
            duplicates.setdefault(patient_id, [str(slides[patient_id])]).append(str(path))
        else:
            slides[patient_id] = path
    if duplicates:
        preview = "、".join(sorted(duplicates.keys())[:8])
        raise PipelineInputError(f"HE 切片存在重复 ID：{preview}")
    return slides


def find_precomputed_he_table(he_path: Optional[object]) -> Optional[Path]:
    if not he_path:
        return None
    path = Path(str(he_path))
    preferred = [
        "he_features.csv",
        "he_features.xlsx",
        "pathology_features.csv",
        "pathology_features.xlsx",
        "features.csv",
        "features.xlsx",
    ]
    try:
        return find_preferred_file_no_reparse(
            path,
            preferred,
            ("*he*feature*.csv", "*pathology*feature*.csv", "*.csv", "*.xlsx"),
            direct_suffixes=TABLE_EXTENSIONS,
            missing_ok=True,
        )
    except UnsafePathError as exc:
        raise PipelineInputError("HE 预计算路径不安全：%s" % exc) from exc


def he_raw_embedding_dimension(pathology_config: Dict[str, object]) -> int:
    backbone = str(pathology_config.get("backbone", "") or "").strip().lower()
    # torchvision ResNet50 exposes a fixed 2048-dimensional penultimate layer;
    # a free-form config value must not be allowed to relabel a smaller table.
    if backbone == "resnet50_imagenet":
        return 2048
    explicit = pathology_config.get("embeddingDimensions")
    if explicit not in (None, ""):
        try:
            dimension = int(explicit)
        except (TypeError, ValueError) as exc:
            raise PipelineInputError("病理方案 embeddingDimensions 必须是正整数。") from exc
        if dimension <= 0:
            raise PipelineInputError("病理方案 embeddingDimensions 必须是正整数。")
        return dimension
    if backbone == "conch":
        return 512
    raise PipelineInputError(
        "当前病理模型无法从静态配置确定 embedding 维度；"
        "使用 HE 预计算特征前，请在受审计方案中明确 embeddingDimensions。"
    )


def he_expected_patient_feature_dimension(pathology_config: Dict[str, object]) -> int:
    supported_pooling = {"mean", "std", "max", "q25", "q75"}
    pooling = [
        str(value)
        for value in pathology_config.get("pooling", ["mean", "std"])
        if str(value) in supported_pooling
    ]
    if not pooling:
        raise PipelineInputError("病理方案没有可执行的 pooling，无法验证 HE 预计算特征维度。")
    # WSI 执行器为每种 pooling 输出完整 embedding，并追加一个 he_tile_count。
    return he_raw_embedding_dimension(pathology_config) * len(pooling) + 1


def he_precomputed_extraction_configuration(pathology_config: Dict[str, object]) -> Dict[str, object]:
    return {
        "engine": str(pathology_config.get("engine", "") or ""),
        "backbone": str(pathology_config.get("backbone", "") or ""),
        "modelId": str(pathology_config.get("modelId", "") or ""),
        "tileSize": int(pathology_config.get("tileSize", 224) or 224),
        "targetMagnification": float(pathology_config.get("targetMagnification", 20) or 20),
        "maxTilesPerSlide": int(pathology_config.get("maxTilesPerSlide", 256) or 256),
        "minTissueFraction": float(pathology_config.get("minTissueFraction", 0.35) or 0.35),
        "pooling": [str(value) for value in pathology_config.get("pooling", ["mean", "std"]) if str(value)],
        "aggregator": str(pathology_config.get("aggregator", "statistical_pooling") or "statistical_pooling"),
        "embeddingDimensions": he_raw_embedding_dimension(pathology_config),
    }


def he_precomputed_normalization_configuration(pathology_config: Dict[str, object]) -> Dict[str, object]:
    return {
        "stainNormalization": str(
            pathology_config.get("stainNormalization", "macenko") or "macenko"
        ).lower(),
        "scope": "tile_before_embedding",
    }


def load_precomputed_he_features(
    path: Path,
    clinical: pd.DataFrame,
    pathology_config: Optional[Dict[str, object]] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    table, table_snapshot = load_precomputed_feature_table(
        path,
        label="HE 预计算特征",
    )
    table.columns = [str(column).strip() for column in table.columns]
    if ID_COLUMN not in table.columns:
        lower_map = {column.lower(): column for column in table.columns}
        if "id" in lower_map:
            table = table.rename(columns={lower_map["id"]: ID_COLUMN})
        else:
            raise PipelineInputError(f"HE 特征表缺少 ID 列：{path}")
    table[ID_COLUMN] = table[ID_COLUMN].map(normalize_id)
    require_unique_patient_ids(table, "HE 预计算特征表")
    if not isinstance(pathology_config, dict) or not pathology_config:
        raise PipelineInputError("HE 预计算特征校验缺少当前病理特征配置，已拒绝正式运行。")
    engine = str(pathology_config.get("engine", "") or "")
    if engine == PATHOMICS_ENGINE:
        expected_model_id = ""
        expected_dimension = len(PATHOMICS_FEATURE_COLUMNS)
        extraction_config = pathomics_extraction_configuration(pathology_config)
        normalization_config = pathomics_normalization_configuration(pathology_config)
        require_model_asset = False
    elif engine == "wsi_foundation":
        expected_model_id = str(pathology_config.get("modelId", "") or "")
        if not expected_model_id:
            raise PipelineInputError("当前病理方案没有 modelId，无法验证 HE 预计算特征来源。")
        expected_dimension = he_expected_patient_feature_dimension(pathology_config)
        extraction_config = he_precomputed_extraction_configuration(pathology_config)
        normalization_config = he_precomputed_normalization_configuration(pathology_config)
        require_model_asset = True
    else:
        raise PipelineInputError("HE 预计算特征不支持当前病理引擎：%s" % (engine or "missing"))
    provenance = validate_precomputed_feature_provenance(
        path,
        table,
        table_snapshot,
        label="HE 预计算特征",
        expected_route="he",
        expected_kind="he_features",
        expected_model_id=expected_model_id,
        expected_embedding_dimension=expected_dimension,
        expected_extraction_configuration=extraction_config,
        expected_normalization=normalization_config,
        require_model_asset=require_model_asset,
    )
    if engine == PATHOMICS_ENGINE:
        actual_columns = [column for column in table.columns if column != ID_COLUMN]
        if actual_columns != list(PATHOMICS_FEATURE_COLUMNS):
            raise PipelineInputError(
                "HE 病理组学预计算表必须使用当前算法的固定特征列和顺序。"
            )
    wanted = clinical[[ID_COLUMN]].copy()
    require_unique_patient_ids(wanted, "HE Clinic 队列表")
    verify_precomputed_table_snapshot(table_snapshot, label="HE 预计算特征")
    merged = wanted.merge(table, on=ID_COLUMN, how="left", validate="one_to_one")
    if len(merged.columns) <= 1:
        raise PipelineInputError(f"HE 特征表没有可用特征列：{path}")
    missing = int(merged.drop(columns=[ID_COLUMN]).isna().all(axis=1).sum())
    return merged, {
        "mode": "precomputed_pathomics" if engine == PATHOMICS_ENGINE else "precomputed",
        "source": str(path),
        "missingRows": missing,
        "note": (
            "已验证外部 HE 特征的不可变表快照、schema 与病理提取配置"
            + ("；当前传统病理组学契约不依赖模型资产" if engine == PATHOMICS_ENGINE else "及实际模型资产")
            + "；该完整性证据仅支持探索性运行，不授予正式验证资格。"
        ),
        **provenance,
    }


def basic_slide_feature_row(patient_id: str, slide_path: Path) -> Dict[str, object]:
    stat = slide_path.stat()
    row: Dict[str, object] = {
        ID_COLUMN: patient_id,
        "he_file_size_mb": round(float(stat.st_size) / (1024 * 1024), 4),
        "he_file_ext_code": int(hashlib.md5(slide_path.suffix.lower().encode("utf-8")).hexdigest()[:6], 16) % 997,
        "he_path_depth": len(slide_path.parts),
    }
    if slide_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}:
        try:
            from PIL import Image

            with Image.open(slide_path) as image:
                row["he_image_width"] = int(image.width)
                row["he_image_height"] = int(image.height)
                row["he_aspect_ratio"] = float(image.width / max(1, image.height))
                thumbnail = image.convert("RGB")
                thumbnail.thumbnail((512, 512))
                pixels = pd.Series(list(thumbnail.getdata()))
                if not pixels.empty:
                    channels = pd.DataFrame(pixels.tolist(), columns=["r", "g", "b"])
                    row["he_thumbnail_r_mean"] = float(channels["r"].mean())
                    row["he_thumbnail_g_mean"] = float(channels["g"].mean())
                    row["he_thumbnail_b_mean"] = float(channels["b"].mean())
                    row["he_thumbnail_color_std"] = float(channels[["r", "g", "b"]].stack().std())
        except Exception:
            pass
    return row


def build_he_manifest(
    task_id: str,
    clinic_path: Path,
    he_path: Path,
    output_dir: Path,
    clinical: pd.DataFrame,
    matched: pd.DataFrame,
    unmatched: pd.DataFrame,
    feature_table: pd.DataFrame,
    schema: Dict[str, object],
) -> Dict[str, object]:
    queue_dir = output_dir / "he_queue"
    queue_dir.mkdir(parents=True, exist_ok=True)
    matched_path = queue_dir / "matched_he.csv"
    unmatched_path = queue_dir / "unmatched_he.csv"
    clinical_features_path = queue_dir / "clinical_features.csv"
    matched_clinical_path = queue_dir / "matched_clinical.csv"
    matched.to_csv(matched_path, index=False, encoding="utf-8-sig")
    unmatched.to_csv(unmatched_path, index=False, encoding="utf-8-sig")
    feature_columns = list(schema.get("featureColumns", []) or [])
    clinical[[ID_COLUMN] + feature_columns].to_csv(clinical_features_path, index=False, encoding="utf-8-sig")
    matched_export = clinical_export_without_identity(
        clinical[clinical[ID_COLUMN].isin(matched[ID_COLUMN])],
        schema,
    )
    matched_export.to_csv(matched_clinical_path, index=False, encoding="utf-8-sig")
    manifest = {
        "schema": "huangsir.radiomics.he_queue_manifest.v1",
        "taskId": task_id,
        "experimentId": "clinical_he",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "inputs": {"clinic": str(clinic_path), "hePath": str(he_path)},
        "outputs": {
            "outputDir": str(output_dir),
            "queueDir": str(queue_dir),
            "matchedCohort": str(matched_path),
            "unmatchedCohort": str(unmatched_path),
            "clinicalFeatures": str(clinical_features_path),
            "matchedClinical": str(matched_clinical_path),
            "heFeatures": str(output_dir / "he_features.csv"),
        },
        "counts": {
            "clinicalRows": int(len(clinical)),
            "matched": int(len(matched)),
            "unmatched": int(len(unmatched)),
            "heFeatures": max(0, int(len(feature_table.columns) - 1)),
        },
        "clinicalSchema": schema,
    }
    write_json(output_dir / "queue_manifest.json", manifest)
    return manifest


def extract_he_features_from_inputs(
    task_id: str,
    clinic_path: object,
    he_path: object,
    output_dir: object,
    protocol_config: Optional[Dict[str, object]] = None,
    survival_endpoint: object = "",
    positive_class: object = "",
    classification_target: object = "",
    survival_time_unit: object = "",
    progress_callback: Optional[ProgressCallback] = None,
    parallel_workers: Optional[object] = None,
    fast_mode: bool = False,
    parallel_task_timeout_seconds: Optional[object] = None,
) -> Dict[str, object]:
    clinic = Path(str(clinic_path))
    he_source = Path(str(he_path))
    out = Path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    selected_protocol = protocol_config or load_protocol_config(out, task_id, "clinical_he", create_default=True)
    protocol = selected_protocol.get("protocol", {}) if isinstance(selected_protocol.get("protocol", {}), dict) else {}

    clinical = read_clinical_table(clinic)
    schema = detect_clinical_schema(
        clinical,
        task_id,
        survival_endpoint=survival_endpoint,
        positive_class=positive_class,
        classification_target=classification_target,
        survival_time_unit=survival_time_unit,
    )
    if task_id == "survival" and schema.get("missingSurvivalColumns"):
        missing = "、".join(schema["missingSurvivalColumns"])
        raise PipelineInputError("生存任务至少需要一组完整结局对；当前缺少：" + missing)
    if task_id == "survival":
        validate_selected_survival_outcome(clinical, schema)
    else:
        validate_selected_classification_target(clinical, schema)

    pathology_config = protocol.get("pathology", {}) if isinstance(protocol.get("pathology", {}), dict) else {}
    precomputed = find_precomputed_he_table(he_source)
    if precomputed:
        if progress_callback:
            progress_callback(0, 1, "读取预计算 HE 特征")
        feature_table, meta = load_precomputed_he_features(precomputed, clinical, pathology_config=pathology_config)
        matched_ids = set(feature_table.loc[~feature_table.drop(columns=[ID_COLUMN]).isna().all(axis=1), ID_COLUMN])
        matched = pd.DataFrame({ID_COLUMN: [item for item in clinical[ID_COLUMN] if item in matched_ids], "status": "matched", "he_path": str(precomputed)})
        unmatched = pd.DataFrame({ID_COLUMN: [item for item in clinical[ID_COLUMN] if item not in matched_ids], "status": "missing_he"})
        feature_table = feature_table[feature_table[ID_COLUMN].isin(matched_ids)].reset_index(drop=True)
        meta["workerCount"] = 1
        parallelism = he_parallelism_contract(
            len(feature_table),
            value=parallel_workers,
            fast_mode=True,
            timeout_value=parallel_task_timeout_seconds,
        )
        parallelism["reason"] = "precomputed_features"
        meta["parallelism"] = parallelism
        if progress_callback:
            progress_callback(1, 1, "预计算 HE 特征已校验")
    else:
        slides = collect_he_slides(he_source)
        matched_rows = []
        unmatched_rows = []
        for patient_id in clinical[ID_COLUMN].tolist():
            slide = slides.get(patient_id)
            if slide:
                matched_rows.append({ID_COLUMN: patient_id, "status": "matched", "he_path": str(slide)})
            else:
                unmatched_rows.append({ID_COLUMN: patient_id, "status": "missing_he", "he_path": ""})
        if not matched_rows:
            raise PipelineInputError("没有任何 Clinic ID 与 HE 切片文件匹配。")
        matched = pd.DataFrame(matched_rows)
        unmatched = pd.DataFrame(unmatched_rows)
        pathology_engine = str(pathology_config.get("engine", "") or "")
        if pathology_engine == PATHOMICS_ENGINE:
            feature_rows = []
            failure_rows = []
            extraction_config = pathomics_extraction_configuration(pathology_config)
            parallelism = he_parallelism_contract(
                len(matched_rows),
                value=parallel_workers,
                fast_mode=fast_mode,
                thumbnail_max_side=int(extraction_config["thumbnailMaxSide"]),
                timeout_value=parallel_task_timeout_seconds,
            )
            worker_count = int(parallelism["effectiveWorkerCount"])
            if worker_count < 1:
                raise PipelineInputError(
                    "当前可用内存不足以安全启动一个 HE worker；请释放内存后重试。"
                )
            outcomes = _run_pathomics_jobs(
                matched_rows,
                pathology_config,
                worker_count,
                progress_callback,
                task_timeout_seconds=parallelism["taskTimeoutSeconds"],
                force_process_isolation=not fast_mode,
            )
            for outcome in outcomes:
                if bool(outcome.get("ok", False)):
                    feature_rows.append(dict(outcome["featureRow"]))
                else:
                    failure_rows.append(
                        {
                            ID_COLUMN: str(outcome["patientId"]),
                            "status": "pathomics_feature_failed",
                            "he_path": str(outcome["slidePath"]),
                            "reason": str(outcome.get("reason", "未知错误")),
                        }
                    )
            request = {
                "schema": "huangsir.radiomics.he_feature_request.v1",
                "action": "extract_handcrafted_pathomics",
                "status": (
                    "failed"
                    if not feature_rows
                    else ("completed_with_failures" if failure_rows else "completed")
                ),
                "createdAt": datetime.now().isoformat(timespec="seconds"),
                "slideDir": str(he_source),
                "protocolId": selected_protocol.get("protocolId", ""),
                "engine": PATHOMICS_ENGINE,
                "algorithmVersion": PATHOMICS_ALGORITHM_VERSION,
                "configuration": pathomics_extraction_configuration(pathology_config),
                "normalization": pathomics_normalization_configuration(pathology_config),
                "featureColumns": list(PATHOMICS_FEATURE_COLUMNS),
                "failedSlides": failure_rows,
                "notes": (
                    "非深度学习病理组学基线：组织区域、RGB/HED 染色、灰度 GLCM、"
                    "边缘和组织形态统计；不执行神经网络、embedding 或 MIL。"
                ),
            }
            write_json(out / "he_feature_request.json", request)
            if not feature_rows:
                preview = str(failure_rows[0].get("reason", "未知错误")) if failure_rows else "未知错误"
                raise PipelineInputError("所有 HE 切片的传统病理组学提取均失败：" + preview)
            feature_table = pd.DataFrame(
                feature_rows,
                columns=[ID_COLUMN] + list(PATHOMICS_FEATURE_COLUMNS),
            )
            successful_ids = set(feature_table[ID_COLUMN])
            matched = matched[matched[ID_COLUMN].isin(successful_ids)].reset_index(drop=True)
            if failure_rows:
                unmatched = pd.concat(
                    [unmatched, pd.DataFrame(failure_rows)],
                    ignore_index=True,
                    sort=False,
                )
            meta = {
                "mode": PATHOMICS_ENGINE,
                "source": str(he_source),
                "requestPath": str(out / "he_feature_request.json"),
                "algorithmVersion": PATHOMICS_ALGORITHM_VERSION,
                "failedSlides": len(failure_rows),
                "workerCount": int(min(worker_count, len(matched_rows))),
                "parallelism": parallelism,
                "note": (
                    "已生成传统 HE 病理组学特征；该缩略图级基线不包含深度学习，"
                    "也不宣称细胞分割、MIL 或诊断级 WSI 解释。"
                ),
            }
        elif pathology_engine == "wsi_foundation":
            if progress_callback:
                progress_callback(0, 1, "正在执行 WSI 基础模型")
            foundation_summary = run_ai_action(
                "pathology_wsi_foundation",
                {
                    "outputDir": str(out / "pathology_foundation"),
                    "slides": [{"ID": str(row[ID_COLUMN]), "path": str(row["he_path"])} for row in matched_rows],
                    "config": pathology_config,
                    "protocolId": selected_protocol.get("protocolId", ""),
                },
                out,
                timeout_seconds=24 * 60 * 60,
                request_name="pathology_wsi_foundation",
            )
            feature_source = Path(str(foundation_summary.get("featurePath", "") or ""))
            if not feature_source.exists():
                raise PipelineInputError("病理基础模型已返回，但没有生成 he_foundation_features.csv。")
            feature_table = read_table(feature_source)
            if ID_COLUMN not in feature_table.columns:
                raise PipelineInputError("病理基础模型特征表缺少 ID 列。")
            feature_table[ID_COLUMN] = feature_table[ID_COLUMN].map(normalize_id)
            require_unique_patient_ids(feature_table, "病理基础模型特征表")
            successful_ids = set(feature_table[ID_COLUMN])
            failed_rows = matched[~matched[ID_COLUMN].isin(successful_ids)].copy()
            if not failed_rows.empty:
                failed_rows["status"] = "wsi_feature_failed"
                unmatched = pd.concat([unmatched, failed_rows], ignore_index=True)
            matched = matched[matched[ID_COLUMN].isin(successful_ids)].reset_index(drop=True)

            # A tabular-slide run needs both representation learning and
            # an auditable classical branch.  Keep statistical pooling as the
            # foundation baseline, then add bounded thumbnail pathomics and
            # pixel-scale tile morphometry.  The latter deliberately uses
            # ``*_proxy`` names: without a validated cell classifier and MPP it
            # must not be reported as TIL density, TSR or nuclear grade.
            classical_config = {
                "engine": PATHOMICS_ENGINE,
                "algorithmVersion": PATHOMICS_ALGORITHM_VERSION,
                "thumbnailMaxSide": 1200,
                "grayLevels": 16,
                "minTissuePixels": 256,
                "stainNormalization": "none",
                "featureFamilies": list(PATHOMICS_FEATURE_FAMILIES),
            }
            classical_rows = []
            cellular_rows = []
            branch_failures = []
            embedding_dir = Path(
                str(foundation_summary.get("embeddingDir", "") or "")
            )
            for row in matched_rows:
                patient_id = str(row[ID_COLUMN])
                if patient_id not in successful_ids:
                    continue
                slide_path = Path(str(row["he_path"]))
                try:
                    classical_rows.append(
                        extract_handcrafted_pathomics_row(
                            patient_id,
                            slide_path,
                            classical_config,
                        )
                    )
                except _SLIDE_FEATURE_ERRORS as exc:
                    branch_failures.append(
                        {
                            ID_COLUMN: patient_id,
                            "branch": "thumbnail_pathomics",
                            "reason": _describe_slide_feature_error(exc),
                        }
                    )
                try:
                    cellular_rows.append(
                        extract_cellular_pathomics_row(
                            patient_id,
                            slide_path,
                            embedding_dir / (patient_id + ".npz"),
                            pathology_config,
                        )
                    )
                except _SLIDE_FEATURE_ERRORS as exc:
                    branch_failures.append(
                        {
                            ID_COLUMN: patient_id,
                            "branch": "tile_cellular_pathomics",
                            "reason": _describe_slide_feature_error(exc),
                        }
                    )
            branch_dir = out / "pathology_foundation"
            classical_path = branch_dir / "handcrafted_pathomics_features.csv"
            cellular_path = branch_dir / "cellular_pathomics_features.csv"
            if classical_rows:
                classical_table = pd.DataFrame(
                    classical_rows,
                    columns=[ID_COLUMN] + list(PATHOMICS_FEATURE_COLUMNS),
                )
                classical_table.to_csv(
                    classical_path,
                    index=False,
                    encoding="utf-8-sig",
                )
                feature_table = feature_table.merge(
                    classical_table,
                    on=ID_COLUMN,
                    how="left",
                    validate="one_to_one",
                )
            if cellular_rows:
                cellular_table = pd.DataFrame(
                    cellular_rows,
                    columns=[ID_COLUMN]
                    + list(CELLULAR_PATHOMICS_FEATURE_COLUMNS),
                )
                cellular_table.to_csv(
                    cellular_path,
                    index=False,
                    encoding="utf-8-sig",
                )
                feature_table = feature_table.merge(
                    cellular_table,
                    on=ID_COLUMN,
                    how="left",
                    validate="one_to_one",
                )
            branch_summary_path = branch_dir / "pathomics_branch_summary.json"
            branch_summary = {
                "schema": "huangsir.radiomics.pathology_multibranch_features.v1",
                "createdAt": datetime.now().isoformat(timespec="seconds"),
                "foundationFeaturePath": str(feature_source),
                "handcraftedPathomicsPath": (
                    str(classical_path) if classical_rows else ""
                ),
                "cellularPathomicsPath": (
                    str(cellular_path) if cellular_rows else ""
                ),
                "handcraftedAlgorithmVersion": PATHOMICS_ALGORITHM_VERSION,
                "cellularAlgorithmVersion": CELLULAR_PATHOMICS_VERSION,
                "handcraftedFeatures": len(PATHOMICS_FEATURE_COLUMNS),
                "cellularFeatures": len(CELLULAR_PATHOMICS_FEATURE_COLUMNS),
                "spatialScaleStatus": "pixel_only_no_mpp",
                "interpretation": (
                    "Cellular and gland measurements are classical pixel-scale "
                    "proxies. TIL density, TSR and physical-distance colocalization "
                    "remain unavailable until validated cell/compartment labels and "
                    "MPP evidence are provided."
                ),
                "failures": branch_failures,
            }
            write_json(branch_summary_path, branch_summary)
            foundation_summary["pathomicsBranch"] = branch_summary
            request = {
                "schema": "huangsir.radiomics.he_feature_request.v1",
                "action": "extract_he_multibranch_pathomics",
                "status": "completed_with_failures" if branch_failures else "completed",
                "createdAt": datetime.now().isoformat(timespec="seconds"),
                "slideDir": str(he_source),
                "protocolId": selected_protocol.get("protocolId", ""),
                "backbone": pathology_config.get("backbone", ""),
                "foundationSummary": foundation_summary.get("featurePath", ""),
                "pathomicsBranchSummary": str(branch_summary_path),
                "notes": (
                    "已执行组织检测、切块、染色归一化、所选病理模型 embedding、"
                    "传统缩略图病理组学和高分辨率 tile 形态代理特征。MIL、TME 物理量"
                    "及病理学家复核由结果证据层单独门控。"
                ),
            }
            write_json(out / "he_feature_request.json", request)
            meta = {
                "mode": "wsi_foundation_embeddings",
                "source": str(he_source),
                "requestPath": str(out / "he_feature_request.json"),
                "foundationSummary": foundation_summary,
                "workerCount": 1,
                "parallelism": {
                    **he_parallelism_contract(
                        len(matched_rows),
                        value=parallel_workers,
                        fast_mode=True,
                        timeout_value=parallel_task_timeout_seconds,
                    ),
                    "reason": "wsi_foundation_sidecar",
                    "scope": "wsi_foundation_sidecar",
                },
                "pathomicsBranchSummary": branch_summary,
                "note": (
                    "已生成 WSI 聚合 embedding、传统病理组学与 tile 级形态代理特征；"
                    "未成功切块或未完成形态计算的切片已写入失败清单。"
                ),
            }
            if progress_callback:
                progress_callback(1, 1, "WSI 基础模型特征已生成")
        else:
            raise PipelineInputError(
                "当前 HE 研究方案没有可执行的病理特征引擎：%s"
                % (pathology_engine or "missing")
            )

    output_path = out / "he_features.csv"
    feature_table.to_csv(output_path, index=False, encoding="utf-8-sig")
    manifest = build_he_manifest(task_id, clinic, he_source, out, clinical, matched, unmatched, feature_table, schema)
    summary = {
        "schema": "huangsir.radiomics.he_feature_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "output": str(output_path),
        "samples": int(len(feature_table)),
        "features": max(0, int(len(feature_table.columns) - 1)),
        "matched": int(len(matched)),
        "unmatched": int(len(unmatched)),
        "manifest": str(out / "queue_manifest.json"),
        "protocolId": selected_protocol.get("protocolId", ""),
        "protocolLabel": selected_protocol.get("protocolLabel", ""),
        **meta,
    }
    write_json(out / "he_feature_summary.json", summary)
    manifest.setdefault("outputs", {})["heSummary"] = str(out / "he_feature_summary.json")
    merge_exploratory_readiness(manifest, summary)
    write_json(out / "queue_manifest.json", manifest)
    return summary


def load_he_feature_summary(output_dir: object) -> Optional[Dict[str, object]]:
    path = Path(str(output_dir)) / "he_feature_summary.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare HE pathology feature table and queue manifest.")
    parser.add_argument("--task", default="survival", choices=["survival", "classification"])
    parser.add_argument("--clinic", required=True, help="Clinic table path")
    parser.add_argument("--he", required=True, help="HE slide folder or precomputed feature table")
    parser.add_argument("--output", required=True, help="Output folder")
    parser.add_argument(
        "--survival-endpoint",
        default="",
        choices=["", "OS", "PFS", "DFS"],
        help="Explicit OS/PFS/DFS endpoint when more than one pair is present",
    )
    parser.add_argument(
        "--survival-time-unit",
        default="",
        choices=[""] + list(SURVIVAL_TIME_UNITS),
        help="Explicit days/weeks/months/years follow-up unit; omitted legacy input is never guessed",
    )
    parser.add_argument("--positive-class", default="", help="Explicit positive class label for binary classification")
    parser.add_argument("--classification-target", default="", help="Explicit classification target column when multiple candidates are present")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        summary = extract_he_features_from_inputs(
            args.task,
            args.clinic,
            args.he,
            args.output,
            survival_endpoint=args.survival_endpoint,
            survival_time_unit=args.survival_time_unit,
            positive_class=args.positive_class,
            classification_target=args.classification_target,
        )
    except PipelineInputError as exc:
        print("HE 工作流失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
