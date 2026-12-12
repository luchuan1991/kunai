from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

from medradiomics.models.catalog import DEFAULT_MODEL_CONFIG, MODEL_TIER
from medradiomics.pipeline.core.ai_runtime import run_ai_action
from medradiomics.pipeline.core.imaging_profile import (
    ImagingProfileError,
    ordered_sequences,
    parse_channel_mapping,
    parse_channel_plan,
    resolve_channel_spatial_adapter,
)
from medradiomics.pipeline.core.queue_match import ID_COLUMN, PipelineInputError
from medradiomics.pipeline.core.precomputed_provenance import (
    load_precomputed_feature_table,
    validate_precomputed_feature_provenance,
    verify_precomputed_table_snapshot,
)
from medradiomics.pipeline.core.research_readiness import (
    mark_exploratory_readiness,
    merge_exploratory_readiness,
)
from medradiomics.pipeline.core.safe_paths import UnsafePathError, find_preferred_file_no_reparse


ProgressCallback = Callable[[int, int, str], None]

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


def resolve_config_path(manifest: Dict[str, object], config_path: Optional[object]) -> Optional[Path]:
    if config_path:
        return Path(str(config_path))
    candidate = output_dir_from_manifest(manifest) / "deep_learning_model_config.json"
    return candidate if candidate.exists() else None


def load_model_config(manifest: Dict[str, object], config_path: Optional[object] = None) -> Dict[str, object]:
    resolved = resolve_config_path(manifest, config_path)
    config = dict(DEFAULT_MODEL_CONFIG)
    if resolved is not None:
        loaded = read_json(resolved, "Deep Learning 模型配置")
        config.update(loaded)
    config = canonicalize_weight_config(config)
    model_id = str(config.get("modelId", DEFAULT_MODEL_CONFIG["modelId"]) or DEFAULT_MODEL_CONFIG["modelId"])
    config["modelId"] = model_id
    config["tier"] = MODEL_TIER.get(model_id, str(config.get("tier", "VIP") or "VIP"))
    return config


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
    raise PipelineInputError(f"Deep Learning 预计算特征只支持 .csv / .xlsx / .xls：{path}")


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def normalize_id_series(series: pd.Series) -> pd.Series:
    return series.map(normalize_id)


def require_unique_patient_ids(table: pd.DataFrame, label: str) -> None:
    duplicate_mask = table[ID_COLUMN].duplicated(keep=False)
    if duplicate_mask.any():
        duplicate_patients = int(table.loc[duplicate_mask, ID_COLUMN].nunique())
        raise PipelineInputError(
            f"{label}存在重复 ID（{duplicate_patients} 个患者）；患者级特征表必须每个 ID 仅一行。"
        )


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
    require_unique_patient_ids(table, "Deep Learning 匹配队列表")
    if table.empty:
        raise PipelineInputError("匹配队列为空，无法生成深度特征。")
    return table


def find_precomputed_table(source_path: Optional[object]) -> Optional[Path]:
    if not source_path:
        return None
    path = Path(str(source_path))
    preferred = [
        "deep_features.csv",
        "deep_features.xlsx",
        "features.csv",
        "features.xlsx",
    ]
    try:
        return find_preferred_file_no_reparse(
            path,
            preferred,
            ("*deep*feature*.csv", "*deep*feature*.xlsx", "*.csv", "*.xlsx"),
            missing_ok=False,
        )
    except UnsafePathError as exc:
        raise PipelineInputError("Deep Learning 预计算路径不安全：%s" % exc) from exc


def requested_embedding_dim(config: Dict[str, object]) -> int:
    text = str(config.get("embedding", "") or "")
    match = re.search(r"(\d+)", text)
    if not match:
        return 512
    return max(1, int(match.group(1)))


def interface_embedding_dim(config: Dict[str, object], max_dims: int = 32) -> int:
    return min(max_dims, requested_embedding_dim(config))


def deterministic_feature(patient_id: str, model_id: str, channel_count: int, sequence_signature: str, index: int) -> float:
    payload = f"{patient_id}|{model_id}|{channel_count}|{sequence_signature}|{index}".encode("utf-8")
    digest = hashlib.blake2b(payload, digest_size=8).digest()
    value = int.from_bytes(digest, byteorder="big", signed=False)
    return round((value / float(2**64 - 1)) * 2.0 - 1.0, 6)


def parse_sequence_names(value: object) -> List[str]:
    text = str(value or "").strip()
    return [item for item in text.split("|") if item]


def channel_entries_from_row(row: pd.Series) -> List[Dict[str, object]]:
    """Resolve the normalized channel plan, with legacy mappings as a fallback."""

    try:
        planned = parse_channel_plan(row)
    except ImagingProfileError as exc:
        raise PipelineInputError(
            f"Deep Learning 队列中的 channel_plan 已损坏：{row.get(ID_COLUMN, '')} / {exc}"
        ) from exc
    entries = []
    for item in planned:
        if not isinstance(item, dict):
            raise PipelineInputError(f"通道计划包含无效条目：{row.get(ID_COLUMN, '')}")
        image_path = str(item.get("image_path", "") or "").strip()
        mask_path = str(item.get("mask_path", "") or "").strip()
        if not image_path or not mask_path:
            channel_id = str(item.get("channel_id", "") or "image")
            raise PipelineInputError(f"通道计划缺少 image/mask 路径：{row.get(ID_COLUMN, '')}/{channel_id}")
        channel_id = str(item.get("channel_id", "") or "image").strip() or "image"
        entries.append({**item, "channel_id": channel_id, "image_path": image_path, "mask_path": mask_path})
    if planned:
        return entries

    image_channels = parse_channel_mapping(row, "image_channels", "image_path", "image")
    mask_channels = parse_channel_mapping(row, "mask_channels", "mask_path", "image")
    broadcast_mask = next(iter(mask_channels.values())) if len(mask_channels) == 1 else ""
    return [
        {
            "channel_id": sequence,
            "image_path": image_channels[sequence],
            "mask_path": mask_channels.get(sequence) or mask_channels.get("default") or broadcast_mask,
            "spatial_dimension": 0,
            "roi_labels": [],
            "mask_binding": "legacy_sequence_pair",
        }
        for sequence in ordered_sequences(image_channels, mask_channels)
        if mask_channels.get(sequence) or mask_channels.get("default") or broadcast_mask
    ]


def infer_channel_info(queue: pd.DataFrame) -> Dict[str, object]:
    channel_rows = [channel_entries_from_row(row) for _, row in queue.iterrows()]
    counts = [len(entries) for entries in channel_rows]
    sequence_names = sorted({str(item["channel_id"]) for entries in channel_rows for item in entries})
    if not any(counts) and "image_channel_count" in queue.columns:
        counts = pd.to_numeric(queue["image_channel_count"], errors="coerce").fillna(1).astype(int).tolist()
    if not sequence_names:
        sequence_names = sorted(
            {
                sequence
                for value in queue.get("image_sequences", pd.Series(dtype=str)).tolist()
                for sequence in parse_sequence_names(value)
            }
        ) or ["image"]
    return {
        "minInputChannels": int(min(counts)) if counts else 0,
        "maxInputChannels": int(max(counts)) if counts else 0,
        "sequenceNames": sequence_names,
        "sequenceSignature": "|".join(sequence_names),
    }


def build_interface_features(queue: pd.DataFrame, config: Dict[str, object]) -> Tuple[pd.DataFrame, Dict[str, object]]:
    model_id = str(config.get("modelId", "resnet18") or "resnet18")
    dims = interface_embedding_dim(config)
    channel_info = infer_channel_info(queue)
    channel_count = int(channel_info["maxInputChannels"] or 1)
    sequence_signature = str(channel_info["sequenceSignature"])
    rows = []
    for row in queue.itertuples(index=False):
        patient_id = str(getattr(row, ID_COLUMN))
        feature_row = {ID_COLUMN: patient_id}
        for index in range(1, dims + 1):
            feature_row[f"dl_{model_id}_{channel_count}ch_emb_{index:03d}"] = deterministic_feature(
                patient_id,
                model_id,
                channel_count,
                sequence_signature,
                index,
            )
        rows.append(feature_row)
    table = pd.DataFrame(rows)
    meta = {
        "mode": "interface_stub",
        "interfaceDims": dims,
        "requestedEmbeddingDims": requested_embedding_dim(config),
        "minInputChannels": channel_info["minInputChannels"],
        "maxInputChannels": channel_info["maxInputChannels"],
        "sequenceNames": channel_info["sequenceNames"],
        "modelAssetStatus": "interface_only",
        "note": "这是显式选择的接口连通模式，只用于排查流程，不作为真实 Deep Learning 特征。",
    }
    mark_exploratory_readiness(
        meta,
        "deep_interface_stub",
        "Deep Learning 接口 Stub 只生成确定性占位特征；本次路线仅限流程排查，不可用于正式验证。",
    )
    return table, meta


def deep_precomputed_extraction_configuration(config: Dict[str, object]) -> Dict[str, object]:
    three_dimensional = is_3d_model(config)
    return {
        "engine": str(config.get("engine", "torch") or "torch").strip().lower(),
        "input": str(config.get("input", "") or ""),
        "spatialDimension": 3 if three_dimensional else 2,
        "spatialSize": (
            list(config.get("volumeSize", [32, 96, 96]) or [32, 96, 96])
            if three_dimensional
            else list(config.get("sliceSize", [224, 224]) or [224, 224])
        ),
        "channelAdapter": str(
            config.get("channelAdapter", "grouped_mean_projection") or "grouped_mean_projection"
        ),
        "roiMarginMm": float(
            config.get("roiMarginMm3D", 8.0) or 8.0
            if three_dimensional
            else config.get("roiMarginMm2D", 10.0) or 10.0
        ),
        "roiStrategy": "roi_bbox" if three_dimensional else "max_roi_slice_or_native_2d_roi_bbox",
    }


def deep_precomputed_normalization_configuration() -> Dict[str, object]:
    return {
        "intensityScaling": "per_channel_own_roi_p01_p99_zscore",
        "scope": "per_channel_roi",
    }


def load_precomputed_features(
    path: Path,
    queue: pd.DataFrame,
    config: Optional[Dict[str, object]] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    table, table_snapshot = load_precomputed_feature_table(
        path,
        label="预计算深度特征",
    )
    table.columns = [str(column).strip() for column in table.columns]
    if ID_COLUMN not in table.columns:
        lower_map = {column.lower(): column for column in table.columns}
        if "id" in lower_map:
            table = table.rename(columns={lower_map["id"]: ID_COLUMN})
        else:
            raise PipelineInputError(f"预计算深度特征缺少 ID 列：{path}")
    table[ID_COLUMN] = normalize_id_series(table[ID_COLUMN])
    require_unique_patient_ids(table, "预计算深度特征表")
    if not isinstance(config, dict) or not config:
        raise PipelineInputError("预计算深度特征校验缺少当前 Deep Learning 模型配置，已拒绝正式运行。")
    expected_model_id = str(config.get("modelId", "") or "")
    if not expected_model_id:
        raise PipelineInputError("当前 Deep Learning 方案没有 modelId，无法验证预计算特征来源。")
    if str(config.get("engine", "torch") or "torch").strip().lower() in {"interface", "stub", "dryrun"}:
        raise PipelineInputError("接口连通/Stub 引擎生成的特征不能通过 provenance 升格为正式 Deep Learning 特征。")
    provenance = validate_precomputed_feature_provenance(
        path,
        table,
        table_snapshot,
        label="预计算深度特征",
        expected_route="deep",
        expected_kind="deep_features",
        expected_model_id=expected_model_id,
        expected_embedding_dimension=requested_embedding_dim(config),
        expected_extraction_configuration=deep_precomputed_extraction_configuration(config),
        expected_normalization=deep_precomputed_normalization_configuration(),
        require_model_asset=True,
    )
    wanted = queue[[ID_COLUMN]].copy()
    require_unique_patient_ids(wanted, "Deep Learning 匹配队列表")
    verify_precomputed_table_snapshot(table_snapshot, label="预计算深度特征")
    merged = wanted.merge(table, on=ID_COLUMN, how="left", validate="one_to_one")
    missing = int(merged.drop(columns=[ID_COLUMN]).isna().all(axis=1).sum()) if len(merged.columns) > 1 else len(merged)
    if len(merged.columns) <= 1:
        raise PipelineInputError(f"预计算深度特征没有可用特征列：{path}")
    meta = {
        "mode": "precomputed",
        "source": str(path),
        "missingRows": missing,
        "modelAssetStatus": "integrity_verified_asset_bound",
        "note": (
            "已验证外部预计算深度特征的不可变表快照、实际模型资产、schema 与提取配置；"
            "该完整性证据仅支持探索性运行，不授予正式验证资格。"
        ),
        **provenance,
    }
    return merged, meta


from medradiomics.models.deep_learning.torch_backbones import (
    as_int_pair,
    as_int_triplet,
    build_torch_model,
    canonicalize_weight_config,
    import_torch_stack,
    is_3d_model,
    load_torch_weights,
    resolve_device,
    resolve_weight_path,
)


def sitk_resample_to_reference(sitk, moving, reference, interpolator, default_value=0):
    return sitk.Resample(moving, reference, sitk.Transform(), interpolator, default_value, moving.GetPixelID())


def same_geometry(image, reference, tolerance: float = 1e-6) -> bool:
    if image.GetDimension() != reference.GetDimension() or image.GetSize() != reference.GetSize():
        return False
    for name in ("GetSpacing", "GetOrigin", "GetDirection"):
        left = tuple(float(value) for value in getattr(image, name)())
        right = tuple(float(value) for value in getattr(reference, name)())
        if len(left) != len(right) or any(abs(a - b) > tolerance for a, b in zip(left, right)):
            return False
    return True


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


def minimum_shared_roi_elements(spatial_dimension: int) -> int:
    """Require at least a 2x2 (2D) or 2x2x2 (3D) shared analysis domain."""

    return max(1, 2 ** int(spatial_dimension))


def build_shared_roi(
    np,
    patient_id: str,
    sequences: List[str],
    masks: List[object],
    spatial_dimension: Optional[int] = None,
):
    """Build a fail-safe voxelwise fusion domain from already aligned masks."""

    if not masks:
        raise PipelineInputError(f"Deep Learning 没有可用 ROI：{patient_id}")

    channel_counts = []
    for sequence, mask_array in zip(sequences, masks):
        count = int(mask_array.sum())
        channel_counts.append({"channel": sequence, "roiElements": count})
        if count <= 0:
            raise PipelineInputError(f"Deep Learning 通道 Mask 为空：{patient_id}/{sequence}")

    shared_mask = masks[0].astype(bool, copy=True)
    for mask_array in masks[1:]:
        shared_mask = np.logical_and(shared_mask, mask_array)
    shared_count = int(shared_mask.sum())
    effective_dimension = int(spatial_dimension or shared_mask.ndim)
    minimum_count = minimum_shared_roi_elements(effective_dimension)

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
            f"Deep Learning 多通道 ROI 重合不足：{patient_id}，minimum Dice={minimum_pairwise_dice:.3f} < 0.500。"
            "输入仅完成物理坐标网格重采样，未执行影像配准；请先完成并复核跨模态配准。"
        )

    if shared_count < minimum_count:
        counts_text = ", ".join(f"{item['channel']}={item['roiElements']}" for item in channel_counts)
        raise PipelineInputError(
            f"Deep Learning 多通道 ROI 交集过小：{patient_id}，"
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


def load_patient_arrays(row: pd.Series, np, sitk) -> Tuple[List[str], List[object], List[object], object, Dict[str, object]]:
    entries = channel_entries_from_row(row)
    if not entries:
        raise PipelineInputError(f"没有可用于 Deep Learning 的 image/mask 通道：{row.get(ID_COLUMN, '')}")

    patient_id = str(row.get(ID_COLUMN, ""))
    reference_image = sitk.ReadImage(str(entries[0]["image_path"]))
    reference_dimension = int(reference_image.GetDimension())
    if reference_dimension not in {2, 3}:
        raise PipelineInputError(f"Deep Learning 只支持预处理后的 2D/3D 标量通道：{patient_id}")

    sequences = []
    arrays = []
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
        if int(image.GetDimension()) != reference_dimension or int(mask.GetDimension()) != reference_dimension:
            raise PipelineInputError(f"Deep Learning 通道空间维度不一致：{patient_id}/{sequence}")
        if not same_geometry(image, reference_image):
            image = sitk_resample_to_reference(sitk, image, reference_image, sitk.sitkBSpline, 0)
            geometry_adapters.append(f"{sequence}:image_grid_resample_to_reference")
        if not same_geometry(mask, reference_image):
            mask = sitk_resample_to_reference(sitk, mask, reference_image, sitk.sitkNearestNeighbor, 0)
            geometry_adapters.append(f"{sequence}:mask_grid_resample_to_reference")
        image_array = sitk.GetArrayFromImage(image).astype("float32")
        mask_array, selected_labels = selected_roi_mask(np, sitk, mask, entry)
        if image_array.shape != mask_array.shape:
            raise PipelineInputError(f"Deep Learning 发现 image/mask 数组维度不一致：{patient_id}/{sequence}")
        try:
            image_adapter = resolve_channel_spatial_adapter(entry, image.GetSize(), image_array.shape)
            mask_adapter = resolve_channel_spatial_adapter(entry, mask.GetSize(), mask_array.shape)
        except ImagingProfileError as exc:
            raise PipelineInputError(f"Deep Learning 空间适配声明无效：{patient_id}/{sequence}。{exc}") from exc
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
            raise PipelineInputError(f"Deep Learning Image/Mask 空间适配不一致：{patient_id}/{sequence}")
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
                    f"Deep Learning 多通道空间适配轴不一致：{patient_id}/{sequence}。"
                    "所有通道必须是同一 2D 平面或同一 3D 网格。"
                )
        spatial_adapters_by_channel[sequence] = image_adapter
        sequences.append(sequence)
        arrays.append(image_array)
        masks.append(mask_array)
        roi_labels.update(selected_labels)
        has_explicit_labels = bool(entry.get("roi_labels"))
        explicit_roi_labels = explicit_roi_labels or has_explicit_labels
        roi_labels_by_channel[sequence] = selected_labels
        roi_label_selection_by_channel[sequence] = "planned_labels" if has_explicit_labels else "all_positive_labels"

    if spatial_adapter is None:
        raise PipelineInputError(f"Deep Learning 没有可验证的空间通道：{patient_id}")
    source_spacing = tuple(float(value) for value in reference_image.GetSpacing())
    if bool(spatial_adapter["force2D"]):
        singleton_sitk_axis = int(spatial_adapter["singletonSitkAxis"])
        effective_spacing = tuple(
            value for index, value in enumerate(source_spacing) if index != singleton_sitk_axis
        )
    else:
        effective_spacing = source_spacing
    effective_dimension = int(spatial_adapter["effectiveSpatialDimension"])
    if len(effective_spacing) != effective_dimension or any(
        (not math.isfinite(value) or value <= 0) for value in effective_spacing
    ):
        raise PipelineInputError(
            f"Deep Learning 物理 spacing 与有效维数不一致：{patient_id}/"
            f"spacing={effective_spacing}, dimension={effective_dimension}"
        )
    numpy_axis_spacing = tuple(reversed(effective_spacing))
    shared_mask, fusion_meta = build_shared_roi(
        np,
        patient_id,
        sequences,
        masks,
        spatial_dimension=int(spatial_adapter["effectiveSpatialDimension"]),
    )
    input_meta = {
        "usedChannels": sequences,
        "usedSequences": sequences,
        "droppedChannels": [],
        "droppedSequences": [],
        "geometryAdapters": geometry_adapters,
        "spatialDimension": reference_dimension,
        **spatial_adapter,
        "sourceSpacingSitk": source_spacing,
        "effectiveSpacingSitk": effective_spacing,
        "numpyAxisSpacing": numpy_axis_spacing,
        "spatialAdaptersByChannel": spatial_adapters_by_channel,
        "referenceGridChannel": sequences[0],
        "gridAlignment": "physical_coordinate_grid_resample" if geometry_adapters else "identity",
        "registrationPerformed": False,
        "intensityScalingPolicy": "per_channel_own_roi_p01_p99_zscore",
        "roiLabelPolicy": (
            "per_channel_planned_labels_collapsed_to_whole_roi"
            if explicit_roi_labels
            else "per_channel_positive_labels_collapsed_to_whole_roi"
        ),
        "roiLabelSelectionByChannel": roi_label_selection_by_channel,
        "roiLabelsByChannel": roi_labels_by_channel,
        "roiLabels": sorted(roi_labels),
        **fusion_meta,
    }
    return sequences, arrays, masks, shared_mask, input_meta


def robust_scale(np, image_array, mask_array):
    values = image_array[mask_array > 0]
    if values.size == 0:
        values = image_array.reshape(-1)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return np.zeros_like(image_array, dtype="float32")
    low, high = np.percentile(values, [1, 99])
    if not math.isfinite(float(low)) or not math.isfinite(float(high)) or high <= low:
        low, high = float(np.min(values)), float(np.max(values))
    clipped = np.clip(image_array.astype("float32"), low, high)
    roi = clipped[np.logical_and(mask_array > 0, np.isfinite(clipped))]
    if roi.size == 0:
        roi = clipped[np.isfinite(clipped)]
    mean = float(np.mean(roi))
    std = float(np.std(roi))
    if std <= 1e-8 or not math.isfinite(std):
        std = 1.0
    scaled = ((clipped - mean) / std).astype("float32")
    scaled[~np.isfinite(scaled)] = 0.0
    return scaled


def bbox_from_mask(np, mask_array, margin_mm: float, numpy_axis_spacing: Tuple[float, ...]):
    spacing = tuple(float(value) for value in numpy_axis_spacing)
    if len(spacing) != int(mask_array.ndim) or any(
        (not math.isfinite(value) or value <= 0) for value in spacing
    ):
        raise PipelineInputError(
            f"Deep Learning ROI bbox spacing 非法：spacing={spacing}, ndim={mask_array.ndim}"
        )
    resolved_margin_mm = float(margin_mm)
    if not math.isfinite(resolved_margin_mm) or resolved_margin_mm < 0:
        raise PipelineInputError(f"Deep Learning ROI margin 必须是非负毫米值：{margin_mm}")
    margin_elements = np.asarray(
        [int(math.ceil(resolved_margin_mm / value)) for value in spacing],
        dtype="int64",
    )
    coords = np.argwhere(mask_array > 0)
    if coords.size == 0:
        return (
            tuple(slice(0, size) for size in mask_array.shape),
            tuple(int(value) for value in margin_elements.tolist()),
        )
    lower = coords.min(axis=0)
    upper = coords.max(axis=0) + 1
    lower = np.maximum(lower - margin_elements, 0)
    upper = np.minimum(upper + margin_elements, mask_array.shape)
    return (
        tuple(slice(int(lower[index]), int(upper[index])) for index in range(mask_array.ndim)),
        tuple(int(value) for value in margin_elements.tolist()),
    )


def adapt_model_channels(tensor, torch, target_channels: int, policy: str = "grouped_mean_projection"):
    channels = int(tensor.shape[1])
    if channels == target_channels:
        return tensor, "identity"
    if channels == 1 and target_channels == 3:
        repeats = [1, 3] + [1 for _ in range(tensor.dim() - 2)]
        return tensor.repeat(*repeats), "repeat_single_channel_to_rgb"
    if channels > target_channels:
        if str(policy or "").strip().lower() in {"error", "strict", "none"}:
            raise PipelineInputError(
                f"模型只接受 {target_channels} 通道，但当前有 {channels} 通道；"
                "请显式选择 grouped_mean_projection 适配器或改用多通道 3D 模型。"
            )
        projected = [tensor[:, index::target_channels, ...].mean(dim=1, keepdim=True) for index in range(target_channels)]
        return torch.cat(projected, dim=1), "grouped_mean_projection_all_channels"
    mean_channel = tensor.mean(dim=1, keepdim=True)
    pads = [mean_channel for _ in range(target_channels - channels)]
    return torch.cat([tensor] + pads, dim=1), "append_mean_channels"


def describe_channel_adapter(sequences: List[str], target_channels: int, adapter: str) -> List[List[str]]:
    if adapter == "grouped_mean_projection_all_channels":
        return [sequences[index::target_channels] for index in range(target_channels)]
    if adapter == "repeat_single_channel_to_rgb":
        return [list(sequences) for _ in range(target_channels)]
    if adapter == "append_mean_channels":
        return [[sequence] for sequence in sequences] + [list(sequences) for _ in range(target_channels - len(sequences))]
    return [[sequence] for sequence in sequences]


def prepare_2d_tensor(row: pd.Series, config: Dict[str, object], np, sitk, torch, F, device):
    sequences, arrays, masks, shared_mask, input_meta = load_patient_arrays(row, np, sitk)
    effective_dimension = int(input_meta.get("effectiveSpatialDimension", shared_mask.ndim) or shared_mask.ndim)
    force_2d = bool(input_meta.get("force2D", False))
    force_2d_dimension = input_meta.get("force2DDimension")
    if shared_mask.ndim == 2 and effective_dimension == 2 and not force_2d:
        slice_index = None
        slice_mask = shared_mask
        roi_strategy = "native_2d_roi_bbox"
        spatial_adapter = "native_2d"
    elif shared_mask.ndim == 3 and effective_dimension == 2 and force_2d:
        if force_2d_dimension is None:
            raise PipelineInputError(f"伪 2D Deep Learning 缺少 NumPy singleton 轴：{row.get(ID_COLUMN, '')}")
        force_2d_dimension = int(force_2d_dimension)
        if force_2d_dimension not in {0, 1, 2} or int(shared_mask.shape[force_2d_dimension]) != 1:
            raise PipelineInputError(
                f"伪 2D Deep Learning singleton 轴与数组不一致：{row.get(ID_COLUMN, '')}/"
                f"axis={force_2d_dimension}, shape={shared_mask.shape}"
            )
        slice_index = None
        slice_mask = np.squeeze(shared_mask, axis=force_2d_dimension)
        roi_strategy = f"force2d_squeeze_axis_{force_2d_dimension}_roi_bbox"
        spatial_adapter = "force2d_squeeze"
    elif shared_mask.ndim == 3 and effective_dimension == 3 and not force_2d:
        slice_areas = shared_mask.sum(axis=(1, 2))
        slice_index = int(np.argmax(slice_areas))
        slice_mask = shared_mask[slice_index]
        roi_strategy = "max_roi_axial_slice_bbox"
        spatial_adapter = "true3d_max_axial_slice"
    else:
        raise PipelineInputError(
            f"2D Deep Learning 空间声明不一致：{row.get(ID_COLUMN, '')}/"
            f"array={shared_mask.ndim}D,effective={effective_dimension}D,force2D={force_2d}"
        )
    if int(slice_mask.sum()) < minimum_shared_roi_elements(2):
        raise PipelineInputError(
            f"Deep Learning 共同 ROI 二维平面过小：{row.get(ID_COLUMN, '')}，"
            f"elements={int(slice_mask.sum())} < {minimum_shared_roi_elements(2)}。"
        )
    effective_numpy_spacing = tuple(float(value) for value in input_meta.get("numpyAxisSpacing", ()))
    if spatial_adapter == "true3d_max_axial_slice":
        plane_spacing = effective_numpy_spacing[1:]
    else:
        plane_spacing = effective_numpy_spacing
    margin_mm = float(config.get("roiMarginMm2D", 10.0) or 10.0)
    crop, margin_pixels = bbox_from_mask(np, slice_mask, margin_mm, plane_spacing)
    y_slice, x_slice = crop
    channels = []
    for array, channel_mask in zip(arrays, masks):
        scaled = robust_scale(np, array, channel_mask)
        if spatial_adapter == "force2d_squeeze":
            selected = np.squeeze(scaled, axis=int(force_2d_dimension))
        elif slice_index is None:
            selected = scaled
        else:
            selected = scaled[slice_index]
        if selected.ndim != 2 or min(int(value) for value in selected.shape) <= 1:
            raise PipelineInputError(
                f"2D Deep Learning 生成了退化平面：{row.get(ID_COLUMN, '')}/shape={selected.shape}"
            )
        channels.append(selected[y_slice, x_slice])
    tensor_np = np.stack(channels, axis=0).astype("float32")
    tensor = torch.from_numpy(tensor_np).unsqueeze(0).to(device)
    tensor = F.interpolate(tensor, size=as_int_pair(config.get("sliceSize"), (224, 224)), mode="bilinear", align_corners=False)
    tensor, adapter = adapt_model_channels(
        tensor,
        torch,
        target_channels=3,
        policy=str(config.get("channelAdapter", "grouped_mean_projection") or "grouped_mean_projection"),
    )
    meta = {
        **input_meta,
        "actualInputChannels": int(len(sequences)),
        "modelInputChannels": 3,
        "sliceIndex": slice_index,
        "channelAdapter": adapter,
        "channelAdapterGroups": describe_channel_adapter(sequences, 3, adapter),
        "roiStrategy": roi_strategy + ":" + str(input_meta["roiStrategy"]),
        "sourceRoiElements": int(shared_mask.sum()),
        "modelRoiElements": int(slice_mask.sum()),
        "roiVoxels": int(shared_mask.sum()) if effective_dimension == 3 else 0,
        "roiPixels": int(slice_mask.sum()),
        "roiElements": int(slice_mask.sum()),
        "roiMarginMm": margin_mm,
        "roiMarginPixels": list(margin_pixels),
        "modelPlaneSpacingMm": list(plane_spacing),
        "cropPhysicalSizeMm": [
            float((crop[index].stop - crop[index].start) * plane_spacing[index])
            for index in range(2)
        ],
        "modelSpatialDimension": 2,
        "spatialAdapter": spatial_adapter,
    }
    return tensor, meta


def prepare_3d_tensor(
    row: pd.Series,
    config: Dict[str, object],
    np,
    sitk,
    torch,
    F,
    device,
    target_channels: Optional[int] = None,
):
    sequences, arrays, masks, shared_mask, input_meta = load_patient_arrays(row, np, sitk)
    effective_dimension = int(input_meta.get("effectiveSpatialDimension", shared_mask.ndim) or shared_mask.ndim)
    if shared_mask.ndim != 3 or effective_dimension != 3 or bool(input_meta.get("force2D", False)):
        raise PipelineInputError(
            f"3D Deep Learning 模型只接受真实 3D 体数据：{row.get(ID_COLUMN, '')}。"
            "二维/伪二维影像请使用 2D 模型。"
        )
    scaled_arrays = [robust_scale(np, array, channel_mask) for array, channel_mask in zip(arrays, masks)]
    spatial_adapter = "native_3d"
    numpy_axis_spacing = tuple(float(value) for value in input_meta.get("numpyAxisSpacing", ()))
    margin_mm = float(config.get("roiMarginMm3D", 8.0) or 8.0)
    crop, margin_voxels = bbox_from_mask(np, shared_mask, margin_mm, numpy_axis_spacing)
    channels = []
    for scaled in scaled_arrays:
        channels.append(scaled[crop])
    tensor_np = np.stack(channels, axis=0).astype("float32")
    tensor = torch.from_numpy(tensor_np).unsqueeze(0).to(device)
    tensor = F.interpolate(tensor, size=as_int_triplet(config.get("volumeSize"), (32, 96, 96)), mode="trilinear", align_corners=False)
    model_channels = int(target_channels or len(sequences))
    tensor, channel_adapter = adapt_model_channels(
        tensor,
        torch,
        target_channels=model_channels,
        policy=str(config.get("channelAdapter", "grouped_mean_projection") or "grouped_mean_projection"),
    )
    meta = {
        **input_meta,
        "actualInputChannels": int(len(sequences)),
        "modelInputChannels": model_channels,
        "channelAdapter": channel_adapter,
        "channelAdapterGroups": describe_channel_adapter(sequences, model_channels, channel_adapter),
        "spatialAdapter": spatial_adapter,
        "modelSpatialDimension": 3,
        "roiStrategy": "roi_bbox:" + str(input_meta["roiStrategy"]),
        "roiVoxels": int(shared_mask.sum()),
        "roiElements": int(shared_mask.sum()),
        "roiMarginMm": margin_mm,
        "roiMarginVoxels": list(margin_voxels),
        "cropPhysicalSizeMm": [
            float((crop[index].stop - crop[index].start) * numpy_axis_spacing[index])
            for index in range(3)
        ],
    }
    return tensor, meta


def safe_float(value) -> float:
    try:
        result = float(value)
        if math.isfinite(result):
            return result
    except (TypeError, ValueError):
        pass
    return 0.0


def extract_torch_features(
    queue: pd.DataFrame,
    config: Dict[str, object],
    progress_callback: Optional[ProgressCallback] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    np, sitk, torch, nn, F = import_torch_stack()
    device = resolve_device(torch, config)
    channel_info = infer_channel_info(queue)
    max_channels = int(channel_info["maxInputChannels"] or 1)
    model, feature_dim, model_meta = build_torch_model(config, torch, nn, input_channels=max_channels)
    model.to(device)
    weight_meta = load_torch_weights(model, resolve_weight_path(config), torch, device, model_meta=model_meta)
    model.eval()

    model_id = str(config.get("modelId", "resnet18") or "resnet18")
    rows = []
    total = int(len(queue))
    per_sample_meta = []
    three_dimensional = is_3d_model(config)

    with torch.no_grad():
        for index, (_, row) in enumerate(queue.iterrows(), start=1):
            patient_id = str(row[ID_COLUMN])
            if progress_callback:
                progress_callback(index - 1, total, patient_id)
            if three_dimensional:
                tensor, sample_meta = prepare_3d_tensor(
                    row,
                    config,
                    np,
                    sitk,
                    torch,
                    F,
                    device,
                    target_channels=max_channels,
                )
            else:
                tensor, sample_meta = prepare_2d_tensor(row, config, np, sitk, torch, F, device)
            output = model(tensor)
            if isinstance(output, (list, tuple)):
                output = output[0]
            vector = output.detach().cpu().reshape(-1).numpy()
            feature_row = {ID_COLUMN: patient_id}
            for feature_index, value in enumerate(vector, start=1):
                feature_row[f"dl_{model_id}_{sample_meta['actualInputChannels']}ch_emb_{feature_index:03d}"] = safe_float(value)
            rows.append(feature_row)
            if len(per_sample_meta) < 12:
                per_sample_meta.append({"ID": patient_id, **sample_meta})
            if progress_callback:
                progress_callback(index, total, patient_id)

    table = pd.DataFrame(rows)
    meta = {
        "mode": "torch_inference",
        "engine": "torch",
        "torchVersion": str(getattr(torch, "__version__", "unknown")),
        "deviceUsed": str(device),
        "featureDim": int(feature_dim),
        "observedFeatureDim": max(0, int(len(table.columns) - 1)),
        "minInputChannels": channel_info["minInputChannels"],
        "maxInputChannels": channel_info["maxInputChannels"],
        "sequenceNames": channel_info["sequenceNames"],
        "samplePreview": per_sample_meta,
        "channelAdapters": sorted({str(item.get("channelAdapter", "")) for item in per_sample_meta if item.get("channelAdapter")}),
        "roiStrategies": sorted({str(item.get("roiStrategy", "")) for item in per_sample_meta if item.get("roiStrategy")}),
        **model_meta,
        **weight_meta,
    }
    return table, meta


def extract_medical3d_sidecar_features(
    queue: pd.DataFrame,
    config: Dict[str, object],
    output_dir: Path,
    progress_callback: Optional[ProgressCallback] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    queue_path = output_dir / "medical3d_queue.csv"
    queue.to_csv(queue_path, index=False, encoding="utf-8-sig")
    if progress_callback:
        progress_callback(0, int(len(queue)), "准备 MedicalNet 预训练模型")
    result = run_ai_action(
        "medical3d_foundation",
        {
            "outputDir": str(output_dir / "medical3d_foundation"),
            "queuePath": str(queue_path),
            "config": config,
            "limit": 0,
        },
        output_dir,
        timeout_seconds=24 * 60 * 60,
        request_name="medical3d_foundation",
    )
    feature_path = Path(str(result.get("featurePath", "") or ""))
    if not feature_path.exists():
        raise PipelineInputError("MedicalNet 侧车已返回，但没有生成 medical3d_features.csv。")
    table = read_table(feature_path)
    if ID_COLUMN not in table.columns:
        raise PipelineInputError("MedicalNet 特征表缺少 ID 列。")
    if progress_callback:
        progress_callback(int(len(queue)), int(len(queue)), "MedicalNet 特征完成")
    meta = {
        "mode": "medicalnet_pretrained_inference",
        "engine": "radiomics_ai_sidecar",
        "featureDim": int(result.get("featureDim", max(0, len(table.columns) - 1)) or 0),
        "observedFeatureDim": max(0, int(len(table.columns) - 1)),
        "minInputChannels": int(result.get("minInputChannels", 0) or 0),
        "maxInputChannels": int(result.get("maxInputChannels", 0) or 0),
        "sequenceNames": result.get("sequenceNames", []),
        "samplePreview": result.get("samplePreview", []),
        "modelAssetStatus": "medicalnet_pretrained_loaded",
        "weightsLoaded": True,
        "asset": result.get("asset", {}),
        "assetPath": result.get("assetPath", ""),
        "aiRequestPath": result.get("aiRequestPath", ""),
        "aiResponsePath": result.get("aiResponsePath", ""),
        "aiLogPath": result.get("aiLogPath", ""),
        "note": "已在现代 AI 侧车环境加载官方 MedicalNet 预训练权重；多序列 MRI 首层权重按通道数守恒扩展。",
    }
    return table, meta


def extract_deep_features_from_manifest(
    manifest_path: object,
    output_csv: Optional[object] = None,
    config_path: Optional[object] = None,
    source_path: Optional[object] = None,
    progress_callback: Optional[ProgressCallback] = None,
    engine: Optional[str] = None,
) -> Dict[str, object]:
    manifest = load_queue_manifest(manifest_path)
    output_dir = output_dir_from_manifest(manifest)
    output_dir.mkdir(parents=True, exist_ok=True)
    queue = matched_queue(manifest)
    config = load_model_config(manifest, config_path)
    selected_engine = str(engine or config.get("engine", "torch") or "torch").strip().lower()

    if progress_callback:
        progress_callback(0, int(len(queue)), "准备深度特征")

    precomputed = find_precomputed_table(source_path)
    if precomputed:
        provenance_config = dict(config)
        provenance_config["engine"] = selected_engine
        feature_table, meta = load_precomputed_features(precomputed, queue, config=provenance_config)
    elif selected_engine in {"interface", "stub", "dryrun"}:
        feature_table, meta = build_interface_features(queue, config)
    elif selected_engine in {"torch", "real", "model"}:
        local_training_weight = str(config.get("weights", "") or "").lower() == "local" and bool(str(config.get("weightPath", "") or "").strip())
        use_medicalnet = is_3d_model(config) and str(config.get("pretrained", "") or "").lower() in {"medicalnet", "med3d"} and not local_training_weight
        if use_medicalnet:
            feature_table, meta = extract_medical3d_sidecar_features(queue, config, output_dir, progress_callback=progress_callback)
        else:
            feature_table, meta = extract_torch_features(queue, config, progress_callback=progress_callback)
    else:
        raise PipelineInputError(f"不支持的 Deep Learning 引擎：{selected_engine}。可选 torch / interface。")

    if progress_callback:
        progress_callback(int(len(queue)), int(len(queue)), "深度特征完成")

    output_path = Path(str(output_csv)) if output_csv else output_dir / "deep_features.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    feature_table.to_csv(output_path, index=False, encoding="utf-8-sig")

    # Archive the fully resolved configuration even when the CLI used the
    # built-in default.  Downstream attribution must be able to reconstruct
    # the exact backbone contract without guessing which defaults were active.
    config_snapshot_path = output_dir / "deep_learning_model_config.json"
    write_json(config_snapshot_path, config)

    summary = {
        "schema": "huangsir.radiomics.deep_feature_summary.v2",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "output": str(output_path),
        "samples": int(len(feature_table)),
        "features": max(0, int(len(feature_table.columns) - 1)),
        "modelId": str(config.get("modelId", "")),
        "modelLabel": str(config.get("modelLabel", "")),
        "modelCode": str(config.get("modelCode", "")),
        "family": str(config.get("family", "")),
        "input": str(config.get("input", "")),
        "embedding": str(config.get("embedding", "")),
        "tier": str(config.get("tier", MODEL_TIER.get(str(config.get("modelId", "")), "VIP"))),
        "modelConfigPath": str(config_snapshot_path),
        **meta,
    }
    if (
        config.get("formalValidationEligible") is False
        or str(config.get("researchUse", "") or "").strip().lower()
        == "exploratory"
    ):
        mark_exploratory_readiness(
            summary,
            "deep_full_cohort_supervised_training",
            "Deep Learning 权重由当前完整队列监督训练，同队列后续 holdout/CV 不构成有效验证；本次输出仅限探索性使用。",
        )
    merge_exploratory_readiness(summary, meta)
    summary_path = output_path.with_name("deep_feature_summary.json")
    write_json(summary_path, summary)
    manifest.setdefault("outputs", {})["deepFeatures"] = str(output_path)
    manifest.setdefault("outputs", {})["deepLearningModelConfig"] = str(config_snapshot_path)
    manifest["deepSummary"] = str(summary_path)
    merge_exploratory_readiness(manifest, summary)
    write_json(Path(str(manifest_path)), manifest)
    return summary


def load_deep_feature_summary(output_dir: object) -> Optional[Dict[str, object]]:
    path = Path(str(output_dir)) / "deep_feature_summary.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare Deep Learning feature table from a queue manifest.")
    parser.add_argument("--manifest", required=True, help="Path to queue_manifest.json")
    parser.add_argument("--config", default="", help="Path to deep_learning_model_config.json")
    parser.add_argument("--source", default="", help="Optional precomputed deep feature table or folder")
    parser.add_argument("--output", default="", help="Output deep_features.csv")
    parser.add_argument("--engine", default="torch", choices=["torch", "interface"], help="Deep feature engine")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        summary = extract_deep_features_from_manifest(
            manifest_path=args.manifest,
            config_path=args.config or None,
            source_path=args.source or None,
            output_csv=args.output or None,
            engine=args.engine,
        )
    except PipelineInputError as exc:
        print("深度特征失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
