from __future__ import annotations

import json
import math
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from medradiomics.pipeline.core.queue_match import (
    CLASSIFICATION_TARGET_ALIASES,
    ID_COLUMN,
    PipelineInputError,
    classification_target_candidates,
    coerce_binary_event_values,
    coerce_positive_survival_times,
    detect_identity_columns,
    resolve_manifest_survival_columns,
    survival_endpoint_like,
)


ProgressCallback = Callable[[int, int, str], None]


TREATMENT_ALIASES = [
    "treatment",
    "treatment_group",
    "therapy",
    "intervention",
    "treated",
    "regimen",
    "治疗",
    "治疗组",
    "治疗方案",
    "干预",
    "方案",
]

POST_BASELINE_DERIVATION_TOKENS = {
    "after",
    "change",
    "delta",
    "followup",
    "last",
    "latest",
    "post",
    "posttreatment",
    "slope",
    "trajectory",
}

POST_BASELINE_SEGMENT_PREFIXES = (
    "after_",
    "change_",
    "delta_",
    "follow_up",
    "followup_",
    "last_",
    "latest_",
    "longitudinal_",
    "post_",
    "posttreatment_",
    "slope_",
    "trajectory_",
)


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def import_plotting():
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import font_manager

    for candidate in (Path(r"C:\Windows\Fonts\msyh.ttc"), Path(r"C:\Windows\Fonts\simhei.ttf")):
        if candidate.exists():
            try:
                font_manager.fontManager.addfont(str(candidate))
                matplotlib.rcParams["font.sans-serif"] = [font_manager.FontProperties(fname=str(candidate)).get_name(), "DejaVu Sans"]
                break
            except Exception:  # noqa: BLE001
                continue
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt

    return plt


def modality_name(column: str) -> str:
    match = re.match(r"^twin_([^_]+)__", str(column))
    return match.group(1) if match else "derived"


def build_missing_aware_representation(
    feature_table: pd.DataFrame,
    minimum_modalities: int = 1,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, object]]:
    import numpy as np

    numeric = feature_table.drop(columns=[ID_COLUMN], errors="ignore").apply(pd.to_numeric, errors="coerce")
    feature_columns = [column for column in numeric.columns if not str(column).endswith("__available")]
    modalities: Dict[str, List[str]] = {}
    for column in feature_columns:
        modalities.setdefault(modality_name(str(column)), []).append(str(column))
    blocks = []
    missing_rows = []
    block_meta = []
    for modality, columns in sorted(modalities.items()):
        block = numeric[columns].copy()
        availability = (~block.isna().all(axis=1)).astype(float)
        missing_rate = block.isna().mean(axis=1)
        medians = block.median(numeric_only=True).fillna(0.0)
        filled = block.fillna(medians).fillna(0.0)
        means = filled.mean()
        stds = filled.std(ddof=0).replace(0.0, 1.0).fillna(1.0)
        standardized = (filled - means) / stds
        standardized = standardized / math.sqrt(max(1, len(columns)))
        standardized.columns = [f"repr_{modality}_{index:04d}" for index in range(len(columns))]
        standardized[f"repr_{modality}_available"] = availability.values
        standardized[f"repr_{modality}_missing_rate"] = missing_rate.values
        blocks.append(standardized)
        missing_rows.append(pd.DataFrame({ID_COLUMN: feature_table[ID_COLUMN], "modality": modality, "available": availability, "missingRate": missing_rate}))
        block_meta.append({"modality": modality, "features": int(len(columns)), "available": int(availability.sum()), "missingRows": int((availability == 0).sum())})
    if not blocks:
        raise PipelineInputError("数字孪生没有可用的数值型模态特征。")
    representation = pd.concat(blocks, axis=1)
    representation.insert(0, ID_COLUMN, feature_table[ID_COLUMN].values)
    missingness = pd.concat(missing_rows, ignore_index=True)
    minimum_modalities = max(1, int(minimum_modalities or 1))
    available_counts = missingness.groupby(ID_COLUMN)["available"].sum()
    retained_ids = set(available_counts[available_counts >= minimum_modalities].index.astype(str))
    representation_ids = representation[ID_COLUMN].astype(str)
    excluded = int((~representation_ids.isin(retained_ids)).sum())
    representation = representation.loc[representation_ids.isin(retained_ids)].reset_index(drop=True)
    missingness = missingness[missingness[ID_COLUMN].astype(str).isin(retained_ids)].reset_index(drop=True)
    if len(representation) < 2:
        raise PipelineInputError("满足最少模态数要求的患者少于 2 例，请降低门槛或补齐数据。")
    return representation, missingness, {
        "modalities": block_meta,
        "representationDimensions": int(len(representation.columns) - 1),
        "minimumModalities": minimum_modalities,
        "excludedByModalityGate": excluded,
    }


def build_similarity_network(representation: pd.DataFrame, neighbors: int) -> Tuple[pd.DataFrame, pd.DataFrame]:
    import numpy as np
    from sklearn.decomposition import PCA
    from sklearn.neighbors import NearestNeighbors

    values = representation.drop(columns=[ID_COLUMN]).values.astype(float)
    if len(representation) < 2:
        raise PipelineInputError("患者相似网络至少需要 2 例。")
    k = max(1, min(int(neighbors), len(representation) - 1))
    model = NearestNeighbors(n_neighbors=k + 1, metric="cosine")
    model.fit(values)
    distances, indices = model.kneighbors(values)
    edges = []
    for source_index in range(len(representation)):
        for rank, (distance, target_index) in enumerate(zip(distances[source_index, 1:], indices[source_index, 1:]), 1):
            if source_index == int(target_index):
                continue
            source_id = str(representation.iloc[source_index][ID_COLUMN])
            target_id = str(representation.iloc[int(target_index)][ID_COLUMN])
            edges.append({"source": source_id, "target": target_id, "similarity": float(1.0 - distance), "rank": int(rank)})
    edge_table = pd.DataFrame(edges)
    if values.shape[1] >= 2 and values.shape[0] >= 2:
        coordinates = PCA(n_components=2, random_state=202607).fit_transform(values)
    else:
        coordinates = np.column_stack([np.arange(len(values)), np.zeros(len(values))])
    nodes = pd.DataFrame({ID_COLUMN: representation[ID_COLUMN].values, "x": coordinates[:, 0], "y": coordinates[:, 1]})
    return edge_table, nodes


def plot_missingness(missingness: pd.DataFrame, output_path: Path) -> None:
    summary = missingness.groupby("modality", as_index=False).agg(available=("available", "mean"), missingRate=("missingRate", "mean"))
    if summary.empty:
        return
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(7.2, 4.5), dpi=180)
    ax.bar(summary["modality"], 1.0 - summary["missingRate"], color="#5C8391", label="observed")
    ax.bar(summary["modality"], summary["missingRate"], bottom=1.0 - summary["missingRate"], color="#C78385", label="missing")
    ax.set_ylim(0, 1)
    ax.set_ylabel("Proportion")
    ax.set_title("Modality completeness map")
    ax.tick_params(axis="x", rotation=30)
    ax.legend(frameon=False)
    ax.grid(axis="y", color="#E4E7E2", linewidth=0.8)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def plot_similarity_network(edges: pd.DataFrame, nodes: pd.DataFrame, output_path: Path) -> None:
    if edges.empty or nodes.empty:
        return
    display_nodes = nodes.head(120).copy()
    node_ids = set(display_nodes[ID_COLUMN].astype(str))
    coordinates = {str(row[ID_COLUMN]): (float(row["x"]), float(row["y"])) for _, row in display_nodes.iterrows()}
    display_edges = edges[(edges["source"].astype(str).isin(node_ids)) & (edges["target"].astype(str).isin(node_ids)) & (edges["rank"] <= 3)]
    plt = import_plotting()
    fig, ax = plt.subplots(figsize=(7.4, 6.0), dpi=180)
    for _, edge in display_edges.iterrows():
        source = coordinates[str(edge["source"])]
        target = coordinates[str(edge["target"])]
        ax.plot([source[0], target[0]], [source[1], target[1]], color="#9CB4B1", alpha=max(0.08, float(edge["similarity"]) * 0.45), linewidth=0.7)
    ax.scatter(display_nodes["x"], display_nodes["y"], s=24, c="#416F80", edgecolors="white", linewidths=0.5, zorder=3)
    ax.set_title("Patient similarity network")
    ax.set_xlabel("Latent axis 1")
    ax.set_ylabel("Latent axis 2")
    ax.grid(color="#E7E8E2", linewidth=0.7)
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def trajectory_summary(feature_table: pd.DataFrame, output_dir: Path) -> Dict[str, object]:
    import numpy as np

    trajectory_columns = [column for column in feature_table.columns if any(token in str(column).lower() for token in ("__delta", "__slope", "timeline", "span_days", "visit_count"))]
    if not trajectory_columns:
        return {"status": "not_available", "columns": 0, "note": "未检测到重复 ID/时点列，未生成纵向轨迹。"}
    table = feature_table[[ID_COLUMN] + trajectory_columns].copy()
    table.to_csv(output_dir / "longitudinal_trajectories.csv", index=False, encoding="utf-8-sig")
    numeric = table.drop(columns=[ID_COLUMN]).apply(pd.to_numeric, errors="coerce")
    variances = numeric.var().sort_values(ascending=False)
    selected = list(variances.head(20).index)
    if selected:
        values = numeric[selected].fillna(numeric[selected].median()).fillna(0.0).head(100)
        means = values.mean()
        stds = values.std(ddof=0).replace(0.0, 1.0)
        array = ((values - means) / stds).values
        plt = import_plotting()
        fig, ax = plt.subplots(figsize=(9.0, 5.2), dpi=180)
        image = ax.imshow(array, aspect="auto", cmap="RdBu_r", vmin=-2.5, vmax=2.5)
        ax.set_xticks(range(len(selected)))
        ax.set_xticklabels([str(item)[-28:] for item in selected], rotation=65, ha="right", fontsize=7)
        ax.set_ylabel("Patients")
        ax.set_title("Longitudinal change signatures")
        fig.colorbar(image, ax=ax, fraction=0.025, pad=0.02)
        fig.tight_layout()
        fig.savefig(output_dir / "longitudinal_trajectory_heatmap.png", bbox_inches="tight")
        plt.close(fig)
    return {
        "status": "completed",
        "columns": int(len(trajectory_columns)),
        "samples": int(len(table)),
        "trajectoryPath": str(output_dir / "longitudinal_trajectories.csv"),
        "figurePath": str(output_dir / "longitudinal_trajectory_heatmap.png") if (output_dir / "longitudinal_trajectory_heatmap.png").exists() else "",
    }


def individual_calibration_backtest(
    backtest: Optional[pd.DataFrame],
    output_dir: Path,
    config: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Summarize held-out final-visit predictions from patient-specific trajectories."""

    import numpy as np

    if backtest is None or backtest.empty:
        return {
            "status": "not_ready",
            "reason": "no_patient_with_three_longitudinal_measurements",
            "note": "L3 至少需要同一患者三个可靠时间点，前序时点拟合、末次时点独立回测。",
        }
    required = {ID_COLUMN, "observed", "predicted", "absoluteError"}
    if not required.issubset(backtest.columns):
        return {"status": "not_ready", "reason": "invalid_longitudinal_backtest_contract"}
    table = backtest.copy()
    for column in ("observed", "predicted", "absoluteError", "error"):
        table[column] = pd.to_numeric(table.get(column), errors="coerce")
    table = table.dropna(subset=["observed", "predicted", "absoluteError"])
    patients = int(table[ID_COLUMN].nunique()) if not table.empty else 0
    if len(table) < 10 or patients < 3:
        return {
            "status": "not_ready",
            "reason": "insufficient_independent_backtest_records",
            "records": int(len(table)),
            "patients": patients,
            "minimum": {"records": 10, "patients": 3},
        }
    observed = table["observed"].to_numpy(dtype=float)
    predicted = table["predicted"].to_numpy(dtype=float)
    errors = predicted - observed
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(np.square(errors))))
    if float(np.std(predicted)) > 1e-12:
        slope, intercept = np.polyfit(predicted, observed, deg=1)
    else:
        slope, intercept = float("nan"), float("nan")
    config = dict(config or {})
    iterations = max(100, min(10000, int(config.get("uncertaintyBootstrap", 1000) or 1000)))
    seed = int(config.get("randomSeed", 202607) or 202607)
    rng = np.random.RandomState(seed)
    patient_ids = table[ID_COLUMN].astype(str).unique()
    bootstrap = []
    for _ in range(iterations):
        sampled = rng.choice(patient_ids, size=len(patient_ids), replace=True)
        values = []
        for patient_id in sampled:
            values.extend(table.loc[table[ID_COLUMN].astype(str) == patient_id, "absoluteError"].tolist())
        if values:
            bootstrap.append(float(np.mean(values)))
    output_dir.mkdir(parents=True, exist_ok=True)
    result_path = output_dir / "individual_calibration_backtest.csv"
    table.to_csv(result_path, index=False, encoding="utf-8-sig")
    plt = import_plotting()
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.2), dpi=180)
    axes[0].scatter(observed, predicted, s=20, alpha=0.72, color="#547B89")
    lower = float(min(observed.min(), predicted.min()))
    upper = float(max(observed.max(), predicted.max()))
    axes[0].plot([lower, upper], [lower, upper], linestyle="--", color="#B66E75", linewidth=1.2)
    axes[0].set_title("Held-out final-visit backtest")
    axes[0].set_xlabel("Observed")
    axes[0].set_ylabel("Predicted from earlier visits")
    grouped = table.groupby("source", as_index=False)["absoluteError"].mean() if "source" in table.columns else pd.DataFrame()
    if not grouped.empty:
        axes[1].bar(grouped["source"], grouped["absoluteError"], color="#789486")
        axes[1].tick_params(axis="x", rotation=30)
    else:
        axes[1].hist(np.abs(errors), bins=12, color="#789486")
    axes[1].set_title("Absolute error by modality")
    axes[1].set_ylabel("MAE")
    fig.tight_layout()
    figure_path = output_dir / "individual_calibration_backtest.png"
    fig.savefig(figure_path, bbox_inches="tight")
    plt.close(fig)
    return {
        "status": "completed",
        "method": "patient_specific_linear_trajectory_last_visit_holdout",
        "records": int(len(table)),
        "patients": patients,
        "mae": mae,
        "maeLower95": float(np.percentile(bootstrap, 2.5)) if bootstrap else float("nan"),
        "maeUpper95": float(np.percentile(bootstrap, 97.5)) if bootstrap else float("nan"),
        "rmse": rmse,
        "calibrationSlope": float(slope),
        "calibrationIntercept": float(intercept),
        "bootstrapIterations": iterations,
        "resultPath": str(result_path),
        "figurePath": str(figure_path),
        "note": "这是数据驱动的个体轨迹回测，不等同于疾病机制模型或临床治疗模拟。",
    }


def detect_treatment_column(clinical: pd.DataFrame) -> Optional[str]:
    lower_map = {str(column).strip().lower(): str(column) for column in clinical.columns}
    for alias in TREATMENT_ALIASES:
        candidate = lower_map.get(alias.lower())
        if candidate and 2 <= int(clinical[candidate].dropna().astype(str).nunique()) <= 2:
            return candidate
    return None


def _resolve_declared_binary_label(
    raw: pd.Series,
    requested: object,
    role: str,
) -> str:
    requested_text = str(requested or "").strip()
    if not requested_text:
        raise PipelineInputError("Digital Twin AIPW 缺少显式 %s。" % role)
    label_text = raw.map(lambda value: str(value).strip())
    actual_labels = sorted(set(label_text[(raw.notna()) & (label_text != "")].tolist()))
    if len(actual_labels) != 2:
        raise PipelineInputError(
            "Digital Twin AIPW 治疗字段必须恰好包含两个非空类别；当前为：%s。"
            % "、".join(actual_labels)
        )
    matches = [label for label in actual_labels if label == requested_text]
    if not matches:
        requested_folded = requested_text.casefold()
        matches = [label for label in actual_labels if label.casefold() == requested_folded]
    if not matches and pd.api.types.is_numeric_dtype(raw) and not pd.api.types.is_bool_dtype(raw):
        try:
            requested_numeric = Decimal(requested_text)
        except InvalidOperation:
            requested_numeric = None
        if requested_numeric is not None and requested_numeric.is_finite():
            numeric_matches = []
            for label in actual_labels:
                try:
                    actual_numeric = Decimal(label)
                except InvalidOperation:
                    continue
                if actual_numeric.is_finite() and actual_numeric == requested_numeric:
                    numeric_matches.append(label)
            matches = numeric_matches
    if len(matches) != 1:
        raise PipelineInputError(
            "Digital Twin AIPW 的 %s=%s 与实际治疗类别不能唯一匹配；实际类别：%s。"
            % (role, requested_text, "、".join(actual_labels))
        )
    return str(matches[0])


def _requested_treatment_column(config: Dict[str, object]) -> str:
    nested = config.get("treatmentContract", {})
    nested = nested if isinstance(nested, dict) else {}
    return str(
        nested.get("column", "")
        or nested.get("treatmentColumn", "")
        or config.get("treatmentColumn", "")
        or ""
    ).strip()


def _column_name_matches(table: pd.DataFrame, requested: object) -> List[str]:
    requested_text = str(requested or "").strip()
    if not requested_text:
        return []
    exact = [str(column) for column in table.columns if str(column) == requested_text]
    if exact:
        return exact
    requested_folded = requested_text.casefold()
    return [
        str(column)
        for column in table.columns
        if str(column).strip().casefold() == requested_folded
    ]


def resolve_treatment_contract(
    clinical: pd.DataFrame,
    config: Dict[str, object],
) -> Tuple[str, pd.Series, Dict[str, object]]:
    """Bind A=1/A=0 to an explicit treated/reference contract."""

    nested = config.get("treatmentContract", {})
    nested = nested if isinstance(nested, dict) else {}
    requested_column = _requested_treatment_column(config)
    if not requested_column:
        raise PipelineInputError(
            "Digital Twin AIPW 必须显式填写 treatmentColumn、treatedClass 与 referenceClass；"
            "禁止按 alias 或类别排序推断效应方向。"
        )
    matches = _column_name_matches(clinical, requested_column)
    if len(matches) != 1:
        raise PipelineInputError(
            "Digital Twin AIPW 的 treatmentColumn=%s 不存在或不能唯一匹配。" % requested_column
        )
    treatment_column = matches[0]
    raw = clinical[treatment_column]
    treated = _resolve_declared_binary_label(
        raw,
        nested.get("treatedClass", "") or config.get("treatedClass", ""),
        "treatedClass",
    )
    reference = _resolve_declared_binary_label(
        raw,
        nested.get("referenceClass", "") or config.get("referenceClass", ""),
        "referenceClass",
    )
    if treated == reference or treated.casefold() == reference.casefold():
        raise PipelineInputError("Digital Twin AIPW 的 treatedClass 与 referenceClass 必须不同。")
    label_text = raw.map(lambda value: str(value).strip())
    encoded = label_text.map(
        lambda value: 1.0 if value == treated else (0.0 if value == reference else float("nan"))
    )
    observed = set(label_text[(raw.notna()) & (label_text != "")].tolist())
    if observed != {reference, treated}:
        raise PipelineInputError(
            "Digital Twin AIPW 的显式治疗合同未覆盖全部实际类别：%s。"
            % "、".join(sorted(observed))
        )
    return treatment_column, encoded, {
        "treatmentColumn": treatment_column,
        "treatmentClasses": [reference, treated],
        "referenceClass": reference,
        "treatedClass": treated,
        "treatmentEncoding": "1=treatedClass, 0=referenceClass",
        "treatmentContractSource": "protocol.digitalTwin.explicit_contract",
    }


def _classification_target(manifest: Dict[str, object], clinical: pd.DataFrame) -> Optional[str]:
    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, dict) else {}
    configured = str(schema.get("classificationTarget", "") or "").strip()
    if not configured or configured not in clinical.columns:
        return None
    observed = clinical[configured].dropna().map(lambda value: str(value).strip())
    observed = observed[observed != ""]
    if int(observed.nunique()) == 2:
        return configured
    return None


def _classification_binary_outcome(
    manifest: Dict[str, object],
    clinical: pd.DataFrame,
    outcome_column: str,
) -> Tuple[pd.Series, Dict[str, object]]:
    """Encode the manifest-declared clinical positive class as outcome=1."""

    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, dict) else {}
    configured_positive = schema.get("positiveClass")
    requested = "" if configured_positive is None else str(configured_positive).strip()
    if not requested:
        raise PipelineInputError(
            "Digital Twin 分类 AIPW 缺少 manifest.clinicalSchema.positiveClass；"
            "禁止用 LabelEncoder 排序推断效应方向。"
        )

    raw = clinical[outcome_column]
    label_text = raw.map(lambda value: str(value).strip())
    actual_labels = sorted(set(label_text[label_text != ""].tolist()))
    if len(actual_labels) != 2:
        raise PipelineInputError(
            "Digital Twin 分类 AIPW 需要恰好两个实际结局类别；当前为：%s。"
            % "、".join(actual_labels)
        )

    exact_matches = [label for label in actual_labels if label == requested]
    matches = exact_matches
    if not matches:
        requested_folded = requested.casefold()
        matches = [label for label in actual_labels if label.casefold() == requested_folded]

    is_numeric_outcome = bool(
        pd.api.types.is_numeric_dtype(raw)
        and not pd.api.types.is_bool_dtype(raw)
    )
    if not matches and is_numeric_outcome:
        try:
            requested_numeric = Decimal(requested)
        except InvalidOperation:
            requested_numeric = None
        if requested_numeric is not None and requested_numeric.is_finite():
            numeric_matches = []
            for label in actual_labels:
                try:
                    actual_numeric = Decimal(label)
                except InvalidOperation:
                    continue
                if actual_numeric.is_finite() and actual_numeric == requested_numeric:
                    numeric_matches.append(label)
            matches = numeric_matches

    if len(matches) != 1:
        raise PipelineInputError(
            "Digital Twin 分类 AIPW 的正类 %s 与实际类别不能唯一匹配；实际类别：%s。"
            % (requested, "、".join(actual_labels))
        )

    positive_class = str(matches[0])
    negative_class = str(next(label for label in actual_labels if label != positive_class))
    declaration_source = str(schema.get("positiveClassSource", "") or "").strip()
    encoded = (label_text == positive_class).astype(float)
    return encoded, {
        "outcomeColumn": outcome_column,
        "outcomeClasses": actual_labels,
        "positiveClass": positive_class,
        "positiveClassSource": declaration_source or "manifest_contract_unspecified",
        "outcomeTargetClass": positive_class,
        "outcomeTargetClassSource": "manifest.clinicalSchema.positiveClass",
        "outcomeNegativeClass": negative_class,
    }


def _survival_binary_outcome(manifest: Dict[str, object], clinical: pd.DataFrame) -> Tuple[Optional[pd.Series], Optional[pd.Series], Dict[str, object]]:
    try:
        time_column, event_column = resolve_manifest_survival_columns(
            manifest,
            available_columns=clinical.columns,
        )
    except PipelineInputError as exc:
        return None, None, {
            "status": "missing_survival_columns",
            "reason": str(exc),
        }
    times = coerce_positive_survival_times(clinical[time_column], time_column)
    events = coerce_binary_event_values(clinical[event_column], event_column).astype(float)
    observed_outcome = times.notna() & events.notna()
    event_times = times[observed_outcome & (events > 0)]
    if len(event_times) < 4:
        return None, None, {"status": "insufficient_events"}
    horizon = float(event_times.median())
    valid = observed_outcome & ((times > horizon) | ((events > 0) & (times <= horizon)))
    outcome = ((events > 0) & (times <= horizon)).astype(float)
    return outcome, valid, {"status": "ready", "horizon": horizon, "timeColumn": time_column, "eventColumn": event_column}


def causal_endpoint_columns(
    manifest: Dict[str, object],
    data: pd.DataFrame,
) -> List[str]:
    """List every observed outcome-like column excluded from AIPW covariates."""

    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, dict) else {}
    survival = schema.get("survivalColumns", {})
    survival = survival if isinstance(survival, dict) else {}
    declared = {str(value) for value in survival.values() if str(value).strip()}
    selected = schema.get("selectedSurvivalEndpoint", {})
    selected = selected if isinstance(selected, dict) else {}
    declared.update(
        str(selected.get(key, "") or "")
        for key in ("timeColumn", "eventColumn")
        if str(selected.get(key, "") or "").strip()
    )
    return [
        str(column)
        for column in data.columns
        if str(column) in declared or survival_endpoint_like(column)
    ]


def causal_covariate_exclusions(
    manifest: Dict[str, object],
    data: pd.DataFrame,
    treatment_column: str,
) -> List[str]:
    """Resolve every identity, reserved, treatment, and outcome-like column."""

    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, dict) else {}
    declared = {ID_COLUMN, str(treatment_column)}
    for key in (
        "identityColumns",
        "reservedColumns",
        "availableClassificationTargets",
    ):
        values = schema.get(key, [])
        if isinstance(values, (list, tuple, set)):
            declared.update(str(value).strip() for value in values if str(value).strip())
    for key in (
        "classificationTarget",
        "requestedClassificationTarget",
    ):
        value = str(schema.get(key, "") or "").strip()
        if value:
            declared.add(value)
    declared.update(causal_endpoint_columns(manifest, data))
    declared.update(classification_target_candidates(data))

    declared_folded = {value.casefold() for value in declared}
    target_aliases = {
        str(alias).strip().casefold()
        for alias in CLASSIFICATION_TARGET_ALIASES
    }
    excluded: List[str] = []
    for column in data.columns:
        name = str(column)
        leaf = name.split("__", 1)[-1].strip()
        raw_double_underscore_segments = [
            segment.strip() for segment in name.split("__") if segment.strip()
        ]
        double_underscore_segments = [
            segment.casefold() for segment in raw_double_underscore_segments
        ]
        postbaseline_segment = any(
            segment in POST_BASELINE_DERIVATION_TOKENS
            or any(
                segment.startswith(prefix)
                for prefix in POST_BASELINE_SEGMENT_PREFIXES
            )
            for segment in double_underscore_segments
        )
        # ``collapse_longitudinal_rows`` emits a lowercase ``__mean`` suffix.
        # Keep that generated post-baseline aggregate out of AIPW while still
        # allowing canonical PyRadiomics features such as ``...__Mean``.
        longitudinal_mean_suffix = bool(
            len(raw_double_underscore_segments) >= 3
            and raw_double_underscore_segments[-1] == "mean"
        )
        if (
            name.casefold() in declared_folded
            or leaf.casefold() in declared_folded
            or any(segment in declared_folded for segment in double_underscore_segments)
            or leaf.casefold() in target_aliases
            or any(segment in target_aliases for segment in double_underscore_segments)
            or bool(detect_identity_columns([leaf]))
            or any(
                bool(detect_identity_columns([segment]))
                for segment in double_underscore_segments
            )
            or survival_endpoint_like(column)
            or any(
                survival_endpoint_like(segment)
                for segment in double_underscore_segments
            )
            or postbaseline_segment
            or longitudinal_mean_suffix
        ):
            excluded.append(name)
    return excluded


def _normalized_aipw_patient_id(value: object) -> str:
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def _prepare_one_to_one_aipw_inputs(
    clinical: pd.DataFrame,
    representation: pd.DataFrame,
) -> Tuple[Optional[pd.DataFrame], Optional[pd.DataFrame], str]:
    """Normalize IDs and reject any join that could multiply patient rows."""

    prepared = []
    for label, source in (("clinical", clinical), ("representation", representation)):
        if ID_COLUMN not in source.columns:
            return None, None, "%s_missing_id_column" % label
        table = source.copy()
        column_names = [str(column).strip() for column in table.columns]
        folded_columns = [name.casefold() for name in column_names]
        if len(set(folded_columns)) != len(folded_columns):
            return None, None, "%s_has_duplicate_column_names" % label
        identifiers = table[ID_COLUMN].map(_normalized_aipw_patient_id)
        if bool((identifiers == "").any()):
            return None, None, "%s_has_blank_patient_ids" % label
        folded = identifiers.map(lambda value: str(value).casefold())
        if bool(folded.duplicated(keep=False).any()):
            return None, None, "%s_has_duplicate_patient_ids" % label
        table[ID_COLUMN] = identifiers
        prepared.append(table)
    return prepared[0], prepared[1], ""


def _aipw_source_authority_contract(
    manifest: Dict[str, object],
    clinical: pd.DataFrame,
    representation: pd.DataFrame,
    config: Dict[str, object],
) -> Tuple[Dict[str, object], str]:
    """Require treatment and outcome fields to originate only in Clinic."""

    task_id = str(manifest.get("taskId", "survival") or "survival")
    required_fields: List[Tuple[str, str]] = []
    treatment_column = _requested_treatment_column(config)
    if treatment_column:
        required_fields.append(("treatment", treatment_column))

    schema = manifest.get("clinicalSchema", {})
    schema = schema if isinstance(schema, dict) else {}
    if task_id == "classification":
        target_column = str(schema.get("classificationTarget", "") or "").strip()
        if target_column:
            required_fields.append(("classification_outcome", target_column))
    elif task_id == "survival":
        available_columns = list(clinical.columns) + list(representation.columns)
        try:
            time_column, event_column = resolve_manifest_survival_columns(
                manifest,
                available_columns=available_columns,
            )
            required_fields.extend(
                [
                    ("survival_time", time_column),
                    ("survival_event", event_column),
                ]
            )
        except PipelineInputError:
            # Preserve the dedicated survival endpoint error when neither
            # source contains a resolvable manifest endpoint.  Source authority
            # is violated only when the representation actually carries a
            # treatment/outcome field that should have come from Clinic.
            pass

    field_evidence = []
    violations = []
    for role, requested_name in required_fields:
        clinical_matches = _column_name_matches(clinical, requested_name)
        representation_matches = _column_name_matches(representation, requested_name)
        field_evidence.append(
            {
                "role": role,
                "requestedColumn": requested_name,
                "clinicalMatches": clinical_matches,
                "representationMatches": representation_matches,
            }
        )
        if representation_matches and len(clinical_matches) != 1:
            violations.append("%s_missing_or_ambiguous_in_clinical" % role)
        if representation_matches:
            violations.append("%s_present_in_representation" % role)

    metadata = {
        "sourceAuthorityContract": "clinical_only_treatment_and_outcome",
        "authoritativeSource": "clinical",
        "sourceAuthorityFields": field_evidence,
        "clinicalRowCount": int(len(clinical)),
        "representationRowCount": int(len(representation)),
        "clinicalPatientCount": int(clinical[ID_COLUMN].nunique()),
        "representationPatientCount": int(representation[ID_COLUMN].nunique()),
    }
    return metadata, ";".join(violations)


def _overlapping_aipw_columns(
    clinical: pd.DataFrame,
    representation: pd.DataFrame,
) -> List[str]:
    clinical_columns = {
        str(column).strip().casefold()
        for column in clinical.columns
        if str(column).strip().casefold() != ID_COLUMN.casefold()
    }
    representation_columns = {
        str(column).strip().casefold()
        for column in representation.columns
        if str(column).strip().casefold() != ID_COLUMN.casefold()
    }
    return sorted(clinical_columns & representation_columns)


def _declared_pretreatment_covariates(
    data: pd.DataFrame,
    config: Dict[str, object],
    excluded: Sequence[str],
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Bind nuisance features to an explicit measured-before-treatment list."""

    nested = config.get("causalContract", {})
    nested = nested if isinstance(nested, dict) else {}
    raw = nested.get("pretreatmentCovariates", config.get("pretreatmentCovariates", []))
    if isinstance(raw, str):
        requested = [value.strip() for value in re.split(r"[,;\n]", raw) if value.strip()]
    elif isinstance(raw, (list, tuple, set)):
        requested = [str(value).strip() for value in raw if str(value).strip()]
    else:
        requested = []
    if len(requested) < 2:
        raise PipelineInputError(
            "Digital Twin AIPW 必须显式声明至少两个治疗前协变量 pretreatmentCovariates；"
            "禁止把未声明时序的全量特征自动当作混杂因素。"
        )
    requested_folded = [value.casefold() for value in requested]
    if len(set(requested_folded)) != len(requested_folded):
        raise PipelineInputError("Digital Twin AIPW 的 pretreatmentCovariates 存在重复字段。")

    excluded_folded = {str(value).casefold() for value in excluded}
    resolved = []
    for requested_name in requested:
        exact = [str(column) for column in data.columns if str(column) == requested_name]
        matches = exact or [
            str(column)
            for column in data.columns
            if str(column).strip().casefold() == requested_name.casefold()
        ]
        if len(matches) != 1:
            raise PipelineInputError(
                "Digital Twin AIPW 的治疗前协变量 %s 不存在或不能唯一匹配。" % requested_name
            )
        resolved_name = matches[0]
        leaf = resolved_name.split("__", 1)[-1].strip().casefold()
        if resolved_name.casefold() in excluded_folded or leaf in excluded_folded:
            raise PipelineInputError(
                "Digital Twin AIPW 的治疗前协变量 %s 命中身份、治疗或结局排除合同。"
                % resolved_name
            )
        resolved.append(resolved_name)
    return data.loc[:, resolved].copy(), {
        "pretreatmentCovariates": resolved,
        "pretreatmentCovariateCount": int(len(resolved)),
        "covariateTimingContract": "user_declared_pretreatment_only",
    }


def _fit_causal_fold_schema(training: pd.DataFrame) -> Dict[str, object]:
    """Learn numeric columns and categorical levels from one outer train fold."""

    numeric_columns: List[str] = []
    categorical_levels: Dict[str, List[str]] = {}
    for column in training.columns:
        name = str(column)
        series = training[column]
        nonempty = series.notna() & (series.map(lambda value: str(value).strip()) != "")
        converted = pd.to_numeric(series, errors="coerce")
        numeric_ratio = float(converted[nonempty].notna().sum()) / max(
            1,
            int(nonempty.sum()),
        )
        if numeric_ratio >= 0.8 and int(converted.nunique(dropna=True)) > 1:
            numeric_columns.append(name)
            continue
        normalized = series.map(
            lambda value: "__MISSING__"
            if pd.isna(value) or not str(value).strip()
            else str(value).strip()
        )
        levels = sorted(set(normalized.tolist()))
        if 2 <= len(levels) <= 12:
            categorical_levels[name] = levels
    source_feature_count = len(numeric_columns) + len(categorical_levels)
    encoded_feature_count = len(numeric_columns) + sum(
        len(levels) for levels in categorical_levels.values()
    )
    return {
        "numericColumns": numeric_columns,
        "categoricalColumns": list(categorical_levels),
        "categoricalLevels": categorical_levels,
        "sourceFeatureCount": int(source_feature_count),
        "encodedFeatureCount": int(encoded_feature_count),
    }


def _apply_causal_fold_schema(
    data: pd.DataFrame,
    schema: Dict[str, object],
) -> pd.DataFrame:
    """Apply a train-fold schema; unseen test categories become all-zero dummies."""

    import numpy as np

    transformed: Dict[str, pd.Series] = {}
    numeric_columns = [str(column) for column in schema.get("numericColumns", [])]
    for index, column in enumerate(numeric_columns):
        transformed["numeric_%04d" % index] = pd.to_numeric(
            data[column],
            errors="coerce",
        )
    categorical_levels = schema.get("categoricalLevels", {})
    categorical_levels = categorical_levels if isinstance(categorical_levels, dict) else {}
    for column_index, (column, levels) in enumerate(categorical_levels.items()):
        normalized = data[column].map(
            lambda value: "__MISSING__"
            if pd.isna(value) or not str(value).strip()
            else str(value).strip()
        )
        for level_index, level in enumerate(levels):
            transformed["categorical_%04d_%04d" % (column_index, level_index)] = (
                normalized == str(level)
            ).astype(float)
    result = pd.DataFrame(transformed, index=data.index)
    return result.replace([np.inf, -np.inf], np.nan)


def cross_fitted_aipw(
    manifest: Dict[str, object],
    clinical: pd.DataFrame,
    representation: pd.DataFrame,
    output_dir: Path,
    config: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    import numpy as np
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    output_dir.mkdir(parents=True, exist_ok=True)
    for stale_name in ("counterfactual_effects.csv", "counterfactual_diagnostics.png"):
        stale_path = output_dir / stale_name
        if stale_path.exists():
            if not stale_path.is_file():
                raise PipelineInputError("数字孪生反事实输出路径不是普通文件：%s" % stale_path)
            stale_path.unlink()
    config = dict(config or {})
    positivity_threshold = float(config.get("positivityThreshold", 0.05) or 0.05)
    max_extreme_propensity_rate = max(
        0.0,
        min(1.0, float(config.get("maxExtremePropensityRate", 0.10) or 0.10)),
    )
    bootstrap_iterations = int(config.get("uncertaintyBootstrap", 1000) or 1000)
    random_seed = int(config.get("randomSeed", 202607) or 202607)

    prepared_clinical, prepared_representation, identity_issue = _prepare_one_to_one_aipw_inputs(
        clinical,
        representation,
    )
    if identity_issue:
        return {
            "status": "not_ready",
            "reason": "patient_identity_contract_invalid",
            "detail": identity_issue,
            "note": "临床表与表示表必须各自每位患者仅一行；未生成反事实数值。",
        }
    source_meta, source_issue = _aipw_source_authority_contract(
        manifest,
        prepared_clinical,
        prepared_representation,
        config,
    )
    if source_issue:
        return {
            "status": "not_ready",
            "reason": "source_contract_invalid",
            "detail": source_issue,
            **source_meta,
            "note": "AIPW 的治疗与结局权威字段必须唯一来自 Clinic；表示表不得承载这些字段。",
        }
    overlapping_columns = _overlapping_aipw_columns(
        prepared_clinical,
        prepared_representation,
    )
    if overlapping_columns:
        return {
            "status": "not_ready",
            "reason": "patient_identity_contract_invalid",
            "detail": "clinical_and_representation_columns_overlap",
            "overlappingColumns": overlapping_columns,
            **source_meta,
            "note": "临床表与表示表除患者 ID 外不得包含同名字段；未生成反事实数值。",
        }
    clinical_ids = set(prepared_clinical[ID_COLUMN].astype(str).tolist())
    representation_ids = set(prepared_representation[ID_COLUMN].astype(str).tolist())
    matched_ids = clinical_ids & representation_ids
    cohort_meta = {
        **source_meta,
        "clinicalPatientCount": int(len(clinical_ids)),
        "representationPatientCount": int(len(representation_ids)),
        "matchedPatientCount": int(len(matched_ids)),
        "unmatchedClinicalCount": int(len(clinical_ids - representation_ids)),
        "unmatchedRepresentationCount": int(len(representation_ids - clinical_ids)),
        "patientCohortContract": "exact_id_set",
    }
    if clinical_ids != representation_ids:
        return {
            "status": "not_ready",
            "reason": "patient_cohort_contract_invalid",
            "detail": "clinical_and_representation_patient_sets_differ",
            **cohort_meta,
            "note": "AIPW 要求临床表与表示表绑定同一完整患者集合；禁止静默 inner join 改变目标队列。",
        }
    try:
        merged = prepared_clinical.merge(
            prepared_representation,
            on=ID_COLUMN,
            how="inner",
            validate="one_to_one",
        )
    except (KeyError, ValueError) as exc:
        return {
            "status": "not_ready",
            "reason": "patient_identity_contract_invalid",
            "detail": str(exc),
            "note": "临床表与表示表未通过一对一患者绑定；未生成反事实数值。",
        }
    if merged.empty:
        return {
            "status": "not_ready",
            "reason": "patient_identity_contract_invalid",
            "detail": "clinical_and_representation_have_no_matching_patient_ids",
        }
    try:
        treatment_column, treatment_encoded, treatment_meta = resolve_treatment_contract(
            merged,
            config,
        )
    except PipelineInputError as exc:
        return {
            "status": "not_ready",
            "reason": "treatment_contract_invalid",
            "detail": str(exc),
            "requiredAliases": TREATMENT_ALIASES,
            "note": "治疗组/参照组方向未被显式且唯一地绑定，因此没有生成反事实数值。",
        }
    task_id = str(manifest.get("taskId", "survival"))
    outcome_meta: Dict[str, object] = dict(cohort_meta)
    valid_treatment = treatment_encoded.notna()
    if task_id == "survival":
        # A binary event-by-landmark shortcut would exclude cases censored
        # before a full-cohort-derived horizon and then treat the remaining
        # labels as uncensored outcomes.  That is not a censoring-aware causal
        # estimand.  Until a predeclared horizon plus fold-local IPCW nuisance
        # contract is implemented, survival AIPW must fail closed rather than
        # publish a biased risk-difference estimate.
        try:
            time_column, event_column = resolve_manifest_survival_columns(
                manifest,
                available_columns=merged.columns,
            )
            coerce_positive_survival_times(merged[time_column], time_column)
            coerce_binary_event_values(merged[event_column], event_column)
        except PipelineInputError as exc:
            return {
                "status": "not_ready",
                "reason": "survival_outcome_contract_invalid",
                "detail": str(exc),
                "treatmentColumn": treatment_column,
                **treatment_meta,
            }
        return {
            "status": "not_ready",
            "reason": "survival_censoring_aware_aipw_not_implemented",
            "treatmentColumn": treatment_column,
            **treatment_meta,
            "timeColumn": time_column,
            "eventColumn": event_column,
            "excludedEndpointColumns": causal_endpoint_columns(manifest, merged),
            "l4MaturityEligible": False,
            "note": (
                "生存反事实效应需要预先锁定 horizon，并在每个 nuisance 训练折拟合删失分布/IPCW；"
                "当前实现不以 complete-case landmark 二分类替代该估计，因此未生成效应数值。"
            ),
        }
    if task_id == "classification":
        outcome_column = _classification_target(manifest, merged)
        if not outcome_column:
            return {"status": "not_ready", "reason": "classification_outcome_not_binary", "treatmentColumn": treatment_column}
        outcome_raw = merged[outcome_column]
        valid_outcome = outcome_raw.notna() & (outcome_raw.astype(str).str.strip() != "")
        valid = valid_treatment & valid_outcome
        filtered_treatment = treatment_encoded.loc[valid]
        merged = merged.loc[valid].reset_index(drop=True)
        if merged.empty:
            return {
                "status": "not_ready",
                "reason": "no_complete_treatment_outcome_cases",
                "treatmentColumn": treatment_column,
                "outcomeColumn": outcome_column,
            }
        try:
            outcome, classification_outcome_meta = _classification_binary_outcome(
                manifest,
                merged,
                outcome_column,
            )
        except PipelineInputError as exc:
            return {
                "status": "not_ready",
                "reason": "classification_positive_class_contract_invalid",
                "detail": str(exc),
                "treatmentColumn": treatment_column,
                "outcomeColumn": outcome_column,
            }
        outcome_meta.update(classification_outcome_meta)
        outcome_meta["missingOutcomesExcluded"] = int((~valid_outcome).sum())
    else:
        outcome, valid_outcome, outcome_meta = _survival_binary_outcome(manifest, merged)
        if outcome is None or valid_outcome is None:
            return {"status": "not_ready", "reason": outcome_meta.get("status", "survival_outcome_unavailable"), "treatmentColumn": treatment_column}
        outcome_meta["outcomeStatus"] = str(outcome_meta.pop("status", "ready") or "ready")
        valid = valid_treatment & valid_outcome
        filtered_outcome = outcome.loc[valid]
        filtered_treatment = treatment_encoded.loc[valid]
        merged = merged.loc[valid].reset_index(drop=True)
        outcome = pd.Series(filtered_outcome.values, index=merged.index, dtype=float)
        outcome_meta["missingOutcomesExcluded"] = int((~valid_outcome).sum())
        if merged.empty:
            return {
                "status": "not_ready",
                "reason": "no_complete_treatment_outcome_cases",
                "treatmentColumn": treatment_column,
            }
    outcome = outcome.astype(int)
    treatment = filtered_treatment.astype(int).to_numpy()
    if len(set(treatment.tolist())) != 2 or len(set(outcome.tolist())) != 2:
        return {"status": "not_ready", "reason": "treatment_or_outcome_has_single_class", "treatmentColumn": treatment_column}
    endpoint_exclusions = causal_endpoint_columns(manifest, merged)
    outcome_meta["excludedEndpointColumns"] = endpoint_exclusions
    excluded = causal_covariate_exclusions(manifest, merged, treatment_column)
    outcome_meta["excludedCovariateColumns"] = excluded
    try:
        feature_candidates, pretreatment_meta = _declared_pretreatment_covariates(
            merged,
            config,
            excluded,
        )
    except PipelineInputError as exc:
        return {
            "status": "not_ready",
            "reason": "pretreatment_covariate_contract_invalid",
            "detail": str(exc),
            "samples": int(len(merged)),
            "features": 0,
            "nuisancePreprocessing": "outer_training_fold",
            **outcome_meta,
        }
    outcome_meta.update(pretreatment_meta)
    if len(feature_candidates) < 20:
        return {
            "status": "not_ready",
            "reason": "insufficient_confounders_or_samples",
            "samples": int(len(feature_candidates)),
            "features": 0,
            "nuisancePreprocessing": "outer_training_fold",
            **outcome_meta,
        }
    counts = np.bincount(treatment)
    folds = min(5, int(counts.min()))
    if folds < 2:
        return {"status": "not_ready", "reason": "insufficient_treatment_overlap"}
    propensity = np.zeros(len(merged), dtype=float)
    mu0 = np.zeros(len(merged), dtype=float)
    mu1 = np.zeros(len(merged), dtype=float)
    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=random_seed)
    fold_feature_schemas: List[Dict[str, object]] = []

    def outcome_prediction(X_train, y_train, X_test):
        if len(set(y_train.tolist())) < 2:
            return np.repeat(float(np.mean(y_train)), len(X_test))
        model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000))
        model.fit(X_train, y_train)
        return model.predict_proba(X_test)[:, 1]

    for fold_index, (train_index, test_index) in enumerate(
        splitter.split(feature_candidates, treatment),
        1,
    ):
        fold_schema = _fit_causal_fold_schema(feature_candidates.iloc[train_index])
        fold_record = {
            "fold": int(fold_index),
            "trainingSamples": int(len(train_index)),
            "testSamples": int(len(test_index)),
            **fold_schema,
        }
        fold_feature_schemas.append(fold_record)
        if int(fold_schema["sourceFeatureCount"]) < 2:
            return {
                "status": "not_ready",
                "reason": "insufficient_confounders_or_samples",
                "detail": "outer_training_fold_has_fewer_than_two_confounder_features",
                "samples": int(len(feature_candidates)),
                "features": int(fold_schema["sourceFeatureCount"]),
                "failedFold": int(fold_index),
                "nuisancePreprocessing": "outer_training_fold",
                "foldFeatureSchemas": fold_feature_schemas,
                **outcome_meta,
            }
        train_features = _apply_causal_fold_schema(
            feature_candidates.iloc[train_index],
            fold_schema,
        )
        test_features = _apply_causal_fold_schema(
            feature_candidates.iloc[test_index],
            fold_schema,
        )
        propensity_model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000))
        propensity_model.fit(train_features, treatment[train_index])
        propensity[test_index] = propensity_model.predict_proba(test_features)[:, 1]
        train_treatment = treatment[train_index]
        train_outcome = outcome.values[train_index]
        mu0[test_index] = outcome_prediction(
            train_features.iloc[train_treatment == 0],
            train_outcome[train_treatment == 0],
            test_features,
        )
        mu1[test_index] = outcome_prediction(
            train_features.iloc[train_treatment == 1],
            train_outcome[train_treatment == 1],
            test_features,
        )
    fold_source_counts = [
        int(record["sourceFeatureCount"]) for record in fold_feature_schemas
    ]
    fold_encoded_counts = [
        int(record["encodedFeatureCount"]) for record in fold_feature_schemas
    ]
    positivity_extreme = (propensity < positivity_threshold) | (propensity > 1.0 - positivity_threshold)
    extreme_propensity_rate = float(positivity_extreme.mean())
    control_propensity = propensity[treatment == 0]
    treated_propensity = propensity[treatment == 1]
    common_support_lower = float(max(control_propensity.min(), treated_propensity.min()))
    common_support_upper = float(min(control_propensity.max(), treated_propensity.max()))
    has_common_support = common_support_upper > common_support_lower
    if extreme_propensity_rate > max_extreme_propensity_rate or not has_common_support:
        return {
            "status": "not_ready",
            "reason": "severe_positivity_violation",
            "treatmentColumn": treatment_column,
            **treatment_meta,
            **outcome_meta,
            "samples": int(len(merged)),
            "features": int(min(fold_source_counts)),
            "folds": int(folds),
            "nuisancePreprocessing": "outer_training_fold",
            "foldFeatureSchemas": fold_feature_schemas,
            "foldFeatureCounts": fold_source_counts,
            "foldEncodedFeatureCounts": fold_encoded_counts,
            "extremePropensityRate": extreme_propensity_rate,
            "maximumExtremePropensityRate": max_extreme_propensity_rate,
            "positivityThreshold": positivity_threshold,
            "propensityRange": [float(propensity.min()), float(propensity.max())],
            "commonSupport": [common_support_lower, common_support_upper],
            "l4MaturityEligible": False,
            "note": "倾向得分出现严重 positivity/共同支持违背，未生成 AIPW 效应数值或个体结果文件。",
        }
    clipping_threshold = max(0.005, min(0.10, positivity_threshold / 2.0))
    clipped = np.clip(propensity, clipping_threshold, 1.0 - clipping_threshold)
    y_values = outcome.values.astype(float)
    treatment_values = treatment.astype(float)
    pseudo = mu1 - mu0 + treatment_values * (y_values - mu1) / clipped - (1.0 - treatment_values) * (y_values - mu0) / (1.0 - clipped)
    effect = mu1 - mu0
    ate = float(np.mean(pseudo))
    rng = np.random.RandomState(random_seed)
    bootstrap = [
        float(np.mean(pseudo[rng.randint(0, len(pseudo), len(pseudo))]))
        for _ in range(bootstrap_iterations)
    ]
    result_table = pd.DataFrame(
        {
            ID_COLUMN: merged[ID_COLUMN],
            "treatment": treatment,
            "treatmentClass": merged[treatment_column].astype(str),
            "outcome": y_values,
            "propensity": propensity,
            "predictedOutcomeControl": mu0,
            "predictedOutcomeTreated": mu1,
            "individualEffectModel": effect,
            "aipwPseudoOutcome": pseudo,
        }
    )
    if task_id == "classification":
        result_table["outcomeTargetClass"] = str(outcome_meta["outcomeTargetClass"])
        result_table["outcomeTargetClassSource"] = str(outcome_meta["outcomeTargetClassSource"])
        result_table["positiveClassSource"] = str(outcome_meta["positiveClassSource"])
    result_path = output_dir / "counterfactual_effects.csv"
    result_table.to_csv(result_path, index=False, encoding="utf-8-sig")
    plt = import_plotting()
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.2), dpi=180)
    axes[0].hist(propensity[treatment == 0], bins=15, alpha=0.7, color="#547B89", label=str(treatment_meta["referenceClass"]))
    axes[0].hist(propensity[treatment == 1], bins=15, alpha=0.7, color="#B66E75", label=str(treatment_meta["treatedClass"]))
    axes[0].set_title("Propensity overlap")
    axes[0].set_xlabel("P(treatment=1 | X)")
    axes[0].legend(frameon=False)
    ordered = np.sort(effect)
    axes[1].plot(range(len(ordered)), ordered, color="#6C8E7C", linewidth=2)
    axes[1].axhline(0, color="#999", linestyle="--", linewidth=1)
    axes[1].set_title("Model-based individual effect")
    axes[1].set_xlabel("Patients ordered by effect")
    axes[1].set_ylabel("Risk difference")
    fig.tight_layout()
    figure_path = output_dir / "counterfactual_diagnostics.png"
    fig.savefig(figure_path, bbox_inches="tight")
    plt.close(fig)
    return {
        "status": "completed_observational",
        "estimator": "cross_fitted_aipw",
        **treatment_meta,
        **outcome_meta,
        "samples": int(len(result_table)),
        "features": int(min(fold_source_counts)),
        "folds": int(folds),
        "nuisancePreprocessing": "outer_training_fold",
        "foldFeatureSchemas": fold_feature_schemas,
        "foldFeatureCounts": fold_source_counts,
        "foldEncodedFeatureCounts": fold_encoded_counts,
        "ate": ate,
        "effectScale": "probability_risk_difference",
        "effectContrast": "treatedClass minus referenceClass",
        "propensityDefinition": "P(A=treatedClass | X)",
        "outcomeNuisanceDefinition": "E[Y | A, X]",
        "nuisanceClassWeight": None,
        "lower95": float(np.percentile(bootstrap, 2.5)),
        "upper95": float(np.percentile(bootstrap, 97.5)),
        "extremePropensityRate": float(positivity_extreme.mean()),
        "maximumExtremePropensityRate": max_extreme_propensity_rate,
        "positivityThreshold": positivity_threshold,
        "propensityRange": [float(propensity.min()), float(propensity.max())],
        "commonSupport": [common_support_lower, common_support_upper],
        "reliabilityStatus": "minimum_positivity_diagnostics_passed",
        "l4MaturityEligible": False,
        "bootstrapIterations": bootstrap_iterations,
        "resultPath": str(result_path),
        "figurePath": str(figure_path),
        "note": (
            "该估计通过最低 positivity 诊断，但仍依赖无未测混杂、可交换性与一致性等不可验证假设；"
            "普通 AIPW 观察性估计不会自动授予 L4，也不是临床疗效承诺。"
        ),
    }


def counterfactual_supports_l4(counterfactual: Dict[str, object]) -> bool:
    """Only an explicitly qualified causal package may unlock L4 maturity."""

    return bool(
        str(counterfactual.get("status", "")) == "completed_observational"
        and str(counterfactual.get("reliabilityStatus", "")) == "formal_l4_evidence_complete"
        and counterfactual.get("l4MaturityEligible") is True
    )


def run_digital_twin_analysis(
    manifest: Dict[str, object],
    clinical: pd.DataFrame,
    feature_table: pd.DataFrame,
    protocol_config: Dict[str, object],
    output_dir: Path,
    longitudinal_backtest: Optional[pd.DataFrame] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    protocol = protocol_config.get("protocol", {}) if isinstance(protocol_config.get("protocol", {}), dict) else {}
    twin_config = protocol.get("digitalTwin", {}) if isinstance(protocol.get("digitalTwin", {}), dict) else {}
    modules = [str(item) for item in twin_config.get("modules", ["missing_aware_fusion", "patient_similarity"])]
    minimum_modalities = int(twin_config.get("minimumModalities", 1) or 1)
    if progress_callback:
        progress_callback(0, 6, "构建缺失感知表示")
    representation, missingness, representation_meta = build_missing_aware_representation(
        feature_table,
        minimum_modalities=minimum_modalities,
    )
    representation_path = output_dir / "missing_aware_representation.csv"
    missingness_path = output_dir / "modality_missingness.csv"
    representation.to_csv(representation_path, index=False, encoding="utf-8-sig")
    missingness.to_csv(missingness_path, index=False, encoding="utf-8-sig")
    missingness_figure = output_dir / "modality_completeness.png"
    plot_missingness(missingness, missingness_figure)
    if progress_callback:
        progress_callback(1, 6, "缺失图谱已生成")
    edges, nodes = build_similarity_network(representation, int(twin_config.get("neighbors", 8) or 8))
    edges_path = output_dir / "patient_similarity_edges.csv"
    nodes_path = output_dir / "patient_similarity_nodes.csv"
    edges.to_csv(edges_path, index=False, encoding="utf-8-sig")
    nodes.to_csv(nodes_path, index=False, encoding="utf-8-sig")
    network_figure = output_dir / "patient_similarity_network.png"
    plot_similarity_network(edges, nodes, network_figure)
    if progress_callback:
        progress_callback(2, 6, "患者相似网络已生成")
    trajectory = trajectory_summary(feature_table, output_dir) if "longitudinal_trajectory" in modules else {"status": "not_requested"}
    if progress_callback:
        progress_callback(3, 6, "纵向轨迹模块已检查")
    individual_calibration = (
        individual_calibration_backtest(longitudinal_backtest, output_dir, config=twin_config)
        if "individual_calibration_backtest" in modules
        else {"status": "not_requested"}
    )
    if progress_callback:
        progress_callback(4, 6, "个体校准模块已检查")
    counterfactual = (
        cross_fitted_aipw(manifest, clinical, feature_table, output_dir, config=twin_config)
        if "counterfactual_aipw" in modules
        else {"status": "not_requested"}
    )
    if progress_callback:
        progress_callback(5, 6, "反事实模块已检查")
    requested_maturity = str(twin_config.get("maturityLevel", "L1") or "L1")
    achieved_maturity = "L1"
    if str(trajectory.get("status", "")) == "completed":
        achieved_maturity = "L2"
    if achieved_maturity == "L2" and str(individual_calibration.get("status", "")) == "completed":
        achieved_maturity = "L3"
    if achieved_maturity == "L3" and counterfactual_supports_l4(counterfactual):
        achieved_maturity = "L4"
    maturity_path = output_dir / "twin_maturity.json"
    write_json(
        maturity_path,
        {
            "schema": "huangsir.radiomics.digital_twin_maturity.v1",
            "requestedMaturityLevel": requested_maturity,
            "achievedMaturityLevel": achieved_maturity,
            "moduleStatus": {
                "trajectory": str(trajectory.get("status", "not_requested")),
                "individualCalibration": str(individual_calibration.get("status", "not_requested")),
                "counterfactual": str(counterfactual.get("status", "not_requested")),
            },
            "rule": (
                "A higher maturity level is never granted when a prerequisite module is not completed; "
                "ordinary observational AIPW does not automatically qualify as formal L4 evidence."
            ),
        },
    )
    summary = {
        "schema": "huangsir.radiomics.digital_twin_analysis.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "protocolId": protocol_config.get("protocolId", ""),
        "modules": modules,
        "requestedMaturityLevel": requested_maturity,
        "achievedMaturityLevel": achieved_maturity,
        "maturityLevel": achieved_maturity,
        "samples": int(len(representation)),
        "representation": representation_meta,
        "similarityEdges": int(len(edges)),
        "trajectory": trajectory,
        "individualCalibration": individual_calibration,
        "counterfactual": counterfactual,
        "representationPath": str(representation_path),
        "missingnessPath": str(missingness_path),
        "missingnessFigurePath": str(missingness_figure),
        "similarityEdgesPath": str(edges_path),
        "similarityNodesPath": str(nodes_path),
        "similarityFigurePath": str(network_figure),
        "maturityPath": str(maturity_path),
    }
    write_json(output_dir / "digital_twin_analysis_summary.json", summary)
    if progress_callback:
        progress_callback(6, 6, "数字孪生分析摘要已写入")
    return summary
