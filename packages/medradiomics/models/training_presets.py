from __future__ import annotations

from typing import Dict, List, Optional

from medradiomics.pipeline.core.queue_match import PipelineInputError


DEFAULT_TRAIN_CONFIG = {
    "enabled": True,
    "epochs": 20,
    "learningRate": 1e-4,
    "minLearningRate": 1e-6,
    "weightDecay": 1e-4,
    "freezeBackbone": False,
    "taskMode": "auto",
    "targetColumn": "",
    "survivalTime": "OS_time",
    "survivalEvent": "OS_event",
    "minSamples": 2,
    "trainLimit": 0,
    "optimizer": "AdamW",
    "optimizerBetas": [0.9, 0.999],
    "optimizerEps": 1e-8,
    "optimizerMomentum": 0.9,
    "scheduler": "cosine",
    "schedulerPatience": 3,
    "warmupEpochs": 2,
    "batchSize": 8,
    "accumulationSteps": 1,
    "gradientClipNorm": 1.0,
    "earlyStoppingPatience": 8,
    "earlyStoppingMinDelta": 1e-4,
    "minEpochs": 5,
    "validationPlan": "5-fold CV",
    "validationFolds": 5,
    "augmentationProfile": "medical_light_2d",
    "intensityNormalize": "zscore_nonzero",
    "spatialSize": [224, 224],
    "volumeSize": [32, 96, 96],
    "lossFunction": "auto",
    "mixedPrecision": "auto",
    "seed": 202607,
    "deterministic": False,
    "referenceLevel": "literature_locked",
}

TRAINING_PRESETS = {
    "survival_free_foundation": {
        "id": "survival_free_foundation",
        "label": "生存 Free 基线",
        "code": "SURV-FREE",
        "tier": "Free",
        "taskMode": "survival",
        "epochs": 12,
        "learningRate": 1e-4,
        "minLearningRate": 1e-6,
        "weightDecay": 1e-4,
        "freezeBackbone": True,
        "trainLimit": 24,
        "minSamples": 2,
        "optimizer": "AdamW",
        "optimizerBetas": [0.9, 0.999],
        "optimizerEps": 1e-8,
        "scheduler": "cosine",
        "warmupEpochs": 1,
        "batchSize": 8,
        "accumulationSteps": 4,
        "gradientClipNorm": 1.0,
        "earlyStoppingPatience": 4,
        "earlyStoppingMinDelta": 1e-4,
        "minEpochs": 4,
        "validationPlan": "bootstrap sanity + train c-index",
        "validationFolds": 0,
        "augmentationProfile": "medical_light_2d",
        "intensityNormalize": "zscore_nonzero",
        "spatialSize": [224, 224],
        "volumeSize": [32, 96, 96],
        "lossFunction": "cox_partial_likelihood",
        "mixedPrecision": "auto",
        "seed": 202607,
        "deterministic": True,
        "referenceLevel": "teaching_fast",
        "survivalTime": "OS_time",
        "survivalEvent": "OS_event",
        "objective": "Cox risk head",
        "modelFamilies": ["cnn", "transformer"],
        "caption": "固定骨干，只训练 Cox 风险头；小样本教学与快速质控优先。",
    },
    "survival_vip_finetune": {
        "id": "survival_vip_finetune",
        "label": "生存 VIP 微调",
        "code": "SURV-VIP",
        "tier": "VIP",
        "taskMode": "survival",
        "epochs": 40,
        "learningRate": 3e-5,
        "minLearningRate": 1e-7,
        "weightDecay": 1e-4,
        "freezeBackbone": False,
        "trainLimit": 0,
        "minSamples": 4,
        "optimizer": "AdamW",
        "optimizerBetas": [0.9, 0.999],
        "optimizerEps": 1e-8,
        "scheduler": "cosine",
        "warmupEpochs": 3,
        "batchSize": 8,
        "accumulationSteps": 8,
        "gradientClipNorm": 1.0,
        "earlyStoppingPatience": 10,
        "earlyStoppingMinDelta": 1e-4,
        "minEpochs": 12,
        "validationPlan": "event-stratified 5-fold CV",
        "validationFolds": 5,
        "augmentationProfile": "medical_regularized_2d",
        "intensityNormalize": "zscore_nonzero",
        "spatialSize": [224, 224],
        "volumeSize": [32, 96, 96],
        "lossFunction": "cox_partial_likelihood",
        "mixedPrecision": "auto",
        "seed": 202607,
        "deterministic": False,
        "referenceLevel": "formal_finetune",
        "survivalTime": "OS_time",
        "survivalEvent": "OS_event",
        "objective": "Cox backbone fine-tune",
        "modelFamilies": ["cnn", "transformer"],
        "caption": "低学习率解冻骨干并联合训练风险头；适合正式深度特征融合。",
    },
    "survival_vip_3d_mri": {
        "id": "survival_vip_3d_mri",
        "label": "生存 3D MRI 强化",
        "code": "SURV-3D",
        "tier": "VIP",
        "taskMode": "survival",
        "epochs": 50,
        "learningRate": 2e-5,
        "minLearningRate": 1e-7,
        "weightDecay": 1e-4,
        "freezeBackbone": False,
        "trainLimit": 0,
        "minSamples": 4,
        "optimizer": "AdamW",
        "optimizerBetas": [0.9, 0.999],
        "optimizerEps": 1e-8,
        "scheduler": "cosine",
        "warmupEpochs": 4,
        "batchSize": 1,
        "accumulationSteps": 8,
        "gradientClipNorm": 1.0,
        "earlyStoppingPatience": 12,
        "earlyStoppingMinDelta": 1e-4,
        "minEpochs": 15,
        "validationPlan": "event-stratified 5-fold CV",
        "validationFolds": 5,
        "augmentationProfile": "mri_3d_light",
        "intensityNormalize": "zscore_nonzero_per_channel",
        "spatialSize": [224, 224],
        "volumeSize": [32, 96, 96],
        "lossFunction": "cox_partial_likelihood",
        "mixedPrecision": "auto",
        "seed": 202607,
        "deterministic": False,
        "referenceLevel": "3d_mri_finetune",
        "survivalTime": "OS_time",
        "survivalEvent": "OS_event",
        "objective": "3D Cox volume fine-tune",
        "modelFamilies": ["medical_3d"],
        "caption": "面向多序列 MRI 体数据，小 batch + 梯度累积训练 3D 风险表征。",
    },
    "classification_free_foundation": {
        "id": "classification_free_foundation",
        "label": "分类 Free 基线",
        "code": "CLS-FREE",
        "tier": "Free",
        "taskMode": "classification",
        "epochs": 12,
        "learningRate": 1e-4,
        "minLearningRate": 1e-6,
        "weightDecay": 1e-4,
        "freezeBackbone": True,
        "trainLimit": 24,
        "minSamples": 2,
        "optimizer": "AdamW",
        "optimizerBetas": [0.9, 0.999],
        "optimizerEps": 1e-8,
        "scheduler": "cosine",
        "warmupEpochs": 1,
        "batchSize": 8,
        "accumulationSteps": 4,
        "gradientClipNorm": 1.0,
        "earlyStoppingPatience": 4,
        "earlyStoppingMinDelta": 1e-4,
        "minEpochs": 4,
        "validationPlan": "stratified holdout sanity",
        "validationFolds": 0,
        "augmentationProfile": "medical_light_2d",
        "intensityNormalize": "zscore_nonzero",
        "spatialSize": [224, 224],
        "volumeSize": [32, 96, 96],
        "lossFunction": "cross_entropy",
        "mixedPrecision": "auto",
        "seed": 202607,
        "deterministic": True,
        "referenceLevel": "teaching_fast",
        "targetColumn": "",
        "objective": "softmax head",
        "modelFamilies": ["cnn", "transformer"],
        "caption": "固定骨干，只训练 softmax 分类头；适合教学、快速质控和小样本基线。",
    },
    "classification_vip_finetune": {
        "id": "classification_vip_finetune",
        "label": "分类 VIP 微调",
        "code": "CLS-VIP",
        "tier": "VIP",
        "taskMode": "classification",
        "epochs": 40,
        "learningRate": 5e-5,
        "minLearningRate": 1e-7,
        "weightDecay": 1e-4,
        "freezeBackbone": False,
        "trainLimit": 0,
        "minSamples": 4,
        "optimizer": "AdamW",
        "optimizerBetas": [0.9, 0.999],
        "optimizerEps": 1e-8,
        "scheduler": "cosine",
        "warmupEpochs": 3,
        "batchSize": 8,
        "accumulationSteps": 8,
        "gradientClipNorm": 1.0,
        "earlyStoppingPatience": 10,
        "earlyStoppingMinDelta": 1e-4,
        "minEpochs": 12,
        "validationPlan": "stratified 5-fold CV",
        "validationFolds": 5,
        "augmentationProfile": "medical_regularized_2d",
        "intensityNormalize": "zscore_nonzero",
        "spatialSize": [224, 224],
        "volumeSize": [32, 96, 96],
        "lossFunction": "cross_entropy",
        "mixedPrecision": "auto",
        "seed": 202607,
        "deterministic": False,
        "referenceLevel": "formal_finetune",
        "targetColumn": "",
        "objective": "backbone + classifier fine-tune",
        "modelFamilies": ["cnn", "transformer"],
        "caption": "低学习率解冻骨干与分类头联合训练；适合正式分类建模和模型比较。",
    },
    "classification_vip_3d_mri": {
        "id": "classification_vip_3d_mri",
        "label": "分类 3D MRI 强化",
        "code": "CLS-3D",
        "tier": "VIP",
        "taskMode": "classification",
        "epochs": 50,
        "learningRate": 3e-5,
        "minLearningRate": 1e-7,
        "weightDecay": 1e-4,
        "freezeBackbone": False,
        "trainLimit": 0,
        "minSamples": 4,
        "optimizer": "AdamW",
        "optimizerBetas": [0.9, 0.999],
        "optimizerEps": 1e-8,
        "scheduler": "cosine",
        "warmupEpochs": 4,
        "batchSize": 1,
        "accumulationSteps": 8,
        "gradientClipNorm": 1.0,
        "earlyStoppingPatience": 12,
        "earlyStoppingMinDelta": 1e-4,
        "minEpochs": 15,
        "validationPlan": "stratified 5-fold CV",
        "validationFolds": 5,
        "augmentationProfile": "mri_3d_light",
        "intensityNormalize": "zscore_nonzero_per_channel",
        "spatialSize": [224, 224],
        "volumeSize": [32, 96, 96],
        "lossFunction": "cross_entropy",
        "mixedPrecision": "auto",
        "seed": 202607,
        "deterministic": False,
        "referenceLevel": "3d_mri_finetune",
        "targetColumn": "",
        "objective": "3D volume classifier fine-tune",
        "modelFamilies": ["medical_3d"],
        "caption": "面向 MRI 多序列体数据，小 batch + 梯度累积训练 3D 分类表征。",
    },
}

TRAINING_PRESET_ORDER = {
    "survival": ["survival_free_foundation", "survival_vip_finetune", "survival_vip_3d_mri"],
    "classification": ["classification_free_foundation", "classification_vip_finetune", "classification_vip_3d_mri"],
}

TEMPLATE_OVERRIDE_KEYS = {
    "epochs",
    "learningRate",
    "minLearningRate",
    "weightDecay",
    "freezeBackbone",
    "taskMode",
    "targetColumn",
    "survivalTime",
    "survivalEvent",
    "minSamples",
    "trainLimit",
    "optimizer",
    "optimizerBetas",
    "optimizerEps",
    "optimizerMomentum",
    "scheduler",
    "schedulerPatience",
    "warmupEpochs",
    "batchSize",
    "accumulationSteps",
    "gradientClipNorm",
    "earlyStoppingPatience",
    "earlyStoppingMinDelta",
    "minEpochs",
    "validationPlan",
    "validationFolds",
    "augmentationProfile",
    "intensityNormalize",
    "spatialSize",
    "volumeSize",
    "lossFunction",
    "mixedPrecision",
    "seed",
    "deterministic",
    "referenceLevel",
}


def manifest_task_mode(manifest: Dict[str, object]) -> str:
    task_id = str(manifest.get("taskId", "") or "").strip().lower()
    return "classification" if task_id == "classification" else "survival"


def training_preset_by_id(preset_id: str) -> Dict[str, object]:
    preset = TRAINING_PRESETS.get(str(preset_id or ""))
    if not preset:
        raise PipelineInputError(f"未知的 Deep Learning 训练模板：{preset_id}")
    return dict(preset)


def training_presets_for_task(task_mode: str) -> List[Dict[str, object]]:
    mode = str(task_mode or "").strip().lower()
    if mode not in TRAINING_PRESET_ORDER:
        mode = "classification" if mode == "classification" else "survival"
    return [training_preset_by_id(preset_id) for preset_id in TRAINING_PRESET_ORDER[mode]]


def default_training_preset_id(task_mode: str, model_config: Optional[Dict[str, object]] = None) -> str:
    mode = str(task_mode or "").strip().lower()
    if mode not in TRAINING_PRESET_ORDER:
        mode = "survival"
    model_config = model_config or {}
    family = str(model_config.get("family", "") or "").strip().lower()
    tier = str(model_config.get("tier", "") or "").strip().lower()
    if family in {"medical_3d", "medical3d", "3d", "medical-3d"}:
        return f"{mode}_vip_3d_mri"
    if tier == "free":
        return f"{mode}_free_foundation"
    return f"{mode}_vip_finetune"


def resolve_training_preset_config(
    manifest: Dict[str, object],
    model_config: Dict[str, object],
    train_config: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    incoming = dict(train_config or {})
    requested_task = str(incoming.get("taskMode", "") or "").strip().lower()
    task_mode = requested_task if requested_task in {"classification", "survival"} else manifest_task_mode(manifest)
    requested_preset = str(incoming.get("presetId", incoming.get("trainingPreset", "")) or "").strip()
    if not requested_preset or requested_preset.lower() == "auto":
        preset_id = default_training_preset_id(task_mode, model_config)
    else:
        preset_id = requested_preset

    allowed_ids = {item["id"] for item in training_presets_for_task(task_mode)}
    if preset_id not in allowed_ids:
        readable = "、".join(item["label"] for item in training_presets_for_task(task_mode))
        raise PipelineInputError(f"当前任务不能使用训练模板 {preset_id}，可选模板：{readable}")

    preset = training_preset_by_id(preset_id)
    config = dict(DEFAULT_TRAIN_CONFIG)
    for key, value in preset.items():
        if key in TEMPLATE_OVERRIDE_KEYS:
            config[key] = value

    if bool(incoming.get("allowTemplateOverrides", False)):
        for key in TEMPLATE_OVERRIDE_KEYS:
            if key in incoming and incoming[key] not in ("", None):
                config[key] = incoming[key]

    config["presetId"] = preset_id
    config["presetLabel"] = str(preset.get("label", preset_id))
    config["presetCode"] = str(preset.get("code", preset_id))
    config["presetTier"] = str(preset.get("tier", "VIP"))
    config["presetCaption"] = str(preset.get("caption", ""))
    config["objective"] = str(preset.get("objective", ""))
    expert_override = bool(incoming.get("allowTemplateOverrides", False))
    config["lockedTemplate"] = not expert_override
    config["editable"] = expert_override
    config["enabled"] = bool(incoming.get("enabled", config.get("enabled", True)))
    return config


def public_training_config(config: Dict[str, object]) -> Dict[str, object]:
    return {
        "enabled": bool(config.get("enabled", True)),
        "presetId": str(config.get("presetId", "")),
        "presetLabel": str(config.get("presetLabel", "")),
        "presetCode": str(config.get("presetCode", "")),
        "presetTier": str(config.get("presetTier", "")),
        "presetCaption": str(config.get("presetCaption", "")),
        "objective": str(config.get("objective", "")),
        "taskMode": str(config.get("taskMode", "auto")),
        "epochs": int(config.get("epochs", 0) or 0),
        "learningRate": float(config.get("learningRate", 0.0) or 0.0),
        "minLearningRate": float(config.get("minLearningRate", 0.0) or 0.0),
        "weightDecay": float(config.get("weightDecay", 0.0) or 0.0),
        "freezeBackbone": bool(config.get("freezeBackbone", False)),
        "trainLimit": int(config.get("trainLimit", 0) or 0),
        "minSamples": int(config.get("minSamples", 0) or 0),
        "optimizer": str(config.get("optimizer", "AdamW")),
        "optimizerBetas": list(config.get("optimizerBetas", [0.9, 0.999]) or [0.9, 0.999]),
        "optimizerEps": float(config.get("optimizerEps", 1e-8) or 1e-8),
        "optimizerMomentum": float(config.get("optimizerMomentum", 0.9) or 0.9),
        "scheduler": str(config.get("scheduler", "cosine")),
        "schedulerPatience": int(config.get("schedulerPatience", 3) or 3),
        "warmupEpochs": int(config.get("warmupEpochs", 0) or 0),
        "batchSize": int(config.get("batchSize", 1) or 1),
        "accumulationSteps": int(config.get("accumulationSteps", 1) or 1),
        "gradientClipNorm": float(config.get("gradientClipNorm", 0.0) or 0.0),
        "earlyStoppingPatience": int(config.get("earlyStoppingPatience", 0) or 0),
        "earlyStoppingMinDelta": float(config.get("earlyStoppingMinDelta", 0.0) or 0.0),
        "minEpochs": int(config.get("minEpochs", 1) or 1),
        "validationPlan": str(config.get("validationPlan", "")),
        "validationFolds": int(config.get("validationFolds", 0) or 0),
        "augmentationProfile": str(config.get("augmentationProfile", "")),
        "intensityNormalize": str(config.get("intensityNormalize", "")),
        "spatialSize": list(config.get("spatialSize", []) or []),
        "volumeSize": list(config.get("volumeSize", []) or []),
        "lossFunction": str(config.get("lossFunction", "")),
        "mixedPrecision": str(config.get("mixedPrecision", "auto")),
        "seed": int(config.get("seed", 0) or 0),
        "deterministic": bool(config.get("deterministic", False)),
        "referenceLevel": str(config.get("referenceLevel", "")),
        "lockedTemplate": bool(config.get("lockedTemplate", True)),
        "editable": bool(config.get("editable", False)),
        "allowTemplateOverrides": bool(config.get("allowTemplateOverrides", False)),
        "note": str(
            config.get(
                "note",
                "训练参数由任务模板统一管理，页面不提供自由填写入口。",
            )
        ),
    }
