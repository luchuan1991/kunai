from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Dict, Optional, Tuple

from medradiomics.models.catalog import TORCHVISION_MODEL_ALIASES
from medradiomics.pipeline.core.queue_match import PipelineInputError


WEIGHT_PATH_KEYS = ("weightPath", "weightsPath", "checkpoint", "checkpointPath")


def canonicalize_weight_config(config: Dict[str, object]) -> Dict[str, object]:
    resolved = dict(config or {})
    values = [
        str(resolved.get(key, "") or "").strip()
        for key in WEIGHT_PATH_KEYS
        if str(resolved.get(key, "") or "").strip()
    ]
    if len(set(values)) > 1:
        raise PipelineInputError("Deep Learning 配置包含互相冲突的权重路径别名。")
    resolved["weightPath"] = values[0] if values else ""
    return resolved


def requested_embedding_dim(config: Dict[str, object]) -> int:
    text = str(config.get("embedding", "") or "")
    match = re.search(r"(\d+)", text)
    if not match:
        return 512
    return max(1, int(match.group(1)))


def import_torch_stack():
    try:
        import numpy as np
        import SimpleITK as sitk
        import torch
        import torch.nn as nn
        import torch.nn.functional as F
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(
            "真实 Deep Learning 模型需要 NumPy、SimpleITK、torch。请重新运行一键部署环境。"
            f"原始错误：{exc}"
        ) from exc
    return np, sitk, torch, nn, F


def as_int_pair(value: object, default: Tuple[int, int]) -> Tuple[int, int]:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        try:
            height = int(value[0])
            width = int(value[1])
            if height > 0 and width > 0:
                return height, width
        except (TypeError, ValueError):
            pass
    return default


def as_int_triplet(value: object, default: Tuple[int, int, int]) -> Tuple[int, int, int]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            depth = int(value[0])
            height = int(value[1])
            width = int(value[2])
            if depth > 0 and height > 0 and width > 0:
                return depth, height, width
        except (TypeError, ValueError):
            pass
    return default


def resolve_device(torch, config: Dict[str, object]):
    request = str(config.get("device", "auto") or "auto").strip().lower()
    if request == "cuda":
        if not torch.cuda.is_available():
            raise PipelineInputError("当前电脑没有可用 CUDA，Deep Learning device 不能设置为 cuda。")
        return torch.device("cuda")
    if request == "cpu":
        return torch.device("cpu")
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def is_3d_model(config: Dict[str, object]) -> bool:
    model_id = str(config.get("modelId", "") or "").lower()
    family = str(config.get("family", "") or "").lower()
    input_text = str(config.get("input", "") or "").lower()
    return model_id in {"resnet3d18", "resnet3d50"} or "3d" in family or "3d" in input_text or "volume" in input_text


def stable_seed(model_id: str) -> int:
    digest = hashlib.blake2b(model_id.encode("utf-8"), digest_size=4).digest()
    return int.from_bytes(digest, byteorder="big", signed=False)


def make_torchvision_model(config: Dict[str, object], torch, nn):
    model_id = str(config.get("modelId", "resnet18") or "resnet18")
    alias = TORCHVISION_MODEL_ALIASES.get(model_id)
    if not alias:
        raise PipelineInputError(f"当前 Deep Learning 模型未接入 torchvision：{model_id}")
    try:
        from torchvision import models as tv_models
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("真实 2D Deep Learning 模型需要 torchvision，请重新运行一键部署环境。") from exc
    if not hasattr(tv_models, alias):
        raise PipelineInputError(f"当前 torchvision 版本不支持 {alias}，请更新环境或选择 ResNet/EfficientNet。")

    torch.manual_seed(stable_seed(model_id))
    factory = getattr(tv_models, alias)
    pretrained_request = str(config.get("pretrained", "none") or "none").strip().lower()
    has_local_weights = any(str(config.get(key, "") or "").strip() for key in ("weightPath", "weightsPath", "checkpoint", "checkpointPath"))
    use_pretrained = pretrained_request in {"imagenet", "default", "pretrained", "true", "1", "auto"} and not has_local_weights
    pretrained_meta = {
        "pretrainedWeightsLoaded": False,
        "pretrainedSource": "",
        "pretrainedUrl": "",
    }
    if use_pretrained:
        try:
            weights_enum = tv_models.get_model_weights(factory).DEFAULT
            pretrained_meta = {
                "pretrainedWeightsLoaded": True,
                "pretrainedSource": "ImageNet",
                "pretrainedUrl": str(getattr(weights_enum, "url", "")),
            }
            model = factory(weights=weights_enum)
        except Exception as exc:  # noqa: BLE001
            raise PipelineInputError(
                f"{model_id} 的 ImageNet 预训练权重没有准备成功。首次使用该模型需要联网下载；"
                "也可以在 weightPath 指定本地训练权重。原始错误：" + str(exc)
            ) from exc
    else:
        try:
            model = factory(weights=None)
        except TypeError:
            model = factory(pretrained=False)

    feature_dim = requested_embedding_dim(config)
    if model_id in {"resnet18", "resnet50"} and hasattr(model, "fc"):
        feature_dim = int(model.fc.in_features)
        model.fc = nn.Identity()
    elif model_id == "densenet121" and hasattr(model, "classifier"):
        feature_dim = int(model.classifier.in_features)
        model.classifier = nn.Identity()
    elif model_id == "efficientnet_b0" and hasattr(model, "classifier"):
        classifier = model.classifier
        if hasattr(classifier, "__getitem__") and len(classifier) > 1 and hasattr(classifier[-1], "in_features"):
            feature_dim = int(classifier[-1].in_features)
        model.classifier = nn.Identity()
    elif model_id in {"vit_base", "medical_transformer"} and hasattr(model, "heads"):
        heads = model.heads
        if hasattr(heads, "head") and hasattr(heads.head, "in_features"):
            feature_dim = int(heads.head.in_features)
        model.heads = nn.Identity()
    elif model_id == "swin_tiny" and hasattr(model, "head"):
        if hasattr(model.head, "in_features"):
            feature_dim = int(model.head.in_features)
        model.head = nn.Identity()
    else:
        raise PipelineInputError(f"已找到模型 {model_id}，但无法替换分类头为特征输出层。")

    return model, feature_dim, {
        "architecture": alias,
        "inputTensor": "B,C,H,W",
        "modelInputChannels": 3,
        **pretrained_meta,
    }


def make_conv3d_block(nn, in_channels: int, out_channels: int, stride: int = 1):
    return nn.Sequential(
        nn.Conv3d(in_channels, out_channels, kernel_size=3, stride=stride, padding=1, bias=False),
        nn.BatchNorm3d(out_channels),
        nn.ReLU(inplace=True),
        nn.Conv3d(out_channels, out_channels, kernel_size=3, stride=1, padding=1, bias=False),
        nn.BatchNorm3d(out_channels),
    )


def make_resnet3d(config: Dict[str, object], torch, nn, input_channels: int):
    model_id = str(config.get("modelId", "resnet3d18") or "resnet3d18")
    width = 32 if model_id == "resnet3d18" else 48
    embedding_dim = 512 if model_id == "resnet3d18" else 2048
    torch.manual_seed(stable_seed(model_id))

    class Residual3D(nn.Module):
        def __init__(self, in_channels: int, out_channels: int, stride: int = 1):
            super().__init__()
            self.block = make_conv3d_block(nn, in_channels, out_channels, stride=stride)
            if stride != 1 or in_channels != out_channels:
                self.skip = nn.Sequential(
                    nn.Conv3d(in_channels, out_channels, kernel_size=1, stride=stride, bias=False),
                    nn.BatchNorm3d(out_channels),
                )
            else:
                self.skip = nn.Identity()
            self.act = nn.ReLU(inplace=True)

        def forward(self, x):
            return self.act(self.block(x) + self.skip(x))

    class ResNet3DFeature(nn.Module):
        def __init__(self):
            super().__init__()
            self.stem = nn.Sequential(
                nn.Conv3d(input_channels, width, kernel_size=7, stride=(1, 2, 2), padding=3, bias=False),
                nn.BatchNorm3d(width),
                nn.ReLU(inplace=True),
                nn.MaxPool3d(kernel_size=3, stride=2, padding=1),
            )
            self.layer1 = nn.Sequential(Residual3D(width, width), Residual3D(width, width))
            self.layer2 = nn.Sequential(Residual3D(width, width * 2, stride=2), Residual3D(width * 2, width * 2))
            self.layer3 = nn.Sequential(Residual3D(width * 2, width * 4, stride=2), Residual3D(width * 4, width * 4))
            self.layer4 = nn.Sequential(Residual3D(width * 4, width * 8, stride=2), Residual3D(width * 8, width * 8))
            self.pool = nn.AdaptiveAvgPool3d(1)
            self.proj = nn.Linear(width * 8, embedding_dim)

        def forward(self, x):
            x = self.stem(x)
            x = self.layer1(x)
            x = self.layer2(x)
            x = self.layer3(x)
            x = self.layer4(x)
            x = self.pool(x).flatten(1)
            return self.proj(x)

    model = ResNet3DFeature()
    return model, embedding_dim, {
        "architecture": model_id,
        "inputTensor": "B,C,D,H,W",
        "modelInputChannels": int(input_channels),
    }


def build_torch_model(config: Dict[str, object], torch, nn, input_channels: int):
    if is_3d_model(config):
        return make_resnet3d(config, torch, nn, max(1, int(input_channels)))
    return make_torchvision_model(config, torch, nn)


def resolve_weight_path(config: Dict[str, object]) -> Optional[Path]:
    value = str(canonicalize_weight_config(config).get("weightPath", "") or "").strip()
    if value:
        path = Path(value)
        if not path.exists():
            raise PipelineInputError(f"Deep Learning 权重文件不存在：{path}")
        return path
    return None


def load_torch_weights(model, weight_path: Optional[Path], torch, device, model_meta: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    if weight_path is None:
        if bool((model_meta or {}).get("pretrainedWeightsLoaded")):
            return {
                "weightsLoaded": True,
                "weightsPath": str((model_meta or {}).get("pretrainedUrl", "") or "ImageNet"),
                "weightsSource": "imagenet_pretrained",
                "modelAssetStatus": "imagenet_pretrained_loaded",
                "note": "已加载 torchvision ImageNet 预训练权重并执行模型推理。正式研究建议继续使用当前数据微调。",
            }
        return {
            "weightsLoaded": False,
            "weightsPath": "",
            "modelAssetStatus": "architecture_ready_no_external_weights",
            "note": "已执行真实模型结构推理；当前未提供本地训练/预训练权重，特征用于流程联调，正式研究建议加载权重文件。",
        }

    checkpoint = torch.load(str(weight_path), map_location=device)
    if isinstance(checkpoint, dict):
        state = checkpoint.get("state_dict") or checkpoint.get("model_state_dict") or checkpoint.get("model") or checkpoint
    else:
        state = checkpoint
    if not isinstance(state, dict):
        raise PipelineInputError(f"Deep Learning 权重格式无法识别：{weight_path}")

    cleaned = {}
    for key, value in state.items():
        text_key = str(key)
        for prefix in ("module.", "model."):
            if text_key.startswith(prefix):
                text_key = text_key[len(prefix) :]
        cleaned[text_key] = value
    load_result = model.load_state_dict(cleaned, strict=False)
    missing = list(getattr(load_result, "missing_keys", []))
    unexpected = list(getattr(load_result, "unexpected_keys", []))
    return {
        "weightsLoaded": True,
        "weightsPath": str(weight_path),
        "modelAssetStatus": "local_weights_loaded",
        "missingWeightKeys": missing[:20],
        "unexpectedWeightKeys": unexpected[:20],
        "note": "已加载本地权重并执行真实模型推理。",
    }
