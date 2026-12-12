from __future__ import annotations

import argparse
import json
import math
import stat
import warnings
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

from medradiomics.pipeline.core.harmonization import (
    detect_center_column,
    feature_columns_for_harmonization,
    fit_transform_combat,
    save_combat_model,
)
from medradiomics.pipeline.core.advanced_validation_evidence import (
    attach_contract_columns,
    build_prediction_contract,
    file_sha256,
)
from medradiomics.pipeline.core.manifest_output_binding import validate_manifest_output_binding
from medradiomics.pipeline.core.protocols import load_protocol_config
from medradiomics.pipeline.core.queue_match import (
    ID_COLUMN,
    PipelineInputError,
    resolve_manifest_survival_time_unit,
    validate_selected_survival_outcome,
)
from medradiomics.pipeline.core.safe_paths import UnsafePathError, inspect_path_no_reparse
from medradiomics.pipeline.step4_modeling_validation.research_analysis import (
    FOLD_PERCENTILE_RISK_DEFINITION,
    FOLD_PERCENTILE_RISK_SCALE,
    classification_outcome_candidates,
    classification_target_column,
    ensure_lifelines_formulaic_compatibility,
    figure_colors,
    fit_training_censoring_km,
    fit_penalized_cox,
    fold_percentile_risk,
    import_plotting,
    ipcw_landmark_weights,
    landmark_calibration_ipcw,
    load_modeling_table,
    plot_decision_curve,
    prepare_feature_matrix,
    read_json,
    resolve_binary_positive_class,
    stratified_holdout_indices,
    survival_outcome_columns,
)


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


ADVANCED_RERUN_ARTIFACT_ALLOWLIST = (
    "advanced_validation_summary.json",
    "oof_predictions.csv",
    "oof_risk_scores.csv",
    "fold_metrics.csv",
    "inner_search.csv",
    "selection_stability.csv",
    "selection_stability.png",
    "center_metrics.csv",
    "oof_roc_curve.png",
    "oof_km_curve.png",
    "fold_performance.png",
    "calibration_curve.csv",
    "calibration_curve.png",
    "decision_curve.csv",
    "decision_curve.png",
    "conformal_prediction.csv",
    "conformal_prediction.png",
    "advanced_classifier_bundle.pkl",
    "advanced_cox_bundle.pkl",
)
ADVANCED_HARMONIZATION_ARTIFACT_ALLOWLIST = (
    "combat_parameters.npz",
    "combat_summary.json",
)


def _clear_advanced_rerun_artifacts(advanced_dir: Path) -> None:
    """Remove only exact regular files owned by advanced validation.

    Validation is deliberately two-phase.  Every candidate and the complete
    harmonization directory are inspected before the first unlink, so a
    junction, nested directory, or unknown file cannot turn a rerun into a
    partial or cross-directory deletion.
    """

    files = []
    harmonization_dir = advanced_dir / "harmonization"
    try:
        directory_status = inspect_path_no_reparse(advanced_dir)
        if not stat.S_ISDIR(directory_status.st_mode):
            raise UnsafePathError("高级验证输出不是普通目录：%s" % advanced_dir)
        for relative_name in ADVANCED_RERUN_ARTIFACT_ALLOWLIST:
            path = advanced_dir / relative_name
            status = inspect_path_no_reparse(
                path,
                root_value=advanced_dir,
                allow_missing=True,
            )
            if status is None:
                continue
            if not stat.S_ISREG(status.st_mode):
                raise UnsafePathError("高级验证旧产物不是普通文件：%s" % path)
            files.append(path)

        harmonization_status = inspect_path_no_reparse(
            harmonization_dir,
            root_value=advanced_dir,
            allow_missing=True,
        )
        if harmonization_status is not None:
            if not stat.S_ISDIR(harmonization_status.st_mode):
                raise UnsafePathError("高级验证 harmonization 不是普通目录：%s" % harmonization_dir)
            expected = set(ADVANCED_HARMONIZATION_ARTIFACT_ALLOWLIST)
            for path in sorted(harmonization_dir.iterdir(), key=lambda item: str(item).casefold()):
                if path.name not in expected:
                    raise UnsafePathError(
                        "高级验证 harmonization 含未知文件，拒绝自动清理：%s" % path
                    )
                status = inspect_path_no_reparse(
                    path,
                    root_value=harmonization_dir,
                )
                if not stat.S_ISREG(status.st_mode):
                    raise UnsafePathError("高级验证 harmonization 产物不是普通文件：%s" % path)
                files.append(path)
    except (OSError, UnsafePathError) as exc:
        raise PipelineInputError("高级验证旧产物路径不安全，未执行清理：%s" % exc) from exc

    for path in files:
        try:
            path.unlink()
        except OSError as exc:
            raise PipelineInputError(
                "无法清理上一轮高级验证产物 %s：%s" % (path, exc)
            ) from exc
    if harmonization_dir.exists():
        try:
            harmonization_dir.rmdir()
        except OSError as exc:
            raise PipelineInputError(
                "无法移除已清空的高级验证 harmonization 目录：%s" % exc
            ) from exc


def _advanced_attempt_summary(
    protocol: Dict[str, object],
    advanced_dir: Path,
    status: str,
    reason: str = "",
) -> Dict[str, object]:
    summary = {
        "schema": "huangsir.radiomics.advanced_validation_summary.v1",
        "ok": False,
        "status": status,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "protocolId": protocol.get("id", ""),
        "protocolLabel": protocol.get("label", ""),
        "protocolCode": protocol.get("code", ""),
        "advancedValidationDir": str(advanced_dir),
        "conformal": {},
        "conformalPredictionPath": "",
    }
    if reason:
        summary["reason"] = reason
        summary["warnings"] = ["高级验证未完成：" + reason]
    return summary


def _persist_cleanup_failure_summary(
    advanced_dir: Path,
    protocol: Dict[str, object],
    reason: object,
) -> None:
    """Invalidate an old success receipt when safe cleanup cannot proceed.

    Unknown files are intentionally never deleted automatically, but their
    presence must not leave a previous ``completed`` summary authoritative for
    a newly requested rerun.  Only overwrite the fixed summary path after
    independently proving both the directory and existing summary are ordinary
    non-reparse objects.
    """

    summary_path = advanced_dir / "advanced_validation_summary.json"
    try:
        directory_status = inspect_path_no_reparse(advanced_dir)
        if not stat.S_ISDIR(directory_status.st_mode):
            return
        summary_status = inspect_path_no_reparse(
            summary_path,
            root_value=advanced_dir,
            allow_missing=True,
        )
        if summary_status is not None and not stat.S_ISREG(summary_status.st_mode):
            return
        write_json(
            summary_path,
            _advanced_attempt_summary(
                protocol,
                advanced_dir,
                "not_ready",
                reason="高级验证旧产物无法安全清理：%s" % reason,
            ),
        )
    except (OSError, UnsafePathError):
        # The original cleanup exception remains authoritative.  If even the
        # blocking receipt cannot be written safely, never follow a reparse
        # target or mask that root cause.
        return


def _protocol_payload(protocol_config: Dict[str, object]) -> Dict[str, object]:
    protocol = protocol_config.get("protocol", {})
    if not isinstance(protocol, dict) or not protocol:
        raise PipelineInputError("研究方案缺少 protocol 配置。")
    return protocol


def _fold_count(labels: Sequence[int], requested: int) -> int:
    counts = Counter(int(value) for value in labels)
    if not counts:
        return 0
    return max(2, min(int(requested), min(counts.values()))) if min(counts.values()) >= 2 else 0


def _screen_classification(X: pd.DataFrame, y, limit: int) -> List[str]:
    import numpy as np
    from sklearn.feature_selection import f_classif

    if X.shape[1] <= limit:
        return list(X.columns)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        scores, _ = f_classif(X.values, y)
    scores = np.nan_to_num(scores, nan=0.0, posinf=0.0, neginf=0.0)
    order = np.argsort(-scores)[:limit]
    return [str(X.columns[index]) for index in order]


def _screen_survival(X: pd.DataFrame, times, events, limit: int) -> List[str]:
    import numpy as np

    if X.shape[1] <= limit:
        return list(X.columns)
    time_values = np.asarray(times, dtype=float)
    event_values = np.asarray(events, dtype=float)
    time_rank = pd.Series(time_values).rank(pct=True).values
    proxy = event_values + (1.0 - time_rank)
    centered_proxy = proxy - float(np.mean(proxy))
    values = X.values.astype(float)
    centered = values - np.mean(values, axis=0, keepdims=True)
    numerator = np.abs(np.sum(centered * centered_proxy.reshape(-1, 1), axis=0))
    denominator = np.sqrt(np.sum(centered ** 2, axis=0) * np.sum(centered_proxy ** 2))
    scores = np.divide(numerator, denominator, out=np.zeros_like(numerator), where=denominator > 1e-12)
    order = np.argsort(-scores)[:limit]
    return [str(X.columns[index]) for index in order]


def _metric_auc(
    y_true,
    probabilities,
    class_count: int,
    positive_class_index: int = 1,
) -> float:
    import numpy as np
    from sklearn.metrics import roc_auc_score

    y = np.asarray(y_true, dtype=int)
    probabilities = np.asarray(probabilities, dtype=float)
    try:
        if class_count == 2:
            positive = (
                probabilities[:, int(positive_class_index)]
                if probabilities.ndim == 2
                else probabilities
            )
            binary_truth = (y == int(positive_class_index)).astype(int)
            return float(roc_auc_score(binary_truth, positive))
        return float(roc_auc_score(y, probabilities, multi_class="ovr", average="macro"))
    except ValueError:
        return float("nan")


def _metric_cindex(times, events, risks) -> float:
    try:
        ensure_lifelines_formulaic_compatibility()
        from lifelines.utils import concordance_index

        return float(concordance_index(times, -pd.Series(risks).values, events))
    except Exception:  # noqa: BLE001
        from medradiomics.pipeline.step4_modeling_validation.research_analysis import concordance_index_fast

        return float(concordance_index_fast(times, events, risks))


def _median_impute(train: pd.DataFrame, test: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    import numpy as np

    medians = train.median(numeric_only=True).fillna(0.0)
    train_result = train.fillna(medians).fillna(0.0).replace([np.inf, -np.inf], 0.0)
    test_result = test.fillna(medians).fillna(0.0).replace([np.inf, -np.inf], 0.0)
    return train_result.astype(float), test_result.astype(float), medians


def _standardize(train: pd.DataFrame, test: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    import numpy as np

    means = train.mean().fillna(0.0)
    stds = train.std(ddof=0).replace(0.0, 1.0).fillna(1.0)
    train_result = ((train - means) / stds).replace([np.inf, -np.inf], 0.0)
    test_result = ((test - means) / stds).replace([np.inf, -np.inf], 0.0)
    return train_result, test_result, means, stds


def _prepare_fold(
    X_train: pd.DataFrame,
    X_test: pd.DataFrame,
    batches_train: Optional[pd.Series],
    batches_test: Optional[pd.Series],
    harmonization: Dict[str, object],
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, object], Dict[str, object]]:
    train, test, medians = _median_impute(X_train, X_test)
    meta: Dict[str, object] = {
        "imputation": "training_median",
        "harmonization": {"status": "not_requested"},
    }
    combat_model = None
    if bool(harmonization.get("enabled", False)):
        if batches_train is None or batches_test is None or int(pd.Series(batches_train).nunique()) < 2:
            meta["harmonization"] = {
                "status": "skipped_no_multicenter_column",
                "note": "当前训练折没有至少两个中心，未执行 ComBat。",
            }
        else:
            selected = feature_columns_for_harmonization(
                train.columns,
                [str(item) for item in harmonization.get("featurePrefixes", [])],
            )
            if selected:
                train, test, combat_model, combat_meta = fit_transform_combat(
                    train,
                    test,
                    batches_train,
                    batches_test,
                    feature_columns=selected,
                )
                combat_meta["status"] = "applied"
                meta["harmonization"] = combat_meta
            else:
                meta["harmonization"] = {
                    "status": "skipped_no_matching_features",
                    "note": "未找到方案指定的特征前缀，未执行 ComBat。",
                }
    train, test, means, stds = _standardize(train, test)
    state = {
        "medians": medians,
        "means": means,
        "stds": stds,
        "combatModel": combat_model,
    }
    return train, test, state, meta


def _prepare_outer_fold_schema(
    table: pd.DataFrame,
    excluded: Iterable[str],
    train_index,
    fold_name: str,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Fit the feature schema without exposing the outer validation rows.

    ``prepare_feature_matrix`` decides which raw columns are usable, learns
    categorical levels, and removes constant/low-quality features.  All of
    those decisions are fitted on the outer training rows here; the returned
    matrix merely applies that frozen schema to every row so the caller can
    slice the matching outer train/test partitions.
    """

    matrix, metadata = prepare_feature_matrix(
        table,
        excluded=excluded,
        fit_indices=list(train_index),
    )
    record = {
        "fold": str(fold_name),
        "schemaFitScope": str(metadata.get("schemaFitScope", "training_only")),
        "trainingSamples": int(metadata.get("schemaFitSamples", len(train_index))),
        "candidateFeatures": int(len(matrix.columns)),
    }
    return matrix, {"record": record, "metadata": metadata}


def _inner_classification_choice(
    X: pd.DataFrame,
    y,
    batches: Optional[pd.Series],
    harmonization: Dict[str, object],
    inner_folds: int,
    seed: int,
    positive_class_index: int = 1,
) -> Tuple[Dict[str, object], pd.DataFrame]:
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold

    folds = _fold_count(y, inner_folds)
    feature_candidates = sorted(set([min(X.shape[1], value) for value in (12, 30, 60) if value > 0]))
    c_candidates = [0.03, 0.1, 0.3, 1.0, 3.0]
    if folds < 2:
        return {"featureCount": feature_candidates[0], "C": 0.3}, pd.DataFrame()
    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    rows = []
    for feature_count in feature_candidates:
        for c_value in c_candidates:
            scores = []
            for train_index, valid_index in splitter.split(X, y):
                inner_train, inner_valid, _, _ = _prepare_fold(
                    X.iloc[train_index],
                    X.iloc[valid_index],
                    batches.iloc[train_index] if batches is not None else None,
                    batches.iloc[valid_index] if batches is not None else None,
                    harmonization,
                )
                selected = _screen_classification(inner_train, np.asarray(y)[train_index], feature_count)
                model = LogisticRegression(
                    penalty="l1",
                    solver="liblinear",
                    C=float(c_value),
                    class_weight="balanced",
                    max_iter=3000,
                    random_state=seed,
                    multi_class="ovr",
                )
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    model.fit(inner_train[selected], np.asarray(y)[train_index])
                probabilities = model.predict_proba(inner_valid[selected])
                scores.append(
                    _metric_auc(
                        np.asarray(y)[valid_index],
                        probabilities,
                        len(model.classes_),
                        positive_class_index=positive_class_index,
                    )
                )
            finite = [score for score in scores if math.isfinite(score)]
            rows.append(
                {
                    "featureCount": int(feature_count),
                    "C": float(c_value),
                    "meanScore": float(sum(finite) / len(finite)) if finite else float("nan"),
                    "validFolds": int(len(finite)),
                }
            )
    table = pd.DataFrame(rows).sort_values(["meanScore", "featureCount"], ascending=[False, True], na_position="last")
    if table.empty or not math.isfinite(float(table.iloc[0]["meanScore"])):
        return {"featureCount": feature_candidates[0], "C": 0.3}, table
    best = table.iloc[0]
    return {"featureCount": int(best["featureCount"]), "C": float(best["C"])}, table


def _inner_survival_choice(
    X: pd.DataFrame,
    times,
    events,
    batches: Optional[pd.Series],
    harmonization: Dict[str, object],
    inner_folds: int,
    seed: int,
) -> Tuple[Dict[str, object], pd.DataFrame]:
    import numpy as np
    from sklearn.model_selection import StratifiedKFold

    folds = _fold_count(events, inner_folds)
    feature_candidates = sorted(set([min(X.shape[1], value) for value in (8, 16, 32) if value > 0]))
    penalty_candidates = [0.03, 0.1, 0.3, 1.0]
    if folds < 2:
        return {"featureCount": feature_candidates[0], "penalizer": 0.3}, pd.DataFrame()
    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    rows = []
    for feature_count in feature_candidates:
        for penalty in penalty_candidates:
            scores = []
            for train_index, valid_index in splitter.split(X, events):
                inner_train, inner_valid, _, _ = _prepare_fold(
                    X.iloc[train_index],
                    X.iloc[valid_index],
                    batches.iloc[train_index] if batches is not None else None,
                    batches.iloc[valid_index] if batches is not None else None,
                    harmonization,
                )
                selected = _screen_survival(
                    inner_train,
                    np.asarray(times)[train_index],
                    np.asarray(events)[train_index],
                    feature_count,
                )
                fit_frame = inner_train[selected].copy()
                fit_frame["__time"] = np.asarray(times)[train_index]
                fit_frame["__event"] = np.asarray(events)[train_index]
                try:
                    model, _ = fit_penalized_cox(fit_frame, "__time", "__event", [penalty])
                    risks = model.predict_partial_hazard(inner_valid[selected]).values.reshape(-1)
                    scores.append(_metric_cindex(np.asarray(times)[valid_index], np.asarray(events)[valid_index], risks))
                except PipelineInputError:
                    continue
            finite = [score for score in scores if math.isfinite(score)]
            rows.append(
                {
                    "featureCount": int(feature_count),
                    "penalizer": float(penalty),
                    "meanScore": float(sum(finite) / len(finite)) if finite else float("nan"),
                    "validFolds": int(len(finite)),
                }
            )
    table = pd.DataFrame(rows).sort_values(["meanScore", "featureCount"], ascending=[False, True], na_position="last")
    if table.empty or not math.isfinite(float(table.iloc[0]["meanScore"])):
        return {"featureCount": feature_candidates[0], "penalizer": 0.3}, table
    best = table.iloc[0]
    return {"featureCount": int(best["featureCount"]), "penalizer": float(best["penalizer"])}, table


def _external_center_split(labels, batches: pd.Series, task: str) -> Optional[Tuple[object, object, str]]:
    """Create a center holdout from one supplied cohort table.

    Despite the historical configuration name, this is internal-external
    validation (leave-one-center-out from the same data source), not independent
    external validation.  Keep the helper name for configuration compatibility,
    but never label its outputs as an independent external cohort.
    """
    import numpy as np

    candidates = []
    values = batches.astype(str)
    for center, count in values.value_counts().items():
        test = np.flatnonzero(values.values == center)
        train = np.flatnonzero(values.values != center)
        if len(test) < 8 or len(train) < 12:
            continue
        test_labels = np.asarray(labels)[test]
        train_labels = np.asarray(labels)[train]
        if len(set(test_labels.tolist())) < 2 or len(set(train_labels.tolist())) < 2:
            continue
        candidates.append((len(test), train, test, str(center)))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[3]))
    _, train, test, center = candidates[0]
    return train, test, center


def _outer_splits(
    labels,
    mode: str,
    outer_folds: int,
    repeats: int,
    seed: int,
    batches: Optional[pd.Series],
) -> Tuple[List[Tuple[object, object, str]], str, List[str]]:
    import numpy as np
    from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold

    labels_array = np.asarray(labels, dtype=int)
    warnings_list: List[str] = []
    if mode == "external_center" and batches is not None:
        split = _external_center_split(labels_array, batches, "classification")
        if split is not None:
            train, test, center = split
            warnings_list.append(
                "该中心留出集来自同一份 clinic 数据，只属于内部-外部（按中心留出）验证，不能解释为独立外部验证。"
            )
            return [(train, test, f"center-holdout:{center}")], "internal_external_center", warnings_list
        warnings_list.append("没有找到同时满足样本量与结局分布要求的中心留出集，已降级为重复嵌套交叉验证。")
        mode = "repeated_nested_cv"
    elif mode == "external_center":
        warnings_list.append("没有识别到中心列，按中心内部-外部验证方案已降级为重复嵌套交叉验证。")
        mode = "repeated_nested_cv"

    folds = _fold_count(labels_array, outer_folds)
    if mode == "adaptive_holdout" and len(labels_array) >= 40 and min(Counter(labels_array).values()) >= 10:
        split, reason = stratified_holdout_indices(
            labels_array,
            test_fraction=0.25,
            random_state=seed,
            minimum_training_per_class=2,
        )
        if split is not None:
            train, test = split
            return [(train, test, "holdout")], "stratified_holdout", warnings_list
        warnings_list.append("自适应分层留出容量检查未通过：%s" % reason)
    if mode == "adaptive_holdout":
        warnings_list.append("样本量不足以稳定留出验证，自动改用分层交叉验证生成 OOF 预测。")
        mode = "repeated_nested_cv"
        repeats = 1
        folds = min(3, folds) if folds >= 2 else folds
    if folds < 2:
        raise PipelineInputError("结局最小类别/事件数不足 2，无法执行高级验证。")
    if repeats > 1:
        splitter = RepeatedStratifiedKFold(n_splits=folds, n_repeats=repeats, random_state=seed)
    else:
        splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    splits = [(train, test, f"fold-{index:02d}") for index, (train, test) in enumerate(splitter.split(np.zeros(len(labels_array)), labels_array), 1)]
    return splits, "repeated_nested_cv" if repeats > 1 else "nested_cv", warnings_list


def _bootstrap_ci(metric_fn, arrays: Sequence[object], iterations: int, seed: int) -> Dict[str, object]:
    import numpy as np

    n = len(arrays[0]) if arrays else 0
    if n < 4:
        return {"estimate": None, "lower95": None, "upper95": None, "iterations": 0}
    rng = np.random.RandomState(seed)
    scores = []
    for _ in range(max(50, int(iterations))):
        index = rng.randint(0, n, size=n)
        sampled = [np.asarray(array)[index] for array in arrays]
        try:
            score = float(metric_fn(*sampled))
        except (ValueError, ZeroDivisionError):
            continue
        if math.isfinite(score):
            scores.append(score)
    if not scores:
        return {"estimate": None, "lower95": None, "upper95": None, "iterations": 0}
    return {
        "estimate": float(metric_fn(*[np.asarray(array) for array in arrays])),
        "lower95": float(np.percentile(scores, 2.5)),
        "upper95": float(np.percentile(scores, 97.5)),
        "iterations": int(len(scores)),
    }


def _plot_fold_metrics(
    folds: pd.DataFrame,
    metric_column: str,
    output_path: Path,
    colors: Sequence[str],
    evaluation_mode: str = "",
) -> None:
    if folds.empty or metric_column not in folds.columns:
        return
    data = folds[pd.to_numeric(folds[metric_column], errors="coerce").notna()].copy()
    if data.empty:
        return
    data[metric_column] = pd.to_numeric(data[metric_column], errors="coerce")
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(7.2, max(3.5, 0.34 * len(data) + 1.4)), dpi=180)
    y = list(range(len(data)))
    ax.scatter(data[metric_column], y, color=colors[0], s=45, zorder=3)
    ax.axvline(float(data[metric_column].mean()), color=colors[4], linestyle="--", linewidth=1.5, label="mean")
    ax.set_yticks(y)
    ax.set_yticklabels(data["fold"].astype(str).tolist(), fontsize=8)
    ax.set_xlim(-0.02, 1.04)
    ax.set_xlabel(metric_column)
    ax.set_title(
        "Held-out validation performance"
        if str(evaluation_mode) == "stratified_holdout"
        else "Validation fold performance"
    )
    ax.grid(axis="x", color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _plot_classification_oof(
    y,
    probabilities,
    class_labels: Sequence[str],
    output_path: Path,
    colors: Sequence[str],
    evaluation_mode: str = "",
    positive_class_index: int = 1,
) -> None:
    import numpy as np
    from sklearn.metrics import roc_curve, roc_auc_score

    y_values = np.asarray(y, dtype=int)
    probabilities = np.asarray(probabilities, dtype=float)
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(6.4, 5.0), dpi=180)
    if probabilities.shape[1] == 2:
        binary_truth = (y_values == int(positive_class_index)).astype(int)
        positive_probability = probabilities[:, int(positive_class_index)]
        fpr, tpr, _ = roc_curve(binary_truth, positive_probability)
        auc = roc_auc_score(binary_truth, positive_probability)
        cohort_label = "Holdout" if str(evaluation_mode) == "stratified_holdout" else "OOF"
        ax.plot(fpr, tpr, color=colors[0], linewidth=2.4, label=f"{cohort_label} AUC = {auc:.3f}")
    else:
        for class_index, label in enumerate(class_labels):
            binary = (y_values == class_index).astype(int)
            if len(set(binary.tolist())) < 2:
                continue
            fpr, tpr, _ = roc_curve(binary, probabilities[:, class_index])
            auc = roc_auc_score(binary, probabilities[:, class_index])
            ax.plot(fpr, tpr, color=colors[class_index % len(colors)], linewidth=2.0, label=f"{label}: {auc:.3f}")
    ax.plot([0, 1], [0, 1], color="#A8AAA5", linestyle="--", linewidth=1.1)
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_title(
        "Held-out validation ROC"
        if str(evaluation_mode) == "stratified_holdout"
        else "Out-of-fold ROC"
    )
    ax.grid(color="#E9E4DA", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _plot_survival_oof(
    times,
    events,
    risks,
    output_path: Path,
    colors: Sequence[str],
    evaluation_mode: str = "",
    time_unit: str = "",
) -> None:
    import numpy as np

    ensure_lifelines_formulaic_compatibility()
    from lifelines import KaplanMeierFitter
    from lifelines.statistics import logrank_test

    cutoff = float(np.median(risks))
    groups = np.where(np.asarray(risks) >= cutoff, "High", "Low")
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(6.4, 5.0), dpi=180)
    for group, color in (("Low", colors[0]), ("High", colors[4])):
        mask = groups == group
        if int(mask.sum()) == 0:
            continue
        fitter = KaplanMeierFitter(label=f"{group} risk")
        fitter.fit(pd.Series(times).values[mask], event_observed=pd.Series(events).values[mask])
        fitter.plot_survival_function(ax=ax, ci_show=True, color=color, linewidth=2.2)
    low = groups == "Low"
    high = groups == "High"
    p_value = None
    if low.any() and high.any():
        result = logrank_test(
            pd.Series(times).values[low],
            pd.Series(times).values[high],
            event_observed_A=pd.Series(events).values[low],
            event_observed_B=pd.Series(events).values[high],
        )
        p_value = float(result.p_value)
    p_text = f"log-rank p={p_value:.3g}" if p_value is not None else "log-rank unavailable"
    unit = str(time_unit or "").strip()
    unit_label = unit if unit else "unit not declared"
    ax.set_xlabel("Time (%s)" % unit_label)
    ax.set_ylabel("Survival probability")
    title = (
        "Held-out risk stratification"
        if str(evaluation_mode) == "stratified_holdout"
        else "Out-of-fold risk stratification"
    )
    # Keep the significance annotation out of the legend and data area.  The
    # compatibility PDF renderer otherwise places it directly under the
    # top-right legend for small validation cohorts.
    ax.set_title("%s (time: %s)\n%s" % (title, unit_label, p_text))
    ax.grid(color="#E9E4DA", linewidth=0.8)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _evaluation_cohort(evaluation_mode: object) -> str:
    mode = str(evaluation_mode or "").strip()
    if mode == "stratified_holdout":
        return "held_out"
    if mode == "internal_external_center":
        return "internal_external_center_holdout"
    return "out_of_fold"


def _prediction_aggregation_contract(
    prediction_counts,
    evaluation_mode: object,
    fold_count: int,
) -> Dict[str, object]:
    """Describe and validate the patient-level aggregation used for evaluation.

    Repeated CV produces more than one out-of-sample prediction per patient.
    Those predictions are averaged only after every repeat has produced exactly
    one prediction for every evaluated patient.  An uneven count is a broken
    evaluation cohort, not a value that may be silently averaged.
    """

    import numpy as np

    counts = np.asarray(prediction_counts, dtype=int).reshape(-1)
    if len(counts) == 0 or (counts <= 0).any():
        raise PipelineInputError("高级验证缺少有效的逐患者预测次数。")
    unique_counts = sorted(set(int(value) for value in counts.tolist()))
    if len(unique_counts) != 1:
        raise PipelineInputError(
            "高级验证逐患者预测次数不一致（%s），禁止混合聚合。"
            % "、".join(str(value) for value in unique_counts)
        )
    repeat_count = int(unique_counts[0])
    mode = str(evaluation_mode or "").strip()
    if mode == "repeated_nested_cv" and repeat_count < 2:
        raise PipelineInputError("重复嵌套交叉验证没有为每位患者生成至少 2 次 OOF 预测。")
    if mode != "repeated_nested_cv" and repeat_count != 1:
        raise PipelineInputError(
            "非重复验证不应为同一患者生成多次评估预测（实际 %d 次）。" % repeat_count
        )
    folds = int(fold_count)
    if folds <= 0 or folds % repeat_count != 0:
        raise PipelineInputError("高级验证折数与逐患者预测次数不一致。")
    aggregation = (
        "patient_mean_across_repeats"
        if repeat_count > 1
        else "single_out_of_sample_prediction"
    )
    return {
        "aggregation": aggregation,
        "repeatCount": repeat_count,
        "foldCount": folds,
        "foldsPerRepeat": int(folds // repeat_count),
        "predictionCountRule": "each_patient_exactly_%d_out_of_sample_predictions"
        % repeat_count,
    }


def _survival_time_unit(manifest: Dict[str, object]) -> str:
    return resolve_manifest_survival_time_unit(manifest)


def _plot_classification_calibration(
    calibration: pd.DataFrame,
    output_path: Path,
    colors: Sequence[str],
    evaluation_cohort: str,
    positive_class: str,
) -> None:
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(5.8, 4.4), dpi=180)
    ax.plot([0, 1], [0, 1], color="#B8B6AF", linestyle="--", linewidth=1.2)
    ax.plot(
        calibration["meanPredictedProbability"],
        calibration["observedFrequency"],
        marker="o",
        color=colors[2],
        linewidth=2.2,
    )
    ax.set_xlabel("Predicted probability")
    ax.set_ylabel("Observed frequency")
    ax.set_title(
        "Calibration of P(%s) · %s"
        % (positive_class, evaluation_cohort.replace("_", "-"))
    )
    ax.grid(color="#E9E4DA", linewidth=0.8)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _classification_calibration_and_dca(
    prediction_table: pd.DataFrame,
    positive_class: str,
    evaluation_mode: str,
    output_dir: Path,
    colors: Sequence[str],
    prediction_contract: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Publish calibration and DCA from the exact advanced-evaluation rows."""

    import numpy as np
    from sklearn.calibration import calibration_curve

    required = {"target", "positiveClass", "probabilityPositive"}
    if not required.issubset(set(prediction_table.columns)):
        raise PipelineInputError("高级二分类预测表缺少显式正类校准/DCA 字段。")
    positive_values = prediction_table["positiveClass"].astype(str).str.strip()
    if (
        positive_values.empty
        or positive_values.nunique() != 1
        or positive_values.iloc[0] != str(positive_class).strip()
    ):
        raise PipelineInputError("高级二分类预测表的 positiveClass 与锁定正类不一致。")
    probabilities = pd.to_numeric(
        prediction_table["probabilityPositive"], errors="coerce"
    ).to_numpy(dtype=float)
    if (
        len(probabilities) != len(prediction_table)
        or not np.isfinite(probabilities).all()
        or ((probabilities < 0.0) | (probabilities > 1.0)).any()
    ):
        raise PipelineInputError("高级二分类正类概率缺失、越界或包含非有限值。")
    labels = (
        prediction_table["target"].astype(str).str.strip()
        == str(positive_class).strip()
    ).astype(int).to_numpy()
    if len(set(labels.tolist())) != 2:
        raise PipelineInputError("高级二分类评估队列没有同时包含正类和负类。")

    cohort = _evaluation_cohort(evaluation_mode)
    contract = prediction_contract or build_prediction_contract(
        output_dir,
        "classification",
        cohort,
        str(evaluation_mode),
        int(len(prediction_table)),
        positive_class=str(positive_class),
        aggregation=str(
            prediction_table.get("predictionAggregation", pd.Series([""])).iloc[0]
            or "single_out_of_sample_prediction"
        ),
        repeat_count=int(
            prediction_table.get("repeatCount", pd.Series([1])).iloc[0]
        ),
        fold_count=int(
            prediction_table.get("foldCount", pd.Series([1])).iloc[0]
        ),
        prediction_count_rule=str(
            prediction_table.get("predictionCountRule", pd.Series([""])).iloc[0]
        ),
    )
    observed, predicted = calibration_curve(
        labels,
        probabilities,
        n_bins=min(8, max(2, len(labels) // 8)),
        strategy="quantile",
    )
    calibration_path = output_dir / "calibration_curve.png"
    calibration_table = pd.DataFrame(
        {
            "meanPredictedProbability": predicted,
            "observedFrequency": observed,
            "positiveClass": [positive_class] * len(predicted),
            "evaluationCohort": [cohort] * len(predicted),
            "estimator": ["quantile_binned_observed_frequency"] * len(predicted),
            "predictionPath": [str(output_dir / "oof_predictions.csv")] * len(predicted),
        }
    )
    calibration_table = attach_contract_columns(calibration_table, contract)
    calibration_table.to_csv(
        calibration_path.with_suffix(".csv"), index=False, encoding="utf-8-sig"
    )
    _plot_classification_calibration(
        calibration_table,
        calibration_path,
        colors,
        cohort,
        positive_class,
    )
    dca_path = output_dir / "decision_curve.png"
    plot_decision_curve(
        labels,
        probabilities,
        dca_path,
        colors,
        curve_metadata={
            **contract,
            "positiveClass": positive_class,
            "evaluationCohort": cohort,
            "validationMode": str(evaluation_mode),
            "estimator": "binary_net_benefit",
            "predictionPath": str(output_dir / "oof_predictions.csv"),
        },
        title="Decision curve for P(%s) · %s"
        % (positive_class, cohort.replace("_", "-")),
    )
    calibration_csv_path = calibration_path.with_suffix(".csv")
    dca_csv_path = dca_path.with_suffix(".csv")
    common = {
        **contract,
        "status": "estimated",
        "evaluationCohort": cohort,
        "validationMode": str(evaluation_mode),
        "samples": int(len(prediction_table)),
        "positiveClass": positive_class,
        "predictionPath": str(output_dir / "oof_predictions.csv"),
    }
    return {
        "calibrationPath": str(calibration_path),
        "decisionCurvePath": str(dca_path),
        "calibration": dict(
            common,
            estimator="quantile_binned_observed_frequency",
            artifactPath=str(calibration_path),
            artifactSha256=file_sha256(calibration_path, output_dir),
            curveCsvPath=str(calibration_csv_path),
            curveCsvSha256=file_sha256(calibration_csv_path, output_dir),
        ),
        "decisionCurve": dict(
            common,
            estimator="binary_net_benefit",
            artifactPath=str(dca_path),
            artifactSha256=file_sha256(dca_path, output_dir),
            curveCsvPath=str(dca_csv_path),
            curveCsvSha256=file_sha256(dca_csv_path, output_dir),
        ),
    }


def _configured_survival_landmark(
    validation: Dict[str, object],
) -> Tuple[Optional[float], str]:
    configured = validation.get("landmarkHorizon")
    if configured in (None, ""):
        configured = validation.get("survivalLandmarkHorizon")
    if configured in (None, ""):
        return None, ""
    try:
        horizon = float(configured)
    except (TypeError, ValueError) as exc:
        raise PipelineInputError("预声明生存 landmarkHorizon 必须为有限正数。") from exc
    if not math.isfinite(horizon) or horizon <= 0:
        raise PipelineInputError("预声明生存 landmarkHorizon 必须为有限正数。")
    return horizon, "protocol_validation_landmarkHorizon"


def _survival_not_estimable(
    reason: str,
    cohort: str,
    horizon: Optional[float],
    horizon_source: str,
    time_unit: str,
) -> Dict[str, object]:
    common = {
        "status": "not_estimable",
        "reason": str(reason),
        "evaluationCohort": cohort,
        "horizon": horizon,
        "horizonSource": horizon_source,
        "timeUnit": time_unit,
        "censoringModelSource": "outer_training_fold",
    }
    return {
        "calibrationPath": "",
        "decisionCurvePath": "",
        "calibration": dict(common, estimator="landmark_calibration_ipcw"),
        "decisionCurve": dict(common, estimator="landmark_decision_curve_ipcw"),
    }


def _survival_calibration_and_dca(
    prediction_table: pd.DataFrame,
    evaluation_mode: str,
    horizon: Optional[float],
    horizon_source: str,
    time_unit: str,
    output_dir: Path,
    colors: Sequence[str],
    unavailable_reason: str = "",
    prediction_contract: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    import numpy as np

    cohort = _evaluation_cohort(evaluation_mode)
    if unavailable_reason or horizon is None:
        return _survival_not_estimable(
            unavailable_reason or "landmark_horizon_not_available",
            cohort,
            horizon,
            horizon_source,
            time_unit,
        )
    required = {"time", "event", "eventProbability", "landmarkLabel", "ipcwWeight"}
    if not required.issubset(set(prediction_table.columns)):
        return _survival_not_estimable(
            "cross_fitted_landmark_prediction_or_ipcw_evidence_missing",
            cohort,
            horizon,
            horizon_source,
            time_unit,
        )
    probabilities = pd.to_numeric(
        prediction_table["eventProbability"], errors="coerce"
    ).to_numpy(dtype=float)
    labels = pd.to_numeric(
        prediction_table["landmarkLabel"], errors="coerce"
    ).to_numpy(dtype=float)
    weights = pd.to_numeric(
        prediction_table["ipcwWeight"], errors="coerce"
    ).to_numpy(dtype=float)
    if (
        not np.isfinite(probabilities).all()
        or not np.isfinite(labels).all()
        or not np.isfinite(weights).all()
        or ((probabilities < 0.0) | (probabilities > 1.0)).any()
        or (weights < 0.0).any()
    ):
        return _survival_not_estimable(
            "cross_fitted_landmark_values_invalid",
            cohort,
            horizon,
            horizon_source,
            time_unit,
        )
    effective = weights > 0
    if int(effective.sum()) < 6:
        return _survival_not_estimable(
            "fewer_than_6_ipcw_effective_samples",
            cohort,
            horizon,
            horizon_source,
            time_unit,
        )
    labels_int = labels.astype(int)
    if len(set(labels_int[effective].tolist())) < 2:
        return _survival_not_estimable(
            "ipcw_effective_samples_do_not_include_both_classes",
            cohort,
            horizon,
            horizon_source,
            time_unit,
        )

    contract = prediction_contract or build_prediction_contract(
        output_dir,
        "survival",
        cohort,
        str(evaluation_mode),
        int(len(prediction_table)),
        horizon=float(horizon),
        time_unit=str(time_unit),
        censoring_model_source="outer_training_fold",
        aggregation=str(
            prediction_table.get("predictionAggregation", pd.Series([""])).iloc[0]
            or "single_out_of_sample_prediction"
        ),
        repeat_count=int(
            prediction_table.get("repeatCount", pd.Series([1])).iloc[0]
        ),
        fold_count=int(
            prediction_table.get("foldCount", pd.Series([1])).iloc[0]
        ),
        prediction_count_rule=str(
            prediction_table.get("predictionCountRule", pd.Series([""])).iloc[0]
        ),
    )
    grouped = landmark_calibration_ipcw(
        probabilities,
        labels_int,
        weights,
        float(horizon),
        cohort,
    )
    grouped["timeUnit"] = time_unit
    grouped["horizonSource"] = horizon_source
    grouped["censoringModelSource"] = "outer_training_fold"
    grouped["predictionPath"] = str(output_dir / "oof_risk_scores.csv")
    grouped = attach_contract_columns(grouped, contract)
    calibration_path = output_dir / "calibration_curve.png"
    grouped.to_csv(
        calibration_path.with_suffix(".csv"), index=False, encoding="utf-8-sig"
    )
    unit_label = time_unit or "unit not declared"
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(5.8, 4.4), dpi=180)
    ax.plot([0, 1], [0, 1], color="#B8B6AF", linestyle="--", linewidth=1.2)
    ax.plot(
        grouped["predicted"],
        grouped["observed"],
        marker="o",
        color=colors[2],
        linewidth=2.2,
    )
    ax.set_xlabel("Predicted event probability at t=%.3g %s" % (horizon, unit_label))
    ax.set_ylabel("IPCW observed event frequency")
    ax.set_title(
        "IPCW landmark calibration (t=%.3g %s) · %s"
        % (horizon, unit_label, cohort.replace("_", "-"))
    )
    ax.grid(color="#E9E4DA", linewidth=0.8)
    fig.tight_layout()
    fig.savefig(calibration_path, bbox_inches="tight")
    plt.close(fig)

    dca_path = output_dir / "decision_curve.png"
    plot_decision_curve(
        labels_int,
        probabilities,
        dca_path,
        colors,
        sample_weight=weights,
        normalization_count=len(labels_int),
        curve_metadata={
            **contract,
            "horizon": float(horizon),
            "timeUnit": time_unit,
            "horizonSource": horizon_source,
            "estimator": "landmark_decision_curve_ipcw",
            "censoringModelSource": "outer_training_fold",
            "evaluationCohort": cohort,
            "effectiveSamples": int(effective.sum()),
            "totalWeight": float(weights.sum()),
            "predictionPath": str(output_dir / "oof_risk_scores.csv"),
        },
        title="IPCW landmark decision curve (t=%.3g %s) · %s"
        % (horizon, unit_label, cohort.replace("_", "-")),
    )
    calibration_csv_path = calibration_path.with_suffix(".csv")
    dca_csv_path = dca_path.with_suffix(".csv")
    common = {
        **contract,
        "status": "estimated",
        "evaluationCohort": cohort,
        "validationMode": str(evaluation_mode),
        "samples": int(len(prediction_table)),
        "effectiveSamples": int(effective.sum()),
        "horizon": float(horizon),
        "horizonSource": horizon_source,
        "timeUnit": time_unit,
        "censoringModel": "kaplan_meier",
        "censoringModelSource": "outer_training_fold",
        "predictionPath": str(output_dir / "oof_risk_scores.csv"),
    }
    return {
        "calibrationPath": str(calibration_path),
        "decisionCurvePath": str(dca_path),
        "calibration": dict(
            common,
            estimator="landmark_calibration_ipcw",
            artifactPath=str(calibration_path),
            artifactSha256=file_sha256(calibration_path, output_dir),
            curveCsvPath=str(calibration_csv_path),
            curveCsvSha256=file_sha256(calibration_csv_path, output_dir),
            calibrationBins=int(len(grouped)),
        ),
        "decisionCurve": dict(
            common,
            estimator="landmark_decision_curve_ipcw",
            artifactPath=str(dca_path),
            artifactSha256=file_sha256(dca_path, output_dir),
            curveCsvPath=str(dca_csv_path),
            curveCsvSha256=file_sha256(dca_csv_path, output_dir),
            normalization="evaluation_cohort_n",
        ),
    }


def _classification_validation(
    table: pd.DataFrame,
    manifest: Dict[str, object],
    excluded: Iterable[str],
    center_column: Optional[str],
    validation: Dict[str, object],
    output_dir: Path,
    colors: Sequence[str],
    analysis_config: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    import joblib
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import LabelEncoder

    target_column = classification_target_column(manifest, table)
    valid = table[target_column].notna() & (table[target_column].astype(str).str.strip() != "")
    table = table.loc[valid].reset_index(drop=True)
    encoder = LabelEncoder()
    y = encoder.fit_transform(table[target_column].astype(str).str.strip())
    if len(encoder.classes_) < 2:
        raise PipelineInputError("高级分类验证至少需要两个类别。")
    classes = [str(item) for item in encoder.classes_]
    positive_class = ""
    positive_class_source = "not_applicable_multiclass"
    positive_class_index = 1
    if len(classes) == 2:
        positive_class, positive_class_source = resolve_binary_positive_class(
            manifest,
            classes,
            analysis_config=analysis_config,
            validation_config=validation,
        )
        positive_class_index = classes.index(positive_class)
    batches = table[center_column].astype(str).reset_index(drop=True) if center_column else None
    mode = str(validation.get("mode", "adaptive_holdout"))
    seed = int(validation.get("randomSeed", 202607))
    splits, effective_mode, validation_warnings = _outer_splits(
        y,
        mode,
        int(validation.get("outerFolds", 5)),
        int(validation.get("repeats", 1)),
        seed,
        batches,
    )
    harmonization = validation.get("harmonization", {}) if isinstance(validation.get("harmonization", {}), dict) else {}
    probability_sum = np.zeros((len(table), len(encoder.classes_)), dtype=float)
    probability_count = np.zeros(len(table), dtype=int)
    fold_rows = []
    inner_rows = []
    selected_frequency: Counter = Counter()
    fold_harmonization = []
    fold_schemas = []
    last_bundle = None
    for fold_index, (train_index, test_index, fold_name) in enumerate(splits, 1):
        fold_matrix, schema_payload = _prepare_outer_fold_schema(
            table,
            excluded,
            train_index,
            fold_name,
        )
        schema_record = schema_payload["record"]
        schema_metadata = schema_payload["metadata"]
        candidate_columns = [str(column) for column in fold_matrix.columns]
        X_train = fold_matrix.iloc[train_index]
        X_test = fold_matrix.iloc[test_index]
        batch_train = batches.iloc[train_index].reset_index(drop=True) if batches is not None else None
        batch_test = batches.iloc[test_index].reset_index(drop=True) if batches is not None else None
        choice, inner_table = _inner_classification_choice(
            X_train.reset_index(drop=True),
            y[train_index],
            batch_train,
            harmonization,
            int(validation.get("innerFolds", 3)),
            seed + fold_index,
            positive_class_index=positive_class_index,
        )
        if not inner_table.empty:
            inner_table.insert(0, "outerFold", fold_name)
            inner_rows.append(inner_table)
        train_ready, test_ready, state, prep_meta = _prepare_fold(
            X_train,
            X_test,
            batches.iloc[train_index] if batches is not None else None,
            batches.iloc[test_index] if batches is not None else None,
            harmonization,
        )
        selected = _screen_classification(train_ready, y[train_index], int(choice["featureCount"]))
        selected_frequency.update(selected)
        model = LogisticRegression(
            penalty="l1",
            solver="liblinear",
            C=float(choice["C"]),
            class_weight="balanced",
            max_iter=3000,
            random_state=seed + fold_index,
            multi_class="ovr",
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model.fit(train_ready[selected], y[train_index])
        local_probabilities = model.predict_proba(test_ready[selected])
        aligned = np.zeros((len(test_index), len(encoder.classes_)), dtype=float)
        for local_index, class_value in enumerate(model.classes_):
            aligned[:, int(class_value)] = local_probabilities[:, local_index]
        probability_sum[test_index] += aligned
        probability_count[test_index] += 1
        fold_auc = _metric_auc(
            y[test_index],
            aligned,
            len(encoder.classes_),
            positive_class_index=positive_class_index,
        )
        fold_rows.append(
            {
                "fold": fold_name,
                "trainSamples": int(len(train_index)),
                "validationSamples": int(len(test_index)),
                "auc": fold_auc,
                "featureCount": int(len(selected)),
                "C": float(choice["C"]),
                "harmonization": str((prep_meta.get("harmonization", {}) or {}).get("status", "not_requested")),
                "schemaFitScope": schema_record["schemaFitScope"],
                "schemaTrainingSamples": schema_record["trainingSamples"],
                "candidateFeatures": schema_record["candidateFeatures"],
            }
        )
        fold_harmonization.append({"fold": fold_name, **(prep_meta.get("harmonization", {}) or {})})
        fold_schemas.append(schema_record)
        last_bundle = {
            "model": model,
            "selectedFeatures": selected,
            "candidateFeatureColumns": candidate_columns,
            "outerFoldSchema": schema_record,
            "featureSchemaMetadata": schema_metadata,
            "preprocessing": state,
            "choice": choice,
        }

    valid_oof = probability_count > 0
    if int(valid_oof.sum()) < 4:
        raise PipelineInputError("高级分类验证未生成足够的 OOF/外部预测。")
    aggregation_contract = _prediction_aggregation_contract(
        probability_count[valid_oof],
        effective_mode,
        len(splits),
    )
    probabilities = probability_sum[valid_oof] / probability_count[valid_oof].reshape(-1, 1)
    y_valid = y[valid_oof]
    overall_auc = _metric_auc(
        y_valid,
        probabilities,
        len(encoder.classes_),
        positive_class_index=positive_class_index,
    )
    bootstrap = _bootstrap_ci(
        lambda truth, probs: _metric_auc(
            truth,
            probs,
            len(encoder.classes_),
            positive_class_index=positive_class_index,
        ),
        [y_valid, probabilities],
        int(validation.get("bootstrapIterations", 500)),
        seed,
    )
    prediction_table = pd.DataFrame(
        {
            ID_COLUMN: table.loc[valid_oof, ID_COLUMN].values,
            "target": table.loc[valid_oof, target_column].astype(str).values,
            "targetEncoded": y_valid,
            "predictionCount": probability_count[valid_oof],
            "predictedClass": encoder.inverse_transform(np.argmax(probabilities, axis=1)),
        }
    )
    for class_index, label in enumerate(encoder.classes_):
        prediction_table[f"probability__{label}"] = probabilities[:, class_index]
    if len(classes) == 2:
        prediction_table["positiveClass"] = positive_class
        prediction_table["probabilityPositive"] = probabilities[:, positive_class_index]
    cohort = _evaluation_cohort(effective_mode)
    prediction_table["evaluationCohort"] = cohort
    prediction_table["validationMode"] = str(effective_mode)
    prediction_table["predictionAggregation"] = aggregation_contract["aggregation"]
    prediction_table["repeatCount"] = aggregation_contract["repeatCount"]
    prediction_table["foldCount"] = aggregation_contract["foldCount"]
    prediction_table["predictionCountRule"] = aggregation_contract["predictionCountRule"]
    if center_column:
        prediction_table["center"] = table.loc[valid_oof, center_column].astype(str).values
    prediction_path = output_dir / "oof_predictions.csv"
    prediction_table.to_csv(prediction_path, index=False, encoding="utf-8-sig")
    if len(classes) == 2:
        prediction_contract = build_prediction_contract(
            output_dir,
            "classification",
            cohort,
            str(effective_mode),
            int(len(prediction_table)),
            positive_class=positive_class,
            aggregation=str(aggregation_contract["aggregation"]),
            repeat_count=int(aggregation_contract["repeatCount"]),
            fold_count=int(aggregation_contract["foldCount"]),
            prediction_count_rule=str(aggregation_contract["predictionCountRule"]),
        )
        probability_evidence = _classification_calibration_and_dca(
            prediction_table,
            positive_class,
            effective_mode,
            output_dir,
            colors,
            prediction_contract=prediction_contract,
        )
    else:
        prediction_contract = {}
        probability_evidence = {
            "calibrationPath": "",
            "decisionCurvePath": "",
            "calibration": {
                "status": "not_applicable",
                "reason": "binary_positive_class_required",
                "estimator": "quantile_binned_observed_frequency",
                "evaluationCohort": cohort,
            },
            "decisionCurve": {
                "status": "not_applicable",
                "reason": "binary_positive_class_required",
                "estimator": "binary_net_benefit",
                "evaluationCohort": cohort,
            },
        }
    fold_table = pd.DataFrame(fold_rows)
    fold_path = output_dir / "fold_metrics.csv"
    fold_table.to_csv(fold_path, index=False, encoding="utf-8-sig")
    inner_table_all = pd.concat(inner_rows, ignore_index=True) if inner_rows else pd.DataFrame()
    inner_path = output_dir / "inner_search.csv"
    inner_table_all.to_csv(inner_path, index=False, encoding="utf-8-sig")
    selected_table = pd.DataFrame(
        [{"feature": feature, "selectedFolds": count, "frequency": count / max(1, len(splits))} for feature, count in selected_frequency.most_common()]
    )
    selected_path = output_dir / "selection_stability.csv"
    selected_table.to_csv(selected_path, index=False, encoding="utf-8-sig")
    roc_path = output_dir / "oof_roc_curve.png"
    _plot_classification_oof(
        y_valid,
        probabilities,
        [str(item) for item in encoder.classes_],
        roc_path,
        colors,
        evaluation_mode=effective_mode,
        positive_class_index=positive_class_index,
    )
    fold_plot_path = output_dir / "fold_performance.png"
    _plot_fold_metrics(fold_table, "auc", fold_plot_path, colors, evaluation_mode=effective_mode)
    model_path = output_dir / "advanced_classifier_bundle.pkl"
    if last_bundle is not None:
        last_bundle.update(
            {
                "schema": "huangsir.radiomics.advanced_classifier.v1",
                "classes": encoder.classes_.tolist(),
                "positiveClass": positive_class if len(classes) == 2 else "",
                "positiveClassIndex": positive_class_index if len(classes) == 2 else None,
                "positiveClassSource": positive_class_source,
                "note": "该文件保存最后一个外层折模型；正式部署模型仍以 analysis/classifier.pkl 为准。",
            }
        )
        joblib.dump(last_bundle, model_path)
    center_metrics = []
    if center_column and "center" in prediction_table.columns:
        for center, group in prediction_table.groupby("center"):
            group_indices = group.index.to_numpy()
            score = _metric_auc(
                group["targetEncoded"].values,
                probabilities[group_indices],
                len(encoder.classes_),
                positive_class_index=positive_class_index,
            )
            center_metrics.append({"center": str(center), "samples": int(len(group)), "auc": score})
    center_path = output_dir / "center_metrics.csv"
    pd.DataFrame(center_metrics).to_csv(center_path, index=False, encoding="utf-8-sig")
    return {
        "task": "classification",
        "targetColumn": target_column,
        "classes": classes,
        "positiveClass": positive_class if len(classes) == 2 else None,
        "positiveClassIndex": positive_class_index if len(classes) == 2 else None,
        "positiveClassSource": positive_class_source,
        "samples": int(len(table)),
        "validationSamples": int(valid_oof.sum()),
        "validationMode": effective_mode,
        "folds": int(len(splits)),
        "predictionAggregation": aggregation_contract,
        "predictionEvidence": prediction_contract,
        "auc": overall_auc,
        "bootstrap95CI": bootstrap,
        "warnings": validation_warnings,
        "evaluationPreprocessing": "outer_fold_local",
        "outerFoldSchemas": fold_schemas,
        "harmonizationFolds": fold_harmonization,
        "predictionPath": str(prediction_path),
        "foldMetricsPath": str(fold_path),
        "innerSearchPath": str(inner_path),
        "selectionStabilityPath": str(selected_path),
        "centerMetricsPath": str(center_path),
        "rocPath": str(roc_path),
        "foldPerformancePath": str(fold_plot_path),
        "modelBundlePath": str(model_path) if model_path.exists() else "",
        **probability_evidence,
    }


def _survival_validation(
    table: pd.DataFrame,
    manifest: Dict[str, object],
    excluded: Iterable[str],
    center_column: Optional[str],
    validation: Dict[str, object],
    output_dir: Path,
    colors: Sequence[str],
) -> Dict[str, object]:
    import joblib
    import numpy as np

    table = table.copy()
    schema = manifest.get("clinicalSchema", {})
    time_column, event_column, validated_time, validated_event = (
        validate_selected_survival_outcome(table, schema)
    )
    table[time_column] = validated_time
    table[event_column] = validated_event
    valid = table[time_column].notna() & table[event_column].notna() & (table[time_column] > 0)
    table = table.loc[valid].reset_index(drop=True)
    times = table[time_column].astype(float).values
    events = table[event_column].astype(int).values
    if int(events.sum()) < 2 or int((events == 0).sum()) < 2:
        raise PipelineInputError("高级生存验证至少需要 2 个事件和 2 个删失样本。")
    batches = table[center_column].astype(str).reset_index(drop=True) if center_column else None
    mode = str(validation.get("mode", "adaptive_holdout"))
    seed = int(validation.get("randomSeed", 202607))
    splits, effective_mode, validation_warnings = _outer_splits(
        events,
        mode,
        int(validation.get("outerFolds", 5)),
        int(validation.get("repeats", 1)),
        seed,
        batches,
    )
    time_unit = _survival_time_unit(manifest)
    landmark_horizon, landmark_horizon_source = _configured_survival_landmark(
        validation
    )
    landmark_unavailable_reason = ""
    if landmark_horizon is None:
        if len(splits) == 1:
            landmark_training_index = splits[0][0]
            training_event_times = times[landmark_training_index][
                events[landmark_training_index] > 0
            ]
            if len(training_event_times) >= 2:
                landmark_horizon = float(np.median(training_event_times))
                landmark_horizon_source = "outer_training_event_time_median"
            else:
                landmark_unavailable_reason = "fewer_than_2_outer_training_events"
        else:
            landmark_unavailable_reason = (
                "cross_validated_survival_calibration_requires_"
                "predeclared_landmarkHorizon"
            )
    harmonization = validation.get("harmonization", {}) if isinstance(validation.get("harmonization", {}), dict) else {}
    risk_sum = np.zeros(len(table), dtype=float)
    raw_risk_sum = np.zeros(len(table), dtype=float)
    risk_count = np.zeros(len(table), dtype=int)
    fold_rows = []
    inner_rows = []
    selected_frequency: Counter = Counter()
    fold_harmonization = []
    fold_schemas = []
    last_bundle = None
    landmark_probability_sum = np.zeros(len(table), dtype=float)
    landmark_weight_sum = np.zeros(len(table), dtype=float)
    landmark_label_sum = np.zeros(len(table), dtype=float)
    landmark_prediction_count = np.zeros(len(table), dtype=int)
    landmark_fold_diagnostics = []
    for fold_index, (train_index, test_index, fold_name) in enumerate(splits, 1):
        fold_matrix, schema_payload = _prepare_outer_fold_schema(
            table,
            excluded,
            train_index,
            fold_name,
        )
        schema_record = schema_payload["record"]
        schema_metadata = schema_payload["metadata"]
        candidate_columns = [str(column) for column in fold_matrix.columns]
        X_train = fold_matrix.iloc[train_index]
        X_test = fold_matrix.iloc[test_index]
        batch_train = batches.iloc[train_index].reset_index(drop=True) if batches is not None else None
        choice, inner_table = _inner_survival_choice(
            X_train.reset_index(drop=True),
            times[train_index],
            events[train_index],
            batch_train,
            harmonization,
            int(validation.get("innerFolds", 3)),
            seed + fold_index,
        )
        if not inner_table.empty:
            inner_table.insert(0, "outerFold", fold_name)
            inner_rows.append(inner_table)
        train_ready, test_ready, state, prep_meta = _prepare_fold(
            X_train,
            X_test,
            batches.iloc[train_index] if batches is not None else None,
            batches.iloc[test_index] if batches is not None else None,
            harmonization,
        )
        selected = _screen_survival(train_ready, times[train_index], events[train_index], int(choice["featureCount"]))
        selected_frequency.update(selected)
        fit_frame = train_ready[selected].copy()
        fit_frame["__time"] = times[train_index]
        fit_frame["__event"] = events[train_index]
        model, effective_penalty = fit_penalized_cox(fit_frame, "__time", "__event", [float(choice["penalizer"]), 0.3, 1.0, 3.0])
        raw_risks = model.predict_partial_hazard(test_ready[selected]).values.reshape(-1)
        risks = fold_percentile_risk(raw_risks)
        risk_sum[test_index] += risks
        raw_risk_sum[test_index] += raw_risks
        risk_count[test_index] += 1
        if landmark_horizon is not None and not landmark_unavailable_reason:
            try:
                if not hasattr(model, "predict_survival_function"):
                    raise PipelineInputError(
                        "外层 Cox 模型不提供生存概率，不能把相对风险冒充校准概率。"
                    )
                survival_at_horizon = model.predict_survival_function(
                    test_ready[selected],
                    times=[float(landmark_horizon)],
                )
                event_probability = 1.0 - np.asarray(
                    survival_at_horizon.iloc[0].values,
                    dtype=float,
                ).reshape(-1)
                if (
                    len(event_probability) != len(test_index)
                    or not np.isfinite(event_probability).all()
                    or ((event_probability < -1e-8) | (event_probability > 1.0 + 1e-8)).any()
                ):
                    raise PipelineInputError(
                        "外层 Cox 在锁定 landmark 的事件概率无效。"
                    )
                event_probability = np.clip(event_probability, 0.0, 1.0)
                censoring_model = fit_training_censoring_km(
                    times[train_index],
                    events[train_index],
                )
                landmark_labels, landmark_weights, ipcw_metadata = (
                    ipcw_landmark_weights(
                        times[test_index],
                        events[test_index],
                        float(landmark_horizon),
                        censoring_model,
                    )
                )
                landmark_probability_sum[test_index] += event_probability
                landmark_weight_sum[test_index] += landmark_weights
                landmark_label_sum[test_index] += landmark_labels
                landmark_prediction_count[test_index] += 1
                landmark_fold_diagnostics.append(
                    {
                        "fold": fold_name,
                        "status": "estimated",
                        "horizon": float(landmark_horizon),
                        "horizonSource": landmark_horizon_source,
                        "censoringEstimator": censoring_model.get("estimator", ""),
                        "censoringModelSource": "outer_training_fold",
                        "trainingSamples": int(len(train_index)),
                        "evaluationSamples": int(len(test_index)),
                        "effectiveSamples": int(ipcw_metadata.get("effectiveSamples", 0)),
                        "excludedEarlyCensored": int(
                            ipcw_metadata.get("excludedEarlyCensored", 0)
                        ),
                    }
                )
            except Exception as exc:  # noqa: BLE001 - secondary metric fails closed
                landmark_unavailable_reason = (
                    "outer_fold_landmark_ipcw_not_estimable: %s" % exc
                )
        fold_cindex = _metric_cindex(times[test_index], events[test_index], risks)
        fold_rows.append(
            {
                "fold": fold_name,
                "trainSamples": int(len(train_index)),
                "validationSamples": int(len(test_index)),
                "events": int(events[test_index].sum()),
                "cIndex": fold_cindex,
                "riskScale": FOLD_PERCENTILE_RISK_SCALE,
                "featureCount": int(len(selected)),
                "penalizer": float(effective_penalty),
                "harmonization": str((prep_meta.get("harmonization", {}) or {}).get("status", "not_requested")),
                "schemaFitScope": schema_record["schemaFitScope"],
                "schemaTrainingSamples": schema_record["trainingSamples"],
                "candidateFeatures": schema_record["candidateFeatures"],
            }
        )
        fold_harmonization.append({"fold": fold_name, **(prep_meta.get("harmonization", {}) or {})})
        fold_schemas.append(schema_record)
        last_bundle = {
            "model": model,
            "selectedFeatures": selected,
            "candidateFeatureColumns": candidate_columns,
            "outerFoldSchema": schema_record,
            "featureSchemaMetadata": schema_metadata,
            "preprocessing": state,
            "choice": choice,
        }

    valid_oof = risk_count > 0
    if int(valid_oof.sum()) < 4:
        raise PipelineInputError("高级生存验证未生成足够的 OOF/外部风险预测。")
    aggregation_contract = _prediction_aggregation_contract(
        risk_count[valid_oof],
        effective_mode,
        len(splits),
    )
    risks = risk_sum[valid_oof] / risk_count[valid_oof]
    raw_risks_diagnostic = raw_risk_sum[valid_oof] / risk_count[valid_oof]
    valid_times = times[valid_oof]
    valid_events = events[valid_oof]
    c_index = _metric_cindex(valid_times, valid_events, risks)
    bootstrap = _bootstrap_ci(
        _metric_cindex,
        [valid_times, valid_events, risks],
        int(validation.get("bootstrapIterations", 500)),
        seed,
    )
    prediction_table = pd.DataFrame(
        {
            ID_COLUMN: table.loc[valid_oof, ID_COLUMN].values,
            "time": valid_times,
            "timeUnit": [time_unit] * int(valid_oof.sum()),
            "event": valid_events,
            "risk": risks,
            "riskScale": [FOLD_PERCENTILE_RISK_SCALE] * int(valid_oof.sum()),
            "rawPartialHazardMeanDiagnostic": raw_risks_diagnostic,
            "riskGroup": np.where(risks >= float(np.median(risks)), "High", "Low"),
            "predictionCount": risk_count[valid_oof],
        }
    )
    cohort = _evaluation_cohort(effective_mode)
    prediction_table["evaluationCohort"] = cohort
    prediction_table["validationMode"] = str(effective_mode)
    prediction_table["predictionAggregation"] = aggregation_contract["aggregation"]
    prediction_table["repeatCount"] = aggregation_contract["repeatCount"]
    prediction_table["foldCount"] = aggregation_contract["foldCount"]
    prediction_table["predictionCountRule"] = aggregation_contract["predictionCountRule"]
    if not landmark_unavailable_reason and landmark_horizon is not None:
        landmark_counts = landmark_prediction_count[valid_oof]
        if (
            (landmark_counts <= 0).any()
            or not np.array_equal(landmark_counts, risk_count[valid_oof])
        ):
            landmark_unavailable_reason = (
                "landmark_prediction_rows_do_not_match_primary_evaluation_cohort"
            )
        else:
            prediction_table["landmarkHorizon"] = float(landmark_horizon)
            prediction_table["eventProbability"] = (
                landmark_probability_sum[valid_oof] / landmark_counts
            )
            prediction_table["landmarkLabel"] = (
                landmark_label_sum[valid_oof] / landmark_counts
            ).round().astype(int)
            prediction_table["ipcwWeight"] = (
                landmark_weight_sum[valid_oof] / landmark_counts
            )
            prediction_table["censoringModelSource"] = "outer_training_fold"
    if center_column:
        prediction_table["center"] = table.loc[valid_oof, center_column].astype(str).values
    prediction_path = output_dir / "oof_risk_scores.csv"
    prediction_table.to_csv(prediction_path, index=False, encoding="utf-8-sig")
    if not landmark_unavailable_reason and landmark_horizon is not None:
        prediction_contract = build_prediction_contract(
            output_dir,
            "survival",
            cohort,
            str(effective_mode),
            int(len(prediction_table)),
            horizon=float(landmark_horizon),
            time_unit=str(time_unit),
            censoring_model_source="outer_training_fold",
            aggregation=str(aggregation_contract["aggregation"]),
            repeat_count=int(aggregation_contract["repeatCount"]),
            fold_count=int(aggregation_contract["foldCount"]),
            prediction_count_rule=str(aggregation_contract["predictionCountRule"]),
        )
    else:
        prediction_contract = {}
    landmark_evidence = _survival_calibration_and_dca(
        prediction_table,
        effective_mode,
        landmark_horizon,
        landmark_horizon_source,
        time_unit,
        output_dir,
        colors,
        unavailable_reason=landmark_unavailable_reason,
        prediction_contract=prediction_contract,
    )
    fold_table = pd.DataFrame(fold_rows)
    fold_path = output_dir / "fold_metrics.csv"
    fold_table.to_csv(fold_path, index=False, encoding="utf-8-sig")
    inner_table_all = pd.concat(inner_rows, ignore_index=True) if inner_rows else pd.DataFrame()
    inner_path = output_dir / "inner_search.csv"
    inner_table_all.to_csv(inner_path, index=False, encoding="utf-8-sig")
    selected_table = pd.DataFrame(
        [{"feature": feature, "selectedFolds": count, "frequency": count / max(1, len(splits))} for feature, count in selected_frequency.most_common()]
    )
    selected_path = output_dir / "selection_stability.csv"
    selected_table.to_csv(selected_path, index=False, encoding="utf-8-sig")
    km_path = output_dir / "oof_km_curve.png"
    _plot_survival_oof(
        valid_times,
        valid_events,
        risks,
        km_path,
        colors,
        evaluation_mode=effective_mode,
        time_unit=time_unit,
    )
    fold_plot_path = output_dir / "fold_performance.png"
    _plot_fold_metrics(fold_table, "cIndex", fold_plot_path, colors, evaluation_mode=effective_mode)
    model_path = output_dir / "advanced_cox_bundle.pkl"
    if last_bundle is not None:
        last_bundle.update({"schema": "huangsir.radiomics.advanced_cox.v1", "timeColumn": time_column, "eventColumn": event_column, "note": "该文件保存最后一个外层折模型；正式部署模型仍以 analysis/cox_model.pkl 为准。"})
        joblib.dump(last_bundle, model_path)
    center_metrics = []
    if center_column and "center" in prediction_table.columns:
        for center, group in prediction_table.groupby("center"):
            center_metrics.append(
                {
                    "center": str(center),
                    "samples": int(len(group)),
                    "events": int(group["event"].sum()),
                    "cIndex": _metric_cindex(group["time"], group["event"], group["risk"]) if len(group) >= 4 else float("nan"),
                }
            )
    center_path = output_dir / "center_metrics.csv"
    pd.DataFrame(center_metrics).to_csv(center_path, index=False, encoding="utf-8-sig")
    return {
        "task": "survival",
        "timeColumn": time_column,
        "eventColumn": event_column,
        "timeUnit": time_unit,
        "survivalTimeUnit": time_unit,
        "samples": int(len(table)),
        "events": int(events.sum()),
        "validationSamples": int(valid_oof.sum()),
        "validationMode": effective_mode,
        "folds": int(len(splits)),
        "predictionAggregation": aggregation_contract,
        "predictionEvidence": prediction_contract,
        "cIndex": c_index,
        "bootstrap95CI": bootstrap,
        "pooledMetricRiskField": "risk",
        "riskScale": FOLD_PERCENTILE_RISK_SCALE,
        "riskScoreDefinition": FOLD_PERCENTILE_RISK_DEFINITION,
        "rawRiskDiagnosticField": "rawPartialHazardMeanDiagnostic (not used for pooled metrics)",
        "warnings": validation_warnings,
        "evaluationPreprocessing": "outer_fold_local",
        "outerFoldSchemas": fold_schemas,
        "harmonizationFolds": fold_harmonization,
        "predictionPath": str(prediction_path),
        "foldMetricsPath": str(fold_path),
        "innerSearchPath": str(inner_path),
        "selectionStabilityPath": str(selected_path),
        "centerMetricsPath": str(center_path),
        "kmPath": str(km_path),
        "foldPerformancePath": str(fold_plot_path),
        "modelBundlePath": str(model_path) if model_path.exists() else "",
        "landmarkHorizon": landmark_horizon,
        "landmarkHorizonSource": landmark_horizon_source,
        "landmarkFoldDiagnostics": landmark_fold_diagnostics,
        "landmarkCalibrationDetails": landmark_evidence["calibration"],
        "landmarkDecisionCurveDetails": landmark_evidence["decisionCurve"],
        **landmark_evidence,
    }


def _fit_full_combat_artifact(
    X: pd.DataFrame,
    batches: Optional[pd.Series],
    harmonization: Dict[str, object],
    output_dir: Path,
) -> Dict[str, object]:
    if not bool(harmonization.get("enabled", False)) or batches is None or int(batches.nunique()) < 2:
        return {"status": "not_available"}
    train, _, _ = _median_impute(X, X.iloc[:0].copy())
    selected = feature_columns_for_harmonization(train.columns, [str(item) for item in harmonization.get("featurePrefixes", [])])
    if not selected:
        return {"status": "no_matching_features"}
    from medradiomics.pipeline.core.harmonization import fit_combat

    model = fit_combat(train[selected], batches)
    paths = save_combat_model(model, output_dir / "harmonization")
    return {"status": "saved", "features": int(len(selected)), **paths}


def _conformal_from_probabilities(prob_matrix, labels, alpha: float = 0.1, seed: int = 202607, repeats: int = 20):
    """Split-conformal prediction sets over out-of-fold probabilities. Non-conformity
    is ``1 - p_trueclass``; the calibrated threshold guarantees marginal coverage
    ``1 - alpha`` under exchangeability, which the OOF predictions satisfy. Averaged
    over several calibration/test splits to stabilize the coverage estimate."""
    import numpy as np

    probabilities = np.asarray(prob_matrix, dtype=float)
    y = np.asarray(labels, dtype=int)
    n, classes = probabilities.shape if probabilities.ndim == 2 else (0, 0)
    if n < 20 or classes < 2 or len(set(y.tolist())) < 2:
        return None
    rng = np.random.RandomState(seed)
    level = 1.0 - float(alpha)
    coverages: List[float] = []
    singleton_rates: List[float] = []
    set_sizes: List[int] = []
    q_values: List[float] = []
    for _ in range(int(repeats)):
        order = rng.permutation(n)
        half = n // 2
        calibration, test = order[:half], order[half:]
        if len(calibration) < 5 or len(test) < 5:
            continue
        scores = 1.0 - probabilities[calibration, y[calibration]]
        quantile_level = min(1.0, math.ceil((len(calibration) + 1) * level) / len(calibration))
        q_hat = float(np.quantile(scores, quantile_level, interpolation="higher"))
        in_set = probabilities[test] >= (1.0 - q_hat)
        sizes = in_set.sum(axis=1)
        covered = in_set[np.arange(len(test)), y[test]]
        coverages.append(float(covered.mean()))
        singleton_rates.append(float((sizes == 1).mean()))
        set_sizes.extend(int(value) for value in sizes.tolist())
        q_values.append(q_hat)
    if not coverages:
        return None
    summary = {
        "targetCoverage": round(level, 4),
        "empiricalCoverage": float(np.mean(coverages)),
        "coverageStd": float(np.std(coverages)),
        "averageSetSize": float(np.mean(set_sizes)),
        "singletonRate": float(np.mean(singleton_rates)),
        "qHat": float(np.mean(q_values)),
        "samples": int(n),
        "classes": int(classes),
        "splits": int(len(coverages)),
        "alpha": float(alpha),
    }
    return summary, set_sizes


def _plot_conformal(summary: Dict[str, object], set_sizes: Sequence[int], output_path: Path, colors: Sequence[str], title: str) -> None:
    import numpy as np

    plt = import_plotting()
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.2), dpi=180)
    sizes = np.asarray(list(set_sizes), dtype=int)
    classes = int(summary.get("classes", 2))
    bins = np.arange(0, classes + 2) - 0.5
    axes[0].hist(sizes, bins=bins, color=colors[0], rwidth=0.85)
    axes[0].set_xticks(range(0, classes + 1))
    axes[0].set_xlabel("Prediction-set size")
    axes[0].set_ylabel("Test predictions")
    axes[0].set_title("Set-size distribution")
    axes[0].grid(axis="y", color="#E9E4DA", linewidth=0.8)

    target = float(summary.get("targetCoverage", 0.9))
    empirical = float(summary.get("empiricalCoverage", 0.0))
    axes[1].bar(["Target", "Empirical"], [target, empirical], color=[colors[4 % len(colors)], colors[2 % len(colors)]], width=0.6)
    axes[1].axhline(target, color="#8C8C86", linestyle="--", linewidth=1.1)
    for index, value in enumerate([target, empirical]):
        axes[1].text(index, value + 0.02, f"{value:.3f}", ha="center", fontsize=9)
    axes[1].set_ylim(0.0, 1.05)
    axes[1].set_ylabel("Coverage")
    axes[1].set_title(f"Coverage (avg set size {summary.get('averageSetSize', 0.0):.2f})")
    axes[1].grid(axis="y", color="#E9E4DA", linewidth=0.8)
    fig.suptitle(title, fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _conformal_analysis(task_id: str, metrics: Dict[str, object], advanced_dir: Path, colors: Sequence[str], alpha: float = 0.1) -> Dict[str, object]:
    import numpy as np

    prediction_path = Path(str(metrics.get("predictionPath", "")))
    if not prediction_path.exists():
        return {}
    frame = pd.read_csv(prediction_path)
    if task_id == "classification":
        probability_columns = [column for column in frame.columns if str(column).startswith("probability__")]
        if len(probability_columns) < 2 or "targetEncoded" not in frame.columns:
            return {}
        prob_matrix = frame[probability_columns].astype(float).values
        labels = frame["targetEncoded"].astype(int).values
        title = "Conformal prediction sets (classification)"
    else:
        if not {"risk", "time", "event"}.issubset(frame.columns):
            return {}
        events = frame["event"].astype(int).values
        times = frame["time"].astype(float).values
        risk = frame["risk"].astype(float).values
        event_times = times[events > 0]
        if len(event_times) < 2:
            return {}
        landmark = float(np.median(event_times))
        evaluable = (times > landmark) | ((events > 0) & (times <= landmark))
        if int(evaluable.sum()) < 20:
            return {}
        labels = ((events > 0) & (times <= landmark)).astype(int)[evaluable]
        positive_probability = pd.Series(risk[evaluable]).rank(pct=True).values
        prob_matrix = np.column_stack([1.0 - positive_probability, positive_probability])
        time_unit = str(
            metrics.get("timeUnit") or metrics.get("survivalTimeUnit") or ""
        ).strip()
        unit_label = time_unit or "unit not declared"
        title = "Conformal prediction sets (landmark t=%.3g %s)" % (
            landmark,
            unit_label,
        )
    result = _conformal_from_probabilities(prob_matrix, labels, alpha=alpha)
    if not result:
        return {}
    summary, set_sizes = result
    if task_id == "survival":
        summary["landmarkHorizon"] = float(landmark)
        summary["landmarkHorizonSource"] = "advanced_evaluation_event_time_median"
        summary["timeUnit"] = str(
            metrics.get("timeUnit") or metrics.get("survivalTimeUnit") or ""
        ).strip()
    figure_path = advanced_dir / "conformal_prediction.png"
    _plot_conformal(summary, set_sizes, figure_path, colors, title)
    table_path = advanced_dir / "conformal_prediction.csv"
    pd.DataFrame([summary]).to_csv(table_path, index=False, encoding="utf-8-sig")
    summary["figurePath"] = str(figure_path)
    summary["tablePath"] = str(table_path)
    return summary


def run_advanced_validation(
    manifest_path: object,
    output_dir: Optional[object] = None,
    protocol_config: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    manifest_file = Path(str(manifest_path))
    manifest = read_json(manifest_file, "队列清单")
    outputs = manifest.get("outputs", {}) if isinstance(manifest.get("outputs", {}), dict) else {}
    base_output = Path(str(output_dir)) if output_dir else Path(str(outputs.get("outputDir", manifest_file.parent)))
    validate_manifest_output_binding(
        manifest_file,
        manifest,
        base_output,
        operation="高级验证",
    )
    task_id = "classification" if str(manifest.get("taskId", "survival")) == "classification" else "survival"
    experiment_id = str(manifest.get("experimentId", "clinical_radiomics") or "clinical_radiomics")
    advanced_dir = base_output / "advanced_validation"
    # Once manifest/output identity is accepted, this invocation owns a new
    # advanced-validation attempt.  Invalidate the prior completed evidence
    # *before* reading the mutable modeling table or resolving its outcome;
    # otherwise a failed rerun could leave an old completed summary available
    # to renderers and reports for a different/broken current input.
    advanced_dir.mkdir(parents=True, exist_ok=True)
    try:
        _clear_advanced_rerun_artifacts(advanced_dir)
    except PipelineInputError as exc:
        _persist_cleanup_failure_summary(advanced_dir, {}, exc)
        raise
    summary_path = advanced_dir / "advanced_validation_summary.json"
    protocol: Dict[str, object] = {}
    write_json(
        summary_path,
        _advanced_attempt_summary(protocol, advanced_dir, "running"),
    )
    try:
        config = protocol_config or load_protocol_config(
            base_output,
            task_id,
            experiment_id,
            create_default=True,
        )
        protocol = _protocol_payload(config)
        validation = (
            protocol.get("validation", {})
            if isinstance(protocol.get("validation", {}), dict)
            else {}
        )
        # Refresh the running receipt with the resolved protocol identity.
        write_json(
            summary_path,
            _advanced_attempt_summary(protocol, advanced_dir, "running"),
        )
        table = load_modeling_table(manifest, base_output)
        aliases = list(
            (validation.get("harmonization", {}) or {}).get(
                "centerColumnAliases",
                [],
            )
        )
        center_column = detect_center_column(table, aliases)
        excluded: List[str] = []
        if task_id == "classification":
            target_column = classification_target_column(manifest, table)
            excluded.extend(
                list(
                    dict.fromkeys(
                        [target_column]
                        + classification_outcome_candidates(table)
                    )
                )
            )
        else:
            time_column, event_column = survival_outcome_columns(manifest, table)
            excluded.extend([time_column, event_column])
        if center_column:
            excluded.append(center_column)
        # This full-data matrix is retained only for a descriptive ComBat
        # artifact. No fold score, model choice, or evaluation prediction uses
        # this schema.
        descriptive_X, feature_meta = prepare_feature_matrix(
            table,
            excluded=excluded,
        )
        colors = figure_colors(base_output)
        # The pinned Windows/Python 3.7 stack must load plotting DLLs before
        # sklearn/lifelines pull in alternate image libraries.
        import_plotting()
        try:
            from medradiomics.visualization.theme import configure_matplotlib

            configure_matplotlib(base_output)
        except RuntimeError as exc:
            raise PipelineInputError(str(exc)) from exc
        if task_id == "classification":
            analysis = protocol.get("analysis", {}) if isinstance(protocol.get("analysis", {}), dict) else {}
            metrics = _classification_validation(
                table,
                manifest,
                excluded,
                center_column,
                validation,
                advanced_dir,
                colors,
                analysis_config=analysis,
            )
        else:
            metrics = _survival_validation(table, manifest, excluded, center_column, validation, advanced_dir, colors)
        batches = table[center_column].astype(str).reset_index(drop=True) if center_column else None
        combat_artifact = _fit_full_combat_artifact(
            descriptive_X.reset_index(drop=True),
            batches,
            validation.get("harmonization", {}) if isinstance(validation.get("harmonization", {}), dict) else {},
            advanced_dir,
        )
        conformal_summary = {}
        try:
            conformal_config = validation.get("conformal", {}) if isinstance(validation.get("conformal", {}), dict) else {}
            conformal_alpha = float(conformal_config.get("alpha", 0.1) or 0.1)
            conformal_summary = _conformal_analysis(task_id, metrics, advanced_dir, colors, alpha=conformal_alpha)
        except Exception:  # noqa: BLE001
            # Conformal coverage is a supporting diagnostic; never abort validation.
            conformal_summary = {}
        summary = {
            "schema": "huangsir.radiomics.advanced_validation_summary.v1",
            "ok": True,
            "status": "completed",
            "createdAt": datetime.now().isoformat(timespec="seconds"),
            "conformal": conformal_summary,
            "conformalPredictionPath": str(conformal_summary.get("figurePath", "")) if conformal_summary else "",
            "protocolId": protocol.get("id", ""),
            "protocolLabel": protocol.get("label", ""),
            "protocolCode": protocol.get("code", ""),
            "protocolTier": protocol.get("tier", ""),
            "centerColumn": center_column or "",
            "featureEngineering": {
                **feature_meta,
                "scope": "full_cohort_descriptive_combat_artifact_only",
                "usedForFoldEvaluation": False,
            },
            "combatArtifact": {
                **combat_artifact,
                "fitScope": "full_cohort_descriptive_only",
                "usedForFoldEvaluation": False,
            },
            "advancedValidationDir": str(advanced_dir),
            **metrics,
        }
        write_json(summary_path, summary)
        manifest.setdefault("outputs", {})["advancedValidation"] = str(summary_path)
        manifest.setdefault("outputs", {})["researchProtocol"] = str(base_output / "research_protocol.json")
        write_json(manifest_file, manifest)
        return summary
    except Exception as exc:
        # A failed attempt must not leave partial new files or old evidence for
        # renderers/reports to rediscover.  Preserve only a blocking summary.
        try:
            _clear_advanced_rerun_artifacts(advanced_dir)
            write_json(
                summary_path,
                _advanced_attempt_summary(
                    protocol,
                    advanced_dir,
                    "not_ready",
                    reason=str(exc),
                ),
            )
        except Exception:
            # If status persistence itself fails, the success summary was
            # already removed before this attempt; never hide the root error.
            pass
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run leakage-guarded nested/external validation.")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-dir", default="")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        summary = run_advanced_validation(args.manifest, args.output_dir or None)
    except PipelineInputError as exc:
        print("高级验证失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
