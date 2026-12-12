from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple

import pandas as pd

from medradiomics.models.deep_learning.torch_backbones import canonicalize_weight_config


MEDICALNET_DRIVE_ID = "13tnSvXY7oDIEloNFiGTsjUIYfS3g3BfG"


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def package_version(name: str) -> str:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:  # noqa: BLE001
        return "unknown"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def find_medicalnet_weight(asset_dir: Path, depth: int) -> Optional[Path]:
    names = [
        f"resnet_{depth}_23dataset.pth",
        f"resnet_{depth}.pth",
        f"resnet_{depth}_23dataset.pth.tar",
        f"resnet_{depth}.pth.tar",
    ]
    for name in names:
        matches = sorted(asset_dir.rglob(name)) if asset_dir.exists() else []
        if matches:
            return matches[0]
    return None


def safe_extract_archive(archive: Path, destination: Path) -> None:
    destination_root = destination.resolve()
    with zipfile.ZipFile(str(archive), "r") as handle:
        for member in handle.infolist():
            target = (destination / member.filename).resolve()
            if target != destination_root and destination_root not in target.parents:
                raise RuntimeError(f"MedicalNet 压缩包包含不安全路径：{member.filename}")
        handle.extractall(str(destination))


def resolve_medicalnet_weight(config: Dict[str, object], depth: int, output_dir: Path) -> Tuple[Path, Dict[str, object]]:
    root = Path(__file__).resolve().parents[2]
    config = canonicalize_weight_config(config)
    explicit = str(config.get("weightPath", "") or "").strip()
    if explicit:
        path = Path(explicit)
        if not path.exists():
            raise RuntimeError(f"MedicalNet 权重文件不存在：{path}")
        return path, {"source": "local_config", "downloaded": False}
    asset_dir = root / "models" / "medicalnet"
    existing = find_medicalnet_weight(asset_dir, depth)
    if existing:
        return existing, {"source": "local_cache", "downloaded": False}
    if not bool(config.get("autoDownloadMedicalNet", True)):
        raise RuntimeError(
            f"未找到 MedicalNet ResNet{depth} 权重。请把官方 resnet_{depth}_23dataset.pth 放到 {asset_dir}，"
            "或在配置中启用 autoDownloadMedicalNet。"
        )
    asset_dir.mkdir(parents=True, exist_ok=True)
    archive = asset_dir / "MedicalNet_pytorch_files2.zip"
    try:
        import gdown

        if not archive.exists():
            gdown.download(id=MEDICALNET_DRIVE_ID, output=str(archive), quiet=False, fuzzy=True, resume=True)
        if not archive.exists() or archive.stat().st_size < 1024 * 1024:
            raise RuntimeError("MedicalNet 权重压缩包下载不完整。")
        marker = asset_dir / ".extracted"
        if not marker.exists():
            safe_extract_archive(archive, asset_dir)
            marker.write_text(datetime.now().isoformat(timespec="seconds"), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "MedicalNet 官方资产下载/解压失败。该资产约数 GB，请确认磁盘和网络空间，"
            f"也可手动从官方仓库链接下载后放入 {asset_dir}。原始错误：{exc}"
        ) from exc
    resolved = find_medicalnet_weight(asset_dir, depth)
    if not resolved:
        raise RuntimeError(f"MedicalNet 压缩包已解压，但未找到 ResNet{depth} 权重。")
    return resolved, {"source": "official_medicalnet_google_drive", "downloaded": True, "archive": str(archive)}


def build_medicalnet_model(config: Dict[str, object], input_channels: int, device):
    import torch
    from monai.networks.nets import resnet18, resnet50

    model_id = str(config.get("modelId", "resnet3d18") or "resnet3d18")
    depth = 50 if "50" in model_id else 18
    factory = resnet50 if depth == 50 else resnet18
    shortcut = "B" if depth == 50 else "A"
    model = factory(
        pretrained=False,
        spatial_dims=3,
        n_input_channels=1,
        feed_forward=False,
        shortcut_type=shortcut,
    )
    weight_path, asset_meta = resolve_medicalnet_weight(config, depth, Path(str(config.get("outputDir", "") or ".")))
    checkpoint = torch.load(str(weight_path), map_location="cpu")
    state = checkpoint.get("state_dict", checkpoint.get("model_state_dict", checkpoint)) if isinstance(checkpoint, dict) else checkpoint
    if not isinstance(state, dict):
        raise RuntimeError(f"MedicalNet 权重格式无法识别：{weight_path}")
    cleaned = {}
    fine_tuned_checkpoint = bool(isinstance(checkpoint, dict) and str(checkpoint.get("schema", "")).startswith("huangsir.radiomics.medical3d"))
    state_conv = None
    for candidate in ("conv1.weight", "module.conv1.weight", "model.conv1.weight"):
        if candidate in state:
            state_conv = state[candidate]
            break
    if fine_tuned_checkpoint and state_conv is not None and int(state_conv.shape[1]) == int(input_channels) and input_channels != 1:
        old = model.conv1
        model.conv1 = torch.nn.Conv3d(
            input_channels,
            old.out_channels,
            kernel_size=old.kernel_size,
            stride=old.stride,
            padding=old.padding,
            bias=False,
        )
    model_state = model.state_dict()
    loaded_numel = 0
    total_numel = sum(value.numel() for value in model_state.values())
    unexpected = []
    for key, value in state.items():
        clean = str(key)
        for prefix in ("module.", "model."):
            if clean.startswith(prefix):
                clean = clean[len(prefix):]
        if clean in model_state and tuple(model_state[clean].shape) == tuple(value.shape):
            cleaned[clean] = value
            loaded_numel += int(value.numel())
        else:
            unexpected.append(clean)
    result = model.load_state_dict(cleaned, strict=False)
    loaded_ratio = float(loaded_numel / max(1, total_numel))
    if loaded_ratio < 0.55:
        raise RuntimeError(
            f"MedicalNet 权重与当前 3D ResNet 结构匹配率仅 {loaded_ratio:.1%}，已拒绝把不兼容权重用于正式结果。"
        )
    if input_channels != 1 and int(model.conv1.in_channels) == 1:
        old = model.conv1
        replacement = torch.nn.Conv3d(
            input_channels,
            old.out_channels,
            kernel_size=old.kernel_size,
            stride=old.stride,
            padding=old.padding,
            bias=False,
        )
        with torch.no_grad():
            replacement.weight.copy_(old.weight.repeat(1, input_channels, 1, 1, 1) / float(input_channels))
        model.conv1 = replacement
    model.eval().to(device)
    dimension = 2048 if depth == 50 else 512
    asset = {
        "architecture": f"MedicalNet-ResNet{depth}",
        "sourceRepository": "Tencent/MedicalNet",
        "weightPath": str(weight_path),
        "weightSha256": sha256_file(weight_path),
        "weightsLoaded": True,
        "loadedParameterRatio": loaded_ratio,
        "missingKeys": list(result.missing_keys)[:30],
        "unexpectedKeys": unexpected[:30],
        "inputChannels": int(input_channels),
        "channelAdaptation": "repeat_and_variance_preserve" if input_channels != 1 else "none",
        "fineTunedCheckpoint": fine_tuned_checkpoint,
        **asset_meta,
    }
    return model, dimension, asset


def run_medical3d_request(payload: Dict[str, object]) -> Dict[str, object]:
    import numpy as np
    import SimpleITK as sitk
    import torch
    import torch.nn.functional as F

    from medradiomics.pipeline.step_deep_learning.extract_deep_features import (
        infer_channel_info,
        prepare_3d_tensor,
        read_table,
        safe_float,
    )

    output_dir = Path(str(payload.get("outputDir", "") or ""))
    output_dir.mkdir(parents=True, exist_ok=True)
    queue_path = Path(str(payload.get("queuePath", "") or ""))
    config = payload.get("config", {}) if isinstance(payload.get("config", {}), dict) else {}
    config = dict(config)
    config["outputDir"] = str(output_dir)
    queue = read_table(queue_path)
    if queue.empty or "ID" not in queue.columns:
        raise ValueError("3D MedicalNet request queue is empty or lacks ID.")
    limit = int(payload.get("limit", 0) or 0)
    if limit > 0:
        queue = queue.head(limit).copy()
    channel_info = infer_channel_info(queue)
    input_channels = int(channel_info.get("maxInputChannels", 1) or 1)
    if int(channel_info.get("minInputChannels", input_channels) or input_channels) != input_channels:
        raise RuntimeError("队列中的 MRI 通道数不一致；3D MedicalNet 正式运行要求每位患者通道数一致。")
    device_request = str(config.get("device", "auto") or "auto").lower()
    if device_request == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("3D MedicalNet 配置要求 CUDA，但当前电脑没有可用 GPU。")
    device = torch.device("cuda" if torch.cuda.is_available() and device_request != "cpu" else "cpu")
    model, dimension, asset = build_medicalnet_model(config, input_channels, device)
    rows = []
    sample_meta = []
    with torch.inference_mode():
        for _, row in queue.iterrows():
            tensor, meta = prepare_3d_tensor(row, config, np, sitk, torch, F, device)
            output = model(tensor)
            if isinstance(output, (tuple, list)):
                output = output[0]
            vector = output.detach().cpu().reshape(-1).numpy()
            feature_row = {"ID": str(row["ID"])}
            model_id = str(config.get("modelId", "resnet3d18") or "resnet3d18")
            for index, value in enumerate(vector):
                feature_row[f"dl_{model_id}_{input_channels}ch_medicalnet_{index:04d}"] = safe_float(value)
            rows.append(feature_row)
            if len(sample_meta) < 12:
                sample_meta.append({"ID": str(row["ID"]), **meta})
    feature_table = pd.DataFrame(rows)
    feature_path = output_dir / "medical3d_features.csv"
    feature_table.to_csv(feature_path, index=False, encoding="utf-8-sig")
    asset.update(
        {
            "modelFingerprint": hashlib.sha256((asset["weightSha256"] + str(input_channels)).encode("utf-8")).hexdigest(),
            "torchVersion": package_version("torch"),
            "monaiVersion": package_version("monai"),
            "device": str(device),
        }
    )
    asset_path = output_dir / "medical3d_model_asset.json"
    write_json(asset_path, asset)
    summary = {
        "schema": "huangsir.radiomics.medical3d_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "mode": "medicalnet_pretrained_inference",
        "samples": int(len(feature_table)),
        "features": int(max(0, len(feature_table.columns) - 1)),
        "featureDim": int(dimension),
        "minInputChannels": int(channel_info.get("minInputChannels", input_channels)),
        "maxInputChannels": int(channel_info.get("maxInputChannels", input_channels)),
        "sequenceNames": channel_info.get("sequenceNames", []),
        "samplePreview": sample_meta,
        "featurePath": str(feature_path),
        "assetPath": str(asset_path),
        "asset": asset,
    }
    write_json(output_dir / "medical3d_summary.json", summary)
    return summary


def run_medical3d_training_request(payload: Dict[str, object]) -> Dict[str, object]:
    import copy
    import math
    import random

    import numpy as np
    import SimpleITK as sitk
    import torch
    import torch.nn.functional as F

    from medradiomics.pipeline.step_deep_learning.extract_deep_features import (
        infer_channel_info,
        load_queue_manifest,
        matched_queue,
        prepare_3d_tensor,
    )
    from medradiomics.models.training_presets import public_training_config, resolve_training_preset_config
    from medradiomics.pipeline.step_deep_learning.train_deep_model import (
        apply_training_augmentation,
        build_training_dataset,
        c_index,
        cox_partial_likelihood_loss,
    )

    manifest_path = Path(str(payload.get("manifestPath", "") or ""))
    output_dir = Path(str(payload.get("outputDir", "") or ""))
    output_dir.mkdir(parents=True, exist_ok=True)
    model_config = payload.get("modelConfig", {}) if isinstance(payload.get("modelConfig", {}), dict) else {}
    incoming_train = payload.get("trainConfig", {}) if isinstance(payload.get("trainConfig", {}), dict) else {}
    manifest = load_queue_manifest(manifest_path)
    train_config = resolve_training_preset_config(manifest, model_config, incoming_train)
    queue = matched_queue(manifest)
    limit = int(payload.get("limit", 0) or train_config.get("trainLimit", 0) or 0)
    if limit > 0:
        queue = queue.head(limit).copy()
    train_table, dataset_meta = build_training_dataset(manifest, queue, train_config)
    channel_info = infer_channel_info(train_table)
    input_channels = int(channel_info.get("maxInputChannels", 1) or 1)
    if int(channel_info.get("minInputChannels", input_channels) or input_channels) != input_channels:
        raise RuntimeError("3D 训练队列的通道数不一致。")
    device_request = str(model_config.get("device", "auto") or "auto").lower()
    if device_request == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("3D 医学模型训练要求 CUDA，但当前没有可用 GPU。")
    device = torch.device("cuda" if torch.cuda.is_available() and device_request != "cpu" else "cpu")
    seed = int(train_config.get("seed", 202607) or 202607)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    base_config = dict(model_config)
    base_config["outputDir"] = str(output_dir)
    base_config["weightPath"] = ""
    backbone, feature_dim, initialization = build_medicalnet_model(base_config, input_channels, device)
    head = torch.nn.Linear(int(feature_dim), int(dataset_meta["numOutputs"])).to(device)
    freeze_backbone = bool(train_config.get("freezeBackbone", False))
    if freeze_backbone:
        for parameter in backbone.parameters():
            parameter.requires_grad = False
        backbone.eval()
    else:
        backbone.train()
    head.train()
    parameters = [parameter for parameter in list(backbone.parameters()) + list(head.parameters()) if parameter.requires_grad]
    base_learning_rate = float(train_config.get("learningRate", 2e-5) or 2e-5)
    optimizer_name = str(train_config.get("optimizer", "AdamW") or "AdamW").strip().lower()
    if optimizer_name == "sgd":
        optimizer = torch.optim.SGD(
            parameters,
            lr=base_learning_rate,
            weight_decay=float(train_config.get("weightDecay", 1e-4) or 1e-4),
            momentum=float(train_config.get("optimizerMomentum", 0.9) or 0.9),
            nesterov=True,
        )
    else:
        optimizer = torch.optim.AdamW(
            parameters,
            lr=base_learning_rate,
            weight_decay=float(train_config.get("weightDecay", 1e-4) or 1e-4),
            betas=tuple(float(value) for value in train_config.get("optimizerBetas", [0.9, 0.999])),
            eps=float(train_config.get("optimizerEps", 1e-8) or 1e-8),
        )
    epochs = max(1, int(train_config.get("epochs", 20) or 20))
    scheduler_name = str(train_config.get("scheduler", "cosine") or "cosine").strip().lower()
    minimum_learning_rate = float(train_config.get("minLearningRate", 1e-7) or 1e-7)
    if scheduler_name == "plateau":
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer,
            mode="min",
            factor=0.5,
            patience=max(1, int(train_config.get("schedulerPatience", 3) or 3)),
            min_lr=minimum_learning_rate,
        )
    elif scheduler_name == "onecycle":
        warmup_epochs = max(0, int(train_config.get("warmupEpochs", 0) or 0))
        pct_start = max(0.05, min(0.5, float(max(1, warmup_epochs)) / float(max(2, epochs))))
        scheduler = torch.optim.lr_scheduler.OneCycleLR(
            optimizer,
            max_lr=base_learning_rate,
            total_steps=max(1, epochs),
            pct_start=pct_start,
        )
    elif scheduler_name == "none":
        scheduler = None
    else:
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            optimizer,
            T_max=max(1, epochs - max(0, int(train_config.get("warmupEpochs", 0) or 0))),
            eta_min=minimum_learning_rate,
        )
    precision_mode = str(train_config.get("mixedPrecision", "auto") or "auto").strip().lower()
    use_mixed_precision = bool(getattr(device, "type", "") == "cuda" and precision_mode in {"auto", "fp16"})
    if precision_mode == "fp16" and not use_mixed_precision:
        raise RuntimeError("3D 专家参数要求 fp16 混合精度，但当前训练设备不是 CUDA。")
    gradient_scaler = torch.cuda.amp.GradScaler(enabled=use_mixed_precision)
    requested_batch_size = max(1, int(train_config.get("batchSize", 1) or 1))
    accumulation_steps = max(1, int(train_config.get("accumulationSteps", 1) or 1))
    clip_norm = float(train_config.get("gradientClipNorm", 1.0) or 1.0)
    indices = np.arange(len(train_table))
    if len(train_table) >= 20:
        from sklearn.model_selection import train_test_split

        stratify = train_table["__target_code"].values if dataset_meta["taskMode"] == "classification" else train_table["__event"].astype(int).values
        try:
            train_indices, validation_indices = train_test_split(indices, test_size=0.2, random_state=seed, stratify=stratify)
        except ValueError:
            train_indices, validation_indices = indices, np.array([], dtype=int)
    else:
        train_indices, validation_indices = indices, np.array([], dtype=int)

    def prepare_sample(row, training: bool):
        tensor, _ = prepare_3d_tensor(row, model_config, np, sitk, torch, F, device)
        if training:
            tensor = apply_training_augmentation(torch, tensor, train_config)
        return tensor

    def tensor_forward(tensor):
        with torch.cuda.amp.autocast(enabled=use_mixed_precision):
            features = backbone(tensor)
            if isinstance(features, (tuple, list)):
                features = features[0]
            return head(features)

    def sample_forward(row, training: bool):
        return tensor_forward(prepare_sample(row, training))

    def evaluate(index_values):
        if len(index_values) == 0:
            return float("nan"), float("nan")
        backbone.eval()
        head.eval()
        losses = []
        logits_list = []
        times = []
        events = []
        with torch.inference_mode():
            for index in index_values:
                row = train_table.iloc[int(index)]
                logits = sample_forward(row, False)
                if dataset_meta["taskMode"] == "classification":
                    target = torch.tensor([int(row["__target_code"])], dtype=torch.long, device=device)
                    loss = F.cross_entropy(logits, target)
                    logits_list.append((int(torch.argmax(logits, dim=1).item()), int(target.item())))
                else:
                    risk = logits.reshape(-1)
                    target_time = torch.tensor([float(row["__time"])], device=device)
                    target_event = torch.tensor([float(row["__event"])], device=device)
                    # Single-sample Cox loss is undefined; validation metric is computed jointly below.
                    loss = torch.zeros((), device=device)
                    logits_list.append(float(risk.item()))
                    times.append(float(target_time.item()))
                    events.append(float(target_event.item()))
                losses.append(float(loss.item()))
        if dataset_meta["taskMode"] == "classification":
            metric = float(sum(int(predicted == target) for predicted, target in logits_list) / max(1, len(logits_list)))
            mean_loss = float(sum(losses) / max(1, len(losses)))
        else:
            metric = float(c_index(times, events, logits_list))
            if logits_list and sum(events) > 0:
                validation_risks = torch.tensor(logits_list, dtype=torch.float32, device=device)
                validation_times = torch.tensor(times, dtype=torch.float32, device=device)
                validation_events = torch.tensor(events, dtype=torch.float32, device=device)
                mean_loss = float(
                    cox_partial_likelihood_loss(torch, validation_risks, validation_times, validation_events).item()
                )
            else:
                mean_loss = float("nan")
        if not freeze_backbone:
            backbone.train()
        head.train()
        return mean_loss, metric

    history = []
    best_state = None
    best_score = -math.inf
    best_epoch = 0
    stale = 0
    patience = max(1, int(train_config.get("earlyStoppingPatience", 10) or 10))
    min_epochs = max(1, int(train_config.get("minEpochs", 5) or 5))
    warmup_epochs = max(0, int(train_config.get("warmupEpochs", 0) or 0))
    for epoch in range(1, epochs + 1):
        if warmup_epochs > 0 and epoch <= warmup_epochs and scheduler_name != "onecycle":
            for group in optimizer.param_groups:
                group["lr"] = base_learning_rate * float(epoch) / float(warmup_epochs)
        order = np.asarray(train_indices).copy()
        np.random.shuffle(order)
        optimizer.zero_grad(set_to_none=True)
        running_loss = 0.0
        predictions = []
        survival_risks = []
        survival_times = []
        survival_events = []
        pending_tensors = []
        pending_targets = []
        accumulation_count = 0
        for step, index in enumerate(order, 1):
            row = train_table.iloc[int(index)]
            if dataset_meta["taskMode"] == "classification":
                pending_tensors.append(prepare_sample(row, True))
                pending_targets.append(int(row["__target_code"]))
                batch_ready = len(pending_tensors) >= requested_batch_size or step == len(order)
                if not batch_ready:
                    continue
                target = torch.tensor(pending_targets, dtype=torch.long, device=device)
                with torch.cuda.amp.autocast(enabled=use_mixed_precision):
                    logits = tensor_forward(torch.cat(pending_tensors, dim=0))
                    batch_loss = F.cross_entropy(logits, target)
                    loss = batch_loss / accumulation_steps
                predictions.extend(
                    (int(predicted), int(actual))
                    for predicted, actual in zip(
                        torch.argmax(logits, dim=1).detach().cpu().tolist(),
                        target.detach().cpu().tolist(),
                    )
                )
                if use_mixed_precision:
                    gradient_scaler.scale(loss).backward()
                else:
                    loss.backward()
                running_loss += float(batch_loss.detach().cpu().item()) * len(pending_targets)
                pending_tensors = []
                pending_targets = []
                accumulation_count += 1
                optimizer_boundary = accumulation_count >= accumulation_steps or step == len(order)
                if optimizer_boundary:
                    if use_mixed_precision:
                        gradient_scaler.unscale_(optimizer)
                    torch.nn.utils.clip_grad_norm_(parameters, max_norm=clip_norm)
                    if use_mixed_precision:
                        gradient_scaler.step(optimizer)
                        gradient_scaler.update()
                    else:
                        optimizer.step()
                    optimizer.zero_grad(set_to_none=True)
                    accumulation_count = 0
            else:
                logits = sample_forward(row, True)
                survival_risks.append(logits.reshape(-1))
                survival_times.append(float(row["__time"]))
                survival_events.append(float(row["__event"]))
        if dataset_meta["taskMode"] == "survival":
            risks = torch.cat(survival_risks)
            times_tensor = torch.tensor(survival_times, dtype=torch.float32, device=device)
            events_tensor = torch.tensor(survival_events, dtype=torch.float32, device=device)
            loss = cox_partial_likelihood_loss(torch, risks.float(), times_tensor, events_tensor)
            if use_mixed_precision:
                gradient_scaler.scale(loss).backward()
                gradient_scaler.unscale_(optimizer)
            else:
                loss.backward()
            torch.nn.utils.clip_grad_norm_(parameters, max_norm=clip_norm)
            if use_mixed_precision:
                gradient_scaler.step(optimizer)
                gradient_scaler.update()
            else:
                optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            running_loss = float(loss.detach().cpu().item()) * max(1, len(order))
            survival_risks = [float(value) for value in risks.detach().cpu().tolist()]
        if dataset_meta["taskMode"] == "classification":
            train_metric = float(sum(int(a == b) for a, b in predictions) / max(1, len(predictions)))
        else:
            train_metric = float(c_index(survival_times, survival_events, survival_risks)) if survival_risks else 0.5
        validation_loss, validation_metric = evaluate(validation_indices)
        if scheduler is not None and (scheduler_name == "onecycle" or epoch > warmup_epochs):
            if scheduler.__class__.__name__ == "ReduceLROnPlateau":
                scheduler.step(validation_loss if math.isfinite(validation_loss) else running_loss / max(1, len(order)))
            else:
                scheduler.step()
        score = validation_metric if math.isfinite(validation_metric) else train_metric
        history.append(
            {
                "epoch": epoch,
                "loss": running_loss / max(1, len(order)),
                "trainMetric": train_metric,
                "validationLoss": validation_loss,
                "validationMetric": validation_metric,
                "learningRate": float(optimizer.param_groups[0]["lr"]),
                "requestedBatchSize": requested_batch_size,
                "actualBatchSize": min(requested_batch_size, int(len(order))) if dataset_meta["taskMode"] == "classification" else int(len(order)),
                "accumulationSteps": accumulation_steps if dataset_meta["taskMode"] == "classification" else 1,
                "riskSetMode": "not_applicable" if dataset_meta["taskMode"] == "classification" else "full_training_cohort",
            }
        )
        if score > best_score + float(train_config.get("earlyStoppingMinDelta", 1e-4) or 1e-4):
            best_score = score
            best_epoch = epoch
            stale = 0
            best_state = {
                "model": {key: value.detach().cpu().clone() for key, value in backbone.state_dict().items()},
                "head": {key: value.detach().cpu().clone() for key, value in head.state_dict().items()},
            }
        else:
            stale += 1
        if epoch >= min_epochs and stale >= patience:
            break
    if best_state is not None:
        backbone.load_state_dict(best_state["model"])
        head.load_state_dict(best_state["head"])
    weight_path = output_dir / "medical3d_finetuned_weights.pt"
    torch.save(
        {
            "schema": "huangsir.radiomics.medical3d_checkpoint.v1",
            "createdAt": datetime.now().isoformat(timespec="seconds"),
            "model_state_dict": backbone.state_dict(),
            "head_state_dict": head.state_dict(),
            "model_config": model_config,
            "train_config": public_training_config(train_config),
            "dataset": dataset_meta,
            "featureDim": int(feature_dim),
            "initialization": initialization,
        },
        str(weight_path),
    )
    history_path = output_dir / "training_history.csv"
    pd.DataFrame(history).to_csv(history_path, index=False, encoding="utf-8-sig")
    trained_config = dict(model_config)
    trained_config["weights"] = "medicalnet_finetuned"
    trained_config["weightPath"] = str(weight_path)
    trained_config["weightFormat"] = "monai_medicalnet"
    trained_config["trainedAt"] = datetime.now().isoformat(timespec="seconds")
    trained_config["train"] = public_training_config(train_config)
    trained_config_path = output_dir / "trained_model_config.json"
    write_json(trained_config_path, trained_config)
    summary = {
        "schema": "huangsir.radiomics.medical3d_training_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "mode": "medicalnet_finetune",
        "samples": int(len(train_table)),
        "trainingSamples": int(len(train_indices)),
        "validationSamples": int(len(validation_indices)),
        "completedEpochs": int(len(history)),
        "bestEpoch": int(best_epoch),
        "bestValidationMetric": float(best_score) if len(validation_indices) else None,
        "bestTrainingSanityMetric": float(best_score) if not len(validation_indices) else None,
        "selectionMetricSource": "validation_holdout" if len(validation_indices) else "training_sanity_no_validation",
        "deviceUsed": str(device),
        "mixedPrecisionEnabled": bool(use_mixed_precision),
        "mixedPrecisionMode": precision_mode,
        "batching": {
            "taskMode": dataset_meta["taskMode"],
            "requestedBatchSize": requested_batch_size,
            "actualBatchSize": min(requested_batch_size, int(len(train_indices))) if dataset_meta["taskMode"] == "classification" else int(len(train_indices)),
            "gradientAccumulationSteps": accumulation_steps if dataset_meta["taskMode"] == "classification" else 1,
            "effectiveUpdateSamples": requested_batch_size * accumulation_steps if dataset_meta["taskMode"] == "classification" else int(len(train_indices)),
            "riskSetMode": "not_applicable" if dataset_meta["taskMode"] == "classification" else "full_training_cohort",
        },
        "weightPath": str(weight_path),
        "trainedConfigPath": str(trained_config_path),
        "historyPath": str(history_path),
        "trainingPreset": public_training_config(train_config),
        "featureDim": int(feature_dim),
        "dataset": dataset_meta,
        "initialization": initialization,
        "note": (
            "3D 训练从 MedicalNet 官方医学预训练权重初始化；留出集只用于早停，最终泛化指标由后续嵌套/外部验证给出。"
            if len(validation_indices)
            else "当前样本不足 20 例，没有切分早停验证集；训练指标只用于链路质控，不能解释为模型性能。"
        ),
    }
    write_json(output_dir / "medical3d_training_summary.json", summary)
    return summary
