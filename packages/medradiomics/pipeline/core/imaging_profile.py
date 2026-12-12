"""Modality-aware NIfTI intake and logical-channel contracts.

This module deliberately keeps modality inference conservative.  NIfTI files
often do not carry a trustworthy acquisition modality, so an explicit JSON
sidecar is preferred and filename/header/intensity evidence is only used as a
hint.  Every decision records its evidence and confidence for downstream UI
and reproducibility.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


IMAGING_PROFILE_SCHEMA = "huangsir.radiomics.imaging_profile.v1"
CHANNEL_REGISTRY_SCHEMA = "huangsir.radiomics.channel_registry.v1"
CHANNEL_PLAN_VERSION = 1


class ImagingProfileError(ValueError):
    """Raised when an imaging source cannot be represented safely."""


class ChannelPath(str):
    """A path string carrying a logical NIfTI frame/component selector.

    It intentionally subclasses :class:`str` so existing callers and tests
    which treated channel-index values as paths remain source compatible.
    """

    def __new__(cls, path: object, descriptor: Optional[Mapping[str, Any]] = None):
        value = str(path)
        instance = str.__new__(cls, value)
        instance.descriptor = dict(descriptor or {})
        return instance


def _row_value(row: object, key: str, default: object = "") -> object:
    if isinstance(row, Mapping):
        return row.get(key, default)
    getter = getattr(row, "get", None)
    if callable(getter):
        try:
            return getter(key, default)
        except TypeError:
            pass
    return getattr(row, key, default)


def _clean_channel_id(value: object, fallback: str = "default") -> str:
    text = str(value or "").strip()
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^0-9A-Za-z_\-]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_-")
    return text or fallback


def _channel_sort_key(value: object) -> Tuple[int, str]:
    text = str(value or "").lower()
    rank = 20
    if "t1ce" in text or "t1c" in text:
        rank = 0
    elif "t1wi" in text or re.search(r"(^|[_-])t1($|[_-])", text):
        rank = 1
    elif "t2wi" in text or re.search(r"(^|[_-])t2($|[_-])", text):
        rank = 2
    elif "flair" in text:
        rank = 3
    elif "dwi" in text:
        rank = 4
    elif "adc" in text:
        rank = 5
    return (rank, text)


def logical_channel_sort_key(
    channel_id: object,
    descriptor: Optional[Mapping[str, Any]] = None,
) -> Tuple[int, int, int, str, int, str]:
    """Sort explicit timepoints and packed logical channels without losing source order."""

    item = dict(descriptor or {})
    channel_text = str(channel_id or item.get("channel_id", item.get("channelId", "")))
    timepoint = str(item.get("timepoint", item.get("Timepoint", "")) or "").upper()
    time_match = re.match(r"^T(\d+)$", timepoint)
    ordinal_value = item.get("logical_ordinal", item.get("logicalOrdinal"))
    try:
        ordinal = int(ordinal_value) if ordinal_value is not None else 1000000
    except (TypeError, ValueError):
        ordinal = 1000000
    semantic_rank, semantic_text = _channel_sort_key(channel_text)
    if time_match:
        return (0, int(time_match.group(1)), semantic_rank, semantic_text, ordinal, channel_text.casefold())
    layout = str(item.get("image_layout", item.get("layout", "scalar")) or "scalar")
    if layout in {"frame", "component", "frame_component"} and ordinal_value is not None:
        source = str(item.get("source_sequence", item.get("sourceSequence", "")) or "")
        source_rank, source_text = _channel_sort_key(source)
        return (1, source_rank, 0, source_text, ordinal, channel_text.casefold())
    return (2, semantic_rank, 0, semantic_text, ordinal, channel_text.casefold())


def parse_channel_mapping(
    row: object,
    mapping_column: str,
    fallback_column: str,
    fallback_sequence: str = "default",
) -> Dict[str, str]:
    """Parse a legacy JSON channel mapping with a scalar-path fallback."""

    raw = _row_value(row, mapping_column, "")
    payload: object = raw
    if isinstance(raw, str):
        text = raw.strip()
        if text:
            try:
                payload = json.loads(text)
            except (TypeError, ValueError):
                payload = {}
        else:
            payload = {}
    if isinstance(payload, Mapping):
        result = {
            _clean_channel_id(key): str(value)
            for key, value in payload.items()
            if str(value or "").strip()
        }
        if result:
            return dict(sorted(result.items(), key=lambda item: _channel_sort_key(item[0])))
    fallback = str(_row_value(row, fallback_column, "") or "").strip()
    return {_clean_channel_id(fallback_sequence): fallback} if fallback else {}


def parse_channel_plan(row: object) -> List[Dict[str, Any]]:
    """Parse a versioned ``channel_plan`` without hiding queue corruption.

    Only a genuinely absent legacy cell may fall back to ``image_channels``.
    Once a producer writes a plan or declares version 1, malformed JSON,
    malformed entries, and lossy label coercion are fatal.
    """

    def missing_cell(value: object) -> bool:
        if value is None:
            return True
        if isinstance(value, float) and math.isnan(value):
            return True
        return isinstance(value, str) and not value.strip()

    version_raw = _row_value(row, "channel_plan_version", "")
    version_present = not missing_cell(version_raw)
    if version_present:
        try:
            version = int(version_raw)
        except (TypeError, ValueError) as exc:
            raise ImagingProfileError("channel_plan_version 必须是整数 1。") from exc
        try:
            if float(version_raw) != float(version):
                raise ImagingProfileError("channel_plan_version 必须是整数 1。")
        except (TypeError, ValueError) as exc:
            raise ImagingProfileError("channel_plan_version 必须是整数 1。") from exc
        if version != CHANNEL_PLAN_VERSION:
            raise ImagingProfileError(
                "不支持 channel_plan_version=%s；当前只接受版本 %d。"
                % (version_raw, CHANNEL_PLAN_VERSION)
            )
    raw = _row_value(row, "channel_plan", "")
    if missing_cell(raw):
        if version_present:
            raise ImagingProfileError("已声明 channel_plan_version=1，但 channel_plan 为空。")
        return []
    payload: object = raw
    if isinstance(raw, str):
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError) as exc:
            raise ImagingProfileError("channel_plan JSON 已损坏，拒绝回退到 legacy 通道字段。") from exc
    if not isinstance(payload, list):
        raise ImagingProfileError("channel_plan 必须是 JSON 数组。")
    if not payload:
        raise ImagingProfileError("channel_plan 已声明但没有任何逻辑通道。")
    result = []
    channel_ids = set()
    for ordinal, item in enumerate(payload):
        if not isinstance(item, Mapping):
            raise ImagingProfileError("channel_plan[%d] 必须是对象。" % ordinal)
        channel = dict(item)
        raw_channel_id = str(channel.get("channel_id", "") or "").strip()
        if not raw_channel_id:
            raise ImagingProfileError("channel_plan[%d] 缺少 channel_id。" % ordinal)
        channel["channel_id"] = _clean_channel_id(raw_channel_id)
        folded_channel_id = channel["channel_id"].casefold()
        if folded_channel_id in channel_ids:
            raise ImagingProfileError("channel_plan 含重复或规范化后冲突的 channel_id：%s" % raw_channel_id)
        channel_ids.add(folded_channel_id)
        for key in (
            "image_frame",
            "image_component",
            "mask_frame",
            "mask_component",
            "force_2d_dimension",
            "singleton_sitk_axis",
        ):
            value = channel.get(key)
            if value is None or str(value).strip() == "":
                channel[key] = None
                continue
            if isinstance(value, bool):
                raise ImagingProfileError("channel_plan[%d].%s 必须是整数，不能是布尔值。" % (ordinal, key))
            try:
                channel[key] = int(value)
            except (TypeError, ValueError) as exc:
                raise ImagingProfileError("channel_plan[%d].%s 必须是整数。" % (ordinal, key)) from exc
            try:
                if float(value) != float(channel[key]):
                    raise ImagingProfileError("channel_plan[%d].%s 必须是整数。" % (ordinal, key))
            except (TypeError, ValueError) as exc:
                raise ImagingProfileError("channel_plan[%d].%s 必须是整数。" % (ordinal, key)) from exc
            if channel[key] < 0:
                raise ImagingProfileError("channel_plan[%d].%s 不能为负数。" % (ordinal, key))
        try:
            raw_spatial_dimension = channel.get("spatial_dimension", 0) or 0
            raw_effective_dimension = (
                channel.get("effective_spatial_dimension", raw_spatial_dimension)
                or raw_spatial_dimension
            )
            channel["spatial_dimension"] = int(raw_spatial_dimension)
            channel["effective_spatial_dimension"] = int(raw_effective_dimension)
            if (
                float(raw_spatial_dimension) != float(channel["spatial_dimension"])
                or float(raw_effective_dimension) != float(channel["effective_spatial_dimension"])
            ):
                raise ImagingProfileError("channel_plan 空间维数必须是整数。")
        except (TypeError, ValueError) as exc:
            raise ImagingProfileError("channel_plan 空间维数必须是整数。") from exc
        if channel["spatial_dimension"] not in {0, 2, 3}:
            raise ImagingProfileError("channel_plan spatial_dimension 只允许 2D/3D。")
        if channel["effective_spatial_dimension"] not in {0, 2, 3}:
            raise ImagingProfileError("channel_plan effective_spatial_dimension 只允许 2D/3D。")
        force_value = channel.get("force_2d", False)
        valid_force_values = {"0", "1", "false", "true", "no", "yes", "n", "y"}
        if (
            isinstance(force_value, (int, float))
            and not isinstance(force_value, bool)
            and float(force_value) not in {0.0, 1.0}
        ) or (
            not isinstance(force_value, (bool, int, float))
            and str(force_value).strip().lower() not in valid_force_values
        ):
            raise ImagingProfileError("channel_plan force_2d 必须是明确布尔值。")
        channel["force_2d"] = _sidecar_flag(force_value)
        if isinstance(channel.get("confidence", 0.0), bool):
            raise ImagingProfileError("channel_plan confidence 不能是布尔值。")
        try:
            channel["confidence"] = float(channel.get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError) as exc:
            raise ImagingProfileError("channel_plan confidence 必须是 0..1 数值。") from exc
        if not math.isfinite(channel["confidence"]) or not 0.0 <= channel["confidence"] <= 1.0:
            raise ImagingProfileError("channel_plan confidence 必须位于 0..1。")
        labels = channel.get("roi_labels", [])
        if labels is None:
            labels = []
        if not isinstance(labels, (list, tuple)):
            raise ImagingProfileError("channel_plan roi_labels 必须是正整数数组。")
        normalised_labels = []
        for value in labels:
            if isinstance(value, bool):
                raise ImagingProfileError("channel_plan roi_labels 不能包含布尔值。")
            try:
                label = int(value)
            except (TypeError, ValueError) as exc:
                raise ImagingProfileError("channel_plan roi_labels 必须是正整数数组。") from exc
            try:
                numeric_value = float(value)
            except (TypeError, ValueError):
                numeric_value = float(label)
            if label <= 0 or not math.isfinite(numeric_value) or numeric_value != float(label):
                raise ImagingProfileError("channel_plan roi_labels 必须是正整数数组。")
            normalised_labels.append(label)
        if len(set(normalised_labels)) != len(normalised_labels):
            raise ImagingProfileError("channel_plan roi_labels 不能重复。")
        channel["roi_labels"] = sorted(normalised_labels)
        result.append(channel)
    return sorted(
        result,
        key=lambda item: logical_channel_sort_key(item.get("channel_id", ""), item),
    )


def resolve_channel_spatial_adapter(
    channel: Mapping[str, Any],
    sitk_size: Sequence[int],
    numpy_shape: Sequence[int],
) -> Dict[str, Any]:
    """Validate the channel-plan spatial contract against a materialized image.

    SimpleITK axes are x/y/z while NumPy arrays are z/y/x.  Keeping this check
    in the shared intake contract prevents every downstream consumer from
    independently guessing which singleton axis represents a pseudo-2D plane.
    """

    size = tuple(int(value) for value in sitk_size)
    shape = tuple(int(value) for value in numpy_shape)
    dimension = len(size)
    if dimension not in {2, 3} or len(shape) != dimension:
        raise ImagingProfileError("空间适配只支持物化后的 2D/3D 标量通道。")
    if shape != tuple(reversed(size)):
        raise ImagingProfileError(
            "SimpleITK size 与 NumPy shape 轴序不一致：size=%s, shape=%s。" % (size, shape)
        )

    declared_dimension = int(channel.get("spatial_dimension", 0) or 0)
    if declared_dimension not in {0, dimension}:
        raise ImagingProfileError(
            "channel_plan spatial_dimension=%d 与物化通道 %dD 不一致。"
            % (declared_dimension, dimension)
        )
    force_2d = bool(channel.get("force_2d", False))
    effective_dimension = int(
        channel.get("effective_spatial_dimension", 2 if force_2d else dimension)
        or (2 if force_2d else dimension)
    )
    force_numpy_axis = channel.get("force_2d_dimension")
    singleton_sitk_axis = channel.get("singleton_sitk_axis")

    if dimension == 2 and any(value <= 1 for value in size):
        raise ImagingProfileError("二维通道不能退化为单行/单列：size=%s。" % (size,))

    if force_2d:
        if dimension != 3 or effective_dimension != 2:
            raise ImagingProfileError("force_2d 只允许 3D singleton 通道声明 effective_spatial_dimension=2。")
        if force_numpy_axis is None or singleton_sitk_axis is None:
            raise ImagingProfileError("force_2d 通道缺少 force_2d_dimension/singleton_sitk_axis。")
        force_numpy_axis = int(force_numpy_axis)
        singleton_sitk_axis = int(singleton_sitk_axis)
        if force_numpy_axis not in {0, 1, 2} or singleton_sitk_axis not in {0, 1, 2}:
            raise ImagingProfileError("force_2d 轴必须位于 0..2。")
        expected_numpy_axis = dimension - 1 - singleton_sitk_axis
        if force_numpy_axis != expected_numpy_axis:
            raise ImagingProfileError(
                "force_2d NumPy 轴与 SimpleITK singleton 轴不对应：numpy=%d, sitk=%d。"
                % (force_numpy_axis, singleton_sitk_axis)
            )
        if size[singleton_sitk_axis] != 1 or shape[force_numpy_axis] != 1:
            raise ImagingProfileError(
                "force_2d 声明轴实际不是 singleton：size=%s, shape=%s。" % (size, shape)
            )
        if sum(1 for value in size if value == 1) != 1:
            raise ImagingProfileError("伪 2D 通道必须恰好有一个 singleton 空间轴：size=%s。" % (size,))
        adapter = "force2d_squeeze"
    else:
        if effective_dimension != dimension:
            raise ImagingProfileError(
                "未启用 force_2d 时 effective_spatial_dimension 必须等于物化维度 %d。" % dimension
            )
        if force_numpy_axis is not None or singleton_sitk_axis is not None:
            raise ImagingProfileError("未启用 force_2d，却保留了 singleton 轴声明。")
        if dimension == 3 and any(value == 1 for value in size):
            raise ImagingProfileError(
                "3D singleton 通道缺少明确 force_2d 轴声明，拒绝猜测二维平面：size=%s。" % (size,)
            )
        force_numpy_axis = None
        singleton_sitk_axis = None
        adapter = "native_%dd" % dimension

    return {
        "sourceSpatialDimension": dimension,
        "effectiveSpatialDimension": effective_dimension,
        "force2D": force_2d,
        "force2DDimension": force_numpy_axis,
        "singletonSitkAxis": singleton_sitk_axis,
        "spatialAdapter": adapter,
        "sitkSize": list(size),
        "numpyShape": list(shape),
    }


def ordered_sequences(
    image_channels: Mapping[str, object],
    mask_channels: Optional[Mapping[str, object]] = None,
) -> List[str]:
    """Return deterministic logical-channel order, including broadcast masks."""

    names = sorted((str(name) for name in image_channels.keys()), key=_channel_sort_key)
    if mask_channels is None:
        return names
    mask_names = set(str(name) for name in mask_channels.keys())
    if "default" in mask_names or len(mask_names) == 1:
        return names
    return [name for name in names if name in mask_names]


def materialize_scalar_image(
    sitk: object,
    image: object,
    frame_index: Optional[int] = None,
    component_index: Optional[int] = None,
) -> object:
    """Extract a scalar 2D/3D image from a 4D and/or vector NIfTI image."""

    result = image
    dimension = int(result.GetDimension())
    if frame_index is not None:
        if dimension != 4:
            raise ImagingProfileError("frame selector requires a four-dimensional NIfTI image")
        size = [int(value) for value in result.GetSize()]
        frame = int(frame_index)
        if frame < 0 or frame >= size[-1]:
            raise ImagingProfileError("frame selector is outside the NIfTI fourth dimension")
        index = [0] * dimension
        index[-1] = frame
        size[-1] = 0
        result = sitk.Extract(result, size, index)
    elif dimension == 4:
        if int(result.GetSize()[-1]) != 1:
            raise ImagingProfileError("a four-dimensional NIfTI image requires a frame selector")
        size = [int(value) for value in result.GetSize()]
        size[-1] = 0
        result = sitk.Extract(result, size, [0] * dimension)

    components = int(result.GetNumberOfComponentsPerPixel())
    if component_index is not None:
        component = int(component_index)
        if component < 0 or component >= components:
            raise ImagingProfileError("component selector is outside the vector pixel")
        result = sitk.VectorIndexSelectionCast(result, component)
    elif components != 1:
        raise ImagingProfileError("a vector NIfTI image requires a component selector")

    if int(result.GetDimension()) not in {2, 3}:
        raise ImagingProfileError("logical channels must materialize to a scalar 2D or 3D image")
    if int(result.GetNumberOfComponentsPerPixel()) != 1:
        raise ImagingProfileError("logical channel did not materialize to scalar pixels")
    return result


def _sidecar_candidates(path: Path) -> List[Path]:
    name = path.name
    if name.lower().endswith(".nii.gz"):
        stem = name[:-7]
        return [path.with_name(stem + ".json"), path.with_name(stem + ".nii.json")]
    return [path.with_suffix(".json")]


def _file_digest(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def read_nifti_sidecar(path: object) -> Tuple[Dict[str, Any], str]:
    for candidate in _sidecar_candidates(Path(str(path))):
        if not candidate.exists() or not candidate.is_file():
            continue
        try:
            payload = json.loads(candidate.read_text(encoding="utf-8-sig"))
        except (OSError, TypeError, ValueError) as exc:
            raise ImagingProfileError("NIfTI sidecar is not valid JSON: %s" % candidate.name) from exc
        if not isinstance(payload, Mapping):
            raise ImagingProfileError("NIfTI sidecar root must be a JSON object: %s" % candidate.name)
        return dict(payload), str(candidate)
    return {}, ""


def normalise_modality(value: object) -> str:
    text = re.sub(r"[^a-z]+", "", str(value or "").strip().lower())
    if text in {"ct", "computedtomography", "cta", "petct"}:
        return "ct"
    if text in {"mr", "mri", "magneticresonance", "magneticresonanceimaging"}:
        return "mr"
    if text in {"us", "ultrasound", "sonography", "ultrasonography"}:
        return "ultrasound"
    return "unknown"


def _channel_names_from_sidecar(sidecar: Mapping[str, Any]) -> List[str]:
    for key in ("ChannelNames", "channelNames", "channel_names", "SequenceNames", "sequenceNames"):
        if key not in sidecar:
            continue
        value = sidecar.get(key)
        if not isinstance(value, (list, tuple)):
            raise ImagingProfileError("%s must be a JSON array" % key)
        if any(not str(item or "").strip() for item in value):
            raise ImagingProfileError("%s cannot contain blank channel names" % key)
        return [_clean_channel_id(item, "channel_%d" % (index + 1)) for index, item in enumerate(value)]
    return []


def _channel_modalities_from_sidecar(sidecar: Mapping[str, Any]) -> List[str]:
    for key in ("ChannelModalities", "channelModalities", "channel_modalities", "Modalities", "modalities"):
        if key not in sidecar:
            continue
        value = sidecar.get(key)
        if not isinstance(value, (list, tuple)):
            raise ImagingProfileError("%s must be a JSON array" % key)
        resolved = [normalise_modality(item) for item in value]
        invalid = [
            str(item)
            for item, modality in zip(value, resolved)
            if str(item or "").strip().lower() not in {"", "unknown", "unspecified"}
            and modality == "unknown"
        ]
        if invalid:
            raise ImagingProfileError("%s contains unsupported modalities: %s" % (key, ", ".join(invalid)))
        return resolved
    return []


def _channel_timepoints_from_sidecar(sidecar: Mapping[str, Any]) -> List[str]:
    for key in ("ChannelTimepoints", "channelTimepoints", "channel_timepoints", "Timepoints", "timepoints"):
        if key not in sidecar:
            continue
        value = sidecar.get(key)
        if not isinstance(value, (list, tuple)):
            raise ImagingProfileError("%s must be a JSON array" % key)
        resolved = [_normalise_timepoint(item) if str(item or "").strip() else "" for item in value]
        invalid = [str(item) for item, result in zip(value, resolved) if str(item or "").strip() and not result]
        if invalid:
            raise ImagingProfileError("%s contains invalid timepoints: %s" % (key, ", ".join(invalid)))
        return resolved
    return []


def _normalise_timepoint(value: object) -> str:
    text = str(value or "").strip().upper()
    match = re.match(r"^(?:TIMEPOINT[_ -]?)?(T\d+)$", text)
    return match.group(1) if match else ""


def _infer_timepoint(channel_id: object, source_sequence: object, sidecar: Mapping[str, Any]) -> str:
    explicit = _normalise_timepoint(
        sidecar.get("Timepoint", sidecar.get("timepoint", sidecar.get("AcquisitionTimepoint", "")))
    )
    if explicit:
        return explicit
    for value in (channel_id, source_sequence):
        text = str(value or "").strip()
        if text.upper() == "T0":
            return "T0"
        # A separator is mandatory: bare T1/T2 are MRI-weighting names, not
        # longitudinal timepoints.
        match = re.match(r"^(T\d+)[_-]", text, flags=re.IGNORECASE)
        if match:
            return match.group(1).upper()
    return ""


def _axis_semantic(sidecar: Mapping[str, Any], frames: int, components: int) -> str:
    axis_keys = ("AxisSemantic", "axisSemantic", "FourthDimension", "fourthDimension")
    explicit_key = next((key for key in axis_keys if key in sidecar), "")
    explicit = str(sidecar.get(explicit_key, "") or "").strip().lower()
    aliases = {
        "time": "time",
        "temporal": "time",
        "channel": "channel",
        "sequence": "channel",
        "modality": "channel",
        "echo": "echo",
        "phase": "phase",
    }
    if explicit in aliases:
        return aliases[explicit]
    if explicit_key and explicit:
        raise ImagingProfileError("%s has unsupported value: %s" % (explicit_key, explicit))
    if frames > 1:
        return "unknown_frames"
    return "scalar"


def _component_semantic(sidecar: Mapping[str, Any], components: int) -> str:
    """Resolve vector-pixel meaning without treating RGB/tensors as channels."""

    component_keys = (
        "ComponentSemantic",
        "componentSemantic",
        "VectorSemantic",
        "vectorSemantic",
    )
    explicit_key = next((key for key in component_keys if key in sidecar), "")
    explicit = str(sidecar.get(explicit_key, "") or "").strip().lower()
    aliases = {
        "channel": "channel",
        "channels": "channel",
        "sequence": "channel",
        "modality": "channel",
    }
    if components <= 1:
        if explicit_key and explicit and explicit not in aliases:
            raise ImagingProfileError("%s has unsupported value: %s" % (explicit_key, explicit))
        return "scalar"
    if explicit in aliases:
        return aliases[explicit]
    if explicit_key and explicit:
        raise ImagingProfileError(
            "%s=%s is not an auditable imaging-channel semantic; RGB, displacement, and tensor vectors cannot be split automatically"
            % (explicit_key, explicit)
        )
    return "unknown_components"


def _sidecar_flag(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def infer_source_modality(
    path: object,
    sequence: object,
    sidecar: Optional[Mapping[str, Any]] = None,
    intensity: Optional[Mapping[str, Any]] = None,
    spatial_dimension: int = 3,
    pixel_type: str = "",
) -> Dict[str, Any]:
    """Infer modality from explicit to weak evidence without claiming certainty."""

    sidecar = dict(sidecar or {})
    candidates: List[Tuple[str, float, Dict[str, Any]]] = []
    warnings: List[str] = []
    explicit = normalise_modality(sidecar.get("Modality", sidecar.get("modality", "")))
    if explicit != "unknown":
        candidates.append(
            (
                explicit,
                0.99,
                {"source": "sidecar.Modality", "value": explicit, "strength": "explicit"},
            )
        )

    name_rules = [
        ("mr", r"(^|[^a-z0-9])(mr|mri|t1|t2|t1ce|flair|dwi|adc)([^a-z0-9]|$)"),
        ("ct", r"(^|[^a-z0-9])(ct|cta|computed.?tomography)([^a-z0-9]|$)"),
        ("ultrasound", r"(^|[^a-z0-9])(us|ultrasound|sonograph)([^a-z0-9]|$)"),
    ]
    sequence_text = str(sequence or "").lower()
    sequence_matches = [modality for modality, pattern in name_rules if re.search(pattern, sequence_text)]
    if len(sequence_matches) == 1:
        candidates.append(
            (
                sequence_matches[0],
                0.86,
                {"source": "sequence_name", "value": str(sequence), "strength": "naming"},
            )
        )
    elif len(sequence_matches) > 1:
        warnings.append("序列名同时包含多种模态标记，未把它作为路由依据。")

    filename = Path(str(path)).name
    filename_text = filename.lower()
    filename_matches = [modality for modality, pattern in name_rules if re.search(pattern, filename_text)]
    if len(filename_matches) == 1:
        candidates.append(
            (
                filename_matches[0],
                # A filename may be only a case ID (for example T1-001), so
                # it is display evidence, never strong enough to choose a
                # modality-specific processing route on its own.
                0.45,
                {"source": "filename", "value": filename, "strength": "weak_naming"},
            )
        )
    elif len(filename_matches) > 1:
        warnings.append("文件名同时包含多种模态标记，未把它作为路由依据。")

    intensity = dict(intensity or {})
    minimum = intensity.get("minimum")
    maximum = intensity.get("maximum")
    try:
        if minimum is not None and maximum is not None and float(minimum) <= -500.0 and float(maximum) >= 100.0:
            candidates.append(
                (
                    "ct",
                    # Whole-volume extrema are only a display hint. MR/US can
                    # contain similar outliers or arbitrary scaled values, so
                    # this evidence alone must stay below the routing gate.
                    0.55,
                    {"source": "weak_intensity_range", "value": [float(minimum), float(maximum)], "strength": "weak"},
                )
            )
    except (TypeError, ValueError):
        pass
    if spatial_dimension == 2 and any(token in pixel_type.lower() for token in ("uint8", "8-bit unsigned")):
        candidates.append(
            (
                "ultrasound",
                0.44,
                {"source": "weak_2d_unsigned_header", "value": pixel_type, "strength": "weak"},
            )
        )

    if not candidates:
        return {
            "modality": "unknown",
            "confidence": 0.25,
            "evidence": [{"source": "nifti_only", "value": "CT/MR cannot be distinguished reliably", "strength": "insufficient"}],
            "warnings": warnings + ["NIfTI 中没有可信模态元数据；CT/MR/超声仅凭体素数组无法可靠区分。"],
        }
    candidates.sort(key=lambda item: item[1], reverse=True)
    selected = candidates[0]
    modalities = {item[0] for item in candidates if item[1] >= 0.6}
    if len(modalities) > 1:
        warnings.append("模态证据互相冲突，已按最强证据路由。")
    return {
        "modality": selected[0],
        "confidence": selected[1],
        "evidence": [item[2] for item in candidates],
        "warnings": warnings,
    }


def _require_openable_file(path: Path) -> None:
    """Fail fast with an actionable message when a listed file cannot be opened.

    A directory scan can enumerate an entry (``stat`` reports a regular file
    with a size) that nevertheless cannot be opened: cloud/virtual-drive
    "online-only" placeholders that fail to hydrate, an incomplete copy/sync
    that left only the directory entry, a broken shortcut, or a removable/network
    drive that dropped mid-run.  Handing such a path straight to ITK makes the
    HDF5/NIfTI probes dump a wall of low-level diagnostics and then raise a vague
    "header cannot be read", which reads like file corruption.  We probe the file
    ourselves first so the operator gets a precise, fixable cause instead.
    """

    try:
        with open(str(path), "rb") as handle:
            handle.read(1)
    except FileNotFoundError as exc:
        raise ImagingProfileError(
            "%s 在目录中可见但无法打开（errno=2，文件不存在或未真正落到本地）。"
            "常见原因：云盘/虚拟盘的“在线占位”文件尚未下载、同步未完成、损坏的快捷方式，"
            "或数据所在磁盘中途掉线。请把该数据集完整下载/复制为本地物理磁盘文件后重试：%s"
            % (path.name, path)
        ) from exc
    except PermissionError as exc:
        raise ImagingProfileError(
            "%s 无法打开（权限不足或被占用）。可能被杀毒软件或其他程序锁定；"
            "请关闭占用该文件的程序后重试：%s" % (path.name, path)
        ) from exc
    except OSError as exc:  # noqa: BLE001
        raise ImagingProfileError(
            "%s 无法打开（%s）。请确认文件已完整落到本地磁盘且未损坏后重试：%s"
            % (path.name, getattr(exc, "strerror", "") or type(exc).__name__, path)
        ) from exc


def _reader_header(path: Path) -> Dict[str, Any]:
    try:
        import SimpleITK as sitk
    except Exception as exc:  # noqa: BLE001
        raise ImagingProfileError("NIfTI header inspection requires SimpleITK") from exc
    _require_openable_file(path)
    try:
        reader = sitk.ImageFileReader()
        reader.SetFileName(str(path))
        reader.ReadImageInformation()
        dimension = int(reader.GetDimension())
        size = [int(value) for value in reader.GetSize()]
        spacing = [float(value) for value in reader.GetSpacing()]
        components_getter = getattr(reader, "GetNumberOfComponents", None)
        components = int(components_getter()) if callable(components_getter) else 1
        pixel_type_getter = getattr(reader, "GetPixelIDTypeAsString", None)
        pixel_type = str(pixel_type_getter()) if callable(pixel_type_getter) else str(reader.GetPixelID())
    except Exception as exc:  # noqa: BLE001
        raise ImagingProfileError("NIfTI header cannot be read: %s" % path.name) from exc
    if dimension not in {2, 3, 4}:
        raise ImagingProfileError("NIfTI dimension must be 2D, 3D, or scalar/vector 4D: %s" % path.name)
    if len(size) != dimension or any(value <= 0 for value in size):
        raise ImagingProfileError("NIfTI has invalid or meaningless dimensions: %s" % path.name)
    if any(value <= 0 for value in spacing):
        raise ImagingProfileError("NIfTI spacing must be positive: %s" % path.name)
    frames = size[-1] if dimension == 4 else 1
    if components <= 0:
        raise ImagingProfileError("NIfTI vector component count is invalid: %s" % path.name)
    return {
        "dimension": dimension,
        "spatialDimension": 3 if dimension == 4 else dimension,
        "size": size,
        "spatialSize": size[:-1] if dimension == 4 else size,
        "spacing": spacing,
        "spatialSpacing": spacing[:-1] if dimension == 4 else spacing,
        "frames": frames,
        "components": components,
        "pixelType": pixel_type,
    }


def _logical_intensity_range(
    sitk: object,
    source_image: object,
    path: Path,
    frame_index: Optional[int],
    component_index: Optional[int],
) -> Dict[str, float]:
    """Read a finite logical-channel range for weak, labelled inference.

    This is intentionally only consulted when metadata and naming did not
    already provide medium/high confidence.  It is not treated as proof of a
    modality; it only preserves the same conservative CT hint across
    preflight, queue creation, and downstream routing.
    """

    try:
        import numpy as np
    except Exception as exc:  # noqa: BLE001
        raise ImagingProfileError("NIfTI intensity inspection requires NumPy") from exc
    try:
        scalar = materialize_scalar_image(sitk, source_image, frame_index, component_index)
        values = np.asarray(sitk.GetArrayViewFromImage(scalar)).reshape(-1)
        finite = values[np.isfinite(values)]
    except Exception as exc:  # noqa: BLE001
        raise ImagingProfileError("NIfTI voxel data cannot be read: %s" % path.name) from exc
    if finite.size == 0:
        raise ImagingProfileError("NIfTI contains no finite image voxels: %s" % path.name)
    return {"minimum": float(finite.min()), "maximum": float(finite.max())}


def inspect_nifti_channels(path: object, base_sequence: object = "default", kind: str = "image") -> List[ChannelPath]:
    """Expand one physical NIfTI source into deterministic logical channels."""

    source_path = Path(str(path))
    base = _clean_channel_id(base_sequence)
    header = _reader_header(source_path)
    sidecar, sidecar_path = read_nifti_sidecar(source_path)
    source_digest = _file_digest(source_path)
    sidecar_digest = _file_digest(Path(sidecar_path)) if sidecar_path else ""
    channel_names = _channel_names_from_sidecar(sidecar)
    count = int(header["frames"]) * int(header["components"])
    if channel_names and len(channel_names) != count:
        raise ImagingProfileError("ChannelNames count does not match logical NIfTI channels: %s" % source_path.name)
    if channel_names and len({item.casefold() for item in channel_names}) != len(channel_names):
        raise ImagingProfileError("ChannelNames must be unique on a case-insensitive filesystem: %s" % source_path.name)
    channel_modalities = _channel_modalities_from_sidecar(sidecar)
    if channel_modalities and len(channel_modalities) != count:
        raise ImagingProfileError("ChannelModalities count does not match logical NIfTI channels: %s" % source_path.name)
    global_modality = normalise_modality(sidecar.get("Modality", sidecar.get("modality", "")))
    raw_global_modality = str(sidecar.get("Modality", sidecar.get("modality", "")) or "").strip()
    if raw_global_modality and raw_global_modality.lower() not in {"unknown", "unspecified"} and global_modality == "unknown":
        raise ImagingProfileError("sidecar Modality has unsupported value: %s" % raw_global_modality)
    channel_timepoints = _channel_timepoints_from_sidecar(sidecar)
    if channel_timepoints and len(channel_timepoints) != count:
        raise ImagingProfileError("ChannelTimepoints count does not match logical NIfTI channels: %s" % source_path.name)
    axis_semantic = _axis_semantic(sidecar, int(header["frames"]), int(header["components"]))
    component_semantic = _component_semantic(sidecar, int(header["components"]))
    if count > 32:
        raise ImagingProfileError(
            "NIfTI expands to %d logical channels; the audited one-click limit is 32: %s" % (count, source_path.name)
        )
    if int(header["frames"]) > 1 and axis_semantic == "unknown_frames":
        raise ImagingProfileError(
            "4D NIfTI must declare AxisSemantic as channel/time/echo/phase in its JSON sidecar: %s"
            % source_path.name
        )
    if int(header["components"]) > 1 and component_semantic == "unknown_components":
        raise ImagingProfileError(
            "vector NIfTI must declare ComponentSemantic=channel and explicit ChannelNames; RGB, displacement, and tensor pixels are not independent modality channels: %s"
            % source_path.name
        )
    if int(header["components"]) > 1 and not channel_names:
        raise ImagingProfileError(
            "ComponentSemantic=channel requires explicit ChannelNames for every logical component: %s"
            % source_path.name
        )
    if axis_semantic == "time" and not channel_timepoints:
        raise ImagingProfileError(
            "AxisSemantic=time requires ChannelTimepoints for every logical frame: %s" % source_path.name
        )
    if axis_semantic in {"channel", "echo", "phase"} and int(header["frames"]) > 1 and not channel_names:
        raise ImagingProfileError(
            "AxisSemantic=%s requires explicit ChannelNames for every logical frame: %s"
            % (axis_semantic, source_path.name)
        )
    shared_keys = ("SharedMask", "sharedMask", "shared_mask")
    shared_key = next((key for key in shared_keys if key in sidecar), "")
    if shared_key:
        raw_shared = sidecar.get(shared_key)
        valid_shared = (
            isinstance(raw_shared, bool)
            or (isinstance(raw_shared, (int, float)) and raw_shared in {0, 1})
            or str(raw_shared or "").strip().lower() in {"0", "1", "false", "true", "no", "yes", "n", "y"}
        )
        if not valid_shared:
            raise ImagingProfileError("%s must be a boolean" % shared_key)
    singleton_axes = [
        index
        for index, value in enumerate(header["spatialSize"])
        if int(value) == 1
    ]
    force_2d = int(header["spatialDimension"]) == 3 and len(singleton_axes) == 1
    effective_spatial_dimension = 2 if force_2d else int(header["spatialDimension"])
    # SimpleITK size order is x,y,z while PyRadiomics force2Ddimension uses
    # NumPy array order z,y,x.
    force_2d_dimension = (
        int(header["spatialDimension"]) - 1 - singleton_axes[0]
        if force_2d
        else None
    )
    source_image = None
    records = []
    ordinal = 0
    for frame in range(int(header["frames"])):
        for component in range(int(header["components"])):
            if count == 1:
                channel_id = base
            elif channel_names:
                named = channel_names[ordinal]
                channel_id = named if base == "default" else _clean_channel_id(base + "_" + named)
            else:
                suffix = []
                if int(header["frames"]) > 1:
                    suffix.append("frame%02d" % (frame + 1))
                if int(header["components"]) > 1:
                    suffix.append("component%02d" % (component + 1))
                channel_id = _clean_channel_id(base + "_" + "_".join(suffix))
            layout = "scalar"
            if int(header["frames"]) > 1 and int(header["components"]) > 1:
                layout = "frame_component"
            elif int(header["frames"]) > 1:
                layout = "frame"
            elif int(header["components"]) > 1:
                layout = "component"
            if channel_modalities and channel_modalities[ordinal] != "unknown":
                channel_modality = channel_modalities[ordinal]
                modality_evidence = [
                    {
                        "source": "sidecar.ChannelModalities",
                        "value": channel_modality,
                        "strength": "explicit",
                    }
                ]
                modality_warnings = []
                if global_modality != "unknown":
                    modality_evidence.append(
                        {
                            "source": "sidecar.Modality",
                            "value": global_modality,
                            "strength": "explicit_global",
                        }
                    )
                    if global_modality != channel_modality:
                        modality_warnings.append(
                            "sidecar 全局 Modality=%s 与 ChannelModalities=%s 冲突；已按通道显式值路由。"
                            % (global_modality, channel_modality)
                        )
                modality = {
                    "modality": channel_modality,
                    "confidence": 0.99,
                    "evidence": modality_evidence,
                    "warnings": modality_warnings,
                }
            else:
                modality = infer_source_modality(
                    source_path,
                    channel_id,
                    sidecar=sidecar,
                    spatial_dimension=effective_spatial_dimension,
                    pixel_type=str(header["pixelType"]),
                )
                if str(kind).strip().lower() == "image" and float(modality.get("confidence", 0.0) or 0.0) < 0.6:
                    try:
                        import SimpleITK as sitk
                    except Exception as exc:  # noqa: BLE001
                        raise ImagingProfileError("NIfTI intensity inspection requires SimpleITK") from exc
                    if source_image is None:
                        try:
                            source_image = sitk.ReadImage(str(source_path))
                        except Exception as exc:  # noqa: BLE001
                            raise ImagingProfileError("NIfTI voxel data cannot be read: %s" % source_path.name) from exc
                    modality = infer_source_modality(
                        source_path,
                        channel_id,
                        sidecar=sidecar,
                        intensity=_logical_intensity_range(
                            sitk,
                            source_image,
                            source_path,
                            frame if int(header["frames"]) > 1 else None,
                            component if int(header["components"]) > 1 else None,
                        ),
                        spatial_dimension=effective_spatial_dimension,
                        pixel_type=str(header["pixelType"]),
                    )
            descriptor = {
                "channelId": channel_id,
                "sourceSequence": base,
                "path": str(source_path),
                "sourceDigest": source_digest,
                "kind": str(kind).lower(),
                "frameIndex": frame if int(header["frames"]) > 1 else None,
                "componentIndex": component if int(header["components"]) > 1 else None,
                "logicalOrdinal": ordinal,
                "spatialDimension": int(header["spatialDimension"]),
                "effectiveSpatialDimension": effective_spatial_dimension,
                "force2D": force_2d,
                "force2DDimension": force_2d_dimension,
                "singletonSitkAxis": singleton_axes[0] if force_2d else None,
                "sourceDimension": int(header["dimension"]),
                "size": list(header["spatialSize"]),
                "spacing": list(header["spatialSpacing"]),
                "layout": layout,
                "axisSemantic": axis_semantic,
                "componentSemantic": component_semantic,
                "timepoint": (
                    _normalise_timepoint(channel_timepoints[ordinal])
                    if channel_timepoints
                    else _infer_timepoint(channel_id, base, sidecar)
                ),
                "sequenceName": channel_id,
                "pixelType": str(header["pixelType"]),
                "modality": str(modality["modality"]),
                "confidence": float(modality["confidence"]),
                "evidence": list(modality["evidence"]),
                "warnings": list(modality["warnings"]),
                "sidecarPath": sidecar_path,
                "sidecarDigest": sidecar_digest,
                "sharedMask": bool(
                    _sidecar_flag(
                        sidecar.get("SharedMask", sidecar.get("sharedMask", sidecar.get("shared_mask", False)))
                    )
                ),
            }
            records.append(ChannelPath(source_path, descriptor))
            ordinal += 1
    return records


def channel_descriptor(value: object, channel_id: object = "default", kind: str = "image") -> Dict[str, Any]:
    descriptor = dict(getattr(value, "descriptor", {}) or {})
    if descriptor:
        return descriptor
    path = str(value or "")
    return {
        "channelId": _clean_channel_id(channel_id),
        "sourceSequence": _clean_channel_id(channel_id),
        "path": path,
        "sourceDigest": "",
        "kind": kind,
        "frameIndex": None,
        "componentIndex": None,
        "logicalOrdinal": None,
        "spatialDimension": 3,
        "effectiveSpatialDimension": 3,
        "force2D": False,
        "force2DDimension": None,
        "sourceDimension": 3,
        "size": [],
        "spacing": [],
        "layout": "scalar",
        "axisSemantic": "scalar",
        "componentSemantic": "scalar",
        "timepoint": "",
        "sequenceName": _clean_channel_id(channel_id),
        "pixelType": "",
        "modality": "unknown",
        "confidence": 0.25,
        "evidence": [],
        "warnings": ["通道未完成 NIfTI header 探测。"],
        "sidecarPath": "",
        "sidecarDigest": "",
        "sharedMask": False,
    }


def preset_ids(modality: object) -> Tuple[str, str, bool]:
    code = normalise_modality(modality)
    if code == "ct":
        return ("ct_hu_preserve_v1", "ct_fixed_bin_width_25_v1", False)
    if code == "mr":
        return ("mr_roi_zscore_v1", "normalized_fixed_bin_width_0_25_v1", False)
    if code == "ultrasound":
        return ("us_roi_zscore_v1", "normalized_fixed_bin_width_0_25_v1", False)
    return ("generic_roi_zscore_v1", "normalized_fixed_bin_width_0_25_v1", True)


def build_channel_plan(
    image_channels: Mapping[str, object],
    mask_channels: Mapping[str, object],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Bind every logical image channel to a mask without dropping partials."""

    image_descriptors = {
        str(name): channel_descriptor(image_channels[name], name, "image")
        for name in image_channels.keys()
    }
    image_names = sorted(
        image_descriptors.keys(),
        key=lambda name: logical_channel_sort_key(name, image_descriptors[name]),
    )
    mask_names = sorted((str(name) for name in mask_channels.keys()), key=_channel_sort_key)
    default_mask_name = "default" if "default" in mask_channels else ""
    mask_descriptors = {
        name: channel_descriptor(mask_channels[name], name, "mask")
        for name in mask_names
    }
    explicit_shared_mask_names = [
        name
        for name in mask_names
        if bool(mask_descriptors[name].get("sharedMask", False))
    ]
    if len(explicit_shared_mask_names) > 1:
        raise ImagingProfileError(
            "multiple masks declare SharedMask=true; keep exactly one shared fallback: %s"
            % ", ".join(explicit_shared_mask_names)
        )
    explicit_shared_mask_name = explicit_shared_mask_names[0] if explicit_shared_mask_names else ""
    used_masks = set()
    missing = []
    plan = []
    for channel_id in image_names:
        image = image_descriptors[channel_id]
        mask_name = ""
        binding = "missing"
        if channel_id in mask_channels:
            mask_name = channel_id
            binding = "exact"
        else:
            selector_matches = [
                name
                for name, descriptor in mask_descriptors.items()
                if (image.get("frameIndex") is not None or image.get("componentIndex") is not None)
                and descriptor.get("frameIndex") == image.get("frameIndex")
                and (
                    descriptor.get("componentIndex") == image.get("componentIndex")
                    or (
                        image.get("componentIndex") is not None
                        and descriptor.get("componentIndex") is None
                    )
                )
                and (
                    name not in used_masks
                    or (
                        image.get("componentIndex") is not None
                        and descriptor.get("componentIndex") is None
                    )
                )
            ]
            if len(selector_matches) == 1:
                mask_name = selector_matches[0]
                if image.get("componentIndex") is not None and mask_descriptors[mask_name].get("componentIndex") is None:
                    binding = "selector_frame_broadcast_component"
                else:
                    binding = "selector_ordinal"
        if not mask_name and explicit_shared_mask_name:
            mask_name = explicit_shared_mask_name
            binding = "broadcast_explicit_shared"
        elif not mask_name and default_mask_name:
            mask_name = default_mask_name
            binding = "broadcast_default"
        mask = mask_descriptors.get(mask_name, {}) if mask_name else {}
        if mask_name:
            used_masks.add(mask_name)
        else:
            missing.append(channel_id)
        inferred_modality = str(image.get("modality", "unknown"))
        confidence = float(image.get("confidence", 0.0) or 0.0)
        routed_modality = inferred_modality if confidence >= 0.6 else "unknown"
        preprocess_id, radiomics_id, fallback = preset_ids(routed_modality)
        plan.append(
            {
                "channel_id": channel_id,
                "image_path": str(image.get("path", "")),
                "mask_path": str(mask.get("path", "")),
                "image_digest": str(image.get("sourceDigest", "")),
                "mask_digest": str(mask.get("sourceDigest", "")),
                "image_sidecar_digest": str(image.get("sidecarDigest", "")),
                "mask_sidecar_digest": str(mask.get("sidecarDigest", "")),
                "image_frame": image.get("frameIndex"),
                "image_component": image.get("componentIndex"),
                "logical_ordinal": image.get("logicalOrdinal"),
                "mask_frame": mask.get("frameIndex"),
                "mask_component": mask.get("componentIndex"),
                "spatial_dimension": int(image.get("spatialDimension", 0) or 0),
                "effective_spatial_dimension": int(
                    image.get("effectiveSpatialDimension", image.get("spatialDimension", 0)) or 0
                ),
                "force_2d": bool(image.get("force2D", False)),
                "force_2d_dimension": image.get("force2DDimension"),
                "singleton_sitk_axis": image.get("singletonSitkAxis"),
                "modality": inferred_modality,
                "routed_modality": routed_modality,
                "confidence": confidence,
                "preprocess_profile_id": preprocess_id,
                "radiomics_profile_id": radiomics_id,
                "roi_labels": [],
                "mask_binding": binding,
                "source_sequence": str(image.get("sourceSequence", channel_id)),
                "sequence_name": str(image.get("sequenceName", channel_id)),
                "timepoint": str(image.get("timepoint", "")),
                "axis_semantic": str(image.get("axisSemantic", "scalar")),
                "component_semantic": str(image.get("componentSemantic", "scalar")),
                "image_size": list(image.get("size", []) or []),
                "image_spacing": list(image.get("spacing", []) or []),
                "image_layout": str(image.get("layout", "scalar")),
                "fallback_used": bool(fallback),
                "evidence": list(image.get("evidence", []) or []),
                "warnings": list(image.get("warnings", []) or []),
            }
        )
    extra_masks = [name for name in mask_names if name not in used_masks]
    return plan, {
        "missingMaskChannels": missing,
        "extraMaskChannels": extra_masks,
        "imageChannelCount": len(image_names),
        "boundChannelCount": len(image_names) - len(missing),
    }


def channel_plan_signature(plan: Sequence[Mapping[str, Any]]) -> Tuple[str, ...]:
    return tuple(
        json.dumps(
            {
                "axisSemantic": str(item.get("axis_semantic", "")),
                "componentSemantic": str(item.get("component_semantic", "")),
                "channelId": str(item.get("channel_id", "")),
                "effectiveSpatialDimension": int(
                    item.get("effective_spatial_dimension", item.get("spatial_dimension", 0)) or 0
                ),
                "force2D": bool(item.get("force_2d", False)),
                "force2DDimension": item.get("force_2d_dimension"),
                "singletonSitkAxis": item.get("singleton_sitk_axis"),
                "imageComponent": item.get("image_component"),
                "imageFrame": item.get("image_frame"),
                "logicalOrdinal": item.get("logical_ordinal"),
                "maskBinding": str(item.get("mask_binding", "")),
                "maskComponent": item.get("mask_component"),
                "maskFrame": item.get("mask_frame"),
                "preprocessProfileId": str(item.get("preprocess_profile_id", "")),
                "radiomicsProfileId": str(item.get("radiomics_profile_id", "")),
                "routedModality": str(item.get("routed_modality", "")),
                "spatialDimension": int(item.get("spatial_dimension", 0) or 0),
                "timepoint": str(item.get("timepoint", "")),
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        for item in plan
    )


def classify_roi_values(values: object) -> Dict[str, Any]:
    """Classify and validate every positive label in a scalar Mask array.

    PyRadiomics requires each selected ROI to span at least two dimensions.
    Recording the per-label voxel count and bounding-box dimensionality here
    keeps preflight and the post-resampling step0 validation on one contract.
    """

    try:
        import numpy as np
    except Exception as exc:  # noqa: BLE001
        raise ImagingProfileError("ROI classification requires NumPy") from exc
    array = np.asarray(values)
    if array.size == 0:
        return {"encoding": "empty", "labels": [], "voxelCount": 0, "valid": False}
    finite = array[np.isfinite(array)]
    if finite.size != array.size:
        return {"encoding": "invalid", "labels": [], "voxelCount": 0, "valid": False, "reason": "non-finite values"}
    positive = finite[finite > 0]
    if positive.size == 0:
        return {"encoding": "empty", "labels": [], "voxelCount": 0, "valid": False}
    if bool((finite < 0).any()):
        return {"encoding": "invalid", "labels": [], "voxelCount": int(positive.size), "valid": False, "reason": "negative values"}
    integer_like = bool(np.all(np.isclose(finite, np.rint(finite), rtol=0.0, atol=1e-6)))
    if not integer_like:
        minimum = float(finite.min())
        maximum = float(finite.max())
        if minimum >= 0.0 and maximum <= 1.0:
            return {
                "encoding": "probability",
                "labels": [],
                "voxelCount": int(positive.size),
                "valid": False,
                "range": [minimum, maximum],
            }
        return {
            "encoding": "continuous",
            "labels": [],
            "voxelCount": int(positive.size),
            "valid": False,
            "range": [minimum, maximum],
        }
    integer_array = np.rint(array)
    labels = sorted(int(value) for value in np.unique(integer_array[integer_array > 0]))
    label_statistics = []
    invalid_labels = []
    for label in labels:
        coordinates = np.argwhere(integer_array == label)
        voxel_count = int(coordinates.shape[0])
        if voxel_count:
            bounding_box_size = [
                int(value)
                for value in (coordinates.max(axis=0) - coordinates.min(axis=0) + 1).tolist()
            ]
        else:
            bounding_box_size = [0 for _ in range(int(array.ndim))]
        effective_dimensions = int(sum(value > 1 for value in bounding_box_size))
        label_valid = bool(label <= 4294967295 and voxel_count >= 2 and effective_dimensions >= 2)
        statistic = {
            "label": label,
            "voxelCount": voxel_count,
            "effectiveDimensions": effective_dimensions,
            "boundingBoxVoxelSize": bounding_box_size,
            "valid": label_valid,
        }
        label_statistics.append(statistic)
        if not label_valid:
            invalid_labels.append(label)
    label_voxel_counts = {
        str(item["label"]): int(item["voxelCount"])
        for item in label_statistics
    }
    valid = not invalid_labels
    reason = ""
    if any(label > 4294967295 for label in labels):
        reason = "label exceeds UInt32 range"
    elif invalid_labels:
        reason = "each ROI label must contain at least 2 voxels and span at least 2 dimensions"
    return {
        "encoding": "binary" if len(labels) == 1 else "labelmap",
        "labels": labels,
        "voxelCount": int(positive.size),
        "labelVoxelCounts": label_voxel_counts,
        "labelStatistics": label_statistics,
        "invalidLabels": invalid_labels,
        "valid": valid,
        **({"reason": reason} if reason else {}),
    }


def inspect_roi_channel(
    sitk: object,
    mask: object,
    frame_index: Optional[int] = None,
    component_index: Optional[int] = None,
) -> Dict[str, Any]:
    scalar = materialize_scalar_image(sitk, mask, frame_index, component_index)
    return classify_roi_values(sitk.GetArrayViewFromImage(scalar))


def _confidence_level(score: float) -> str:
    if score >= 0.85:
        return "high"
    if score >= 0.6:
        return "medium"
    return "low"


def _base_profile_label(modalities: Sequence[str], channel_count: int) -> str:
    known = set(item for item in modalities if item in {"ct", "mr", "ultrasound"})
    prefix = "单通道" if channel_count == 1 else "%d通道" % channel_count
    if known == {"ultrasound"}:
        return prefix + "超声"
    if known == {"ct"}:
        return prefix + " CT"
    if known == {"mr"}:
        return ("单序列 MRI" if channel_count == 1 else "%d序列 MRI" % channel_count)
    if known == {"ct", "mr"}:
        return prefix + " CT/MRI"
    if len(known) > 1:
        return prefix + "多模态影像"
    return "单通道 CT/MR" if channel_count == 1 else prefix + "影像"


def _profile_display_label(
    channel_profiles: Sequence[Mapping[str, Any]],
    channel_count: int,
    consistent: bool = True,
) -> str:
    """Describe one logical channel signature, never the number of patients."""

    display_modalities = []
    low_confidence = 0
    unresolved = 0
    for profile in channel_profiles:
        routed = str(profile.get("routedModality", "unknown") or "unknown")
        candidate = str(profile.get("candidateModality", "unknown") or "unknown")
        if routed in {"ct", "mr", "ultrasound"}:
            display_modalities.append(routed)
        elif candidate in {"ct", "mr", "ultrasound"}:
            display_modalities.append(candidate)
            low_confidence += 1
        else:
            unresolved += 1
    base = _base_profile_label(display_modalities, channel_count)
    qualifiers = []
    if low_confidence:
        qualifiers.append(
            "低置信，待确认" if channel_count == 1 and low_confidence == 1 and not unresolved else "含%d个低置信候选" % low_confidence
        )
    if unresolved:
        qualifiers.append("类型待确认" if channel_count == 1 else "含%d个类型待确认通道" % unresolved)
    if not consistent:
        qualifiers.append("病例间通道结构不一致")
    return base + (("（%s）" % "；".join(qualifiers)) if qualifiers else "")


def build_channel_registry(match_table: object) -> Dict[str, Any]:
    samples = []
    all_names = []
    seen_names = set()
    signatures = []
    matched_signatures = []
    iterator = match_table.itertuples(index=False) if hasattr(match_table, "itertuples") else []
    for row in iterator:
        status = str(getattr(row, "status", ""))
        # Unmatched cases -- clinic rows without a complete Image/Mask pair --
        # legitimately carry an empty channel_plan ("[]"), and parse_channel_plan
        # rejects an empty plan by design.  Strict-parsing them would abort the
        # whole registry, so any cohort whose Clinic table has more cases than
        # imaged cases (the common case) could neither preflight nor run.  Only
        # matched rows are expected to declare logical channels.
        plan = parse_channel_plan(row) if status == "matched" else []
        signature = channel_plan_signature(plan)
        signatures.append(signature)
        if status == "matched" and signature:
            matched_signatures.append(signature)
        for item in plan:
            name = str(item.get("channel_id", ""))
            if name and name not in seen_names:
                seen_names.add(name)
                all_names.append(name)
        samples.append(
            {
                "id": str(getattr(row, "ID", "")),
                "status": status,
                "channelPlan": plan,
                "signature": list(signature),
            }
        )
    canonical = sorted(
        (
            str(item.get("id", "")),
            str(item.get("status", "")),
            tuple(
                (
                    str(channel.get("channel_id", "")),
                    str(channel.get("image_path", "")),
                    str(channel.get("mask_path", "")),
                    str(channel.get("image_digest", "")),
                    str(channel.get("mask_digest", "")),
                    str(channel.get("image_sidecar_digest", "")),
                    str(channel.get("mask_sidecar_digest", "")),
                    channel.get("image_frame"),
                    channel.get("image_component"),
                    channel.get("logical_ordinal"),
                    channel.get("mask_frame"),
                    channel.get("mask_component"),
                    int(channel.get("spatial_dimension", 0) or 0),
                    int(channel.get("effective_spatial_dimension", channel.get("spatial_dimension", 0)) or 0),
                    bool(channel.get("force_2d", False)),
                    channel.get("force_2d_dimension"),
                    channel.get("singleton_sitk_axis"),
                    str(channel.get("modality", "unknown")),
                    str(channel.get("routed_modality", "unknown")),
                    round(float(channel.get("confidence", 0.0) or 0.0), 6),
                    str(channel.get("preprocess_profile_id", "")),
                    str(channel.get("radiomics_profile_id", "")),
                    str(channel.get("mask_binding", "")),
                    str(channel.get("sequence_name", "")),
                    str(channel.get("timepoint", "")),
                    str(channel.get("axis_semantic", "")),
                    str(channel.get("component_semantic", "")),
                    str(channel.get("image_layout", "")),
                    bool(channel.get("fallback_used", False)),
                )
                for channel in item.get("channelPlan", []) or []
            ),
        )
        for item in samples
    )
    digest_payload = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {
        "schema": CHANNEL_REGISTRY_SCHEMA,
        "version": CHANNEL_PLAN_VERSION,
        "samples": samples,
        "channelNames": all_names,
        "consistent": len(set(matched_signatures)) <= 1,
        "digest": hashlib.sha256(digest_payload.encode("utf-8")).hexdigest(),
    }


def build_imaging_profile(
    registry: Mapping[str, Any],
    roi_assessments: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    samples = list(registry.get("samples", []) or [])
    matched = [item for item in samples if str(item.get("status", "")) == "matched"] or samples
    plans = [list(item.get("channelPlan", []) or []) for item in matched]
    counts = [len(plan) for plan in plans]
    flattened = [item for plan in plans for item in plan]
    assessments = list(roi_assessments or [])
    channel_order = {
        str(name): index
        for index, name in enumerate(list(registry.get("channelNames", []) or []))
    }
    grouped_routes: Dict[str, List[Mapping[str, Any]]] = {}
    for item in flattened:
        channel_id = str(item.get("channel_id", ""))
        grouped_routes.setdefault(channel_id, []).append(item)

    channel_routes = []
    for channel_id, route_items in grouped_routes.items():
        candidate_values = {
            str(item.get("modality", "unknown") or "unknown")
            for item in route_items
        }
        routed_values = {
            str(item.get("routed_modality", "unknown") or "unknown")
            for item in route_items
        }
        candidate_known = sorted(candidate_values & {"ct", "mr", "ultrasound"})
        routed_known = sorted(routed_values & {"ct", "mr", "ultrasound"})
        candidate = candidate_known[0] if len(candidate_known) == 1 else ("mixed" if candidate_known else "unknown")
        routed = (
            routed_known[0]
            if len(routed_known) == 1 and routed_values == {routed_known[0]}
            else ("mixed" if routed_known else "unknown")
        )
        preprocess_values = {
            str(item.get("preprocess_profile_id", ""))
            for item in route_items
        }
        radiomics_values = {
            str(item.get("radiomics_profile_id", ""))
            for item in route_items
        }
        route_item = {
            "channelId": channel_id,
            "candidateModality": candidate,
            "routedModality": routed,
            "confidence": round(min(float(item.get("confidence", 0.0) or 0.0) for item in route_items), 3),
            "preprocessProfileId": sorted(preprocess_values)[0] if len(preprocess_values) == 1 else "per_case",
            "radiomicsProfileId": sorted(radiomics_values)[0] if len(radiomics_values) == 1 else "per_case",
            "caseCount": len(route_items),
            "candidateVariesAcrossCases": len(candidate_values) > 1,
            "routeVariesAcrossCases": len(routed_values) > 1,
        }
        channel_routes.append(route_item)
    channel_routes.sort(
        key=lambda item: (
            channel_order.get(str(item.get("channelId", "")), 1000000),
            str(item.get("channelId", "")).casefold(),
        )
    )
    route_pairs = {
        (item["preprocessProfileId"], item["radiomicsProfileId"])
        for item in channel_routes
    }
    if len(route_pairs) == 1 and not any("per_case" in pair for pair in route_pairs):
        preprocess_id, radiomics_id = list(route_pairs)[0]
        route_mode = "uniform"
    elif route_pairs:
        preprocess_id, radiomics_id = "per_channel", "per_channel"
        route_mode = "per_channel"
    else:
        preprocess_id, radiomics_id, _ = preset_ids("unknown")
        route_mode = "uniform"
    routed_modalities = [str(item.get("routedModality", "unknown")) for item in channel_routes]
    routed_known = set(item for item in routed_modalities if item in {"ct", "mr", "ultrasound"})
    has_unresolved_route = any(item not in {"ct", "mr", "ultrasound"} for item in routed_modalities)
    if len(routed_known) == 1 and not has_unresolved_route:
        aggregate_modality = list(routed_known)[0]
    elif routed_known:
        aggregate_modality = "mixed"
    else:
        aggregate_modality = "unknown"
    confidence_values = [float(item.get("confidence", 0.0) or 0.0) for item in channel_routes]
    confidence = min(confidence_values) if confidence_values else 0.0
    fallback = any(bool(item.get("fallback_used", False)) for item in flattened) or not flattened
    evidence = []
    warnings = []
    for item in flattened:
        evidence.extend(list(item.get("evidence", []) or []))
        warnings.extend(str(value) for value in item.get("warnings", []) or [])
    for item in assessments:
        evidence.extend(list(item.get("modalityEvidence", []) or []))
    if has_unresolved_route:
        warnings.append("部分通道模态无法可靠判定，已使用保守的通用配置。")
    if any(str(item.get("routedModality", "unknown")) in {"unknown", "mixed"} for item in channel_routes):
        warnings.append("低置信模态候选仅用于显示；执行使用保守通用 profile。")
    if any(bool(item.get("routeVariesAcrossCases", False)) for item in channel_routes):
        warnings.append("同名通道在不同病例的模态路由不一致；已逐病例保守执行并在画像中标记。")
    if not bool(registry.get("consistent", True)):
        warnings.append("病例间逻辑通道签名不一致；深度学习路线不可直接堆叠。")

    encodings = sorted(set(str(item.get("encoding", "unverified")) for item in assessments))
    labels = sorted(set(int(value) for item in assessments for value in item.get("labels", []) or []))
    label_signatures = {
        tuple(sorted(int(value) for value in item.get("labels", []) or []))
        for item in assessments
        if bool(item.get("valid", True))
    }
    bindings = sorted(set(str(item.get("maskBinding", "")) for item in assessments if item.get("maskBinding")))
    roi_encoding = encodings[0] if len(encodings) == 1 else ("mixed" if encodings else "unverified")
    status = "ready"
    if any(not bool(item.get("valid", True)) for item in assessments):
        status = "rejected"
    elif warnings:
        status = "ready_with_warnings"
    if len(label_signatures) > 1:
        warnings.append("病例或通道之间的 ROI label 集合不一致；下游特征表可能出现结构性缺失值。")
        if status == "ready":
            status = "ready_with_warnings"

    channel_count = max(counts) if counts else 0
    decision = {
        "modality": aggregate_modality,
        "channelNames": list(registry.get("channelNames", []) or []),
        "preprocessProfileId": preprocess_id,
        "radiomicsProfileId": radiomics_id,
        "channelProfiles": channel_routes,
        "roiEncoding": roi_encoding,
        "labels": labels,
    }
    digest_payload = json.dumps(decision, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {
        "schema": IMAGING_PROFILE_SCHEMA,
        "version": CHANNEL_PLAN_VERSION,
        "displayLabel": _profile_display_label(
            channel_routes,
            channel_count,
            bool(registry.get("consistent", True)),
        ),
        "confidenceLevel": _confidence_level(confidence),
        "confidence": round(confidence, 3),
        "status": status,
        "modality": aggregate_modality,
        "route": {
            "mode": route_mode,
            "preprocessProfileId": preprocess_id,
            "radiomicsProfileId": radiomics_id,
            "fallbackUsed": bool(fallback),
            "channelProfiles": channel_routes,
        },
        "roi": {
            "encoding": roi_encoding,
            "labels": labels,
            "consistentLabels": len(label_signatures) <= 1,
            "maskBinding": bindings[0] if len(bindings) == 1 else ("mixed" if bindings else "unverified"),
        },
        "channels": {
            "min": min(counts) if counts else 0,
            "max": max(counts) if counts else 0,
            "names": list(registry.get("channelNames", []) or []),
            "layout": sorted(set(str(item.get("image_layout", "scalar")) for item in flattened)),
            "consistent": bool(registry.get("consistent", True)),
        },
        "evidence": evidence[:100],
        "warnings": list(dict.fromkeys(warnings)),
        "channelRegistryDigest": str(registry.get("digest", "")),
        "decisionDigest": hashlib.sha256(digest_payload.encode("utf-8")).hexdigest(),
    }


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(".%s.%s.%s.tmp" % (path.name, os.getpid(), uuid.uuid4().hex))
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(str(temporary), str(path))
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def write_imaging_artifacts(
    output_dir: object,
    match_table: object,
    roi_assessments: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    output = Path(str(output_dir))
    registry = build_channel_registry(match_table)
    profile = build_imaging_profile(registry, roi_assessments=roi_assessments)
    profile_path = output / "imaging_profile.json"
    if roi_assessments is None and profile_path.exists():
        try:
            existing = json.loads(profile_path.read_text(encoding="utf-8"))
        except (OSError, TypeError, ValueError):
            existing = {}
        existing_roi = existing.get("roi", {}) if isinstance(existing, Mapping) else {}
        if (
            isinstance(existing, Mapping)
            and str(existing.get("channelRegistryDigest", "")) == str(registry.get("digest", ""))
            and isinstance(existing_roi, Mapping)
            and str(existing_roi.get("encoding", "unverified")) != "unverified"
        ):
            # A full preflight has richer ROI evidence than header-only queue
            # creation.  Preserve it only when the complete registry digest
            # (IDs, paths, selectors and dimensions) is identical.
            profile = dict(existing)
    _atomic_write_json(output / "channel_registry.json", registry)
    _atomic_write_json(profile_path, profile)
    return profile, registry


__all__ = [
    "CHANNEL_PLAN_VERSION",
    "CHANNEL_REGISTRY_SCHEMA",
    "IMAGING_PROFILE_SCHEMA",
    "ChannelPath",
    "ImagingProfileError",
    "build_channel_plan",
    "build_channel_registry",
    "build_imaging_profile",
    "channel_descriptor",
    "channel_plan_signature",
    "classify_roi_values",
    "infer_source_modality",
    "inspect_nifti_channels",
    "inspect_roi_channel",
    "logical_channel_sort_key",
    "materialize_scalar_image",
    "normalise_modality",
    "ordered_sequences",
    "parse_channel_mapping",
    "parse_channel_plan",
    "preset_ids",
    "read_nifti_sidecar",
    "resolve_channel_spatial_adapter",
    "write_imaging_artifacts",
]
