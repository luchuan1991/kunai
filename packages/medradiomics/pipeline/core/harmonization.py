from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

from .queue_match import PipelineInputError


EPSILON = 1e-8


def normalize_batch(value: object) -> str:
    text = str(value).strip()
    return text if text and text.lower() not in {"nan", "none", "nat"} else "Unknown"


def detect_center_column(table: pd.DataFrame, aliases: Sequence[str]) -> Optional[str]:
    alias_set = {str(alias).strip().lower() for alias in aliases}
    for column in table.columns:
        full_name = str(column).strip().lower()
        raw_name = full_name.split("__", 1)[-1].strip()
        if full_name not in alias_set and raw_name not in alias_set:
            continue
        values = table[column].map(normalize_batch)
        unique = int(values.nunique(dropna=False))
        if 2 <= unique <= max(30, int(len(values) * 0.5)):
            return str(column)
    return None


def feature_columns_for_harmonization(columns: Iterable[str], prefixes: Sequence[str]) -> List[str]:
    names = [str(column) for column in columns]
    selected_prefixes = [str(prefix) for prefix in prefixes if str(prefix)]
    if not selected_prefixes:
        return names
    return [name for name in names if any(name.startswith(prefix) for prefix in selected_prefixes)]


def _inverse_gamma_prior(values):
    import numpy as np

    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values) & (values > EPSILON)]
    if values.size < 2:
        return 3.0, 2.0
    mean = float(np.mean(values))
    variance = float(np.var(values, ddof=1))
    if not math.isfinite(variance) or variance <= EPSILON:
        return 3.0, max(EPSILON, mean * 2.0)
    a_prior = (2.0 * variance + mean * mean) / variance
    b_prior = (mean * variance + mean * mean * mean) / variance
    return float(max(2.01, a_prior)), float(max(EPSILON, b_prior))


def _posterior_batch(s_data, gamma_hat, delta_hat, gamma_bar, t2, a_prior, b_prior):
    import numpy as np

    n = max(1, int(s_data.shape[0]))
    t2 = max(float(t2), EPSILON)
    gamma_old = np.asarray(gamma_hat, dtype=float).copy()
    delta_old = np.maximum(np.asarray(delta_hat, dtype=float).copy(), EPSILON)
    for _ in range(100):
        gamma_new = (t2 * n * gamma_hat + delta_old * gamma_bar) / (t2 * n + delta_old)
        squared = np.sum((s_data - gamma_new.reshape(1, -1)) ** 2, axis=0)
        delta_new = (0.5 * squared + b_prior) / (0.5 * n + a_prior - 1.0)
        delta_new = np.maximum(delta_new, EPSILON)
        gamma_change = float(np.max(np.abs(gamma_new - gamma_old) / (np.abs(gamma_old) + EPSILON)))
        delta_change = float(np.max(np.abs(delta_new - delta_old) / (np.abs(delta_old) + EPSILON)))
        gamma_old = gamma_new
        delta_old = delta_new
        if max(gamma_change, delta_change) < 1e-4:
            break
    return gamma_old, delta_old


@dataclass
class CombatModel:
    feature_names: List[str]
    grand_mean: object
    pooled_variance: object
    batches: List[str]
    gamma_star: Dict[str, object]
    delta_star: Dict[str, object]
    gamma_prior_mean: float
    gamma_prior_variance: float
    delta_prior_a: float
    delta_prior_b: float
    batch_sizes: Dict[str, int]


def fit_combat(frame: pd.DataFrame, batches: Iterable[object]) -> CombatModel:
    import numpy as np

    if frame.empty or len(frame.columns) == 0:
        raise PipelineInputError("ComBat 没有收到可校正的特征。")
    data = frame.apply(pd.to_numeric, errors="coerce").values.astype(float)
    if not np.isfinite(data).all():
        raise PipelineInputError("ComBat 输入仍包含缺失值或无穷值；必须先用训练集统计量完成插补。")
    batch_values = np.asarray([normalize_batch(value) for value in batches], dtype=object)
    if len(batch_values) != len(frame):
        raise PipelineInputError("ComBat 的中心标签数量与样本数量不一致。")
    unique_batches = sorted(set(str(value) for value in batch_values))
    if len(unique_batches) < 2:
        raise PipelineInputError("ComBat 至少需要两个中心/批次。")

    grand_mean = np.mean(data, axis=0)
    pooled_variance = np.var(data, axis=0, ddof=1)
    pooled_variance = np.where(np.isfinite(pooled_variance) & (pooled_variance > EPSILON), pooled_variance, 1.0)
    standardized = (data - grand_mean.reshape(1, -1)) / np.sqrt(pooled_variance.reshape(1, -1))

    gamma_hats = []
    delta_hats = []
    per_batch = {}
    batch_sizes: Dict[str, int] = {}
    for batch in unique_batches:
        mask = batch_values == batch
        values = standardized[mask]
        batch_sizes[batch] = int(values.shape[0])
        gamma_hat = np.mean(values, axis=0)
        if values.shape[0] >= 2:
            delta_hat = np.var(values, axis=0, ddof=1)
        else:
            delta_hat = np.ones(values.shape[1], dtype=float)
        delta_hat = np.where(np.isfinite(delta_hat) & (delta_hat > EPSILON), delta_hat, 1.0)
        gamma_hats.append(gamma_hat)
        delta_hats.append(delta_hat)
        per_batch[batch] = (values, gamma_hat, delta_hat)

    gamma_hat_matrix = np.asarray(gamma_hats)
    delta_hat_matrix = np.asarray(delta_hats)
    gamma_prior_mean = float(np.mean(gamma_hat_matrix))
    gamma_prior_variance = float(np.var(gamma_hat_matrix, ddof=1)) if gamma_hat_matrix.size > 1 else 1.0
    gamma_prior_variance = max(gamma_prior_variance, EPSILON)
    delta_prior_a, delta_prior_b = _inverse_gamma_prior(delta_hat_matrix.reshape(-1))

    gamma_star: Dict[str, object] = {}
    delta_star: Dict[str, object] = {}
    for batch, (values, gamma_hat, delta_hat) in per_batch.items():
        batch_gamma_mean = float(np.mean(gamma_hat))
        batch_gamma_variance = float(np.var(gamma_hat, ddof=1)) if len(gamma_hat) > 1 else gamma_prior_variance
        batch_gamma_variance = max(batch_gamma_variance, EPSILON)
        batch_a, batch_b = _inverse_gamma_prior(delta_hat)
        gamma, delta = _posterior_batch(
            values,
            gamma_hat,
            delta_hat,
            batch_gamma_mean,
            batch_gamma_variance,
            batch_a,
            batch_b,
        )
        gamma_star[batch] = gamma
        delta_star[batch] = delta

    return CombatModel(
        feature_names=[str(column) for column in frame.columns],
        grand_mean=grand_mean,
        pooled_variance=pooled_variance,
        batches=unique_batches,
        gamma_star=gamma_star,
        delta_star=delta_star,
        gamma_prior_mean=gamma_prior_mean,
        gamma_prior_variance=gamma_prior_variance,
        delta_prior_a=delta_prior_a,
        delta_prior_b=delta_prior_b,
        batch_sizes=batch_sizes,
    )


def transform_combat(
    model: CombatModel,
    frame: pd.DataFrame,
    batches: Iterable[object],
    *,
    allow_unseen: bool = True,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    import numpy as np

    missing = [name for name in model.feature_names if name not in frame.columns]
    if missing:
        raise PipelineInputError("ComBat 待转换数据缺少特征：" + "、".join(missing[:8]))
    data = frame[model.feature_names].apply(pd.to_numeric, errors="coerce").values.astype(float)
    if not np.isfinite(data).all():
        raise PipelineInputError("ComBat 待转换数据包含缺失值或无穷值。")
    batch_values = np.asarray([normalize_batch(value) for value in batches], dtype=object)
    if len(batch_values) != len(frame):
        raise PipelineInputError("ComBat 转换时中心标签数量与样本数量不一致。")
    standardized = (data - model.grand_mean.reshape(1, -1)) / np.sqrt(model.pooled_variance.reshape(1, -1))
    adjusted = standardized.copy()
    unseen_batches: List[str] = []
    insufficient_batches: List[str] = []
    for batch in sorted(set(str(value) for value in batch_values)):
        mask = batch_values == batch
        values = standardized[mask]
        gamma = model.gamma_star.get(batch)
        delta = model.delta_star.get(batch)
        if gamma is None or delta is None:
            unseen_batches.append(batch)
            if not allow_unseen:
                continue
            # A genuinely external center must not influence preprocessing fit.
            # Apply the empirical priors learned from training centers instead
            # of estimating gamma/delta from the complete external cohort.
            gamma = np.asarray(model.gamma_prior_mean, dtype=float)
            denominator = np.maximum(np.asarray(model.delta_prior_a, dtype=float) - 1.0, EPSILON)
            delta = np.asarray(model.delta_prior_b, dtype=float) / denominator
            delta = np.where(np.isfinite(delta) & (delta > EPSILON), delta, 1.0)
            if values.shape[0] < 2:
                insufficient_batches.append(batch)
        adjusted[mask] = (values - np.asarray(gamma).reshape(1, -1)) / np.sqrt(np.asarray(delta).reshape(1, -1))
    restored = adjusted * np.sqrt(model.pooled_variance.reshape(1, -1)) + model.grand_mean.reshape(1, -1)
    output = frame.copy()
    output.loc[:, model.feature_names] = restored
    return output, {
        "knownCenters": list(model.batches),
        "unseenCenters": unseen_batches,
        "unseenCenterPolicy": "training_reference_prior" if allow_unseen else "unchanged",
        "externalDistributionUsedForFit": False,
        "insufficientUnseenCenters": insufficient_batches,
    }


def fit_transform_combat(
    train: pd.DataFrame,
    test: pd.DataFrame,
    train_batches: Iterable[object],
    test_batches: Iterable[object],
    *,
    feature_columns: Sequence[str],
) -> Tuple[pd.DataFrame, pd.DataFrame, CombatModel, Dict[str, object]]:
    selected = [str(column) for column in feature_columns if str(column) in train.columns]
    if not selected:
        raise PipelineInputError("当前方案要求 ComBat，但没有找到匹配的 Radiomics/Deep/生境特征列。")
    model = fit_combat(train[selected], train_batches)
    adjusted_train_subset, train_meta = transform_combat(model, train[selected], train_batches, allow_unseen=False)
    adjusted_test_subset, test_meta = transform_combat(model, test[selected], test_batches, allow_unseen=True)
    adjusted_train = train.copy()
    adjusted_test = test.copy()
    adjusted_train.loc[:, selected] = adjusted_train_subset[selected]
    adjusted_test.loc[:, selected] = adjusted_test_subset[selected]
    return adjusted_train, adjusted_test, model, {
        "method": "combat_parametric_eb",
        "fitOnTrainingOnly": True,
        "features": int(len(selected)),
        "centers": list(model.batches),
        "batchSizes": dict(model.batch_sizes),
        "trainTransform": train_meta,
        "testTransform": test_meta,
    }


def save_combat_model(model: CombatModel, output_dir: object) -> Dict[str, str]:
    import numpy as np

    output = Path(str(output_dir))
    output.mkdir(parents=True, exist_ok=True)
    parameter_path = output / "combat_parameters.npz"
    arrays = {
        "grand_mean": np.asarray(model.grand_mean),
        "pooled_variance": np.asarray(model.pooled_variance),
    }
    for index, batch in enumerate(model.batches):
        arrays[f"gamma_{index}"] = np.asarray(model.gamma_star[batch])
        arrays[f"delta_{index}"] = np.asarray(model.delta_star[batch])
    np.savez_compressed(str(parameter_path), **arrays)
    summary = {
        "schema": "huangsir.radiomics.combat_model.v1",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "method": "parametric_empirical_bayes_combat",
        "featureNames": model.feature_names,
        "batches": model.batches,
        "batchSizes": model.batch_sizes,
        "gammaPriorMean": model.gamma_prior_mean,
        "gammaPriorVariance": model.gamma_prior_variance,
        "deltaPriorA": model.delta_prior_a,
        "deltaPriorB": model.delta_prior_b,
        "parametersPath": str(parameter_path),
    }
    summary_path = output / "combat_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"summaryPath": str(summary_path), "parametersPath": str(parameter_path)}
