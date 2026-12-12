"""Evidence-bound explainability figures for 2D deep-learning routes.

The module deliberately fails closed.  It only renders when all of the
following are available:

* a real, weight-backed supported 2D torchvision backbone;
* the preprocessed queue used by the model;
* a fitted downstream fusion classifier/Cox model; and
* held-out or out-of-fold patient predictions.

Patient identifiers are used in memory only to join those artifacts.  Files
written by this module contain de-identified case indices and provenance
hashes, never the source identifiers or source paths.

Research layer: never imports Streamlit.  Python 3.7 compatible.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import stat
import uuid
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

from medradiomics.models.catalog import TORCHVISION_MODEL_ALIASES
from medradiomics.pipeline.core.manifest_output_binding import validate_manifest_output_binding
from medradiomics.pipeline.core.queue_match import PipelineInputError
from medradiomics.pipeline.core.safe_paths import (
    UnsafePathError,
    inspect_path_no_reparse,
    require_directory_no_reparse,
    require_regular_file_no_reparse,
)


SCHEMA = "huangsir.radiomics.deep_explainability.v1"
CASE_SCHEMA = "huangsir.radiomics.deep_explainability.case.v1"
SUPPORTED_MODEL_IDS = frozenset(str(value) for value in TORCHVISION_MODEL_ALIASES)
DEFAULT_COLORS = ["#355F70", "#6E94A6", "#91A77F", "#C5A24A", "#B96D78"]
ALLOWED_SPLITS = {"test", "held-out", "heldout", "holdout", "validation", "oof", "out-of-fold"}
ARTIFACT_NAMES = {
    "attention": "deep_attention_atlas.png",
    "gallery": "deep_cam_gallery.png",
    "patch": "deep_patch_attribution.png",
    "patient": "deep_patient_explanations.png",
    "cases": "deep_explainability_cases.csv",
    "manifest": "deep_explainability_manifest.json",
}
DEEP_FEATURE_PATTERN = re.compile(
    r"^deep__dl_(?P<model>.+)_(?P<channels>\d+)ch_emb_(?P<index>\d+)$"
)


class ExplainabilityUnavailable(RuntimeError):
    """Expected fail-closed condition with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = str(code)
        self.message = str(message)


def _safe_json_value(value):
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _safe_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_safe_json_value(item) for item in value]
    try:
        converted = float(value)
        return converted if math.isfinite(converted) else None
    except (TypeError, ValueError):
        return str(value)


def _status_identity(status) -> Tuple[int, int, int, int, int]:
    return (
        int(getattr(status, "st_dev", 0) or 0),
        int(getattr(status, "st_ino", 0) or 0),
        int(getattr(status, "st_mode", 0) or 0),
        int(getattr(status, "st_size", -1)),
        int(
            getattr(
                status,
                "st_mtime_ns",
                int(float(getattr(status, "st_mtime", 0.0) or 0.0) * 1000000000),
            )
        ),
    )


def _absolute_path(path_value: object) -> Path:
    return Path(os.path.abspath(str(Path(str(path_value)).expanduser())))


def _read_regular_bytes(
    path_value: object,
    code: str,
    label: str,
    root: Optional[object] = None,
) -> bytes:
    """Read one ordinary file and reject links or replacement during reading."""

    declared = Path(str(path_value)).expanduser()
    if ".." in declared.parts:
        raise ExplainabilityUnavailable(
            code,
            "%s contains parent-directory traversal." % label,
        )
    path = _absolute_path(declared)
    lexical_root = _absolute_path(root) if root is not None else None
    try:
        require_regular_file_no_reparse(path, root_value=lexical_root)
        before = inspect_path_no_reparse(
            path,
            root_value=lexical_root,
            allow_missing=False,
        )
        with path.open("rb") as handle:
            opened_before = os.fstat(handle.fileno())
            if _status_identity(opened_before) != _status_identity(before):
                raise UnsafePathError("file identity changed before reading: %s" % path)
            payload = handle.read()
            opened_after = os.fstat(handle.fileno())
        after = inspect_path_no_reparse(
            path,
            root_value=lexical_root,
            allow_missing=False,
        )
        if (
            _status_identity(opened_before) != _status_identity(opened_after)
            or _status_identity(before) != _status_identity(after)
            or len(payload) != int(after.st_size)
        ):
            raise UnsafePathError("file identity changed while reading: %s" % path)
        return payload
    except (OSError, UnsafePathError) as exc:
        raise ExplainabilityUnavailable(
            code,
            "%s is missing, unsafe, or changed while it was read." % label,
        ) from exc


def _safe_output_file(path: Path) -> None:
    """Require an existing target to be an ordinary file under its parent."""

    status = inspect_path_no_reparse(
        path,
        root_value=path.parent,
        allow_missing=True,
    )
    if status is not None and not stat.S_ISREG(status.st_mode):
        raise UnsafePathError("output target is not a regular file: %s" % path)


def _temporary_output(path: Path, suffix: str) -> Path:
    temporary = path.with_name(".%s.%s%s" % (path.stem, uuid.uuid4().hex, suffix))
    status = inspect_path_no_reparse(
        temporary,
        root_value=path.parent,
        allow_missing=True,
    )
    if status is not None:
        raise UnsafePathError("temporary output path unexpectedly exists: %s" % temporary)
    return temporary


def _replace_output(temporary: Path, target: Path) -> None:
    require_regular_file_no_reparse(temporary, root_value=target.parent)
    _safe_output_file(target)
    os.replace(str(temporary), str(target))
    require_regular_file_no_reparse(target, root_value=target.parent)


def _write_json(path: Path, payload: Dict[str, object]) -> None:
    require_directory_no_reparse(path.parent)
    _safe_output_file(path)
    encoded = json.dumps(
        _safe_json_value(payload),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )
    temporary = _temporary_output(path, ".json")
    try:
        with temporary.open("x", encoding="utf-8") as handle:
            handle.write(encoded)
        _replace_output(temporary, path)
    finally:
        try:
            status = inspect_path_no_reparse(
                temporary,
                root_value=path.parent,
                allow_missing=True,
            )
            if status is not None and stat.S_ISREG(status.st_mode):
                temporary.unlink()
        except (OSError, UnsafePathError):
            pass


def _write_csv(path: Path, frame: pd.DataFrame) -> None:
    require_directory_no_reparse(path.parent)
    _safe_output_file(path)
    temporary = _temporary_output(path, ".csv")
    try:
        frame.to_csv(temporary, index=False, encoding="utf-8-sig")
        _replace_output(temporary, path)
    finally:
        status = inspect_path_no_reparse(
            temporary,
            root_value=path.parent,
            allow_missing=True,
        )
        if status is not None and stat.S_ISREG(status.st_mode):
            temporary.unlink()


def _read_json(
    path: Path,
    code: str,
    label: str,
    root: Optional[object] = None,
) -> Dict[str, object]:
    try:
        payload = _read_regular_bytes(path, code, label, root=root)
        value = json.loads(payload.decode("utf-8-sig"))
    except ExplainabilityUnavailable:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ExplainabilityUnavailable(code, "%s is unreadable." % label) from exc
    if not isinstance(value, dict):
        raise ExplainabilityUnavailable(code, "%s must contain a JSON object." % label)
    return value


def _sha256_file(
    path: Path,
    root: Optional[object] = None,
    code: str = "unsafe_or_changed_evidence_path",
    label: str = "Evidence file",
) -> str:
    return hashlib.sha256(_read_regular_bytes(path, code, label, root=root)).hexdigest()


def _sha256_json(payload: Dict[str, object]) -> str:
    encoded = json.dumps(
        _safe_json_value(payload),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _relative_source(path: Path, output_dir: Path) -> str:
    try:
        return str(path.resolve().relative_to(output_dir.resolve())).replace("\\", "/")
    except (OSError, ValueError):
        return path.name


def _artifact_paths(output_dir: Path) -> Dict[str, Path]:
    analysis_dir = output_dir / "analysis"
    return {key: analysis_dir / name for key, name in ARTIFACT_NAMES.items()}


def _prepare_artifact_paths(output_dir: Path) -> Dict[str, Path]:
    root = require_directory_no_reparse(output_dir)
    analysis_dir = root / "analysis"
    status = inspect_path_no_reparse(
        analysis_dir,
        root_value=root,
        allow_missing=True,
    )
    if status is None:
        analysis_dir.mkdir(parents=False, exist_ok=False)
        status = inspect_path_no_reparse(
            analysis_dir,
            root_value=root,
            allow_missing=False,
        )
    if not stat.S_ISDIR(status.st_mode):
        raise UnsafePathError("analysis output is not an ordinary directory: %s" % analysis_dir)
    paths = _artifact_paths(root)
    for path in paths.values():
        _safe_output_file(path)
    return paths


def _clear_stale(paths: Dict[str, Path], keep_manifest: bool = False) -> None:
    for key, path in paths.items():
        if keep_manifest and key == "manifest":
            continue
        status = inspect_path_no_reparse(
            path,
            root_value=path.parent,
            allow_missing=True,
        )
        if status is not None:
            if not stat.S_ISREG(status.st_mode):
                raise UnsafePathError("stale output target is not a regular file: %s" % path)
            path.unlink()


def _unavailable_without_write(
    task: str,
    model_id: str,
    code: str,
    message: str,
) -> Dict[str, object]:
    return {
        "schema": SCHEMA,
        "status": "unavailable_with_reason",
        "task": str(task or ""),
        "modelId": str(model_id or ""),
        "reasonCode": str(code),
        "reason": str(message),
        "artifacts": {},
        "figures": {},
        "deidentification": "No patient identifiers or source paths are written.",
    }


def _unavailable(
    paths: Dict[str, Path],
    task: str,
    model_id: str,
    code: str,
    message: str,
    extra: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    _clear_stale(paths)
    payload = {
        "schema": SCHEMA,
        "status": "unavailable_with_reason",
        "task": str(task or ""),
        "modelId": str(model_id or ""),
        "reasonCode": str(code),
        "reason": str(message),
        "artifacts": {},
        "figures": {},
        "deidentification": "No patient identifiers or source paths are written.",
    }
    if extra:
        payload.update(extra)
    _write_json(paths["manifest"], payload)
    payload["manifestPath"] = str(paths["manifest"])
    return payload


def _output_file_if_present(
    path_value: object,
    output_dir: Path,
    code: str,
    label: str,
) -> Optional[Path]:
    declared = Path(str(path_value)).expanduser()
    if ".." in declared.parts:
        raise ExplainabilityUnavailable(
            code,
            "%s contains parent-directory traversal." % label,
        )
    path = _absolute_path(declared)
    try:
        status = inspect_path_no_reparse(
            path,
            root_value=output_dir,
            allow_missing=True,
        )
    except UnsafePathError as exc:
        raise ExplainabilityUnavailable(
            code,
            "%s is outside the current run or uses an unsafe path." % label,
        ) from exc
    if status is None:
        return None
    if not stat.S_ISREG(status.st_mode):
        raise ExplainabilityUnavailable(code, "%s is not a regular file." % label)
    return path


def _same_lexical_path(left: object, right: object) -> bool:
    return os.path.normcase(str(_absolute_path(left))) == os.path.normcase(
        str(_absolute_path(right))
    )


def _declared_output_path(path_value: object, output_dir: Path) -> Path:
    path = Path(str(path_value)).expanduser()
    if ".." in path.parts:
        raise ExplainabilityUnavailable(
            "declared_output_path_traversal",
            "A current-run evidence path contains parent-directory traversal.",
        )
    return path if path.is_absolute() else output_dir / path


def _resolve_model_config(
    manifest: Dict[str, object], output_dir: Path
) -> Tuple[Dict[str, object], Path]:
    candidates = [
        output_dir / "deep_training" / "trained_model_config.json",
        output_dir / "deep_learning_model_config.json",
    ]
    outputs = manifest.get("outputs", {})
    if isinstance(outputs, dict):
        configured = str(outputs.get("deepLearningModelConfig", "") or "").strip()
        if configured:
            candidates.append(_declared_output_path(configured, output_dir))
    selected = None
    for item in candidates:
        candidate = _output_file_if_present(
            item,
            output_dir,
            "deep_model_config_unsafe",
            "Deep-learning model configuration",
        )
        if candidate is not None:
            selected = candidate
            break
    if selected is None:
        raise ExplainabilityUnavailable(
            "deep_model_config_missing",
            "No trained deep-learning model configuration is available.",
        )
    from medradiomics.pipeline.step_deep_learning.extract_deep_features import load_model_config

    try:
        before_hash = _sha256_file(
            selected,
            root=output_dir,
            code="deep_model_config_unsafe",
            label="Deep-learning model configuration",
        )
        config = load_model_config(manifest, selected)
        after_hash = _sha256_file(
            selected,
            root=output_dir,
            code="deep_model_config_unsafe",
            label="Deep-learning model configuration",
        )
        if before_hash != after_hash:
            raise ExplainabilityUnavailable(
                "deep_model_config_changed",
                "The deep-learning model configuration changed while it was loaded.",
            )
    except ExplainabilityUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - convert an input failure to a closed status
        raise ExplainabilityUnavailable(
            "deep_model_config_invalid",
            "The deep-learning model configuration could not be validated.",
        ) from exc
    return config, selected


def _validate_model_config(config: Dict[str, object]) -> str:
    from medradiomics.models.deep_learning.torch_backbones import is_3d_model

    engine = str(config.get("engine", "torch") or "torch").strip().lower()
    model_id = str(config.get("modelId", "") or "").strip().lower()
    if engine not in {"torch", "real", "model"}:
        raise ExplainabilityUnavailable(
            "precomputed_or_interface_model",
            "Explainability requires a weight-backed torch model; precomputed/interface features are insufficient.",
        )
    if is_3d_model(config):
        raise ExplainabilityUnavailable(
            "three_dimensional_model_not_supported",
            "The current evidence-safe renderer supports 2D CNNs only.",
        )
    if model_id not in SUPPORTED_MODEL_IDS:
        raise ExplainabilityUnavailable(
            "model_family_not_supported",
            "Only product-supported torchvision 2D backbones can be explained safely.",
        )
    return model_id


def _validate_deep_feature_evidence(
    output_dir: Path,
    model_id: str,
) -> Dict[str, object]:
    summary_path = output_dir / "deep_feature_summary.json"
    summary = _read_json(
        summary_path,
        "deep_feature_summary_missing",
        "Deep-feature summary",
        root=output_dir,
    )
    summary_model = str(summary.get("modelId", "") or "").strip().lower()
    if summary_model != str(model_id).lower():
        raise ExplainabilityUnavailable(
            "deep_feature_model_mismatch",
            "The deep-feature summary and selected model configuration do not identify the same model.",
        )
    mode = str(summary.get("mode", "") or "").strip().lower()
    if mode != "torch_inference":
        raise ExplainabilityUnavailable(
            "deep_feature_source_not_weight_backed",
            "Only weight-backed torch inference features can be explained from source images.",
        )
    if not bool(summary.get("weightsLoaded")):
        raise ExplainabilityUnavailable(
            "deep_feature_weights_not_proven",
            "The deep-feature summary does not prove that model weights were loaded.",
        )
    feature_path_text = str(summary.get("output", "") or "").strip()
    feature_path = (
        _declared_output_path(feature_path_text, output_dir)
        if feature_path_text
        else output_dir / "deep_features.csv"
    )
    feature_path = _output_file_if_present(
        feature_path,
        output_dir,
        "deep_feature_table_unsafe",
        "Deep-feature table",
    )
    if feature_path is None:
        raise ExplainabilityUnavailable(
            "deep_feature_table_missing",
            "The weight-backed deep-feature table is missing.",
        )
    return {
        "summaryPath": summary_path,
        "summarySha256": _sha256_file(
            summary_path,
            root=output_dir,
            label="Deep-feature summary",
        ),
        "featurePath": feature_path,
        "featureSha256": _sha256_file(
            feature_path,
            root=output_dir,
            label="Deep-feature table",
        ),
        "researchReadiness": str(summary.get("researchReadiness", "") or ""),
    }


def _prediction_candidates(
    output_dir: Path,
    analysis_summary: Dict[str, object],
    task: str,
) -> List[Tuple[Path, str, bool, bool]]:
    candidates: List[Tuple[Path, str, bool, bool]] = []
    canonical_oof = output_dir / "advanced_validation" / (
        "oof_predictions.csv" if task == "classification" else "oof_risk_scores.csv"
    )
    for key in ("evaluationPredictionPath", "predictionPath"):
        value = str(analysis_summary.get(key, "") or "").strip()
        if value:
            path = _declared_output_path(value, output_dir)
            is_canonical_oof = _same_lexical_path(path, canonical_oof)
            candidates.append(
                (
                    path,
                    "advanced_oof" if is_canonical_oof else "analysis_evaluation",
                    is_canonical_oof,
                    True,
                )
            )
    if not candidates:
        if task == "classification":
            candidates.append(
                (
                    output_dir / "analysis" / "classification_predictions.csv",
                    "analysis_evaluation",
                    False,
                    False,
                )
            )
        else:
            candidates.append(
                (
                    output_dir / "analysis" / "survival_evaluation_predictions.csv",
                    "analysis_evaluation",
                    False,
                    False,
                )
            )
    unique: List[Tuple[Path, str, bool, bool]] = []
    seen = set()
    for path, source, is_canonical_oof, is_explicit in candidates:
        key = os.path.normcase(str(_absolute_path(path)))
        if key in seen:
            continue
        seen.add(key)
        unique.append((path, source, is_canonical_oof, is_explicit))
    return unique


def _load_prediction_evidence(
    output_dir: Path,
    analysis_summary: Dict[str, object],
    task: str,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    for path, source, canonical_oof, is_explicit in _prediction_candidates(
        output_dir,
        analysis_summary,
        task,
    ):
        safe_path = _output_file_if_present(
            path,
            output_dir,
            "prediction_evidence_unsafe",
            "Held-out/OOF prediction evidence",
        )
        if safe_path is None:
            if is_explicit:
                raise ExplainabilityUnavailable(
                    "heldout_oof_predictions_missing",
                    "The explicitly declared held-out/OOF prediction table is missing.",
                )
            continue
        try:
            payload = _read_regular_bytes(
                safe_path,
                "prediction_evidence_unsafe",
                "Held-out/OOF prediction evidence",
                root=output_dir,
            )
            frame = pd.read_csv(
                io.BytesIO(payload),
                encoding="utf-8-sig",
                keep_default_na=False,
            )
        except ExplainabilityUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 - explicit evidence fails closed
            if is_explicit:
                raise ExplainabilityUnavailable(
                    "heldout_oof_predictions_invalid",
                    "The explicitly declared held-out/OOF prediction table is invalid.",
                ) from exc
            continue
        if "ID" not in frame.columns or frame.empty:
            continue
        identifiers = frame["ID"].astype(str).str.strip()
        frame = frame.loc[identifiers.ne("")].copy()
        frame["ID"] = identifiers.loc[identifiers.ne("")]
        if frame["ID"].duplicated().any():
            continue
        if "split" in frame.columns:
            split = frame["split"].astype(str).str.strip().str.lower()
            frame = frame.loc[split.isin(ALLOWED_SPLITS)].copy()
        elif not canonical_oof:
            continue
        if frame.empty:
            continue
        return frame.reset_index(drop=True), {
            "source": source,
            "path": safe_path,
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
    raise ExplainabilityUnavailable(
        "heldout_oof_predictions_missing",
        "No held-out or out-of-fold prediction table is available for case selection.",
    )


def _load_matched_queue(
    manifest: Dict[str, object],
    output_dir: Path,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    outputs = manifest.get("outputs", {})
    value = (
        str(outputs.get("preprocessedQueue") or outputs.get("matchedCohort", ""))
        if isinstance(outputs, dict)
        else ""
    )
    if not value.strip():
        raise ExplainabilityUnavailable(
            "preprocessed_queue_missing",
            "The current run manifest does not declare a preprocessed model-input queue.",
        )
    path = _output_file_if_present(
        _declared_output_path(value, output_dir),
        output_dir,
        "preprocessed_queue_unsafe",
        "Preprocessed model-input queue",
    )
    if path is None:
        raise ExplainabilityUnavailable(
            "preprocessed_queue_missing",
            "The current run preprocessed model-input queue is missing.",
        )
    payload = _read_regular_bytes(
        path,
        "preprocessed_queue_unsafe",
        "Preprocessed model-input queue",
        root=output_dir,
    )
    try:
        table = pd.read_csv(io.BytesIO(payload), encoding="utf-8-sig")
    except Exception as exc:  # noqa: BLE001
        raise ExplainabilityUnavailable(
            "preprocessed_queue_invalid",
            "The current run preprocessed model-input queue could not be parsed.",
        ) from exc
    if "status" in table.columns:
        table = table.loc[
            table["status"].isin(["matched", "preprocessed", "copied"])
        ].copy()
    if "ID" not in table.columns:
        raise ExplainabilityUnavailable(
            "preprocessed_queue_invalid",
            "The current run preprocessed model-input queue lacks the ID column.",
        )
    from medradiomics.pipeline.step_deep_learning.extract_deep_features import normalize_id_series

    table["ID"] = normalize_id_series(table["ID"])
    if table["ID"].astype(str).str.strip().eq("").any() or table["ID"].duplicated().any():
        raise ExplainabilityUnavailable(
            "preprocessed_queue_invalid",
            "The current run preprocessed model-input queue has blank or duplicate IDs.",
        )
    if table.empty:
        raise ExplainabilityUnavailable(
            "preprocessed_queue_invalid",
            "The current run preprocessed model-input queue is empty.",
        )
    return table, {
        "path": path,
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def _first_existing_column(frame: pd.DataFrame, names: Iterable[str]) -> str:
    lowered = {str(column).lower(): str(column) for column in frame.columns}
    for name in names:
        if str(name).lower() in lowered:
            return lowered[str(name).lower()]
    return ""


def _numeric_series(frame: pd.DataFrame, names: Iterable[str]) -> pd.Series:
    column = _first_existing_column(frame, names)
    if not column:
        return pd.Series([float("nan")] * len(frame), index=frame.index, dtype=float)
    return pd.to_numeric(frame[column], errors="coerce")


def _hashed_identifier_order(value: object) -> str:
    return hashlib.sha256(str(value).strip().encode("utf-8")).hexdigest()


def _select_evidence_cases(
    evidence: pd.DataFrame,
    task: str,
    analysis_summary: Dict[str, object],
    max_cases: int,
) -> pd.DataFrame:
    limit = max(1, int(max_cases or 1))
    working = evidence.copy().reset_index(drop=True)
    working["__order"] = working["ID"].map(_hashed_identifier_order)
    selected: List[int] = []

    if task == "classification":
        positive = str(analysis_summary.get("positiveClass", "") or "").strip()
        target_col = _first_existing_column(working, ("target", "actual", "label", "y_true"))
        predicted_col = _first_existing_column(
            working,
            ("predicted_class", "predictedClass", "prediction", "y_pred"),
        )
        score = _numeric_series(
            working,
            (
                "probability_positive",
                "probabilityPositive",
                "positiveProbability",
                "prob_%s" % positive if positive else "",
            ),
        )
        working["__score"] = score
        if target_col:
            labels = working[target_col].astype(str).str.strip()
            positive_mask = labels.eq(positive) if positive else pd.Series(False, index=working.index)
            if not positive or not positive_mask.any():
                unique = sorted(value for value in labels.unique() if value)
                if len(unique) == 2:
                    positive = unique[-1]
                    positive_mask = labels.eq(positive)
            negative_mask = ~positive_mask
            comparison_masks = []
            if predicted_col:
                predicted = working[predicted_col].astype(str).str.strip()
                correct = labels.eq(predicted)
                # Deterministic TP/TN/FN/FP coverage makes the atlas useful for
                # both class and correct/error comparison without cherry-picking
                # individual cases.  Empty strata are simply skipped.
                comparison_masks = [
                    positive_mask & correct,
                    negative_mask & correct,
                    positive_mask & ~correct,
                    negative_mask & ~correct,
                ]
            else:
                comparison_masks = [positive_mask, negative_mask]
            for mask in comparison_masks:
                subset = working.loc[mask].sort_values("__order")
                if not subset.empty:
                    selected.append(int(subset.index[0]))
        remaining = working.loc[~working.index.isin(selected)].copy()
        remaining["__uncertainty"] = (remaining["__score"] - 0.5).abs()
        remaining = remaining.sort_values(["__uncertainty", "__order"], na_position="last")
    else:
        event = _numeric_series(working, ("event", "status", "observed"))
        score = _numeric_series(
            working,
            ("risk_score", "riskScore", "eventProbability", "probability", "prediction"),
        )
        working["__event"] = event
        working["__score"] = score
        for value in (1.0, 0.0):
            subset = working.loc[working["__event"].eq(value)].sort_values("__order")
            if not subset.empty:
                selected.append(int(subset.index[0]))
        remaining = working.loc[~working.index.isin(selected)].copy()
        median = float(score.median()) if score.notna().any() else 0.0
        remaining["__risk_extreme"] = (remaining["__score"] - median).abs()
        remaining = remaining.sort_values(["__risk_extreme", "__order"], ascending=[False, True])

    for index in remaining.index:
        if len(selected) >= limit:
            break
        selected.append(int(index))
    if not selected:
        raise ExplainabilityUnavailable(
            "heldout_oof_cases_empty",
            "The evaluation evidence contains no selectable cases.",
        )
    return working.loc[selected[:limit]].drop(
        columns=[column for column in working.columns if str(column).startswith("__")],
        errors="ignore",
    ).reset_index(drop=True)


def _classification_case_metadata(
    evidence_row: pd.Series,
    analysis_summary: Dict[str, object],
) -> Dict[str, object]:
    """Return de-identified truth/prediction labels for scientific grouping."""

    frame = evidence_row.to_frame().T
    target_col = _first_existing_column(frame, ("target", "actual", "label", "y_true"))
    predicted_col = _first_existing_column(
        frame,
        ("predicted_class", "predictedClass", "prediction", "y_pred"),
    )
    actual = str(evidence_row.get(target_col, "") or "").strip() if target_col else ""
    predicted = (
        str(evidence_row.get(predicted_col, "") or "").strip()
        if predicted_col
        else ""
    )
    positive = str(
        analysis_summary.get("positiveClass", "")
        or evidence_row.get("positive_class", "")
        or ""
    ).strip()
    negative = str(analysis_summary.get("negativeClass", "") or "").strip()
    correct = bool(actual and predicted and actual == predicted)
    outcome_group = ""
    comparison_group = ""
    if actual:
        if positive:
            outcome_group = "positive" if actual == positive else "negative"
            if predicted:
                if actual == positive:
                    comparison_group = "TP" if correct else "FN"
                else:
                    comparison_group = "TN" if correct else "FP"
        else:
            outcome_group = "class:%s" % actual
            comparison_group = "correct" if correct else "incorrect" if predicted else ""
    threshold = _finite_or_none(analysis_summary.get("decisionThreshold"))
    return {
        "actualClass": actual,
        "predictedClass": predicted,
        "positiveClass": positive,
        "negativeClass": negative,
        "outcomeGroup": outcome_group,
        "predictionStatus": "correct" if correct else "incorrect" if predicted else "unavailable",
        "comparisonGroup": comparison_group,
        "decisionThreshold": threshold,
        "thresholdSource": str(analysis_summary.get("thresholdSource", "") or ""),
    }


def _model_artifact_path(output_dir: Path, task: str) -> Path:
    filename = "classifier.pkl" if task == "classification" else "cox_model.pkl"
    return output_dir / "analysis" / filename


def _load_downstream_bundle(output_dir: Path, task: str):
    path = _model_artifact_path(output_dir, task)
    safe_path = _output_file_if_present(
        path,
        output_dir,
        "downstream_fusion_model_unsafe",
        "Downstream fusion model",
    )
    if safe_path is None:
        raise ExplainabilityUnavailable(
            "downstream_fusion_model_missing",
            "The fitted downstream fusion model is missing.",
        )
    try:
        import joblib

        payload = _read_regular_bytes(
            safe_path,
            "downstream_fusion_model_unsafe",
            "Downstream fusion model",
            root=output_dir,
        )
        bundle = joblib.load(io.BytesIO(payload))
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, ExplainabilityUnavailable):
            raise
        raise ExplainabilityUnavailable(
            "downstream_fusion_model_invalid",
            "The fitted downstream fusion model could not be loaded.",
        ) from exc
    if not isinstance(bundle, dict):
        raise ExplainabilityUnavailable(
            "downstream_fusion_model_invalid",
            "The fitted downstream fusion artifact has an unsupported schema.",
        )
    return bundle, safe_path, hashlib.sha256(payload).hexdigest()


def _support_names(names: List[str], transformer) -> List[str]:
    if transformer is None or not hasattr(transformer, "get_support"):
        return names
    support = list(transformer.get_support())
    if len(support) != len(names):
        raise ValueError("feature selector support length mismatch")
    return [name for name, keep in zip(names, support) if bool(keep)]


def _embedding_identity(feature: str, model_id: str) -> Optional[int]:
    match = DEEP_FEATURE_PATTERN.match(str(feature))
    if not match or match.group("model").lower() != str(model_id).lower():
        return None
    try:
        index = int(match.group("index")) - 1
    except ValueError:
        return None
    return index if index >= 0 else None


def _classification_mapping(
    bundle: Dict[str, object],
    model_id: str,
    analysis_summary: Dict[str, object],
) -> Dict[str, object]:
    import numpy as np

    pipeline = bundle.get("pipeline")
    names = [str(value) for value in bundle.get("featureColumns", [])]
    if pipeline is None or not names or not hasattr(pipeline, "named_steps"):
        return {"available": False, "reason": "classifier_pipeline_schema_unmappable"}
    steps = pipeline.named_steps
    imputer = steps.get("imputer")
    impute_values = list(getattr(imputer, "statistics_", [float("nan")] * len(names)))
    if len(impute_values) != len(names):
        impute_values = [float("nan")] * len(names)
    impute_map = {name: value for name, value in zip(names, impute_values)}
    try:
        names = _support_names(names, steps.get("variance"))
        names = _support_names(names, steps.get("select"))
    except ValueError:
        return {"available": False, "reason": "classifier_feature_selector_unmappable"}
    estimator = steps.get("model")
    coefficients = np.asarray(getattr(estimator, "coef_", []), dtype=float)
    if coefficients.ndim != 2 or coefficients.shape[1] != len(names):
        return {"available": False, "reason": "classifier_coefficients_unmappable"}
    positive_index = bundle.get("positiveClassIndex", analysis_summary.get("positiveClassIndex"))
    try:
        positive_index = int(positive_index)
    except (TypeError, ValueError):
        positive_index = 1 if coefficients.shape[0] == 1 else -1
    if coefficients.shape[0] == 1:
        signed = coefficients[0] * (-1.0 if positive_index == 0 else 1.0)
    elif 0 <= positive_index < coefficients.shape[0]:
        signed = coefficients[positive_index]
    else:
        return {"available": False, "reason": "classifier_target_class_unmappable"}
    scaler = steps.get("scale")
    centers = np.asarray(getattr(scaler, "mean_", np.zeros(len(names))), dtype=float)
    scales = np.asarray(getattr(scaler, "scale_", np.ones(len(names))), dtype=float)
    if centers.shape[0] != len(names) or scales.shape[0] != len(names):
        return {"available": False, "reason": "classifier_scaler_unmappable"}
    scales[~np.isfinite(scales) | (np.abs(scales) <= 1e-12)] = 1.0
    records = []
    for index, name in enumerate(names):
        embedding_index = _embedding_identity(name, model_id)
        records.append(
            {
                "feature": name,
                "embeddingIndex": embedding_index,
                "scaledCoefficient": float(signed[index]),
                "rawCoefficient": float(signed[index] / scales[index]),
                "center": float(centers[index]),
                "scale": float(scales[index]),
                "imputeValue": _finite_or_none(impute_map.get(name)),
            }
        )
    positive = str(
        bundle.get("positiveClass", analysis_summary.get("positiveClass", "")) or ""
    )
    has_deep = any(record["embeddingIndex"] is not None for record in records)
    return {
        "available": has_deep,
        "reason": (
            ""
            if has_deep
            else (
                "downstream_model_has_no_mappable_deep_features"
                if records
                else "classifier_features_empty"
            )
        ),
        "task": "classification",
        "target": "fusion_logit_for:%s" % (positive or "configured_positive_class"),
        "records": records,
    }


def _survival_mapping(bundle: Dict[str, object], model_id: str) -> Dict[str, object]:
    model = bundle.get("model")
    params = getattr(model, "params_", None)
    if params is None:
        return {"available": False, "reason": "cox_coefficients_unmappable"}
    try:
        coefficient_map = {str(key): float(value) for key, value in params.items()}
    except Exception:  # noqa: BLE001
        return {"available": False, "reason": "cox_coefficients_unmappable"}
    candidates = [str(value) for value in bundle.get("candidateFeatures", coefficient_map.keys())]
    medians = dict(bundle.get("medians", {}) or {})
    means = dict(bundle.get("means", {}) or {})
    stds = dict(bundle.get("stds", {}) or {})
    records = []
    for name in candidates:
        if name not in coefficient_map:
            continue
        scale = _finite_or_default(stds.get(name), 1.0)
        if abs(scale) <= 1e-12:
            scale = 1.0
        coefficient = float(coefficient_map[name])
        records.append(
            {
                "feature": name,
                "embeddingIndex": _embedding_identity(name, model_id),
                "scaledCoefficient": coefficient,
                "rawCoefficient": coefficient / scale,
                "center": _finite_or_default(means.get(name), 0.0),
                "scale": scale,
                "imputeValue": _finite_or_none(medians.get(name)),
            }
        )
    has_deep = any(record["embeddingIndex"] is not None for record in records)
    return {
        "available": has_deep,
        "reason": (
            ""
            if has_deep
            else (
                "downstream_model_has_no_mappable_deep_features"
                if records
                else "cox_features_empty"
            )
        ),
        "task": "survival",
        "target": "cox_log_partial_hazard",
        "records": records,
    }


def _finite_or_none(value) -> Optional[float]:
    try:
        converted = float(value)
        return converted if math.isfinite(converted) else None
    except (TypeError, ValueError):
        return None


def _finite_or_default(value, default: float) -> float:
    converted = _finite_or_none(value)
    return float(default) if converted is None else converted


def _downstream_mapping(
    bundle: Dict[str, object],
    task: str,
    model_id: str,
    analysis_summary: Dict[str, object],
) -> Dict[str, object]:
    if task == "classification":
        return _classification_mapping(bundle, model_id, analysis_summary)
    return _survival_mapping(bundle, model_id)


def _target_weights(mapping: Dict[str, object], feature_dim: int):
    import numpy as np

    weights = np.zeros(int(feature_dim), dtype="float32")
    mapped = []
    for record in mapping.get("records", []) or []:
        index = record.get("embeddingIndex")
        if index is None:
            continue
        index = int(index)
        coefficient = _finite_or_default(record.get("rawCoefficient"), 0.0)
        if 0 <= index < len(weights) and abs(coefficient) > 1e-15:
            weights[index] += coefficient
            mapped.append(record)
    if not mapped:
        return None, []
    return weights, mapped


def _fused_embedding_records(columns: Iterable[object], model_id: str) -> List[Dict[str, object]]:
    records = []
    for column in columns:
        name = str(column)
        index = _embedding_identity(name, model_id)
        if index is not None:
            records.append({"feature": name, "embeddingIndex": int(index)})
    return sorted(records, key=lambda item: int(item["embeddingIndex"]))


def _verify_embedding_binding(
    embedding,
    fused_row: pd.Series,
    records: Sequence[Dict[str, object]],
) -> Tuple[bool, Optional[float], int]:
    values = embedding.detach().cpu().reshape(-1).numpy()
    errors = []
    for record in records:
        index = int(record["embeddingIndex"])
        observed = _finite_or_none(fused_row.get(str(record["feature"])))
        if observed is None or not 0 <= index < len(values):
            continue
        expected = float(values[index])
        error = abs(expected - observed)
        tolerance = 1e-5 + 1e-4 * max(abs(expected), abs(observed))
        errors.append((error, tolerance))
    if not errors:
        return False, None, 0
    maximum = max(error for error, _tolerance in errors)
    valid = all(error <= tolerance for error, tolerance in errors)
    return bool(valid), float(maximum), len(errors)


def _row_contribution(mapping: Dict[str, object], row: pd.Series) -> Tuple[Optional[float], Optional[float]]:
    contributions = []
    deep = []
    for record in mapping.get("records", []) or []:
        feature = str(record.get("feature", ""))
        value = _finite_or_none(row.get(feature))
        if value is None:
            value = _finite_or_none(record.get("imputeValue"))
        if value is None:
            continue
        center = _finite_or_default(record.get("center"), 0.0)
        scale = _finite_or_default(record.get("scale"), 1.0)
        if abs(scale) <= 1e-12:
            scale = 1.0
        coefficient = _finite_or_default(record.get("scaledCoefficient"), 0.0)
        contribution = coefficient * ((value - center) / scale)
        contributions.append(contribution)
        if record.get("embeddingIndex") is not None:
            deep.append(contribution)
    if not deep:
        return None, None
    deep_value = float(sum(deep))
    denominator = float(sum(abs(value) for value in contributions))
    share = float(sum(abs(value) for value in deep) / denominator) if denominator > 1e-12 else 0.0
    return deep_value, share


def _state_dict_sha256(model) -> str:
    digest = hashlib.sha256()
    state = model.state_dict()
    for name in sorted(state):
        tensor = state[name].detach().cpu().contiguous()
        digest.update(str(name).encode("utf-8"))
        digest.update(str(tuple(tensor.shape)).encode("ascii"))
        digest.update(str(tensor.dtype).encode("ascii"))
        digest.update(tensor.numpy().tobytes())
    return digest.hexdigest()


def _load_branch_head(config: Dict[str, object], runtime: Dict[str, object], feature_dim: int):
    from medradiomics.models.deep_learning.torch_backbones import resolve_weight_path

    torch = runtime["torch"]
    nn = runtime["nn"]
    device = runtime["device"]
    path = resolve_weight_path(config)
    if path is None:
        return None, {}
    expected_hash = str(runtime.get("weightSha256", "") or "")
    try:
        before_hash = _sha256_file(
            path,
            code="model_weights_unsafe",
            label="Deep-learning model checkpoint",
        )
        if expected_hash and before_hash != expected_hash:
            raise ExplainabilityUnavailable(
                "model_weights_changed",
                "The deep-learning checkpoint changed before the trained head was loaded.",
            )
        checkpoint = torch.load(str(path), map_location=device)
        after_hash = _sha256_file(
            path,
            code="model_weights_unsafe",
            label="Deep-learning model checkpoint",
        )
        if before_hash != after_hash:
            raise ExplainabilityUnavailable(
                "model_weights_changed",
                "The deep-learning checkpoint changed while the trained head was loaded.",
            )
    except ExplainabilityUnavailable:
        raise
    except Exception:  # noqa: BLE001
        return None, {}
    if not isinstance(checkpoint, dict) or not isinstance(checkpoint.get("head_state_dict"), dict):
        return None, {}
    dataset = checkpoint.get("dataset", {}) if isinstance(checkpoint.get("dataset", {}), dict) else {}
    num_outputs = int(dataset.get("numOutputs", 0) or 0)
    if num_outputs <= 0:
        state = checkpoint["head_state_dict"]
        weight = state.get("weight") if isinstance(state, dict) else None
        num_outputs = int(weight.shape[0]) if weight is not None and hasattr(weight, "shape") else 0
    if num_outputs <= 0:
        return None, {}
    head = nn.Linear(int(feature_dim), num_outputs).to(device)
    try:
        head.load_state_dict(checkpoint["head_state_dict"], strict=True)
    except Exception:  # noqa: BLE001
        return None, {}
    head.eval()
    return head, {"dataset": dataset, "numOutputs": num_outputs}


def _load_runtime_model(config: Dict[str, object], queue: pd.DataFrame) -> Dict[str, object]:
    from medradiomics.models.deep_learning.torch_backbones import (
        build_torch_model,
        import_torch_stack,
        load_torch_weights,
        resolve_device,
        resolve_weight_path,
    )
    from medradiomics.pipeline.step_deep_learning.extract_deep_features import infer_channel_info

    np, sitk, torch, nn, F = import_torch_stack()
    device = resolve_device(torch, config)
    channel_info = infer_channel_info(queue)
    max_channels = int(channel_info.get("maxInputChannels", 1) or 1)
    model, feature_dim, model_meta = build_torch_model(
        config, torch, nn, input_channels=max_channels
    )
    model.to(device)
    weight_path = resolve_weight_path(config)
    weight_hash_before = (
        _sha256_file(
            weight_path,
            code="model_weights_unsafe",
            label="Deep-learning model checkpoint",
        )
        if weight_path is not None
        else ""
    )
    weight_meta = load_torch_weights(
        model,
        weight_path,
        torch,
        device,
        model_meta=model_meta,
    )
    if not bool(weight_meta.get("weightsLoaded")):
        raise ExplainabilityUnavailable(
            "model_weights_not_loaded",
            "A randomly initialized architecture is not valid explainability evidence.",
        )
    model.eval()
    if weight_path is not None:
        weight_hash_after = _sha256_file(
            weight_path,
            code="model_weights_unsafe",
            label="Deep-learning model checkpoint",
        )
        if weight_hash_before != weight_hash_after:
            raise ExplainabilityUnavailable(
                "model_weights_changed",
                "The deep-learning checkpoint changed while model weights were loaded.",
            )
    runtime = {
        "np": np,
        "sitk": sitk,
        "torch": torch,
        "nn": nn,
        "F": F,
        "device": device,
        "model": model,
        "featureDim": int(feature_dim),
        "modelMeta": model_meta,
        "weightMeta": weight_meta,
        "channelInfo": channel_info,
        "weightPath": weight_path,
        "weightSha256": weight_hash_before or _state_dict_sha256(model),
    }
    head, head_meta = _load_branch_head(config, runtime, int(feature_dim))
    runtime["head"] = head
    runtime["headMeta"] = head_meta
    return runtime


def _last_conv_layer(model, model_id: str):
    if model_id in {"resnet18", "resnet50"}:
        layer = getattr(model, "layer4", None)
        if layer is not None and len(layer):
            return layer[-1]
    if model_id in {"densenet121", "efficientnet_b0"}:
        return getattr(model, "features", None)
    return None


def _prepare_case_tensor(row: pd.Series, config: Dict[str, object], runtime: Dict[str, object]):
    from medradiomics.pipeline.step_deep_learning.extract_deep_features import prepare_2d_tensor

    return prepare_2d_tensor(
        row,
        config,
        runtime["np"],
        runtime["sitk"],
        runtime["torch"],
        runtime["F"],
        runtime["device"],
    )


def _source_files(row: pd.Series) -> List[Tuple[str, Path]]:
    files: List[Tuple[str, Path]] = []
    try:
        from medradiomics.pipeline.step_deep_learning.extract_deep_features import channel_entries_from_row

        entries = channel_entries_from_row(row)
    except Exception:  # noqa: BLE001 - legacy fallback below
        entries = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for role, key in (("image", "image_path"), ("mask", "mask_path")):
            value = str(entry.get(key, "") or "").strip()
            if value:
                files.append((role, Path(value)))
    if not files:
        for role, key in (("image", "image_path"), ("mask", "mask_path")):
            value = str(row.get(key, "") or "").strip()
            if value:
                files.append((role, Path(value)))
    unique = []
    seen = set()
    for role, path in files:
        marker = (role, str(path))
        if marker not in seen:
            unique.append((role, path))
            seen.add(marker)
    return unique


def _input_sha256(row: pd.Series) -> Tuple[str, int]:
    digest = hashlib.sha256()
    files = _source_files(row)
    if not files:
        raise ExplainabilityUnavailable(
            "case_input_provenance_missing",
            "A selected case has no auditable image/mask source files.",
        )
    count = 0
    for role, path in files:
        digest.update(role.encode("ascii"))
        digest.update(
            bytes.fromhex(
                _sha256_file(
                    path,
                    code="case_input_provenance_missing",
                    label="Selected case image/mask source file",
                )
            )
        )
        count += 1
    return digest.hexdigest(), count


def _embedding(model, tensor):
    output = model(tensor)
    if isinstance(output, (list, tuple)):
        output = output[0]
    return output.reshape(output.shape[0], -1)


def _normalize_positive_map(values):
    import numpy as np

    array = np.asarray(values, dtype=float)
    array[~np.isfinite(array)] = 0.0
    minimum = float(array.min()) if array.size else 0.0
    maximum = float(array.max()) if array.size else 0.0
    if maximum - minimum <= 1e-12:
        return np.zeros_like(array, dtype=float), minimum, maximum
    normalized = (array - minimum) / (maximum - minimum)
    return normalized, minimum, maximum


def _compute_attention(
    runtime: Dict[str, object],
    tensor,
    model_id: str,
    target_weights,
) -> Dict[str, object]:
    torch = runtime["torch"]
    F = runtime["F"]
    model = runtime["model"]
    working = tensor.detach().clone().to(runtime["device"])
    working.requires_grad_(True)
    activation_holder: Dict[str, object] = {}
    layer = _last_conv_layer(model, model_id) if target_weights is not None else None

    def forward_hook(_module, _inputs, output):
        value = output[0] if isinstance(output, (list, tuple)) else output
        activation_holder["value"] = value
        if hasattr(value, "retain_grad"):
            value.retain_grad()

    handle = layer.register_forward_hook(forward_hook) if layer is not None else None
    try:
        model.zero_grad()
        embedding = _embedding(model, working)
        if target_weights is not None:
            weights_tensor = torch.as_tensor(
                target_weights,
                dtype=embedding.dtype,
                device=embedding.device,
            ).reshape(1, -1)
            if weights_tensor.shape[1] != embedding.shape[1]:
                raise ExplainabilityUnavailable(
                    "deep_feature_dimension_mismatch",
                    "Fusion coefficients do not match the deep embedding dimension.",
                )
            target = (embedding * weights_tensor).sum()
            target_label = "fusion_deep_linear_component"
        else:
            target = torch.sqrt(torch.clamp((embedding * embedding).sum(), min=1e-12))
            target_label = "backbone_embedding_l2"
        target.backward()
        raw_map = None
        method = ""
        grad_cam_plus_plus_map = None
        grad_cam_plus_plus_method = "unavailable_for_non_grad_cam_attribution"
        grad_cam_plus_plus_raw_min = None
        grad_cam_plus_plus_raw_max = None
        if target_weights is not None and "value" in activation_holder:
            activation = activation_holder["value"]
            gradient = getattr(activation, "grad", None)
            if gradient is not None and activation.dim() == 4:
                channel_weight = gradient.mean(dim=(2, 3), keepdim=True)
                cam = torch.relu((channel_weight * activation).sum(dim=1, keepdim=True))
                cam = F.interpolate(
                    cam,
                    size=tuple(working.shape[-2:]),
                    mode="bilinear",
                    align_corners=False,
                )
                candidate = cam[0, 0].detach().cpu().numpy()
                if float(candidate.max()) - float(candidate.min()) > 1e-12:
                    raw_map = candidate
                    method = "grad_cam_fusion_linear_target"

                # Grad-CAM++ retains the spatial gradient contribution rather
                # than collapsing it to a single mean channel weight.  This is
                # the standard first-gradient implementation used for ReLU CNNs:
                # alpha = g^2 / (2g^2 + sum(A*g^3)); w = sum(alpha*ReLU(g)).
                gradient_squared = gradient.pow(2)
                gradient_cubed = gradient_squared * gradient
                denominator = 2.0 * gradient_squared + (
                    activation * gradient_cubed
                ).sum(dim=(2, 3), keepdim=True)
                epsilon = torch.finfo(gradient.dtype).eps
                alpha = torch.where(
                    denominator.abs() > epsilon,
                    gradient_squared / denominator,
                    torch.zeros_like(gradient_squared),
                )
                plus_weights = (alpha * torch.relu(gradient)).sum(
                    dim=(2, 3),
                    keepdim=True,
                )
                plus_cam = torch.relu(
                    (plus_weights * activation).sum(dim=1, keepdim=True)
                )
                plus_cam = F.interpolate(
                    plus_cam,
                    size=tuple(working.shape[-2:]),
                    mode="bilinear",
                    align_corners=False,
                )
                plus_candidate = plus_cam[0, 0].detach().cpu().numpy()
                (
                    normalized_plus,
                    plus_minimum,
                    plus_maximum,
                ) = _normalize_positive_map(plus_candidate)
                if plus_maximum - plus_minimum > 1e-12:
                    grad_cam_plus_plus_map = normalized_plus
                    grad_cam_plus_plus_method = (
                        "grad_cam_plus_plus_fusion_linear_target"
                    )
                    grad_cam_plus_plus_raw_min = plus_minimum
                    grad_cam_plus_plus_raw_max = plus_maximum
        if raw_map is None:
            gradient = working.grad
            if gradient is None:
                raise ExplainabilityUnavailable(
                    "input_gradient_unavailable",
                    "The selected model did not expose usable input gradients.",
                )
            raw_map = gradient.detach().abs().mean(dim=1)[0].cpu().numpy()
            method = (
                "input_gradient_fusion_linear_target"
                if target_weights is not None
                else "input_gradient_backbone_embedding_l2"
            )
        normalized, minimum, maximum = _normalize_positive_map(raw_map)
        return {
            "map": normalized,
            "rawMin": minimum,
            "rawMax": maximum,
            "method": method,
            "gradCamPlusPlusMap": grad_cam_plus_plus_map,
            "gradCamPlusPlusMethod": grad_cam_plus_plus_method,
            "gradCamPlusPlusRawMin": grad_cam_plus_plus_raw_min,
            "gradCamPlusPlusRawMax": grad_cam_plus_plus_raw_max,
            "target": target_label,
            "targetValue": float(target.detach().cpu().item()),
            "embedding": embedding.detach(),
            "tensor": working.detach(),
        }
    finally:
        if handle is not None:
            handle.remove()


def _target_scores(runtime: Dict[str, object], batch, target_weights):
    torch = runtime["torch"]
    embedding = _embedding(runtime["model"], batch)
    if target_weights is not None:
        weights = torch.as_tensor(
            target_weights,
            dtype=embedding.dtype,
            device=embedding.device,
        ).reshape(1, -1)
        return (embedding * weights).sum(dim=1)
    return torch.sqrt(torch.clamp((embedding * embedding).sum(dim=1), min=1e-12))


def _occlusion_attribution(
    runtime: Dict[str, object],
    tensor,
    target_weights,
    grid_size: int = 6,
    batch_size: int = 8,
) -> Dict[str, object]:
    import numpy as np

    torch = runtime["torch"]
    model_input = tensor.detach().clone().to(runtime["device"])
    height, width = int(model_input.shape[-2]), int(model_input.shape[-1])
    grid = max(2, min(int(grid_size), height, width))
    y_edges = np.linspace(0, height, grid + 1).astype(int)
    x_edges = np.linspace(0, width, grid + 1).astype(int)
    baseline = model_input.median(dim=-1, keepdim=True).values.median(dim=-2, keepdim=True).values
    patches = []
    spans = []
    for row in range(grid):
        for column in range(grid):
            occluded = model_input.clone()
            y0, y1 = int(y_edges[row]), int(y_edges[row + 1])
            x0, x1 = int(x_edges[column]), int(x_edges[column + 1])
            occluded[:, :, y0:y1, x0:x1] = baseline
            patches.append(occluded)
            spans.append((y0, y1, x0, x1))
    with torch.no_grad():
        base_score = float(_target_scores(runtime, model_input, target_weights)[0].cpu().item())
        scores = []
        for start in range(0, len(patches), max(1, int(batch_size))):
            batch = torch.cat(patches[start : start + max(1, int(batch_size))], dim=0)
            scores.extend(_target_scores(runtime, batch, target_weights).detach().cpu().tolist())
    if not math.isfinite(base_score) or not all(math.isfinite(float(value)) for value in scores):
        raise ExplainabilityUnavailable(
            "patch_occlusion_nonfinite",
            "Grid occlusion produced non-finite model scores.",
        )
    attribution = np.zeros((height, width), dtype=float)
    for score, span in zip(scores, spans):
        y0, y1, x0, x1 = span
        attribution[y0:y1, x0:x1] = base_score - float(score)
    finite = attribution[np.isfinite(attribution)]
    minimum = float(finite.min()) if finite.size else 0.0
    maximum = float(finite.max()) if finite.size else 0.0
    return {
        "map": attribution,
        "rawMin": minimum,
        "rawMax": maximum,
        "method": (
            "deterministic_grid_occlusion_fusion_linear_target"
            if target_weights is not None
            else "deterministic_grid_occlusion_backbone_embedding_l2"
        ),
        "gridSize": grid,
        "permutationCount": 0,
        "seed": None,
        "baseline": "per_channel_spatial_median",
        "efficiencyResidual": None,
        "fallbackReason": "",
        "targetValue": base_score,
    }


def _approximate_patch_shapley(
    runtime: Dict[str, object],
    tensor,
    target_weights,
    grid_size: int = 4,
    permutation_count: int = 16,
    seed: int = 20260717,
    batch_size: int = 8,
) -> Dict[str, object]:
    """Estimate patch Shapley values with deterministic permutation sampling.

    Each permutation starts from a per-channel spatial-median reference image
    and reveals every patch once.  The recorded marginal score changes are
    averaged across permutations.  This is a Monte-Carlo approximation, not an
    exact Shapley computation.
    """

    import numpy as np

    torch = runtime["torch"]
    model_input = tensor.detach().clone().to(runtime["device"])
    if int(model_input.shape[0]) != 1:
        raise ExplainabilityUnavailable(
            "patch_shapley_batch_not_supported",
            "Patch Shapley requires one selected case at a time.",
        )
    height, width = int(model_input.shape[-2]), int(model_input.shape[-1])
    grid = max(2, min(int(grid_size), height, width))
    permutations = max(1, int(permutation_count))
    if grid * grid * permutations > 512:
        raise ExplainabilityUnavailable(
            "patch_shapley_budget_exceeded",
            "The requested patch Shapley budget exceeds the evidence renderer limit.",
        )
    y_edges = np.linspace(0, height, grid + 1).astype(int)
    x_edges = np.linspace(0, width, grid + 1).astype(int)
    spans = []
    for row in range(grid):
        for column in range(grid):
            spans.append(
                (
                    int(y_edges[row]),
                    int(y_edges[row + 1]),
                    int(x_edges[column]),
                    int(x_edges[column + 1]),
                )
            )
    baseline_value = (
        model_input.median(dim=-1, keepdim=True)
        .values.median(dim=-2, keepdim=True)
        .values
    )
    empty_input = torch.ones_like(model_input) * baseline_value
    with torch.no_grad():
        empty_score = float(
            _target_scores(runtime, empty_input, target_weights)[0].detach().cpu().item()
        )
        full_score = float(
            _target_scores(runtime, model_input, target_weights)[0].detach().cpu().item()
        )
        if not math.isfinite(empty_score) or not math.isfinite(full_score):
            raise RuntimeError("approximate patch Shapley produced a non-finite endpoint score")
        rng = np.random.RandomState(int(seed))
        values = np.zeros(len(spans), dtype=float)
        for _permutation_index in range(permutations):
            order = [int(value) for value in rng.permutation(len(spans)).tolist()]
            current = empty_input.clone()
            states = []
            for patch_index in order:
                y0, y1, x0, x1 = spans[patch_index]
                current[:, :, y0:y1, x0:x1] = model_input[:, :, y0:y1, x0:x1]
                states.append(current.clone())
            scores = []
            step = max(1, int(batch_size))
            for start in range(0, len(states), step):
                batch = torch.cat(states[start : start + step], dim=0)
                scores.extend(
                    _target_scores(runtime, batch, target_weights)
                    .detach()
                    .cpu()
                    .tolist()
                )
            if len(scores) != len(order) or not all(
                math.isfinite(float(value)) for value in scores
            ):
                raise RuntimeError(
                    "approximate patch Shapley produced non-finite marginal scores"
                )
            previous = empty_score
            for patch_index, score in zip(order, scores):
                converted = float(score)
                values[patch_index] += converted - previous
                previous = converted
    values /= float(permutations)
    attribution = np.zeros((height, width), dtype=float)
    for value, span in zip(values, spans):
        y0, y1, x0, x1 = span
        attribution[y0:y1, x0:x1] = float(value)
    finite = attribution[np.isfinite(attribution)]
    minimum = float(finite.min()) if finite.size else 0.0
    maximum = float(finite.max()) if finite.size else 0.0
    return {
        "map": attribution,
        "rawMin": minimum,
        "rawMax": maximum,
        "method": (
            "deterministic_permutation_mc_approximate_patch_shapley_fusion_linear_target"
            if target_weights is not None
            else "deterministic_permutation_mc_approximate_patch_shapley_backbone_embedding_l2"
        ),
        "gridSize": grid,
        "permutationCount": permutations,
        "seed": int(seed),
        "baseline": "per_channel_spatial_median",
        "efficiencyResidual": float(abs(float(values.sum()) - (full_score - empty_score))),
        "fallbackReason": "",
        "baselineTargetValue": empty_score,
        "targetValue": full_score,
    }


def _patch_attribution(
    runtime: Dict[str, object],
    tensor,
    target_weights,
    grid_size: int = 4,
    permutation_count: int = 16,
    seed: int = 20260717,
    batch_size: int = 8,
) -> Dict[str, object]:
    try:
        return _approximate_patch_shapley(
            runtime,
            tensor,
            target_weights,
            grid_size=grid_size,
            permutation_count=permutation_count,
            seed=seed,
            batch_size=batch_size,
        )
    except (MemoryError, RuntimeError) as exc:
        fallback = _occlusion_attribution(
            runtime,
            tensor,
            target_weights,
            grid_size=grid_size,
            batch_size=batch_size,
        )
        fallback["fallbackReason"] = "approximate_patch_shapley_unavailable_%s" % type(exc).__name__
        fallback["requestedPermutationCount"] = int(permutation_count)
        fallback["requestedSeed"] = int(seed)
        return fallback


def _display_gray(tensor):
    import numpy as np

    values = tensor.detach().cpu().numpy()[0]
    gray = values.mean(axis=0) if values.ndim == 3 else values
    gray = np.asarray(gray, dtype=float)
    finite = gray[np.isfinite(gray)]
    if not finite.size:
        return np.zeros_like(gray, dtype=float), 0.0, 0.0
    lower, upper = np.percentile(finite, [1.0, 99.0])
    if upper - lower <= 1e-12:
        lower, upper = float(finite.min()), float(finite.max())
    if upper - lower <= 1e-12:
        return np.zeros_like(gray, dtype=float), float(lower), float(upper)
    display = np.clip((gray - lower) / (upper - lower), 0.0, 1.0)
    return display, float(finite.min()), float(finite.max())


def _branch_score(
    runtime: Dict[str, object],
    embedding,
    task: str,
    analysis_summary: Dict[str, object],
) -> Optional[float]:
    head = runtime.get("head")
    if head is None:
        return None
    torch = runtime["torch"]
    with torch.no_grad():
        output = head(embedding.to(runtime["device"]))
    if task == "survival":
        return float(output.reshape(-1)[0].detach().cpu().item())
    dataset = (runtime.get("headMeta", {}) or {}).get("dataset", {}) or {}
    classes = [str(value) for value in dataset.get("classes", []) or []]
    positive = str(analysis_summary.get("positiveClass", "") or "")
    if positive not in classes:
        return None
    index = classes.index(positive)
    probability = torch.softmax(output, dim=1)
    return float(probability[0, index].detach().cpu().item())


def _fusion_score(evidence_row: pd.Series, task: str) -> Optional[float]:
    if task == "classification":
        names = ("probability_positive", "probabilityPositive", "positiveProbability")
    else:
        names = ("risk_score", "riskScore", "eventProbability", "probability", "prediction")
    for name in names:
        if name in evidence_row.index:
            value = _finite_or_none(evidence_row.get(name))
            if value is not None:
                return value
    return None


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    return plt, LinearSegmentedColormap


def _attention_cmap(colors: Sequence[str]):
    _plt_module, colormap = _plt()
    # Classic "jet" (dark blue -> blue -> cyan -> green -> yellow -> red) matches
    # the imaging CAM convention readers expect: low attention reads
    # blue and only the true hotspot pops red.  It is built explicitly from
    # positioned anchors rather than a registered-name lookup so the ramp is
    # deterministic across matplotlib versions.  The brand palette is
    # intentionally not used here because a perceptually familiar, monotonic
    # attention scale is more important than product colour consistency for an
    # evidence overlay.
    del colors  # attention uses the fixed jet scale, not the brand palette
    return colormap.from_list(
        "deep_attention_jet",
        [
            (0.00, "#000083"),
            (0.11, "#0000ff"),
            (0.34, "#00d4ff"),
            (0.55, "#1fff5a"),
            (0.66, "#ffe800"),
            (0.89, "#ff2b00"),
            (1.00, "#7f0000"),
        ],
    )


def _attention_alpha(attention):
    """Per-pixel blend weight for a jet CAM overlay.

    A small floor keeps a light blue wash over the whole processed input — the
    familiar CAM look — while the ramp drives true hotspots to a strong,
    near-opaque red so they read cleanly against the grayscale ultrasound
    instead of the previous muddy, low-contrast blend.
    """

    import numpy as np

    values = np.clip(np.asarray(attention, dtype=float), 0.0, 1.0)
    return np.clip(0.26 + 0.64 * values, 0.0, 0.90)


def _patch_cmap(colors: Sequence[str]):
    _plt_module, colormap = _plt()
    palette = list(colors or DEFAULT_COLORS)
    return colormap.from_list(
        "deep_patch_signed",
        [palette[0], "#F4F4F2", palette[-1]],
    )


def _save_figure(fig, path: Path) -> None:
    require_directory_no_reparse(path.parent)
    _safe_output_file(path)
    temporary = _temporary_output(path, ".png")
    try:
        fig.savefig(temporary, format="png", bbox_inches="tight")
        _replace_output(temporary, path)
    finally:
        status = inspect_path_no_reparse(
            temporary,
            root_value=path.parent,
            allow_missing=True,
        )
        if status is not None and stat.S_ISREG(status.st_mode):
            temporary.unlink()


def _case_comparison_label(case: Dict[str, object]) -> str:
    comparison = str(case.get("comparisonGroup", "") or "")
    status = str(case.get("predictionStatus", "") or "")
    if comparison:
        return "%s · %s" % (comparison, status) if status else comparison
    return status


def _plot_attention(ax, case: Dict[str, object], cmap, show_case_index: bool = True) -> None:
    import numpy as np

    ax.imshow(case["displayInput"], cmap="gray", vmin=0.0, vmax=1.0)
    attention = np.clip(np.asarray(case["attentionMap"], dtype=float), 0.0, 1.0)
    ax.imshow(
        attention,
        cmap=cmap,
        vmin=0.0,
        vmax=1.0,
        alpha=_attention_alpha(attention),
    )
    prefix = "%s · " % case["caseIndex"] if show_case_index else ""
    ax.set_title("%s%s" % (prefix, case["attentionMethod"]), fontsize=7)
    ax.axis("off")


def _plot_grad_cam_plus_plus(ax, case: Dict[str, object], cmap) -> None:
    import numpy as np

    ax.imshow(case["displayInput"], cmap="gray", vmin=0.0, vmax=1.0)
    values = case.get("gradCamPlusPlusMap")
    if values is None:
        ax.text(
            0.5,
            0.5,
            "Grad-CAM++\nnot applicable",
            ha="center",
            va="center",
            transform=ax.transAxes,
            fontsize=7,
            color="#4C5456",
            bbox={"facecolor": "white", "edgecolor": "#D6DADB", "pad": 4},
        )
    else:
        attention = np.clip(np.asarray(values, dtype=float), 0.0, 1.0)
        ax.imshow(
            attention,
            cmap=cmap,
            vmin=0.0,
            vmax=1.0,
            alpha=_attention_alpha(attention),
        )
    ax.set_title(str(case.get("gradCamPlusPlusMethod", "") or ""), fontsize=7)
    ax.axis("off")


def _plot_patch(ax, case: Dict[str, object], cmap) -> None:
    import numpy as np

    values = np.asarray(case["patchMap"], dtype=float)
    maximum = float(np.max(np.abs(values))) if values.size else 0.0
    ax.imshow(case["displayInput"], cmap="gray", vmin=0.0, vmax=1.0)
    if maximum > 1e-12:
        alpha = np.clip(np.abs(values) / maximum, 0.0, 1.0) * 0.72
        ax.imshow(values, cmap=cmap, vmin=-maximum, vmax=maximum, alpha=alpha)
    method = str(case.get("patchMethod", "") or "")
    label = (
        "approximate patch Shapley"
        if "approximate_patch_shapley" in method
        else "grid occlusion fallback"
    )
    ax.set_title("%s · %s" % (case["caseIndex"], label), fontsize=8)
    ax.axis("off")


def _render_attention_atlas(cases: List[Dict[str, object]], path: Path, colors: Sequence[str]) -> None:
    plt, _colormap = _plt()
    displayed = list(cases[:4])
    rows = len(displayed)
    fig, axes = plt.subplots(
        rows,
        3,
        figsize=(7.2, max(2.35, 2.05 * rows)),
        dpi=220,
        squeeze=False,
    )
    cmap = _attention_cmap(colors)
    for row_index, case in enumerate(displayed):
        axes[row_index, 0].imshow(
            case["displayInput"],
            cmap="gray",
            vmin=0.0,
            vmax=1.0,
        )
        label = _case_comparison_label(case)
        axes[row_index, 0].set_title(
            "%s%s"
            % (
                case["caseIndex"],
                " · %s" % label if label else "",
            ),
            fontsize=7,
        )
        axes[row_index, 0].axis("off")
        _plot_attention(axes[row_index, 1], case, cmap, show_case_index=False)
        _plot_grad_cam_plus_plus(axes[row_index, 2], case, cmap)
    axes[0, 0].text(
        -0.08,
        1.13,
        "a",
        transform=axes[0, 0].transAxes,
        fontsize=9,
        fontweight="bold",
    )
    axes[0, 1].text(
        -0.08,
        1.13,
        "b",
        transform=axes[0, 1].transAxes,
        fontsize=9,
        fontweight="bold",
    )
    axes[0, 2].text(
        -0.08,
        1.13,
        "c",
        transform=axes[0, 2].transAxes,
        fontsize=9,
        fontweight="bold",
    )
    fig.suptitle(
        "OOF-selected cases · processed input / CAM or saliency / Grad-CAM++ (when applicable)",
        fontsize=9,
        fontweight="semibold",
    )
    fig.text(
        0.5,
        0.012,
        "Attribution target: final-fit fusion deep-feature component; case scores: held-out/OOF.",
        ha="center",
        fontsize=6.5,
        color="#5E6466",
    )
    fig.tight_layout(rect=[0.0, 0.035, 1.0, 0.965], h_pad=0.75, w_pad=0.45)
    _save_figure(fig, path)
    plt.close(fig)


def _render_cam_gallery(cases: List[Dict[str, object]], path: Path, colors: Sequence[str]) -> None:
    """Clean single-panel jet CAM overlay per case, arranged as a gallery.

    Unlike the three-panel atlas (which pairs each case with Grad-CAM++ and the
    processed input), this shows every OOF/held-out selected case as one compact
    heatmap so reviewers can scan localisation across cases at a glance — the
    familiar per-image CAM gallery layout.  Input-gradient saliency is shown for
    the few cases where a fusion Grad-CAM target is not applicable; the exact
    per-case method stays recorded in the cases table and manifest.
    """

    import math as _math

    import numpy as np

    plt, _colormap = _plt()
    displayed = list(cases)
    columns = min(4, max(1, len(displayed)))
    rows = int(_math.ceil(len(displayed) / float(columns))) or 1
    fig, axes = plt.subplots(
        rows,
        columns,
        figsize=(2.7 * columns, 3.15 * rows),
        dpi=200,
        squeeze=False,
    )
    cmap = _attention_cmap(colors)
    axes_flat = [ax for row in axes for ax in row]
    for ax, case in zip(axes_flat, displayed):
        ax.imshow(case["displayInput"], cmap="gray", vmin=0.0, vmax=1.0)
        attention = np.clip(np.asarray(case["attentionMap"], dtype=float), 0.0, 1.0)
        ax.imshow(
            attention,
            cmap=cmap,
            vmin=0.0,
            vmax=1.0,
            alpha=_attention_alpha(attention),
        )
        label = _case_comparison_label(case)
        ax.set_title(
            "%s%s" % (case["caseIndex"], " · %s" % label if label else ""),
            fontsize=7,
        )
        ax.axis("off")
    for ax in axes_flat[len(displayed):]:
        ax.axis("off")
    fig.suptitle(
        "OOF/held-out selected cases · CAM overlay gallery "
        "(Grad-CAM where applicable; input-gradient saliency otherwise)",
        fontsize=9,
        fontweight="semibold",
    )
    fig.text(
        0.5,
        0.01,
        "Attribution target: final-fit fusion deep-feature component; case scores: held-out/OOF.",
        ha="center",
        fontsize=6.5,
        color="#5E6466",
    )
    # Equal-aspect image grids defeat tight_layout (it cannot compress the square
    # axes), so per-case titles collide with the row above.  Reserve explicit
    # inter-row space instead.
    fig.subplots_adjust(
        left=0.02,
        right=0.98,
        top=0.90,
        bottom=0.06,
        wspace=0.08,
        hspace=0.22,
    )
    _save_figure(fig, path)
    plt.close(fig)


def _render_patch_attribution(cases: List[Dict[str, object]], path: Path, colors: Sequence[str]) -> None:
    import math as _math

    plt, _colormap = _plt()
    columns = min(4, len(cases))
    rows = int(_math.ceil(float(len(cases)) / float(columns)))
    fig, axes = plt.subplots(rows, columns, figsize=(3.2 * columns, 3.0 * rows), dpi=170)
    axes_list = list(getattr(axes, "flat", [axes]))
    cmap = _patch_cmap(colors)
    for ax, case in zip(axes_list, cases):
        _plot_patch(ax, case, cmap)
    for ax in axes_list[len(cases) :]:
        ax.axis("off")
    shapley_count = sum(
        "approximate_patch_shapley" in str(case.get("patchMethod", ""))
        for case in cases
    )
    title = (
        "Deterministic permutation Monte-Carlo approximate patch Shapley · held-out/OOF"
        if shapley_count == len(cases)
        else "Patch attribution (approximate Shapley with honest occlusion fallback) · held-out/OOF"
    )
    fig.suptitle(title, fontsize=12)
    fig.tight_layout(rect=[0.0, 0.0, 1.0, 0.96])
    _save_figure(fig, path)
    plt.close(fig)


def _render_patient_explanations(
    cases: List[Dict[str, object]],
    path: Path,
    colors: Sequence[str],
    task: str,
) -> None:
    plt, _colormap = _plt()
    fig, axes = plt.subplots(len(cases), 4, figsize=(13.5, 3.0 * len(cases)), dpi=170)
    if len(cases) == 1:
        axes = [axes]
    attention_cmap = _attention_cmap(colors)
    patch_cmap = _patch_cmap(colors)
    palette = list(colors or DEFAULT_COLORS)
    for row_axes, case in zip(axes, cases):
        row_axes[0].imshow(case["displayInput"], cmap="gray", vmin=0.0, vmax=1.0)
        row_axes[0].set_title("%s · processed model input" % case["caseIndex"], fontsize=8)
        row_axes[0].axis("off")
        _plot_attention(row_axes[1], case, attention_cmap)
        _plot_patch(row_axes[2], case, patch_cmap)
        ax = row_axes[3]
        deep_component = case.get("deepContribution")
        if deep_component is not None:
            ax.barh(["Fusion deep component"], [deep_component], color=palette[0])
            limit = max(1e-6, abs(float(deep_component)) * 1.25)
            ax.set_xlim(-limit, limit)
            ax.axvline(0.0, color="#777777", linewidth=0.8)
        else:
            ax.text(0.5, 0.52, "Deep component\nnot mapped", ha="center", va="center")
            ax.set_xlim(0.0, 1.0)
        fusion = case.get("fusionScore")
        branch = case.get("branchScore")
        share = case.get("deepContributionShare")
        score_label = "P(target)" if task == "classification" else "risk"
        lines = [
            "Fusion held-out/OOF %s: %s" % (score_label, _format_number(fusion)),
            "DL branch %s: %s" % (score_label, _format_number(branch)),
            "Deep |contribution| share: %s" % (
                "N/A" if share is None else "%.1f%%" % (100.0 * float(share))
            ),
            "Target: %s" % case.get("target", ""),
        ]
        comparison = _case_comparison_label(case)
        if comparison:
            lines.insert(0, "Case group: %s" % comparison)
        ax.text(0.02, 0.98, "\n".join(lines), transform=ax.transAxes, va="top", fontsize=8)
        ax.grid(axis="x", color="#E5E5E5", linewidth=0.7)
        ax.set_title("Scores and contribution", fontsize=8)
    fig.suptitle(
        "Patient-level deep explanation · OOF-selected cases / final-fit attribution",
        fontsize=10,
    )
    fig.tight_layout(rect=[0.0, 0.0, 1.0, 0.98])
    _save_figure(fig, path)
    plt.close(fig)


def _format_number(value) -> str:
    converted = _finite_or_none(value)
    return "N/A" if converted is None else "%.4f" % converted


def _patch_estimation_label(cases: Sequence[Dict[str, object]]) -> str:
    """Name the persisted patch evidence without overstating fallbacks."""
    if not cases:
        return "unavailable"
    shapley_cases = sum(
        "approximate_patch_shapley" in str(case.get("patchMethod", ""))
        for case in cases
    )
    fallback_cases = sum(bool(case.get("patchFallbackReason")) for case in cases)
    if shapley_cases == len(cases) and fallback_cases == 0:
        return "approximate_patch_shapley"
    if shapley_cases == 0:
        return "grid_occlusion"
    return "mixed_patch_attribution"


def _patch_estimation_algorithm(scientific_label: str) -> str:
    return {
        "approximate_patch_shapley": "deterministic_permutation_monte_carlo",
        "grid_occlusion": "deterministic_grid_occlusion",
        "mixed_patch_attribution": "mixed_permutation_monte_carlo_and_grid_occlusion",
    }.get(str(scientific_label), "unavailable")


def _case_record(
    case: Dict[str, object],
    task: str,
    model_id: str,
    hashes: Dict[str, str],
    evidence_source: str,
) -> Dict[str, object]:
    return {
        "schema": CASE_SCHEMA,
        "caseIndex": case["caseIndex"],
        "task": task,
        "modelId": model_id,
        "inputSha256": case["inputSha256"],
        "inputFileCount": case["inputFileCount"],
        "weightSha256": hashes["weightSha256"],
        "modelConfigSha256": hashes["modelConfigSha256"],
        "modelConfigFileSha256": hashes.get("modelConfigFileSha256", ""),
        "downstreamModelSha256": hashes["downstreamModelSha256"],
        "predictionEvidenceSha256": hashes["predictionEvidenceSha256"],
        "deepFeatureSummarySha256": hashes["deepFeatureSummarySha256"],
        "deepFeaturesSha256": hashes["deepFeaturesSha256"],
        "preprocessedQueueSha256": hashes.get("preprocessedQueueSha256", ""),
        "attentionMethod": case["attentionMethod"],
        "gradCamPlusPlusMethod": case.get("gradCamPlusPlusMethod", ""),
        "patchMethod": case["patchMethod"],
        "target": case["target"],
        "targetValue": case["targetValue"],
        "processedInputMin": case["processedInputMin"],
        "processedInputMax": case["processedInputMax"],
        "attentionRawMin": case["attentionRawMin"],
        "attentionRawMax": case["attentionRawMax"],
        "gradCamPlusPlusRawMin": case.get("gradCamPlusPlusRawMin"),
        "gradCamPlusPlusRawMax": case.get("gradCamPlusPlusRawMax"),
        "patchRawMin": case["patchRawMin"],
        "patchRawMax": case["patchRawMax"],
        "patchGridSize": case.get("patchGridSize"),
        "patchPermutationCount": case.get("patchPermutationCount"),
        "patchSeed": case.get("patchSeed"),
        "patchBaseline": case.get("patchBaseline"),
        "patchEfficiencyResidual": case.get("patchEfficiencyResidual"),
        "patchFallbackReason": case.get("patchFallbackReason", ""),
        "branchScore": case.get("branchScore"),
        "fusionScore": case.get("fusionScore"),
        "deepContribution": case.get("deepContribution"),
        "deepContributionShare": case.get("deepContributionShare"),
        "embeddingBindingFeatures": case.get("embeddingBindingFeatures"),
        "embeddingBindingMaxAbsError": case.get("embeddingBindingMaxAbsError"),
        "actualClass": case.get("actualClass", ""),
        "predictedClass": case.get("predictedClass", ""),
        "positiveClass": case.get("positiveClass", ""),
        "negativeClass": case.get("negativeClass", ""),
        "outcomeGroup": case.get("outcomeGroup", ""),
        "predictionStatus": case.get("predictionStatus", "unavailable"),
        "comparisonGroup": case.get("comparisonGroup", ""),
        "decisionThreshold": case.get("decisionThreshold"),
        "thresholdSource": case.get("thresholdSource", ""),
        "source": evidence_source,
        "sourceCohort": "held-out_or_oof_only",
        "fusionScoreSource": "heldout_or_oof_prediction_table",
        "attributionModelSource": "final_fitted_downstream_fusion_model",
        "deidentification": "case_index_only",
    }


def _source_descriptor(path: Path, digest: str) -> Dict[str, str]:
    return {
        "path": str(path),
        "sha256": str(digest),
    }


def _assert_evidence_hash(
    path: Path,
    expected_digest: str,
    label: str,
    root: Optional[object] = None,
) -> None:
    current = _sha256_file(
        path,
        root=root,
        code="evidence_changed_before_output",
        label=label,
    )
    if current != str(expected_digest):
        raise ExplainabilityUnavailable(
            "evidence_changed_before_output",
            "%s changed before explainability output was written." % label,
        )


def _figure_mapping(
    paths: Dict[str, Path],
    output_dir: Path,
    cases: List[Dict[str, object]],
    sources: List[Dict[str, str]],
    hashes: Dict[str, str],
    task: str,
    model_id: str,
) -> Dict[str, Dict[str, object]]:
    attention_methods = sorted(
        {str(case["attentionMethod"]) for case in cases}
        | {
            str(case.get("gradCamPlusPlusMethod", ""))
            for case in cases
            if str(case.get("gradCamPlusPlusMethod", ""))
        }
    )
    specifications = {
        "deepAttentionAtlasPath": (
            paths["attention"],
            "deep_attention_explanation",
            attention_methods,
        ),
        "deepCamGalleryPath": (
            paths["gallery"],
            "deep_cam_gallery",
            sorted({str(case["attentionMethod"]) for case in cases}),
        ),
        "deepPatchAttributionPath": (
            paths["patch"],
            "deep_patch_attribution",
            sorted({str(case["patchMethod"]) for case in cases}),
        ),
        "deepPatientExplanationPath": (
            paths["patient"],
            "deep_patient_explanation",
            sorted(
                {
                    str(case["attentionMethod"])
                    for case in cases
                }
                | {
                    str(case.get("gradCamPlusPlusMethod", ""))
                    for case in cases
                    if str(case.get("gradCamPlusPlusMethod", ""))
                }
                | {str(case["patchMethod"]) for case in cases}
            ),
        ),
    }
    result = {}
    source_digests = [str(item["sha256"]) for item in sources]
    input_digests = [str(case["inputSha256"]) for case in cases]
    for key, (path, role, methods) in specifications.items():
        figure_digest = _sha256_file(
            path,
            root=output_dir,
            code="generated_figure_unsafe",
            label="Generated deep explainability figure",
        )
        provenance_payload = {
            "schema": SCHEMA,
            "task": task,
            "modelId": model_id,
            "figureKey": key,
            "role": role,
            "figureSha256": figure_digest,
            "methods": methods,
            "caseInputSha256": input_digests,
            "sourceSha256": source_digests,
            "commonEvidenceSha256": hashes,
        }
        result[key] = {
            "status": "generated",
            "path": str(path),
            "role": role,
            "sha256": figure_digest,
            "sources": list(sources),
            "provenanceDigest": _sha256_json(provenance_payload),
            "methods": methods,
            "reason": "",
        }
    return result


def build_deep_explainability(
    manifest_path,
    output_dir,
    fused_table,
    analysis_summary,
    colors,
    max_cases: int = 8,
) -> Dict[str, object]:
    """Build evidence-bound deep explainability figures and provenance.

    Expected missing evidence returns ``status=unavailable_with_reason`` and
    removes stale explainability images.  Successful outputs never include
    source patient identifiers or source paths.
    """

    task = ""
    model_id = ""
    summary = dict(analysis_summary or {})
    try:
        manifest_file = _absolute_path(manifest_path)
        manifest = _read_json(
            manifest_file,
            "queue_manifest_missing",
            "Queue manifest",
        )
        try:
            output_root = _absolute_path(
                validate_manifest_output_binding(
                    manifest_file,
                    manifest,
                    output_dir,
                    operation="生成深度解释图",
                )
            )
        except PipelineInputError as exc:
            raise ExplainabilityUnavailable(
                "manifest_output_binding_invalid",
                "The queue manifest is not bound to the selected current-run output.",
            ) from exc
        try:
            paths = _prepare_artifact_paths(output_root)
            _clear_stale(paths)
        except (OSError, UnsafePathError) as exc:
            raise ExplainabilityUnavailable(
                "explainability_output_unsafe",
                "The current-run explainability output directory is unsafe.",
            ) from exc
    except ExplainabilityUnavailable as exc:
        return _unavailable_without_write(task, model_id, exc.code, exc.message)
    except Exception as exc:  # noqa: BLE001 - no write authority exists yet
        return _unavailable_without_write(
            task,
            model_id,
            "explainability_preflight_error",
            "Deep explainability preflight failed closed (%s)." % type(exc).__name__,
        )

    try:
        manifest_task = str(manifest.get("taskId", "") or "").strip().lower()
        summary_task = str(summary.get("task", "") or "").strip().lower()
        if manifest_task and summary_task and manifest_task != summary_task:
            raise ExplainabilityUnavailable(
                "analysis_task_mismatch",
                "The analysis summary task does not match the current run manifest.",
            )
        task = summary_task or manifest_task
        if task not in {"classification", "survival"}:
            raise ExplainabilityUnavailable(
                "task_not_supported",
                "Deep explainability requires a classification or survival task.",
            )
        config, config_path = _resolve_model_config(manifest, output_root)
        config_file_hash = _sha256_file(
            config_path,
            root=output_root,
            code="deep_model_config_unsafe",
            label="Deep-learning model configuration",
        )
        model_id = _validate_model_config(config)
        deep_feature_evidence = _validate_deep_feature_evidence(output_root, model_id)
        evidence, evidence_meta = _load_prediction_evidence(
            output_root,
            summary,
            task,
        )
        if not isinstance(fused_table, pd.DataFrame) or fused_table.empty or "ID" not in fused_table.columns:
            raise ExplainabilityUnavailable(
                "fusion_table_missing",
                "The fused feature table is unavailable or lacks the ID column.",
            )
        declared_model_path = str(summary.get("modelPath", "") or "").strip()
        expected_model_path = _model_artifact_path(output_root, task)
        if declared_model_path and not _same_lexical_path(
            _declared_output_path(declared_model_path, output_root),
            expected_model_path,
        ):
            raise ExplainabilityUnavailable(
                "downstream_model_binding_mismatch",
                "The analysis summary model does not match the current-run fusion model.",
            )
        queue, queue_meta = _load_matched_queue(manifest, output_root)
        queue = queue.copy()
        queue["ID"] = queue["ID"].astype(str).str.strip()
        fused = fused_table.copy()
        fused["ID"] = fused["ID"].astype(str).str.strip()
        if queue["ID"].duplicated().any() or fused["ID"].duplicated().any():
            raise ExplainabilityUnavailable(
                "patient_join_not_unique",
                "Queue and fused features must contain one row per patient.",
            )
        available_ids = set(queue["ID"]) & set(fused["ID"])
        evidence = evidence.loc[evidence["ID"].astype(str).str.strip().isin(available_ids)].copy()
        if evidence.empty:
            raise ExplainabilityUnavailable(
                "heldout_oof_cases_not_in_model_inputs",
                "Held-out/OOF cases do not match the preprocessed queue and fused table.",
            )
        selected = _select_evidence_cases(
            evidence,
            task,
            dict(analysis_summary or {}),
            max_cases=max_cases,
        )
        downstream, downstream_path, downstream_hash = _load_downstream_bundle(output_root, task)
        mapping = _downstream_mapping(
            downstream,
            task,
            model_id,
            summary,
        )
        runtime = _load_runtime_model(config, queue)
        target_weights, mapped_records = _target_weights(mapping, runtime["featureDim"])
        embedding_records = _fused_embedding_records(fused.columns, model_id)
        if not embedding_records:
            raise ExplainabilityUnavailable(
                "deep_embedding_columns_missing",
                "The fused feature table has no embedding columns for the selected deep model.",
            )
        queue_index = queue.set_index("ID", drop=False)
        fused_index = fused.set_index("ID", drop=False)
        cases = []
        case_input_guards = []
        skipped = 0
        binding_failures = 0
        for _, evidence_row in selected.iterrows():
            identifier = str(evidence_row["ID"]).strip()
            if identifier not in queue_index.index or identifier not in fused_index.index:
                skipped += 1
                continue
            queue_row = queue_index.loc[identifier]
            fused_row = fused_index.loc[identifier]
            if isinstance(queue_row, pd.DataFrame) or isinstance(fused_row, pd.DataFrame):
                skipped += 1
                continue
            try:
                input_hash_before, input_count = _input_sha256(queue_row)
                tensor, _sample_meta = _prepare_case_tensor(queue_row, config, runtime)
                input_hash_after, input_count_after = _input_sha256(queue_row)
                if input_hash_before != input_hash_after or input_count != input_count_after:
                    raise ExplainabilityUnavailable(
                        "case_input_changed",
                        "A selected case input changed while the model tensor was prepared.",
                    )
                attention = _compute_attention(runtime, tensor, model_id, target_weights)
                binding_ok, binding_error, binding_count = _verify_embedding_binding(
                    attention["embedding"],
                    fused_row,
                    embedding_records,
                )
                if not binding_ok:
                    binding_failures += 1
                    skipped += 1
                    continue
                patch = _patch_attribution(runtime, attention["tensor"], target_weights)
                display, input_minimum, input_maximum = _display_gray(attention["tensor"])
                deep_contribution, deep_share = _row_contribution(mapping, fused_row)
                branch_score = _branch_score(
                    runtime,
                    attention["embedding"],
                    task,
                    summary,
                )
            except ExplainabilityUnavailable:
                skipped += 1
                continue
            except Exception:  # noqa: BLE001 - skip a corrupt case without leaking its ID
                skipped += 1
                continue
            case_index = "DLCASE-%03d" % (len(cases) + 1)
            case_metadata = (
                _classification_case_metadata(
                    evidence_row,
                    dict(analysis_summary or {}),
                )
                if task == "classification"
                else {
                    "actualClass": "",
                    "predictedClass": "",
                    "positiveClass": "",
                    "negativeClass": "",
                    "outcomeGroup": "",
                    "predictionStatus": "not_applicable_survival",
                    "comparisonGroup": "",
                    "decisionThreshold": None,
                    "thresholdSource": "not_applicable_survival",
                }
            )
            cases.append(
                {
                    "caseIndex": case_index,
                    "displayInput": display,
                    "attentionMap": attention["map"],
                    "gradCamPlusPlusMap": attention.get("gradCamPlusPlusMap"),
                    "patchMap": patch["map"],
                    "inputSha256": input_hash_after,
                    "inputFileCount": input_count,
                    "attentionMethod": attention["method"],
                    "gradCamPlusPlusMethod": attention.get(
                        "gradCamPlusPlusMethod",
                        "unavailable_for_non_grad_cam_attribution",
                    ),
                    "patchMethod": patch["method"],
                    "target": attention["target"],
                    "targetValue": attention["targetValue"],
                    "processedInputMin": input_minimum,
                    "processedInputMax": input_maximum,
                    "attentionRawMin": attention["rawMin"],
                    "attentionRawMax": attention["rawMax"],
                    "gradCamPlusPlusRawMin": attention.get(
                        "gradCamPlusPlusRawMin"
                    ),
                    "gradCamPlusPlusRawMax": attention.get(
                        "gradCamPlusPlusRawMax"
                    ),
                    "patchRawMin": patch["rawMin"],
                    "patchRawMax": patch["rawMax"],
                    "patchGridSize": patch.get("gridSize"),
                    "patchPermutationCount": patch.get("permutationCount"),
                    "patchSeed": patch.get("seed"),
                    "patchBaseline": patch.get("baseline"),
                    "patchEfficiencyResidual": patch.get("efficiencyResidual"),
                    "patchFallbackReason": patch.get("fallbackReason", ""),
                    "branchScore": branch_score,
                    "fusionScore": _fusion_score(evidence_row, task),
                    "deepContribution": deep_contribution,
                    "deepContributionShare": deep_share,
                    "embeddingBindingFeatures": binding_count,
                    "embeddingBindingMaxAbsError": binding_error,
                    **case_metadata,
                }
            )
            case_input_guards.append((queue_row.copy(), input_hash_after))
        if not cases:
            if binding_failures:
                raise ExplainabilityUnavailable(
                    "deep_embedding_provenance_mismatch",
                    "Recomputed model embeddings do not match the fused deep-feature values.",
                )
            raise ExplainabilityUnavailable(
                "no_explainable_heldout_oof_cases",
                "No held-out/OOF case produced complete, auditable explainability evidence.",
            )
        _assert_evidence_hash(
            config_path,
            config_file_hash,
            "Deep-learning model configuration",
            root=output_root,
        )
        _assert_evidence_hash(
            queue_meta["path"],
            queue_meta["sha256"],
            "Preprocessed model-input queue",
            root=output_root,
        )
        _assert_evidence_hash(
            downstream_path,
            downstream_hash,
            "Downstream fusion model",
            root=output_root,
        )
        _assert_evidence_hash(
            evidence_meta["path"],
            evidence_meta["sha256"],
            "Held-out/OOF prediction evidence",
            root=output_root,
        )
        _assert_evidence_hash(
            deep_feature_evidence["summaryPath"],
            deep_feature_evidence["summarySha256"],
            "Deep-feature summary",
            root=output_root,
        )
        _assert_evidence_hash(
            deep_feature_evidence["featurePath"],
            deep_feature_evidence["featureSha256"],
            "Deep-feature table",
            root=output_root,
        )
        if runtime.get("weightPath") is not None:
            _assert_evidence_hash(
                runtime["weightPath"],
                runtime["weightSha256"],
                "Deep-learning model checkpoint",
            )
        for guarded_row, expected_input_hash in case_input_guards:
            current_input_hash, _current_count = _input_sha256(guarded_row)
            if current_input_hash != expected_input_hash:
                raise ExplainabilityUnavailable(
                    "case_input_changed",
                    "A selected case input changed before explainability output was written.",
                )
        palette = list(colors or DEFAULT_COLORS)
        _render_attention_atlas(cases, paths["attention"], palette)
        _render_cam_gallery(cases, paths["gallery"], palette)
        _render_patch_attribution(cases, paths["patch"], palette)
        _render_patient_explanations(cases, paths["patient"], palette, task)
        _assert_evidence_hash(
            config_path,
            config_file_hash,
            "Deep-learning model configuration",
            root=output_root,
        )
        _assert_evidence_hash(
            queue_meta["path"],
            queue_meta["sha256"],
            "Preprocessed model-input queue",
            root=output_root,
        )
        _assert_evidence_hash(
            downstream_path,
            downstream_hash,
            "Downstream fusion model",
            root=output_root,
        )
        _assert_evidence_hash(
            evidence_meta["path"],
            evidence_meta["sha256"],
            "Held-out/OOF prediction evidence",
            root=output_root,
        )
        _assert_evidence_hash(
            deep_feature_evidence["summaryPath"],
            deep_feature_evidence["summarySha256"],
            "Deep-feature summary",
            root=output_root,
        )
        _assert_evidence_hash(
            deep_feature_evidence["featurePath"],
            deep_feature_evidence["featureSha256"],
            "Deep-feature table",
            root=output_root,
        )
        if runtime.get("weightPath") is not None:
            _assert_evidence_hash(
                runtime["weightPath"],
                runtime["weightSha256"],
                "Deep-learning model checkpoint",
            )
        for guarded_row, expected_input_hash in case_input_guards:
            current_input_hash, _current_count = _input_sha256(guarded_row)
            if current_input_hash != expected_input_hash:
                raise ExplainabilityUnavailable(
                    "case_input_changed",
                    "A selected case input changed while explainability figures were rendered.",
                )
        hashes = {
            "weightSha256": runtime["weightSha256"],
            "modelConfigSha256": _sha256_json(config),
            "modelConfigFileSha256": config_file_hash,
            "downstreamModelSha256": downstream_hash,
            "predictionEvidenceSha256": evidence_meta["sha256"],
            "deepFeatureSummarySha256": deep_feature_evidence["summarySha256"],
            "deepFeaturesSha256": deep_feature_evidence["featureSha256"],
            "preprocessedQueueSha256": queue_meta["sha256"],
        }
        evidence_source = _relative_source(evidence_meta["path"], output_root)
        records = [
            _case_record(case, task, model_id, hashes, evidence_source)
            for case in cases
        ]
        _write_csv(paths["cases"], pd.DataFrame(records))
        figure_sources = [
            _source_descriptor(config_path, config_file_hash),
            _source_descriptor(queue_meta["path"], queue_meta["sha256"]),
            _source_descriptor(downstream_path, downstream_hash),
            _source_descriptor(evidence_meta["path"], evidence_meta["sha256"]),
            _source_descriptor(
                deep_feature_evidence["summaryPath"],
                deep_feature_evidence["summarySha256"],
            ),
            _source_descriptor(
                deep_feature_evidence["featurePath"],
                deep_feature_evidence["featureSha256"],
            ),
        ]
        weight_path = runtime.get("weightPath")
        if weight_path is not None:
            try:
                _absolute_path(weight_path).relative_to(_absolute_path(output_root))
            except ValueError:
                pass
            else:
                figure_sources.append(
                    _source_descriptor(_absolute_path(weight_path), runtime["weightSha256"])
                )
        figures = _figure_mapping(
            paths,
            output_root,
            cases,
            figure_sources,
            hashes,
            task,
            model_id,
        )
        patch_methods = sorted({str(case["patchMethod"]) for case in cases})
        patch_fallback_cases = int(
            sum(bool(case.get("patchFallbackReason")) for case in cases)
        )
        patch_scientific_label = _patch_estimation_label(cases)
        patch_algorithm = _patch_estimation_algorithm(patch_scientific_label)
        payload = {
            "schema": SCHEMA,
            "status": "available",
            "task": task,
            "modelId": model_id,
            "caseCount": len(cases),
            "skippedCaseCount": skipped,
            "caseSelection": (
                "held-out_or_oof_only; deterministic TP/TN/FN/FP strata then uncertainty"
                if task == "classification"
                else "held-out_or_oof_only; event/censored then risk extremes"
            ),
            "attentionMethods": sorted({case["attentionMethod"] for case in cases}),
            "gradCamPlusPlusMethods": sorted(
                {
                    str(case.get("gradCamPlusPlusMethod", ""))
                    for case in cases
                    if str(case.get("gradCamPlusPlusMethod", ""))
                }
            ),
            "patchMethods": patch_methods,
            "patchEstimation": {
                "scientificLabel": patch_scientific_label,
                "algorithm": patch_algorithm,
                "gridSizes": sorted(
                    {
                        int(case["patchGridSize"])
                        for case in cases
                        if case.get("patchGridSize") is not None
                    }
                ),
                "permutationCounts": sorted(
                    {
                        int(case["patchPermutationCount"])
                        for case in cases
                        if case.get("patchPermutationCount") is not None
                    }
                ),
                "seeds": sorted(
                    {
                        int(case["patchSeed"])
                        for case in cases
                        if case.get("patchSeed") is not None
                    }
                ),
                "baseline": sorted(
                    {
                        str(case["patchBaseline"])
                        for case in cases
                        if case.get("patchBaseline")
                    }
                ),
                "fallbackCases": patch_fallback_cases,
            },
            "target": (
                mapping.get("target")
                if target_weights is not None
                else "backbone_embedding_l2"
            ),
            "fusionDeepCoefficientMapping": {
                "status": "mapped" if target_weights is not None else "unmappable_fallback_to_input_gradient",
                "mappedFeatures": len(mapped_records),
                "reason": str(
                    mapping.get("reason", "")
                    or (
                        "all_mappable_deep_feature_coefficients_are_zero"
                        if target_weights is None
                        else ""
                    )
                ),
            },
            "provenance": {
                **hashes,
                "modelConfigSource": _relative_source(config_path, output_root),
                "downstreamModelSource": _relative_source(downstream_path, output_root),
                "predictionEvidenceSource": evidence_source,
                "deepFeatureSummarySource": _relative_source(
                    deep_feature_evidence["summaryPath"], output_root
                ),
                "deepFeaturesSource": _relative_source(
                    deep_feature_evidence["featurePath"], output_root
                ),
                "preprocessedQueueSource": _relative_source(
                    queue_meta["path"], output_root
                ),
                "deepFeatureResearchReadiness": deep_feature_evidence["researchReadiness"],
                "inputHashScope": "ordered image/mask file roles and content hashes",
            },
            "artifacts": {
                "attentionAtlasPath": str(paths["attention"]),
                "camGalleryPath": str(paths["gallery"]),
                "patchAttributionPath": str(paths["patch"]),
                "patientExplanationsPath": str(paths["patient"]),
                "caseProvenancePath": str(paths["cases"]),
            },
            "figures": figures,
            "cases": records,
            "deidentification": (
                "Only DLCASE indices and task-level truth/prediction labels are persisted; "
                "patient IDs and source paths remain in memory."
            ),
            "interpretation": (
                "Patch attribution uses deterministic permutation Monte-Carlo approximate patch "
                "Shapley values with the recorded grid, permutation count, seed, and baseline; "
                "any resource fallback remains explicitly named grid occlusion. "
                "Grad-CAM and Grad-CAM++ are generated only when a downstream fusion deep-feature "
                "target and a convolutional activation map are mappable; otherwise the recorded "
                "input-gradient saliency method is used and Grad-CAM++ is explicitly unavailable. "
                "The displayed background is the processed model input, not a diagnostic source-image export. "
                "Fusion scores come from "
                "held-out/OOF prediction evidence, while attribution coefficients come from the "
                "final fitted downstream model; these provenance roles are intentionally distinct."
            ),
        }
        _write_json(paths["manifest"], payload)
        payload["manifestPath"] = str(paths["manifest"])
        return payload
    except ExplainabilityUnavailable as exc:
        try:
            return _unavailable(paths, task, model_id, exc.code, exc.message)
        except (OSError, UnsafePathError):
            return _unavailable_without_write(task, model_id, exc.code, exc.message)
    except Exception as exc:  # noqa: BLE001 - public API is deliberately fail-closed
        message = "Deep explainability failed closed (%s)." % type(exc).__name__
        try:
            return _unavailable(
                paths,
                task,
                model_id,
                "explainability_runtime_error",
                message,
            )
        except (OSError, UnsafePathError):
            return _unavailable_without_write(
                task,
                model_id,
                "explainability_runtime_error",
                message,
            )


__all__ = ["build_deep_explainability"]
