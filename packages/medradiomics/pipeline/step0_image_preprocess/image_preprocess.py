from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import pandas as pd

from medradiomics.pipeline.core.imaging_profile import (
    CHANNEL_PLAN_VERSION,
    ImagingProfileError,
    classify_roi_values,
    resolve_channel_spatial_adapter,
)
from medradiomics.pipeline.core.manifest_output_binding import validate_manifest_output_binding
from medradiomics.pipeline.core.queue_match import ID_COLUMN, PipelineInputError
from medradiomics.pipeline.core.resilience import safe_remove_output_path


ProgressCallback = Callable[[int, int, str], None]

DEFAULT_PREPROCESS_CONFIG = {
    "schema": "huangsir.radiomics.image_preprocess_config.v2",
    "enabled": True,
    "normalizeMethod": "auto",
    "normalizationScope": "mask",
    "clipPercentiles": [1.0, 99.0],
    "resampleSpacing": None,
    "imageInterpolator": "sitkBSpline",
    "maskInterpolator": "sitkNearestNeighbor",
    "maskLabel": None,
    "forceMaskBinary": False,
    "copyIfNormalizeNone": True,
}

NORMALIZE_METHODS = ("auto", "zscore", "minmax", "none")
NORMALIZATION_SCOPES = ("mask", "nonzero", "whole")
IMAGE_INTERPOLATOR_NAMES = (
    "sitkNearestNeighbor",
    "sitkLinear",
    "sitkBSpline",
    "sitkGaussian",
    "sitkHammingWindowedSinc",
    "sitkCosineWindowedSinc",
    "sitkWelchWindowedSinc",
    "sitkLanczosWindowedSinc",
    "sitkBlackmanWindowedSinc",
)
MASK_INTERPOLATOR_NAMES = ("sitkNearestNeighbor", "sitkLabelGaussian")

PREPROCESS_PROFILE_DEFAULTS = {
    "ct_hu_preserve_v1": {
        "modality": "ct",
        "normalizeMethod": "none",
        "normalizationScope": "mask",
        "clipPercentiles": None,
    },
    "mr_roi_zscore_v1": {
        "modality": "mr",
        "normalizeMethod": "zscore",
        "normalizationScope": "mask",
        "clipPercentiles": [1.0, 99.0],
    },
    "us_roi_zscore_v1": {
        "modality": "us",
        "normalizeMethod": "zscore",
        "normalizationScope": "mask",
        "clipPercentiles": [1.0, 99.0],
    },
    "generic_roi_zscore_v1": {
        "modality": "unknown",
        "normalizeMethod": "zscore",
        "normalizationScope": "mask",
        "clipPercentiles": [1.0, 99.0],
    },
}


def stable_payload_hash(payload: object) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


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


def matched_queue_path(manifest: Dict[str, object]) -> Path:
    outputs = manifest.get("outputs", {})
    matched_path = outputs.get("matchedCohort") if isinstance(outputs, dict) else ""
    if not matched_path:
        raise PipelineInputError("队列清单缺少 outputs.matchedCohort。")
    path = Path(str(matched_path))
    if not path.exists():
        raise PipelineInputError(f"没有找到匹配队列表：{path}")
    return path


def load_preprocess_config(config_path: Optional[object] = None) -> Dict[str, object]:
    config = dict(DEFAULT_PREPROCESS_CONFIG)
    explicit_keys: List[str] = []
    if config_path:
        loaded = read_json(Path(str(config_path)), "影像预处理配置")
        if not isinstance(loaded, dict):
            raise PipelineInputError("影像预处理配置根节点必须是 JSON object。")
        explicit_keys = sorted(str(key) for key in loaded.keys() if key not in {"schema", "profiles"})
        config.update(loaded)
    config["expertOverrideKeys"] = explicit_keys
    return validate_preprocess_config(config, "影像预处理配置", allow_auto=True, validate_profiles=True)


def _resolved_choice(value: object, key: str, allowed: Tuple[str, ...], lower: bool = False) -> str:
    text = str(value or "").strip()
    resolved = text.lower() if lower else text
    if resolved not in allowed:
        raise PipelineInputError(
            "%s=%r 非法；可选 %s。" % (key, value, " / ".join(allowed))
        )
    return resolved


def resolved_clip_percentiles(value: object, key: str = "clipPercentiles") -> Optional[List[float]]:
    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise PipelineInputError("%s 必须是 null 或两个百分位数，例如 [1, 99]。" % key)
    if any(isinstance(item, bool) for item in value):
        raise PipelineInputError("%s 只能包含有限数值。" % key)
    try:
        low, high = (float(value[0]), float(value[1]))
    except (TypeError, ValueError) as exc:
        raise PipelineInputError("%s 只能包含有限数值。" % key) from exc
    if not math.isfinite(low) or not math.isfinite(high):
        raise PipelineInputError("%s 只能包含有限数值。" % key)
    if low < 0.0 or high > 100.0 or low >= high:
        raise PipelineInputError("%s 必须满足 0 <= low < high <= 100。" % key)
    return [low, high]


def validate_preprocess_config(
    config: Dict[str, object],
    label: str,
    allow_auto: bool,
    validate_profiles: bool = False,
    partial: bool = False,
) -> Dict[str, object]:
    if not isinstance(config, dict):
        raise PipelineInputError("%s 必须是 JSON object。" % label)
    validated = dict(config)
    for boolean_key in ("enabled", "forceMaskBinary", "copyIfNormalizeNone"):
        if (not partial or boolean_key in validated) and not isinstance(validated.get(boolean_key), bool):
            raise PipelineInputError("%s.%s 必须是 JSON boolean（true/false）。" % (label, boolean_key))
    if not partial or "maskLabel" in validated:
        mask_label = validated.get("maskLabel")
        if mask_label is not None:
            if isinstance(mask_label, bool) or not isinstance(mask_label, int):
                raise PipelineInputError("%s.maskLabel 必须是 null 或正整数。" % label)
            if mask_label <= 0 or mask_label > 0xFFFFFFFF:
                raise PipelineInputError("%s.maskLabel 必须位于 UInt32 正整数范围。" % label)
            validated["maskLabel"] = int(mask_label)
    method_allowed = NORMALIZE_METHODS if allow_auto else tuple(
        item for item in NORMALIZE_METHODS if item != "auto"
    )
    if not partial or "normalizeMethod" in validated:
        validated["normalizeMethod"] = _resolved_choice(
            validated.get("normalizeMethod"), "%s.normalizeMethod" % label, method_allowed, lower=True
        )
    if not partial or "normalizationScope" in validated:
        validated["normalizationScope"] = _resolved_choice(
            validated.get("normalizationScope"),
            "%s.normalizationScope" % label,
            NORMALIZATION_SCOPES,
            lower=True,
        )
    if not partial or "clipPercentiles" in validated:
        validated["clipPercentiles"] = resolved_clip_percentiles(
            validated.get("clipPercentiles"), "%s.clipPercentiles" % label
        )
    if not partial or "imageInterpolator" in validated:
        validated["imageInterpolator"] = _resolved_choice(
            validated.get("imageInterpolator"),
            "%s.imageInterpolator" % label,
            IMAGE_INTERPOLATOR_NAMES,
        )
    if not partial or "maskInterpolator" in validated:
        validated["maskInterpolator"] = _resolved_choice(
            validated.get("maskInterpolator"),
            "%s.maskInterpolator" % label,
            MASK_INTERPOLATOR_NAMES,
        )
    if validate_profiles:
        profiles = validated.get("profiles", {})
        if profiles is None:
            profiles = {}
        if not isinstance(profiles, dict):
            raise PipelineInputError("%s.profiles 必须是 JSON object。" % label)
        validated_profiles = {}
        for profile_id, profile in profiles.items():
            if not isinstance(profile, dict):
                raise PipelineInputError("%s.profiles.%s 必须是 JSON object。" % (label, profile_id))
            validated_profiles[str(profile_id)] = validate_preprocess_config(
                dict(profile),
                "%s.profiles.%s" % (label, profile_id),
                allow_auto=False,
                partial=True,
            )
        validated["profiles"] = validated_profiles
    return validated


def profile_config_for_channel(config: Dict[str, object], channel: Dict[str, object]) -> Dict[str, object]:
    profile_id = str(channel.get("preprocess_profile_id") or "generic_roi_zscore_v1")
    profile = dict(PREPROCESS_PROFILE_DEFAULTS.get(profile_id, PREPROCESS_PROFILE_DEFAULTS["generic_roi_zscore_v1"]))
    custom_profiles = config.get("profiles", {})
    if isinstance(custom_profiles, dict) and isinstance(custom_profiles.get(profile_id), dict):
        profile.update(custom_profiles[profile_id])

    effective = dict(config)
    explicit_keys = set(str(item) for item in config.get("expertOverrideKeys", []))
    for key, value in profile.items():
        if key not in explicit_keys:
            effective[key] = value
    if str(effective.get("normalizeMethod", "auto")).lower() == "auto":
        effective["normalizeMethod"] = profile.get("normalizeMethod", "zscore")
    effective["preprocessProfileId"] = profile_id
    effective["modality"] = str(channel.get("modality") or profile.get("modality") or "unknown")
    effective["expertOverrideKeys"] = sorted(explicit_keys)
    return validate_preprocess_config(
        effective,
        "通道 %s" % str(channel.get("channel_id") or "default"),
        allow_auto=False,
    )


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def load_matched_queue(manifest: Dict[str, object]) -> pd.DataFrame:
    table = pd.read_csv(matched_queue_path(manifest), encoding="utf-8-sig")
    if "status" in table.columns:
        table = table[table["status"] == "matched"].copy()
    required = {ID_COLUMN, "image_path", "mask_path"}
    missing = sorted(required - set(table.columns))
    if missing:
        raise PipelineInputError("匹配队列表缺少列：" + "、".join(missing))
    table[ID_COLUMN] = table[ID_COLUMN].map(normalize_id)
    if table.empty:
        raise PipelineInputError("匹配队列为空，无法做影像预处理。")
    return table


def import_imaging_stack():
    try:
        import numpy as np
        import SimpleITK as sitk
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("影像预处理需要 SimpleITK 和 NumPy，请先完成环境部署。") from exc
    return np, sitk


def optional_index(value: object) -> Optional[int]:
    if value in (None, "", "null"):
        return None
    if pd.isna(value):
        return None
    index = int(value)
    if index < 0:
        raise PipelineInputError("frame/component selector 必须是从 0 开始的非负整数。")
    return index


def materialize_scalar(sitk, image, frame_index: object = None, component_index: object = None):
    """Use the intake contract helper while retaining compatibility with older manifests."""

    frame = optional_index(frame_index)
    component = optional_index(component_index)
    try:
        from medradiomics.pipeline.core.imaging_profile import materialize_scalar_image

        return materialize_scalar_image(
            sitk,
            image,
            frame_index=frame,
            component_index=component,
        )
    except ImportError:
        pass

    components = int(image.GetNumberOfComponentsPerPixel())
    if components > 1:
        if component is None:
            if components != 1:
                raise PipelineInputError("矢量 NIfTI 缺少 image_component/mask_component 通道选择器。")
        if component is not None and component >= components:
            raise PipelineInputError(f"component={component} 超出矢量通道数 {components}。")
        image = sitk.VectorIndexSelectionCast(image, int(component or 0))

    dimension = int(image.GetDimension())
    if dimension > 3:
        if frame is None:
            raise PipelineInputError("4D NIfTI 缺少 image_frame/mask_frame 通道选择器。")
        axis = dimension - 1
        size = list(image.GetSize())
        if frame >= int(size[axis]):
            raise PipelineInputError(f"frame={frame} 超出第 {axis + 1} 维长度 {size[axis]}。")
        index = [0] * dimension
        index[axis] = frame
        size[axis] = 0
        image = sitk.Extract(image, size, index)
    if int(image.GetDimension()) not in {2, 3} or int(image.GetNumberOfComponentsPerPixel()) != 1:
        raise PipelineInputError("影像逻辑通道必须物化为 2D/3D scalar NIfTI。")
    return image


def parse_json_object(value: object) -> object:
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

        parsed = parse_channel_plan(row)
        if parsed:
            return [dict(item) for item in parsed]
    except ImagingProfileError as exc:
        raise PipelineInputError("队列中的 channel_plan 已损坏或不受支持：%s" % exc) from exc
    except ImportError:
        parsed = parse_json_object(row.get("channel_plan"))
        if isinstance(parsed, list):
            return [dict(item) for item in parsed if isinstance(item, dict)]

    image_channels = parse_channel_mapping(row, "image_channels", "image_path", "image")
    mask_channels = parse_channel_mapping(row, "mask_channels", "mask_path", "image")
    plan = []
    for channel_id in ordered_sequences(image_channels, mask_channels):
        mask_key = channel_id if channel_id in mask_channels else ("default" if "default" in mask_channels else next(iter(mask_channels), ""))
        if not mask_key:
            continue
        plan.append(
            {
                "channel_id": channel_id,
                "image_path": image_channels[channel_id],
                "mask_path": mask_channels[mask_key],
                "image_frame": None,
                "image_component": None,
                "mask_frame": None,
                "mask_component": None,
                "spatial_dimension": None,
                "modality": "unknown",
                "confidence": 0.0,
                "preprocess_profile_id": "generic_roi_zscore_v1",
                "radiomics_profile_id": "normalized_fixed_bin_width_0_25_v1",
                "roi_labels": [],
                "mask_binding": "exact" if mask_key == channel_id else "broadcast_default",
                "source_sequence": channel_id,
                "warnings": ["legacy_manifest_without_channel_plan"],
            }
        )
    return plan


def interpolator_from_name(sitk, name: object, allowed: Tuple[str, ...], label: str):
    resolved = _resolved_choice(name, label, allowed)
    if not hasattr(sitk, resolved):
        raise PipelineInputError("当前 SimpleITK 不支持 %s=%s。" % (label, resolved))
    return getattr(sitk, resolved)


def valid_spacing(value: object) -> Optional[Tuple[float, ...]]:
    if value in (None, "", []):
        return None
    if not isinstance(value, (list, tuple)):
        raise PipelineInputError("resampleSpacing 需要是空值或数字列表，例如 [1, 1, 1]。")
    spacing = tuple(float(item) for item in value)
    if not spacing or any(item <= 0 or not math.isfinite(item) for item in spacing):
        raise PipelineInputError("resampleSpacing 存在非法数值。")
    return spacing


def same_geometry(image, mask) -> bool:
    return (
        image.GetSize() == mask.GetSize()
        and tuple(round(v, 6) for v in image.GetSpacing()) == tuple(round(v, 6) for v in mask.GetSpacing())
        and tuple(round(v, 6) for v in image.GetOrigin()) == tuple(round(v, 6) for v in mask.GetOrigin())
        and tuple(round(v, 6) for v in image.GetDirection()) == tuple(round(v, 6) for v in mask.GetDirection())
    )


def resample_to_reference(sitk, moving, reference, interpolator, default_value=0):
    return sitk.Resample(
        moving,
        reference,
        sitk.Transform(),
        interpolator,
        default_value,
        moving.GetPixelID(),
    )


def resample_spacing(
    sitk,
    image,
    spacing: Iterable[float],
    interpolator,
    default_value=0,
    preserve_singleton_axes: Optional[Iterable[int]] = None,
):
    old_spacing = tuple(float(item) for item in image.GetSpacing())
    spacing = list(float(item) for item in spacing)
    if len(spacing) != len(old_spacing):
        raise PipelineInputError(f"目标 spacing 维度不一致：当前 {old_spacing}，目标 {spacing}")
    old_size = tuple(int(item) for item in image.GetSize())
    preserve_axes = sorted({int(item) for item in preserve_singleton_axes or []})
    for axis in preserve_axes:
        if axis < 0 or axis >= len(old_size) or old_size[axis] != 1:
            raise PipelineInputError(
                f"force2D singleton 轴无效：axis={axis}，size={old_size}。拒绝把伪 2D 数据扩成伪造切片。"
            )
        spacing[axis] = old_spacing[axis]
    spacing_tuple = tuple(spacing)
    new_size = [
        old_size[index]
        if index in preserve_axes
        else max(1, int(round(old_size[index] * old_spacing[index] / spacing_tuple[index])))
        for index in range(len(old_size))
    ]
    resampler = sitk.ResampleImageFilter()
    resampler.SetOutputSpacing(spacing_tuple)
    resampler.SetSize(new_size)
    resampler.SetOutputOrigin(image.GetOrigin())
    resampler.SetOutputDirection(image.GetDirection())
    resampler.SetInterpolator(interpolator)
    resampler.SetDefaultPixelValue(default_value)
    return resampler.Execute(image)


def safe_percentiles(np, values, percentiles: object) -> Tuple[float, float]:
    resolved = resolved_clip_percentiles(percentiles)
    if resolved is None:
        return float(np.min(values)), float(np.max(values))
    low, high = resolved
    return tuple(float(item) for item in np.percentile(values, [low, high]))


def normalize_image_array(np, image_array, mask_array, config: Dict[str, object]):
    method = _resolved_choice(
        config.get("normalizeMethod", "zscore"),
        "normalizeMethod",
        tuple(item for item in NORMALIZE_METHODS if item != "auto"),
        lower=True,
    )
    scope = _resolved_choice(
        config.get("normalizationScope", "mask"),
        "normalizationScope",
        NORMALIZATION_SCOPES,
        lower=True,
    )
    clip_percentiles = resolved_clip_percentiles(config.get("clipPercentiles"))
    if method == "none":
        return image_array.astype("float32"), {
            "method": "none",
            "scope": scope,
            "clipPercentiles": clip_percentiles,
        }

    if scope == "mask":
        scope_values = image_array[mask_array > 0]
    elif scope == "nonzero":
        scope_values = image_array[image_array != 0]
    elif scope == "whole":
        scope_values = image_array.reshape(-1)
    if scope_values.size == 0:
        scope_values = image_array.reshape(-1)
    if scope_values.size == 0:
        raise PipelineInputError("影像数组为空，无法归一化。")

    low, high = safe_percentiles(np, scope_values, clip_percentiles)
    clipped = np.clip(image_array.astype("float32"), low, high)
    clipped_scope = np.clip(scope_values.astype("float32"), low, high)

    if method == "zscore":
        mean = float(np.mean(clipped_scope))
        std = float(np.std(clipped_scope))
        if std <= 1e-8:
            std = 1.0
        normalized = (clipped - mean) / std
        return normalized.astype("float32"), {"method": method, "scope": scope, "clip": [low, high], "mean": mean, "std": std}
    if method == "minmax":
        min_value = float(np.min(clipped_scope))
        max_value = float(np.max(clipped_scope))
        denom = max(max_value - min_value, 1e-8)
        normalized = (clipped - min_value) / denom
        return normalized.astype("float32"), {"method": method, "scope": scope, "clip": [low, high], "min": min_value, "max": max_value}

    raise PipelineInputError(f"不支持的 normalizeMethod：{method}，可选 zscore / minmax / none。")


def validate_and_clean_image_array(np, image_array, mask_array, patient_id: str, channel_id: str):
    finite = np.isfinite(image_array)
    nonfinite_total = int((~finite).sum())
    nonfinite_roi = int(((~finite) & (mask_array > 0)).sum())
    if nonfinite_roi:
        raise PipelineInputError(
            f"ROI 内存在 {nonfinite_roi} 个 NaN/Inf 影像体素：{patient_id}/{channel_id}。"
        )
    cleaned = image_array.astype("float32", copy=True)
    if nonfinite_total:
        cleaned[~finite] = 0.0
    return cleaned, {
        "nonFiniteVoxelCount": nonfinite_total,
        "nonFiniteRoiVoxelCount": nonfinite_roi,
        "outsideRoiReplacedWithZero": nonfinite_total > 0,
    }


def validate_labelmap(np, mask_array, patient_id: str, channel_id: str):
    if not np.isfinite(mask_array).all():
        raise PipelineInputError(f"Mask 含 NaN/Inf：{patient_id}/{channel_id}")
    rounded = np.rint(mask_array)
    if not np.allclose(mask_array, rounded, atol=1e-6):
        raise PipelineInputError(f"Mask 必须是整数 labelmap：{patient_id}/{channel_id}")
    if np.any(rounded < 0):
        raise PipelineInputError(f"Mask label 必须为 0 或正整数：{patient_id}/{channel_id}")
    max_label = int(rounded.max()) if rounded.size else 0
    if max_label > 4294967295:
        raise PipelineInputError(f"Mask label 超出 UInt32 范围：{patient_id}/{channel_id}")
    assessment = classify_roi_values(rounded)
    if not bool(assessment.get("valid", False)):
        invalid = [
            "label=%s, voxels=%s, dimensions=%s"
            % (item.get("label"), item.get("voxelCount"), item.get("effectiveDimensions"))
            for item in assessment.get("labelStatistics", []) or []
            if not bool(item.get("valid", False))
        ]
        if invalid:
            raise PipelineInputError(
                "Mask 每个 ROI label 至少需要 2 个体素并跨越 2 个有效维度：%s/%s（%s）"
                % (patient_id, channel_id, "；".join(invalid))
            )
    cleaned = rounded.astype("uint32")
    labels = [int(item) for item in assessment.get("labels", []) or []]
    if not labels:
        raise PipelineInputError(f"Mask 没有正整数 ROI label：{patient_id}/{channel_id}")
    return cleaned, labels


def write_like(sitk, array, reference, path: Path, pixel_id) -> None:
    image = sitk.GetImageFromArray(array)
    image.CopyInformation(reference)
    if pixel_id is not None:
        image = sitk.Cast(image, pixel_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(image, str(path), True)


def safe_segment(value: object, fallback: str = "image") -> str:
    text = str(value or "").strip()
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^0-9A-Za-z_\-]+", "_", text).strip("_-")
    return text or fallback


def storage_segment(value: object, fallback: str) -> str:
    """Create a short, stable, collision-resistant private path component."""

    normalized = unicodedata.normalize("NFKC", str(value or "").strip())
    prefix = safe_segment(normalized, fallback=fallback)[:32]
    digest = hashlib.sha256(normalized.encode("utf-8", errors="surrogatepass")).hexdigest()[:24]
    return "%s__%s" % (prefix, digest)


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


def preprocess_pair(
    patient_id: str,
    channel: Dict[str, object],
    output_root: Path,
    config: Dict[str, object],
    mask_cache: Dict[str, Dict[str, object]],
) -> Dict[str, object]:
    np, sitk = import_imaging_stack()
    channel_id = str(channel.get("channel_id") or channel.get("source_sequence") or "image")
    image_path = Path(str(channel.get("image_path") or ""))
    mask_path = Path(str(channel.get("mask_path") or ""))
    if not image_path.exists():
        raise PipelineInputError(f"Image 不存在：{image_path}")
    if not mask_path.exists():
        raise PipelineInputError(f"Mask 不存在：{mask_path}")

    try:
        image = sitk.ReadImage(str(image_path))
        mask = sitk.ReadImage(str(mask_path))
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(f"读取 NIfTI 失败：{patient_id}/{channel_id}。请确认文件是真实 .nii.gz。") from exc

    try:
        image = materialize_scalar(
            sitk,
            image,
            frame_index=channel.get("image_frame"),
            component_index=channel.get("image_component"),
        )
        mask = materialize_scalar(
            sitk,
            mask,
            frame_index=channel.get("mask_frame"),
            component_index=channel.get("mask_component"),
        )
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, PipelineInputError):
            raise
        raise PipelineInputError(f"逻辑通道物化失败：{patient_id}/{channel_id}。{exc}") from exc
    if int(image.GetDimension()) != int(mask.GetDimension()):
        raise PipelineInputError(
            f"Image/Mask 空间维度不一致：{patient_id}/{channel_id} "
            f"({image.GetDimension()}D vs {mask.GetDimension()}D)。"
        )

    _, source_roi_labels = validate_labelmap(
        np,
        sitk.GetArrayFromImage(mask),
        patient_id,
        channel_id,
    )

    mask_resampled_to_image = False
    effective_config = profile_config_for_channel(config, channel)
    mask_interpolator_name = str(effective_config["maskInterpolator"])
    image_interpolator_name = str(effective_config["imageInterpolator"])
    mask_interpolator = interpolator_from_name(
        sitk,
        mask_interpolator_name,
        MASK_INTERPOLATOR_NAMES,
        "maskInterpolator",
    )
    image_interpolator = interpolator_from_name(
        sitk,
        image_interpolator_name,
        IMAGE_INTERPOLATOR_NAMES,
        "imageInterpolator",
    )
    if not same_geometry(image, mask):
        mask = resample_to_reference(sitk, mask, image, mask_interpolator, 0)
        mask_resampled_to_image = True

    target_spacing = valid_spacing(effective_config.get("resampleSpacing"))
    resampled_spacing = None
    if target_spacing:
        force_2d_axis = channel.get("singleton_sitk_axis") if bool(channel.get("force_2d", False)) else None
        if force_2d_axis is None and bool(channel.get("force_2d", False)):
            force_2d_dimension = int(channel.get("force_2d_dimension") or 0)
            force_2d_axis = int(image.GetDimension()) - 1 - force_2d_dimension
        preserve_axes = [int(force_2d_axis)] if force_2d_axis is not None else []
        image = resample_spacing(
            sitk,
            image,
            target_spacing,
            image_interpolator,
            0,
            preserve_singleton_axes=preserve_axes,
        )
        mask = resample_spacing(
            sitk,
            mask,
            target_spacing,
            mask_interpolator,
            0,
            preserve_singleton_axes=preserve_axes,
        )
        if preserve_axes and any(int(image.GetSize()[axis]) != 1 for axis in preserve_axes):
            raise PipelineInputError(
                f"标准化后 force2D singleton 轴不再为 1：{patient_id}/{channel_id}，size={image.GetSize()}"
            )
        resampled_spacing = list(image.GetSpacing())

    image_array = sitk.GetArrayFromImage(image).astype("float32")
    mask_array, roi_labels = validate_labelmap(
        np,
        sitk.GetArrayFromImage(mask),
        patient_id,
        channel_id,
    )
    try:
        image_spatial_adapter = resolve_channel_spatial_adapter(channel, image.GetSize(), image_array.shape)
        mask_spatial_adapter = resolve_channel_spatial_adapter(channel, mask.GetSize(), mask_array.shape)
    except ImagingProfileError as exc:
        raise PipelineInputError(f"标准化空间适配声明无效：{patient_id}/{channel_id}。{exc}") from exc
    for field in (
        "sourceSpatialDimension",
        "effectiveSpatialDimension",
        "force2D",
        "force2DDimension",
        "singletonSitkAxis",
    ):
        if image_spatial_adapter.get(field) != mask_spatial_adapter.get(field):
            raise PipelineInputError(f"标准化 Image/Mask 空间适配不一致：{patient_id}/{channel_id}/{field}")
    if bool(effective_config.get("forceMaskBinary", False)):
        resolved_mask_label = int(effective_config.get("maskLabel") or 1)
        mask_array = (mask_array == resolved_mask_label).astype("uint8")
        if not bool(mask_array.any()):
            raise PipelineInputError(
                f"Mask 没有找到 label={resolved_mask_label} 的体素：{patient_id}/{channel_id}"
            )
        roi_labels = [1]
    else:
        resolved_mask_label = None
        missing_roi_labels = sorted(set(source_roi_labels) - set(roi_labels))
        if missing_roi_labels:
            raise PipelineInputError(
                f"Mask 在标准化重采样后丢失 ROI label {missing_roi_labels}：{patient_id}/{channel_id}。"
                "请保留更接近原始的 spacing、先完成医学配准，或修复过小 ROI。"
            )

    image_array, image_quality = validate_and_clean_image_array(
        np,
        image_array,
        mask_array,
        patient_id,
        channel_id,
    )
    normalized_array, normalization = normalize_image_array(np, image_array, mask_array, effective_config)
    if not bool(np.isfinite(normalized_array).all()):
        raise PipelineInputError(f"归一化后影像仍含 NaN/Inf：{patient_id}/{channel_id}")

    patient_storage = storage_segment(patient_id, "patient")
    channel_storage = storage_segment(channel_id, "image")
    image_out = output_root / "images" / patient_storage / f"{channel_storage}.nii.gz"
    write_like(sitk, normalized_array, image, image_out, sitk.sitkFloat32)

    mask_cache_key = stable_payload_hash(
        {
            "path": str(mask_path.resolve()),
            "frame": optional_index(channel.get("mask_frame")),
            "component": optional_index(channel.get("mask_component")),
            "size": list(image.GetSize()),
            "spacing": list(image.GetSpacing()),
            "origin": list(image.GetOrigin()),
            "direction": list(image.GetDirection()),
            "binary": bool(effective_config.get("forceMaskBinary", False)),
            "maskLabel": resolved_mask_label,
            "maskInterpolator": mask_interpolator_name,
        }
    )
    cached_mask = mask_cache.get(mask_cache_key)
    if cached_mask:
        mask_out = Path(str(cached_mask["path"]))
        roi_labels = [int(item) for item in cached_mask["roiLabels"]]
    else:
        mask_out = output_root / "masks" / patient_storage / f"{channel_storage}_mask.nii.gz"
        mask_pixel_id = sitk.sitkUInt8 if bool(effective_config.get("forceMaskBinary", False)) else sitk.sitkUInt32
        write_like(sitk, mask_array, image, mask_out, mask_pixel_id)
        mask_cache[mask_cache_key] = {"path": str(mask_out), "roiLabels": list(roi_labels)}

    parameter_snapshot = {
        "preprocessProfileId": effective_config.get("preprocessProfileId"),
        "modality": effective_config.get("modality"),
        "normalizeMethod": str(normalization.get("method", effective_config.get("normalizeMethod"))),
        "normalizationScope": str(effective_config["normalizationScope"]),
        "clipPercentiles": effective_config.get("clipPercentiles"),
        "resampleSpacing": list(resampled_spacing or target_spacing) if target_spacing else None,
        "imageInterpolator": image_interpolator_name,
        "maskInterpolator": mask_interpolator_name,
        "forceMaskBinary": bool(effective_config.get("forceMaskBinary", False)),
        "maskLabel": resolved_mask_label,
        "expertOverrideKeys": effective_config.get("expertOverrideKeys", []),
        "spatialAdapter": image_spatial_adapter,
    }
    processed_channel = dict(channel)
    processed_channel.update(
        {
            "channel_id": channel_id,
            "image_path": str(image_out),
            "mask_path": str(mask_out),
            "image_frame": None,
            "image_component": None,
            "mask_frame": None,
            "mask_component": None,
            "spatial_dimension": int(image.GetDimension()),
            "effective_spatial_dimension": int(image_spatial_adapter["effectiveSpatialDimension"]),
            "force_2d": bool(image_spatial_adapter["force2D"]),
            "force_2d_dimension": image_spatial_adapter.get("force2DDimension"),
            "singleton_sitk_axis": image_spatial_adapter.get("singletonSitkAxis"),
            "image_spacing": list(image.GetSpacing()),
            "roi_labels": list(roi_labels),
            "source_roi_labels": list(source_roi_labels),
            "source_image_path": str(image_path),
            "source_mask_path": str(mask_path),
            "preprocess_parameter_hash": stable_payload_hash(parameter_snapshot),
        }
    )

    return {
        "sequence": channel_id,
        "channelPlan": processed_channel,
        "image_path": str(image_out),
        "mask_path": str(mask_out),
        "original_image_path": str(image_path),
        "original_mask_path": str(mask_path),
        "maskResampledToImage": mask_resampled_to_image,
        "resampledSpacing": resampled_spacing or "",
        "normalization": normalization,
        "roiLabels": roi_labels,
        "sourceRoiLabels": source_roi_labels,
        "preprocessProfileId": str(effective_config.get("preprocessProfileId") or ""),
        "radiomicsProfileId": str(channel.get("radiomics_profile_id") or ""),
        "parameterSnapshot": parameter_snapshot,
        "parameterHash": stable_payload_hash(parameter_snapshot),
        "qualityControl": image_quality,
        "imageSize": list(image.GetSize()),
        "imageSpacing": list(image.GetSpacing()),
    }


def preprocess_patient(row: pd.Series, output_root: Path, config: Dict[str, object]) -> Dict[str, object]:
    patient_id = str(row[ID_COLUMN])
    channel_plan = channel_plan_for_row(row)
    if not channel_plan:
        raise PipelineInputError(f"没有可处理的 image/mask 通道：{patient_id}")
    channel_ids = [str(item.get("channel_id") or "image") for item in channel_plan]
    safe_channel_ids = [safe_segment(item) for item in channel_ids]
    if (
        len({item.casefold() for item in channel_ids}) != len(channel_ids)
        or len({item.casefold() for item in safe_channel_ids}) != len(safe_channel_ids)
    ):
        raise PipelineInputError(f"逻辑通道 ID 不唯一或输出文件名冲突：{patient_id}/{channel_ids}")

    mask_cache: Dict[str, Dict[str, object]] = {}
    channel_results = [
        preprocess_pair(
            patient_id=patient_id,
            channel=channel,
            output_root=output_root,
            config=config,
            mask_cache=mask_cache,
        )
        for channel in channel_plan
    ]
    primary = channel_results[0]
    sequences = [str(item["sequence"]) for item in channel_results]
    image_out = {item["sequence"]: item["image_path"] for item in channel_results}
    mask_out = {item["sequence"]: item["mask_path"] for item in channel_results}
    original_images = {item["sequence"]: item["original_image_path"] for item in channel_results}
    original_masks = {item["sequence"]: item["original_mask_path"] for item in channel_results}
    return {
        ID_COLUMN: patient_id,
        "image_path": primary["image_path"],
        "mask_path": primary["mask_path"],
        "image_channels": json.dumps(image_out, ensure_ascii=False, sort_keys=True),
        "mask_channels": json.dumps(mask_out, ensure_ascii=False, sort_keys=True),
        "channel_plan": json.dumps([item["channelPlan"] for item in channel_results], ensure_ascii=False, sort_keys=True),
        "channel_plan_version": CHANNEL_PLAN_VERSION,
        "image_channel_count": len(channel_results),
        "image_sequences": "|".join(sequences),
        "original_image_path": primary["original_image_path"],
        "original_mask_path": primary["original_mask_path"],
        "original_image_channels": json.dumps(original_images, ensure_ascii=False, sort_keys=True),
        "original_mask_channels": json.dumps(original_masks, ensure_ascii=False, sort_keys=True),
        "status": "preprocessed",
        "maskResampledToImage": any(bool(item["maskResampledToImage"]) for item in channel_results),
        "resampledSpacing": json.dumps({item["sequence"]: item["resampledSpacing"] for item in channel_results}, ensure_ascii=False),
        "normalization": json.dumps({item["sequence"]: item["normalization"] for item in channel_results}, ensure_ascii=False),
        "roi_labels": json.dumps({item["sequence"]: item["roiLabels"] for item in channel_results}, ensure_ascii=False, sort_keys=True),
        "preprocess_profile_ids": json.dumps({item["sequence"]: item["preprocessProfileId"] for item in channel_results}, ensure_ascii=False, sort_keys=True),
        "radiomics_profile_ids": json.dumps({item["sequence"]: item["radiomicsProfileId"] for item in channel_results}, ensure_ascii=False, sort_keys=True),
        "preprocess_parameter_snapshots": json.dumps({item["sequence"]: item["parameterSnapshot"] for item in channel_results}, ensure_ascii=False, sort_keys=True),
        "preprocess_parameter_hashes": json.dumps({item["sequence"]: item["parameterHash"] for item in channel_results}, ensure_ascii=False, sort_keys=True),
        "image_quality_control": json.dumps({item["sequence"]: item["qualityControl"] for item in channel_results}, ensure_ascii=False, sort_keys=True),
        "imageSize": json.dumps({item["sequence"]: item["imageSize"] for item in channel_results}, ensure_ascii=False),
        "imageSpacing": json.dumps({item["sequence"]: item["imageSpacing"] for item in channel_results}, ensure_ascii=False),
    }


def validate_output_storage_keys(queue: pd.DataFrame) -> None:
    """Reject any queue that would target the same case/channel output path."""

    seen: Dict[str, Tuple[str, str]] = {}
    for _, row in queue.iterrows():
        patient_id = str(row[ID_COLUMN])
        channel_plan = channel_plan_for_row(row)
        for channel in channel_plan:
            channel_id = str(channel.get("channel_id") or "image")
            key = "%s/%s" % (
                storage_segment(patient_id, "patient").casefold(),
                storage_segment(channel_id, "image").casefold(),
            )
            owner = (patient_id, channel_id)
            previous = seen.get(key)
            if previous is not None:
                raise PipelineInputError(
                    "预处理输出键重复，拒绝覆盖患者数据：%s/%s 与 %s/%s"
                    % (previous[0], previous[1], patient_id, channel_id)
                )
            seen[key] = owner


def write_preprocess_request(output_dir: Path, config: Dict[str, object], config_path: Path) -> Path:
    request = {
        "schema": "huangsir.radiomics.image_preprocess_request.v1",
        "action": "preprocess_images",
        "status": "completed" if config.get("enabled", True) else "skipped",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "config": str(config_path),
        "notes": "后续 Radiomics、Deep Learning、生境模块优先读取 queue_manifest.outputs.preprocessedQueue。",
    }
    request_path = output_dir / "image_preprocess_request.json"
    write_json(request_path, request)
    return request_path


def update_manifest(manifest_path: Path, manifest: Dict[str, object], summary: Dict[str, object]) -> None:
    outputs = manifest.setdefault("outputs", {})
    outputs["imagePreprocessDir"] = summary["preprocessDir"]
    outputs["preprocessedQueue"] = summary["preprocessedQueue"]
    outputs["preprocessedImages"] = summary["preprocessedImagesDir"]
    outputs["preprocessedMasks"] = summary["preprocessedMasksDir"]
    manifest["imagePreprocess"] = {
        "schema": summary["schema"],
        "status": "completed",
        "createdAt": summary["createdAt"],
        "normalizeMethod": summary["normalizeMethod"],
        "normalizationScope": summary["normalizationScope"],
        "resampleSpacing": summary["resampleSpacing"],
        "samples": summary["samples"],
        "maxChannelsPerSample": summary["maxChannelsPerSample"],
        "sequenceNames": summary["sequenceNames"],
        "preprocessProfileIds": summary.get("preprocessProfileIds", []),
        "radiomicsProfileIds": summary.get("radiomicsProfileIds", []),
        "parameterHashes": summary.get("parameterHashes", []),
        "nonFiniteVoxelCount": summary.get("nonFiniteVoxelCount", 0),
        "summaryPath": summary["summaryPath"],
    }
    write_json(manifest_path, manifest)


def preprocess_images_from_manifest(
    manifest_path: object,
    config_path: Optional[object] = None,
    output_dir: Optional[object] = None,
    progress_callback: Optional[ProgressCallback] = None,
    limit: Optional[int] = None,
) -> Dict[str, object]:
    manifest_path = Path(str(manifest_path))
    manifest = load_queue_manifest(manifest_path)
    base_output_dir = Path(str(output_dir)) if output_dir else output_dir_from_manifest(manifest)
    validate_manifest_output_binding(
        manifest_path,
        manifest,
        base_output_dir,
        operation="影像预处理",
    )
    config = load_preprocess_config(config_path)
    base_output_dir.mkdir(parents=True, exist_ok=True)

    preprocess_dir = base_output_dir / "image_preprocess"
    output_root = preprocess_dir / "standardized"
    if preprocess_dir.exists():
        try:
            if preprocess_dir.resolve().parent != base_output_dir.resolve():
                raise PipelineInputError("拒绝清理非当前 Output 下的预处理目录：%s" % preprocess_dir)
            safe_remove_output_path(preprocess_dir, base_output_dir)
        except (OSError, PipelineInputError) as exc:
            raise PipelineInputError("无法清理上一轮预处理产物：%s" % exc) from exc
    output_root.mkdir(parents=True, exist_ok=True)
    config_out = base_output_dir / "image_preprocess_config.json"
    write_json(config_out, config)
    request_path = write_preprocess_request(base_output_dir, config, config_out)

    queue = load_matched_queue(manifest)
    if limit:
        queue = queue.head(int(limit)).copy()
    validate_output_storage_keys(queue)
    rows = []
    total = int(len(queue))

    processing_config = dict(config)
    if not bool(config.get("enabled", True)):
        # Disabling intensity preprocessing still materialises every logical
        # channel. Downstream engines must never receive a 4D/vector image.
        processing_config["normalizeMethod"] = "none"
        processing_config["expertOverrideKeys"] = sorted(
            set(str(item) for item in config.get("expertOverrideKeys", [])) | {"normalizeMethod"}
        )
    for index, (_, row) in enumerate(queue.iterrows(), start=1):
        patient_id = str(row[ID_COLUMN])
        if progress_callback:
            progress_callback(index - 1, total, patient_id)
        rows.append(preprocess_patient(row, output_root=output_root, config=processing_config))
        if progress_callback:
            progress_callback(index, total, patient_id)
    preprocessed = pd.DataFrame(rows)

    queue_path = preprocess_dir / "preprocessed_queue.csv"
    preprocessed.to_csv(queue_path, index=False, encoding="utf-8-sig")

    mask_resampled_count = int(sum(bool(item) for item in preprocessed.get("maskResampledToImage", [])))
    channel_counts = pd.to_numeric(preprocessed.get("image_channel_count", pd.Series(dtype=int)), errors="coerce").fillna(0).astype(int).tolist()
    sequence_names = sorted(
        {
            sequence
            for value in preprocessed.get("image_sequences", pd.Series(dtype=str)).tolist()
            for sequence in str(value).split("|")
            if sequence
        }
    )
    summary_path = preprocess_dir / "image_preprocess_summary.json"
    summary = {
        "schema": "huangsir.radiomics.image_preprocess_summary.v2",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "preprocessDir": str(preprocess_dir),
        "preprocessedQueue": str(queue_path),
        "preprocessedImagesDir": str(output_root / "images"),
        "preprocessedMasksDir": str(output_root / "masks"),
        "configPath": str(config_out),
        "requestPath": str(request_path),
        "summaryPath": str(summary_path),
        "samples": int(len(preprocessed)),
        "maxChannelsPerSample": int(max(channel_counts)) if channel_counts else 0,
        "minChannelsPerSample": int(min(channel_counts)) if channel_counts else 0,
        "sequenceNames": sequence_names,
        "normalizeMethod": str(config.get("normalizeMethod", "")),
        "normalizationScope": str(config.get("normalizationScope", "")),
        "clipPercentiles": config.get("clipPercentiles"),
        "resampleSpacing": config.get("resampleSpacing"),
        "maskLabel": config.get("maskLabel"),
        "forceMaskBinary": bool(config.get("forceMaskBinary", False)),
        "maskResampledToImage": mask_resampled_count,
        "preprocessProfileIds": sorted(
            {
                str(profile_id)
                for value in preprocessed.get("preprocess_profile_ids", pd.Series(dtype=str)).tolist()
                for profile_id in (parse_json_object(value) or {}).values()
                if profile_id
            }
        ),
        "radiomicsProfileIds": sorted(
            {
                str(profile_id)
                for value in preprocessed.get("radiomics_profile_ids", pd.Series(dtype=str)).tolist()
                for profile_id in (parse_json_object(value) or {}).values()
                if profile_id
            }
        ),
        "parameterHashes": sorted(
            {
                str(parameter_hash)
                for value in preprocessed.get("preprocess_parameter_hashes", pd.Series(dtype=str)).tolist()
                for parameter_hash in (parse_json_object(value) or {}).values()
                if parameter_hash
            }
        ),
        "nonFiniteVoxelCount": int(
            sum(
                int(qc.get("nonFiniteVoxelCount", 0))
                for value in preprocessed.get("image_quality_control", pd.Series(dtype=str)).tolist()
                for qc in (parse_json_object(value) or {}).values()
                if isinstance(qc, dict)
            )
        ),
        "note": "后续模块读取 preprocessed_queue.csv；每个 channel_plan 项已物化为 scalar NIfTI，正整数 labelmap 保持不变。",
    }
    write_json(summary_path, summary)
    update_manifest(manifest_path, manifest, summary)
    return summary


def load_preprocess_summary(output_dir: object) -> Optional[Dict[str, object]]:
    path = Path(str(output_dir)) / "image_preprocess" / "image_preprocess_summary.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Standardize NIfTI image/mask geometry and intensity normalization.")
    parser.add_argument("--manifest", required=True, help="Path to queue_manifest.json")
    parser.add_argument("--config", default="", help="Optional image_preprocess_config.json")
    parser.add_argument("--output-dir", default="", help="Optional output directory")
    parser.add_argument("--limit", default=0, type=int, help="Fast-mode sample limit")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        summary = preprocess_images_from_manifest(
            manifest_path=args.manifest,
            config_path=args.config or None,
            output_dir=args.output_dir or None,
            limit=args.limit or None,
        )
    except PipelineInputError as exc:
        print("影像预处理失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
