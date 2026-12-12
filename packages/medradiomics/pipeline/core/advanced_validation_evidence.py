from __future__ import annotations

import hashlib
import io
import math
import os
import stat
from pathlib import Path
from typing import Dict, Mapping, Optional, Tuple

import pandas as pd

from medradiomics.pipeline.core.research_readiness import is_completed_advanced_validation
from medradiomics.pipeline.core.safe_paths import UnsafePathError, inspect_path_no_reparse


EVIDENCE_SCHEMA = "huangsir.radiomics.advanced_curve_evidence.v1"
RTOL = 1e-9
ATOL = 1e-12


def _lexical_absolute(path_value: object) -> Path:
    return Path(os.path.abspath(str(Path(str(path_value)).expanduser())))


def _same_lexical_path(left: object, right: object) -> bool:
    return os.path.normcase(str(_lexical_absolute(left))) == os.path.normcase(
        str(_lexical_absolute(right))
    )


def _advanced_dir(output_dir: object) -> Path:
    root = _lexical_absolute(output_dir)
    if root.name.casefold() == "advanced_validation":
        return root
    return root / "advanced_validation"


def _regular_file(path: Path, root: Optional[Path] = None):
    status = inspect_path_no_reparse(
        path,
        root_value=root,
        allow_missing=False,
    )
    if not stat.S_ISREG(status.st_mode):
        raise UnsafePathError("高级验证证据不是普通文件：%s" % path)
    return status


def _read_bytes(path: Path, root: Optional[Path] = None) -> bytes:
    """Read one inspected regular file and reject replacement during the read."""

    before = _regular_file(path, root=root)
    try:
        with path.open("rb") as handle:
            payload = handle.read()
    except OSError as exc:
        raise UnsafePathError("无法读取高级验证证据：%s" % path) from exc
    after = _regular_file(path, root=root)
    before_identity = (
        int(getattr(before, "st_dev", 0) or 0),
        int(getattr(before, "st_ino", 0) or 0),
        int(before.st_size),
        int(getattr(before, "st_mtime_ns", int(before.st_mtime * 1e9))),
    )
    after_identity = (
        int(getattr(after, "st_dev", 0) or 0),
        int(getattr(after, "st_ino", 0) or 0),
        int(after.st_size),
        int(getattr(after, "st_mtime_ns", int(after.st_mtime * 1e9))),
    )
    if before_identity != after_identity or len(payload) != int(after.st_size):
        raise UnsafePathError("高级验证证据在读取期间发生变化：%s" % path)
    return payload


def file_sha256(path: object, root: Optional[object] = None) -> str:
    """Return SHA-256 after lexical-containment and no-reparse inspection."""

    candidate = _lexical_absolute(path)
    lexical_root = _lexical_absolute(root) if root is not None else None
    return hashlib.sha256(_read_bytes(candidate, root=lexical_root)).hexdigest()


def canonical_prediction_path(output_dir: object, task: object) -> Path:
    """Return the only accepted advanced-evaluation prediction artifact."""

    task_name = str(task or "").strip().lower()
    names = {
        "classification": "oof_predictions.csv",
        "survival": "oof_risk_scores.csv",
    }
    if task_name not in names:
        raise ValueError("未知高级验证任务：%s" % task)
    return _advanced_dir(output_dir) / names[task_name]


def _read_csv(path: Path, root: Path) -> Tuple[pd.DataFrame, str]:
    payload = _read_bytes(path, root=root)
    digest = hashlib.sha256(payload).hexdigest()
    try:
        # Empty timeUnit is a deliberate "not declared" value.  Preserve it
        # instead of allowing pandas' default NA coercion to erase the
        # distinction between an empty declaration and a literal null token.
        frame = pd.read_csv(io.BytesIO(payload), keep_default_na=False)
    except Exception as exc:  # noqa: BLE001 - evidence parsing fails closed
        raise ValueError("高级验证 CSV 无法解析：%s" % path) from exc
    return frame, digest


def _finite_positive_integer(value: object, label: str) -> int:
    try:
        converted = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s 必须为正整数。" % label) from exc
    if converted <= 0 or float(converted) != float(value):
        raise ValueError("%s 必须为正整数。" % label)
    return converted


def _finite_float(value: object, label: str) -> float:
    try:
        converted = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s 必须为有限数值。" % label) from exc
    if not math.isfinite(converted):
        raise ValueError("%s 必须为有限数值。" % label)
    return converted


def build_prediction_contract(
    output_dir: object,
    task: object,
    evaluation_cohort: object,
    validation_mode: object,
    samples: object,
    positive_class: object = "",
    horizon: Optional[object] = None,
    time_unit: object = "",
    censoring_model_source: object = "",
    aggregation: object = "",
    repeat_count: object = 1,
    fold_count: object = 1,
    prediction_count_rule: object = "",
) -> Dict[str, object]:
    """Bind curve evidence to one canonical out-of-sample prediction file."""

    task_name = str(task or "").strip().lower()
    prediction_path = canonical_prediction_path(output_dir, task_name)
    advanced_dir = _advanced_dir(output_dir)
    sample_count = _finite_positive_integer(samples, "samples")
    repeats = _finite_positive_integer(repeat_count, "repeatCount")
    folds = _finite_positive_integer(fold_count, "foldCount")
    cohort = str(evaluation_cohort or "").strip()
    mode = str(validation_mode or "").strip()
    expected_aggregation = (
        "patient_mean_across_repeats"
        if repeats > 1
        else "single_out_of_sample_prediction"
    )
    expected_count_rule = "each_patient_exactly_%d_out_of_sample_predictions" % repeats
    aggregation_text = str(aggregation or expected_aggregation).strip()
    count_rule = str(prediction_count_rule or expected_count_rule).strip()
    if not cohort or not mode:
        raise ValueError("高级验证预测契约缺少队列或验证模式。")
    if folds < repeats or folds % repeats != 0:
        raise ValueError("高级验证 foldCount 与 repeatCount 不一致。")
    prediction_frame, prediction_digest = _read_csv(prediction_path, advanced_dir)
    if len(prediction_frame) != sample_count:
        raise ValueError("预测表样本数与声明 samples 不一致。")
    if "ID" not in prediction_frame.columns:
        raise ValueError("canonical 预测表缺少 ID。")
    identifiers = prediction_frame["ID"].astype(str).str.strip()
    if identifiers.eq("").any() or identifiers.duplicated().any():
        raise ValueError("canonical 预测表的 ID 为空或重复。")
    if (
        "evaluationCohort" in prediction_frame.columns
        and _constant_text(prediction_frame, "evaluationCohort") != cohort
    ):
        raise ValueError("预测表 evaluationCohort 与契约声明不一致。")
    if (
        "validationMode" in prediction_frame.columns
        and _constant_text(prediction_frame, "validationMode") != mode
    ):
        raise ValueError("预测表 validationMode 与契约声明不一致。")
    if (
        "predictionAggregation" in prediction_frame.columns
        and _constant_text(prediction_frame, "predictionAggregation")
        != aggregation_text
    ):
        raise ValueError("预测表 predictionAggregation 与契约声明不一致。")
    if (
        "repeatCount" in prediction_frame.columns
        and _constant_integer(prediction_frame, "repeatCount") != repeats
    ):
        raise ValueError("预测表 repeatCount 与契约声明不一致。")
    if (
        "foldCount" in prediction_frame.columns
        and _constant_integer(prediction_frame, "foldCount") != folds
    ):
        raise ValueError("预测表 foldCount 与契约声明不一致。")
    if (
        "predictionCountRule" in prediction_frame.columns
        and _constant_text(prediction_frame, "predictionCountRule") != count_rule
    ):
        raise ValueError("预测表 predictionCountRule 与契约声明不一致。")
    if aggregation_text != expected_aggregation or count_rule != expected_count_rule:
        raise ValueError("高级验证聚合声明与 repeatCount 不一致。")
    if (mode == "repeated_nested_cv") != (repeats > 1):
        raise ValueError("高级验证 validationMode 与重复预测次数不一致。")
    if "predictionCount" in prediction_frame.columns:
        prediction_counts = pd.to_numeric(
            prediction_frame["predictionCount"], errors="coerce"
        )
        if (
            prediction_counts.isna().any()
            or not (prediction_counts == float(repeats)).all()
        ):
            raise ValueError("canonical 预测表没有为每位患者保留声明次数的 OOF 预测。")

    contract: Dict[str, object] = {
        "evidenceSchema": EVIDENCE_SCHEMA,
        "task": task_name,
        "predictionPath": str(prediction_path),
        "predictionSha256": prediction_digest,
        "samples": sample_count,
        "evaluationCohort": cohort,
        "validationMode": mode,
        "predictionAggregation": aggregation_text,
        "repeatCount": repeats,
        "foldCount": folds,
        "predictionCountRule": count_rule,
    }
    if task_name == "classification":
        positive = str(positive_class or "").strip()
        if not positive:
            raise ValueError("高级二分类预测契约缺少 positiveClass。")
        if (
            "positiveClass" in prediction_frame.columns
            and _constant_text(prediction_frame, "positiveClass") != positive
        ):
            raise ValueError("预测表 positiveClass 与契约声明不一致。")
        contract["positiveClass"] = positive
    elif task_name == "survival":
        landmark = _finite_float(horizon, "horizon")
        if landmark <= 0:
            raise ValueError("horizon 必须为有限正数。")
        unit = str(time_unit or "").strip()
        censoring_source = str(censoring_model_source or "").strip()
        if censoring_source != "outer_training_fold":
            raise ValueError("高级生存预测契约缺少外层训练折删失模型。")
        if "landmarkHorizon" in prediction_frame.columns and not math.isclose(
                _constant_float(prediction_frame, "landmarkHorizon"),
                landmark,
                rel_tol=RTOL,
                abs_tol=ATOL,
            ):
            raise ValueError("预测表 landmarkHorizon 与契约声明不一致。")
        if (
            "timeUnit" in prediction_frame.columns
            and _constant_optional_text(prediction_frame, "timeUnit") != unit
        ):
            raise ValueError("预测表 timeUnit 与契约声明不一致。")
        if "censoringModelSource" in prediction_frame.columns and (
            _constant_text(prediction_frame, "censoringModelSource")
            != censoring_source
        ):
            raise ValueError("预测表删失模型来源与契约声明不一致。")
        contract.update(
            {
                "horizon": landmark,
                "timeUnit": unit,
                "timeUnitStatus": "declared" if unit else "not_declared",
                "censoringModelSource": censoring_source,
            }
        )
    return contract


def attach_contract_columns(
    frame: pd.DataFrame,
    contract: Mapping[str, object],
) -> pd.DataFrame:
    """Return a copy with the immutable prediction contract on every row."""

    if not isinstance(frame, pd.DataFrame):
        raise TypeError("frame 必须是 pandas.DataFrame。")
    if not isinstance(contract, Mapping) or not contract:
        raise ValueError("缺少高级验证预测契约。")
    result = frame.copy()
    for key, value in contract.items():
        if isinstance(value, (dict, list, tuple, set)):
            raise ValueError("预测契约只能包含标量：%s" % key)
        result[str(key)] = value
    return result


_NULL_TEXT_TOKENS = {"nan", "none", "null", "na", "n/a"}


def _constant_optional_text(frame: pd.DataFrame, column: str) -> str:
    if column not in frame.columns or frame.empty:
        raise ValueError("预测/曲线表缺少 %s。" % column)
    raw_values = frame[column]
    if raw_values.isna().any():
        raise ValueError("预测/曲线表 %s 包含空值。" % column)
    values = raw_values.astype(str).str.strip()
    if values.str.casefold().isin(_NULL_TEXT_TOKENS).any():
        raise ValueError("预测/曲线表 %s 包含伪空值。" % column)
    if values.nunique(dropna=False) != 1:
        raise ValueError("预测/曲线表 %s 不是单一声明值。" % column)
    return str(values.iloc[0]).strip()


def _constant_text(frame: pd.DataFrame, column: str) -> str:
    value = _constant_optional_text(frame, column)
    if not value:
        raise ValueError("预测/曲线表 %s 为空。" % column)
    return value


def _constant_integer(frame: pd.DataFrame, column: str) -> int:
    if column not in frame.columns or frame.empty:
        raise ValueError("预测/曲线表缺少 %s。" % column)
    values = pd.to_numeric(frame[column], errors="coerce")
    if values.isna().any() or values.nunique(dropna=False) != 1:
        raise ValueError("预测/曲线表 %s 不是单一整数。" % column)
    return _finite_positive_integer(values.iloc[0], column)


def _constant_float(frame: pd.DataFrame, column: str) -> float:
    if column not in frame.columns or frame.empty:
        raise ValueError("预测/曲线表缺少 %s。" % column)
    values = pd.to_numeric(frame[column], errors="coerce")
    if values.isna().any() or values.nunique(dropna=False) != 1:
        raise ValueError("预测/曲线表 %s 不是单一有限数值。" % column)
    return _finite_float(values.iloc[0], column)


def _contract_from_predictions(
    output_dir: object,
    task: str,
    prediction_frame: pd.DataFrame,
) -> Dict[str, object]:
    required_aggregation = {
        "predictionCount",
        "evaluationCohort",
        "validationMode",
        "predictionAggregation",
        "repeatCount",
        "foldCount",
        "predictionCountRule",
    }
    missing = sorted(required_aggregation - set(prediction_frame.columns))
    if missing:
        raise ValueError(
            "canonical 预测表缺少聚合证据列：%s。" % "、".join(missing)
        )
    repeats = _constant_integer(prediction_frame, "repeatCount")
    prediction_counts = pd.to_numeric(
        prediction_frame["predictionCount"], errors="coerce"
    )
    if (
        prediction_counts.isna().any()
        or not (prediction_counts == float(repeats)).all()
    ):
        raise ValueError(
            "canonical 预测表 predictionCount 必须逐行等于 repeatCount。"
        )
    common = {
        "evaluation_cohort": _constant_text(prediction_frame, "evaluationCohort"),
        "validation_mode": _constant_text(prediction_frame, "validationMode"),
        "samples": len(prediction_frame),
        "aggregation": _constant_text(prediction_frame, "predictionAggregation"),
        "repeat_count": repeats,
        "fold_count": _constant_integer(prediction_frame, "foldCount"),
        "prediction_count_rule": _constant_text(
            prediction_frame, "predictionCountRule"
        ),
    }
    if task == "classification":
        common["positive_class"] = _constant_text(
            prediction_frame, "positiveClass"
        )
    else:
        common.update(
            {
                "horizon": _constant_float(prediction_frame, "landmarkHorizon"),
                "time_unit": _constant_optional_text(
                    prediction_frame, "timeUnit"
                ),
                "censoring_model_source": _constant_text(
                    prediction_frame, "censoringModelSource"
                ),
            }
        )
    return build_prediction_contract(output_dir, task, **common)


def _equal_scalar(actual: object, expected: object) -> bool:
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            value = float(actual)
        except (TypeError, ValueError):
            return False
        return math.isfinite(value) and math.isclose(
            value,
            float(expected),
            rel_tol=RTOL,
            abs_tol=ATOL,
        )
    return str(actual or "").strip() == str(expected or "").strip()


def _require_mapping_contract(
    payload: object,
    expected: Mapping[str, object],
    label: str,
) -> None:
    if not isinstance(payload, Mapping):
        raise ValueError("%s 缺少预测契约。" % label)
    for key, value in expected.items():
        if key not in payload or not _equal_scalar(payload.get(key), value):
            raise ValueError("%s 的 %s 与 canonical 预测表不一致。" % (label, key))


def _require_frame_contract(
    frame: pd.DataFrame,
    expected: Mapping[str, object],
) -> None:
    for key, expected_value in expected.items():
        if key not in frame.columns or frame.empty:
            raise ValueError("曲线 CSV 缺少预测契约列 %s。" % key)
        values = frame[key]
        if not all(_equal_scalar(value, expected_value) for value in values.tolist()):
            raise ValueError("曲线 CSV 的 %s 与 canonical 预测表不一致。" % key)


def _numeric_array(frame: pd.DataFrame, column: str):
    import numpy as np

    if column not in frame.columns:
        raise ValueError("曲线 CSV 缺少数值列 %s。" % column)
    values = pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("曲线 CSV 的 %s 包含非有限值。" % column)
    return values


def _assert_allclose(actual, expected, label: str) -> None:
    import numpy as np

    actual_array = np.asarray(actual, dtype=float)
    expected_array = np.asarray(expected, dtype=float)
    if actual_array.shape != expected_array.shape or not np.allclose(
        actual_array,
        expected_array,
        rtol=RTOL,
        atol=ATOL,
        equal_nan=False,
    ):
        raise ValueError("曲线 CSV 的 %s 无法由 canonical 预测逐点重算。" % label)


def _decision_curve_points(labels, probabilities, sample_weight=None):
    import numpy as np

    y = np.asarray(labels, dtype=int)
    p = np.asarray(probabilities, dtype=float)
    weights = (
        np.ones(len(y), dtype=float)
        if sample_weight is None
        else np.asarray(sample_weight, dtype=float)
    )
    if not (len(y) == len(p) == len(weights)) or len(y) <= 0:
        raise ValueError("DCA 标签、概率与权重长度不一致。")
    if (
        not np.isfinite(p).all()
        or not np.isfinite(weights).all()
        or ((p < 0.0) | (p > 1.0)).any()
        or (weights < 0.0).any()
    ):
        raise ValueError("DCA 概率或权重无效。")
    denominator = float(len(y))
    thresholds = np.linspace(0.05, 0.90, 36)
    weighted_positive = float(weights[y == 1].sum())
    weighted_negative = float(weights[y == 0].sum())
    model_values = []
    all_values = []
    for threshold in thresholds:
        predicted = p >= threshold
        tp = float(weights[predicted & (y == 1)].sum())
        fp = float(weights[predicted & (y == 0)].sum())
        odds = threshold / max(1e-8, 1.0 - threshold)
        model_values.append((tp / denominator) - (fp / denominator) * odds)
        all_values.append(
            (weighted_positive / denominator)
            - (weighted_negative / denominator) * odds
        )
    return thresholds, model_values, all_values


def _validate_classification_values(
    prediction_frame: pd.DataFrame,
    curve_frame: pd.DataFrame,
    curve_kind: str,
    contract: Mapping[str, object],
) -> None:
    import numpy as np

    required = {"target", "probabilityPositive", "positiveClass"}
    if not required.issubset(set(prediction_frame.columns)):
        raise ValueError("canonical 二分类预测表缺少目标、正类或概率。")
    probabilities = pd.to_numeric(
        prediction_frame["probabilityPositive"], errors="coerce"
    ).to_numpy(dtype=float)
    if (
        not np.isfinite(probabilities).all()
        or ((probabilities < 0.0) | (probabilities > 1.0)).any()
    ):
        raise ValueError("canonical 二分类正类概率无效。")
    positive = str(contract["positiveClass"])
    labels = (
        prediction_frame["target"].astype(str).str.strip() == positive
    ).astype(int).to_numpy()
    if len(set(labels.tolist())) != 2:
        raise ValueError("canonical 二分类预测表未同时包含正负类。")
    if curve_kind == "calibration":
        from sklearn.calibration import calibration_curve

        observed, predicted = calibration_curve(
            labels,
            probabilities,
            n_bins=min(8, max(2, len(labels) // 8)),
            strategy="quantile",
        )
        _assert_allclose(
            _numeric_array(curve_frame, "meanPredictedProbability"),
            predicted,
            "meanPredictedProbability",
        )
        _assert_allclose(
            _numeric_array(curve_frame, "observedFrequency"),
            observed,
            "observedFrequency",
        )
    else:
        thresholds, model_values, all_values = _decision_curve_points(
            labels, probabilities
        )
        _assert_allclose(_numeric_array(curve_frame, "threshold"), thresholds, "threshold")
        _assert_allclose(
            _numeric_array(curve_frame, "modelNetBenefit"),
            model_values,
            "modelNetBenefit",
        )
        _assert_allclose(
            _numeric_array(curve_frame, "treatAllNetBenefit"),
            all_values,
            "treatAllNetBenefit",
        )
        _assert_allclose(
            _numeric_array(curve_frame, "treatNoneNetBenefit"),
            np.zeros(len(thresholds)),
            "treatNoneNetBenefit",
        )


def _survival_calibration(probabilities, labels, weights, horizon: float):
    import numpy as np

    effective = weights > 0
    if int(effective.sum()) < 2:
        raise ValueError("canonical 生存预测缺少 IPCW 有效样本。")
    effective_probability = probabilities[effective]
    effective_labels = labels[effective]
    effective_weights = weights[effective]
    bin_count = min(5, max(2, int(effective.sum()) // 5))
    bins = pd.qcut(
        pd.Series(effective_probability).rank(method="first"),
        q=bin_count,
        labels=False,
        duplicates="drop",
    )
    working = pd.DataFrame(
        {
            "probability": effective_probability,
            "label": effective_labels,
            "weight": effective_weights,
            "bin": bins,
        }
    )
    rows = []
    for bin_value, subset in working.groupby("bin"):
        total_weight = float(subset["weight"].sum())
        if total_weight <= 0:
            continue
        rows.append(
            {
                "bin": int(bin_value),
                "predicted": float(
                    (subset["probability"] * subset["weight"]).sum()
                    / total_weight
                ),
                "observed": float(
                    (subset["label"] * subset["weight"]).sum() / total_weight
                ),
                "effectiveSamples": int(len(subset)),
                "totalWeight": total_weight,
                "horizon": float(horizon),
            }
        )
    if not rows:
        raise ValueError("canonical 生存预测无法形成 IPCW 校准分组。")
    return pd.DataFrame(rows)


def _validate_survival_values(
    prediction_frame: pd.DataFrame,
    curve_frame: pd.DataFrame,
    curve_kind: str,
    contract: Mapping[str, object],
) -> None:
    import numpy as np

    required = {"eventProbability", "landmarkLabel", "ipcwWeight"}
    if not required.issubset(set(prediction_frame.columns)):
        raise ValueError("canonical 生存预测表缺少 landmark/IPCW 证据。")
    probabilities = pd.to_numeric(
        prediction_frame["eventProbability"], errors="coerce"
    ).to_numpy(dtype=float)
    raw_labels = pd.to_numeric(
        prediction_frame["landmarkLabel"], errors="coerce"
    ).to_numpy(dtype=float)
    weights = pd.to_numeric(
        prediction_frame["ipcwWeight"], errors="coerce"
    ).to_numpy(dtype=float)
    if (
        not np.isfinite(probabilities).all()
        or not np.isfinite(raw_labels).all()
        or not np.isfinite(weights).all()
        or ((probabilities < 0.0) | (probabilities > 1.0)).any()
        or not np.isin(raw_labels, [0.0, 1.0]).all()
        or (weights < 0.0).any()
    ):
        raise ValueError("canonical 生存 landmark 概率、标签或 IPCW 权重无效。")
    labels = raw_labels.astype(int)
    if curve_kind == "calibration":
        expected = _survival_calibration(
            probabilities,
            labels,
            weights,
            float(contract["horizon"]),
        )
        for column in (
            "bin",
            "predicted",
            "observed",
            "effectiveSamples",
            "totalWeight",
            "horizon",
        ):
            _assert_allclose(
                _numeric_array(curve_frame, column),
                expected[column].to_numpy(dtype=float),
                column,
            )
    else:
        thresholds, model_values, all_values = _decision_curve_points(
            labels,
            probabilities,
            sample_weight=weights,
        )
        _assert_allclose(_numeric_array(curve_frame, "threshold"), thresholds, "threshold")
        _assert_allclose(
            _numeric_array(curve_frame, "modelNetBenefit"),
            model_values,
            "modelNetBenefit",
        )
        _assert_allclose(
            _numeric_array(curve_frame, "treatAllNetBenefit"),
            all_values,
            "treatAllNetBenefit",
        )
        _assert_allclose(
            _numeric_array(curve_frame, "treatNoneNetBenefit"),
            np.zeros(len(thresholds)),
            "treatNoneNetBenefit",
        )


def _invalid(reason: object) -> Dict[str, object]:
    return {
        "valid": False,
        "reason": str(reason or "advanced_curve_evidence_invalid"),
        "curveFrame": None,
        "predictionFrame": None,
        "contract": {},
        "predictionPath": "",
        "curvePath": "",
    }


def validate_advanced_curve_evidence(
    output_dir: object,
    summary: object,
    curve_kind: object,
) -> Dict[str, object]:
    """Verify one advanced curve against its canonical evaluation rows.

    Unknown lifecycle states, foreign paths, stale hashes, metadata drift and
    point-level numeric drift all fail closed.  Only canonical files under the
    output's ``advanced_validation`` directory are ever opened.
    """

    try:
        if not is_completed_advanced_validation(summary):
            raise ValueError("高级验证摘要不是严格 completed 状态。")
        assert isinstance(summary, Mapping)
        kind_text = str(curve_kind or "").strip()
        aliases = {
            "calibration": "calibration",
            "decisionCurve": "decisionCurve",
            "decision_curve": "decisionCurve",
        }
        if kind_text not in aliases:
            raise ValueError("未知高级验证曲线类型：%s" % kind_text)
        kind = aliases[kind_text]
        task = str(summary.get("task", "") or "").strip().lower()
        if task not in {"classification", "survival"}:
            raise ValueError("高级验证摘要缺少 classification/survival task。")

        advanced_dir = _advanced_dir(output_dir)
        prediction_path = canonical_prediction_path(output_dir, task)
        curve_stem = "calibration_curve" if kind == "calibration" else "decision_curve"
        curve_path = advanced_dir / (curve_stem + ".csv")
        artifact_path = advanced_dir / (curve_stem + ".png")
        prediction_frame, _ = _read_csv(prediction_path, advanced_dir)
        curve_frame, curve_digest = _read_csv(curve_path, advanced_dir)
        artifact_digest = file_sha256(artifact_path, root=advanced_dir)
        if prediction_frame.empty or curve_frame.empty:
            raise ValueError("高级验证预测或曲线 CSV 为空。")

        contract = _contract_from_predictions(output_dir, task, prediction_frame)
        if not _same_lexical_path(summary.get("predictionPath", ""), prediction_path):
            raise ValueError("高级验证摘要 predictionPath 不是 canonical 文件。")
        if int(summary.get("validationSamples", 0) or 0) != len(prediction_frame):
            raise ValueError("高级验证摘要 validationSamples 与预测表不一致。")
        if str(summary.get("validationMode", "") or "").strip() != str(
            contract["validationMode"]
        ):
            raise ValueError("高级验证摘要 validationMode 与预测表不一致。")
        _require_mapping_contract(
            summary.get("predictionEvidence"),
            contract,
            "高级验证摘要 predictionEvidence",
        )
        aggregation_summary = summary.get("predictionAggregation")
        if not isinstance(aggregation_summary, Mapping):
            raise ValueError("高级验证摘要缺少 predictionAggregation。")
        aggregation_expected = {
            "aggregation": contract["predictionAggregation"],
            "repeatCount": contract["repeatCount"],
            "foldCount": contract["foldCount"],
            "predictionCountRule": contract["predictionCountRule"],
        }
        _require_mapping_contract(
            aggregation_summary,
            aggregation_expected,
            "高级验证摘要 predictionAggregation",
        )

        top_path_key = "calibrationPath" if kind == "calibration" else "decisionCurvePath"
        if not _same_lexical_path(summary.get(top_path_key, ""), artifact_path):
            raise ValueError("高级验证摘要曲线路径不是 canonical PNG。")
        detail = summary.get(kind)
        if not isinstance(detail, Mapping) or str(detail.get("status", "") or "").strip() != "estimated":
            raise ValueError("高级验证曲线 detail 不是 estimated。")
        if not _same_lexical_path(detail.get("predictionPath", ""), prediction_path):
            raise ValueError("高级验证曲线 detail predictionPath 不是 canonical 文件。")
        if not _same_lexical_path(detail.get("curveCsvPath", ""), curve_path):
            raise ValueError("高级验证曲线 detail curveCsvPath 不是 canonical CSV。")
        if not _same_lexical_path(detail.get("artifactPath", ""), artifact_path):
            raise ValueError("高级验证曲线 detail artifactPath 不是 canonical PNG。")
        if str(detail.get("curveCsvSha256", "") or "").strip().lower() != curve_digest:
            raise ValueError("高级验证曲线 CSV SHA-256 不一致。")
        if str(detail.get("artifactSha256", "") or "").strip().lower() != artifact_digest:
            raise ValueError("高级验证曲线 PNG SHA-256 不一致。")
        _require_mapping_contract(detail, contract, "高级验证曲线 detail")
        _require_frame_contract(curve_frame, contract)

        if task == "classification":
            _validate_classification_values(
                prediction_frame,
                curve_frame,
                "calibration" if kind == "calibration" else "decisionCurve",
                contract,
            )
        else:
            _validate_survival_values(
                prediction_frame,
                curve_frame,
                "calibration" if kind == "calibration" else "decisionCurve",
                contract,
            )
        return {
            "valid": True,
            "reason": "",
            "curveFrame": curve_frame,
            "predictionFrame": prediction_frame,
            "contract": contract,
            "predictionPath": str(prediction_path),
            "curvePath": str(curve_path),
        }
    except Exception as exc:  # noqa: BLE001 - public validator is fail-closed
        return _invalid(exc)


__all__ = [
    "ATOL",
    "EVIDENCE_SCHEMA",
    "RTOL",
    "attach_contract_columns",
    "build_prediction_contract",
    "canonical_prediction_path",
    "file_sha256",
    "validate_advanced_curve_evidence",
]
