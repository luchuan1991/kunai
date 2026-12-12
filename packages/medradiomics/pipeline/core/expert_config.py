from __future__ import annotations

import copy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

from .feature_registry import RADIOMICS_FEATURE_CLASSES
from .protocols import apply_task_protocol_contract
from .queue_match import PipelineInputError
from .resilience import atomic_write_json, read_json


EXPERT_CONFIG_SCHEMA = "huangsir.radiomics.expert_config.v1"
EXPERT_PROTOCOL_SCHEMA = "huangsir.radiomics.research_protocol.expert.v1"

RADIOMICS_ROUTES = {"clinical_radiomics", "clinical_radiomics_dl", "clinical_habitat"}
ALLOWED_IMAGE_TYPES = {"Original", "LoG", "Wavelet", "Square", "SquareRoot", "Logarithm", "Exponential", "Gradient", "LBP3D"}
ALLOWED_FEATURE_CLASSES = set(RADIOMICS_FEATURE_CLASSES)
ALLOWED_OPTIMIZERS = {"AdamW", "SGD"}
ALLOWED_SCHEDULERS = {"cosine", "plateau", "onecycle", "none"}
ALLOWED_AUGMENTATIONS = {"none", "medical_light_2d", "medical_regularized_2d", "medical_light_3d", "medical_mri_regularized_3d"}
ALLOWED_MIXED_PRECISION = {"auto", "fp16", "off"}
ALLOWED_PATHOLOGY_BACKBONES = {"resnet50_imagenet", "uni2_h", "conch", "virchow2"}
ALLOWED_STAIN_NORMALIZATION = {"none", "macenko", "reinhard"}
ALLOWED_REPORT_ENGINES = {"rules_hashing", "transformer"}
ALLOWED_REPORT_MODELS = {
    "emilyalsentzer/Bio_ClinicalBERT",
    "shibing624/text2vec-base-chinese",
}


def _normalize_task(task_id: object) -> str:
    return "classification" if str(task_id or "").strip().lower() == "classification" else "survival"


def _deep_merge(base: Mapping[str, Any], incoming: Mapping[str, Any]) -> Dict[str, Any]:
    merged = copy.deepcopy(dict(base))
    for key, value in dict(incoming).items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def default_expert_config(task_id: object, experiment_id: object) -> Dict[str, Any]:
    task = _normalize_task(task_id)
    route = str(experiment_id or "clinical_radiomics").strip()
    config: Dict[str, Any] = {
        "schema": EXPERT_CONFIG_SCHEMA,
        "taskId": task,
        "experimentId": route,
        "savedAt": "",
        "source": "expert_default",
        "validation": {
            "mode": "repeated_nested_cv",
            "outerFolds": 5,
            "innerFolds": 3,
            "repeats": 1,
            "bootstrapIterations": 1000,
            "testFraction": 0.20,
            "calibration": "isotonic",
            "harmonizeCenters": False,
            "randomSeed": 202607,
        },
        "analysis": {
            "maxPrefilterFeatures": 64,
            "maxReportedFeatures": 24,
            "classificationCGrid": [0.001, 0.01, 0.1, 1.0, 10.0, 100.0],
            "coxPenalties": [0.01, 0.03, 0.1, 0.3, 1.0],
            "eventFeatureMultiplier": 3.0,
        },
    }
    if route in RADIOMICS_ROUTES:
        config["radiomics"] = {
            "enabled": True,
            "label": 1,
            "binWidth": 25.0,
            # Image normalisation is owned by the modality-aware intake profile.
            # Keeping PyRadiomics normalisation enabled here would apply a second
            # transform after step0 and would make the configured bin width mean
            # something different from the archived preprocessing profile.
            "normalize": False,
            "normalizeScale": 100.0,
            "removeOutliers": 3.0,
            "resampledPixelSpacing": [1.0, 1.0, 1.0],
            "interpolator": "sitkBSpline",
            "geometryTolerance": 0.0001,
            "imageTypes": ["Original", "LoG", "Wavelet"],
            "logSigma": [1.0, 2.0, 3.0],
            "featureClasses": ["firstorder", "shape", "shape2D", "glcm", "glrlm", "glszm", "gldm", "ngtdm"],
        }
    if route == "clinical_radiomics_dl":
        config["deepLearning"] = {
            "trainingEnabled": True,
            "epochs": 50,
            "learningRate": 0.0001,
            "minLearningRate": 0.000001,
            "weightDecay": 0.0001,
            "optimizer": "AdamW",
            "optimizerBetas": [0.9, 0.999],
            "optimizerEps": 0.00000001,
            "optimizerMomentum": 0.9,
            "scheduler": "cosine",
            "schedulerPatience": 3,
            "warmupEpochs": 3,
            "batchSize": 4,
            "accumulationSteps": 2,
            "gradientClipNorm": 1.0,
            "earlyStoppingPatience": 10,
            "earlyStoppingMinDelta": 0.0001,
            "minEpochs": 10,
            "freezeBackbone": False,
            "augmentationProfile": "medical_light_2d",
            "spatialSize": [224, 224],
            "volumeSize": [32, 96, 96],
            "mixedPrecision": "auto",
            "deterministic": False,
            "seed": 202607,
        }
    if route == "clinical_habitat":
        config["habitat"] = {
            "mode": "single_timepoint_traditional",
            "kValues": [2, 3, 4, 5, 6, 7],
            "selectedK": 4,
            "stabilityRepeats": 50,
            "minSubregionFraction": 0.02,
            "clustering": "kmeans",
            "computeBackend": "auto",
            "registration": "rigid_affine",
        }
    if route == "clinical_he":
        config["pathology"] = {
            "engine": "wsi_foundation",
            "backbone": "resnet50_imagenet",
            "modelId": "torchvision/resnet50",
            "tileSize": 224,
            "targetMagnification": 20,
            "maxTilesPerSlide": 512,
            "minTissueFraction": 0.50,
            "stainNormalization": "macenko",
            "pooling": ["mean", "std"],
            "batchSize": 8,
            "requiresToken": False,
            "aggregator": "statistical_pooling",
        }
    if route == "clinical_report":
        config["reportNlp"] = {
            "engine": "transformer",
            "modelId": "shibing624/text2vec-base-chinese",
            "baselineDimensions": 96,
            "batchSize": 4,
            "maxLength": 512,
            "chunkStride": 64,
            "maxReportsPerPatient": 100,
            "longitudinal": True,
            "extractEntities": True,
            "extractMeasurements": True,
        }
    if route == "digital_twin":
        config["digitalTwin"] = {
            "maturityLevel": "L2",
            "fusion": "missing_aware_gated",
            "neighbors": 8,
            "minimumModalities": 1,
            "uncertaintyBootstrap": 1000,
            "longitudinalUpdate": True,
            "counterfactualAipw": False,
            "treatmentColumn": "",
            "treatedClass": "",
            "referenceClass": "",
            "pretreatmentCovariates": [],
            "positivityThreshold": 0.05,
        }
    return config


def normalize_expert_config(config: Mapping[str, Any], task_id: object, experiment_id: object) -> Dict[str, Any]:
    task = _normalize_task(task_id)
    route = str(experiment_id or "").strip()
    normalized = _deep_merge(default_expert_config(task, route), config)
    normalized["schema"] = EXPERT_CONFIG_SCHEMA
    normalized["taskId"] = task
    normalized["experimentId"] = route
    if route == "clinical_he":
        pathology = normalized.get("pathology", {})
        if isinstance(pathology, dict) and "minimumTissueFraction" in pathology:
            pathology["minTissueFraction"] = pathology.pop("minimumTissueFraction")
    if route == "clinical_report":
        report = normalized.get("reportNlp", {})
        if isinstance(report, dict):
            if str(report.get("engine", "")) == "hybrid_transformer":
                report["engine"] = "transformer"
            if str(report.get("engine", "")) == "rules_tfidf":
                report["engine"] = "rules_hashing"
            if "baselineDimensions" not in report and "embeddingDimensions" in report:
                report["baselineDimensions"] = min(512, int(report.get("embeddingDimensions", 96) or 96))
            if "extractEntities" not in report and "extractRelations" in report:
                report["extractEntities"] = bool(report.get("extractRelations"))
    return normalized


def _number(
    section: Mapping[str, Any],
    key: str,
    label: str,
    minimum: float,
    maximum: float,
    errors: List[str],
) -> Optional[float]:
    try:
        value = float(section.get(key))
    except (TypeError, ValueError):
        errors.append("%s 必须是数值。" % label)
        return None
    if value < minimum or value > maximum:
        errors.append("%s 必须在 %s-%s 之间。" % (label, minimum, maximum))
    return value


def _integer(
    section: Mapping[str, Any],
    key: str,
    label: str,
    minimum: int,
    maximum: int,
    errors: List[str],
) -> Optional[int]:
    value = _number(section, key, label, minimum, maximum, errors)
    if value is None:
        return None
    if int(value) != value:
        errors.append("%s 必须是整数。" % label)
    return int(value)


def _unique_numbers(values: object, label: str, minimum: float, maximum: float, errors: List[str]) -> List[float]:
    if not isinstance(values, (list, tuple)) or not values:
        errors.append("%s 至少需要一个数值。" % label)
        return []
    parsed: List[float] = []
    for raw in values:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            errors.append("%s 包含非数值内容。" % label)
            continue
        if value < minimum or value > maximum:
            errors.append("%s 的数值必须在 %s-%s 之间。" % (label, minimum, maximum))
        parsed.append(value)
    return sorted(set(parsed))


def validate_expert_config(
    config: Mapping[str, Any],
    task_id: object,
    experiment_id: object,
    *,
    sample_count: Optional[int] = None,
    model_family: str = "",
) -> Dict[str, Any]:
    normalized = normalize_expert_config(config, task_id, experiment_id)
    route = normalized["experimentId"]
    errors: List[str] = []
    warnings: List[str] = []

    validation = normalized.get("validation", {})
    if str(validation.get("mode", "")) not in {"adaptive_holdout", "repeated_nested_cv", "external_center"}:
        errors.append("验证策略不受支持。")
    outer = _integer(validation, "outerFolds", "外层折数", 2, 10, errors)
    inner = _integer(validation, "innerFolds", "内层折数", 2, 10, errors)
    repeats = _integer(validation, "repeats", "重复次数", 1, 20, errors)
    _integer(validation, "bootstrapIterations", "Bootstrap 次数", 100, 10000, errors)
    _number(validation, "testFraction", "留出比例", 0.10, 0.40, errors)
    _integer(validation, "randomSeed", "随机种子", 1, 2147483647, errors)
    if outer and inner and outer * inner * max(1, repeats or 1) > 300:
        warnings.append("嵌套验证总拟合轮次较高，运行时间会显著增加。")
    if sample_count:
        if outer and sample_count < outer * 4:
            errors.append("当前样本量不足以支持 %d 折外层验证。" % outer)
        if inner and sample_count < inner * 4:
            errors.append("当前样本量不足以支持 %d 折内层验证。" % inner)

    analysis = normalized.get("analysis", {})
    _integer(analysis, "maxPrefilterFeatures", "预筛特征上限", 4, 512, errors)
    reported = _integer(analysis, "maxReportedFeatures", "报告特征上限", 1, 100, errors)
    c_grid = _unique_numbers(analysis.get("classificationCGrid"), "Logistic C 网格", 0.000001, 1000000.0, errors)
    penalties = _unique_numbers(analysis.get("coxPenalties"), "Cox 惩罚网格", 0.000001, 1000.0, errors)
    _number(analysis, "eventFeatureMultiplier", "每事件候选特征倍率", 0.5, 10.0, errors)
    if reported and reported > int(analysis.get("maxPrefilterFeatures", 64) or 64):
        errors.append("报告特征上限不能超过预筛特征上限。")
    if len(c_grid) > 30 or len(penalties) > 30:
        errors.append("超参数网格最多允许 30 个候选值。")

    radiomics = normalized.get("radiomics", {}) if route in RADIOMICS_ROUTES else {}
    if radiomics:
        bin_width = _number(radiomics, "binWidth", "灰度离散宽度", 0.1, 512.0, errors)
        _integer(radiomics, "label", "Mask 标签值", 1, 65535, errors)
        _number(radiomics, "normalizeScale", "归一化尺度", 0.1, 10000.0, errors)
        _number(radiomics, "geometryTolerance", "几何容差", 0.0000001, 0.1, errors)
        spacing = _unique_numbers(radiomics.get("resampledPixelSpacing"), "重采样间距", 0.25, 10.0, errors)
        if len(list(radiomics.get("resampledPixelSpacing", []) or [])) not in {2, 3}:
            errors.append("重采样间距必须包含 X/Y（2D）或 X/Y/Z（3D）值。")
        image_types = set(str(item) for item in radiomics.get("imageTypes", []) or [])
        feature_classes = set(str(item) for item in radiomics.get("featureClasses", []) or [])
        if not image_types or not image_types.issubset(ALLOWED_IMAGE_TYPES):
            errors.append("影像滤波类型为空或包含不支持的类型。")
        if not feature_classes or not feature_classes.issubset(ALLOWED_FEATURE_CLASSES):
            errors.append("Radiomics 特征类为空或包含不支持的类型。")
        sigma = _unique_numbers(radiomics.get("logSigma", [1.0]), "LoG sigma", 0.25, 10.0, errors)
        if len(sigma) > 12:
            errors.append("LoG sigma 最多允许 12 个值。")
        if bin_width is not None and (bin_width < 5 or bin_width > 100):
            warnings.append("灰度离散宽度较激进，请确认它符合当前模态和强度范围。")
        if spacing and (min(spacing) < 0.5 or max(spacing) > 5.0):
            warnings.append("重采样间距偏离常见研究范围，可能造成过度插值或信息损失。")

    deep = normalized.get("deepLearning", {}) if route == "clinical_radiomics_dl" else {}
    if deep:
        epochs = _integer(deep, "epochs", "Epoch", 1, 500, errors)
        learning_rate = _number(deep, "learningRate", "学习率", 0.0000001, 0.1, errors)
        minimum_lr = _number(deep, "minLearningRate", "最小学习率", 0.000000001, 0.01, errors)
        _number(deep, "weightDecay", "Weight decay", 0.0, 1.0, errors)
        betas = _unique_numbers(deep.get("optimizerBetas", [0.9, 0.999]), "AdamW Betas", 0.0, 0.99999, errors)
        if len(list(deep.get("optimizerBetas", []) or [])) != 2:
            errors.append("AdamW Betas 必须包含 beta1 和 beta2 两个值。")
        elif len(betas) == 2 and betas[0] >= betas[1]:
            warnings.append("beta1 不小于 beta2，虽然可运行，但通常不符合 AdamW 的稳定设置。")
        _number(deep, "optimizerEps", "AdamW Epsilon", 0.000000000001, 0.0001, errors)
        _number(deep, "optimizerMomentum", "SGD Momentum", 0.0, 0.999, errors)
        batch = _integer(deep, "batchSize", "Batch size", 1, 128, errors)
        accumulation = _integer(deep, "accumulationSteps", "梯度累积", 1, 64, errors)
        warmup = _integer(deep, "warmupEpochs", "Warmup epoch", 0, 100, errors)
        patience = _integer(deep, "earlyStoppingPatience", "早停耐心", 1, 100, errors)
        _integer(deep, "schedulerPatience", "Plateau 调度耐心", 1, 50, errors)
        minimum_epochs = _integer(deep, "minEpochs", "最少训练 epoch", 1, 300, errors)
        _number(deep, "earlyStoppingMinDelta", "早停最小改进", 0.0, 1.0, errors)
        _number(deep, "gradientClipNorm", "梯度裁剪", 0.1, 20.0, errors)
        if str(deep.get("optimizer", "")) not in ALLOWED_OPTIMIZERS:
            errors.append("优化器只允许 AdamW 或 SGD。")
        if str(deep.get("scheduler", "")) not in ALLOWED_SCHEDULERS:
            errors.append("学习率调度器不受支持。")
        if str(deep.get("augmentationProfile", "")) not in ALLOWED_AUGMENTATIONS:
            errors.append("数据增强方案不受支持。")
        if str(deep.get("mixedPrecision", "auto")) not in ALLOWED_MIXED_PRECISION:
            errors.append("混合精度只允许 auto、fp16 或 off。")
        spatial = list(deep.get("spatialSize", []) or [])
        volume = list(deep.get("volumeSize", []) or [])
        if len(spatial) != 2 or any(int(value) < 64 or int(value) > 1024 for value in spatial):
            errors.append("2D 输入尺寸必须包含两个 64-1024 的整数。")
        if len(volume) != 3 or any(int(value) < 16 or int(value) > 256 for value in volume):
            errors.append("3D 输入尺寸必须包含三个 16-256 的整数。")
        if learning_rate is not None and minimum_lr is not None and minimum_lr > learning_rate:
            errors.append("最小学习率不能高于初始学习率。")
        if epochs and warmup is not None and warmup >= epochs:
            errors.append("Warmup epoch 必须小于总 epoch。")
        if epochs and minimum_epochs and minimum_epochs > epochs:
            errors.append("最少训练 epoch 不能大于总 epoch。")
        if epochs and patience and patience >= epochs:
            warnings.append("早停耐心接近总 epoch，早停几乎不会生效。")
        is_3d = str(model_family or "").lower() in {"medical_3d", "medical3d", "3d", "medical-3d"}
        if is_3d and batch and batch > 8:
            errors.append("3D 医学模型的 Batch size 不能超过 8，以避免不可控显存占用。")
        if batch and accumulation and batch * accumulation > 256:
            errors.append("有效 Batch size 不能超过 256。")
        if learning_rate is not None and learning_rate > 0.01:
            warnings.append("学习率高于 1e-2，医学影像微调通常容易不稳定。")

    habitat = normalized.get("habitat", {}) if route == "clinical_habitat" else {}
    if habitat:
        k_values = [int(value) for value in _unique_numbers(habitat.get("kValues"), "生境 K", 2, 7, errors)]
        selected_k = _integer(habitat, "selectedK", "选定 K", 2, 7, errors)
        _integer(habitat, "stabilityRepeats", "聚类稳定性重复", 10, 500, errors)
        _number(habitat, "minSubregionFraction", "最小亚区比例", 0.005, 0.50, errors)
        if str(habitat.get("computeBackend", "auto") or "auto") not in {"auto", "cpu", "cuda"}:
            errors.append("生境计算后端必须是 auto、cpu 或 cuda。")
        if selected_k and k_values and selected_k not in k_values:
            errors.append("选定 K 必须包含在候选 K 列表中。")

    pathology = normalized.get("pathology", {}) if route == "clinical_he" else {}
    if pathology:
        tile_size = _integer(pathology, "tileSize", "Tile 尺寸", 128, 1024, errors)
        _integer(pathology, "targetMagnification", "目标倍率", 5, 40, errors)
        _integer(pathology, "maxTilesPerSlide", "每张切片最大 Tile", 32, 10000, errors)
        _number(pathology, "minTissueFraction", "最小组织占比", 0.05, 0.95, errors)
        _integer(pathology, "batchSize", "病理推理 Batch size", 1, 128, errors)
        if str(pathology.get("aggregator", "statistical_pooling")) != "statistical_pooling":
            errors.append("当前正式执行引擎只允许 statistical_pooling；attention MIL 将在独立训练层完成后开放。")
        if str(pathology.get("engine", "")) != "wsi_foundation":
            errors.append("HE 专家方案必须使用可审计的 wsi_foundation 引擎。")
        if str(pathology.get("backbone", "")) not in ALLOWED_PATHOLOGY_BACKBONES:
            errors.append("病理 Backbone 不在已审计白名单中。")
        if str(pathology.get("stainNormalization", "")) not in ALLOWED_STAIN_NORMALIZATION:
            errors.append("染色归一化方法不受支持。")
        pooling = {str(item) for item in pathology.get("pooling", []) or []}
        if not pooling or not pooling.issubset({"mean", "std", "max", "q25", "q75"}):
            errors.append("病理聚合统计为空或包含不支持的类型。")
        if tile_size and tile_size % 16:
            errors.append("Tile 尺寸必须是 16 的倍数。")

    report = normalized.get("reportNlp", {}) if route == "clinical_report" else {}
    if report:
        _integer(report, "baselineDimensions", "无状态文本基线维度", 16, 2048, errors)
        _integer(report, "maxReportsPerPatient", "每患者最大报告数", 1, 1000, errors)
        _integer(report, "batchSize", "文本推理 Batch size", 1, 64, errors)
        max_length = _integer(report, "maxLength", "Transformer 最大长度", 64, 512, errors)
        chunk_stride = _integer(report, "chunkStride", "长文本窗口重叠", 0, 128, errors)
        if max_length and chunk_stride is not None and chunk_stride >= max_length:
            errors.append("长文本窗口重叠必须小于 Transformer 最大长度。")
        report_engine = str(report.get("engine", ""))
        if report_engine not in ALLOWED_REPORT_ENGINES:
            errors.append("报告引擎只允许 rules_hashing 或 transformer。")
        if report_engine == "transformer" and str(report.get("modelId", "")) not in ALLOWED_REPORT_MODELS:
            errors.append("Transformer 报告模型不在已审计白名单中。")

    twin = normalized.get("digitalTwin", {}) if route == "digital_twin" else {}
    if twin:
        maturity = str(twin.get("maturityLevel", ""))
        if maturity not in {"L1", "L2", "L3", "L4"}:
            errors.append("数字孪生成熟等级只允许 L1-L4。")
        neighbors = _integer(twin, "neighbors", "相似患者邻居数", 2, 50, errors)
        _integer(twin, "minimumModalities", "最少模态数", 1, 10, errors)
        _integer(twin, "uncertaintyBootstrap", "不确定性 Bootstrap", 100, 10000, errors)
        _number(twin, "positivityThreshold", "Positivity 阈值", 0.01, 0.20, errors)
        if bool(twin.get("counterfactualAipw", False)) or maturity == "L4":
            treatment_column = str(twin.get("treatmentColumn", "") or "").strip()
            treated_class = str(twin.get("treatedClass", "") or "").strip()
            reference_class = str(twin.get("referenceClass", "") or "").strip()
            raw_covariates = twin.get("pretreatmentCovariates", [])
            if isinstance(raw_covariates, str):
                pretreatment_covariates = [
                    value.strip()
                    for value in raw_covariates.replace(";", ",").replace("\n", ",").split(",")
                    if value.strip()
                ]
            elif isinstance(raw_covariates, (list, tuple, set)):
                pretreatment_covariates = [
                    str(value).strip() for value in raw_covariates if str(value).strip()
                ]
            else:
                pretreatment_covariates = []
            if not treatment_column:
                errors.append("反事实 AIPW 必须显式填写治疗字段。")
            if not treated_class:
                errors.append("反事实 AIPW 必须显式填写治疗组类别。")
            if not reference_class:
                errors.append("反事实 AIPW 必须显式填写参照组类别。")
            if treated_class and reference_class and treated_class.casefold() == reference_class.casefold():
                errors.append("反事实 AIPW 的治疗组与参照组类别必须不同。")
            if len(pretreatment_covariates) < 2:
                errors.append("反事实 AIPW 必须显式填写至少两个治疗前协变量。")
            elif len({value.casefold() for value in pretreatment_covariates}) != len(pretreatment_covariates):
                errors.append("反事实 AIPW 的治疗前协变量不能重复。")
        if maturity == "L4" and not bool(twin.get("counterfactualAipw", False)):
            errors.append("L4 反事实孪生必须启用 AIPW，并在数据预检中提供治疗与结局字段。")
        if neighbors and sample_count and neighbors >= sample_count:
            errors.append("相似患者邻居数必须小于样本量。")

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "normalized": normalized,
    }


def expert_config_path(output_dir: object) -> Path:
    return Path(str(output_dir)) / "expert_pipeline_config.json"


def load_expert_config(output_dir: object, task_id: object, experiment_id: object) -> Dict[str, Any]:
    path = expert_config_path(output_dir)
    payload = read_json(path)
    if not payload:
        config = default_expert_config(task_id, experiment_id)
        config["configPath"] = str(path)
        config["implicitDefault"] = True
        return config
    normalized = normalize_expert_config(payload, task_id, experiment_id)
    normalized["configPath"] = str(path)
    return normalized


def write_expert_config(
    output_dir: object,
    task_id: object,
    experiment_id: object,
    config: Mapping[str, Any],
    *,
    sample_count: Optional[int] = None,
    model_family: str = "",
) -> Dict[str, Any]:
    assessment = validate_expert_config(
        config,
        task_id,
        experiment_id,
        sample_count=sample_count,
        model_family=model_family,
    )
    if not assessment["ok"]:
        raise PipelineInputError("专家参数未通过安全墙：" + "；".join(assessment["errors"]))
    payload = assessment["normalized"]
    payload["savedAt"] = datetime.now().isoformat(timespec="seconds")
    payload["source"] = "expert_user"
    payload["guardrailWarnings"] = assessment["warnings"]
    path = expert_config_path(output_dir)
    atomic_write_json(path, payload)
    payload["configPath"] = str(path)
    write_expert_protocol_config(output_dir, payload)
    if payload["experimentId"] in RADIOMICS_ROUTES:
        payload["radiomicsSettingsPath"] = str(write_expert_radiomics_yaml(output_dir, payload))
    return payload


def build_expert_protocol_config(config: Mapping[str, Any]) -> Dict[str, Any]:
    task = _normalize_task(config.get("taskId"))
    route = str(config.get("experimentId", "clinical_radiomics"))
    validation = dict(config.get("validation", {}) or {})
    validation_payload = {
        "mode": str(validation.get("mode", "repeated_nested_cv")),
        "outerFolds": int(validation.get("outerFolds", 5) or 5),
        "innerFolds": int(validation.get("innerFolds", 3) or 3),
        "repeats": int(validation.get("repeats", 1) or 1),
        "bootstrapIterations": int(validation.get("bootstrapIterations", 1000) or 1000),
        "randomSeed": int(validation.get("randomSeed", 202607) or 202607),
        "testFraction": float(validation.get("testFraction", 0.2) or 0.2),
        "calibration": str(validation.get("calibration", "isotonic")),
        "harmonization": {
            "enabled": bool(validation.get("harmonizeCenters", False)),
            "method": "combat_train_fold_only",
            "centerColumnAliases": ["center", "site", "hospital", "institution", "中心", "医院"],
        },
    }
    protocol: Dict[str, Any] = {
        "id": "expert_custom",
        "label": "专家自定义研究方案",
        "code": "DIY-CUSTOM",
        "tier": "VIP",
        "taskId": task,
        "experimentId": route,
        "validation": validation_payload,
        "analysis": copy.deepcopy(config.get("analysis", {})),
        "reportLevel": "submission",
        "lockedTemplate": False,
        "editable": True,
    }
    route_map = {
        "clinical_habitat": "habitat",
        "clinical_he": "pathology",
        "clinical_report": "reportNlp",
        "digital_twin": "digitalTwin",
    }
    if route in route_map:
        key = route_map[route]
        route_config = copy.deepcopy(config.get(key, {}))
        if route == "digital_twin":
            maturity = str(route_config.get("maturityLevel", "L2") or "L2")
            modules = ["missing_aware_fusion", "patient_similarity"]
            if maturity in {"L2", "L3", "L4"} or bool(route_config.get("longitudinalUpdate", False)):
                modules.append("longitudinal_trajectory")
            if maturity in {"L3", "L4"}:
                modules.append("individual_calibration_backtest")
            if maturity == "L4" or bool(route_config.get("counterfactualAipw", False)):
                modules.append("counterfactual_aipw")
            route_config["modules"] = modules
            route_config["causalEstimator"] = "cross_fitted_aipw" if "counterfactual_aipw" in modules else "not_requested"
            route_config["randomSeed"] = int(validation.get("randomSeed", 202607) or 202607)
        protocol[key] = route_config
    apply_task_protocol_contract(protocol, task, route)
    return {
        "schema": EXPERT_PROTOCOL_SCHEMA,
        "savedAt": str(config.get("savedAt", "") or ""),
        "taskId": task,
        "experimentId": route,
        "protocolId": "expert_custom",
        "protocolLabel": "专家自定义研究方案",
        "protocolCode": "DIY-CUSTOM",
        "tier": "VIP",
        "lockedTemplate": False,
        "expertConfig": "expert_pipeline_config.json",
        "protocol": protocol,
    }


def write_expert_protocol_config(output_dir: object, config: Mapping[str, Any]) -> Dict[str, Any]:
    payload = build_expert_protocol_config(config)
    if not str(payload.get("savedAt", "") or ""):
        payload["savedAt"] = datetime.now().isoformat(timespec="seconds")
    path = Path(str(output_dir)) / "research_protocol.json"
    atomic_write_json(path, payload)
    payload["configPath"] = str(path)
    return payload


def _yaml_value(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_yaml_value(item) for item in value) + "]"
    return str(value)


def write_expert_radiomics_yaml(output_dir: object, config: Mapping[str, Any]) -> Path:
    radiomics = dict(config.get("radiomics", {}) or {})
    if not radiomics:
        raise PipelineInputError("当前专家配置不包含 Radiomics 参数。")
    path = Path(str(output_dir)) / "radiomics_expert_parameters.yaml"
    lines = [
        "setting:",
        "  label: %s" % _yaml_value(radiomics.get("label", 1)),
        "  binWidth: %s" % _yaml_value(radiomics.get("binWidth", 25)),
        "  interpolator: %s" % _yaml_value(radiomics.get("interpolator", "sitkBSpline")),
        "  normalize: %s" % _yaml_value(radiomics.get("normalize", False)),
        "  normalizeScale: %s" % _yaml_value(radiomics.get("normalizeScale", 100)),
        "  removeOutliers: %s" % _yaml_value(radiomics.get("removeOutliers")),
        "  resampledPixelSpacing: %s" % _yaml_value(radiomics.get("resampledPixelSpacing", [1, 1, 1])),
        "  correctMask: true",
        "  force2D: false",
        "  geometryTolerance: %s" % _yaml_value(radiomics.get("geometryTolerance", 0.0001)),
        "",
        "imageType:",
    ]
    for image_type in radiomics.get("imageTypes", ["Original"]):
        if image_type == "LoG":
            lines.extend(["  LoG:", "    sigma: %s" % _yaml_value(radiomics.get("logSigma", [1, 2, 3]))])
        else:
            lines.append("  %s: {}" % image_type)
    lines.extend(["", "featureClass:"])
    for feature_class in radiomics.get("featureClasses", ["firstorder", "shape"]):
        lines.append("  %s: []" % feature_class)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path


def expert_deep_training_overrides(config: Mapping[str, Any]) -> Dict[str, Any]:
    deep = dict(config.get("deepLearning", {}) or {})
    if not deep:
        return {}
    mapping = {
        "trainingEnabled": "enabled",
        "epochs": "epochs",
        "learningRate": "learningRate",
        "minLearningRate": "minLearningRate",
        "weightDecay": "weightDecay",
        "optimizer": "optimizer",
        "optimizerBetas": "optimizerBetas",
        "optimizerEps": "optimizerEps",
        "optimizerMomentum": "optimizerMomentum",
        "scheduler": "scheduler",
        "schedulerPatience": "schedulerPatience",
        "warmupEpochs": "warmupEpochs",
        "batchSize": "batchSize",
        "accumulationSteps": "accumulationSteps",
        "gradientClipNorm": "gradientClipNorm",
        "earlyStoppingPatience": "earlyStoppingPatience",
        "earlyStoppingMinDelta": "earlyStoppingMinDelta",
        "minEpochs": "minEpochs",
        "freezeBackbone": "freezeBackbone",
        "augmentationProfile": "augmentationProfile",
        "spatialSize": "spatialSize",
        "volumeSize": "volumeSize",
        "mixedPrecision": "mixedPrecision",
        "deterministic": "deterministic",
        "seed": "seed",
    }
    result = {target: copy.deepcopy(deep[source]) for source, target in mapping.items() if source in deep}
    result.update(
        {
            "allowTemplateOverrides": True,
            "lockedTemplate": False,
            "editable": True,
            "referenceLevel": "expert_guarded",
            "note": "专家参数已通过安全墙，并作为本次运行的真实训练配置。",
        }
    )
    return result
