from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

from medradiomics.pipeline.core.queue_match import ID_COLUMN, PipelineInputError


PATHOLOGY_RESULT_FIGURE_FILES = {
    "pathologyMilAttentionPath": "pathology_mil_attention_atlas.png",
    "pathologyTopPatchPath": "pathology_top_patch_gallery.png",
    "pathologyEmbeddingPath": "pathology_embedding.png",
    "pathologyLassoPath": "pathology_lasso_path.png",
    "pathologyClusterHeatmapPath": "pathology_feature_cluster_heatmap.png",
    "pathologyTmeSpatialPath": "pathology_tme_spatial_atlas.png",
    "pathologyScoreDistributionPath": "pathology_score_distribution.png",
    "pathologyScoreWaterfallPath": "pathology_score_waterfall.png",
    "modelComparisonPath": "model_comparison.png",
    "modelComparisonCalibrationPath": "model_comparison_calibration.png",
    "modelComparisonDcaPath": "model_comparison_dca.png",
    "nomogramPath": "nomogram.png",
}


def _write_json(path: Path, payload: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(dict(payload), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _array_sha256(values) -> str:
    import numpy as np

    array = np.ascontiguousarray(values)
    digest = hashlib.sha256()
    digest.update(str(array.dtype).encode("ascii"))
    digest.update(json.dumps(list(array.shape), separators=(",", ":")).encode("ascii"))
    digest.update(array.tobytes(order="C"))
    return digest.hexdigest()


def _provenance_sha256(payload: Mapping[str, object]) -> str:
    serialized = json.dumps(
        dict(payload),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _case_key(patient_id: object) -> str:
    return "case_" + hashlib.sha256(str(patient_id).encode("utf-8")).hexdigest()[:10]


def _relative(path: Path, output_dir: Path) -> str:
    try:
        return path.resolve().relative_to(output_dir.resolve()).as_posix()
    except ValueError:
        return ""


def _source(path: Path, output_dir: Path) -> Dict[str, object]:
    return {
        "path": str(path),
        "relativePath": _relative(path, output_dir),
        "sha256": _sha256(path) if path.is_file() else "",
    }


def _generated_figure(
    path: Path,
    output_dir: Path,
    sources: Sequence[Path],
    source_data: Optional[Path] = None,
    **extra: object,
) -> Dict[str, object]:
    payload: Dict[str, object] = {
        "status": "generated",
        "path": str(path),
        "relativePath": _relative(path, output_dir),
        "sha256": _sha256(path),
        "sources": [_source(value, output_dir) for value in sources if value.is_file()],
        "sourceDataPath": str(source_data) if source_data and source_data.is_file() else "",
        "sourceDataSha256": _sha256(source_data) if source_data and source_data.is_file() else "",
    }
    payload.update(extra)
    return payload


def _unavailable(
    path: Path,
    reason_code: str,
    reason: str,
    **extra: object,
) -> Dict[str, object]:
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass
    payload: Dict[str, object] = {
        "status": "unavailable_with_reason",
        "path": "",
        "relativePath": "",
        "sha256": "",
        "sources": [],
        "sourceDataPath": "",
        "reasonCode": reason_code,
        "reason": reason,
    }
    payload.update(extra)
    return payload


def _numeric_pathology_matrix(table: pd.DataFrame) -> pd.DataFrame:
    columns = [str(column) for column in table.columns if str(column).startswith("he__")]
    if not columns:
        raise PipelineInputError("融合表中没有 he__ 病理特征。")
    numeric = table[columns].apply(pd.to_numeric, errors="coerce")
    numeric = numeric.loc[:, numeric.notna().any(axis=0)]
    if numeric.shape[1] < 2:
        raise PipelineInputError("可用病理特征少于 2 维。")
    return numeric


def _classification_target(
    table: pd.DataFrame,
    analysis_summary: Mapping[str, object],
) -> Tuple[pd.Series, object, object]:
    target_column = str(
        analysis_summary.get("targetColumn", "")
        or analysis_summary.get("target", "")
        or ""
    )
    positive_class = analysis_summary.get("positiveClass")
    if not target_column or target_column not in table.columns:
        raise PipelineInputError("病理结果包缺少已锁定的分类结局列。")
    labels = table[target_column]
    valid = labels.notna() & labels.astype(str).str.strip().ne("")
    if not bool(valid.all()):
        raise PipelineInputError(
            "病理结果分析病例仍包含缺失分类结局；拒绝把未标注病例映射为负类。"
        )
    classes = [value for value in pd.unique(labels.dropna())]
    if len(classes) != 2 or positive_class is None:
        raise PipelineInputError("MIL、Path-score 与病理 LASSO 当前要求锁定正类的二分类任务。")
    negative_candidates = [value for value in classes if str(value) != str(positive_class)]
    if not negative_candidates:
        raise PipelineInputError("无法确定二分类负类。")
    y = labels.map(lambda value: 1 if str(value) == str(positive_class) else 0).astype(int)
    return y, positive_class, negative_candidates[0]


def _validated_oof_predictions(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise PipelineInputError("缺少当前运行的多模型 OOF 预测表。")
    try:
        predictions = pd.read_csv(path, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.ParserError) as exc:
        raise PipelineInputError("多模型 OOF 预测表不可读取。") from exc
    required = {
        ID_COLUMN,
        "model",
        "split",
        "fold",
        "target",
        "targetBinary",
        "score",
        "predictionSource",
        "validationMode",
    }
    if not required.issubset(predictions.columns):
        raise PipelineInputError("多模型 OOF 预测表缺少病例、折或结局绑定字段。")
    if predictions.empty:
        raise PipelineInputError("多模型 OOF 预测表为空。")
    if not predictions["split"].astype(str).str.casefold().eq("oof").all():
        raise PipelineInputError("多模型比较混入非 OOF 预测。")
    if not predictions["predictionSource"].astype(str).eq("out_of_fold_only").all():
        raise PipelineInputError("多模型比较预测来源不是严格 out_of_fold_only。")
    scores = pd.to_numeric(predictions["score"], errors="coerce")
    target_binary = pd.to_numeric(predictions["targetBinary"], errors="coerce")
    if (
        scores.isna().any()
        or not scores.between(0.0, 1.0, inclusive="both").all()
        or target_binary.isna().any()
        or not target_binary.isin({0, 1}).all()
        or predictions["target"].isna().any()
        or predictions["target"].astype(str).str.strip().eq("").any()
        or predictions["fold"].astype(str).str.strip().eq("").any()
        or int(predictions["validationMode"].astype(str).nunique(dropna=False)) != 1
    ):
        raise PipelineInputError("多模型 OOF 预测包含无效分数、结局、折或验证模式。")
    predictions[ID_COLUMN] = predictions[ID_COLUMN].astype(str)
    predictions["model"] = predictions["model"].astype(str)
    if predictions.duplicated([ID_COLUMN, "model"]).any():
        raise PipelineInputError("多模型 OOF 预测存在重复病例/模型记录。")
    required_models = {"Clinical", "Pathology", "Fusion"}
    if not required_models.issubset(set(predictions["model"])):
        raise PipelineInputError("临床 + 病理比较缺少 Clinical/Pathology/Fusion OOF 分支。")
    expected_ids: Optional[set] = None
    for _model, subset in predictions.groupby("model"):
        model_ids = set(subset[ID_COLUMN])
        if expected_ids is None:
            expected_ids = model_ids
        elif model_ids != expected_ids:
            raise PipelineInputError("多模型 OOF 分支使用了不同病例集合。")
    for _patient_id, subset in predictions.groupby(ID_COLUMN):
        for column in ("fold", "target", "targetBinary", "validationMode"):
            if int(subset[column].astype(str).nunique(dropna=False)) != 1:
                raise PipelineInputError("同一病例在多模型 OOF 证据中的折或结局不一致。")
    return predictions


def _bind_classification_oof_cases(
    table: pd.DataFrame,
    analysis_summary: Mapping[str, object],
    analysis_dir: Path,
) -> pd.DataFrame:
    if ID_COLUMN not in table.columns:
        raise PipelineInputError("病理结果分析表缺少 ID。")
    candidate = table.copy()
    candidate[ID_COLUMN] = candidate[ID_COLUMN].astype(str)
    if candidate[ID_COLUMN].duplicated().any():
        raise PipelineInputError("病理结果分析表存在重复病例 ID。")
    predictions = _validated_oof_predictions(
        analysis_dir / "model_comparison_predictions.csv"
    )
    pathology = predictions[predictions["model"] == "Pathology"].copy()
    ordered_ids = pathology[ID_COLUMN].astype(str).tolist()
    if not set(ordered_ids).issubset(set(candidate[ID_COLUMN])):
        raise PipelineInputError("OOF 病理预测包含当前融合表之外的病例。")
    bound = candidate.set_index(ID_COLUMN, drop=False).loc[ordered_ids].reset_index(
        drop=True
    )
    target_column = str(
        analysis_summary.get("targetColumn", "")
        or analysis_summary.get("target", "")
        or ""
    )
    if not target_column or target_column not in bound.columns:
        raise PipelineInputError("病理结果包缺少已锁定的分类结局列。")
    valid = bound[target_column].notna() & bound[target_column].astype(str).str.strip().ne("")
    if not bool(valid.all()):
        raise PipelineInputError(
            "OOF 病理病例中存在缺失分类结局；拒绝把未标注病例映射为负类。"
        )
    expected_targets = pathology.set_index(ID_COLUMN).loc[ordered_ids, "target"].astype(str)
    observed_targets = bound.set_index(ID_COLUMN).loc[ordered_ids, target_column].astype(str)
    if not observed_targets.equals(expected_targets):
        raise PipelineInputError("融合表结局与同一病例的 OOF 结局证据不一致。")
    positive_class = analysis_summary.get("positiveClass")
    if positive_class is None:
        raise PipelineInputError("病理 OOF 病例缺少已锁定正类。")
    expected_binary = observed_targets.map(
        lambda value: 1 if str(value) == str(positive_class) else 0
    ).astype(int)
    declared_binary = pd.to_numeric(
        pathology.set_index(ID_COLUMN).loc[ordered_ids, "targetBinary"],
        errors="coerce",
    )
    if declared_binary.isna().any() or not expected_binary.equals(
        declared_binary.astype(int)
    ):
        raise PipelineInputError("融合表结局与 OOF 正类编码不一致。")
    declared_samples = analysis_summary.get("samples")
    if declared_samples is not None and int(declared_samples) != len(bound):
        raise PipelineInputError("病理 OOF 病例数与主分析实际病例数不一致。")
    return bound


def _plot_embedding(
    table: pd.DataFrame,
    matrix: pd.DataFrame,
    y: pd.Series,
    positive_class: object,
    negative_class: object,
    output_dir: Path,
    analysis_dir: Path,
    colors: Sequence[str],
) -> Dict[str, object]:
    import numpy as np
    from sklearn.decomposition import PCA
    from sklearn.impute import SimpleImputer
    from sklearn.manifold import TSNE
    from sklearn.preprocessing import StandardScaler

    figure_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["pathologyEmbeddingPath"]
    coordinate_path = analysis_dir / "pathology_embedding_coordinates.csv"
    if len(matrix) < 5:
        return _unavailable(
            figure_path,
            "insufficient_patients_for_embedding",
            "t-SNE 至少需要 5 名患者；当前样本不足。",
        )
    values = SimpleImputer(strategy="median").fit_transform(matrix)
    values = StandardScaler().fit_transform(values)
    components = min(30, values.shape[1], max(2, values.shape[0] - 1))
    reduced = PCA(n_components=components, random_state=2026).fit_transform(values)
    method = "t-SNE"
    try:
        import umap  # type: ignore

        projection = umap.UMAP(
            n_components=2,
            n_neighbors=min(15, max(2, len(matrix) - 1)),
            min_dist=0.15,
            metric="euclidean",
            random_state=2026,
        ).fit_transform(reduced)
        method = "UMAP"
    except (ImportError, AttributeError, TypeError, ValueError):
        perplexity = min(30.0, max(2.0, float(len(matrix) - 1) / 3.0))
        projection = TSNE(
            n_components=2,
            perplexity=perplexity,
            init="pca",
            learning_rate=200.0,
            n_iter=1000,
            random_state=2026,
            method="barnes_hut",
        ).fit_transform(reduced)

    coordinates = pd.DataFrame(
        {
            "ID": table[ID_COLUMN].astype(str).tolist(),
            "caseKey": [_case_key(value) for value in table[ID_COLUMN]],
            "embedding1": projection[:, 0],
            "embedding2": projection[:, 1],
            "targetBinary": y.astype(int).tolist(),
            "target": [positive_class if int(value) else negative_class for value in y],
            "method": method,
            "randomSeed": 2026,
        }
    )
    coordinates.to_csv(coordinate_path, index=False, encoding="utf-8-sig")

    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(3.55, 3.15), dpi=300)
    palette = {0: colors[1 % len(colors)], 1: colors[0]}
    for value, label in ((0, str(negative_class)), (1, str(positive_class))):
        subset = coordinates[coordinates["targetBinary"] == value]
        ax.scatter(
            subset["embedding1"],
            subset["embedding2"],
            s=22,
            alpha=0.82,
            color=palette[value],
            edgecolors="white",
            linewidths=0.35,
            label=label,
        )
    ax.set_xlabel("%s 1" % method)
    ax.set_ylabel("%s 2" % method)
    ax.set_title("Pathology feature embedding", loc="left")
    ax.legend(frameon=False, title="Class")
    fig.tight_layout()
    fig.savefig(figure_path, bbox_inches="tight")
    plt.close(fig)
    fusion_path = output_dir / "fusion_table.csv"
    return _generated_figure(
        figure_path,
        output_dir,
        [fusion_path],
        coordinate_path,
        method=method,
        randomSeed=2026,
        preserveSourcePixels=False,
    )


def _plot_lasso_and_cluster(
    table: pd.DataFrame,
    matrix: pd.DataFrame,
    y: pd.Series,
    output_dir: Path,
    analysis_dir: Path,
    colors: Sequence[str],
) -> Tuple[Dict[str, object], Dict[str, object]]:
    import numpy as np
    from scipy.cluster.hierarchy import leaves_list, linkage
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold, cross_val_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    lasso_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["pathologyLassoPath"]
    heatmap_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["pathologyClusterHeatmapPath"]
    selected_path = analysis_dir / "pathology_selected_features.csv"
    source_path = output_dir / "he_features.csv"
    minimum_class = int(y.value_counts().min())
    if len(matrix) < 8 or minimum_class < 3:
        reason = "病理专属 LASSO 至少需要 8 名患者且每类至少 3 例。"
        return (
            _unavailable(lasso_path, "insufficient_patients_for_pathology_lasso", reason),
            _unavailable(heatmap_path, "insufficient_patients_for_pathology_heatmap", reason),
        )

    preferred = [
        column
        for column in matrix.columns
        if any(token in str(column).lower() for token in ("pathomics", "cellular", "nuclei", "gland", "tme"))
    ]
    feature_columns = preferred or list(matrix.columns)
    candidate = matrix[feature_columns]
    variances = candidate.var(axis=0, skipna=True).fillna(0.0).sort_values(ascending=False)
    feature_columns = [str(value) for value in variances.head(80).index if float(variances[value]) > 0]
    if len(feature_columns) < 2:
        reason = "病理特征去除常数列后少于 2 维。"
        return (
            _unavailable(lasso_path, "insufficient_variable_pathology_features", reason),
            _unavailable(heatmap_path, "insufficient_variable_pathology_features", reason),
        )

    raw = candidate[feature_columns]
    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    transformed = scaler.fit_transform(imputer.fit_transform(raw))
    cs = np.logspace(-3, 2, 18)
    fold_count = min(5, minimum_class)
    splits = list(
        StratifiedKFold(n_splits=fold_count, shuffle=True, random_state=2026).split(raw, y)
    )
    cv_means: List[float] = []
    cv_stds: List[float] = []
    coefficient_rows = []
    for c_value in cs:
        pipeline = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scale", StandardScaler()),
                (
                    "model",
                    LogisticRegression(
                        penalty="l1",
                        solver="liblinear",
                        C=float(c_value),
                        class_weight="balanced",
                        max_iter=4000,
                        random_state=2026,
                    ),
                ),
            ]
        )
        scores = cross_val_score(pipeline, raw, y, cv=splits, scoring="roc_auc", n_jobs=1)
        cv_means.append(float(np.mean(scores)))
        cv_stds.append(float(np.std(scores)))
        fitted = LogisticRegression(
            penalty="l1",
            solver="liblinear",
            C=float(c_value),
            class_weight="balanced",
            max_iter=4000,
            random_state=2026,
        ).fit(transformed, y)
        coefficient_rows.append(np.asarray(fitted.coef_[0], dtype=float))
    best_index = int(np.argmax(np.asarray(cv_means)))
    best_c = float(cs[best_index])
    final_model = LogisticRegression(
        penalty="l1",
        solver="liblinear",
        C=best_c,
        class_weight="balanced",
        max_iter=4000,
        random_state=2026,
    ).fit(transformed, y)
    coefficients = pd.DataFrame(
        {
            "feature": feature_columns,
            "coefficient": final_model.coef_[0],
            "absoluteCoefficient": np.abs(final_model.coef_[0]),
            "selected": np.abs(final_model.coef_[0]) > 1e-10,
            "bestC": best_c,
            "selectionScope": "full_cohort_after_oof_hyperparameter_estimation",
        }
    ).sort_values("absoluteCoefficient", ascending=False)
    coefficients.to_csv(selected_path, index=False, encoding="utf-8-sig")

    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.15), dpi=300)
    coefficient_matrix = np.asarray(coefficient_rows)
    top_indices = np.argsort(np.max(np.abs(coefficient_matrix), axis=0))[-10:]
    for offset, feature_index in enumerate(top_indices):
        axes[0].plot(
            np.log10(cs),
            coefficient_matrix[:, feature_index],
            linewidth=1.1,
            color=colors[offset % len(colors)],
            label=str(feature_columns[int(feature_index)]).replace("he__", "")[:28],
        )
    axes[0].axvline(math.log10(best_c), color="#222222", linestyle="--", linewidth=0.8)
    axes[0].axhline(0.0, color="#B8B8B3", linewidth=0.7)
    axes[0].set_xlabel("log10(C)")
    axes[0].set_ylabel("Coefficient")
    axes[0].set_title("a  Pathomics LASSO path", loc="left")
    axes[0].legend(frameon=False, fontsize=5.2, loc="best")
    axes[1].plot(np.log10(cs), cv_means, color=colors[0], linewidth=1.5)
    lower = np.asarray(cv_means) - np.asarray(cv_stds)
    upper = np.asarray(cv_means) + np.asarray(cv_stds)
    axes[1].fill_between(np.log10(cs), lower, upper, color=colors[0], alpha=0.16)
    axes[1].axvline(math.log10(best_c), color="#222222", linestyle="--", linewidth=0.8)
    axes[1].set_xlabel("log10(C)")
    axes[1].set_ylabel("OOF AUC")
    axes[1].set_title("b  Cross-validated selection", loc="left")
    fig.tight_layout()
    fig.savefig(lasso_path, bbox_inches="tight")
    plt.close(fig)

    selected_features = coefficients.loc[coefficients["selected"], "feature"].tolist()
    if len(selected_features) < 2:
        selected_features = coefficients.head(min(12, len(coefficients)))["feature"].tolist()
    selected_features = [str(value) for value in selected_features[:24]]
    display_values = transformed[:, [feature_columns.index(value) for value in selected_features]]
    feature_order = list(range(len(selected_features)))
    patient_order = list(range(len(display_values)))
    if len(selected_features) > 2:
        feature_order = leaves_list(linkage(display_values.T, method="average", metric="correlation")).tolist()
    if len(display_values) > 2:
        patient_order = leaves_list(linkage(display_values, method="average", metric="euclidean")).tolist()
    ordered = display_values[np.asarray(patient_order)][:, np.asarray(feature_order)]
    ordered_names = [selected_features[int(index)].replace("he__", "") for index in feature_order]
    fig, ax = plt.subplots(figsize=(7.2, max(3.0, min(5.8, 0.13 * len(ordered) + 1.8))), dpi=300)
    image = ax.imshow(ordered, aspect="auto", cmap="RdBu_r", vmin=-2.5, vmax=2.5)
    ax.set_xticks(range(len(ordered_names)))
    ax.set_xticklabels(ordered_names, rotation=55, ha="right", fontsize=5.5)
    ax.set_yticks([])
    ax.set_ylabel("Patients · hierarchical order")
    ax.set_title("Pathomics feature clustering", loc="left")
    bar = fig.colorbar(image, ax=ax, fraction=0.025, pad=0.015)
    bar.set_label("z score")
    fig.tight_layout()
    fig.savefig(heatmap_path, bbox_inches="tight")
    plt.close(fig)

    lasso_entry = _generated_figure(
        lasso_path,
        output_dir,
        [source_path],
        selected_path,
        bestC=best_c,
        crossValidation="%d-fold stratified" % fold_count,
        preserveSourcePixels=False,
    )
    heatmap_entry = _generated_figure(
        heatmap_path,
        output_dir,
        [source_path, selected_path],
        selected_path,
        clustering="average_linkage",
        preserveSourcePixels=False,
    )
    return lasso_entry, heatmap_entry


def _plot_path_scores(
    output_dir: Path,
    analysis_dir: Path,
    colors: Sequence[str],
) -> Tuple[Dict[str, object], Dict[str, object]]:
    prediction_path = analysis_dir / "model_comparison_predictions.csv"
    distribution_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["pathologyScoreDistributionPath"]
    waterfall_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["pathologyScoreWaterfallPath"]
    score_path = analysis_dir / "pathology_scores.csv"
    try:
        predictions = _validated_oof_predictions(prediction_path)
    except PipelineInputError as exc:
        reason = str(exc)
        return (
            _unavailable(distribution_path, "invalid_pathology_prediction_contract", reason),
            _unavailable(waterfall_path, "invalid_pathology_prediction_contract", reason),
        )
    pathology = predictions[
        predictions["model"].astype(str).eq("Pathology")
    ].copy()
    if pathology.empty or pathology[ID_COLUMN].duplicated().any():
        reason = "Path-score 只允许每名患者一条 OOF 病理单模态分数。"
        return (
            _unavailable(distribution_path, "non_oof_or_duplicate_pathology_scores", reason),
            _unavailable(waterfall_path, "non_oof_or_duplicate_pathology_scores", reason),
        )
    pathology["caseKey"] = pathology[ID_COLUMN].map(_case_key)
    pathology["pathScore"] = pd.to_numeric(pathology["score"], errors="coerce")
    pathology = pathology.dropna(subset=["pathScore"])
    pathology.to_csv(score_path, index=False, encoding="utf-8-sig")
    if pathology.empty:
        reason = "Path-score 均为缺失值。"
        return (
            _unavailable(distribution_path, "missing_pathology_scores", reason),
            _unavailable(waterfall_path, "missing_pathology_scores", reason),
        )

    import matplotlib.pyplot as plt
    import numpy as np

    classes = [str(value) for value in pd.unique(pathology["target"].astype(str))]
    fig, ax = plt.subplots(figsize=(3.55, 3.15), dpi=300)
    grouped = [
        pathology.loc[pathology["target"].astype(str) == value, "pathScore"].astype(float).values
        for value in classes
    ]
    if all(len(values) >= 2 for values in grouped):
        violin = ax.violinplot(grouped, showmeans=False, showmedians=False, showextrema=False)
        for index, body in enumerate(violin["bodies"]):
            body.set_facecolor(colors[index % len(colors)])
            body.set_edgecolor("none")
            body.set_alpha(0.32)
    ax.boxplot(grouped, widths=0.22, showfliers=False, patch_artist=True, boxprops={"facecolor": "white", "edgecolor": "#3B4242"}, medianprops={"color": "#111111"})
    rng = np.random.RandomState(2026)
    for index, values in enumerate(grouped, 1):
        jitter = (rng.rand(len(values)) - 0.5) * 0.14
        ax.scatter(np.full(len(values), index) + jitter, values, s=13, alpha=0.72, color=colors[(index - 1) % len(colors)], linewidths=0)
    ax.set_xticks(range(1, len(classes) + 1))
    ax.set_xticklabels(classes)
    ax.set_ylabel("OOF Path-score")
    ax.set_title("Path-score by class", loc="left")
    fig.tight_layout()
    fig.savefig(distribution_path, bbox_inches="tight")
    plt.close(fig)

    ordered = pathology.sort_values("pathScore").reset_index(drop=True)
    class_palette = {value: colors[index % len(colors)] for index, value in enumerate(classes)}
    fig, ax = plt.subplots(figsize=(7.2, 3.15), dpi=300)
    ax.bar(
        range(len(ordered)),
        ordered["pathScore"].astype(float),
        color=[class_palette[str(value)] for value in ordered["target"]],
        width=0.9,
        linewidth=0,
    )
    ax.axhline(0.5, color="#222222", linestyle="--", linewidth=0.8, label="0.5 reference")
    ax.set_xlabel("Patients ranked by OOF Path-score")
    ax.set_ylabel("Path-score")
    ax.set_xticks([])
    ax.set_title("Path-score waterfall", loc="left")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(waterfall_path, bbox_inches="tight")
    plt.close(fig)
    return (
        _generated_figure(distribution_path, output_dir, [prediction_path], score_path, scoreRole="positive_probability", predictionRole="out_of_fold_only", preserveSourcePixels=False),
        _generated_figure(waterfall_path, output_dir, [prediction_path], score_path, scoreRole="positive_probability", predictionRole="out_of_fold_only", preserveSourcePixels=False),
    )


def _bind_model_comparison_figure(
    key: str,
    output_dir: Path,
    analysis_dir: Path,
) -> Dict[str, object]:
    figure_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES[key]
    prediction_path = analysis_dir / "model_comparison_predictions.csv"
    if key == "modelComparisonPath":
        table_path = analysis_dir / "model_comparison_delong.csv"
        companion_paths = [analysis_dir / "model_comparison.csv", table_path]
    elif key == "modelComparisonCalibrationPath":
        table_path = analysis_dir / "model_comparison_calibration.csv"
        companion_paths = [table_path]
    else:
        table_path = analysis_dir / "model_comparison_dca.csv"
        companion_paths = [table_path]
    required_paths = [figure_path, prediction_path] + companion_paths
    if not all(path.is_file() for path in required_paths):
        return _unavailable(
            figure_path,
            "missing_oof_model_comparison_evidence",
            "多模型统计图缺少同一 OOF 预测或配套 source-data CSV。",
        )
    try:
        _validated_oof_predictions(prediction_path)
    except PipelineInputError as exc:
        return _unavailable(
            figure_path,
            "invalid_oof_model_comparison_evidence",
            str(exc),
        )
    return _generated_figure(
        figure_path,
        output_dir,
        [prediction_path] + companion_paths,
        table_path,
        predictionRole="out_of_fold_only",
        preserveSourcePixels=False,
    )


def _bind_nomogram_figure(
    output_dir: Path,
    analysis_dir: Path,
) -> Dict[str, object]:
    figure_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["nomogramPath"]
    summary_path = analysis_dir / "analysis_summary.json"
    selected_path = analysis_dir / "selected_features.csv"
    source_data = selected_path if selected_path.is_file() else summary_path
    if not figure_path.is_file() or not summary_path.is_file() or not source_data.is_file():
        return _unavailable(
            figure_path,
            "missing_pathology_nomogram_evidence",
            "临床 + 病理列线图缺少当前模型摘要或入模特征 source data。",
        )
    return _generated_figure(
        figure_path,
        output_dir,
        [summary_path, source_data],
        source_data,
        modelRole="clinical_pathology_fusion",
        preserveSourcePixels=False,
    )


def _load_pathology_config(output_dir: Path) -> Dict[str, object]:
    protocol_path = output_dir / "research_protocol.json"
    if not protocol_path.is_file():
        return {}
    try:
        payload = json.loads(protocol_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    protocol = payload.get("protocol", {}) if isinstance(payload, dict) else {}
    pathology = protocol.get("pathology", {}) if isinstance(protocol, dict) else {}
    return dict(pathology) if isinstance(pathology, dict) else {}


def _select_atlas_cases(predictions: pd.DataFrame, limit: int = 6) -> List[str]:
    selected: List[str] = []
    for target in (1, 0):
        subset = predictions[predictions["targetBinary"] == target].copy()
        subset["confidence"] = (subset["score"].astype(float) - 0.5).abs()
        selected.extend(subset.sort_values("confidence", ascending=False)["ID"].astype(str).head(max(1, limit // 2)).tolist())
    return selected[:limit]


def _validated_tile_bag(
    patient_id: str,
    slide_path: Path,
    embedding_path: Path,
    tile_manifest_path: Path,
    pathology_config: Mapping[str, object],
    model_asset_path: Path,
) -> Tuple[object, object, Dict[str, object]]:
    import numpy as np

    from medradiomics.models.pathology.wsi_foundation import SlideReader, choose_level

    for label, path in (
        ("slide", slide_path),
        ("embedding package", embedding_path),
        ("tile manifest", tile_manifest_path),
        ("model asset", model_asset_path),
    ):
        if not path.is_file():
            raise PipelineInputError("MIL %s is missing for %s." % (label, _case_key(patient_id)))
    try:
        provenance = json.loads(tile_manifest_path.read_text(encoding="utf-8"))
        asset = json.loads(model_asset_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PipelineInputError("MIL tile provenance or model asset is unreadable.") from exc
    if not isinstance(provenance, dict) or not isinstance(asset, dict):
        raise PipelineInputError("MIL tile provenance and model asset must be JSON objects.")
    required = {
        "schema",
        "patientId",
        "patientGroupId",
        "splitUnit",
        "slidePath",
        "slideSha256",
        "slideDimensions",
        "level",
        "levelSize",
        "targetMagnification",
        "tileSize",
        "tiles",
        "embeddingDimensions",
        "coordinatesSha256",
        "embeddingPackagePath",
        "embeddingPackageSha256",
        "backbone",
        "modelFingerprint",
        "modelAssetPath",
        "modelAssetSha256",
    }
    if not required.issubset(provenance):
        raise PipelineInputError("MIL tile provenance is missing required evidence fields.")
    if str(provenance.get("schema", "") or "") != (
        "huangsir.radiomics.pathology_tile_bag.v1"
    ):
        raise PipelineInputError("MIL tile provenance schema is unsupported.")
    if str(provenance.get("patientId", "") or "") != patient_id:
        raise PipelineInputError("MIL tile provenance patient identity does not match.")
    if (
        str(provenance.get("splitUnit", "") or "") != "patient"
        or str(provenance.get("patientGroupId", "") or "") != patient_id
    ):
        raise PipelineInputError("MIL tile bag is not bound to the patient split unit.")
    declared_slide = Path(str(provenance.get("slidePath", "") or ""))
    declared_package = Path(
        str(provenance.get("embeddingPackagePath", "") or "")
    )
    declared_asset = Path(str(provenance.get("modelAssetPath", "") or ""))
    if (
        declared_slide.resolve() != slide_path.resolve()
        or declared_package.resolve() != embedding_path.resolve()
        or declared_asset.resolve() != model_asset_path.resolve()
    ):
        raise PipelineInputError("MIL tile provenance path identity does not match the current run.")
    if str(provenance.get("slideSha256", "") or "") != _sha256(slide_path):
        raise PipelineInputError("MIL tile bag was produced from a different slide.")
    if str(provenance.get("embeddingPackageSha256", "") or "") != _sha256(
        embedding_path
    ):
        raise PipelineInputError("MIL embedding package SHA-256 does not match its manifest.")
    if str(provenance.get("modelAssetSha256", "") or "") != _sha256(
        model_asset_path
    ):
        raise PipelineInputError("MIL model asset SHA-256 does not match its manifest.")
    if str(provenance.get("modelFingerprint", "") or "") != str(
        asset.get("modelFingerprint", "") or ""
    ):
        raise PipelineInputError("MIL model fingerprint does not match the current asset.")
    if not str(provenance.get("modelFingerprint", "") or "").strip():
        raise PipelineInputError("MIL model fingerprint is empty.")
    expected_backbone = str(pathology_config.get("backbone", "") or "")
    if not expected_backbone or str(provenance.get("backbone", "") or "") != expected_backbone:
        raise PipelineInputError("MIL tile bag backbone does not match the current protocol.")
    expected_tile_size = int(pathology_config.get("tileSize", 224) or 224)
    expected_magnification = float(
        pathology_config.get("targetMagnification", 20) or 20
    )
    if int(provenance.get("tileSize", 0) or 0) != expected_tile_size or not math.isclose(
        float(provenance.get("targetMagnification", 0.0) or 0.0),
        expected_magnification,
        rel_tol=0.0,
        abs_tol=1e-8,
    ):
        raise PipelineInputError("MIL tile size or magnification does not match the current protocol.")
    try:
        with np.load(str(embedding_path), allow_pickle=False) as package:
            if "embeddings" not in package or "coordinates" not in package:
                raise PipelineInputError("MIL embedding package is incomplete.")
            matrix = np.asarray(package["embeddings"], dtype=np.float32)
            coordinates = np.asarray(package["coordinates"], dtype=np.int64)
    except (OSError, ValueError) as exc:
        raise PipelineInputError("MIL embedding package is unreadable.") from exc
    if matrix.ndim != 2 or coordinates.shape != (matrix.shape[0], 2):
        raise PipelineInputError("MIL embeddings and coordinates are not one-to-one.")
    if not np.isfinite(matrix).all():
        raise PipelineInputError("MIL embedding package contains NaN or Inf.")
    if int(provenance.get("tiles", 0) or 0) != int(matrix.shape[0]) or int(
        provenance.get("embeddingDimensions", 0) or 0
    ) != int(matrix.shape[1]):
        raise PipelineInputError("MIL embedding dimensions do not match tile provenance.")
    if str(provenance.get("coordinatesSha256", "") or "") != _array_sha256(
        coordinates
    ):
        raise PipelineInputError("MIL coordinates SHA-256 does not match tile provenance.")
    reader = SlideReader(slide_path)
    try:
        slide_dimensions = tuple(int(value) for value in reader.dimensions)
        expected_level, expected_level_size, _ = choose_level(
            reader,
            expected_magnification,
            expected_tile_size,
        )
    finally:
        reader.close()
    declared_dimensions = tuple(
        int(value) for value in provenance.get("slideDimensions", [])
    )
    if declared_dimensions != slide_dimensions:
        raise PipelineInputError("MIL slide dimensions do not match tile provenance.")
    if int(provenance.get("level", -1)) != int(expected_level) or int(
        provenance.get("levelSize", 0) or 0
    ) != int(expected_level_size):
        raise PipelineInputError("MIL level geometry does not match the current slide/protocol.")
    if (
        (coordinates < 0).any()
        or (coordinates[:, 0] >= slide_dimensions[0]).any()
        or (coordinates[:, 1] >= slide_dimensions[1]).any()
    ):
        raise PipelineInputError("MIL coordinates fall outside the current slide.")
    bound_provenance = dict(provenance)
    bound_provenance["tileManifestSha256"] = _sha256(tile_manifest_path)
    return matrix, coordinates, bound_provenance


def _build_mil_outputs(
    table: pd.DataFrame,
    y: pd.Series,
    positive_class: object,
    output_dir: Path,
    analysis_dir: Path,
    colors: Sequence[str],
    analysis_summary: Mapping[str, object],
) -> Tuple[Dict[str, object], Dict[str, object], Dict[str, object]]:
    import numpy as np

    attention_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["pathologyMilAttentionPath"]
    patch_figure_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["pathologyTopPatchPath"]
    foundation_dir = output_dir / "pathology_foundation"
    embedding_dir = foundation_dir / "tile_embeddings"
    queue_path = output_dir / "he_queue" / "matched_he.csv"
    if not embedding_dir.is_dir():
        reason = "当前运行没有逐 patch embedding；统计池化或预计算表不能生成 MIL 注意力。"
        return (
            _unavailable(attention_path, "missing_tile_embeddings", reason, attentionRole="not_generated"),
            _unavailable(patch_figure_path, "missing_tile_embeddings", reason, pathologistReviewStatus="pending"),
            {"status": "not_ready", "reason": reason},
        )
    if not queue_path.is_file():
        reason = "当前运行缺少 HE 匹配队列，不能把 MIL bag 绑定到切片。"
        return (
            _unavailable(attention_path, "missing_current_he_queue", reason, attentionRole="not_generated"),
            _unavailable(patch_figure_path, "missing_current_he_queue", reason, pathologistReviewStatus="pending"),
            {"status": "not_ready", "reason": reason},
        )
    try:
        queue = pd.read_csv(queue_path, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.ParserError):
        queue = pd.DataFrame()
    if (
        not {ID_COLUMN, "he_path"}.issubset(queue.columns)
        or queue[ID_COLUMN].astype(str).duplicated().any()
    ):
        reason = "HE 匹配队列缺少唯一病例/切片绑定。"
        return (
            _unavailable(attention_path, "invalid_current_he_queue", reason, attentionRole="not_generated"),
            _unavailable(patch_figure_path, "invalid_current_he_queue", reason, pathologistReviewStatus="pending"),
            {"status": "not_ready", "reason": reason},
        )
    queue = queue.copy()
    queue[ID_COLUMN] = queue[ID_COLUMN].astype(str)
    queue_by_id = queue.set_index(ID_COLUMN, drop=False)
    pathology_config = _load_pathology_config(output_dir)
    model_asset_path = foundation_dir / "pathology_model_asset.json"
    bags: Dict[str, object] = {}
    coordinates: Dict[str, object] = {}
    bag_provenance: Dict[str, Mapping[str, object]] = {}
    bag_paths: Dict[str, Path] = {}
    tile_manifest_paths: Dict[str, Path] = {}
    slide_paths: Dict[str, Path] = {}
    labels: Dict[str, int] = {}
    valid_ids = {str(value): int(label) for value, label in zip(table[ID_COLUMN], y)}
    for patient_id, label in valid_ids.items():
        if patient_id not in queue_by_id.index:
            reason = "OOF 病例缺少当前 HE 队列切片绑定。"
            return (
                _unavailable(attention_path, "missing_current_case_slide_binding", reason, attentionRole="not_generated"),
                _unavailable(patch_figure_path, "missing_current_case_slide_binding", reason, pathologistReviewStatus="pending"),
                {"status": "not_ready", "reason": reason},
            )
        slide_path = Path(str(queue_by_id.loc[patient_id, "he_path"] or ""))
        bag_path = embedding_dir / (patient_id + ".npz")
        tile_manifest_path = embedding_dir / (patient_id + ".manifest.json")
        try:
            matrix, case_coordinates, provenance = _validated_tile_bag(
                patient_id,
                slide_path,
                bag_path,
                tile_manifest_path,
                pathology_config,
                model_asset_path,
            )
        except PipelineInputError as exc:
            reason = "MIL bag 证据校验失败：%s" % exc
            return (
                _unavailable(attention_path, "invalid_or_stale_tile_bag", reason, attentionRole="not_generated"),
                _unavailable(patch_figure_path, "invalid_or_stale_tile_bag", reason, pathologistReviewStatus="pending"),
                {"status": "not_ready", "reason": reason},
            )
        bags[patient_id] = matrix
        coordinates[patient_id] = case_coordinates
        bag_provenance[patient_id] = provenance
        bag_paths[patient_id] = bag_path
        tile_manifest_paths[patient_id] = tile_manifest_path
        slide_paths[patient_id] = slide_path
        labels[patient_id] = int(label)
    if len(bags) < 6 or len(set(labels.values())) < 2 or min(pd.Series(labels).value_counts()) < 2:
        reason = "可用患者级 bag 或类别数量不足，未训练 Attention-MIL。"
        return (
            _unavailable(attention_path, "insufficient_patient_bags", reason, attentionRole="not_generated"),
            _unavailable(patch_figure_path, "insufficient_patient_bags", reason, pathologistReviewStatus="pending"),
            {"status": "not_ready", "reason": reason, "bags": len(bags)},
        )

    from medradiomics.models.pathology.attention_mil import train_oof_attention_mil

    mil_config = analysis_summary.get("pathologyMilConfig", {})
    if not isinstance(mil_config, dict):
        mil_config = {}
    mil = train_oof_attention_mil(
        bags=bags,
        labels=labels,
        coordinates=coordinates,
        output_dir=foundation_dir / "mil_checkpoints",
        bag_provenance=bag_provenance,
        folds=int(mil_config.get("folds", 5) or 5),
        epochs=int(mil_config.get("epochs", 24) or 24),
        hidden_dim=int(mil_config.get("hiddenDimension", 128) or 128),
        learning_rate=float(mil_config.get("learningRate", 0.0005) or 0.0005),
        weight_decay=float(mil_config.get("weightDecay", 0.0001) or 0.0001),
        seed=int(mil_config.get("seed", 2026) or 2026),
        device=str(mil_config.get("device", "auto") or "auto"),
    )
    predictions = pd.DataFrame(mil["predictions"])
    required_prediction_columns = {
        ID_COLUMN,
        "fold",
        "targetBinary",
        "score",
        "split",
        "predictionSource",
        "checkpointSha256",
        "bagProvenanceSha256",
    }
    if (
        not required_prediction_columns.issubset(predictions.columns)
        or predictions[ID_COLUMN].astype(str).duplicated().any()
        or set(predictions[ID_COLUMN].astype(str)) != set(labels)
        or not predictions["split"].astype(str).str.casefold().eq("oof").all()
        or not predictions["predictionSource"]
        .astype(str)
        .eq("held_out_attention_mil")
        .all()
    ):
        raise PipelineInputError("MIL did not return one strictly held-out prediction per bound patient.")
    expected_provenance_digests = {
        patient_id: _provenance_sha256(provenance)
        for patient_id, provenance in bag_provenance.items()
    }
    for _, prediction in predictions.iterrows():
        patient_id = str(prediction[ID_COLUMN])
        score = pd.to_numeric(pd.Series([prediction["score"]]), errors="coerce").iloc[0]
        if (
            pd.isna(score)
            or not 0.0 <= float(score) <= 1.0
            or int(prediction["targetBinary"]) != labels[patient_id]
            or str(prediction["bagProvenanceSha256"])
            != expected_provenance_digests[patient_id]
        ):
            raise PipelineInputError("MIL prediction is not bound to the current patient bag evidence.")
    predictions["positiveClass"] = str(positive_class)
    predictions_path = foundation_dir / "mil_oof_predictions.csv"
    predictions.to_csv(predictions_path, index=False, encoding="utf-8-sig")
    attention = pd.DataFrame(mil["attention"])
    required_attention_columns = {
        ID_COLUMN,
        "fold",
        "patchIndex",
        "x",
        "y",
        "attention",
        "checkpointSha256",
        "bagProvenanceSha256",
    }
    if not required_attention_columns.issubset(attention.columns):
        raise PipelineInputError("MIL attention evidence is missing coordinate/provenance fields.")
    prediction_by_id = predictions.set_index(ID_COLUMN, drop=False)
    for patient_id in labels:
        case_attention = attention[
            attention[ID_COLUMN].astype(str).eq(patient_id)
        ].copy()
        case_attention = case_attention.sort_values("patchIndex")
        expected_coordinates = np.asarray(coordinates[patient_id], dtype=np.int64)
        observed_coordinates = case_attention[["x", "y"]].to_numpy(dtype=np.int64)
        observed_weights = pd.to_numeric(
            case_attention["attention"], errors="coerce"
        ).to_numpy(dtype=float)
        expected_digest = expected_provenance_digests[patient_id]
        prediction = prediction_by_id.loc[patient_id]
        if (
            len(case_attention) != len(expected_coordinates)
            or not np.array_equal(observed_coordinates, expected_coordinates)
            or not np.isfinite(observed_weights).all()
            or not math.isclose(
                float(observed_weights.sum()), 1.0, rel_tol=1e-5, abs_tol=1e-5
            )
            or not case_attention["bagProvenanceSha256"]
            .astype(str)
            .eq(expected_digest)
            .all()
            or not case_attention["checkpointSha256"]
            .astype(str)
            .eq(str(prediction["checkpointSha256"]))
            .all()
            or not case_attention["fold"].astype(str).eq(str(prediction["fold"])).all()
        ):
            raise PipelineInputError("MIL attention is not one-to-one bound to the current held-out bag.")
    attention_path_csv = foundation_dir / "mil_attention_scores.csv"
    attention.to_csv(attention_path_csv, index=False, encoding="utf-8-sig")
    usable = [patient_id for patient_id in _select_atlas_cases(predictions) if slide_paths.get(patient_id, Path()).is_file()]
    if not usable:
        reason = "MIL 已生成 OOF 注意力，但原始切片路径不可用，无法回投热图或导出 patch。"
        return (
            _unavailable(attention_path, "missing_source_slides_for_attention", reason, attentionRole="learned_mil_attention_not_causal", predictionsPath=str(predictions_path), attentionTablePath=str(attention_path_csv)),
            _unavailable(patch_figure_path, "missing_source_slides_for_patches", reason, pathologistReviewStatus="pending"),
            dict(mil, predictionsPath=str(predictions_path), attentionPath=str(attention_path_csv)),
        )

    import matplotlib.pyplot as plt
    from medradiomics.models.pathology.wsi_foundation import SlideReader

    rows = int(math.ceil(len(usable) / 3.0))
    fig, axes = plt.subplots(rows, 3, figsize=(7.2, 2.25 * rows), dpi=300)
    axes_array = np.asarray(axes, dtype=object).reshape(-1)
    for axis in axes_array:
        axis.axis("off")
    for axis, patient_id in zip(axes_array, usable):
        reader = SlideReader(slide_paths[patient_id])
        try:
            thumbnail = reader.thumbnail(1000)
            width, height = reader.dimensions
        finally:
            reader.close()
        case_attention = attention[attention["ID"].astype(str) == patient_id].copy()
        axis.imshow(thumbnail)
        x = case_attention["x"].astype(float) / max(1.0, float(width)) * thumbnail.size[0]
        y_coord = case_attention["y"].astype(float) / max(1.0, float(height)) * thumbnail.size[1]
        scatter = axis.scatter(x, y_coord, c=case_attention["attention"].astype(float), cmap="magma", s=13, alpha=0.78, linewidths=0)
        score = float(predictions.loc[predictions["ID"].astype(str) == patient_id, "score"].iloc[0])
        axis.set_title("%s · OOF %.3f" % (_case_key(patient_id), score), fontsize=6.4, loc="left")
        axis.axis("off")
    fig.colorbar(scatter, ax=list(axes_array[: len(usable)]), fraction=0.018, pad=0.012, label="MIL attention")
    fig.suptitle("OOF Attention-MIL atlas · attention is not a causal explanation", x=0.02, ha="left", fontsize=8.5)
    fig.savefig(attention_path, bbox_inches="tight")
    plt.close(fig)

    top_patch_dir = foundation_dir / "top_patches"
    top_patch_dir.mkdir(parents=True, exist_ok=True)
    top_rows: List[Dict[str, object]] = []
    gallery_cases = usable[:4]
    fig, axes = plt.subplots(len(gallery_cases), 3, figsize=(7.2, max(2.3, 2.0 * len(gallery_cases))), dpi=300)
    axes_array = np.asarray(axes, dtype=object).reshape(len(gallery_cases), 3)
    for row_index, patient_id in enumerate(gallery_cases):
        reader = SlideReader(slide_paths[patient_id])
        provenance = bag_provenance[patient_id]
        slide_sha = str(provenance["slideSha256"])
        tile_size = int(provenance["tileSize"])
        level = int(provenance["level"])
        level_size = int(provenance["levelSize"])
        try:
            selected = attention[attention["ID"].astype(str) == patient_id].nlargest(3, "attention")
            for column_index, (_, patch_row) in enumerate(selected.iterrows()):
                patch = reader.read_tile(
                    int(patch_row["x"]),
                    int(patch_row["y"]),
                    level,
                    level_size,
                    tile_size,
                )
                patch_path = top_patch_dir / ("%s_rank_%02d.png" % (_case_key(patient_id), column_index + 1))
                patch.save(patch_path)
                axes_array[row_index, column_index].imshow(patch)
                axes_array[row_index, column_index].set_title("%s · rank %d · %.4f" % (_case_key(patient_id), column_index + 1, float(patch_row["attention"])), fontsize=6.2, loc="left")
                axes_array[row_index, column_index].axis("off")
                top_rows.append(
                    {
                        "ID": patient_id,
                        "caseKey": _case_key(patient_id),
                        "rank": column_index + 1,
                        "x": int(patch_row["x"]),
                        "y": int(patch_row["y"]),
                        "attention": float(patch_row["attention"]),
                        "fold": int(patch_row["fold"]),
                        "checkpointSha256": str(patch_row["checkpointSha256"]),
                        "bagProvenanceSha256": str(
                            patch_row["bagProvenanceSha256"]
                        ),
                        "slideSha256": slide_sha,
                        "embeddingPackageSha256": str(
                            provenance["embeddingPackageSha256"]
                        ),
                        "tileManifestSha256": str(
                            provenance["tileManifestSha256"]
                        ),
                        "modelAssetSha256": str(provenance["modelAssetSha256"]),
                        "backbone": str(provenance["backbone"]),
                        "level": level,
                        "levelSize": level_size,
                        "targetMagnification": float(
                            provenance["targetMagnification"]
                        ),
                        "tileSize": tile_size,
                        "patchPath": str(patch_path),
                        "patchSha256": _sha256(patch_path),
                    }
                )
        finally:
            reader.close()
    fig.suptitle("High-attention patches · blinded morphology review required", x=0.02, ha="left", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(patch_figure_path, bbox_inches="tight")
    plt.close(fig)
    top_patch_path = foundation_dir / "top_patches.csv"
    pd.DataFrame(top_rows).to_csv(top_patch_path, index=False, encoding="utf-8-sig")
    review_template_path = foundation_dir / "pathologist_review_template.csv"
    review = pd.DataFrame(top_rows)[
        [
            "caseKey",
            "rank",
            "patchPath",
            "patchSha256",
            "attention",
            "fold",
            "checkpointSha256",
            "slideSha256",
        ]
    ].copy()
    review["highGradeNuclei"] = ""
    review["necrosis"] = ""
    review["lymphocyticInfiltration"] = ""
    review["glandularPattern"] = ""
    review["otherMorphology"] = ""
    review["pathologistInterpretation"] = ""
    review["reviewer"] = ""
    review["reviewedAt"] = ""
    review["reviewStatus"] = "pending"
    review.to_csv(review_template_path, index=False, encoding="utf-8-sig")
    review_status = "pending"
    review_file_status = "not_submitted"
    signed_review_path = foundation_dir / "pathologist_review.csv"
    if signed_review_path.is_file():
        try:
            signed = pd.read_csv(signed_review_path, encoding="utf-8-sig")
            required_review_columns = {
                "caseKey",
                "rank",
                "patchSha256",
                "reviewStatus",
                "pathologistInterpretation",
                "reviewer",
                "reviewedAt",
            }
            expected_keys = review[["caseKey", "rank", "patchSha256"]].copy()
            signed_keys = (
                signed[["caseKey", "rank", "patchSha256"]].copy()
                if required_review_columns.issubset(signed.columns)
                else pd.DataFrame()
            )
            key_columns = ["caseKey", "rank", "patchSha256"]
            exact_rows = bool(
                not signed_keys.empty
                and len(signed_keys) == len(expected_keys)
                and not signed_keys.duplicated(key_columns).any()
                and set(map(tuple, signed_keys[key_columns].astype(str).values.tolist()))
                == set(map(tuple, expected_keys[key_columns].astype(str).values.tolist()))
            )
            completed_fields = bool(
                required_review_columns.issubset(signed.columns)
                and signed["reviewStatus"]
                .astype(str)
                .str.strip()
                .str.casefold()
                .isin({"signed", "completed", "verified"})
                .all()
                and signed["pathologistInterpretation"].astype(str).str.strip().ne("").all()
                and signed["reviewer"].astype(str).str.strip().ne("").all()
                and signed["reviewedAt"].astype(str).str.strip().ne("").all()
            )
            if exact_rows and completed_fields:
                # A CSV is only a morphology annotation payload.  Without a
                # configured trusted identity/signature verifier it cannot
                # prove that the named reviewer is a domain specialist.
                review_file_status = "complete_but_identity_unverified"
            else:
                review_file_status = "invalid_or_incomplete"
        except (OSError, UnicodeDecodeError, pd.errors.ParserError):
            review_status = "pending"
            review_file_status = "invalid_or_unreadable"

    checkpoint_paths = [
        Path(str(value.get("path", "") or ""))
        for value in mil.get("checkpoints", [])
        if isinstance(value, dict)
    ]
    evidence_paths = (
        [predictions_path, attention_path_csv, model_asset_path]
        + [slide_paths[value] for value in usable]
        + [bag_paths[value] for value in usable]
        + [tile_manifest_paths[value] for value in usable]
        + checkpoint_paths
    )
    attention_entry = _generated_figure(
        attention_path,
        output_dir,
        evidence_paths,
        attention_path_csv,
        attentionRole="learned_oof_mil_attention_not_causal",
        predictionRole="held_out_or_oof_only",
        preserveSourcePixels=True,
    )
    patch_sources = evidence_paths + [top_patch_path, review_template_path]
    if signed_review_path.is_file():
        patch_sources.append(signed_review_path)
    patch_entry = _generated_figure(
        patch_figure_path,
        output_dir,
        patch_sources,
        top_patch_path,
        pathologistReviewTemplatePath=str(review_template_path),
        pathologistReviewStatus=review_status,
        pathologistReviewFileStatus=review_file_status,
        preserveSourcePixels=True,
    )
    mil_summary = dict(mil)
    mil_summary.pop("predictions", None)
    mil_summary.pop("attention", None)
    mil_summary.update(
        {
            "predictionsPath": str(predictions_path),
            "attentionPath": str(attention_path_csv),
            "topPatchPath": str(top_patch_path),
            "pathologistReviewTemplatePath": str(review_template_path),
            "pathologistReviewStatus": review_status,
            "pathologistReviewFileStatus": review_file_status,
            "bagEvidence": [
                {
                    "caseKey": _case_key(patient_id),
                    "bagProvenanceSha256": expected_provenance_digests[patient_id],
                    "embeddingPackagePath": str(bag_paths[patient_id]),
                    "tileManifestPath": str(tile_manifest_paths[patient_id]),
                }
                for patient_id in sorted(labels)
            ],
        }
    )
    return attention_entry, patch_entry, mil_summary


def _build_tme_output(
    output_dir: Path,
    analysis_dir: Path,
    colors: Sequence[str],
    expected_patient_ids: Optional[Sequence[object]] = None,
) -> Tuple[Dict[str, object], Dict[str, object]]:
    import numpy as np
    from scipy.spatial import cKDTree

    figure_path = analysis_dir / PATHOLOGY_RESULT_FIGURE_FILES["pathologyTmeSpatialPath"]
    foundation_dir = output_dir / "pathology_foundation"
    candidates = [foundation_dir / "cell_spatial.csv", foundation_dir / "tme_cells.csv"]
    cell_path = next((value for value in candidates if value.is_file()), None)
    if cell_path is None:
        reason = "缺少带 µm 坐标、细胞类型和肿瘤/间质面积的细胞空间分割表；不能从 embedding 推断 TIL 或 TSR。"
        return (
            _unavailable(figure_path, "missing_spatial_cell_evidence", reason, spatialScaleStatus="missing", tmeStatus="not_computed"),
            {"status": "not_ready", "reason": reason, "spatialScaleStatus": "missing"},
        )
    provenance_path = foundation_dir / "cell_spatial_manifest.json"
    if not provenance_path.is_file():
        reason = "细胞空间表缺少当前队列、切片和分割模型的可信 provenance manifest。"
        return (
            _unavailable(figure_path, "missing_spatial_provenance", reason, spatialScaleStatus="unverified", tmeStatus="not_computed"),
            {"status": "not_ready", "reason": reason, "spatialScaleStatus": "unverified"},
        )
    expected_ids = [str(value) for value in (expected_patient_ids or [])]
    queue_path = output_dir / "he_queue" / "matched_he.csv"
    segmentation_asset_path = Path()
    try:
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        if not isinstance(provenance, dict):
            raise PipelineInputError("TME provenance must be a JSON object.")
        if str(provenance.get("schema", "") or "") != (
            "huangsir.radiomics.pathology_cell_spatial.v1"
        ):
            raise PipelineInputError("TME provenance schema is unsupported.")
        if (
            str(provenance.get("coordinateUnit", "") or "") != "um"
            or str(provenance.get("areaUnit", "") or "") != "mm2"
        ):
            raise PipelineInputError("TME provenance does not declare um/mm2 physical scale.")

        def _declared_path(key: str) -> Path:
            value = Path(str(provenance.get(key, "") or ""))
            return value if value.is_absolute() else foundation_dir / value

        declared_cell_path = _declared_path("cellTablePath")
        segmentation_asset_path = _declared_path("segmentationModelAssetPath")
        if (
            declared_cell_path.resolve() != cell_path.resolve()
            or not segmentation_asset_path.is_file()
            or str(provenance.get("cellTableSha256", "") or "") != _sha256(cell_path)
            or str(provenance.get("segmentationModelAssetSha256", "") or "")
            != _sha256(segmentation_asset_path)
        ):
            raise PipelineInputError("TME table/model asset SHA does not match its provenance.")
        if not expected_ids or len(expected_ids) != len(set(expected_ids)):
            raise PipelineInputError("TME requires the locked OOF patient cohort.")
        queue = pd.read_csv(queue_path, encoding="utf-8-sig")
        if (
            not {ID_COLUMN, "he_path"}.issubset(queue.columns)
            or queue[ID_COLUMN].astype(str).duplicated().any()
        ):
            raise PipelineInputError("TME cannot bind to a unique current HE queue.")
        queue[ID_COLUMN] = queue[ID_COLUMN].astype(str)
        queue_by_id = queue.set_index(ID_COLUMN)
        source_slides = provenance.get("sourceSlides", [])
        if not isinstance(source_slides, list):
            raise PipelineInputError("TME provenance sourceSlides is invalid.")
        declared_slides = {
            str(value.get("patientId", "") or ""): value
            for value in source_slides
            if isinstance(value, dict)
        }
        if set(declared_slides) != set(expected_ids) or len(source_slides) != len(expected_ids):
            raise PipelineInputError("TME provenance is not bound to the locked OOF cohort.")
        for patient_id in expected_ids:
            if patient_id not in queue_by_id.index:
                raise PipelineInputError("TME patient is absent from the current HE queue.")
            current_slide = Path(str(queue_by_id.loc[patient_id, "he_path"] or ""))
            declared = declared_slides[patient_id]
            declared_slide = Path(str(declared.get("slidePath", "") or ""))
            if (
                declared_slide.resolve() != current_slide.resolve()
                or not current_slide.is_file()
                or str(declared.get("slideSha256", "") or "") != _sha256(current_slide)
            ):
                raise PipelineInputError("TME provenance points to a stale or different slide.")
        cells = pd.read_csv(cell_path, encoding="utf-8-sig")
    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        pd.errors.ParserError,
        PipelineInputError,
    ) as exc:
        reason = "细胞空间证据未通过当前病例/切片/分割模型绑定：%s" % exc
        return (
            _unavailable(figure_path, "invalid_spatial_provenance", reason, spatialScaleStatus="unverified", tmeStatus="not_computed"),
            {"status": "not_ready", "reason": reason, "spatialScaleStatus": "unverified"},
        )
    required = {ID_COLUMN, "x_um", "y_um", "cell_type", "tissue_area_mm2", "tumor_area_mm2", "stroma_area_mm2"}
    missing = sorted(required - set(cells.columns))
    if missing:
        reason = "细胞空间表缺少物理尺度字段：" + "、".join(missing)
        return (
            _unavailable(figure_path, "invalid_spatial_cell_contract", reason, spatialScaleStatus="invalid", tmeStatus="not_computed"),
            {"status": "not_ready", "reason": reason, "spatialScaleStatus": "invalid"},
        )
    cells[ID_COLUMN] = cells[ID_COLUMN].astype(str)
    if set(cells[ID_COLUMN]) != set(expected_ids):
        reason = "细胞空间表病例集合与当前 OOF 分析病例不一致。"
        return (
            _unavailable(figure_path, "spatial_cohort_mismatch", reason, spatialScaleStatus="invalid", tmeStatus="not_computed"),
            {"status": "not_ready", "reason": reason, "spatialScaleStatus": "invalid"},
        )
    for column in ("x_um", "y_um", "tissue_area_mm2", "tumor_area_mm2", "stroma_area_mm2"):
        cells[column] = pd.to_numeric(cells[column], errors="coerce")
    if cells[list(required - {ID_COLUMN, "cell_type"})].isna().any().any():
        reason = "细胞空间表包含缺失或非数值物理尺度。"
        return (
            _unavailable(figure_path, "invalid_spatial_scale_values", reason, spatialScaleStatus="invalid", tmeStatus="not_computed"),
            {"status": "not_ready", "reason": reason, "spatialScaleStatus": "invalid"},
        )
    rows = []
    normalized_types = cells["cell_type"].astype(str).str.strip().str.casefold()
    cells = cells.assign(_cell_type=normalized_types)
    lymphocyte_names = {"til", "tils", "lymphocyte", "lymphocytes", "t_cell", "b_cell"}
    tumor_names = {"tumor", "tumour", "cancer", "malignant"}
    for patient_id, subset in cells.groupby(ID_COLUMN):
        tissue_area = float(subset["tissue_area_mm2"].iloc[0])
        tumor_area = float(subset["tumor_area_mm2"].iloc[0])
        stroma_area = float(subset["stroma_area_mm2"].iloc[0])
        area_columns = ("tissue_area_mm2", "tumor_area_mm2", "stroma_area_mm2")
        if any(int(subset[column].nunique(dropna=False)) != 1 for column in area_columns):
            reason = "同一患者的组织、肿瘤或间质面积不一致，无法可靠计算 TME 指标。"
            return (
                _unavailable(figure_path, "inconsistent_patient_area_evidence", reason, spatialScaleStatus="invalid", tmeStatus="not_computed"),
                {"status": "not_ready", "reason": reason, "spatialScaleStatus": "invalid"},
            )
        if tissue_area <= 0 or tumor_area < 0 or stroma_area <= 0 or tumor_area + stroma_area <= 0:
            reason = "TME 面积必须为有效 mm²，且组织与间质面积均大于 0。"
            return (
                _unavailable(figure_path, "invalid_patient_area_evidence", reason, spatialScaleStatus="invalid", tmeStatus="not_computed"),
                {"status": "not_ready", "reason": reason, "spatialScaleStatus": "invalid"},
            )
        lymphocytes = subset[subset["_cell_type"].isin(lymphocyte_names)]
        tumors = subset[subset["_cell_type"].isin(tumor_names)]
        nearest_mean = float("nan")
        within_20 = float("nan")
        within_50 = float("nan")
        if len(lymphocytes) and len(tumors):
            tree = cKDTree(tumors[["x_um", "y_um"]].to_numpy(dtype=float))
            distances, _ = tree.query(lymphocytes[["x_um", "y_um"]].to_numpy(dtype=float), k=1)
            nearest_mean = float(np.mean(distances))
            within_20 = float(np.mean(distances <= 20.0))
            within_50 = float(np.mean(distances <= 50.0))
        rows.append(
            {
                "ID": str(patient_id),
                "caseKey": _case_key(patient_id),
                "tilCount": int(len(lymphocytes)),
                "tilDensityPerMm2": float(len(lymphocytes)) / tissue_area,
                "tumorStromaRatio": tumor_area / stroma_area,
                "tumorFraction": tumor_area / (tumor_area + stroma_area),
                "stromaFraction": stroma_area / (tumor_area + stroma_area),
                "tilTumorNearestDistanceMeanUm": nearest_mean,
                "tilWithin20UmFraction": within_20,
                "tilWithin50UmFraction": within_50,
                "spatialScaleStatus": "verified_um_and_mm2",
            }
        )
    summary = pd.DataFrame(rows)
    summary_path = foundation_dir / "tme_summary.csv"
    summary.to_csv(summary_path, index=False, encoding="utf-8-sig")

    import matplotlib.pyplot as plt

    patients = summary.sort_values("tilDensityPerMm2", ascending=False)[ID_COLUMN].head(4).astype(str).tolist()
    fig, axes = plt.subplots(1, len(patients), figsize=(7.2, 2.65), dpi=300, squeeze=False)
    palette = {"lymphocyte": colors[0], "tumor": colors[1 % len(colors)], "other": "#B7B9B6"}
    for axis, patient_id in zip(axes.reshape(-1), patients):
        subset = cells[cells[ID_COLUMN].astype(str) == patient_id]
        for label, names in (("lymphocyte", lymphocyte_names), ("tumor", tumor_names)):
            typed = subset[subset["_cell_type"].isin(names)]
            axis.scatter(typed["x_um"], typed["y_um"], s=3.5, alpha=0.68, color=palette[label], label=label)
        other = subset[~subset["_cell_type"].isin(lymphocyte_names | tumor_names)]
        axis.scatter(other["x_um"], other["y_um"], s=2.2, alpha=0.28, color=palette["other"], label="other")
        axis.set_title(_case_key(patient_id), fontsize=6.3, loc="left")
        axis.set_aspect("equal", adjustable="box")
        axis.invert_yaxis()
        axis.set_xticks([])
        axis.set_yticks([])
    axes.reshape(-1)[0].legend(frameon=False, fontsize=5.5, markerscale=2.0)
    fig.suptitle("TME spatial atlas · physical scale verified", x=0.02, ha="left", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(figure_path, bbox_inches="tight")
    plt.close(fig)
    entry = _generated_figure(
        figure_path,
        output_dir,
        [cell_path, provenance_path, segmentation_asset_path, queue_path],
        summary_path,
        spatialScaleStatus="verified_um_and_mm2",
        tmeStatus="computed_from_cell_and_compartment_segmentation",
        preserveSourcePixels=True,
    )
    return entry, {
        "status": "generated",
        "cellTablePath": str(cell_path),
        "provenancePath": str(provenance_path),
        "segmentationModelAssetPath": str(segmentation_asset_path),
        "summaryPath": str(summary_path),
        "patients": int(len(summary)),
        "spatialScaleStatus": "verified_um_and_mm2",
    }


def build_pathology_result_analysis(
    output_dir: object,
    fused_table: pd.DataFrame,
    analysis_summary: Mapping[str, object],
    colors: Sequence[str],
    manifest: Mapping[str, object],
) -> Dict[str, object]:
    """Build an evidence-bound clinical + pathology publication result package."""

    root = Path(str(output_dir))
    analysis_dir = root / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    task = str(manifest.get("taskId", "") or "")
    experiment_id = str(manifest.get("experimentId", "") or "")
    if experiment_id != "clinical_he":
        raise PipelineInputError("病理结果分析仅适用于 clinical_he。")
    if task != "classification":
        reason = "当前 Attention-MIL、Path-score 和 DeLong 结果包仅实现二分类；生存 MIL 需要独立 Cox/离散时间损失契约。"
        figures = {
            key: _unavailable(analysis_dir / filename, "classification_only_pathology_result_package", reason)
            for key, filename in PATHOLOGY_RESULT_FIGURE_FILES.items()
        }
        payload = {
            "schema": "huangsir.radiomics.pathology_result_manifest.v1",
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "task": task,
            "experimentId": experiment_id,
            "status": "not_ready",
            "reason": reason,
            "figures": figures,
            "evidencePolicy": {
                "splitUnit": "patient",
                "predictionRole": "held_out_or_oof_only",
                "attentionRole": "learned_mil_attention_not_causal",
                "medicalImagePolicy": "preserve_source_pixels",
                "missingEvidencePolicy": "unavailable_with_reason",
            },
        }
        for key in PATHOLOGY_RESULT_FIGURE_FILES:
            payload[key] = ""
        path = analysis_dir / "pathology_result_manifest.json"
        _write_json(path, payload)
        payload["manifestPath"] = str(path)
        return payload

    table = _bind_classification_oof_cases(
        fused_table,
        analysis_summary,
        analysis_dir,
    )
    matrix = _numeric_pathology_matrix(table)
    y, positive_class, negative_class = _classification_target(table, analysis_summary)

    figures: Dict[str, Dict[str, object]] = {}
    figures["pathologyEmbeddingPath"] = _plot_embedding(
        table,
        matrix,
        y,
        positive_class,
        negative_class,
        root,
        analysis_dir,
        colors,
    )
    lasso, cluster = _plot_lasso_and_cluster(
        table,
        matrix,
        y,
        root,
        analysis_dir,
        colors,
    )
    figures["pathologyLassoPath"] = lasso
    figures["pathologyClusterHeatmapPath"] = cluster
    score_distribution, score_waterfall = _plot_path_scores(root, analysis_dir, colors)
    figures["pathologyScoreDistributionPath"] = score_distribution
    figures["pathologyScoreWaterfallPath"] = score_waterfall
    figures["modelComparisonPath"] = _bind_model_comparison_figure(
        "modelComparisonPath",
        root,
        analysis_dir,
    )
    figures["modelComparisonCalibrationPath"] = _bind_model_comparison_figure(
        "modelComparisonCalibrationPath",
        root,
        analysis_dir,
    )
    figures["modelComparisonDcaPath"] = _bind_model_comparison_figure(
        "modelComparisonDcaPath",
        root,
        analysis_dir,
    )
    figures["nomogramPath"] = _bind_nomogram_figure(root, analysis_dir)
    mil_attention, top_patches, mil_summary = _build_mil_outputs(
        table,
        y,
        positive_class,
        root,
        analysis_dir,
        colors,
        analysis_summary,
    )
    figures["pathologyMilAttentionPath"] = mil_attention
    figures["pathologyTopPatchPath"] = top_patches
    tme_figure, tme_summary = _build_tme_output(
        root,
        analysis_dir,
        colors,
        expected_patient_ids=table[ID_COLUMN].astype(str).tolist(),
    )
    figures["pathologyTmeSpatialPath"] = tme_figure

    generated = sum(
        1 for entry in figures.values() if str(entry.get("status", "")) == "generated"
    )
    pathologist_status = str(
        top_patches.get("pathologistReviewStatus", "pending") or "pending"
    )
    asset_path = root / "pathology_foundation" / "pathology_model_asset.json"
    asset = {}
    if asset_path.is_file():
        try:
            asset = json.loads(asset_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            asset = {}
    payload: Dict[str, object] = {
        "schema": "huangsir.radiomics.pathology_result_manifest.v1",
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "task": task,
        "experimentId": experiment_id,
        "status": "generated" if generated == len(figures) else ("partial" if generated else "not_ready"),
        "generatedFigures": generated,
        "totalFigures": len(figures),
        "model": {
            "encoder": asset,
            "mil": mil_summary,
        },
        "pathologistReviewStatus": pathologist_status,
        "tme": tme_summary,
        "evidencePolicy": {
            "splitUnit": "patient",
            "predictionRole": "held_out_or_oof_only",
            "attentionRole": "learned_mil_attention_not_causal",
            "medicalImagePolicy": "preserve_source_pixels",
            "missingEvidencePolicy": "unavailable_with_reason",
            "spatialScaleStatus": str(tme_summary.get("spatialScaleStatus", "missing") or "missing"),
            "pathologistReviewStatus": pathologist_status,
            "natureStyle": "nature_series/ntr_accessible",
        },
        "figures": figures,
    }
    for key, entry in figures.items():
        payload[key] = str(entry.get("path", "") or "") if entry.get("status") == "generated" else ""
    manifest_path = analysis_dir / "pathology_result_manifest.json"
    _write_json(manifest_path, payload)
    payload["manifestPath"] = str(manifest_path)
    return payload


__all__ = [
    "PATHOLOGY_RESULT_FIGURE_FILES",
    "build_pathology_result_analysis",
]
