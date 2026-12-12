"""Evidence-bound result dashboards for the imaging deep-learning route.

The figures in this module are summaries of artifacts already produced by the
current run.  They never invent a second backbone, relabel a training metric as
validation, or recover numbers from a PNG.  Classification panels consume
held-out/OOF branch predictions; survival panels consume fold-local percentile
risk.  Unsupported panels remain visibly unavailable and are recorded in the
manifest instead of being replaced by demo data.

Research layer: no Streamlit dependency.  Python 3.7 compatible.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import math
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

from medradiomics.pipeline.core.queue_match import ID_COLUMN, normalize_patient_id
from medradiomics.pipeline.core.safe_paths import (
    UnsafePathError,
    inspect_path_no_reparse,
    require_directory_no_reparse,
    require_regular_file_no_reparse,
)


FIGURE_SPECS = {
    "deepPerformanceDashboardPath": ("deep_performance_dashboard.png", "performance"),
    "deepFeatureDiagnosticsPath": ("deep_feature_diagnostics.png", "feature_diagnostics"),
    "deepEmbeddingProjectionPath": ("deep_embedding_projection.png", "embedding_projection"),
    "deepShapExplanationPath": ("deep_shap_explanation.png", "deep_feature_shap"),
    "deepPredictionConsistencyPath": ("deep_prediction_consistency.png", "consistency_uncertainty"),
    "deepAttentionAtlasPath": ("deep_attention_atlas.png", "medical_image_explanation"),
    "deepCamGalleryPath": ("deep_cam_gallery.png", "medical_image_explanation"),
    "deepPatchAttributionPath": ("deep_patch_attribution.png", "medical_image_explanation"),
    "deepPatientExplanationPath": ("deep_patient_explanations.png", "medical_image_explanation"),
}

DEFAULT_COLORS = ["#285A6B", "#4F8C9D", "#89A889", "#D0A34D", "#B85D6B"]
MODEL_ORDER = ["Clinical", "Radiomics", "Deep", "Fusion", "Combined"]


def _colors(values: Optional[Sequence[str]]) -> List[str]:
    result = [str(value) for value in list(values or []) if str(value).strip()]
    while len(result) < 5:
        result.append(DEFAULT_COLORS[len(result) % len(DEFAULT_COLORS)])
    return result


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import font_manager

    for candidate in (
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
    ):
        if not candidate.exists():
            continue
        try:
            font_manager.fontManager.addfont(str(candidate))
        except Exception:  # noqa: BLE001
            pass
    matplotlib.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Microsoft YaHei", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.dpi": 300,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )
    import matplotlib.pyplot as plt

    return plt


def _read_csv(path: Path, root: Optional[Path] = None) -> pd.DataFrame:
    try:
        if root is not None:
            require_regular_file_no_reparse(path, root_value=root)
        elif not path.is_file():
            return pd.DataFrame()
        return pd.read_csv(path)
    except (OSError, ValueError, UnsafePathError):
        return pd.DataFrame()


def _digest(path: Path, root: Optional[Path] = None) -> str:
    try:
        if root is not None:
            require_regular_file_no_reparse(path, root_value=root)
        elif not path.is_file():
            return ""
    except (OSError, UnsafePathError):
        return ""
    value = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                value.update(block)
    except OSError:
        return ""
    return value.hexdigest()


def _absolute_lexical(path: Path) -> Path:
    return Path(os.path.abspath(str(path.expanduser())))


def _same_path(left: Path, right: Path) -> bool:
    return os.path.normcase(str(_absolute_lexical(left))) == os.path.normcase(
        str(_absolute_lexical(right))
    )


def _safe_regular_file(path: Path, root: Path) -> Optional[Path]:
    try:
        candidate = require_regular_file_no_reparse(path, root_value=root)
        _absolute_lexical(candidate).relative_to(_absolute_lexical(root))
        return candidate
    except (OSError, ValueError, UnsafePathError):
        return None


def _source_record(path: Path, root: Path) -> Dict[str, object]:
    candidate = _safe_regular_file(path, root)
    if candidate is None:
        return {}
    relative = str(_absolute_lexical(candidate).relative_to(_absolute_lexical(root))).replace(
        "\\", "/"
    )
    digest = _digest(candidate, root=root)
    if not digest:
        return {}
    return {
        # Never persist local absolute paths: filenames can contain case or
        # workstation information even when the file contents are deidentified.
        "path": relative,
        "relativePath": relative,
        "sha256": digest,
        "bytes": int(candidate.stat().st_size),
    }


def _valid_digest(value: object) -> str:
    text = str(value or "").strip().lower()
    if len(text) != 64 or any(character not in "0123456789abcdef" for character in text):
        return ""
    return text


def _png_snapshot(
    path: Path,
    root: Path,
    expected_digest: str = "",
) -> Optional[Dict[str, object]]:
    candidate = _safe_regular_file(path, root)
    if candidate is None or candidate.suffix.lower() != ".png":
        return None
    try:
        before = candidate.stat()
        payload = candidate.read_bytes()
        after = candidate.stat()
    except OSError:
        return None
    if (
        int(before.st_size) <= 0
        or int(before.st_size) != len(payload)
        or int(after.st_size) != len(payload)
        or int(getattr(before, "st_mtime_ns", 0)) != int(getattr(after, "st_mtime_ns", 0))
    ):
        return None
    digest = hashlib.sha256(payload).hexdigest()
    required = _valid_digest(expected_digest)
    if expected_digest and (not required or not hmac.compare_digest(digest, required)):
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(payload)) as image:
            width, height = image.size
            image_format = str(image.format or "").upper()
            image.verify()
        if image_format != "PNG" or int(width) < 1 or int(height) < 1:
            return None
    except Exception:  # noqa: BLE001 - invalid image evidence fails closed
        return None
    relative = str(_absolute_lexical(candidate).relative_to(_absolute_lexical(root))).replace(
        "\\", "/"
    )
    return {
        "path": candidate,
        "relativePath": relative,
        "sha256": digest,
        "bytes": len(payload),
    }


def _remove_derived_file(path: Path, root: Path) -> None:
    try:
        status = inspect_path_no_reparse(path, root_value=root, allow_missing=True)
    except UnsafePathError:
        raise
    if status is None:
        return
    candidate = require_regular_file_no_reparse(path, root_value=root)
    candidate.unlink()


def _ordered_models(values: Iterable[object]) -> List[str]:
    observed = []
    for value in values:
        text = str(value or "").strip()
        if text and text not in observed:
            observed.append(text)
    order = [value for value in MODEL_ORDER if value in observed]
    order.extend(sorted(value for value in observed if value not in order))
    return order


def _empty_panel(ax, title: str, reason: str) -> None:
    ax.set_facecolor("#F5F7F7")
    ax.text(0.5, 0.57, title, ha="center", va="center", fontsize=9, weight="semibold", color="#3D4A4D")
    ax.text(0.5, 0.40, reason, ha="center", va="center", fontsize=7.4, color="#758083", wrap=True)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)


def _style_axis(ax, grid_axis: str = "none") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#AAB2B1")
    ax.spines["bottom"].set_color("#AAB2B1")
    if grid_axis in {"x", "y", "both"}:
        ax.grid(axis=grid_axis, color="#E2E7E6", linewidth=0.7, alpha=0.75)
        ax.set_axisbelow(True)


def _invalid_table(reason: str) -> pd.DataFrame:
    result = pd.DataFrame()
    result.attrs["validationReason"] = str(reason)
    return result


def _table_reason(frame: pd.DataFrame, fallback: str) -> str:
    return str(frame.attrs.get("validationReason", "") or fallback)


def _heldout_prediction_source(value: object) -> bool:
    text = str(value or "").strip().lower().replace("-", "_")
    return (
        "out_of_fold" in text
        or text == "oof"
        or "held_out" in text
        or "holdout" in text
        or "external_validation" in text
        or text in {"test", "validation", "external"}
    )


def _normalize_prediction_table(
    frame: pd.DataFrame,
    task: str,
    positive_class: str = "",
) -> pd.DataFrame:
    """Validate the paired held-out/OOF branch-prediction contract.

    This is deliberately stricter than a plotting convenience parser.  A
    dashboard compares models patient by patient; accepting training rows,
    mixed tasks, duplicate model rows or non-overlapping cohorts would turn a
    visual comparison into scientifically invalid evidence.
    """

    current_task = str(task or "").strip().lower()
    if current_task not in {"classification", "survival"}:
        return _invalid_table("deep result task is not classification or survival")
    if frame.empty:
        return _invalid_table("model comparison prediction table is missing or empty")
    required = {ID_COLUMN, "task", "model", "score", "scoreRole", "predictionSource"}
    task_required = {"target", "positiveClass"} if current_task == "classification" else {"time", "event"}
    missing = sorted((required | task_required) - set(frame.columns))
    if missing:
        return _invalid_table("prediction schema missing: %s" % ", ".join(missing))

    data = frame.copy()
    data[ID_COLUMN] = data[ID_COLUMN].map(normalize_patient_id)
    data["model"] = data["model"].map(lambda value: str(value or "").strip())
    data["task"] = data["task"].map(lambda value: str(value or "").strip().lower())
    data["scoreRole"] = data["scoreRole"].map(lambda value: str(value or "").strip().lower())
    data["score"] = pd.to_numeric(data["score"], errors="coerce")
    if (data[ID_COLUMN] == "").any() or (data["model"] == "").any():
        return _invalid_table("prediction rows contain a blank patient ID or model")
    if set(data["task"].tolist()) != {current_task}:
        return _invalid_table("prediction rows do not all match the current task")
    if not data["predictionSource"].map(_heldout_prediction_source).all():
        return _invalid_table("prediction rows are not all held-out or out-of-fold")
    if "split" in data.columns:
        allowed_split = data["split"].map(_heldout_prediction_source)
        if not allowed_split.all():
            return _invalid_table("prediction split contains training or apparent rows")
    expected_role = "positive_probability" if current_task == "classification" else "fold_percentile_risk"
    if set(data["scoreRole"].tolist()) != {expected_role}:
        return _invalid_table("prediction scoreRole does not match %s" % current_task)

    import numpy as np

    finite = np.isfinite(data["score"].astype(float).values)
    if not bool(finite.all()) or ((data["score"] < 0.0) | (data["score"] > 1.0)).any():
        return _invalid_table("prediction scores must be finite values between zero and one")
    if data.duplicated(subset=[ID_COLUMN, "model"], keep=False).any():
        return _invalid_table("duplicate patient/model prediction rows are not allowed")

    models = _ordered_models(data["model"].tolist())
    if len(models) < 2:
        return _invalid_table("at least two branch models are required")
    expected_ids = set(data[ID_COLUMN].tolist())
    if not expected_ids:
        return _invalid_table("prediction cohort is empty")
    for model in models:
        model_ids = set(data.loc[data["model"] == model, ID_COLUMN].tolist())
        if model_ids != expected_ids:
            return _invalid_table("branch models do not contain the same patient IDs")

    metadata_columns = ["task", "split", "fold"]
    if current_task == "classification":
        data["positiveClass"] = data["positiveClass"].map(lambda value: str(value or "").strip())
        data["target"] = data["target"].map(lambda value: "" if pd.isna(value) else str(value).strip())
        positives = sorted(set(value for value in data["positiveClass"] if value))
        targets = sorted(set(value for value in data["target"] if value))
        if len(positives) != 1 or len(targets) != 2 or (data["target"] == "").any():
            return _invalid_table("binary target or positive-class metadata is incomplete")
        if positives[0] not in targets:
            return _invalid_table("positiveClass is not present in the observed target labels")
        current_positive = str(positive_class or "").strip()
        if current_positive and positives[0] != current_positive:
            return _invalid_table("prediction positiveClass does not match the current analysis")
        metadata_columns.extend(["target", "positiveClass"])
    else:
        data["time"] = pd.to_numeric(data["time"], errors="coerce")
        data["event"] = pd.to_numeric(data["event"], errors="coerce")
        if (
            not np.isfinite(data["time"].astype(float).values).all()
            or not np.isfinite(data["event"].astype(float).values).all()
            or (data["time"] <= 0).any()
            or not set(data["event"].astype(float).tolist()).issubset({0.0, 1.0})
        ):
            return _invalid_table("survival time/event metadata is invalid")
        metadata_columns.extend(["time", "event"])

    for column in metadata_columns:
        if column not in data.columns:
            continue
        conflicts = data.groupby(ID_COLUMN, dropna=False)[column].nunique(dropna=False)
        if (conflicts > 1).any():
            return _invalid_table("patient metadata conflicts across branch models: %s" % column)
    data = data.sort_values([ID_COLUMN, "model"], kind="mergesort").reset_index(drop=True)
    data.attrs["validationReason"] = ""
    return data


def _positive_target(frame: pd.DataFrame, summary: Dict[str, object]):
    positive = str(summary.get("positiveClass", "") or "").strip()
    if not positive and "positiveClass" in frame.columns:
        values = [str(value).strip() for value in frame["positiveClass"].dropna().tolist() if str(value).strip()]
        positive = values[0] if values else ""
    target = frame.get("target", pd.Series(index=frame.index, dtype=object))
    result = pd.Series(float("nan"), index=frame.index, dtype=float)
    present = target.notna() & target.astype(str).str.strip().ne("")
    if positive:
        result.loc[present] = (
            target.loc[present].astype(str).str.strip() == positive
        ).astype(float)
        return result, positive
    numeric = pd.to_numeric(target, errors="coerce")
    valid = numeric.isin([0, 1])
    result.loc[valid] = numeric.loc[valid].astype(float)
    return result, "1" if valid.any() else ""


def _classification_pairs(
    frame: pd.DataFrame,
    summary: Dict[str, object],
) -> Tuple[pd.Series, pd.Series, str]:
    import numpy as np

    target, positive = _positive_target(frame, summary)
    score = pd.to_numeric(frame.get("score"), errors="coerce")
    if not isinstance(score, pd.Series):
        score = pd.Series(float("nan"), index=frame.index, dtype=float)
    valid = target.notna() & score.notna()
    valid &= pd.Series(np.isfinite(score.astype(float).values), index=score.index)
    return target.loc[valid].astype(int), score.loc[valid].astype(float), positive


def _model_color_map(models: Sequence[str], colors: Sequence[str]) -> Dict[str, str]:
    preferred = {
        "Clinical": colors[1 % len(colors)],
        "Radiomics": colors[3 % len(colors)],
        "Deep": colors[2 % len(colors)],
        "Fusion": colors[0],
        "Combined": colors[0],
    }
    return {model: preferred.get(model, colors[index % len(colors)]) for index, model in enumerate(models)}


def _normalize_bootstrap_table(
    frame: pd.DataFrame,
    task: str,
    models: Sequence[str],
) -> pd.DataFrame:
    if frame.empty:
        return _invalid_table("model comparison bootstrap table is missing or empty")
    required = {"iteration", "task", "model", "metric", "value", "predictionSource"}
    if not required.issubset(frame.columns):
        return _invalid_table("bootstrap schema is incomplete")
    data = frame.copy()
    current_task = str(task or "").strip().lower()
    data["task"] = data["task"].map(lambda value: str(value or "").strip().lower())
    data["model"] = data["model"].map(lambda value: str(value or "").strip())
    data["metric"] = data["metric"].map(lambda value: str(value or "").strip().lower())
    data["iteration"] = pd.to_numeric(data["iteration"], errors="coerce")
    data["value"] = pd.to_numeric(data["value"], errors="coerce")
    if set(data["task"].tolist()) != {current_task}:
        return _invalid_table("bootstrap rows do not match the current task")
    if not data["predictionSource"].map(_heldout_prediction_source).all():
        return _invalid_table("bootstrap rows are not derived from held-out or OOF predictions")
    expected_metric = "auc" if current_task == "classification" else "c_index"
    if set(data["metric"].tolist()) != {expected_metric}:
        return _invalid_table("bootstrap metric does not match the current task")

    import numpy as np

    if (
        data[["iteration", "value"]].isna().any().any()
        or not np.isfinite(data["value"].astype(float).values).all()
        or data.duplicated(subset=["iteration", "model"], keep=False).any()
    ):
        return _invalid_table("bootstrap rows contain invalid or duplicate model iterations")
    expected_models = set(str(model) for model in models)
    if set(data["model"].tolist()) != expected_models:
        return _invalid_table("bootstrap model set does not match paired predictions")
    counts = data.groupby("iteration")["model"].nunique()
    if counts.empty or not (counts == len(expected_models)).all():
        return _invalid_table("bootstrap iterations are not paired across every branch model")
    data.attrs["validationReason"] = ""
    return data.sort_values(["iteration", "model"], kind="mergesort").reset_index(drop=True)


def _normalize_training_history(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty or "epoch" not in frame.columns:
        return _invalid_table("training history is missing an epoch column")
    data = frame.copy()
    data["epoch"] = pd.to_numeric(data["epoch"], errors="coerce")
    available = []
    for column in ("loss", "metric"):
        if column in data.columns:
            data[column] = pd.to_numeric(data[column], errors="coerce")
            available.append(column)
    if not available:
        return _invalid_table("training history has neither loss nor metric values")
    import numpy as np

    valid = data["epoch"].notna()
    valid &= pd.Series(np.isfinite(data["epoch"].fillna(0.0).values), index=data.index)
    value_valid = pd.Series(False, index=data.index)
    for column in available:
        finite = data[column].notna()
        finite &= pd.Series(np.isfinite(data[column].fillna(0.0).values), index=data.index)
        data.loc[~finite, column] = float("nan")
        value_valid |= finite
    data = data.loc[valid & value_valid].copy()
    if data.empty:
        return _invalid_table("training history has no finite plottable values")
    data.attrs["validationReason"] = ""
    return data


def _declared_png(
    summary: Dict[str, object],
    key: str,
    root: Path,
    expected: Path,
) -> Optional[Path]:
    value = str(summary.get(key, "") or "").strip()
    if not value:
        return None
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    if not _same_path(candidate, expected):
        return None
    digest = str(summary.get(key + "Sha256", "") or "")
    snapshot = _png_snapshot(expected, root, expected_digest=digest)
    return snapshot["path"] if snapshot is not None else None


def _align_shap_values(
    shap: pd.DataFrame,
    fused_table: pd.DataFrame,
) -> pd.DataFrame:
    """Align SHAP values to feature rows by an explicit unique identity."""

    if shap.empty or fused_table.empty:
        return _invalid_table("SHAP or fused feature table is empty")
    if ID_COLUMN in shap.columns and ID_COLUMN in fused_table.columns:
        key = ID_COLUMN
        fused_keys = fused_table[ID_COLUMN].map(normalize_patient_id)
        shap_keys = shap[ID_COLUMN].map(normalize_patient_id)
    elif "rowIndex" in shap.columns:
        key = "rowIndex"
        if "rowIndex" in fused_table.columns:
            fused_keys = fused_table["rowIndex"].map(
                lambda value: str(value or "").strip()
            )
        else:
            fused_keys = pd.Series(
                [str(value).strip() for value in fused_table.index],
                index=fused_table.index,
            )
        shap_keys = shap["rowIndex"].map(lambda value: str(value or "").strip())
    else:
        return _invalid_table("SHAP values do not include ID or rowIndex evidence")
    if (
        (fused_keys == "").any()
        or (shap_keys == "").any()
        or fused_keys.duplicated(keep=False).any()
        or shap_keys.duplicated(keep=False).any()
    ):
        return _invalid_table("SHAP identity keys are blank or duplicated")
    if set(fused_keys.tolist()) != set(shap_keys.tolist()):
        return _invalid_table("SHAP and fused feature patient sets do not match")
    feature_columns = [
        str(column)
        for column in shap.columns
        if str(column).startswith("deep__") and column in fused_table.columns
    ]
    if not feature_columns:
        return _invalid_table("SHAP table has no aligned deep feature columns")
    fused = fused_table[feature_columns].copy()
    fused.insert(0, "__identity__", fused_keys.values)
    shap_values = shap[feature_columns].copy()
    shap_values.insert(0, "__identity__", shap_keys.values)
    fused = fused.set_index("__identity__", verify_integrity=True)
    shap_values = shap_values.set_index("__identity__", verify_integrity=True)
    shap_values = shap_values.reindex(fused.index)
    result = pd.DataFrame(index=fused.index)
    for feature in feature_columns:
        result[feature] = pd.to_numeric(fused[feature], errors="coerce")
        result["__shap__" + feature] = pd.to_numeric(shap_values[feature], errors="coerce")
    result.insert(0, key, result.index.astype(str))
    result = result.reset_index(drop=True)
    result.attrs["validationReason"] = ""
    return result


def _projection_coordinates(
    table: pd.DataFrame,
    summary: Dict[str, object],
    output_path: Path,
) -> Tuple[pd.DataFrame, str]:
    import numpy as np
    from sklearn.decomposition import PCA

    deep_columns = [str(column) for column in table.columns if str(column).startswith("deep__")]
    if len(deep_columns) < 2 or len(table) < 4:
        return pd.DataFrame(), ""
    values = table[deep_columns].apply(pd.to_numeric, errors="coerce")
    values = values.loc[:, values.notna().any(axis=0)]
    if values.shape[1] < 2:
        return pd.DataFrame(), ""
    values = values.replace([np.inf, -np.inf], np.nan)
    values = values.fillna(values.median()).fillna(0.0)
    array = values.values.astype(float)
    mean = array.mean(axis=0)
    std = array.std(axis=0)
    std[std <= 1e-9] = 1.0
    array = (array - mean) / std
    component_count = min(30, array.shape[0] - 1, array.shape[1])
    pca_model = PCA(n_components=max(2, component_count), random_state=42)
    reduced = pca_model.fit_transform(array)
    umap_coordinates = None
    tsne_coordinates = None
    secondary = None
    secondary_method = ""
    if len(table) >= 6:
        try:
            import umap  # type: ignore

            umap_coordinates = umap.UMAP(
                n_components=2,
                random_state=42,
                n_neighbors=min(15, len(table) - 1),
            ).fit_transform(reduced)
        except Exception:  # noqa: BLE001
            umap_coordinates = None
    if len(table) >= 4:
        try:
            from sklearn.manifold import TSNE

            perplexity = max(2.0, min(30.0, (len(table) - 1) / 3.0))
            tsne_coordinates = TSNE(
                n_components=2,
                perplexity=perplexity,
                init="pca",
                random_state=42,
                # radiomics_lab is pinned to sklearn 1.0.x.  A numeric
                # value is also valid on older supported sklearn releases.
                learning_rate=200.0,
            ).fit_transform(reduced)
        except Exception:  # noqa: BLE001
            tsne_coordinates = None
    if umap_coordinates is not None:
        secondary = umap_coordinates
        secondary_method = "UMAP"
    elif tsne_coordinates is not None:
        secondary = tsne_coordinates
        secondary_method = "t-SNE (UMAP unavailable)"
    else:
        secondary = reduced[:, :2]
        secondary_method = "PCA fallback"
    nan_coordinates = np.full((len(table), 2), np.nan, dtype=float)
    stored_umap = umap_coordinates if umap_coordinates is not None else nan_coordinates
    stored_tsne = tsne_coordinates if tsne_coordinates is not None else nan_coordinates
    result = pd.DataFrame(
        {
            ID_COLUMN: table[ID_COLUMN].astype(str).values if ID_COLUMN in table.columns else [str(index) for index in range(len(table))],
            "PCA1": reduced[:, 0],
            "PCA2": reduced[:, 1],
            "secondary1": secondary[:, 0],
            "secondary2": secondary[:, 1],
            "secondaryMethod": [secondary_method] * len(table),
            "UMAP1": stored_umap[:, 0],
            "UMAP2": stored_umap[:, 1],
            "TSNE1": stored_tsne[:, 0],
            "TSNE2": stored_tsne[:, 1],
        }
    )
    target_name = str(summary.get("target", "") or "")
    if target_name and target_name in table.columns:
        result["outcome"] = table[target_name].astype(str).values
    else:
        event_name = str(summary.get("eventColumn", "") or "")
        if event_name and event_name in table.columns:
            event = pd.to_numeric(table[event_name], errors="coerce")
            labels = pd.Series("Unknown", index=table.index, dtype=object)
            labels.loc[event == 0] = "Censored"
            labels.loc[event == 1] = "Event"
            result["outcome"] = labels.values
    result.to_csv(output_path, index=False, encoding="utf-8-sig")
    return result, secondary_method


def _deep_matrix(table: pd.DataFrame, summary: Dict[str, object], output_path: Path) -> pd.DataFrame:
    import numpy as np

    columns = [str(column) for column in table.columns if str(column).startswith("deep__")]
    if not columns or len(table) < 2:
        return pd.DataFrame()
    values = table[columns].apply(pd.to_numeric, errors="coerce")
    values = values.replace([np.inf, -np.inf], np.nan)
    variance = values.var(axis=0).sort_values(ascending=False)
    selected = [str(value) for value in variance.head(24).index]
    values = values[selected].fillna(values[selected].median()).fillna(0.0)
    z = (values - values.mean(axis=0)) / values.std(axis=0, ddof=0).replace(0.0, 1.0)
    order = list(range(len(table)))
    outcome_column = str(summary.get("target", "") or summary.get("eventColumn", "") or "")
    if outcome_column and outcome_column in table.columns:
        order = list(table.reset_index().sort_values([outcome_column, "index"]).index)
    if len(order) > 80:
        order = [order[int(index)] for index in np.linspace(0, len(order) - 1, 80)]
    result = z.iloc[order].reset_index(drop=True)
    result.insert(0, ID_COLUMN, table.iloc[order][ID_COLUMN].astype(str).values if ID_COLUMN in table.columns else [str(index) for index in order])
    if outcome_column and outcome_column in table.columns:
        result.insert(1, "outcome", table.iloc[order][outcome_column].astype(str).values)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")
    return result


def _branch_metric(frame: pd.DataFrame, summary: Dict[str, object], task: str) -> Dict[str, float]:
    import numpy as np

    result: Dict[str, float] = {}
    if frame.empty:
        return result
    if task == "classification":
        from sklearn.metrics import roc_auc_score

        for model, group in frame.groupby("model"):
            target, score, _ = _classification_pairs(group, summary)
            if len(target) >= 2 and target.nunique() == 2:
                result[str(model)] = float(roc_auc_score(target, score))
    else:
        # OOF survival branch scores are fold-local percentile risks.  Reuse the
        # same concordance definition as the modeling layer without importing it
        # (avoids a circular dependency).
        def c_index(times, events, risks) -> float:
            permissible = 0.0
            concordant = 0.0
            values = list(zip(times, events, risks))
            for left in range(len(values)):
                for right in range(left + 1, len(values)):
                    lt, le, lr = values[left]
                    rt, re, rr = values[right]
                    if lt < rt and le > 0:
                        permissible += 1.0
                        concordant += 1.0 if lr > rr else 0.5 if lr == rr else 0.0
                    elif rt < lt and re > 0:
                        permissible += 1.0
                        concordant += 1.0 if rr > lr else 0.5 if rr == lr else 0.0
            return concordant / permissible if permissible else float("nan")

        for model, group in frame.groupby("model"):
            if {"time", "event"}.issubset(group.columns):
                times = pd.to_numeric(group["time"], errors="coerce")
                events = pd.to_numeric(group["event"], errors="coerce")
                risks = pd.to_numeric(group["score"], errors="coerce")
                finite = np.isfinite(times.values) & np.isfinite(events.values) & np.isfinite(risks.values)
                finite &= times.values > 0
                if int(finite.sum()) < 2:
                    continue
                value = c_index(
                    times.values[finite],
                    events.values[finite],
                    risks.values[finite],
                )
                if math.isfinite(value):
                    result[str(model)] = float(value)
    return result


def _plot_split(ax, frame: pd.DataFrame, task: str, colors: Sequence[str]) -> None:
    if task == "classification":
        if frame.empty or not {"split", "target"}.issubset(frame.columns):
            _empty_panel(ax, "Cohort split", "No traceable split table")
            return
        counts = frame.groupby(["split", "target"]).size().unstack(fill_value=0)
        bottom = None
        for index, label in enumerate(counts.columns):
            values = counts[label].values
            ax.bar(counts.index.astype(str), values, bottom=bottom, color=colors[index % len(colors)], label=str(label))
            bottom = values if bottom is None else bottom + values
        ax.set_ylabel("Samples")
        ax.set_title("Evaluation split (not patient-level unless declared)")
        ax.legend(frameon=False, fontsize=7)
        _style_axis(ax, "y")
        return
    if frame.empty or not {"split", "event"}.issubset(frame.columns):
        _empty_panel(ax, "Cohort split", "No traceable risk-score table")
        return
    frame["outcome"] = frame["event"].map(lambda value: "Event" if float(value or 0) > 0 else "Censored")
    counts = frame.groupby(["split", "outcome"]).size().unstack(fill_value=0)
    bottom = None
    for index, label in enumerate(counts.columns):
        values = counts[label].values
        ax.bar(counts.index.astype(str), values, bottom=bottom, color=colors[index % len(colors)], label=str(label))
        bottom = values if bottom is None else bottom + values
    ax.set_ylabel("Samples")
    ax.set_title("Survival evaluation split")
    ax.legend(frameon=False, fontsize=7)
    _style_axis(ax, "y")


def _plot_training(ax, history: pd.DataFrame, colors: Sequence[str]) -> None:
    if history.empty or "epoch" not in history.columns:
        _empty_panel(ax, "Training history", "Frozen/precomputed features: no in-run training history")
        return
    epoch = pd.to_numeric(history["epoch"], errors="coerce")
    loss = pd.to_numeric(
        history.get("loss", pd.Series(float("nan"), index=history.index)),
        errors="coerce",
    )
    metric = pd.to_numeric(
        history.get("metric", pd.Series(float("nan"), index=history.index)),
        errors="coerce",
    )
    if loss.notna().any():
        ax.plot(epoch, loss, "-o", color=colors[0], label="training loss")
    if metric.notna().any():
        ax.plot(epoch, metric, "-o", color=colors[4], label="training metric")
    metric_name = str(history.get("metricName", pd.Series(["metric"])).dropna().iloc[0]) if "metricName" in history.columns and history["metricName"].notna().any() else "metric"
    ax.set_xlabel("Epoch")
    ax.set_title("Exploratory full-cohort training (%s)" % metric_name)
    ax.legend(frameon=False, fontsize=7)
    _style_axis(ax, "both")


def _plot_roc_or_metric(
    ax,
    predictions: pd.DataFrame,
    summary: Dict[str, object],
    task: str,
    colors: Sequence[str],
) -> None:
    models = _ordered_models(predictions.get("model", pd.Series(dtype=str)).tolist())
    palette = _model_color_map(models, colors)
    if not models:
        _empty_panel(ax, "Branch performance", "No OOF branch predictions")
        return
    if task == "classification":
        from sklearn.metrics import roc_auc_score, roc_curve

        drew = False
        for model in models:
            group = predictions[predictions["model"] == model]
            target, score, positive = _classification_pairs(group, summary)
            if target.nunique() != 2:
                continue
            fpr, tpr, _ = roc_curve(target, score)
            auc = roc_auc_score(target, score)
            ax.plot(fpr, tpr, color=palette[model], label="%s %.3f" % (model, auc))
            drew = True
        if not drew:
            _empty_panel(ax, "Branch ROC", "Positive-class evidence is incomplete")
            return
        ax.plot([0, 1], [0, 1], "--", color="#AAB0AF", linewidth=1)
        ax.set_xlabel("False positive rate")
        ax.set_ylabel("True positive rate")
        ax.set_title("OOF / held-out branch ROC")
        ax.legend(frameon=False, fontsize=6.7)
        _style_axis(ax, "both")
        return
    metrics = _branch_metric(predictions, summary, task)
    if not metrics:
        _empty_panel(ax, "Branch C-index", "No comparable fold-local risk evidence")
        return
    names = [name for name in models if name in metrics]
    ax.bar(names, [metrics[name] for name in names], color=[palette[name] for name in names])
    ax.axhline(0.5, linestyle="--", color="#AAB0AF", linewidth=1)
    ax.set_ylim(0.35, 1.0)
    ax.set_ylabel("C-index")
    ax.set_title("OOF branch discrimination")
    ax.tick_params(axis="x", labelrotation=20)
    _style_axis(ax, "y")


def _distribution_plot(ax, data, colors: Sequence[str]) -> None:
    import numpy as np

    arrays = [np.asarray(values, dtype=float) for values in data]
    stable = all(
        len(values) >= 2
        and np.isfinite(values).all()
        and float(np.nanstd(values)) > 1e-12
        for values in arrays
    )
    if stable:
        parts = ax.violinplot(arrays, showmedians=True, showextrema=False)
        for body, color in zip(parts["bodies"], colors):
            body.set_facecolor(color)
            body.set_edgecolor("none")
            body.set_alpha(0.62)
        parts["cmedians"].set_color("#263033")
        return
    parts = ax.boxplot(
        arrays,
        patch_artist=True,
        widths=0.55,
        showfliers=False,
        medianprops={"color": "#263033"},
    )
    for box, color in zip(parts["boxes"], colors):
        box.set_facecolor(color)
        box.set_edgecolor("none")
        box.set_alpha(0.62)


def _plot_bootstrap(ax, bootstrap: pd.DataFrame, models: Sequence[str], colors: Sequence[str]) -> None:
    if bootstrap.empty or not {"model", "value"}.issubset(bootstrap.columns):
        _empty_panel(ax, "Bootstrap distribution", "No saved resampling distribution")
        return
    palette = _model_color_map(models, colors)
    data = []
    labels = []
    for model in models:
        values = pd.to_numeric(bootstrap.loc[bootstrap["model"] == model, "value"], errors="coerce").dropna().values
        if len(values):
            labels.append(model)
            data.append(values)
    if not data:
        _empty_panel(ax, "Bootstrap distribution", "No finite bootstrap metrics")
        return
    _distribution_plot(ax, data, [palette[label] for label in labels])
    ax.set_xticks(range(1, len(labels) + 1))
    ax.set_xticklabels(labels, rotation=20)
    metric = str(bootstrap.get("metric", pd.Series(["metric"])).dropna().iloc[0]) if "metric" in bootstrap.columns and bootstrap["metric"].notna().any() else "metric"
    ax.set_ylabel(metric)
    ax.set_title("Bootstrap %s distribution" % metric)
    _style_axis(ax, "y")


def _plot_classification_matrix(ax, group: pd.DataFrame, summary: Dict[str, object], model: str, color: str) -> None:
    import numpy as np
    from sklearn.metrics import confusion_matrix

    target, score, positive = _classification_pairs(group, summary)
    if target.nunique() != 2:
        _empty_panel(ax, model, "Binary target unavailable")
        return
    predicted = (score.values >= 0.5).astype(int)
    matrix = confusion_matrix(target.astype(int).values, predicted, labels=[0, 1])
    observed_labels = {
        str(value).strip()
        for value in group.get("target", pd.Series(dtype=str)).tolist()
        if str(value).strip()
    }
    negative_candidates = sorted(
        value for value in observed_labels if value != str(positive or "").strip()
    )
    negative = negative_candidates[0] if len(negative_candidates) == 1 else "negative"
    image = ax.imshow(matrix, cmap="Blues", vmin=0)
    for row in range(2):
        for column in range(2):
            ax.text(column, row, str(int(matrix[row, column])), ha="center", va="center", fontsize=9)
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels([negative, positive or "positive"], fontsize=7)
    ax.set_yticklabels([negative, positive or "positive"], fontsize=7)
    ax.set_xlabel("Predicted @ 0.5")
    ax.set_ylabel("Observed")
    ax.set_title("%s confusion" % model)
    for spine in ax.spines.values():
        spine.set_color(color)
        spine.set_linewidth(1.4)
    image.set_clim(0, max(1, int(matrix.max())))


def _plot_survival_distribution(ax, group: pd.DataFrame, model: str, color: str) -> None:
    event = pd.to_numeric(group.get("event"), errors="coerce")
    score = pd.to_numeric(group.get("score"), errors="coerce")
    observed = score[event > 0].dropna().values
    censored = score[event <= 0].dropna().values
    if not len(observed) or not len(censored):
        _empty_panel(ax, model, "Event/censoring groups incomplete")
        return
    _distribution_plot(ax, [censored, observed], [color, color])
    ax.set_xticks([1, 2])
    ax.set_xticklabels(["Censored", "Event"])
    ax.set_ylabel("Fold-percentile risk")
    ax.set_title("%s risk distribution" % model)
    _style_axis(ax, "y")


def _plot_calibration(ax, predictions: pd.DataFrame, summary: Dict[str, object], colors: Sequence[str]) -> None:
    import numpy as np

    models = _ordered_models(predictions.get("model", pd.Series(dtype=str)).tolist())
    palette = _model_color_map(models, colors)
    drew = False
    for model in models:
        group = predictions[predictions["model"] == model].copy()
        target, score, _ = _classification_pairs(group, summary)
        if target.nunique() != 2 or len(target) < 8:
            continue
        group = pd.DataFrame({"targetBinary": target.values, "score": score.values})
        try:
            group["bin"] = pd.qcut(group["score"], q=min(8, max(3, len(group) // 10)), duplicates="drop")
        except ValueError:
            continue
        curve = group.groupby("bin", observed=True).agg(predicted=("score", "mean"), observed=("targetBinary", "mean"))
        ax.plot(curve["predicted"], curve["observed"], "-o", color=palette[model], label=model)
        drew = True
    if not drew:
        _empty_panel(ax, "Branch calibration", "Not estimable from current branch predictions")
        return
    ax.plot([0, 1], [0, 1], "--", color="#AAB0AF", linewidth=1)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Predicted probability")
    ax.set_ylabel("Observed frequency")
    ax.set_title("Branch calibration (OOF / held-out)")
    ax.legend(frameon=False, fontsize=6.5)
    _style_axis(ax, "both")


def _plot_dca(ax, predictions: pd.DataFrame, summary: Dict[str, object], colors: Sequence[str]) -> None:
    import numpy as np

    models = _ordered_models(predictions.get("model", pd.Series(dtype=str)).tolist())
    palette = _model_color_map(models, colors)
    thresholds = np.linspace(0.05, 0.90, 36)
    drew = False
    prevalence = None
    for model in models:
        group = predictions[predictions["model"] == model]
        target, score, _ = _classification_pairs(group, summary)
        if target.nunique() != 2:
            continue
        y = target.astype(int).values
        score = score.values
        prevalence = float(y.mean())
        benefits = []
        for threshold in thresholds:
            predicted = score >= threshold
            tp = float(((y == 1) & predicted).sum())
            fp = float(((y == 0) & predicted).sum())
            benefits.append(tp / len(y) - fp / len(y) * threshold / (1.0 - threshold))
        ax.plot(thresholds, benefits, color=palette[model], label=model)
        drew = True
    if not drew:
        _empty_panel(ax, "Decision curve", "Classification branch probabilities unavailable")
        return
    treat_all = prevalence - (1.0 - prevalence) * thresholds / (1.0 - thresholds)
    ax.plot(thresholds, treat_all, "--", color="#7E8586", linewidth=1, label="Treat all")
    ax.axhline(0.0, color="#AAB0AF", linewidth=1, label="Treat none")
    ax.set_xlabel("Threshold probability")
    ax.set_ylabel("Net benefit")
    ax.set_title("Branch decision curves")
    ax.legend(frameon=False, fontsize=6.2, ncol=2)
    _style_axis(ax, "both")


def _plot_projection(ax, coordinates: pd.DataFrame, x: str, y: str, title: str, colors: Sequence[str]) -> None:
    if coordinates.empty or not {x, y}.issubset(coordinates.columns):
        _empty_panel(ax, title, "Deep embedding coordinates unavailable")
        return
    numeric_x = pd.to_numeric(coordinates[x], errors="coerce")
    numeric_y = pd.to_numeric(coordinates[y], errors="coerce")
    finite = numeric_x.notna() & numeric_y.notna()
    if not finite.any():
        _empty_panel(ax, title, "%s was unavailable in the current environment" % title)
        return
    coordinates = coordinates.loc[finite].copy()
    coordinates[x] = numeric_x.loc[finite]
    coordinates[y] = numeric_y.loc[finite]
    if "outcome" in coordinates.columns:
        labels = [str(value) for value in pd.unique(coordinates["outcome"].astype(str))]
        for index, label in enumerate(labels):
            subset = coordinates[coordinates["outcome"].astype(str) == label]
            ax.scatter(subset[x], subset[y], s=18, alpha=0.74, color=colors[index % len(colors)], label=label, edgecolors="white", linewidths=0.3)
        if len(labels) <= 8:
            ax.legend(frameon=False, fontsize=6.5)
    else:
        ax.scatter(coordinates[x], coordinates[y], s=18, alpha=0.74, color=colors[0], edgecolors="white", linewidths=0.3)
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    ax.set_title(title)
    _style_axis(ax, "both")


def plot_performance_dashboard(
    output_dir: Path,
    fused_table: pd.DataFrame,
    summary: Dict[str, object],
    predictions: pd.DataFrame,
    bootstrap: pd.DataFrame,
    coordinates: pd.DataFrame,
    colors: Sequence[str],
    output_path: Path,
    split_frame: Optional[pd.DataFrame] = None,
    training_history: Optional[pd.DataFrame] = None,
    survival_calibration_path: Optional[Path] = None,
    survival_dca_path: Optional[Path] = None,
) -> bool:
    task = str(summary.get("task", "") or "")
    models = _ordered_models(predictions.get("model", pd.Series(dtype=str)).tolist())
    palette = _model_color_map(models, colors)
    plt = _plt()
    fig, axes = plt.subplots(3, 4, figsize=(16.0, 10.8), dpi=160)
    try:
        _plot_split(axes[0, 0], split_frame if isinstance(split_frame, pd.DataFrame) else pd.DataFrame(), task, colors)
        _plot_training(
            axes[0, 1],
            training_history if isinstance(training_history, pd.DataFrame) else pd.DataFrame(),
            colors,
        )
        _plot_roc_or_metric(axes[0, 2], predictions, summary, task, colors)
        _plot_bootstrap(axes[0, 3], bootstrap, models, colors)

        for index, ax in enumerate(axes[1]):
            if index >= len(models):
                _empty_panel(ax, "Branch result", "No additional real branch")
                continue
            model = models[index]
            group = predictions[predictions["model"] == model]
            if task == "classification":
                _plot_classification_matrix(ax, group, summary, model, palette[model])
            else:
                _plot_survival_distribution(ax, group, model, palette[model])

        if task == "classification":
            _plot_calibration(axes[2, 0], predictions, summary, colors)
            _plot_dca(axes[2, 1], predictions, summary, colors)
        else:
            for ax, path, title in (
                (axes[2, 0], survival_calibration_path, "IPCW landmark calibration"),
                (axes[2, 1], survival_dca_path, "IPCW landmark decision curve"),
            ):
                if path is not None:
                    try:
                        image = plt.imread(str(path))
                        ax.imshow(image)
                        ax.set_title(title)
                        ax.axis("off")
                    except Exception:  # noqa: BLE001
                        _empty_panel(ax, title, "Declared current-run figure could not be read")
                else:
                    _empty_panel(ax, title, "Not estimable for this survival cohort")
        _plot_projection(axes[2, 2], coordinates, "PCA1", "PCA2", "Deep features · PCA", colors)
        method = str(coordinates.get("secondaryMethod", pd.Series(["secondary"])).iloc[0]) if not coordinates.empty else "Secondary projection"
        _plot_projection(axes[2, 3], coordinates, "secondary1", "secondary2", "Deep features · %s" % method, colors)
        fig.suptitle("Imaging deep-learning result overview · real run evidence", fontsize=14, weight="semibold")
        fig.tight_layout(rect=(0, 0, 1, 0.965))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(output_path), bbox_inches="tight")
        return output_path.is_file() and output_path.stat().st_size > 0
    finally:
        plt.close(fig)


def _plot_heatmap(ax, matrix: pd.DataFrame) -> None:
    if matrix.empty:
        _empty_panel(ax, "Deep feature heatmap", "No deep__ feature matrix")
        return
    feature_columns = [column for column in matrix.columns if column not in {ID_COLUMN, "outcome"}]
    values = matrix[feature_columns].apply(pd.to_numeric, errors="coerce").fillna(0.0).values
    image = ax.imshow(values.T, aspect="auto", cmap="RdBu_r", vmin=-2.5, vmax=2.5)
    ax.set_xlabel("Samples (ordered by outcome when available)")
    ax.set_ylabel("Top-variance deep features")
    ax.set_title("Deep embedding Z-score heatmap")
    ax.set_yticks([])
    ax.figure.colorbar(image, ax=ax, fraction=0.035, pad=0.02, label="Z-score")


def _plot_penalty(ax, frame: pd.DataFrame, task: str, colors: Sequence[str]) -> None:
    if frame.empty:
        _empty_panel(ax, "Penalty validation", "No fold-local penalty search table")
        return
    x_name = "C" if "C" in frame.columns else "penalizer" if "penalizer" in frame.columns else ""
    y_name = "meanScore" if "meanScore" in frame.columns else "meanCIndex" if "meanCIndex" in frame.columns else ""
    if not x_name or not y_name:
        _empty_panel(ax, "Penalty validation", "Penalty table schema incomplete")
        return
    x = pd.to_numeric(frame[x_name], errors="coerce")
    y = pd.to_numeric(frame[y_name], errors="coerce")
    valid = x.notna() & y.notna() & (x > 0)
    if not valid.any():
        _empty_panel(ax, "Penalty validation", "Cross-validation score not estimable")
        return
    ax.plot(x[valid], y[valid], "-o", color=colors[4])
    best = y[valid].idxmax()
    ax.axvline(float(x.loc[best]), linestyle="--", color=colors[0], label="selected %.3g" % float(x.loc[best]))
    ax.set_xscale("log")
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    ax.set_title("Fold-local regularization selection")
    ax.legend(frameon=False, fontsize=7)
    _style_axis(ax, "both")


def _plot_coefficients(ax, frame: pd.DataFrame, colors: Sequence[str]) -> None:
    if frame.empty or not {"feature", "coefficient"}.issubset(frame.columns):
        _empty_panel(ax, "Selected coefficients", "No selected-feature coefficient table")
        return
    frame["coefficient"] = pd.to_numeric(frame["coefficient"], errors="coerce")
    deep = frame[frame["feature"].astype(str).str.startswith("deep__")].dropna(subset=["coefficient"])
    data = (deep if not deep.empty else frame.dropna(subset=["coefficient"])).copy()
    data = data.reindex(data["coefficient"].abs().sort_values(ascending=False).index).head(12).sort_values("coefficient")
    if data.empty:
        _empty_panel(ax, "Selected coefficients", "No finite selected-feature coefficients")
        return
    labels = [str(value).replace("deep__", "")[-28:] for value in data["feature"]]
    ax.barh(labels, data["coefficient"], color=[colors[4] if value < 0 else colors[0] for value in data["coefficient"]])
    ax.axvline(0.0, color="#AAB0AF", linewidth=1)
    ax.set_title("Final-fit deep/fusion coefficients")
    ax.set_xlabel("Coefficient (not a validation metric)")
    _style_axis(ax, "x")


def _plot_existing(ax, path: Path, title: str) -> None:
    if not path.is_file():
        _empty_panel(ax, title, "Registered source figure unavailable")
        return
    plt = _plt()
    try:
        ax.imshow(plt.imread(str(path)))
        ax.set_title(title)
        ax.axis("off")
    except Exception:  # noqa: BLE001
        _empty_panel(ax, title, "Registered source figure could not be read")


def _plot_shap_dependence(ax, aligned: pd.DataFrame, colors: Sequence[str]) -> None:
    common = [
        str(column)
        for column in aligned.columns
        if str(column).startswith("deep__") and "__shap__" + str(column) in aligned.columns
    ]
    if aligned.empty or not common:
        _empty_panel(ax, "SHAP dependence", "No ID-aligned deep-feature SHAP table")
        return
    scored = []
    for name in common:
        score = float(
            pd.to_numeric(aligned["__shap__" + name], errors="coerce").abs().mean()
        )
        if math.isfinite(score):
            scored.append((score, name))
    if not scored:
        _empty_panel(ax, "SHAP dependence", "Aligned SHAP values were not finite")
        return
    feature = max(scored)[1]
    x = pd.to_numeric(aligned[feature], errors="coerce")
    y = pd.to_numeric(aligned["__shap__" + feature], errors="coerce")
    valid = x.notna() & y.notna()
    ax.scatter(x[valid], y[valid], s=18, alpha=0.68, color=colors[0], edgecolors="white", linewidths=0.3)
    ax.axhline(0.0, color="#AAB0AF", linewidth=1)
    ax.set_xlabel(str(feature).replace("deep__", "")[-30:])
    ax.set_ylabel("SHAP contribution")
    ax.set_title("Deep-feature SHAP dependence")
    _style_axis(ax, "both")


def _plot_model_comparison(ax, frame: pd.DataFrame, colors: Sequence[str]) -> None:
    if frame.empty or "model" not in frame.columns:
        _empty_panel(ax, "Branch comparison", "No branch comparison table")
        return
    metric = "auc" if "auc" in frame.columns else "cIndex" if "cIndex" in frame.columns else ""
    if not metric:
        _empty_panel(ax, "Branch comparison", "No comparable metric")
        return
    models = _ordered_models(frame["model"].tolist())
    palette = _model_color_map(models, colors)
    values = []
    valid_models = []
    for model in models:
        row = frame[frame["model"] == model].iloc[0]
        value = pd.to_numeric(pd.Series([row[metric]]), errors="coerce").iloc[0]
        if pd.notna(value) and math.isfinite(float(value)) and 0.0 <= float(value) <= 1.0:
            valid_models.append(model)
            values.append(float(value))
    if not values:
        _empty_panel(ax, "Branch comparison", "No finite comparable metric")
        return
    models = valid_models
    ax.bar(models, values, color=[palette[model] for model in models])
    ax.set_ylim(max(0.0, min(values) - 0.12), min(1.0, max(values) + 0.08))
    ax.set_ylabel(metric)
    ax.set_title(" / ".join(models))
    ax.tick_params(axis="x", labelrotation=20)
    _style_axis(ax, "y")


def _plot_probability_violin(ax, predictions: pd.DataFrame, summary: Dict[str, object], task: str, colors: Sequence[str]) -> None:
    models = _ordered_models(predictions.get("model", pd.Series(dtype=str)).tolist())
    if not models:
        _empty_panel(ax, "Prediction distributions", "No OOF branch predictions")
        return
    palette = _model_color_map(models, colors)
    arrays = []
    labels = []
    for model in models:
        values = pd.to_numeric(predictions.loc[predictions["model"] == model, "score"], errors="coerce").dropna().values
        if len(values):
            arrays.append(values)
            labels.append(model)
    if not arrays:
        _empty_panel(ax, "Prediction distributions", "No finite branch scores")
        return
    _distribution_plot(ax, arrays, [palette[model] for model in labels])
    ax.set_xticks(range(1, len(labels) + 1))
    ax.set_xticklabels(labels, rotation=20)
    ax.set_ylabel("P(positive)" if task == "classification" else "Fold-percentile risk")
    ax.set_title("Patient score distributions")
    _style_axis(ax, "y")


def plot_feature_diagnostics(
    output_dir: Path,
    fused_table: pd.DataFrame,
    summary: Dict[str, object],
    predictions: pd.DataFrame,
    coordinates: pd.DataFrame,
    matrix: pd.DataFrame,
    colors: Sequence[str],
    output_path: Path,
    penalty_table: Optional[pd.DataFrame] = None,
    selected_features: Optional[pd.DataFrame] = None,
    aligned_shap: Optional[pd.DataFrame] = None,
    model_comparison: Optional[pd.DataFrame] = None,
    shap_summary_path: Optional[Path] = None,
) -> bool:
    task = str(summary.get("task", "") or "")
    plt = _plt()
    fig, axes = plt.subplots(3, 3, figsize=(15.0, 12.0), dpi=160)
    try:
        _plot_heatmap(axes[0, 0], matrix)
        _plot_penalty(
            axes[0, 1],
            penalty_table if isinstance(penalty_table, pd.DataFrame) else pd.DataFrame(),
            task,
            colors,
        )
        _plot_coefficients(
            axes[0, 2],
            selected_features if isinstance(selected_features, pd.DataFrame) else pd.DataFrame(),
            colors,
        )
        if shap_summary_path is not None:
            _plot_existing(axes[1, 0], shap_summary_path, "Fusion-model SHAP summary")
        else:
            _empty_panel(axes[1, 0], "Fusion-model SHAP summary", "No declared current-run SHAP figure")
        _plot_shap_dependence(
            axes[1, 1],
            aligned_shap if isinstance(aligned_shap, pd.DataFrame) else pd.DataFrame(),
            colors,
        )
        _plot_model_comparison(
            axes[1, 2],
            model_comparison if isinstance(model_comparison, pd.DataFrame) else pd.DataFrame(),
            colors,
        )
        _plot_probability_violin(axes[2, 0], predictions, summary, task, colors)
        _plot_projection(axes[2, 1], coordinates, "PCA1", "PCA2", "Deep features · PCA", colors)
        method = str(coordinates.get("secondaryMethod", pd.Series(["secondary"])).iloc[0]) if not coordinates.empty else "Secondary projection"
        _plot_projection(axes[2, 2], coordinates, "secondary1", "secondary2", "Deep features · %s" % method, colors)
        fig.suptitle("Deep feature selection and fusion explanation", fontsize=14, weight="semibold")
        fig.tight_layout(rect=(0, 0, 1, 0.965))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(output_path), bbox_inches="tight")
        return output_path.is_file() and output_path.stat().st_size > 0
    finally:
        plt.close(fig)


def _panel_letter(ax, value: str) -> None:
    ax.text(
        -0.13,
        1.08,
        value,
        transform=ax.transAxes,
        fontsize=9,
        fontweight="bold",
        va="top",
    )


def plot_embedding_projection(
    coordinates: pd.DataFrame,
    colors: Sequence[str],
    output_path: Path,
) -> bool:
    """Render a compact Nature-style PCA/UMAP/t-SNE representation panel."""

    if coordinates.empty:
        return False
    plt = _plt()
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.65), dpi=240)
    try:
        _plot_projection(
            axes[0],
            coordinates,
            "PCA1",
            "PCA2",
            "PCA reference",
            colors,
        )
        _plot_projection(
            axes[1],
            coordinates,
            "UMAP1",
            "UMAP2",
            "UMAP",
            colors,
        )
        _plot_projection(
            axes[2],
            coordinates,
            "TSNE1",
            "TSNE2",
            "t-SNE",
            colors,
        )
        for letter, ax in zip(("a", "b", "c"), axes):
            _panel_letter(ax, letter)
            ax.title.set_fontsize(8)
            ax.xaxis.label.set_size(6.5)
            ax.yaxis.label.set_size(6.5)
            ax.tick_params(labelsize=6)
        fig.suptitle(
            "Deep-feature representation",
            fontsize=9,
            fontweight="semibold",
        )
        fig.text(
            0.5,
            0.015,
            "Exploratory full-cohort projection; fixed random state 42. Separation is descriptive, not validation.",
            ha="center",
            fontsize=6.2,
            color="#5E6466",
        )
        fig.tight_layout(rect=(0.0, 0.06, 1.0, 0.93), w_pad=1.05)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(output_path), bbox_inches="tight")
        return output_path.is_file() and output_path.stat().st_size > 0
    finally:
        plt.close(fig)


def _plot_deep_shap_importance(
    ax,
    aligned: pd.DataFrame,
    colors: Sequence[str],
) -> None:
    features = [
        str(column)
        for column in aligned.columns
        if str(column).startswith("deep__")
        and "__shap__" + str(column) in aligned.columns
    ]
    ranked = []
    for feature in features:
        value = float(
            pd.to_numeric(aligned["__shap__" + feature], errors="coerce")
            .abs()
            .mean()
        )
        if math.isfinite(value):
            ranked.append((value, feature))
    ranked = sorted(ranked, reverse=True)[:12]
    if not ranked:
        _empty_panel(ax, "Deep-feature SHAP", "No finite ID-aligned deep-feature SHAP values")
        return
    ranked.reverse()
    values = [item[0] for item in ranked]
    labels = [item[1].replace("deep__", "")[-24:] for item in ranked]
    ax.barh(labels, values, color=colors[0], alpha=0.88)
    ax.set_xlabel("mean |SHAP| (linear margin)")
    ax.set_title("Deep-feature global importance")
    _style_axis(ax, "x")


def plot_deep_shap_explanation(
    aligned_shap: pd.DataFrame,
    shap_summary_path: Optional[Path],
    colors: Sequence[str],
    output_path: Path,
    task: str,
) -> bool:
    """Render current-run fusion/deep SHAP without implying pixel attribution."""

    if aligned_shap.empty or shap_summary_path is None:
        return False
    plt = _plt()
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.85), dpi=240)
    try:
        _plot_existing(axes[0], shap_summary_path, "Fusion-model SHAP summary")
        _plot_deep_shap_importance(axes[1], aligned_shap, colors)
        _plot_shap_dependence(axes[2], aligned_shap, colors)
        for letter, ax in zip(("a", "b", "c"), axes):
            _panel_letter(ax, letter)
            ax.title.set_fontsize(8)
            ax.xaxis.label.set_size(6.5)
            ax.yaxis.label.set_size(6.5)
            ax.tick_params(labelsize=6)
        margin = "log-odds" if task == "classification" else "Cox linear predictor"
        fig.suptitle(
            "Final-fit linear fusion SHAP · %s" % margin,
            fontsize=9,
            fontweight="semibold",
        )
        fig.text(
            0.5,
            0.012,
            "Descriptive model explanation; not pixel SHAP, causal attribution, or validation evidence.",
            ha="center",
            fontsize=6.2,
            color="#5E6466",
        )
        fig.tight_layout(rect=(0.0, 0.06, 1.0, 0.93), w_pad=1.0)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(output_path), bbox_inches="tight")
        return output_path.is_file() and output_path.stat().st_size > 0
    finally:
        plt.close(fig)


def _patient_key_column(frame: pd.DataFrame) -> str:
    for candidate in (ID_COLUMN, "ID", "patientId", "patient_id"):
        if candidate in frame.columns:
            return candidate
    return ""


def _prediction_pivot(predictions: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    key = _patient_key_column(predictions)
    if not key or predictions.empty or not {"model", "score"}.issubset(predictions.columns):
        return pd.DataFrame(), pd.DataFrame()
    meta_columns = [column for column in ("target", "time", "event", "split", "positiveClass") if column in predictions.columns]
    if predictions.duplicated(subset=[key, "model"], keep=False).any():
        return pd.DataFrame(), pd.DataFrame()
    for column in meta_columns:
        if (predictions.groupby(key, dropna=False)[column].nunique(dropna=False) > 1).any():
            return pd.DataFrame(), pd.DataFrame()
    meta = predictions[[key] + meta_columns].drop_duplicates(subset=[key]).set_index(key)
    try:
        pivot = predictions.pivot(index=key, columns="model", values="score")
    except ValueError:
        return pd.DataFrame(), pd.DataFrame()
    if pivot.isna().any().any():
        return pd.DataFrame(), pd.DataFrame()
    return pivot, meta


def _plot_agreement(ax, pivot: pd.DataFrame, task: str, colors: Sequence[str]) -> None:
    if pivot.empty or pivot.shape[1] < 2:
        _empty_panel(ax, "Prediction agreement", "At least two branch predictions are required")
        return
    models = _ordered_models(pivot.columns)
    binary = pd.DataFrame(index=pivot.index)
    for model in models:
        threshold = 0.5 if task == "classification" else float(pivot[model].median())
        binary[model] = (pivot[model] >= threshold).astype(int)
    patterns = binary.astype(str).agg("".join, axis=1).value_counts().head(10)
    x = list(range(len(patterns)))
    ax.bar(x, patterns.values, color=colors[0])
    ax.set_xticks(x)
    ax.set_xticklabels(patterns.index, rotation=45, ha="right", fontsize=7)
    ax.set_ylabel("Samples")
    ax.set_xlabel("Branch pattern (%s)" % ",".join(model[0] for model in models))
    ax.set_title("Prediction agreement patterns")
    _style_axis(ax, "y")


def _plot_hard_cases(ax, pivot: pd.DataFrame, meta: pd.DataFrame, task: str, colors: Sequence[str]) -> None:
    import numpy as np

    if pivot.empty:
        _empty_panel(ax, "Hard-case spectrum", "No aligned branch predictions")
        return
    fusion_name = "Fusion" if "Fusion" in pivot.columns else "Combined" if "Combined" in pivot.columns else str(pivot.columns[-1])
    center = 0.5 if task == "classification" else float(pivot[fusion_name].median())
    order = (pivot[fusion_name] - center).abs().sort_values(ascending=False).index
    ordered = pivot.loc[order]
    x = np.arange(len(ordered))
    ax.fill_between(x, ordered.min(axis=1).values, ordered.max(axis=1).values, color=colors[3], alpha=0.22, label="inter-branch range")
    ax.plot(x, ordered[fusion_name].values, color=colors[0], linewidth=1.5, label=fusion_name)
    ax.axhline(center, linestyle="--", color="#6F7778", linewidth=1)
    ax.set_xlabel("Samples sorted easy → hard")
    ax.set_ylabel("Probability" if task == "classification" else "Risk percentile")
    ax.set_title("Hard-case spectrum")
    ax.legend(frameon=False, fontsize=7)
    _style_axis(ax, "both")


def _plot_waterfall(ax, pivot: pd.DataFrame, task: str, colors: Sequence[str]) -> None:
    import numpy as np

    if pivot.empty:
        _empty_panel(ax, "Uncertainty waterfall", "No aligned branch predictions")
        return
    fusion_name = "Fusion" if "Fusion" in pivot.columns else "Combined" if "Combined" in pivot.columns else str(pivot.columns[-1])
    ordered = pivot.sort_values(fusion_name)
    x = np.arange(len(ordered))
    spread = ordered.max(axis=1) - ordered.min(axis=1)
    color_values = [colors[4] if value >= (0.5 if task == "classification" else ordered[fusion_name].median()) else colors[1] for value in ordered[fusion_name]]
    ax.bar(x, ordered[fusion_name].values, color=color_values, width=1.0, alpha=0.78)
    ax.vlines(x, ordered.min(axis=1).values, ordered.max(axis=1).values, color=colors[3], alpha=0.35, linewidth=0.6)
    ax.set_xlabel("Samples sorted by Fusion score")
    ax.set_ylabel("Probability" if task == "classification" else "Risk percentile")
    ax.set_title("Uncertainty-aware waterfall · branch spread median %.3f" % float(spread.median()))
    _style_axis(ax, "both")


def _plot_clinical_impact(ax, pivot: pd.DataFrame, meta: pd.DataFrame, task: str, colors: Sequence[str]) -> None:
    import numpy as np

    if pivot.empty:
        _empty_panel(ax, "Clinical impact", "No aligned branch predictions")
        return
    fusion_name = "Fusion" if "Fusion" in pivot.columns else "Combined" if "Combined" in pivot.columns else str(pivot.columns[-1])
    thresholds = np.linspace(0.05, 0.95, 37)
    score = pivot[fusion_name].astype(float)
    selected = [(score >= threshold).sum() for threshold in thresholds]
    ax.plot(thresholds, selected, color=colors[0], linewidth=2, label="flagged high risk")
    if task == "classification" and "target" in meta.columns:
        positive = str(meta.get("positiveClass", pd.Series(dtype=str)).dropna().iloc[0]) if "positiveClass" in meta.columns and meta["positiveClass"].notna().any() else "1"
        truth = meta["target"].astype(str) == positive
        captured = [int((truth.reindex(score.index).fillna(False) & (score >= threshold)).sum()) for threshold in thresholds]
        ax.plot(thresholds, captured, color=colors[4], linewidth=2, label="observed positives captured")
        ax.set_title("Clinical impact curve")
    else:
        ax.set_title("Risk capture curve (descriptive)")
    ax.set_xlabel("Threshold")
    ax.set_ylabel("Patients")
    ax.legend(frameon=False, fontsize=7)
    _style_axis(ax, "both")


def _plot_rank_probability(ax, bootstrap: pd.DataFrame, models: Sequence[str], colors: Sequence[str]) -> None:
    if bootstrap.empty or not {"iteration", "model", "value"}.issubset(bootstrap.columns) or len(models) < 2:
        _empty_panel(ax, "Model rank probability", "Saved bootstrap iterations are required")
        return
    pivot = bootstrap.pivot_table(index="iteration", columns="model", values="value", aggfunc="first")
    present = [model for model in models if model in pivot.columns]
    if len(present) < 2:
        _empty_panel(ax, "Model rank probability", "Fewer than two comparable models")
        return
    ranks = pivot[present].rank(axis=1, ascending=False, method="min")
    bottom = [0.0] * len(present)
    for rank in range(1, len(present) + 1):
        values = [(ranks[model] == rank).mean() for model in present]
        ax.bar(present, values, bottom=bottom, color=colors[(rank - 1) % len(colors)], label="Rank %d" % rank)
        bottom = [left + right for left, right in zip(bottom, values)]
    ax.set_ylim(0, 1)
    ax.set_ylabel("Bootstrap probability")
    ax.set_title("Model rank probability")
    ax.tick_params(axis="x", labelrotation=20)
    ax.legend(frameon=False, fontsize=6, ncol=2)
    _style_axis(ax, "y")


def _plot_paired(ax, pivot: pd.DataFrame, colors: Sequence[str]) -> None:
    import numpy as np

    if pivot.empty or pivot.shape[1] < 2:
        _empty_panel(ax, "Paired predictions", "At least two branch predictions are required")
        return
    models = _ordered_models(pivot.columns)
    data = pivot[models].dropna()
    if data.empty:
        _empty_panel(ax, "Paired predictions", "No complete patient rows")
        return
    spread = data.max(axis=1) - data.min(axis=1)
    selected = data.loc[spread.sort_values(ascending=False).head(24).index]
    x = np.arange(len(models))
    for _, row in selected.iterrows():
        ax.plot(x, row.values.astype(float), color=colors[0], alpha=0.20, linewidth=0.8)
    ax.plot(x, selected.median(axis=0).values, color=colors[4], linewidth=2.4, marker="o", label="median")
    ax.set_xticks(x)
    ax.set_xticklabels(models, rotation=20)
    ax.set_ylabel("Patient score")
    ax.set_title("Patient-level paired branch predictions")
    ax.legend(frameon=False, fontsize=7)
    _style_axis(ax, "both")


def plot_prediction_consistency(
    summary: Dict[str, object],
    predictions: pd.DataFrame,
    bootstrap: pd.DataFrame,
    colors: Sequence[str],
    output_path: Path,
) -> bool:
    task = str(summary.get("task", "") or "")
    pivot, meta = _prediction_pivot(predictions)
    models = _ordered_models(pivot.columns if not pivot.empty else [])
    plt = _plt()
    fig, axes = plt.subplots(2, 3, figsize=(15.2, 8.4), dpi=160)
    try:
        _plot_agreement(axes[0, 0], pivot, task, colors)
        _plot_hard_cases(axes[0, 1], pivot, meta, task, colors)
        _plot_waterfall(axes[0, 2], pivot, task, colors)
        _plot_clinical_impact(axes[1, 0], pivot, meta, task, colors)
        _plot_rank_probability(axes[1, 1], bootstrap, models, colors)
        _plot_paired(axes[1, 2], pivot, colors)
        fig.suptitle("Branch consistency, uncertainty and hard-case analysis", fontsize=14, weight="semibold")
        fig.tight_layout(rect=(0, 0, 1, 0.955))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(output_path), bbox_inches="tight")
        return output_path.is_file() and output_path.stat().st_size > 0
    finally:
        plt.close(fig)


def _figure_status(
    key: str,
    path: Path,
    role: str,
    root: Path,
    sources: Sequence[Path],
    reason: str = "",
    generated: bool = True,
    expected_digest: str = "",
) -> Dict[str, object]:
    snapshot = _png_snapshot(path, root, expected_digest=expected_digest) if generated else None
    source_records = []
    observed_sources = set()
    for source in sources:
        record = _source_record(source, root)
        identity = str(record.get("relativePath", "") or "").casefold()
        if record and identity and identity not in observed_sources:
            observed_sources.add(identity)
            source_records.append(record)
    available = snapshot is not None
    return {
        "status": "generated" if available else "unavailable_with_reason",
        "path": str(snapshot["relativePath"]) if available else "",
        "relativePath": str(snapshot["relativePath"]) if available else "",
        "sha256": str(snapshot["sha256"]) if available else "",
        "bytes": int(snapshot["bytes"]) if available else 0,
        "role": role,
        "reason": "" if available else (reason or "required evidence was not available"),
        "sources": source_records,
        "scientificImagePolicy": "preserve_source_pixels" if role == "medical_image_explanation" else "data_driven_statistics",
    }


def _load_explainability_manifest(
    output_dir: Path,
    incoming: Dict[str, object],
) -> Tuple[Optional[Dict[str, object]], Optional[Path], str]:
    value = str(incoming.get("manifestPath", "") or "").strip()
    if not value:
        return None, None, "explainability manifest path was not declared"
    expected = output_dir / "analysis" / "deep_explainability_manifest.json"
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = output_dir / candidate
    if not _same_path(candidate, expected):
        return None, None, "explainability manifest path was not the fixed current-run path"
    safe = _safe_regular_file(expected, output_dir)
    if safe is None:
        return None, None, "explainability manifest was missing or unsafe"
    try:
        before_digest = _digest(safe, root=output_dir)
        disk = json.loads(safe.read_text(encoding="utf-8-sig"))
        after_digest = _digest(safe, root=output_dir)
    except (OSError, UnicodeError, ValueError, TypeError):
        return None, None, "explainability manifest could not be decoded"
    if (
        not isinstance(disk, dict)
        or not before_digest
        or not hmac.compare_digest(before_digest, after_digest)
    ):
        return None, None, "explainability manifest changed while it was read"
    if (
        str(disk.get("schema", "") or "")
        != "huangsir.radiomics.deep_explainability.v1"
        or str(disk.get("status", "") or "").strip().lower() != "available"
    ):
        return None, None, "explainability manifest schema or status was invalid"
    for key in (
        "schema",
        "status",
        "task",
        "modelId",
        "artifacts",
        "figures",
        "provenance",
    ):
        if disk.get(key) != incoming.get(key):
            return None, None, "explainability manifest does not match the supplied current-run summary"
    return disk, safe, ""


def _candidate_path(value: object, output_dir: Path) -> Path:
    if isinstance(value, dict):
        value = value.get("path", "")
    path = Path(str(value or ""))
    return path if path.is_absolute() else output_dir / path


def _validated_declared_sources(
    values: object,
    output_dir: Path,
) -> Tuple[List[Path], str]:
    if not isinstance(values, list):
        return [], ""
    result = []
    for value in values:
        if not isinstance(value, dict):
            return [], "declared explainability sources require path and sha256 records"
        path_value = value.get("path", value.get("relativePath", ""))
        expected_digest = _valid_digest(value.get("sha256", value.get("digest", "")))
        if not expected_digest:
            return [], "declared explainability source digest is missing or invalid"
        path = _candidate_path(path_value, output_dir)
        safe = _safe_regular_file(path, output_dir)
        if safe is None:
            return [], "declared explainability source was missing or unsafe"
        if expected_digest and not hmac.compare_digest(_digest(safe, root=output_dir), expected_digest):
            return [], "declared explainability source digest did not match"
        result.append(safe)
    return result, ""


def _normalize_explainability(
    output_dir: Path,
    summary: Optional[Dict[str, object]],
    current_task: str = "",
) -> Dict[str, Dict[str, object]]:
    incoming = summary if isinstance(summary, dict) else {}
    incoming_figures = incoming.get("figures", {}) if isinstance(incoming.get("figures", {}), dict) else {}
    top_status = str(incoming.get("status", "") or "").strip().lower()
    actual_manifest = None
    actual_manifest_path = None
    actual_manifest_reason = ""
    if top_status == "available":
        incoming_task = str(incoming.get("task", "") or "").strip().lower()
        if current_task and incoming_task != str(current_task).strip().lower():
            actual_manifest_reason = "explainability task did not match the current analysis"
        else:
            actual_manifest, actual_manifest_path, actual_manifest_reason = _load_explainability_manifest(
                output_dir,
                incoming,
            )
    actual_figures = (
        actual_manifest.get("figures", {})
        if isinstance(actual_manifest, dict)
        and isinstance(actual_manifest.get("figures", {}), dict)
        else {}
    )
    result: Dict[str, Dict[str, object]] = {}
    for key in (
        "deepAttentionAtlasPath",
        "deepCamGalleryPath",
        "deepPatchAttributionPath",
        "deepPatientExplanationPath",
    ):
        name, role = FIGURE_SPECS[key]
        expected = output_dir / "analysis" / name
        if top_status == "available":
            candidate_value = actual_figures.get(key, {})
        else:
            candidate_value = incoming_figures.get(key, {})
        candidate = candidate_value if isinstance(candidate_value, dict) else {}
        reason = str(
            candidate.get("reason", "")
            or incoming.get("reason", "")
            or "raw images, compatible weights, or downstream target were unavailable"
        )
        generated = False
        expected_digest = ""
        sources: List[Path] = []

        if candidate:
            status = str(candidate.get("status", "") or "").strip().lower()
            declared = _candidate_path(candidate.get("path", ""), output_dir)
            expected_digest = _valid_digest(candidate.get("sha256", candidate.get("digest", "")))
            if status != "generated":
                reason = reason or "upstream figure was not generated"
            elif not _same_path(declared, expected):
                reason = "upstream figure did not use its fixed result path"
            elif not expected_digest:
                reason = "upstream figure digest was missing or invalid"
            else:
                sources, source_reason = _validated_declared_sources(candidate.get("sources", []), output_dir)
                if source_reason:
                    reason = source_reason
                else:
                    if top_status == "available" and actual_manifest_path is not None:
                        sources.append(actual_manifest_path)
                    generated = True
        elif top_status == "available":
            if actual_manifest is None or actual_manifest_path is None:
                reason = actual_manifest_reason or "current-run explainability manifest was invalid"
            else:
                reason = "current-run explainability manifest omitted a hash-bound figure record"
        elif top_status:
            reason = str(incoming.get("reason", "") or "upstream explainability was unavailable")

        result[key] = _figure_status(
            key,
            expected,
            role,
            output_dir,
            sources,
            reason=reason,
            generated=generated,
            expected_digest=expected_digest,
        )
    return result


def _table_source(
    path: Path,
    root: Path,
    required_columns: Sequence[str] = (),
) -> Tuple[pd.DataFrame, Optional[Path]]:
    safe = _safe_regular_file(path, root)
    if safe is None:
        return pd.DataFrame(), None
    frame = _read_csv(safe, root=root)
    if frame.empty or not set(required_columns).issubset(frame.columns):
        return pd.DataFrame(), None
    return frame, safe


def _declared_table_source(
    summary: Dict[str, object],
    key: str,
    expected: Path,
    root: Path,
    required_columns: Sequence[str] = (),
) -> Tuple[pd.DataFrame, Optional[Path]]:
    value = str(summary.get(key, "") or "").strip()
    if not value:
        return pd.DataFrame(), None
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    if not _same_path(candidate, expected):
        return pd.DataFrame(), None
    return _table_source(expected, root, required_columns)


def _append_source(paths: List[Path], path: Optional[Path]) -> None:
    if path is None:
        return
    identity = os.path.normcase(str(_absolute_lexical(path)))
    if all(os.path.normcase(str(_absolute_lexical(existing))) != identity for existing in paths):
        paths.append(path)


def build_deep_result_analysis(
    output_dir: object,
    fused_table: pd.DataFrame,
    analysis_summary: Dict[str, object],
    colors: Optional[Sequence[str]] = None,
    explainability_summary: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Build the eight-figure DL result manifest from current-run evidence.

    Statistical dashboards are rendered only when at least one validated
    current-run source is available.  Medical explanation figures are
    registered only when the explainability layer returns traceable fixed-path
    artifacts; otherwise the exact unavailable reason is kept in the manifest.
    """

    root = _absolute_lexical(Path(str(output_dir)))
    root.mkdir(parents=True, exist_ok=True)
    require_directory_no_reparse(root)
    analysis_dir = root / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    require_directory_no_reparse(analysis_dir)
    palette = _colors(colors)
    summary = analysis_summary if isinstance(analysis_summary, dict) else {}
    task = str(summary.get("task", "") or "").strip().lower()
    fused = fused_table.copy() if isinstance(fused_table, pd.DataFrame) else pd.DataFrame()
    warnings: List[str] = []

    prediction_path = analysis_dir / "model_comparison_predictions.csv"
    bootstrap_path = analysis_dir / "model_comparison_bootstrap.csv"
    coordinate_path = analysis_dir / "deep_embedding_coordinates.csv"
    matrix_path = analysis_dir / "deep_feature_matrix.csv"
    performance_path = analysis_dir / FIGURE_SPECS["deepPerformanceDashboardPath"][0]
    diagnostics_path = analysis_dir / FIGURE_SPECS["deepFeatureDiagnosticsPath"][0]
    embedding_projection_path = analysis_dir / FIGURE_SPECS["deepEmbeddingProjectionPath"][0]
    shap_explanation_path = analysis_dir / FIGURE_SPECS["deepShapExplanationPath"][0]
    consistency_path = analysis_dir / FIGURE_SPECS["deepPredictionConsistencyPath"][0]
    manifest_path = analysis_dir / "deep_result_manifest.json"
    manifest_temp = analysis_dir / "deep_result_manifest.json.tmp"
    for path in (
        coordinate_path,
        matrix_path,
        performance_path,
        diagnostics_path,
        embedding_projection_path,
        shap_explanation_path,
        consistency_path,
        manifest_path,
        manifest_temp,
    ):
        _remove_derived_file(path, root)

    raw_predictions, prediction_source = _declared_table_source(
        summary,
        "modelComparisonPredictionPath",
        prediction_path,
        root,
    )
    predictions = _normalize_prediction_table(
        raw_predictions,
        task,
        positive_class=str(summary.get("positiveClass", "") or ""),
    )
    prediction_reason = _table_reason(
        predictions,
        "paired branch predictions were unavailable",
    )
    if predictions.empty:
        prediction_source = None
        warnings.append("deep branch predictions rejected: %s" % prediction_reason)

    models = _ordered_models(predictions.get("model", pd.Series(dtype=str)).tolist())
    raw_bootstrap, bootstrap_source = _declared_table_source(
        summary,
        "modelComparisonBootstrapPath",
        bootstrap_path,
        root,
    )
    bootstrap = _normalize_bootstrap_table(raw_bootstrap, task, models)
    if bootstrap.empty:
        bootstrap_source = None
        if not raw_bootstrap.empty:
            warnings.append(
                "deep bootstrap evidence rejected: %s"
                % _table_reason(bootstrap, "bootstrap validation failed")
            )

    coordinates = pd.DataFrame()
    secondary_method = ""
    coordinate_source = None
    try:
        coordinates, secondary_method = _projection_coordinates(fused, summary, coordinate_path)
        if not coordinates.empty:
            coordinate_source = _safe_regular_file(coordinate_path, root)
    except Exception as exc:  # noqa: BLE001 - isolate one derived result
        warnings.append("deep embedding projection unavailable: %s" % type(exc).__name__)
        _remove_derived_file(coordinate_path, root)

    matrix = pd.DataFrame()
    matrix_source = None
    try:
        matrix = _deep_matrix(fused, summary, matrix_path)
        if not matrix.empty:
            matrix_source = _safe_regular_file(matrix_path, root)
    except Exception as exc:  # noqa: BLE001 - isolate one derived result
        warnings.append("deep feature matrix unavailable: %s" % type(exc).__name__)
        _remove_derived_file(matrix_path, root)

    split_path = analysis_dir / (
        "final_model_apparent_predictions.csv"
        if task == "classification"
        else "risk_scores.csv"
    )
    split_required = ("split", "target") if task == "classification" else ("split", "event")
    split_key = "apparentPredictionPath" if task == "classification" else "riskScoresPath"
    split_frame, split_source = _declared_table_source(
        summary,
        split_key,
        split_path,
        root,
        split_required,
    )
    if task == "survival" and not split_frame.empty:
        split_frame = split_frame.copy()
        split_frame["event"] = pd.to_numeric(split_frame["event"], errors="coerce")
        if split_frame["event"].isna().any() or not set(split_frame["event"].tolist()).issubset({0, 1}):
            split_frame, split_source = pd.DataFrame(), None

    training_path = root / "deep_training" / "training_history.csv"
    raw_history, training_source = _table_source(training_path, root, ("epoch",))
    training_history = _normalize_training_history(raw_history)
    if training_history.empty:
        training_source = None

    penalty_name = (
        "classification_penalty_validation.csv"
        if task == "classification"
        else "cox_penalty_validation.csv"
    )
    penalty_table, penalty_source = _declared_table_source(
        summary,
        "penaltyValidationPath",
        analysis_dir / penalty_name,
        root,
    )
    selected_features, selected_source = _declared_table_source(
        summary,
        "selectedFeaturesPath",
        analysis_dir / "selected_features.csv",
        root,
        ("feature", "coefficient"),
    )
    model_comparison, comparison_source = _declared_table_source(
        summary,
        "modelComparisonTablePath",
        analysis_dir / "model_comparison.csv",
        root,
        ("model",),
    )
    raw_shap, shap_source = _table_source(analysis_dir / "shap_values.csv", root)
    aligned_shap = _align_shap_values(raw_shap, fused)
    if aligned_shap.empty:
        shap_source = None
        if not raw_shap.empty:
            warnings.append(
                "deep SHAP dependence rejected: %s"
                % _table_reason(aligned_shap, "SHAP identity alignment failed")
            )

    shap_summary_path = _declared_png(
        summary,
        "shapSummaryPath",
        root,
        analysis_dir / "shap_summary.png",
    )
    if shap_summary_path is None:
        aligned_shap = _invalid_table(
            "SHAP values were not accompanied by a declared current-run summary figure"
        )
        shap_source = None
    survival_calibration_path = None
    survival_dca_path = None
    if task == "survival":
        survival_calibration_path = _declared_png(
            summary,
            "calibrationPath",
            root,
            analysis_dir / "calibration_curve.png",
        )
        survival_dca_path = _declared_png(
            summary,
            "decisionCurvePath",
            root,
            analysis_dir / "decision_curve.png",
        )

    performance_sources: List[Path] = []
    for source in (
        prediction_source,
        bootstrap_source,
        split_source,
        training_source,
        coordinate_source,
        survival_calibration_path,
        survival_dca_path,
    ):
        _append_source(performance_sources, source)
    diagnostics_sources: List[Path] = []
    for source in (
        matrix_source,
        coordinate_source,
        prediction_source,
        penalty_source,
        selected_source,
        shap_source,
        comparison_source,
        shap_summary_path,
    ):
        _append_source(diagnostics_sources, source)
    embedding_sources: List[Path] = []
    _append_source(embedding_sources, coordinate_source)
    shap_sources: List[Path] = []
    _append_source(shap_sources, shap_source)
    _append_source(shap_sources, shap_summary_path)
    consistency_sources: List[Path] = []
    if not predictions.empty:
        _append_source(consistency_sources, prediction_source)
        _append_source(consistency_sources, bootstrap_source)

    performance_generated = False
    performance_reason = "no validated performance, split, training or embedding evidence was available"
    if performance_sources:
        try:
            performance_generated = plot_performance_dashboard(
                root,
                fused,
                summary,
                predictions,
                bootstrap,
                coordinates,
                palette,
                performance_path,
                split_frame=split_frame,
                training_history=training_history,
                survival_calibration_path=survival_calibration_path,
                survival_dca_path=survival_dca_path,
            )
        except Exception as exc:  # noqa: BLE001
            performance_reason = "performance dashboard rendering failed closed (%s)" % type(exc).__name__
            warnings.append(performance_reason)
            _remove_derived_file(performance_path, root)

    diagnostics_generated = False
    diagnostics_reason = "no validated deep-feature or model-explanation evidence was available"
    if diagnostics_sources:
        try:
            diagnostics_generated = plot_feature_diagnostics(
                root,
                fused,
                summary,
                predictions,
                coordinates,
                matrix,
                palette,
                diagnostics_path,
                penalty_table=penalty_table,
                selected_features=selected_features,
                aligned_shap=aligned_shap,
                model_comparison=model_comparison,
                shap_summary_path=shap_summary_path,
            )
        except Exception as exc:  # noqa: BLE001
            diagnostics_reason = "feature diagnostics rendering failed closed (%s)" % type(exc).__name__
            warnings.append(diagnostics_reason)
            _remove_derived_file(diagnostics_path, root)

    embedding_generated = False
    embedding_reason = "no validated deep-feature projection evidence was available"
    if embedding_sources:
        try:
            embedding_generated = plot_embedding_projection(
                coordinates,
                palette,
                embedding_projection_path,
            )
            if not embedding_generated:
                embedding_reason = "deep-feature projection was not estimable"
        except Exception as exc:  # noqa: BLE001
            embedding_reason = "embedding projection rendering failed closed (%s)" % type(exc).__name__
            warnings.append(embedding_reason)
            _remove_derived_file(embedding_projection_path, root)

    shap_generated = False
    shap_reason = "no ID-aligned current-run deep-feature SHAP evidence was available"
    if shap_sources and not aligned_shap.empty and shap_summary_path is not None:
        try:
            shap_generated = plot_deep_shap_explanation(
                aligned_shap,
                shap_summary_path,
                palette,
                shap_explanation_path,
                task,
            )
            if not shap_generated:
                shap_reason = "deep-feature SHAP explanation was not estimable"
        except Exception as exc:  # noqa: BLE001
            shap_reason = "deep-feature SHAP rendering failed closed (%s)" % type(exc).__name__
            warnings.append(shap_reason)
            _remove_derived_file(shap_explanation_path, root)

    consistency_generated = False
    consistency_reason = prediction_reason
    if consistency_sources:
        try:
            consistency_generated = plot_prediction_consistency(
                summary,
                predictions,
                bootstrap,
                palette,
                consistency_path,
            )
        except Exception as exc:  # noqa: BLE001
            consistency_reason = "prediction consistency rendering failed closed (%s)" % type(exc).__name__
            warnings.append(consistency_reason)
            _remove_derived_file(consistency_path, root)

    figures: Dict[str, Dict[str, object]] = {
        "deepPerformanceDashboardPath": _figure_status(
            "deepPerformanceDashboardPath",
            performance_path,
            FIGURE_SPECS["deepPerformanceDashboardPath"][1],
            root,
            performance_sources,
            reason=performance_reason,
            generated=performance_generated,
        ),
        "deepFeatureDiagnosticsPath": _figure_status(
            "deepFeatureDiagnosticsPath",
            diagnostics_path,
            FIGURE_SPECS["deepFeatureDiagnosticsPath"][1],
            root,
            diagnostics_sources,
            reason=diagnostics_reason,
            generated=diagnostics_generated,
        ),
        "deepEmbeddingProjectionPath": _figure_status(
            "deepEmbeddingProjectionPath",
            embedding_projection_path,
            FIGURE_SPECS["deepEmbeddingProjectionPath"][1],
            root,
            embedding_sources,
            reason=embedding_reason,
            generated=embedding_generated,
        ),
        "deepShapExplanationPath": _figure_status(
            "deepShapExplanationPath",
            shap_explanation_path,
            FIGURE_SPECS["deepShapExplanationPath"][1],
            root,
            shap_sources,
            reason=shap_reason,
            generated=shap_generated,
        ),
        "deepPredictionConsistencyPath": _figure_status(
            "deepPredictionConsistencyPath",
            consistency_path,
            FIGURE_SPECS["deepPredictionConsistencyPath"][1],
            root,
            consistency_sources,
            reason=consistency_reason,
            generated=consistency_generated,
        ),
    }
    figures.update(_normalize_explainability(root, explainability_summary, current_task=task))

    manifest = {
        "schema": "huangsir.radiomics.deep_result_manifest.v1",
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "task": task,
        "experimentId": "clinical_radiomics_dl",
        "modelId": str((explainability_summary or {}).get("modelId", "") or ""),
        "evidencePolicy": {
            "trainingMetricRole": "training_only",
            "branchPredictionRole": "held_out_or_oof_only",
            "survivalScoreRole": "fold_percentile_risk",
            "medicalImagePolicy": "preserve_source_pixels",
            "missingEvidencePolicy": "unavailable_with_reason",
        },
        "projection": {
            "secondaryMethod": secondary_method or "unavailable",
            "availableMethods": [
                name
                for name, columns in (
                    ("PCA", ("PCA1", "PCA2")),
                    ("UMAP", ("UMAP1", "UMAP2")),
                    ("t-SNE", ("TSNE1", "TSNE2")),
                )
                if not coordinates.empty
                and set(columns).issubset(coordinates.columns)
                and coordinates[list(columns)].notna().all(axis=1).any()
            ],
            "role": "exploratory_full_cohort",
            "randomState": 42,
        },
        "figures": figures,
        "warnings": warnings,
    }
    for key, value in figures.items():
        manifest[key] = str(value.get("path", "") or "")
    manifest_temp.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    manifest_temp.replace(manifest_path)
    manifest["manifestPath"] = str(manifest_path)
    return manifest


__all__ = [
    "FIGURE_SPECS",
    "build_deep_result_analysis",
    "plot_deep_shap_explanation",
    "plot_embedding_projection",
    "plot_feature_diagnostics",
    "plot_performance_dashboard",
    "plot_prediction_consistency",
]
