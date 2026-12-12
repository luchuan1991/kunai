from __future__ import annotations

import argparse
import json
import math
import random
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

from medradiomics.pipeline.core.ai_runtime import run_ai_action
from medradiomics.pipeline.core.manifest_output_binding import validate_manifest_output_binding
from medradiomics.pipeline.core.queue_match import (
    CLASSIFICATION_TARGET_ALIASES,
    ID_COLUMN,
    PipelineInputError,
    coerce_binary_event_values,
    coerce_positive_survival_times,
    resolve_manifest_survival_columns,
)
from medradiomics.pipeline.step_deep_learning.extract_deep_features import (
    DEFAULT_MODEL_CONFIG,
    build_torch_model,
    infer_channel_info,
    import_torch_stack,
    is_3d_model,
    load_model_config,
    load_queue_manifest,
    load_torch_weights,
    matched_queue,
    output_dir_from_manifest,
    prepare_2d_tensor,
    prepare_3d_tensor,
    read_table,
    resolve_device,
    resolve_weight_path,
    write_json,
)


ProgressCallback = Callable[[int, int, str], None]

from medradiomics.models.training_presets import (
    DEFAULT_TRAIN_CONFIG,
    default_training_preset_id,
    public_training_config,
    resolve_training_preset_config,
    training_preset_by_id,
    training_presets_for_task,
)


def require_exploratory_supervised_training(
    train_config: Optional[Dict[str, object]],
) -> Dict[str, object]:
    """Fail closed when the full cohort would be used for supervised training.

    The current trainer fits one supervised head/backbone on the complete
    matched queue.  Features produced by those weights cannot subsequently be
    treated as held-out or cross-validated evidence from that same queue.  A
    caller may still run the legacy trainer for debugging or teaching, but it
    must opt in explicitly and the resulting artifacts remain exploratory.
    Frozen *inference* with independently pretrained weights does not call this
    trainer and is therefore unaffected.
    """

    incoming = dict(train_config or {})
    research_use = str(incoming.get("researchUse", "") or "").strip().lower()
    explicitly_exploratory = bool(incoming.get("exploratoryOnly", False)) or research_use == "exploratory"
    if not explicitly_exploratory:
        raise PipelineInputError(
            "Deep Learning 当前监督训练会在完整队列拟合权重，随后再做 holdout/CV 会产生数据泄漏。"
            "正式研究运行已拒绝该路径；请关闭队列内训练并使用独立预训练/外部训练权重做冻结推理。"
            "仅旧测试或调试可显式设置 researchUse=exploratory（或 exploratoryOnly=true），"
            "其输出不得作为有效验证证据。"
        )
    return {
        "researchUse": "exploratory",
        "exploratoryOnly": True,
        "formalValidationEligible": False,
        "validationStatus": "exploratory_only_full_cohort_supervised_training",
    }


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def merged_training_table(manifest: Dict[str, object], queue: pd.DataFrame) -> pd.DataFrame:
    outputs = manifest.get("outputs", {})
    clinical_path = Path(str(outputs.get("matchedClinical", ""))) if isinstance(outputs, dict) else Path("")
    if not clinical_path.exists():
        raise PipelineInputError(f"Deep Learning 训练缺少 matched_clinical.csv：{clinical_path}")
    clinical = read_table(clinical_path)
    if ID_COLUMN not in clinical.columns:
        raise PipelineInputError("Deep Learning 训练的临床表缺少 ID 列。")
    clinical = clinical.copy()
    clinical[ID_COLUMN] = clinical[ID_COLUMN].map(normalize_id)
    queue = queue.copy()
    queue[ID_COLUMN] = queue[ID_COLUMN].map(normalize_id)
    return queue.merge(clinical, on=ID_COLUMN, how="left", suffixes=("", "__clinical"))


def resolve_survival_columns(manifest: Dict[str, object], table: pd.DataFrame, train_config: Dict[str, object]) -> Tuple[str, str]:
    try:
        return resolve_manifest_survival_columns(
            manifest,
            available_columns=table.columns,
            preferred_time=train_config.get("survivalTime", ""),
            preferred_event=train_config.get("survivalEvent", ""),
        )
    except PipelineInputError as exc:
        raise PipelineInputError("Deep Learning 生存训练：%s" % exc) from exc


def resolve_classification_target(manifest: Dict[str, object], table: pd.DataFrame, train_config: Dict[str, object]) -> str:
    configured = str(train_config.get("targetColumn", "") or "").strip()
    schema = manifest.get("clinicalSchema", {})
    schema_target = str(schema.get("classificationTarget", "") or "") if isinstance(schema, dict) else ""
    candidates = [configured, schema_target] + CLASSIFICATION_TARGET_ALIASES
    lower_map = {str(column).strip().lower(): str(column).strip() for column in table.columns}
    for candidate in candidates:
        if not candidate:
            continue
        column = lower_map.get(str(candidate).lower())
        if not column:
            continue
        values = table[column].dropna().astype(str).str.strip()
        if values.nunique() >= 2:
            return column
    raise PipelineInputError("Deep Learning 分类训练没有找到至少两个类别的标签列。")


def infer_task_mode(manifest: Dict[str, object], train_config: Dict[str, object]) -> str:
    requested = str(train_config.get("taskMode", "auto") or "auto").strip().lower()
    if requested in {"classification", "survival"}:
        return requested
    task_id = str(manifest.get("taskId", "") or "").strip().lower()
    return "classification" if task_id == "classification" else "survival"


def build_training_dataset(
    manifest: Dict[str, object],
    queue: pd.DataFrame,
    train_config: Dict[str, object],
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    table = merged_training_table(manifest, queue)
    task_mode = infer_task_mode(manifest, train_config)
    min_samples = int(train_config.get("minSamples", 2) or 2)

    if task_mode == "classification":
        target_col = resolve_classification_target(manifest, table, train_config)
        labels = table[target_col].astype(str).str.strip()
        valid = labels.notna() & (labels != "")
        table = table.loc[valid].copy()
        labels = labels.loc[valid]
        codes, classes = pd.factorize(labels)
        if len(classes) < 2:
            raise PipelineInputError(f"Deep Learning 分类训练标签只有一个类别：{target_col}")
        table["__target_code"] = codes.astype(int)
        meta = {
            "taskMode": "classification",
            "targetColumn": target_col,
            "classes": [str(item) for item in classes],
            "numOutputs": int(len(classes)),
            "loss": "cross_entropy",
        }
    else:
        time_col, event_col = resolve_survival_columns(manifest, table, train_config)
        table[time_col] = coerce_positive_survival_times(table[time_col], time_col)
        table[event_col] = coerce_binary_event_values(table[event_col], event_col)
        table = table.dropna(subset=[time_col, event_col]).copy()
        table["__time"] = table[time_col].astype(float)
        table["__event"] = table[event_col].astype(float)
        if int(table["__event"].sum()) < 1:
            raise PipelineInputError("Deep Learning 生存训练没有观察到事件，无法训练 Cox 风险头。")
        meta = {
            "taskMode": "survival",
            "timeColumn": time_col,
            "eventColumn": event_col,
            "numOutputs": 1,
            "loss": "cox_partial_likelihood",
        }

    if len(table) < min_samples:
        raise PipelineInputError(f"Deep Learning 训练样本少于 {min_samples} 例。")
    table = table.reset_index(drop=True)
    meta["samples"] = int(len(table))
    return table, meta


def cox_partial_likelihood_loss(torch, risks, times, events):
    order = torch.argsort(times, descending=True)
    ordered_risk = risks[order]
    ordered_event = events[order]
    log_risk_sum = torch.logcumsumexp(ordered_risk, dim=0)
    observed = torch.clamp(ordered_event.sum(), min=1.0)
    return -((ordered_risk - log_risk_sum) * ordered_event).sum() / observed


def classification_accuracy(torch, logits, targets) -> float:
    if logits.numel() == 0:
        return 0.0
    predicted = torch.argmax(logits, dim=1)
    return float((predicted == targets).float().mean().detach().cpu().item())


def configure_reproducibility(np, torch, config: Dict[str, object]) -> int:
    seed = int(config.get("seed", 0) or 0)
    if seed <= 0:
        return 0
    random.seed(seed)
    try:
        np.random.seed(seed)
    except Exception:
        pass
    torch.manual_seed(seed)
    if hasattr(torch, "cuda") and torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    if bool(config.get("deterministic", False)) and hasattr(torch, "backends") and hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
    return seed


def optimizer_betas(config: Dict[str, object]) -> Tuple[float, float]:
    raw = config.get("optimizerBetas", [0.9, 0.999])
    if not isinstance(raw, (list, tuple)) or len(raw) < 2:
        return 0.9, 0.999
    try:
        return float(raw[0]), float(raw[1])
    except (TypeError, ValueError):
        return 0.9, 0.999


def maybe_build_scheduler(torch, optimizer, config: Dict[str, object], epochs: int):
    scheduler_name = str(config.get("scheduler", "") or "").strip().lower()
    eta_min = float(config.get("minLearningRate", 1e-6) or 1e-6)
    if scheduler_name in {"cosine", "cosine_annealing", "cosineannealing"}:
        warmup_epochs = max(0, int(config.get("warmupEpochs", 0) or 0))
        return torch.optim.lr_scheduler.CosineAnnealingLR(
            optimizer,
            T_max=max(1, epochs - warmup_epochs),
            eta_min=eta_min,
        )
    if scheduler_name == "plateau":
        return torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer,
            mode="min",
            factor=0.5,
            patience=max(1, int(config.get("schedulerPatience", 3) or 3)),
            min_lr=eta_min,
        )
    if scheduler_name == "onecycle":
        warmup_epochs = max(0, int(config.get("warmupEpochs", 0) or 0))
        pct_start = max(0.05, min(0.5, float(max(1, warmup_epochs)) / float(max(2, epochs))))
        return torch.optim.lr_scheduler.OneCycleLR(
            optimizer,
            max_lr=float(config.get("learningRate", 1e-4) or 1e-4),
            total_steps=max(1, epochs),
            pct_start=pct_start,
        )
    return None


def current_learning_rate(optimizer) -> float:
    try:
        return float(optimizer.param_groups[0].get("lr", 0.0))
    except (AttributeError, IndexError, TypeError, ValueError):
        return 0.0


def set_learning_rate(optimizer, learning_rate: float) -> None:
    for group in getattr(optimizer, "param_groups", []):
        group["lr"] = float(learning_rate)


def clip_gradients(torch, parameters: List[object], config: Dict[str, object]) -> float:
    clip_norm = float(config.get("gradientClipNorm", 0.0) or 0.0)
    if clip_norm <= 0:
        return 0.0
    torch.nn.utils.clip_grad_norm_(parameters, max_norm=clip_norm)
    return clip_norm


def apply_training_augmentation(torch, tensor, config: Dict[str, object]):
    profile = str(config.get("augmentationProfile", "") or "").strip().lower()
    if not profile or profile in {"none", "off", "disabled"}:
        return tensor
    if "light" not in profile and "regularized" not in profile:
        return tensor
    if torch.rand((), device=tensor.device).item() < 0.5:
        tensor = torch.flip(tensor, dims=[-1])
    if torch.rand((), device=tensor.device).item() < 0.5:
        tensor = torch.flip(tensor, dims=[-2])
    if "regularized" in profile or "mri" in profile:
        scale = 1.0 + (torch.rand((), device=tensor.device) - 0.5) * 0.16
        shift = (torch.rand((), device=tensor.device) - 0.5) * 0.08
        tensor = tensor * scale + shift
    if "noise" in profile:
        tensor = tensor + torch.randn_like(tensor) * 0.01
    return tensor


def c_index(times: List[float], events: List[float], risks: List[float]) -> float:
    permissible = 0.0
    concordant = 0.0
    for i in range(len(times)):
        for j in range(i + 1, len(times)):
            if times[i] == times[j]:
                continue
            if times[i] < times[j] and events[i] > 0:
                permissible += 1.0
                concordant += 1.0 if risks[i] > risks[j] else 0.5 if risks[i] == risks[j] else 0.0
            elif times[j] < times[i] and events[j] > 0:
                permissible += 1.0
                concordant += 1.0 if risks[j] > risks[i] else 0.5 if risks[i] == risks[j] else 0.0
    return float(concordant / permissible) if permissible else 0.5


def train_ready_config(
    base_config: Dict[str, object],
    output_dir: Path,
    weight_path: Path,
    train_summary_path: Path,
    train_config: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    config = dict(base_config)
    config["engine"] = "torch"
    config["weights"] = "local"
    config["weightPath"] = str(weight_path)
    config["trainedAt"] = datetime.now().isoformat(timespec="seconds")
    config["trainingSummaryPath"] = str(train_summary_path)
    if train_config:
        config["train"] = public_training_config(train_config)
    config["researchUse"] = "exploratory"
    config["formalValidationEligible"] = False
    config["notes"] = (
        "该配置连接的是完整队列监督训练产生的探索性权重；后续 deep_features.csv 可用于调试，"
        "但同队列 holdout/CV 不构成有效验证。正式研究应使用独立预训练或外部训练权重。"
    )
    write_json(output_dir / "deep_training" / "trained_model_config.json", config)
    return config


def train_deep_model_from_manifest(
    manifest_path: object,
    config_path: Optional[object] = None,
    output_dir: Optional[object] = None,
    train_config: Optional[Dict[str, object]] = None,
    progress_callback: Optional[ProgressCallback] = None,
    limit: Optional[int] = None,
) -> Dict[str, object]:
    research_safety = require_exploratory_supervised_training(train_config)
    manifest_file = Path(str(manifest_path))
    manifest = load_queue_manifest(manifest_file)
    base_output_dir = Path(str(output_dir)) if output_dir else output_dir_from_manifest(manifest)
    validate_manifest_output_binding(
        manifest_file,
        manifest,
        base_output_dir,
        operation="Deep Learning 训练",
    )
    train_dir = base_output_dir / "deep_training"
    train_dir.mkdir(parents=True, exist_ok=True)

    model_config = load_model_config(manifest, config_path)
    config = resolve_training_preset_config(manifest, model_config, train_config)
    config.update(research_safety)
    config["referenceLevel"] = "exploratory_full_cohort_training"
    if is_3d_model(model_config) and str(model_config.get("pretrained", "") or "").lower() in {"medicalnet", "med3d"}:
        if progress_callback:
            progress_callback(0, 1, "准备 MedicalNet 医学预训练微调")
        sidecar_summary = run_ai_action(
            "medical3d_train",
            {
                "manifestPath": str(Path(str(manifest_path))),
                "outputDir": str(train_dir),
                "modelConfig": model_config,
                "trainConfig": {"presetId": str(config.get("presetId", ""))},
                "limit": int(limit or config.get("trainLimit", 0) or 0),
            },
            base_output_dir,
            timeout_seconds=72 * 60 * 60,
            request_name="medical3d_train",
        )
        normalized_summary = {
            **sidecar_summary,
            "schema": "huangsir.radiomics.deep_training_summary.v2",
            "modelId": str(model_config.get("modelId", "")),
            "modelLabel": str(model_config.get("modelLabel", "")),
            "trainingPreset": public_training_config(config),
            "mode": "medicalnet_finetune",
            **research_safety,
            "leakageGuard": {
                "trainingCohort": "full_matched_queue",
                "sameCohortValidationAllowed": False,
            },
        }
        write_json(train_dir / "deep_training_summary.json", normalized_summary)
        if progress_callback:
            progress_callback(1, 1, "MedicalNet 微调完成")
        return normalized_summary
    queue = matched_queue(manifest)
    template_limit = int(config.get("trainLimit", 0) or 0)
    effective_limit = int(limit or template_limit or 0)
    if effective_limit:
        queue = queue.head(effective_limit).copy()
    config["effectiveTrainLimit"] = effective_limit

    np, sitk, torch, nn, F = import_torch_stack()
    configure_reproducibility(np, torch, config)
    device = resolve_device(torch, model_config)
    train_table, dataset_meta = build_training_dataset(manifest, queue, config)
    channel_info = infer_channel_info(train_table)
    max_channels = int(channel_info["maxInputChannels"] or 1)
    backbone, feature_dim, model_meta = build_torch_model(model_config, torch, nn, input_channels=max_channels)
    initialization_meta = load_torch_weights(
        backbone,
        resolve_weight_path(model_config),
        torch,
        device,
        model_meta=model_meta,
    )
    head = nn.Linear(int(feature_dim), int(dataset_meta["numOutputs"]))
    backbone.to(device)
    head.to(device)

    if bool(config.get("freezeBackbone", False)):
        if not bool(initialization_meta.get("weightsLoaded")):
            raise PipelineInputError(
                "当前训练模板会冻结 Backbone，但没有加载预训练或本地权重。"
                "请联网准备 ImageNet 权重，或在 weightPath 指定已有权重。"
            )
        for parameter in backbone.parameters():
            parameter.requires_grad = False
        backbone.eval()
    else:
        backbone.train()
    head.train()

    trainable_params = [parameter for parameter in list(backbone.parameters()) + list(head.parameters()) if parameter.requires_grad]
    if not trainable_params:
        raise PipelineInputError("Deep Learning 训练没有可更新的参数。")
    betas = optimizer_betas(config)
    base_learning_rate = float(config.get("learningRate", 1e-4) or 1e-4)
    optimizer_name = str(config.get("optimizer", "AdamW") or "AdamW").strip().lower()
    if optimizer_name == "sgd":
        optimizer = torch.optim.SGD(
            trainable_params,
            lr=base_learning_rate,
            weight_decay=float(config.get("weightDecay", 1e-5) or 1e-5),
            momentum=float(config.get("optimizerMomentum", 0.9) or 0.9),
            nesterov=True,
        )
    else:
        optimizer = torch.optim.AdamW(
            trainable_params,
            lr=base_learning_rate,
            weight_decay=float(config.get("weightDecay", 1e-5) or 1e-5),
            betas=betas,
            eps=float(config.get("optimizerEps", 1e-8) or 1e-8),
        )

    three_dimensional = is_3d_model(model_config)
    epochs = max(1, int(config.get("epochs", 3) or 3))
    requested_batch_size = max(1, int(config.get("batchSize", 1) or 1))
    accumulation_steps = max(1, int(config.get("accumulationSteps", 1) or 1))
    classification_task = dataset_meta["taskMode"] == "classification"
    scheduler = maybe_build_scheduler(torch, optimizer, config, epochs)
    precision_mode = str(config.get("mixedPrecision", "auto") or "auto").strip().lower()
    use_mixed_precision = bool(getattr(device, "type", "") == "cuda" and precision_mode in {"auto", "fp16"})
    if precision_mode == "fp16" and not use_mixed_precision:
        raise PipelineInputError("专家参数要求 fp16 混合精度，但当前训练设备不是 CUDA。")
    gradient_scaler = torch.cuda.amp.GradScaler(enabled=use_mixed_precision)
    warmup_epochs = max(0, int(config.get("warmupEpochs", 0) or 0))
    min_epochs = max(1, int(config.get("minEpochs", 1) or 1))
    patience = max(0, int(config.get("earlyStoppingPatience", 0) or 0))
    min_delta = float(config.get("earlyStoppingMinDelta", 0.0) or 0.0)
    best_loss = math.inf
    stale_epochs = 0
    stopped_early = False
    history_rows = []
    sample_preview = []
    preview_ids = set()
    total_steps = epochs * int(len(train_table))

    for epoch in range(1, epochs + 1):
        if warmup_epochs > 0 and epoch <= warmup_epochs and str(config.get("scheduler", "")).lower() != "onecycle":
            set_learning_rate(optimizer, base_learning_rate * float(epoch) / float(warmup_epochs))
        optimizer.zero_grad()
        accumulation_count = 0
        logits = []
        targets = []
        times = []
        events = []
        risks_for_metric = []
        epoch_loss = 0.0
        pending_tensors = []
        pending_targets = []

        for sample_index, (_, row) in enumerate(train_table.iterrows(), start=1):
            if progress_callback:
                progress_callback((epoch - 1) * len(train_table) + sample_index - 1, total_steps, f"epoch {epoch}/{epochs}")
            if three_dimensional:
                tensor, sample_meta = prepare_3d_tensor(
                    row,
                    model_config,
                    np,
                    sitk,
                    torch,
                    F,
                    device,
                    target_channels=max_channels,
                )
            else:
                tensor, sample_meta = prepare_2d_tensor(row, model_config, np, sitk, torch, F, device)
            patient_id = str(row[ID_COLUMN])
            if len(sample_preview) < 8 and patient_id not in preview_ids:
                sample_preview.append({"ID": patient_id, **sample_meta})
                preview_ids.add(patient_id)
            tensor = apply_training_augmentation(torch, tensor, config)

            if classification_task:
                pending_tensors.append(tensor)
                pending_targets.append(int(row["__target_code"]))
                batch_ready = len(pending_tensors) >= requested_batch_size or sample_index == int(len(train_table))
                if not batch_ready:
                    if progress_callback:
                        progress_callback((epoch - 1) * len(train_table) + sample_index, total_steps, f"epoch {epoch}/{epochs}")
                    continue
                batch_tensor = torch.cat(pending_tensors, dim=0)
                target = torch.tensor(pending_targets, dtype=torch.long, device=device)
                with torch.cuda.amp.autocast(enabled=use_mixed_precision):
                    embedding = backbone(batch_tensor)
                    if isinstance(embedding, (list, tuple)):
                        embedding = embedding[0]
                    output = head(embedding.reshape(embedding.shape[0], -1))
                    loss = torch.nn.functional.cross_entropy(output, target)
                scaled_loss = loss / float(accumulation_steps)
                if use_mixed_precision:
                    gradient_scaler.scale(scaled_loss).backward()
                else:
                    scaled_loss.backward()
                accumulation_count += 1
                if accumulation_count >= accumulation_steps or sample_index == int(len(train_table)):
                    if use_mixed_precision:
                        gradient_scaler.unscale_(optimizer)
                    clip_gradients(torch, trainable_params, config)
                    if use_mixed_precision:
                        gradient_scaler.step(optimizer)
                        gradient_scaler.update()
                    else:
                        optimizer.step()
                    optimizer.zero_grad()
                    accumulation_count = 0
                logits.append(output.detach())
                targets.append(target.detach())
                epoch_loss += float(loss.detach().cpu().item()) * len(pending_targets)
                pending_tensors = []
                pending_targets = []
            else:
                with torch.cuda.amp.autocast(enabled=use_mixed_precision):
                    embedding = backbone(tensor)
                    if isinstance(embedding, (list, tuple)):
                        embedding = embedding[0]
                    output = head(embedding.reshape(embedding.shape[0], -1))
                risk = output.reshape(-1)[0]
                logits.append(risk.reshape(1))
                times.append(float(row["__time"]))
                events.append(float(row["__event"]))

            if progress_callback:
                progress_callback((epoch - 1) * len(train_table) + sample_index, total_steps, f"epoch {epoch}/{epochs}")

        if dataset_meta["taskMode"] == "survival":
            risk_tensor = torch.cat(logits).to(device).float()
            time_tensor = torch.tensor(times, dtype=torch.float32, device=device)
            event_tensor = torch.tensor(events, dtype=torch.float32, device=device)
            loss = cox_partial_likelihood_loss(torch, risk_tensor, time_tensor, event_tensor)
            if use_mixed_precision:
                gradient_scaler.scale(loss).backward()
                gradient_scaler.unscale_(optimizer)
            else:
                loss.backward()
            clip_gradients(torch, trainable_params, config)
            if use_mixed_precision:
                gradient_scaler.step(optimizer)
                gradient_scaler.update()
            else:
                optimizer.step()
            optimizer.zero_grad()
            risks_for_metric = [float(item) for item in risk_tensor.detach().cpu().tolist()]
            metric = c_index(times, events, risks_for_metric)
            history_rows.append({
                "epoch": epoch,
                "loss": float(loss.detach().cpu().item()),
                "metric": metric,
                "metricName": "c_index",
                "learningRate": current_learning_rate(optimizer),
                "requestedBatchSize": requested_batch_size,
                "actualBatchSize": int(len(train_table)),
                "accumulationSteps": 1,
                "riskSetMode": "full_training_cohort",
            })
        else:
            joined_logits = torch.cat(logits, dim=0)
            joined_targets = torch.cat(targets, dim=0)
            accuracy = classification_accuracy(torch, joined_logits, joined_targets)
            mean_loss = float(epoch_loss) / max(1, int(len(train_table)))
            history_rows.append({
                "epoch": epoch,
                "loss": mean_loss,
                "metric": accuracy,
                "metricName": "accuracy",
                "learningRate": current_learning_rate(optimizer),
                "requestedBatchSize": requested_batch_size,
                "actualBatchSize": min(requested_batch_size, int(len(train_table))),
                "accumulationSteps": accumulation_steps,
                "effectiveUpdateSamples": requested_batch_size * accumulation_steps,
            })

        current_loss = float(history_rows[-1]["loss"]) if history_rows else math.inf
        scheduler_name = str(config.get("scheduler", "") or "").strip().lower()
        if scheduler is not None and (scheduler_name == "onecycle" or epoch > warmup_epochs):
            if scheduler.__class__.__name__ == "ReduceLROnPlateau":
                scheduler.step(current_loss)
            else:
                scheduler.step()
        if epoch >= min_epochs and patience > 0:
            if current_loss < best_loss - min_delta:
                best_loss = current_loss
                stale_epochs = 0
            else:
                stale_epochs += 1
                if stale_epochs >= patience:
                    history_rows[-1]["earlyStopped"] = True
                    stopped_early = True
                    break
        elif current_loss < best_loss:
            best_loss = current_loss

    history = pd.DataFrame(history_rows)
    history_path = train_dir / "training_history.csv"
    history.to_csv(history_path, index=False, encoding="utf-8-sig")

    weight_path = train_dir / "deep_model_weights.pt"
    torch.save(
        {
            "schema": "huangsir.radiomics.deep_model_checkpoint.v1",
            "createdAt": datetime.now().isoformat(timespec="seconds"),
            "model_state_dict": backbone.state_dict(),
            "head_state_dict": head.state_dict(),
            "model_config": model_config,
            "train_config": public_training_config(config),
            "dataset": dataset_meta,
            "featureDim": int(feature_dim),
            "modelMeta": model_meta,
        },
        str(weight_path),
    )

    summary_path = train_dir / "deep_training_summary.json"
    trained_config = train_ready_config(model_config, base_output_dir, weight_path, summary_path, config)
    summary = {
        "schema": "huangsir.radiomics.deep_training_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "outputDir": str(train_dir),
        "weightPath": str(weight_path),
        "trainedConfigPath": str(train_dir / "trained_model_config.json"),
        "historyPath": str(history_path),
        "samples": int(len(train_table)),
        "epochs": epochs,
        "completedEpochs": int(history_rows[-1]["epoch"]) if history_rows else 0,
        "earlyStopped": bool(stopped_early),
        "deviceUsed": str(device),
        "mixedPrecisionEnabled": bool(use_mixed_precision),
        "mixedPrecisionMode": precision_mode,
        "batching": {
            "taskMode": dataset_meta["taskMode"],
            "requestedBatchSize": requested_batch_size,
            "actualBatchSize": min(requested_batch_size, int(len(train_table))) if classification_task else int(len(train_table)),
            "gradientAccumulationSteps": accumulation_steps if classification_task else 1,
            "effectiveUpdateSamples": requested_batch_size * accumulation_steps if classification_task else int(len(train_table)),
            "riskSetMode": "not_applicable" if classification_task else "full_training_cohort",
        },
        "modelId": str(model_config.get("modelId", "")),
        "modelLabel": str(model_config.get("modelLabel", "")),
        "trainingPreset": public_training_config(config),
        "featureDim": int(feature_dim),
        "freezeBackbone": bool(config.get("freezeBackbone", False)),
        "optimizer": {
            "name": str(config.get("optimizer", "AdamW")),
            "learningRate": float(config.get("learningRate", 0.0) or 0.0),
            "minLearningRate": float(config.get("minLearningRate", 0.0) or 0.0),
            "weightDecay": float(config.get("weightDecay", 0.0) or 0.0),
            "betas": list(config.get("optimizerBetas", [0.9, 0.999]) or [0.9, 0.999]),
            "eps": float(config.get("optimizerEps", 1e-8) or 1e-8),
            "momentum": float(config.get("optimizerMomentum", 0.9) or 0.9),
            "scheduler": str(config.get("scheduler", "")),
            "schedulerPatience": int(config.get("schedulerPatience", 3) or 3),
        },
        "regularization": {
            "augmentationProfile": str(config.get("augmentationProfile", "")),
            "gradientClipNorm": float(config.get("gradientClipNorm", 0.0) or 0.0),
            "earlyStoppingPatience": int(config.get("earlyStoppingPatience", 0) or 0),
            "validationPlan": str(config.get("validationPlan", "")),
            "validationFolds": int(config.get("validationFolds", 0) or 0),
            "seed": int(config.get("seed", 0) or 0),
            "deterministic": bool(config.get("deterministic", False)),
        },
        "preprocess": manifest.get("imagePreprocess", {}),
        "channelInfo": channel_info,
        "dataset": dataset_meta,
        "modelMeta": model_meta,
        "initialization": initialization_meta,
        "samplePreview": sample_preview,
        "channelAdapters": sorted({str(item.get("channelAdapter", "")) for item in sample_preview if item.get("channelAdapter")}),
        "roiStrategies": sorted({str(item.get("roiStrategy", "")) for item in sample_preview if item.get("roiStrategy")}),
        "lastEpoch": history_rows[-1] if history_rows else {},
        "trainedConfig": trained_config,
        **research_safety,
        "leakageGuard": {
            "trainingCohort": "full_matched_queue",
            "sameCohortValidationAllowed": False,
        },
        "note": (
            "训练权重与派生推理配置均写入 deep_training；该权重来自完整队列监督训练，"
            "只允许探索性调试，不得把同队列后续 holdout/CV 报告为有效验证。"
        ),
    }
    write_json(summary_path, summary)
    return summary


def load_deep_training_summary(output_dir: object) -> Optional[Dict[str, object]]:
    path = Path(str(output_dir)) / "deep_training" / "deep_training_summary.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Train a Deep Learning backbone from the matched radiomics queue.")
    parser.add_argument("--manifest", required=True, help="Path to queue_manifest.json")
    parser.add_argument("--config", default="", help="Path to deep_learning_model_config.json")
    parser.add_argument("--output-dir", default="", help="Optional output directory")
    parser.add_argument("--preset", default="auto", help="Training template id; use auto for task/model default")
    parser.add_argument("--task-mode", default="auto", choices=["auto", "classification", "survival"], help="Legacy debug override")
    parser.add_argument("--target", default="", help="Legacy debug classification target override")
    parser.add_argument("--epochs", default=None, type=int, help="Legacy debug epoch override")
    parser.add_argument("--lr", default=None, type=float, help="Legacy debug learning-rate override")
    parser.add_argument("--limit", default=0, type=int, help="Optional sample limit for testing")
    parser.add_argument("--freeze-backbone", action="store_true", help="Legacy debug override: train only the prediction head")
    parser.add_argument(
        "--exploratory",
        action="store_true",
        help="Explicitly allow legacy full-cohort supervised training for debug/teaching only",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    train_config = {"presetId": args.preset}
    if args.exploratory:
        train_config.update({"researchUse": "exploratory", "exploratoryOnly": True})
    legacy_overrides = {}
    if args.task_mode != "auto":
        legacy_overrides["taskMode"] = args.task_mode
    if args.target:
        legacy_overrides["targetColumn"] = args.target
    if args.epochs is not None:
        legacy_overrides["epochs"] = args.epochs
    if args.lr is not None:
        legacy_overrides["learningRate"] = args.lr
    if args.freeze_backbone:
        legacy_overrides["freezeBackbone"] = True
    if legacy_overrides:
        train_config.update(legacy_overrides)
        train_config["allowTemplateOverrides"] = True
    try:
        summary = train_deep_model_from_manifest(
            manifest_path=args.manifest,
            config_path=args.config or None,
            output_dir=args.output_dir or None,
            train_config=train_config,
            limit=args.limit or None,
        )
    except PipelineInputError as exc:
        print("Deep Learning 训练失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
