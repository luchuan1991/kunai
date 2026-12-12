from __future__ import annotations

import json
import math
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from medradiomics.pipeline.core.feature_registry import feature_family_key, feature_family_label
from medradiomics.pipeline.core.advanced_validation_evidence import (
    file_sha256,
    validate_advanced_curve_evidence,
)
from medradiomics.pipeline.core.queue_match import PipelineInputError
from medradiomics.pipeline.core.research_readiness import is_completed_advanced_validation
from medradiomics.pipeline.core.safe_paths import (
    UnsafePathError,
    inspect_path_no_reparse,
    iter_files_no_reparse,
    validate_tree_no_reparse,
)

from .presets import build_style_manifest
from .theme import (
    compact_label,
    configure_matplotlib,
    prepare_styled_output,
    save_publication_figure,
    style_axes,
    write_json,
)


def _read_json(path: Path) -> Dict[str, object]:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _read_csv(path: Path):
    if not path.exists():
        return None
    try:
        import pandas as pd

        return pd.read_csv(str(path))
    except Exception:
        return None


def _feature_family(name: object) -> str:
    return feature_family_label(feature_family_key(name), language="en")


def _feature_counts(output_dir: Path) -> Tuple[Dict[str, int], List[Path]]:
    summary_path = output_dir / "feature_extraction_summary.json"
    summary = _read_json(summary_path)
    counts = summary.get("featureTypeCounts", {})
    if isinstance(counts, dict) and counts:
        cleaned = {}
        for key, value in counts.items():
            try:
                cleaned[_feature_family(key)] = int(value)
            except (TypeError, ValueError):
                continue
        if cleaned:
            return cleaned, [summary_path]
    for candidate in [output_dir / "features.csv", output_dir / "fusion_table.csv", output_dir / "deep_features.csv"]:
        frame = _read_csv(candidate)
        if frame is None or frame.empty:
            continue
        derived = {}
        for column in frame.columns:
            if str(column).lower() == "id":
                continue
            family = _feature_family(column)
            derived[family] = derived.get(family, 0) + 1
        if derived:
            return derived, [candidate]
    return {}, []


def _figure_size(theme: Dict[str, object], height: float = 4.6, double: bool = True) -> Tuple[float, float]:
    profile = theme["profile"]
    width_mm = float(profile.get("doubleColumnMm" if double else "singleColumnMm", 183 if double else 89))
    width = min(8.2, max(3.5, width_mm / 25.4))
    return width, height


def _save(fig, output_dir, relative_path, theme, destinations, sources):
    record = save_publication_figure(fig, output_dir, relative_path, theme, destinations, sources)
    try:
        import matplotlib.pyplot as plt

        plt.close(fig)
    except Exception:
        pass
    return record


def _remove_invalid_figure_artifacts(output_dir, relative_path):
    """Remove every owned copy of a figure whose evidence contract failed."""

    relative = Path(str(relative_path)).with_suffix(".png")
    removed = []
    direct_targets = [
        output_dir / relative,
        output_dir / "figure_style_originals" / relative,
    ]
    for target in direct_targets:
        status = inspect_path_no_reparse(target, root_value=output_dir, allow_missing=True)
        if status is None:
            continue
        if not target.is_file():
            raise PipelineInputError("Invalid figure cleanup target is not a regular file: %s" % target)
        target.unlink()
        removed.append(str(target))

    styled_root = output_dir / "styled_figures"
    for target in list(iter_files_no_reparse(styled_root)):
        styled_relative = target.relative_to(styled_root)
        if len(styled_relative.parts) < len(relative.parts) + 1:
            continue
        tail = Path(*styled_relative.parts[-len(relative.parts) :])
        if (
            tail.parent == relative.parent
            and tail.stem == relative.stem
            and tail.suffix.lower() in {".png", ".svg", ".pdf"}
        ):
            target.unlink()
            removed.append(str(target))
    return removed


def _invalid_figure_error(output_dir, relative_path, stage, reason):
    return {
        "__renderError": True,
        "kind": "invalid_figure_evidence",
        "stage": str(stage),
        "error": str(reason),
        "removedArtifacts": _remove_invalid_figure_artifacts(output_dir, relative_path),
    }


def _render_feature_composition(output_dir, theme, destinations):
    counts, sources = _feature_counts(output_dir)
    if not counts:
        return None
    plt, _ = configure_matplotlib(output_dir, theme)
    labels = list(counts.keys())
    values = [int(counts[label]) for label in labels]
    order = sorted(range(len(labels)), key=lambda index: values[index], reverse=True)
    labels = [labels[index] for index in order]
    values = [values[index] for index in order]
    colors = list(theme["colors"])
    profile = theme["profile"]
    chart_type = str(profile.get("compositionChart", "donut_bar"))
    if chart_type == "bar":
        fig, ax = plt.subplots(figsize=_figure_size(theme, max(3.6, 0.36 * len(labels) + 1.4)))
        y = list(range(len(labels)))
        bars = ax.barh(y, values, color=[colors[index % len(colors)] for index in y], height=0.62)
        ax.set_yticks(y)
        ax.set_yticklabels(labels)
        ax.invert_yaxis()
        ax.set_xlabel("Feature count")
        ax.set_title("Radiomics feature composition")
        maximum = max(values)
        for bar, value in zip(bars, values):
            ax.text(value + maximum * 0.018, bar.get_y() + bar.get_height() / 2, str(value), va="center")
        ax.set_xlim(0, maximum * 1.16)
        style_axes(ax, theme, "x")
    else:
        fig, axes = plt.subplots(1, 2, figsize=_figure_size(theme, 4.4), gridspec_kw={"width_ratios": [0.92, 1.45]})
        ax_donut, ax_bar = axes
        chart_colors = [colors[index % len(colors)] for index in range(len(values))]
        ax_donut.pie(
            values,
            colors=chart_colors,
            startangle=90,
            counterclock=False,
            wedgeprops={"width": 0.30, "edgecolor": str(profile.get("background", "#FFFFFF")), "linewidth": 1.0},
        )
        ax_donut.text(0, 0.08, str(sum(values)), ha="center", va="center", fontsize=float(profile.get("titleSize", 11)) + 4, fontweight="bold")
        ax_donut.text(0, -0.18, "features", ha="center", va="center", color=str(profile.get("muted", "#6D7574")))
        ax_donut.set_title("Feature space", pad=10)
        y = list(range(len(labels)))
        bars = ax_bar.barh(y, values, color=chart_colors, height=0.58)
        ax_bar.set_yticks(y)
        ax_bar.set_yticklabels(labels)
        ax_bar.invert_yaxis()
        ax_bar.set_xlabel("Count")
        ax_bar.set_title("Dimensions by family", loc="left")
        maximum = max(values)
        for bar, value in zip(bars, values):
            ax_bar.text(value + maximum * 0.02, bar.get_y() + bar.get_height() / 2, str(value), va="center")
        ax_bar.set_xlim(0, maximum * 1.18)
        style_axes(ax_bar, theme, "x")
        for spine in ax_donut.spines.values():
            spine.set_visible(False)
    if chart_type != "bar":
        fig.suptitle("Radiomics feature composition", y=1.01, fontweight="semibold")
    fig.tight_layout()
    return _save(fig, output_dir, Path("analysis") / "feature_type_distribution.png", theme, destinations, sources)


def _render_selected_features(output_dir, theme, destinations):
    selected_path = output_dir / "analysis" / "selected_features.csv"
    data = _read_csv(selected_path)
    if data is None or data.empty or "feature" not in data.columns:
        return []
    import numpy as np

    colors = list(theme["colors"])
    data = data.copy()
    if "score" not in data.columns:
        data["score"] = np.arange(len(data), 0, -1)
    data["score"] = data["score"].apply(lambda value: float(value) if value == value else 0.0)
    top = data.nlargest(min(18, len(data)), "score").sort_values("score")
    labels = [compact_label(value, 34) for value in top["feature"]]
    plt, _ = configure_matplotlib(output_dir, theme)
    fig, ax = plt.subplots(figsize=_figure_size(theme, max(3.8, 0.31 * len(top) + 1.5)))
    y = np.arange(len(top))
    bars = ax.barh(y, top["score"], color=colors[0], height=0.62)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Selection score")
    ax.set_title("Selected feature ranking")
    style_axes(ax, theme, "x")
    maximum = max(float(top["score"].max()), 1e-9)
    for bar, value in zip(bars, top["score"]):
        ax.text(float(value) + maximum * 0.015, bar.get_y() + bar.get_height() / 2, "%.2g" % float(value), va="center")
    ax.set_xlim(0, maximum * 1.16)
    fig.tight_layout()
    records = [_save(fig, output_dir, Path("analysis") / "feature_selection_top_features.png", theme, destinations, [selected_path])]

    if "coefficient" in data.columns:
        coefficients = data.copy()
        coefficients["coefficient"] = coefficients["coefficient"].fillna(0.0).astype(float)
        coefficients = coefficients.iloc[coefficients["coefficient"].abs().sort_values(ascending=False).index].head(18)
        coefficients = coefficients.sort_values("coefficient")
        fig, ax = plt.subplots(figsize=_figure_size(theme, max(3.8, 0.31 * len(coefficients) + 1.5)))
        y = np.arange(len(coefficients))
        values = coefficients["coefficient"].values
        point_colors = [colors[0] if value >= 0 else colors[4] for value in values]
        ax.hlines(y, 0, values, color=point_colors, linewidth=float(theme["profile"].get("lineWidth", 1.9)), alpha=0.82)
        ax.scatter(values, y, color=point_colors, s=28, zorder=3)
        ax.axvline(0, color=str(theme["profile"].get("spineColor", "#9EA6A3")), linewidth=1.0)
        ax.set_yticks(y)
        ax.set_yticklabels([compact_label(value, 34) for value in coefficients["feature"]])
        ax.set_xlabel("Model coefficient")
        ax.set_title("LASSO coefficient profile")
        style_axes(ax, theme, "x")
        fig.tight_layout()
        records.append(_save(fig, output_dir, Path("analysis") / "lasso_feature_selection.png", theme, destinations, [selected_path]))
    return records


def _numeric_feature_frame(output_dir: Path):
    for candidate in [output_dir / "features.csv", output_dir / "deep_features.csv", output_dir / "fusion_table.csv"]:
        frame = _read_csv(candidate)
        if frame is None or frame.empty:
            continue
        try:
            numeric = frame.select_dtypes(include=["number"]).copy()
        except Exception:
            continue
        numeric = numeric.drop(columns=[column for column in numeric.columns if str(column).lower() == "id"], errors="ignore")
        numeric = numeric.loc[:, numeric.nunique(dropna=True) > 1]
        if not numeric.empty:
            filled = numeric.apply(lambda column: column.fillna(column.median()), axis=0).fillna(0.0)
            correlations = filled.corr().abs().fillna(1.0)
            if len(correlations.columns) <= 12:
                names = list(correlations.columns)
            else:
                off_diagonal = correlations.copy()
                for column in off_diagonal.columns:
                    off_diagonal.loc[column, column] = float("nan")
                median_redundancy = off_diagonal.median(axis=1, skipna=True).sort_values()
                names = [str(median_redundancy.index[0])]
                candidates = [str(column) for column in correlations.columns if str(column) not in names]
                while candidates and len(names) < 12:
                    next_name = min(
                        candidates,
                        key=lambda column: (
                            float(correlations.loc[column, names].max()),
                            float(correlations.loc[column, names].mean()),
                        ),
                    )
                    names.append(next_name)
                    candidates.remove(next_name)
            return numeric[names], candidate
    return None, None


def _render_feature_heatmaps(output_dir, theme, destinations):
    frame, source = _numeric_feature_frame(output_dir)
    if frame is None or frame.empty:
        return []
    import numpy as np

    values = frame.apply(lambda column: column.fillna(column.median()), axis=0).fillna(0.0)
    labels = [compact_label(value, 24) for value in values.columns]
    plt, _ = configure_matplotlib(output_dir, theme)
    records = []
    corr = values.corr().fillna(0.0)
    fig, ax = plt.subplots(figsize=_figure_size(theme, 6.0))
    image = ax.imshow(corr.values, vmin=-1, vmax=1, cmap=str(theme["profile"].get("heatmapCmap", "RdBu_r")), aspect="equal")
    ax.set_xticks(np.arange(len(labels)))
    ax.set_yticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, rotation=60, ha="right")
    ax.set_yticklabels(labels)
    ax.set_title("Feature correlation structure")
    fig.colorbar(image, ax=ax, fraction=0.045, pad=0.035, label="Correlation")
    fig.tight_layout()
    records.append(_save(fig, output_dir, Path("analysis") / "feature_correlation_heatmap.png", theme, destinations, [source]))

    array = values.head(80).to_numpy(dtype=float)
    mean = np.nanmean(array, axis=0)
    std = np.nanstd(array, axis=0)
    std[std < 1e-12] = 1.0
    array = np.clip((array - mean) / std, -3, 3)
    fig, ax = plt.subplots(figsize=_figure_size(theme, 5.2))
    image = ax.imshow(array, aspect="auto", cmap=str(theme["profile"].get("heatmapCmap", "RdBu_r")), vmin=-2.5, vmax=2.5)
    ax.set_xticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, rotation=60, ha="right")
    ax.set_ylabel("Patients")
    ax.set_title("Standardized patient-feature matrix")
    fig.colorbar(image, ax=ax, fraction=0.028, pad=0.025, label="Z score")
    fig.tight_layout()
    records.append(_save(fig, output_dir, Path("analysis") / "feature_matrix_heatmap.png", theme, destinations, [source]))
    return records


def _classification_arrays(frame):
    required_columns = {"target", "positive_class", "probability_positive"}
    if not required_columns.issubset(set(frame.columns)) or frame.empty:
        return None

    positive_values = frame["positive_class"]
    if positive_values.isna().any():
        return None
    positive_values = positive_values.astype(str).str.strip()
    if (positive_values == "").any() or len(set(positive_values.tolist())) != 1:
        return None
    positive_label = positive_values.iloc[0]
    target_text = frame["target"].astype(str).str.strip()
    target_labels = set(target_text.tolist())
    if len(target_labels) != 2 or positive_label not in target_labels:
        return None
    y = (target_text == positive_label).astype(int).to_numpy()
    try:
        probabilities = frame["probability_positive"].astype(float).to_numpy()
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(float(value)) and 0.0 <= float(value) <= 1.0 for value in probabilities):
        return None
    return y, probabilities, positive_label, "probability_positive"


def _classification_evaluation_label(frame, summary):
    """Return one explicit cohort label without guessing across mixed rows."""

    if frame is not None and "split" in frame.columns:
        values = {
            str(value or "").strip().casefold()
            for value in frame["split"].tolist()
            if str(value or "").strip()
        }
        if len(values) == 1:
            value = next(iter(values))
            if value in {"test", "held_out", "holdout"}:
                return "held-out"
            if value in {"oof", "out_of_fold"}:
                return "out-of-fold"
            return value.replace("_", "-")
    mode = str(summary.get("validationMode", "") or "").strip()
    if mode == "stratified_holdout":
        return "held-out"
    if mode.startswith("out_of_fold") or "cv" in mode:
        return "out-of-fold"
    return "evaluation cohort"


def _classification_roc_arrays(frame, positive_label):
    required_columns = {
        "class",
        "falsePositiveRate",
        "truePositiveRate",
        "threshold",
        "auc",
    }
    if frame is None or frame.empty or not required_columns.issubset(set(frame.columns)):
        return None

    class_values = frame["class"]
    if class_values.isna().any():
        return None
    class_values = class_values.astype(str).str.strip()
    if (
        (class_values == "").any()
        or len(set(class_values.tolist())) != 1
        or class_values.iloc[0] != str(positive_label).strip()
    ):
        return None
    try:
        false_positive = frame["falsePositiveRate"].astype(float).to_numpy()
        true_positive = frame["truePositiveRate"].astype(float).to_numpy()
        auc_values = frame["auc"].astype(float).to_numpy()
    except (TypeError, ValueError):
        return None
    for values in (false_positive, true_positive, auc_values):
        if not all(math.isfinite(float(value)) for value in values):
            return None
    if not all(0.0 <= float(value) <= 1.0 for value in false_positive):
        return None
    if not all(0.0 <= float(value) <= 1.0 for value in true_positive):
        return None
    if not all(0.0 <= float(value) <= 1.0 for value in auc_values):
        return None
    tolerance = 1e-12
    if max(auc_values) - min(auc_values) > tolerance:
        return None
    if any(float(current) + tolerance < float(previous) for previous, current in zip(false_positive, false_positive[1:])):
        return None
    if any(float(current) + tolerance < float(previous) for previous, current in zip(true_positive, true_positive[1:])):
        return None
    if (
        abs(float(false_positive[0])) > tolerance
        or abs(float(true_positive[0])) > tolerance
        or abs(float(false_positive[-1]) - 1.0) > tolerance
        or abs(float(true_positive[-1]) - 1.0) > tolerance
    ):
        return None

    thresholds = []
    for index, value in enumerate(frame["threshold"].tolist()):
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return None
        if math.isnan(numeric):
            if index != 0:
                return None
            thresholds.append(None)
        elif not math.isfinite(numeric):
            return None
        else:
            if index > 0 and not 0.0 <= numeric <= 1.0:
                return None
            thresholds.append(numeric)
    finite_thresholds = [value for value in thresholds if value is not None]
    if any(
        float(current) > float(previous) + tolerance
        for previous, current in zip(finite_thresholds, finite_thresholds[1:])
    ):
        return None
    return false_positive, true_positive, float(auc_values[0])


def _classification_calibration_arrays(frame, positive_label):
    required_columns = {
        "meanPredictedProbability",
        "observedFrequency",
        "positiveClass",
    }
    if frame is None or frame.empty or not required_columns.issubset(set(frame.columns)):
        return None

    positive_values = frame["positiveClass"]
    if positive_values.isna().any():
        return None
    positive_values = positive_values.astype(str).str.strip()
    if (
        (positive_values == "").any()
        or len(set(positive_values.tolist())) != 1
        or positive_values.iloc[0] != str(positive_label).strip()
    ):
        return None
    try:
        predicted = frame["meanPredictedProbability"].astype(float).to_numpy()
        observed = frame["observedFrequency"].astype(float).to_numpy()
    except (TypeError, ValueError):
        return None
    for values in (predicted, observed):
        if not all(
            math.isfinite(float(value)) and 0.0 <= float(value) <= 1.0
            for value in values
        ):
            return None
    if any(float(current) < float(previous) for previous, current in zip(predicted, predicted[1:])):
        return None
    return predicted, observed


def _classification_decision_curve_arrays(frame, positive_label):
    required_columns = {
        "threshold",
        "modelNetBenefit",
        "treatAllNetBenefit",
        "treatNoneNetBenefit",
        "positiveClass",
    }
    if frame is None or len(frame) < 2 or not required_columns.issubset(set(frame.columns)):
        return None

    positive_values = frame["positiveClass"]
    if positive_values.isna().any():
        return None
    positive_values = positive_values.astype(str).str.strip()
    if (
        (positive_values == "").any()
        or len(set(positive_values.tolist())) != 1
        or positive_values.iloc[0] != str(positive_label).strip()
    ):
        return None
    try:
        thresholds = frame["threshold"].astype(float).to_numpy()
        model_values = frame["modelNetBenefit"].astype(float).to_numpy()
        all_values = frame["treatAllNetBenefit"].astype(float).to_numpy()
        none_values = frame["treatNoneNetBenefit"].astype(float).to_numpy()
    except (TypeError, ValueError):
        return None
    for values in (thresholds, model_values, all_values, none_values):
        if not all(math.isfinite(float(value)) for value in values):
            return None
    if not all(0.0 < float(value) < 1.0 for value in thresholds):
        return None
    if any(float(current) <= float(previous) for previous, current in zip(thresholds, thresholds[1:])):
        return None
    if any(abs(float(value)) > 1e-12 for value in none_values):
        return None
    return thresholds, model_values, all_values, none_values


def _decision_curve_display_geometry(model_values, all_values):
    """Keep the DCA body readable while explicitly disclosing a clipped tail."""
    finite_model = [float(value) for value in model_values if math.isfinite(float(value))]
    finite_all = [float(value) for value in all_values if math.isfinite(float(value))]
    if not finite_model or not finite_all:
        raise PipelineInputError("Decision curve has no finite net-benefit values to plot.")

    raw_values = finite_model + finite_all + [0.0]
    raw_min = min(raw_values)
    raw_max = max(raw_values)
    model_min = min(finite_model + [0.0])
    body_span = max(0.15, raw_max - model_min)
    readable_extra_depth = max(0.25, min(0.75, body_span * 2.0))
    readable_floor = model_min - readable_extra_depth
    clip_floor = readable_floor if raw_min < readable_floor else None

    if clip_floor is None:
        display_all = [float(value) for value in all_values]
        displayed_min = raw_min
    else:
        display_all = [
            max(float(value), clip_floor) if math.isfinite(float(value)) else float("nan")
            for value in all_values
        ]
        displayed_min = min(
            finite_model
            + [value for value in display_all if math.isfinite(value)]
            + [0.0]
        )

    displayed_max = max(raw_max, 0.15)
    displayed_span = max(0.15, displayed_max - displayed_min)
    padding = max(0.02, min(0.08, displayed_span * 0.08))
    return {
        "modelValues": [float(value) for value in model_values],
        "treatAllValues": display_all,
        "yLimits": (displayed_min - padding, displayed_max + padding),
        "clipFloor": clip_floor,
    }


def _render_classification(output_dir, theme, destinations):
    manifest = _read_json(output_dir / "queue_manifest.json")
    summary = _read_json(output_dir / "analysis" / "analysis_summary.json")
    if (
        str(manifest.get("taskId", "") or "").strip() != "classification"
        or str(summary.get("task", "") or "").strip() != "classification"
    ):
        return []
    prediction_path = output_dir / "analysis" / "classification_predictions.csv"
    figure_specs = [
        ("classification ROC", "rocPath", "roc_curve.csv", "roc_curve.png"),
        ("classification calibration", "calibrationPath", "calibration_curve.csv", "calibration_curve.png"),
        ("classification decision curve", "decisionCurvePath", "decision_curve.csv", "decision_curve.png"),
    ]

    def evidence_expected(summary_key, csv_name, png_name):
        return bool(
            (output_dir / "analysis" / csv_name).exists()
            or (output_dir / "analysis" / png_name).exists()
            or str(summary.get(summary_key, "") or "").strip()
        )

    frame = _read_csv(prediction_path)
    arrays = _classification_arrays(frame) if frame is not None else None
    if arrays is None:
        invalid = []
        for stage, summary_key, csv_name, png_name in figure_specs:
            if evidence_expected(summary_key, csv_name, png_name):
                invalid.append(
                    _invalid_figure_error(
                        output_dir,
                        Path("analysis") / png_name,
                        stage,
                        "Explicit positive-class prediction evidence is missing or invalid; stale figure isolated.",
                    )
                )
        return invalid
    _, _, positive_label, _ = arrays
    evaluation_label = _classification_evaluation_label(frame, summary)
    colors = list(theme["colors"])
    plt, _ = configure_matplotlib(output_dir, theme)
    records = []
    roc_path = output_dir / "analysis" / "roc_curve.csv"
    roc = _classification_roc_arrays(_read_csv(roc_path), positive_label)
    if roc is None and evidence_expected("rocPath", "roc_curve.csv", "roc_curve.png"):
        records.append(
            _invalid_figure_error(
                output_dir,
                Path("analysis") / "roc_curve.png",
                "classification ROC",
                "Authoritative roc_curve.csv is missing, corrupt, or conflicts with the declared positive class; stale figure isolated.",
            )
        )
    elif roc is not None:
        false_positive, true_positive, auc = roc
        fig, ax = plt.subplots(figsize=_figure_size(theme, 4.8, False))
        ax.plot(false_positive, true_positive, color=colors[0], label="AUC = %.3f" % auc)
        ax.plot([0, 1], [0, 1], color=str(theme["profile"].get("spineColor", "#9EA6A3")), linestyle="--", linewidth=1.0, label="Chance")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.02)
        ax.set_xlabel("1 - Specificity")
        ax.set_ylabel("Sensitivity")
        ax.set_title(
            "ROC for P(%s) · %s" % (positive_label, evaluation_label)
        )
        style_axes(ax, theme, "both")
        ax.legend(loc="lower right", frameon=False)
        fig.tight_layout()
        records.append(
            _save(
                fig,
                output_dir,
                Path("analysis") / "roc_curve.png",
                theme,
                destinations,
                [prediction_path, roc_path],
            )
        )

    calibration_path = output_dir / "analysis" / "calibration_curve.csv"
    calibration = _classification_calibration_arrays(
        _read_csv(calibration_path),
        positive_label,
    )
    if calibration is None and evidence_expected("calibrationPath", "calibration_curve.csv", "calibration_curve.png"):
        records.append(
            _invalid_figure_error(
                output_dir,
                Path("analysis") / "calibration_curve.png",
                "classification calibration",
                "Authoritative calibration_curve.csv is missing, corrupt, or conflicts with the declared positive class; stale figure isolated.",
            )
        )
    elif calibration is not None:
        predicted, observed = calibration
        fig, ax = plt.subplots(figsize=_figure_size(theme, 4.6, False))
        ax.plot([0, 1], [0, 1], color=str(theme["profile"].get("spineColor", "#9EA6A3")), linestyle="--", linewidth=1.0, label="Ideal")
        ax.plot(predicted, observed, marker="o", color=colors[2], label="Saved model")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.02)
        ax.set_xlabel("Predicted P(%s)" % positive_label)
        ax.set_ylabel("Observed proportion")
        ax.set_title(
            "Calibration of P(%s) · %s" % (positive_label, evaluation_label)
        )
        style_axes(ax, theme, "both")
        ax.legend(frameon=False)
        fig.tight_layout()
        records.append(
            _save(
                fig,
                output_dir,
                Path("analysis") / "calibration_curve.png",
                theme,
                destinations,
                [prediction_path, calibration_path],
            )
        )

    decision_path = output_dir / "analysis" / "decision_curve.csv"
    decision = _classification_decision_curve_arrays(
        _read_csv(decision_path),
        positive_label,
    )
    if decision is None and evidence_expected("decisionCurvePath", "decision_curve.csv", "decision_curve.png"):
        records.append(
            _invalid_figure_error(
                output_dir,
                Path("analysis") / "decision_curve.png",
                "classification decision curve",
                "Authoritative decision_curve.csv is missing, corrupt, or conflicts with the declared positive class; stale figure isolated.",
            )
        )
    elif decision is not None:
        thresholds, model_values, all_values, none_values = decision
        display = _decision_curve_display_geometry(model_values, all_values)
        clip_floor = display["clipFloor"]
        treat_all_label = "Treat all"
        if clip_floor is not None:
            treat_all_label = "Treat all (display clipped below %.2f)" % float(clip_floor)
        fig, ax = plt.subplots(figsize=_figure_size(theme, 4.6, False))
        ax.plot(thresholds, display["modelValues"], color=colors[0], label="Model")
        ax.plot(thresholds, display["treatAllValues"], color=colors[4], label=treat_all_label)
        ax.plot(
            thresholds,
            none_values,
            color=str(theme["profile"].get("ink", "#202728")),
            linestyle="--",
            linewidth=1.0,
            label="Treat none",
        )
        ax.set_xlabel("Threshold probability")
        ax.set_ylabel("Net benefit")
        ax.set_title(
            "Decision curve for P(%s) · %s" % (positive_label, evaluation_label)
        )
        ax.set_xlim(float(thresholds[0]), float(thresholds[-1]))
        ax.set_ylim(*display["yLimits"])
        style_axes(ax, theme, "both")
        ax.legend(frameon=False)
        if clip_floor is not None:
            fig.text(
                0.5,
                0.012,
                "Treat-all values below %.2f are pinned to the display floor; exact values remain in CSV."
                % float(clip_floor),
                ha="center",
                va="bottom",
                fontsize=7.0,
                color="#555555",
            )
            fig.tight_layout(rect=(0.0, 0.055, 1.0, 1.0))
        else:
            fig.tight_layout()
        records.append(
            _save(
                fig,
                output_dir,
                Path("analysis") / "decision_curve.png",
                theme,
                destinations,
                [prediction_path, decision_path],
            )
        )
    return records


def _survival_km_contract(output_dir):
    summary_path = output_dir / "analysis" / "analysis_summary.json"
    manifest_path = output_dir / "queue_manifest.json"
    evaluation_path = output_dir / "analysis" / "survival_evaluation_predictions.csv"
    curve_path = output_dir / "analysis" / "km_risk_stratification.csv"
    summary = _read_json(summary_path)
    manifest = _read_json(manifest_path)
    if str(summary.get("task", "")).strip() != "survival":
        return None
    if str(manifest.get("taskId", "")).strip() != "survival":
        return None

    cohort = str(summary.get("kmEvaluationCohort", "") or "").strip()
    try:
        expected_samples = int(summary.get("kmEvaluationSamples"))
        validation_samples = int(summary.get("validationSamples"))
    except (TypeError, ValueError):
        return None
    if expected_samples <= 0 or validation_samples != expected_samples:
        return None
    expected_split = {
        "test": "test",
        "development_apparent": "development",
    }.get(cohort)
    if expected_split is None:
        return None

    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, dict) else {}
    endpoint = schema.get("selectedSurvivalEndpoint", {})
    endpoint = endpoint if isinstance(endpoint, dict) else {}
    endpoint_id = str(endpoint.get("id", "") or "").strip()
    time_column = str(summary.get("timeColumn", "") or "").strip()
    event_column = str(summary.get("eventColumn", "") or "").strip()
    declared_time_units = [
        str(value or "").strip().casefold()
        for value in (
            endpoint.get("timeUnit", ""),
            schema.get("survivalTimeUnit", ""),
            summary.get("timeUnit", ""),
            summary.get("survivalTimeUnit", ""),
        )
        if str(value or "").strip()
    ]
    if any(
        value not in {"days", "weeks", "months", "years"}
        for value in declared_time_units
    ) or len(set(declared_time_units)) > 1:
        return None
    time_unit = declared_time_units[0] if declared_time_units else ""
    if (
        not endpoint_id
        or not time_column
        or not event_column
        or str(endpoint.get("timeColumn", "") or "").strip() != time_column
        or str(endpoint.get("eventColumn", "") or "").strip() != event_column
    ):
        return None

    evaluation = _read_csv(evaluation_path)
    evaluation_columns = {"ID", "split", "time", "event", "risk_score", "risk_group"}
    if (
        evaluation is None
        or len(evaluation) != expected_samples
        or not evaluation_columns.issubset(set(evaluation.columns))
        or evaluation[list(evaluation_columns)].isna().any().any()
    ):
        return None
    evaluation = evaluation.copy()
    identifiers = evaluation["ID"].astype(str).str.strip()
    if (identifiers == "").any() or identifiers.duplicated().any():
        return None
    splits = set(evaluation["split"].astype(str).str.strip().tolist())
    if splits != {expected_split}:
        return None
    groups = evaluation["risk_group"].astype(str).str.strip()
    if not set(groups.tolist()).issubset({"Low", "High"}) or not set(groups.tolist()):
        return None
    try:
        evaluation["time"] = evaluation["time"].astype(float)
        raw_events = evaluation["event"].astype(float)
        evaluation["risk_score"] = evaluation["risk_score"].astype(float)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(float(value)) and float(value) > 0.0 for value in evaluation["time"]):
        return None
    if not all(math.isfinite(float(value)) and float(value) in (0.0, 1.0) for value in raw_events):
        return None
    if not all(math.isfinite(float(value)) for value in evaluation["risk_score"]):
        return None
    evaluation["event"] = raw_events.astype(int)
    evaluation["risk_group"] = groups

    curves = _read_csv(curve_path)
    curve_columns = {
        "time",
        "survivalProbability",
        "ciLower",
        "ciUpper",
        "riskGroup",
        "evaluationCohort",
    }
    if (
        curves is None
        or curves.empty
        or not curve_columns.issubset(set(curves.columns))
        or curves[list(curve_columns)].isna().any().any()
    ):
        return None
    curves = curves.copy()
    curve_cohorts = set(curves["evaluationCohort"].astype(str).str.strip().tolist())
    curve_groups = set(curves["riskGroup"].astype(str).str.strip().tolist())
    if curve_cohorts != {cohort} or curve_groups != set(groups.tolist()):
        return None
    try:
        for column in ("time", "survivalProbability", "ciLower", "ciUpper"):
            curves[column] = curves[column].astype(float)
    except (TypeError, ValueError):
        return None
    for column in ("time", "survivalProbability", "ciLower", "ciUpper"):
        if not all(math.isfinite(float(value)) for value in curves[column]):
            return None
    if not all(float(value) >= 0.0 for value in curves["time"]):
        return None
    for column in ("survivalProbability", "ciLower", "ciUpper"):
        if not all(0.0 <= float(value) <= 1.0 for value in curves[column]):
            return None
    if not all(
        float(lower) <= float(survival) <= float(upper)
        for lower, survival, upper in zip(
            curves["ciLower"],
            curves["survivalProbability"],
            curves["ciUpper"],
        )
    ):
        return None
    for group in curve_groups:
        subset = curves[curves["riskGroup"].astype(str).str.strip() == group]
        times = subset["time"].tolist()
        survival = subset["survivalProbability"].tolist()
        if not times or abs(float(times[0])) > 1e-12:
            return None
        if any(float(current) <= float(previous) for previous, current in zip(times, times[1:])):
            return None
        if any(float(current) > float(previous) + 1e-12 for previous, current in zip(survival, survival[1:])):
            return None

    logrank = summary.get("logrankP")
    if logrank is not None:
        if not isinstance(logrank, (int, float)) or not math.isfinite(float(logrank)) or not 0.0 <= float(logrank) <= 1.0:
            return None
        logrank = float(logrank)
    return {
        "summary": summary,
        "evaluation": evaluation,
        "curves": curves,
        "cohort": cohort,
        "endpointId": endpoint_id,
        "timeColumn": time_column,
        "eventColumn": event_column,
        "timeUnit": time_unit,
        "samples": expected_samples,
        "logrankP": logrank,
        "sources": [evaluation_path, curve_path, summary_path, manifest_path],
    }


def _render_survival(output_dir, theme, destinations):
    manifest = _read_json(output_dir / "queue_manifest.json")
    summary = _read_json(output_dir / "analysis" / "analysis_summary.json")
    if (
        str(manifest.get("taskId", "") or "").strip() != "survival"
        or str(summary.get("task", "") or "").strip() != "survival"
    ):
        return []
    risk_path = output_dir / "analysis" / "risk_scores.csv"
    frame = _read_csv(risk_path)
    import numpy as np

    colors = list(theme["colors"])
    plt, _ = configure_matplotlib(output_dir, theme)
    records = []
    group_colors = {"Low": colors[0], "High": colors[4]}
    km_contract = _survival_km_contract(output_dir)
    km_curve_path = output_dir / "analysis" / "km_risk_stratification.csv"
    km_evaluation_path = output_dir / "analysis" / "survival_evaluation_predictions.csv"
    km_png_path = output_dir / "analysis" / "km_risk_stratification.png"
    km_summary = _read_json(output_dir / "analysis" / "analysis_summary.json")
    km_expected = bool(
        km_curve_path.exists()
        or km_evaluation_path.exists()
        or km_png_path.exists()
        or str(km_summary.get("kmPath", "") or "").strip()
    )
    if km_contract is None and km_expected:
        records.append(
            _invalid_figure_error(
                output_dir,
                Path("analysis") / "km_risk_stratification.png",
                "survival Kaplan-Meier",
                "Authoritative KM curve/evaluation evidence is missing, corrupt, or conflicts with the endpoint/cohort contract; stale figure isolated.",
            )
        )
    elif km_contract is not None:
        evaluation = km_contract["evaluation"]
        curves = km_contract["curves"]
        show_risk = bool(theme["profile"].get("riskTable", False))
        if show_risk:
            fig = plt.figure(figsize=_figure_size(theme, 5.6, False))
            grid = fig.add_gridspec(2, 1, height_ratios=[4.2, 1.0], hspace=0.08)
            ax = fig.add_subplot(grid[0])
            risk_ax = fig.add_subplot(grid[1], sharex=ax)
        else:
            fig, ax = plt.subplots(figsize=_figure_size(theme, 4.8, False))
            risk_ax = None
        max_time = max(float(evaluation["time"].max()), float(curves["time"].max()))
        for group in ["Low", "High"]:
            subset = evaluation[evaluation["risk_group"] == group]
            group_curve = curves[curves["riskGroup"].astype(str).str.strip() == group]
            if subset.empty or group_curve.empty:
                continue
            curve_times = group_curve["time"].astype(float).to_numpy()
            survival = group_curve["survivalProbability"].astype(float).to_numpy()
            lower = group_curve["ciLower"].astype(float).to_numpy()
            upper = group_curve["ciUpper"].astype(float).to_numpy()
            ax.step(
                curve_times,
                survival,
                where="post",
                color=group_colors[group],
                label="%s risk (n=%d)" % (group, len(subset)),
            )
            ax.fill_between(
                curve_times,
                lower,
                upper,
                step="post",
                color=group_colors[group],
                alpha=0.16,
                linewidth=0.0,
            )
            censored = subset[subset["event"] == 0]
            for censor_time in censored["time"].head(40):
                indices = [
                    index
                    for index, curve_time in enumerate(curve_times)
                    if float(curve_time) <= float(censor_time)
                ]
                if not indices:
                    continue
                ax.plot(
                    float(censor_time),
                    float(survival[indices[-1]]),
                    marker="|",
                    color=group_colors[group],
                    markersize=6,
                )
        logrank = km_contract["logrankP"]
        if logrank is not None:
            ax.text(0.98, 0.96, "Log-rank P = %.3g" % float(logrank), transform=ax.transAxes, ha="right", va="top")
        ax.set_xlim(0, max_time * 1.02 if max_time > 0 else 1)
        ax.set_ylim(0, 1.03)
        ax.set_ylabel("Survival probability")
        ax.set_title(
            "Kaplan-Meier risk stratification (%s)\nTime unit: %s"
            % (
                km_contract["endpointId"],
                km_contract["timeUnit"] or "unit not declared",
            )
        )
        style_axes(ax, theme, "both")
        ax.legend(loc="lower left", frameon=False)
        if risk_ax is None:
            ax.set_xlabel(
                "Follow-up time (%s)"
                % (km_contract["timeUnit"] or "unit not declared")
            )
        else:
            ticks = np.linspace(0, max_time, 5)
            risk_ax.axis("off")
            risk_ax.set_xlim(ax.get_xlim())
            risk_ax.text(-0.02, 0.83, "No. at risk", transform=risk_ax.transAxes, ha="right", fontweight="semibold")
            for row, group in enumerate(["Low", "High"]):
                subset = evaluation[evaluation["risk_group"] == group]
                if subset.empty:
                    continue
                risk_ax.text(-0.02, 0.54 - row * 0.36, group, transform=risk_ax.transAxes, ha="right", color=group_colors[group])
                for tick in ticks:
                    count = int((subset["time"] >= tick).sum())
                    risk_ax.text(tick, 0.54 - row * 0.36, str(count), ha="center", va="center")
            for tick in ticks:
                risk_ax.text(tick, -0.05, "%.1f" % tick, ha="center", va="top", color=str(theme["profile"].get("muted", "#6D7574")))
            risk_ax.text(
                0.5,
                -0.42,
                "Follow-up time (%s)"
                % (km_contract["timeUnit"] or "unit not declared"),
                transform=risk_ax.transAxes,
                ha="center",
            )
        if show_risk:
            fig.subplots_adjust(left=0.22, right=0.98, top=0.92, bottom=0.12, hspace=0.04)
        else:
            fig.tight_layout()
        km_record = _save(
                fig,
                output_dir,
                Path("analysis") / "km_risk_stratification.png",
                theme,
                destinations,
                km_contract["sources"],
            )
        km_record["evidenceContract"] = {
            "endpointId": km_contract["endpointId"],
            "timeColumn": km_contract["timeColumn"],
            "eventColumn": km_contract["eventColumn"],
            "timeUnit": km_contract["timeUnit"],
            "evaluationCohort": km_contract["cohort"],
            "evaluationSamples": km_contract["samples"],
            "logrankP": km_contract["logrankP"],
        }
        records.append(km_record)

    frame_valid = bool(
        frame is not None
        and not frame.empty
        and {"time", "event", "risk_score", "risk_group"}.issubset(set(frame.columns))
    )
    if not frame_valid:
        return records

    sorted_frame = frame.sort_values("risk_score").reset_index(drop=True)
    fig, axes = plt.subplots(2, 1, figsize=_figure_size(theme, 5.1), gridspec_kw={"height_ratios": [1.55, 1.0]}, sharex=False)
    x = np.arange(len(sorted_frame))
    point_colors = [group_colors.get(str(value), colors[1]) for value in sorted_frame["risk_group"]]
    axes[0].scatter(x, sorted_frame["risk_score"], c=point_colors, s=24, edgecolor="white", linewidth=0.4)
    axes[0].axhline(float(sorted_frame["risk_score"].median()), color=str(theme["profile"].get("spineColor", "#9EA6A3")), linestyle="--", linewidth=1.0)
    axes[0].set_ylabel("Risk score")
    axes[0].set_title("Patient risk distribution")
    style_axes(axes[0], theme, "y")
    axes[1].hist(sorted_frame.loc[sorted_frame["risk_group"] == "Low", "risk_score"], bins=min(12, max(4, len(frame) // 3)), alpha=0.78, color=colors[0], label="Low")
    axes[1].hist(sorted_frame.loc[sorted_frame["risk_group"] == "High", "risk_score"], bins=min(12, max(4, len(frame) // 3)), alpha=0.72, color=colors[4], label="High")
    axes[1].set_xlabel("Risk score")
    axes[1].set_ylabel("Patients")
    style_axes(axes[1], theme, "y")
    axes[1].legend(frameon=False)
    fig.tight_layout()
    records.append(_save(fig, output_dir, Path("analysis") / "risk_distribution.png", theme, destinations, [risk_path]))

    coefficient_path = output_dir / "analysis" / "cox_coefficients.csv"
    coefficients = _read_csv(coefficient_path)
    if coefficients is not None and not coefficients.empty:
        name_column = "feature" if "feature" in coefficients.columns else ("covariate" if "covariate" in coefficients.columns else coefficients.columns[0])
        if "hazardRatio" in coefficients.columns:
            hazard = coefficients["hazardRatio"].astype(float).to_numpy()
        elif "coef" in coefficients.columns:
            hazard = np.exp(coefficients["coef"].astype(float).clip(-12, 12).to_numpy())
        else:
            hazard = None
        if hazard is not None:
            data = coefficients.copy().head(18)
            data["__hazard"] = hazard[: len(data)]
            data = data.sort_values("__hazard")
            y = np.arange(len(data))
            has_ci = {"ciLower", "ciUpper"}.issubset(set(data.columns))
            fig, ax = plt.subplots(figsize=_figure_size(theme, max(2.8, 0.34 * len(data) + 1.7)))
            if has_ci:
                lower = np.maximum(0, data["__hazard"].to_numpy() - data["ciLower"].astype(float).to_numpy())
                upper = np.maximum(0, data["ciUpper"].astype(float).to_numpy() - data["__hazard"].to_numpy())
                ax.errorbar(data["__hazard"], y, xerr=[lower, upper], fmt="o", color=colors[0], ecolor=colors[1], capsize=3)
                xlabel = "Hazard ratio (95% CI)"
            else:
                for row, value in zip(y, data["__hazard"]):
                    ax.hlines(row, min(1.0, float(value)), max(1.0, float(value)), color=colors[1], linewidth=2.0, alpha=0.8)
                ax.scatter(data["__hazard"], y, color=colors[0], s=30)
                xlabel = "Hazard ratio (CI unavailable)"
            ax.axvline(1.0, color=str(theme["profile"].get("spineColor", "#9EA6A3")), linestyle="--", linewidth=1.0)
            ax.set_xscale("log")
            ax.set_yticks(y)
            ax.set_yticklabels([compact_label(value, 45) for value in data[name_column]])
            ax.set_xlabel(xlabel)
            ax.set_title("Cox model effect estimates" if has_ci else "Exploratory Cox effect estimates")
            if not has_ci:
                low = max(0.05, min(1.0, float(data["__hazard"].min())) * 0.82)
                high = max(1.0, float(data["__hazard"].max())) * 1.18
                ax.set_xlim(low, high)
                for row, value in zip(y, data["__hazard"]):
                    ax.annotate("HR %.2f" % float(value), (float(value), row), xytext=(6, 0), textcoords="offset points", va="center")
            if len(data) == 1:
                ax.set_ylim(-0.65, 0.65)
            try:
                from matplotlib.ticker import ScalarFormatter

                ax.xaxis.set_major_formatter(ScalarFormatter())
            except Exception:
                pass
            style_axes(ax, theme, "x")
            fig.tight_layout()
            records.append(_save(fig, output_dir, Path("analysis") / "cox_coefficients.png", theme, destinations, [coefficient_path]))
    return records


def _render_advanced_validation(output_dir, theme, destinations):
    advanced_dir = output_dir / "advanced_validation"
    summary_path = advanced_dir / "advanced_validation_summary.json"
    summary = _read_json(summary_path)
    if not is_completed_advanced_validation(summary):
        invalid = []
        for curve_kind, filename in (
            ("calibration", "calibration_curve.png"),
            ("decisionCurve", "decision_curve.png"),
        ):
            path = advanced_dir / filename
            detail = summary.get(curve_kind, {})
            if path.exists() or (
                isinstance(detail, dict)
                and str(detail.get("artifactPath", "") or "").strip()
            ):
                invalid.append(
                    _invalid_figure_error(
                        output_dir,
                        Path("advanced_validation") / filename,
                        "advanced %s" % curve_kind,
                        "Advanced-validation summary is not strictly completed; stale figure isolated.",
                    )
                )
        return invalid
    fold_path = advanced_dir / "fold_metrics.csv"
    folds = _read_csv(fold_path)
    if folds is None or folds.empty:
        return []
    import numpy as np

    colors = list(theme["colors"])
    plt, _ = configure_matplotlib(output_dir, theme)
    records = []
    metric = next((name for name in ["auc", "cIndex", "balancedAccuracy", "accuracy"] if name in folds.columns), None)
    if metric:
        values = folds[metric].astype(float).to_numpy()
        labels = ["Fold %s" % value for value in folds.get("fold", range(1, len(folds) + 1))]
        fig, ax = plt.subplots(figsize=_figure_size(theme, 4.4))
        x = np.arange(len(values))
        bars = ax.bar(x, values, color=[colors[index % len(colors)] for index in x], width=0.62)
        mean = float(np.nanmean(values))
        ax.axhline(mean, color=colors[4], linestyle="--", linewidth=1.2, label="Mean %.3f" % mean)
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylabel(metric)
        ax.set_title(
            "Held-out validation performance"
            if str(summary.get("validationMode", "") or "").strip()
            == "stratified_holdout"
            else "Cross-validation performance"
        )
        ax.set_ylim(0, max(1.0, float(np.nanmax(values)) * 1.12))
        style_axes(ax, theme, "y")
        ax.legend(frameon=False)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, float(value) + 0.02, "%.2f" % float(value), ha="center")
        fig.tight_layout()
        records.append(_save(fig, output_dir, Path("advanced_validation") / "fold_performance.png", theme, destinations, [fold_path, summary_path]))

    stability_path = advanced_dir / "selection_stability.csv"
    stability = _read_csv(stability_path)
    if stability is not None and not stability.empty and {"feature", "frequency"}.issubset(set(stability.columns)):
        top = stability.nlargest(min(16, len(stability)), "frequency").sort_values("frequency")
        fig, ax = plt.subplots(figsize=_figure_size(theme, max(3.8, 0.30 * len(top) + 1.5)))
        y = np.arange(len(top))
        ax.barh(y, top["frequency"], color=colors[1], height=0.62)
        ax.set_yticks(y)
        ax.set_yticklabels([compact_label(value, 44) for value in top["feature"]])
        ax.set_xlabel("Selection frequency")
        ax.set_title("Feature selection stability")
        ax.set_xlim(0, max(1.0, float(top["frequency"].max()) * 1.08))
        style_axes(ax, theme, "x")
        fig.tight_layout()
        records.append(_save(fig, output_dir, Path("advanced_validation") / "selection_stability.png", theme, destinations, [stability_path]))

    summary_hashes_changed = False
    for curve_kind, filename, stage in (
        ("calibration", "calibration_curve.png", "advanced calibration"),
        ("decisionCurve", "decision_curve.png", "advanced decision curve"),
    ):
        detail = summary.get(curve_kind, {})
        detail = detail if isinstance(detail, dict) else {}
        expected = bool(
            str(summary.get(
                "calibrationPath" if curve_kind == "calibration" else "decisionCurvePath",
                "",
            ) or "").strip()
            or str(detail.get("artifactPath", "") or "").strip()
            or (advanced_dir / filename).exists()
        )
        if not expected or str(detail.get("status", "") or "").strip() != "estimated":
            continue
        evidence = validate_advanced_curve_evidence(
            output_dir,
            summary,
            curve_kind,
        )
        if evidence.get("valid") is not True:
            records.append(
                _invalid_figure_error(
                    output_dir,
                    Path("advanced_validation") / filename,
                    stage,
                    str(evidence.get("reason", "advanced curve evidence contract failed")),
                )
            )
            continue
        curve = evidence.get("curveFrame")
        contract = evidence.get("contract", {})
        contract = contract if isinstance(contract, dict) else {}
        if curve is None or curve.empty:
            records.append(
                _invalid_figure_error(
                    output_dir,
                    Path("advanced_validation") / filename,
                    stage,
                    "Validated advanced curve table is empty.",
                )
            )
            continue
        task = str(contract.get("task", summary.get("task", "")) or "")
        cohort = str(contract.get("evaluationCohort", "") or "").replace("_", "-")
        if task == "classification":
            positive = str(contract.get("positiveClass", summary.get("positiveClass", "")) or "")
            direction = "P(%s)" % positive
            suffix = "%s · %s" % (direction, cohort)
        else:
            horizon = float(contract.get("horizon"))
            unit = str(contract.get("timeUnit", "") or "unit not declared")
            suffix = "t=%.3g %s · %s" % (horizon, unit, cohort)
        fig, ax = plt.subplots(figsize=_figure_size(theme, 4.6, False))
        if curve_kind == "calibration":
            if task == "classification":
                predicted = curve["meanPredictedProbability"].astype(float).to_numpy()
                observed = curve["observedFrequency"].astype(float).to_numpy()
                ylabel = "Observed frequency"
                title = "Calibration of %s" % suffix
            else:
                predicted = curve["predicted"].astype(float).to_numpy()
                observed = curve["observed"].astype(float).to_numpy()
                ylabel = "IPCW observed event frequency"
                title = "IPCW landmark calibration · %s" % suffix
            ax.plot(
                [0, 1],
                [0, 1],
                color=str(theme["profile"].get("spineColor", "#9EA6A3")),
                linestyle="--",
                linewidth=1.0,
                label="Ideal",
            )
            ax.plot(predicted, observed, marker="o", color=colors[2], label="Advanced validation")
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1.02)
            ax.set_xlabel("Predicted probability")
            ax.set_ylabel(ylabel)
            ax.set_title(title)
            style_axes(ax, theme, "both")
            ax.legend(frameon=False)
            fig.tight_layout()
        else:
            thresholds = curve["threshold"].astype(float).to_numpy()
            model_values = curve["modelNetBenefit"].astype(float).to_numpy()
            all_values = curve["treatAllNetBenefit"].astype(float).to_numpy()
            none_values = curve["treatNoneNetBenefit"].astype(float).to_numpy()
            display = _decision_curve_display_geometry(model_values, all_values)
            clip_floor = display["clipFloor"]
            treat_all_label = "Treat all"
            if clip_floor is not None:
                treat_all_label = "Treat all (display clipped below %.2f)" % float(clip_floor)
            ax.plot(thresholds, display["modelValues"], color=colors[0], label="Model")
            ax.plot(thresholds, display["treatAllValues"], color=colors[4], label=treat_all_label)
            ax.plot(thresholds, none_values, color="#202728", linestyle="--", linewidth=1.0, label="Treat none")
            ax.set_xlabel("Threshold probability")
            ax.set_ylabel("Net benefit")
            ax.set_title(
                ("Decision curve for %s" if task == "classification" else "IPCW landmark decision curve · %s")
                % suffix
            )
            ax.set_xlim(float(thresholds[0]), float(thresholds[-1]))
            ax.set_ylim(*display["yLimits"])
            style_axes(ax, theme, "both")
            ax.legend(frameon=False)
            if clip_floor is not None:
                fig.text(
                    0.5,
                    0.012,
                    "Treat-all values below %.2f are pinned to the display floor; exact values remain in CSV."
                    % float(clip_floor),
                    ha="center",
                    va="bottom",
                    fontsize=7.0,
                    color="#555555",
                )
                fig.tight_layout(rect=(0.0, 0.055, 1.0, 1.0))
            else:
                fig.tight_layout()
        records.append(
            _save(
                fig,
                output_dir,
                Path("advanced_validation") / filename,
                theme,
                destinations,
                [
                    Path(str(evidence.get("predictionPath", ""))),
                    Path(str(evidence.get("curvePath", ""))),
                    summary_path,
                ],
            )
        )
        detail["artifactSha256"] = file_sha256(
            advanced_dir / filename,
            output_dir,
        )
        summary[curve_kind] = detail
        summary_hashes_changed = True
    if summary_hashes_changed:
        write_json(summary_path, summary)
    return records


def _preserved_scientific_images(output_dir: Path) -> List[Dict[str, object]]:
    protected_tokens = {"habitat", "pathology_foundation", "image_preprocess", "wsi_qc"}
    name_tokens = {
        "overlay",
        "segmentation",
        "mask",
        "attention",
        "saliency",
        "gradcam",
        "grad_cam",
        "patch_attribution",
        "patient_explanation",
        "habitat_preview",
    }
    records = []
    try:
        paths = iter_files_no_reparse(output_dir)
        safe_paths = list(paths)
    except UnsafePathError as exc:
        raise PipelineInputError("图像输出树不安全：%s" % exc) from exc
    for path in safe_paths:
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}:
            continue
        if "styled_figures" in path.parts or "figure_style_originals" in path.parts:
            continue
        lower_parts = {part.lower() for part in path.parts}
        lower_name = path.name.lower()
        if protected_tokens.intersection(lower_parts) or any(token in lower_name for token in name_tokens):
            records.append({"path": str(path), "status": "scientific_pixels_preserved", "reason": "医学图像、Mask 或空间标签不进行装饰性改色。"})
    return records


def _backup_report_once(output_dir: Path) -> None:
    report_dir = output_dir / "formal_report"
    try:
        report_status = inspect_path_no_reparse(report_dir, root_value=output_dir, allow_missing=True)
    except UnsafePathError as exc:
        raise PipelineInputError("正式报告目录不安全：%s" % exc) from exc
    if report_status is None:
        return
    backup_dir = output_dir / "figure_style_originals" / "formal_report"
    try:
        backup_status = inspect_path_no_reparse(backup_dir, root_value=output_dir, allow_missing=True)
        validate_tree_no_reparse(report_dir)
    except UnsafePathError as exc:
        raise PipelineInputError("正式报告备份路径不安全：%s" % exc) from exc
    if backup_status is not None:
        return
    shutil.copytree(str(report_dir), str(backup_dir), symlinks=True)


def _refresh_report(output_dir: Path) -> Dict[str, object]:
    manifest_path = output_dir / "queue_manifest.json"
    if not manifest_path.exists() or not (output_dir / "analysis" / "analysis_summary.json").exists():
        return {"status": "not_available"}
    try:
        _backup_report_once(output_dir)
        from medradiomics.pipeline.step6_reporting import generate_research_report

        summary = generate_research_report(manifest_path=manifest_path, output_dir=output_dir)
        return {"status": "regenerated", "summary": summary}
    except Exception as exc:
        return {"status": "failed", "error": str(exc)}


def apply_figure_style(
    output_dir: object,
    task_id: str,
    experiment_id: str,
    style_id: str,
    palette_id: str,
    experiment_code: str = "",
    refresh_report: bool = True,
    render_scope: str = "all",
) -> Dict[str, object]:
    root = Path(str(output_dir))
    manifest_path = root / "queue_manifest.json"
    summary_path = root / "analysis" / "analysis_summary.json"
    if manifest_path.exists():
        persisted_manifest = _read_json(manifest_path)
        persisted_task = str(persisted_manifest.get("taskId", "") or "").strip()
        persisted_experiment = str(persisted_manifest.get("experimentId", "") or "").strip()
        if persisted_task != str(task_id).strip():
            raise PipelineInputError(
                "Figure-style task does not match queue_manifest.taskId: %s != %s"
                % (task_id, persisted_task or "missing")
            )
        if persisted_experiment != str(experiment_id).strip():
            raise PipelineInputError(
                "Figure-style experiment does not match queue_manifest.experimentId: %s != %s"
                % (experiment_id, persisted_experiment or "missing")
            )
    if summary_path.exists():
        persisted_summary = _read_json(summary_path)
        summary_task = str(persisted_summary.get("task", "") or "").strip()
        if summary_task != str(task_id).strip():
            raise PipelineInputError(
                "Figure-style task does not match analysis_summary.task: %s != %s"
                % (task_id, summary_task or "missing")
            )
    root.mkdir(parents=True, exist_ok=True)
    applied_at = datetime.now().isoformat(timespec="seconds")
    style_manifest = build_style_manifest(task_id, experiment_id, experiment_code, style_id, palette_id, applied_at)
    style_path = root / "figure_style.json"
    request_path = root / "figure_style_apply_request.json"
    render_path = root / "figure_style_render_manifest.json"
    write_json(style_path, style_manifest)
    request = {
        "schema": "huangsir.radiomics.figure_style_apply_request.v2",
        "action": "apply_figure_style",
        "status": "applying",
        "createdAt": applied_at,
        "taskId": task_id,
        "experimentId": experiment_id,
        "styleManifest": str(style_path),
        "renderManifest": str(render_path),
        "notes": "Saved statistical outputs are redrawn without refitting models. Scientific image pixels remain unchanged.",
    }
    write_json(request_path, request)
    theme = style_manifest
    destinations = prepare_styled_output(root, theme)
    records = []
    errors = []
    scope = str(render_scope or "all").strip().casefold()
    if scope not in {"all", "advanced_validation"}:
        raise PipelineInputError("Unknown figure render scope: %s" % render_scope)
    jobs = [
        ("feature composition", _render_feature_composition),
        ("selected features", _render_selected_features),
        ("feature heatmaps", _render_feature_heatmaps),
        ("classification", _render_classification),
        ("survival", _render_survival),
        ("advanced validation", _render_advanced_validation),
    ]
    if scope == "advanced_validation":
        jobs = [("advanced validation", _render_advanced_validation)]
    for name, renderer in jobs:
        try:
            result = renderer(root, theme, destinations)
            if isinstance(result, list):
                for item in result:
                    if isinstance(item, dict) and item.get("__renderError"):
                        errors.append(
                            {
                                key: value
                                for key, value in item.items()
                                if key != "__renderError"
                            }
                        )
                    elif item:
                        records.append(item)
            elif result:
                if isinstance(result, dict) and result.get("__renderError"):
                    errors.append(
                        {
                            key: value
                            for key, value in result.items()
                            if key != "__renderError"
                        }
                    )
                else:
                    records.append(result)
        except Exception as exc:
            errors.append({"stage": name, "error": str(exc)})
    preserved = _preserved_scientific_images(root)
    invalid_evidence_errors = [
        item for item in errors if item.get("kind") == "invalid_figure_evidence"
    ]
    report_needed = bool(records or invalid_evidence_errors)
    render_manifest = {
        "schema": "huangsir.radiomics.figure_style_render_manifest.v1",
        "status": "finalizing_report" if report_needed else "configured_waiting_results",
        "createdAt": applied_at,
        "taskId": task_id,
        "experimentId": experiment_id,
        "style": {
            "styleId": theme["styleId"],
            "styleLabel": theme["styleLabel"],
            "styleCode": theme["styleCode"],
            "paletteId": theme["paletteId"],
            "paletteLabel": theme["paletteLabel"],
            "paletteCode": theme["paletteCode"],
            "colors": theme["colors"],
            "profile": theme["profile"],
        },
        "modelRefit": False,
        "renderScope": scope,
        "reportRefreshRequested": bool(refresh_report),
        "renderedCount": len(records),
        "rendered": records,
        "preservedScientificImageCount": len(preserved),
        "preservedScientificImages": preserved,
        "errors": errors,
        "report": (
            {"status": "pending_final_generation"}
            if report_needed and refresh_report
            else {"status": "deferred_to_formal_stage"}
            if report_needed
            else {"status": "not_available"}
        ),
        "styledOutputDir": str(destinations["current"]),
        "versionedOutputDir": str(destinations["version"]),
        "originalBackupDir": str(root / "figure_style_originals"),
    }
    request.update(
        {
            "status": render_manifest["status"],
            "renderedCount": len(records),
            "preservedScientificImageCount": len(preserved),
            "errors": errors,
            "styledOutputDir": str(destinations["current"]),
        }
    )
    # The report must see both style manifests and every styled export.  Write
    # placeholders before report generation, then write their final bytes and
    # take one last provenance snapshot below.  The formal report files and
    # summary are excluded from that snapshot, so this order has no self-cycle.
    write_json(render_path, render_manifest)
    write_json(request_path, request)
    report = (
        _refresh_report(root)
        if report_needed and refresh_report
        else {"status": "deferred_to_formal_stage"}
        if report_needed
        else {"status": "not_available"}
    )
    report_summary = report.get("summary") if isinstance(report, dict) else None
    report_ready = bool(
        report.get("status") == "regenerated"
        and isinstance(report_summary, dict)
        and report_summary.get("ok")
    )
    if report_needed and refresh_report and not report_ready:
        if report.get("status") == "failed":
            report_error = str(report.get("error", "unknown error"))
        elif report.get("status") == "regenerated":
            report_error = "formal report generation returned a non-ready result"
        else:
            report_error = "formal report inputs are unavailable"
        errors.append({"stage": "formal report", "error": report_error})

    if report_needed and refresh_report and not report_ready:
        status = "configuration_saved_replot_failed"
    elif records and errors:
        status = "applied_with_warnings"
    elif records:
        status = "applied"
    elif invalid_evidence_errors and report_ready:
        status = "applied_with_warnings"
    elif errors:
        status = "configuration_saved_replot_failed"
    else:
        status = "configured_waiting_results"
    render_manifest.update(
        {
            "status": status,
            "errors": errors,
            "report": report,
        }
    )
    request.update(
        {
            "status": status,
            "completedAt": datetime.now().isoformat(timespec="seconds"),
            "errors": errors,
        }
    )
    write_json(render_path, render_manifest)
    write_json(request_path, request)

    provenance_status = "not_available"
    if report_needed and refresh_report and report_ready:
        try:
            from medradiomics.pipeline.step6_reporting import refresh_report_provenance

            refreshed = refresh_report_provenance(
                root / "queue_manifest.json",
                root,
                report_identity_value=report_summary,
            )
            summary_path = root / "formal_report" / "formal_report_summary.json"
            stored_summary = _read_json(summary_path)
            if not stored_summary:
                raise PipelineInputError("Formal report summary is missing after style rendering.")
            stored_summary.update(
                {
                    "artifactCount": refreshed["artifactCount"],
                    "artifactManifestPath": refreshed["artifactManifestPath"],
                    "provenancePath": refreshed["provenancePath"],
                }
            )
            write_json(summary_path, stored_summary)
            provenance_status = "refreshed"
        except Exception as exc:
            errors.append({"stage": "formal report provenance", "error": str(exc)})
            status = "configuration_saved_replot_failed"
            provenance_status = "failed"
            render_manifest.update({"status": status, "errors": errors})
            request.update({"status": status, "errors": errors})
            # These final failure bytes intentionally invalidate any older
            # snapshot; the status no longer claims that application finished.
            write_json(render_path, render_manifest)
            write_json(request_path, request)
    return {
        "status": status,
        "appliedAt": applied_at,
        "manifestPath": str(style_path),
        "requestPath": str(request_path),
        "renderManifestPath": str(render_path),
        "styledOutputDir": str(destinations["current"]),
        "versionedOutputDir": str(destinations["version"]),
        "renderedCount": len(records),
        "preservedCount": len(preserved),
        "errors": errors,
        "reportStatus": report.get("status", "not_available"),
        "provenanceStatus": provenance_status,
        "renderScope": scope,
        "reportRefreshRequested": bool(refresh_report),
    }
