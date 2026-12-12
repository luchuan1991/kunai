from __future__ import annotations

import hashlib
import json
import math
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd


WSI_EXTENSIONS = {".svs", ".ndpi", ".mrxs", ".scn"}
RASTER_EXTENSIONS = {".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp"}


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def array_sha256(values) -> str:
    import numpy as np

    array = np.ascontiguousarray(values)
    digest = hashlib.sha256()
    digest.update(str(array.dtype).encode("ascii"))
    digest.update(json.dumps(list(array.shape), separators=(",", ":")).encode("ascii"))
    digest.update(array.tobytes(order="C"))
    return digest.hexdigest()


def package_version(name: str) -> str:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:  # noqa: BLE001
        return "unknown"


def _load_openslide_module():
    """Return an OpenSlide-compatible module, preferring the official binding.

    The Python 3.10+ AI environment ships ``openslide-python``.  The Python 3.7
    main environment has no official binding compatible with the bundled
    OpenSlide 4.x library, so fall back to the in-repo ctypes binding that drives
    the same ``openslide-bin`` native library.  Returns ``None`` when no OpenSlide
    backend is available; callers then use the bounded PIL thumbnail path.
    """

    try:
        import openslide

        return openslide
    except Exception:  # noqa: BLE001
        pass
    try:
        from medradiomics.models.pathology import openslide_native

        if openslide_native.available():
            return openslide_native
    except Exception:  # noqa: BLE001
        pass
    return None


class SlideReader:
    def __init__(self, path: Path):
        self.path = path
        self.backend = "pillow"
        self.slide = None
        self.image = None
        self.level_downsamples = [1.0]
        self.level_dimensions: List[Tuple[int, int]] = []
        self.objective_power = 20.0
        if path.suffix.lower() in WSI_EXTENSIONS or path.suffix.lower() in {".tif", ".tiff"}:
            slide_module = _load_openslide_module()
            if slide_module is not None:
                try:
                    self.slide = slide_module.OpenSlide(str(path))
                    self.backend = "openslide"
                    self.level_downsamples = [float(value) for value in self.slide.level_downsamples]
                    self.level_dimensions = [(int(width), int(height)) for width, height in self.slide.level_dimensions]
                    objective = self.slide.properties.get(slide_module.PROPERTY_NAME_OBJECTIVE_POWER, "")
                    try:
                        self.objective_power = float(objective)
                    except (TypeError, ValueError):
                        self.objective_power = 20.0
                    return
                except Exception:  # noqa: BLE001
                    self.slide = None
        from PIL import Image

        self.image = Image.open(path).convert("RGB")
        self.level_dimensions = [(int(self.image.width), int(self.image.height))]

    @property
    def dimensions(self) -> Tuple[int, int]:
        return self.level_dimensions[0]

    def thumbnail(self, max_side: int = 1200):
        from PIL import Image

        if self.backend == "openslide" and self.slide is not None:
            width, height = self.dimensions
            scale = min(1.0, float(max_side) / max(width, height))
            return self.slide.get_thumbnail((max(1, int(width * scale)), max(1, int(height * scale)))).convert("RGB")
        image = self.image.copy()
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        return image

    def read_tile(self, x: int, y: int, level: int, level_size: int, tile_size: int):
        from PIL import Image

        if self.backend == "openslide" and self.slide is not None:
            tile = self.slide.read_region((int(x), int(y)), int(level), (int(level_size), int(level_size))).convert("RGB")
        else:
            level0_size = max(1, int(round(level_size * self.level_downsamples[level])))
            tile = self.image.crop((int(x), int(y), int(x + level0_size), int(y + level0_size))).convert("RGB")
        if tile.size != (tile_size, tile_size):
            tile = tile.resize((tile_size, tile_size), Image.Resampling.LANCZOS)
        return tile

    def close(self) -> None:
        if self.slide is not None:
            self.slide.close()
        if self.image is not None:
            self.image.close()


def tissue_mask_from_thumbnail(image):
    import numpy as np

    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    maximum = rgb.max(axis=2).astype(float)
    minimum = rgb.min(axis=2).astype(float)
    saturation = np.divide(maximum - minimum, np.maximum(maximum, 1.0))
    brightness = rgb.mean(axis=2)
    mask = (saturation > 0.08) & (brightness < 235.0) & (brightness > 20.0)
    try:
        from scipy import ndimage

        mask = ndimage.binary_opening(mask, structure=np.ones((3, 3), dtype=bool))
        mask = ndimage.binary_closing(mask, structure=np.ones((7, 7), dtype=bool))
        mask = ndimage.binary_fill_holes(mask)
    except Exception:  # noqa: BLE001
        pass
    return rgb, mask.astype(bool)


def choose_level(reader: SlideReader, target_magnification: float, tile_size: int) -> Tuple[int, int, float]:
    target_downsample = max(1.0, float(reader.objective_power) / max(1.0, float(target_magnification)))
    level = min(range(len(reader.level_downsamples)), key=lambda index: abs(math.log(max(reader.level_downsamples[index], 1e-6) / target_downsample)))
    level_downsample = float(reader.level_downsamples[level])
    level_size = max(16, int(round(tile_size * target_downsample / level_downsample)))
    return level, level_size, target_downsample


def sample_tissue_coordinates(
    reader: SlideReader,
    thumbnail_mask,
    thumbnail_size: Tuple[int, int],
    target_downsample: float,
    tile_size: int,
    max_tiles: int,
    min_tissue_fraction: float,
) -> List[Tuple[int, int, float]]:
    import numpy as np

    width, height = reader.dimensions
    thumb_width, thumb_height = thumbnail_size
    level0_tile = max(1, int(round(tile_size * target_downsample)))
    stride = level0_tile
    candidates = []
    for y in range(0, max(1, height - level0_tile + 1), stride):
        for x in range(0, max(1, width - level0_tile + 1), stride):
            x0 = max(0, int(math.floor(x / max(1, width) * thumb_width)))
            y0 = max(0, int(math.floor(y / max(1, height) * thumb_height)))
            x1 = min(thumb_width, max(x0 + 1, int(math.ceil((x + level0_tile) / max(1, width) * thumb_width))))
            y1 = min(thumb_height, max(y0 + 1, int(math.ceil((y + level0_tile) / max(1, height) * thumb_height))))
            patch = thumbnail_mask[y0:y1, x0:x1]
            fraction = float(patch.mean()) if patch.size else 0.0
            if fraction >= min_tissue_fraction:
                candidates.append((int(x), int(y), fraction))
    if not candidates:
        return []
    candidates.sort(key=lambda item: (-item[2], item[1], item[0]))
    if len(candidates) <= max_tiles:
        return candidates
    indices = np.linspace(0, len(candidates) - 1, num=max_tiles, dtype=int)
    return [candidates[int(index)] for index in indices]


def macenko_normalize(image):
    import numpy as np
    from PIL import Image

    array = np.asarray(image.convert("RGB"), dtype=np.float64)
    flat = array.reshape(-1, 3)
    optical_density = -np.log((flat + 1.0) / 255.0)
    valid = np.all(optical_density > 0.15, axis=1)
    if int(valid.sum()) < 100:
        return image
    od_valid = optical_density[valid]
    covariance = np.cov(od_valid, rowvar=False)
    eigenvalues, eigenvectors = np.linalg.eigh(covariance)
    vectors = eigenvectors[:, np.argsort(eigenvalues)[-2:]]
    projections = od_valid.dot(vectors)
    angles = np.arctan2(projections[:, 1], projections[:, 0])
    minimum = float(np.percentile(angles, 1.0))
    maximum = float(np.percentile(angles, 99.0))
    first = vectors.dot(np.array([math.cos(minimum), math.sin(minimum)]))
    second = vectors.dot(np.array([math.cos(maximum), math.sin(maximum)]))
    stain = np.stack([first, second], axis=1)
    if stain[0, 0] < stain[0, 1]:
        stain = stain[:, ::-1]
    concentrations, _, _, _ = np.linalg.lstsq(stain, optical_density.T, rcond=None)
    maximum_concentrations = np.percentile(concentrations, 99.0, axis=1)
    maximum_concentrations = np.where(maximum_concentrations > 1e-6, maximum_concentrations, 1.0)
    target_stain = np.array([[0.5626, 0.2159], [0.7201, 0.8012], [0.4062, 0.5581]], dtype=float)
    target_maximum = np.array([1.9705, 1.0308], dtype=float)
    normalized_concentrations = concentrations / maximum_concentrations.reshape(-1, 1) * target_maximum.reshape(-1, 1)
    normalized = 255.0 * np.exp(-target_stain.dot(normalized_concentrations))
    normalized = np.clip(normalized.T.reshape(array.shape), 0, 255).astype(np.uint8)
    return Image.fromarray(normalized, mode="RGB")


def reinhard_normalize(image):
    """Apply a fixed-reference Reinhard normalization in CIE LAB space."""

    import numpy as np
    from PIL import Image, ImageCms

    rgb = image.convert("RGB")
    rgb_array = np.asarray(rgb, dtype=np.uint8)
    tissue = np.any(rgb_array < 235, axis=2)
    if int(tissue.sum()) < 100:
        return rgb
    srgb_profile = ImageCms.createProfile("sRGB")
    lab_profile = ImageCms.createProfile("LAB")
    to_lab = ImageCms.buildTransformFromOpenProfiles(srgb_profile, lab_profile, "RGB", "LAB")
    to_rgb = ImageCms.buildTransformFromOpenProfiles(lab_profile, srgb_profile, "LAB", "RGB")
    lab_image = ImageCms.applyTransform(rgb, to_lab)
    lab = np.asarray(lab_image, dtype=np.float64)
    tissue_values = lab[tissue]
    source_mean = tissue_values.mean(axis=0)
    source_std = tissue_values.std(axis=0)
    source_std = np.where(source_std > 1e-6, source_std, 1.0)
    # Fixed neutral H&E reference in Pillow's 8-bit LAB encoding.
    target_mean = np.asarray([148.0, 146.0, 139.0], dtype=np.float64)
    target_std = np.asarray([38.0, 13.0, 11.0], dtype=np.float64)
    normalized = (lab - source_mean.reshape(1, 1, 3)) / source_std.reshape(1, 1, 3)
    normalized = normalized * target_std.reshape(1, 1, 3) + target_mean.reshape(1, 1, 3)
    normalized = np.clip(normalized, 0, 255).astype(np.uint8)
    normalized_image = Image.fromarray(normalized, mode="LAB")
    return ImageCms.applyTransform(normalized_image, to_rgb).convert("RGB")


def create_qc_thumbnail(image, coordinates: Sequence[Tuple[int, int, float]], slide_dimensions: Tuple[int, int], output_path: Path) -> None:
    from PIL import ImageDraw

    thumbnail = image.copy().convert("RGB")
    draw = ImageDraw.Draw(thumbnail)
    slide_width, slide_height = slide_dimensions
    thumb_width, thumb_height = thumbnail.size
    for x, y, _ in coordinates[:256]:
        tx = int(x / max(1, slide_width) * thumb_width)
        ty = int(y / max(1, slide_height) * thumb_height)
        radius = max(1, int(min(thumb_width, thumb_height) * 0.004))
        draw.rectangle((tx - radius, ty - radius, tx + radius, ty + radius), outline=(183, 83, 91), width=1)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    thumbnail.save(output_path, quality=90)


def _imagenet_transform(image_size: int = 224):
    from torchvision import transforms

    return transforms.Compose(
        [
            transforms.Resize((image_size, image_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )


def load_feature_model(config: Dict[str, object], device):
    import torch

    backbone = str(config.get("backbone", "resnet50_imagenet") or "resnet50_imagenet")
    model_id = str(config.get("modelId", "") or "")
    if backbone == "resnet50_imagenet":
        from torchvision import models

        try:
            weights = models.ResNet50_Weights.IMAGENET1K_V2
            model = models.resnet50(weights=weights)
            weight_source = str(weights.url)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("ResNet50 ImageNet 权重未准备成功；首次使用需要联网下载。原始错误：" + str(exc)) from exc
        dimension = int(model.fc.in_features)
        model.fc = torch.nn.Identity()
        model.eval().to(device)
        return model, _imagenet_transform(224), dimension, {
            "backbone": backbone,
            "modelId": "torchvision/resnet50",
            "weightsLoaded": True,
            "weightsSource": weight_source,
            "gated": False,
            "forwardMode": "standard",
        }

    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if bool(config.get("requiresToken", False)) and not token:
        raise RuntimeError(
            f"{model_id} 是受授权约束的模型。请先在系统环境变量设置 HF_TOKEN，"
            "并在 Hugging Face 接受该模型许可；系统不会使用随机权重替代。"
        )
    if backbone == "conch":
        try:
            from conch.open_clip_custom import create_model_from_pretrained

            model, preprocess = create_model_from_pretrained("conch_ViT-B-16", checkpoint_path=f"hf_hub:{model_id}")
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "CONCH 需要官方 conch 包、模型许可和可用权重。请重新部署 AI 环境并确认 HF_TOKEN。原始错误：" + str(exc)
            ) from exc
        model.eval().to(device)
        return model, preprocess, int(config.get("embeddingDimensions", 512) or 512), {
            "backbone": backbone,
            "modelId": model_id,
            "weightsLoaded": True,
            "weightsSource": f"hf-hub:{model_id}",
            "gated": True,
            "forwardMode": "encode_image",
        }

    try:
        import timm
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("UNI2/Virchow2 需要 timm，请重新部署 AI 环境。") from exc
    try:
        if backbone == "virchow2":
            model = timm.create_model(
                f"hf-hub:{model_id}",
                pretrained=True,
                mlp_layer=timm.layers.SwiGLUPacked,
                act_layer=torch.nn.SiLU,
            )
            forward_mode = "virchow_tokens"
        else:
            model = timm.create_model(
                f"hf-hub:{model_id}",
                pretrained=True,
                init_values=1e-5,
                dynamic_img_size=True,
            )
            forward_mode = "standard"
        data_config = timm.data.resolve_model_data_config(model)
        transform = timm.data.create_transform(**data_config, is_training=False)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"{model_id} 权重未加载成功。请确认已接受模型许可、HF_TOKEN 有效且电脑可联网。原始错误：{exc}"
        ) from exc
    model.eval().to(device)
    dimension = int(getattr(model, "num_features", 0) or config.get("embeddingDimensions", 0) or 1024)
    if backbone == "virchow2":
        dimension *= 2
    return model, transform, dimension, {
        "backbone": backbone,
        "modelId": model_id,
        "weightsLoaded": True,
        "weightsSource": f"hf-hub:{model_id}",
        "gated": bool(config.get("requiresToken", False)),
        "forwardMode": forward_mode,
    }


def forward_embeddings(model, tensor, mode: str):
    import torch

    if mode == "encode_image":
        output = model.encode_image(tensor)
    else:
        output = model(tensor)
    if isinstance(output, (tuple, list)):
        output = output[0]
    if isinstance(output, dict):
        if "x" in output:
            output = output["x"]
        elif "features" in output:
            output = output["features"]
        else:
            output = next(iter(output.values()))
    if output.ndim == 3:
        if mode == "virchow_tokens":
            class_token = output[:, 0]
            patch_start = 5 if output.shape[1] > 5 else 1
            patch_mean = output[:, patch_start:].mean(dim=1)
            output = torch.cat([class_token, patch_mean], dim=1)
        else:
            output = output.mean(dim=1)
    if output.ndim > 2:
        output = output.flatten(1)
    return output


def model_fingerprint(model) -> str:
    digest = hashlib.sha256()
    count = 0
    for name, parameter in model.state_dict().items():
        digest.update(str(name).encode("utf-8"))
        array = parameter.detach().cpu().contiguous().view(-1)
        if array.numel() > 0:
            sample = array[: min(64, array.numel())].numpy().tobytes()
            digest.update(sample)
        count += 1
        if count >= 256:
            break
    return digest.hexdigest()


def aggregate_embeddings(patient_id: str, embeddings, backbone: str, pooling: Sequence[str]) -> Dict[str, object]:
    import numpy as np

    values = np.asarray(embeddings, dtype=float)
    row: Dict[str, object] = {"ID": patient_id}
    safe_backbone = "".join(character if character.isalnum() else "_" for character in backbone.lower()).strip("_")
    statistics = {
        "mean": np.mean(values, axis=0),
        "std": np.std(values, axis=0),
        "max": np.max(values, axis=0),
        "q25": np.quantile(values, 0.25, axis=0),
        "q75": np.quantile(values, 0.75, axis=0),
    }
    for statistic in pooling:
        if statistic not in statistics:
            continue
        for index, value in enumerate(statistics[statistic]):
            row[f"he_{safe_backbone}_{statistic}_{index:04d}"] = float(value)
    row["he_tile_count"] = int(values.shape[0])
    return row


def run_wsi_foundation_request(payload: Dict[str, object]) -> Dict[str, object]:
    import numpy as np
    import torch

    output_dir = Path(str(payload.get("outputDir", "") or ""))
    output_dir.mkdir(parents=True, exist_ok=True)
    config = payload.get("config", {}) if isinstance(payload.get("config", {}), dict) else {}
    slides = payload.get("slides", []) if isinstance(payload.get("slides", []), list) else []
    if not slides:
        raise ValueError("WSI foundation request has no matched slides.")
    patient_ids = [
        str(value.get("ID", "") or "").strip()
        for value in slides
        if isinstance(value, dict)
    ]
    if (
        len(patient_ids) != len(slides)
        or any(not value for value in patient_ids)
        or len(set(patient_ids)) != len(patient_ids)
    ):
        raise ValueError(
            "WSI foundation requires one unique slide bag per clinical patient ID."
        )
    device_request = str(config.get("device", "auto") or "auto").lower()
    if device_request == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("所选病理方案要求 CUDA，但当前 AI 环境没有可用 GPU。")
    device = torch.device("cuda" if torch.cuda.is_available() and device_request != "cpu" else "cpu")
    model, transform, expected_dimension, asset = load_feature_model(config, device)
    asset["modelFingerprint"] = model_fingerprint(model)
    asset["torchVersion"] = package_version("torch")
    asset["torchvisionVersion"] = package_version("torchvision")
    asset["timmVersion"] = package_version("timm")
    asset["device"] = str(device)
    tile_size = int(config.get("tileSize", 224) or 224)
    target_magnification = float(config.get("targetMagnification", 20) or 20)
    max_tiles = int(config.get("maxTilesPerSlide", 256) or 256)
    minimum_tissue = float(config.get("minTissueFraction", 0.35) or 0.35)
    pooling = [str(item) for item in config.get("pooling", ["mean", "std"]) if str(item)]
    stain_method = str(config.get("stainNormalization", "macenko") or "macenko").lower()
    aggregator = str(config.get("aggregator", "statistical_pooling") or "statistical_pooling")
    if aggregator != "statistical_pooling":
        raise RuntimeError("当前 WSI 执行器只支持 statistical_pooling；attention MIL 训练器尚未启用。")
    asset["stainNormalization"] = stain_method
    asset["aggregator"] = aggregator
    asset_path = output_dir / "pathology_model_asset.json"
    write_json(asset_path, asset)
    asset_sha256 = file_sha256(asset_path)
    batch_size = max(1, int(config.get("batchSize", 16 if device.type == "cuda" else 8) or 8))
    embedding_dir = output_dir / "tile_embeddings"
    qc_dir = output_dir / "wsi_qc"
    embedding_dir.mkdir(parents=True, exist_ok=True)
    qc_dir.mkdir(parents=True, exist_ok=True)
    feature_rows = []
    qc_rows = []
    failures = []
    for slide_index, slide_entry in enumerate(slides, 1):
        patient_id = str(slide_entry.get("ID", "") or "").strip()
        slide_path = Path(str(slide_entry.get("path", "") or ""))
        if not patient_id or not slide_path.exists():
            failures.append({"ID": patient_id, "path": str(slide_path), "error": "missing slide"})
            continue
        reader = None
        try:
            reader = SlideReader(slide_path)
            thumbnail = reader.thumbnail(1200)
            _, tissue_mask = tissue_mask_from_thumbnail(thumbnail)
            level, level_size, target_downsample = choose_level(reader, target_magnification, tile_size)
            coordinates = sample_tissue_coordinates(
                reader,
                tissue_mask,
                thumbnail.size,
                target_downsample,
                tile_size,
                max_tiles,
                minimum_tissue,
            )
            if not coordinates:
                raise RuntimeError("未检测到满足阈值的组织区域")
            create_qc_thumbnail(thumbnail, coordinates, reader.dimensions, qc_dir / f"{patient_id}_sampling.jpg")
            tensors = []
            embeddings = []
            processed = 0
            for x, y, _ in coordinates:
                tile = reader.read_tile(x, y, level, level_size, tile_size)
                if stain_method == "macenko":
                    tile = macenko_normalize(tile)
                elif stain_method == "reinhard":
                    tile = reinhard_normalize(tile)
                tensors.append(transform(tile))
                if len(tensors) >= batch_size:
                    batch = torch.stack(tensors).to(device)
                    with torch.inference_mode():
                        encoded = forward_embeddings(model, batch, str(asset.get("forwardMode", "standard")))
                    embeddings.append(encoded.detach().cpu().float().numpy())
                    processed += len(tensors)
                    tensors = []
            if tensors:
                batch = torch.stack(tensors).to(device)
                with torch.inference_mode():
                    encoded = forward_embeddings(model, batch, str(asset.get("forwardMode", "standard")))
                embeddings.append(encoded.detach().cpu().float().numpy())
                processed += len(tensors)
            matrix = np.concatenate(embeddings, axis=0)
            if matrix.ndim != 2 or matrix.shape[0] == 0:
                raise RuntimeError("病理模型没有返回二维 tile embedding")
            embedding_path = embedding_dir / f"{patient_id}.npz"
            coordinate_array = np.asarray(
                [[x, y] for x, y, _ in coordinates],
                dtype=np.int64,
            )
            np.savez_compressed(
                str(embedding_path),
                embeddings=matrix.astype(np.float32),
                coordinates=coordinate_array,
            )
            tile_manifest_path = embedding_dir / f"{patient_id}.manifest.json"
            tile_manifest = {
                "schema": "huangsir.radiomics.pathology_tile_bag.v1",
                "createdAt": datetime.now().isoformat(timespec="seconds"),
                "patientId": patient_id,
                "patientGroupId": patient_id,
                "splitUnit": "patient",
                "slidePath": str(slide_path),
                "slideSha256": file_sha256(slide_path),
                "slideDimensions": [int(value) for value in reader.dimensions],
                "objectivePower": float(reader.objective_power),
                "level": int(level),
                "levelSize": int(level_size),
                "targetDownsample": float(target_downsample),
                "targetMagnification": float(target_magnification),
                "tileSize": int(tile_size),
                "tiles": int(matrix.shape[0]),
                "embeddingDimensions": int(matrix.shape[1]),
                "coordinatesSha256": array_sha256(coordinate_array),
                "embeddingPackagePath": str(embedding_path),
                "embeddingPackageSha256": file_sha256(embedding_path),
                "backbone": str(config.get("backbone", "") or ""),
                "stainNormalization": stain_method,
                "modelFingerprint": str(asset.get("modelFingerprint", "") or ""),
                "modelAssetPath": str(asset_path),
                "modelAssetSha256": asset_sha256,
            }
            write_json(tile_manifest_path, tile_manifest)
            feature_rows.append(aggregate_embeddings(patient_id, matrix, str(config.get("backbone", "model")), pooling))
            qc_rows.append(
                {
                    "ID": patient_id,
                    "slidePath": str(slide_path),
                    "backend": reader.backend,
                    "objectivePower": float(reader.objective_power),
                    "level": int(level),
                    "tiles": int(processed),
                    "embeddingDimensions": int(matrix.shape[1]),
                    "tissueFraction": float(tissue_mask.mean()),
                    "slideSha256": tile_manifest["slideSha256"],
                    "embeddingPackageSha256": tile_manifest[
                        "embeddingPackageSha256"
                    ],
                    "tileManifestPath": str(tile_manifest_path),
                    "tileManifestSha256": file_sha256(tile_manifest_path),
                    "status": "ok",
                }
            )
        except Exception as exc:  # noqa: BLE001
            failures.append({"ID": patient_id, "path": str(slide_path), "error": str(exc)})
        finally:
            if reader is not None:
                reader.close()
    if not feature_rows:
        first_error = str(failures[0].get("error", "unknown")) if failures else "unknown"
        raise RuntimeError("所有 WSI 均未生成特征。首个错误：" + first_error)
    feature_table = pd.DataFrame(feature_rows)
    feature_path = output_dir / "he_foundation_features.csv"
    feature_table.to_csv(feature_path, index=False, encoding="utf-8-sig")
    qc_path = output_dir / "wsi_qc.csv"
    pd.DataFrame(qc_rows).to_csv(qc_path, index=False, encoding="utf-8-sig")
    failure_path = output_dir / "wsi_failures.json"
    write_json(failure_path, {"failures": failures})
    write_json(asset_path, asset)
    summary = {
        "schema": "huangsir.radiomics.wsi_foundation_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "mode": "wsi_foundation_embeddings",
        "samples": int(len(feature_table)),
        "failures": int(len(failures)),
        "features": int(max(0, len(feature_table.columns) - 1)),
        "expectedEmbeddingDimensions": int(expected_dimension),
        "featurePath": str(feature_path),
        "qcPath": str(qc_path),
        "failurePath": str(failure_path),
        "assetPath": str(asset_path),
        "assetSha256": asset_sha256,
        "embeddingDir": str(embedding_dir),
        "tileManifestSchema": "huangsir.radiomics.pathology_tile_bag.v1",
        "stainNormalization": stain_method,
        "aggregator": aggregator,
        "asset": asset,
    }
    write_json(output_dir / "wsi_foundation_summary.json", summary)
    return summary
