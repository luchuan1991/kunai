"""Evidence-bound post-analysis figures for single-timepoint K=2..7 habitats.

This module intentionally consumes only persisted run artifacts.  It never
creates synthetic patients, labels, probabilities, features, or maps.  Every
predictive comparison uses one shared stratified split assignment and fits the
imputer, variance filter, scaler, and logistic regression inside the training
part of each fold.  Unsupported figures are represented by explicit ``omitted``
manifest entries instead of plausible-looking substitute plots.

The public entry point is :func:`render_habitat_model_figures`.

Python 3.7 compatibility is required by the main application environment.
"""

from __future__ import annotations

import json
import hashlib
import math
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

from medradiomics.pipeline.core.queue_match import ID_COLUMN


RANDOM_STATE = 20260717
DEFAULT_COLORS = ["#2085B5", "#E8A712", "#18A67E", "#DE6B0A", "#CC83AD", "#6454A3", "#6D8D3C"]
HABITAT_PATTERN = re.compile(
    r"^habitat_(?:(?P<timepoint>t0)_)?k(?P<k>[2-7])_h(?P<habitat>[1-7])_(?P<feature>.+)$",
    re.IGNORECASE,
)
ADJACENCY_TOKENS = ("adjacency", "adjacent", "neighbor", "neighbour", "transition", "interaction")


def _model_order(selected_k: int) -> List[str]:
    return ["H%d" % index for index in range(1, int(selected_k) + 1)] + [
        "Habitat-fusion",
        "Whole-tumor",
        "Whole-tumor + Habitat",
    ]


def _read_json(path: Path) -> Dict[str, object]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        return payload if isinstance(payload, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _nested_value(payload: Dict[str, object], keys: Sequence[str]):
    wanted = {str(key).casefold() for key in keys}
    queue = [payload]
    while queue:
        current = queue.pop(0)
        for key, value in current.items():
            if str(key).casefold() in wanted and value not in (None, ""):
                return value
            if isinstance(value, dict):
                queue.append(value)
    return None


def _strict_habitat_k(value: object, source: str) -> int:
    if isinstance(value, bool) or value in (None, ""):
        raise ValueError("%s 缺少 selectedK。" % source)
    try:
        numeric = float(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError("%s 的 selectedK 不是整数。" % source)
    if not math.isfinite(numeric) or numeric != int(numeric):
        raise ValueError("%s 的 selectedK 不是整数。" % source)
    selected_k = int(numeric)
    if selected_k < 2 or selected_k > 7:
        raise ValueError("%s 的 selectedK 必须在 2–7。" % source)
    return selected_k


def _resolved_current_run_path(root: Path, value: object, kind: str) -> Optional[Path]:
    text = str(value or "").strip()
    if not text:
        return None
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        allowed_root = Path(os.path.abspath(str(root / "habitat_versions")))
        lexical_candidate = Path(os.path.abspath(str(candidate)))
        relative = lexical_candidate.relative_to(allowed_root)
        current = allowed_root
        for part in (Path() / relative).parts:
            current = current / part
            if current.exists() and (
                int(getattr(current.lstat(), "st_file_attributes", 0)) & 0x400
            ):
                return None
        if allowed_root.exists() and (
            int(getattr(allowed_root.lstat(), "st_file_attributes", 0)) & 0x400
        ):
            return None
        resolved = candidate.resolve()
        if not _is_below(resolved, allowed_root.resolve()):
            return None
    except OSError:
        return None
    if kind == "directory":
        return resolved if resolved.is_dir() else None
    return resolved if resolved.is_file() else None


def _is_below(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _run_contract(root: Path, analysis_summary: Dict[str, object]) -> Dict[str, object]:
    """Resolve only explicit artifacts inside this run root; never search history."""
    checkpoint_path = root / ".pipeline_runtime" / "checkpoint.json"
    habitat_summary_path = root / "habitat_feature_summary.json"
    backend_path = root / "habitat" / "habitat_backend_config.json"
    active_path = root / "habitat" / "active_run.json"
    active = _read_json(active_path)
    if not active_path.is_file() or not active:
        raise ValueError("缺少当前输出的 habitat/active_run.json；不会从兼容表或历史运行推断当前版本。")
    run_dir = _resolved_current_run_path(root, active.get("runDirectory"), "directory")
    if run_dir is None:
        raise ValueError("active_run.json 的 runDirectory 不在当前输出的版本目录内。")
    run_manifest_path = _resolved_current_run_path(
        root,
        active.get("runManifest") or (run_dir / "run_manifest.json"),
        "file",
    )
    expected_manifest = (run_dir / "run_manifest.json").resolve()
    if run_manifest_path is None or run_manifest_path != expected_manifest:
        raise ValueError("当前 Habitat run 必须使用 runDirectory 内的 run_manifest.json。")
    run_manifest = _read_json(run_manifest_path)
    if str(run_manifest.get("status", "") or "") != "completed":
        raise ValueError("当前 Habitat run 尚未标记 completed。")

    active_run_id = str(active.get("runId", "") or "").strip()
    manifest_run_id = str(run_manifest.get("runId", "") or "").strip()
    if not active_run_id or not manifest_run_id:
        raise ValueError("active_run 与 run_manifest 都必须声明非空 runId。")
    if active_run_id != manifest_run_id:
        raise ValueError("active_run 与 run_manifest 的 runId 不一致。")

    selected_keys = (
        "selectedHabitatCount",
        "habitatCount",
        "selectedK",
        "selectedHabitatK",
        "selected_k",
    )
    active_selected_k = _strict_habitat_k(
        _nested_value(active, selected_keys),
        "active_run",
    )
    manifest_selected_k = _strict_habitat_k(
        _nested_value(run_manifest, selected_keys),
        "run_manifest",
    )
    if active_selected_k != manifest_selected_k:
        raise ValueError("active_run 与 run_manifest 的 selectedK 不一致。")
    selected_k = active_selected_k
    run_id = active_run_id

    def verified_manifest_file(key: str, sha_key: str) -> Path:
        """Resolve and authenticate an immutable input declared by this run."""

        value = run_manifest.get(key)
        if not str(value or "").strip():
            raise ValueError("当前 Habitat run_manifest 缺少 %s。" % key)
        resolved = _resolved_current_run_path(root, value, "file")
        if resolved is None or not _is_below(resolved, run_dir):
            raise ValueError("当前 Habitat run 的 %s 路径无效。" % key)
        expected = str(run_manifest.get(sha_key, "") or "").strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
            raise ValueError("当前 Habitat run_manifest 缺少有效的 %s。" % sha_key)
        actual = _sha256(resolved).lower()
        if actual != expected:
            raise ValueError("当前 Habitat run 的 %s SHA-256 校验失败。" % key)
        return resolved

    selected_feature_path = verified_manifest_file(
        "selectedFeatureTable", "selectedFeatureTableSha256"
    )
    map_index_path = verified_manifest_file("mapIndex", "mapIndexSha256")
    cohort_split_path = verified_manifest_file("cohortSplit", "cohortSplitSha256")
    try:
        map_index = pd.read_csv(map_index_path, encoding="utf-8-sig")
    except Exception as exc:  # noqa: BLE001
        raise ValueError("当前 Habitat map index 无法读取：%s" % exc)
    if map_index.empty:
        raise ValueError("当前 Habitat map index 为空。")
    folded_columns = {
        str(column).strip().casefold(): column for column in map_index.columns
    }
    run_column = folded_columns.get("runid") or folded_columns.get("run_id")
    k_column = None
    for candidate in ("habitatk", "selectedk", "habitatcount", "k"):
        if candidate in folded_columns:
            k_column = folded_columns[candidate]
            break
    if run_column is None or k_column is None:
        raise ValueError("当前 Habitat map index 缺少 runId 或 habitatK 身份列。")
    run_values = map_index[run_column].astype(str).str.strip()
    if run_values.eq("").any() or not run_values.eq(run_id).all():
        raise ValueError("当前 Habitat map index 的 runId 与 active run 不一致。")
    numeric_k = pd.to_numeric(map_index[k_column], errors="coerce")
    if (
        numeric_k.isna().any()
        or ((numeric_k % 1) != 0).any()
        or (~numeric_k.between(2, 7)).any()
        or not (numeric_k == selected_k).any()
    ):
        raise ValueError("当前 Habitat map index 的 K 身份无效或缺少 selectedK。")

    return {
        "selectedK": selected_k,
        "selectedKSource": "active_run_and_run_manifest",
        "runId": run_id,
        "runDirectory": run_dir,
        "runManifestPath": run_manifest_path,
        "selectedFeatureTable": selected_feature_path,
        "mapIndexPath": map_index_path,
        "cohortSplitPath": cohort_split_path,
        "checkpointPath": checkpoint_path,
        "habitatSummaryPath": habitat_summary_path,
        "backendConfigPath": backend_path,
    }


def _sha256(path: Path) -> str:
    if not path.is_file():
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import font_manager

    for candidate in (
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
    ):
        if not candidate.exists():
            continue
        try:
            font_manager.fontManager.addfont(str(candidate))
            family = font_manager.FontProperties(fname=str(candidate)).get_name()
            matplotlib.rcParams["font.sans-serif"] = [family, "DejaVu Sans"]
            break
        except Exception:  # noqa: BLE001 - font setup must remain optional
            continue
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt

    return plt


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except Exception:  # noqa: BLE001
        return str(path).replace("\\", "/")


def _read_csv(path: Path) -> Optional[pd.DataFrame]:
    if not path.is_file():
        return None
    try:
        return pd.read_csv(path)
    except Exception:  # noqa: BLE001 - caller records an omitted artifact
        return None


def _jsonable(value):
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    try:
        import numpy as np

        if isinstance(value, np.generic):
            return value.item()
    except Exception:  # noqa: BLE001
        pass
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(_jsonable(payload), ensure_ascii=False, indent=2, sort_keys=False),
        encoding="utf-8",
    )


def _snapshot_model_outputs(
    root: Path,
    figure_dir: Path,
    run_dir: Optional[Path],
    payload: Dict[str, object],
) -> Optional[Path]:
    """Copy the current modeling bundle into a new immutable local version."""

    if run_dir is None or not run_dir.is_dir():
        return None
    snapshot_id = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    snapshot_dir = run_dir / "post_analysis" / ("model_%s" % snapshot_id)
    snapshot_dir.mkdir(parents=True, exist_ok=False)
    declared_sources = [
        (
            "manifest",
            "habitat_model_figure_manifest.json",
            figure_dir / "habitat_model_figure_manifest.json",
        )
    ]
    for key, record in dict(payload.get("artifactRecords", {}) or {}).items():
        if not isinstance(record, dict):
            continue
        raw_path = str(record.get("path", "") or "").strip()
        if not raw_path:
            continue
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            candidate = candidate.resolve()
            candidate.relative_to(figure_dir.resolve())
        except (OSError, ValueError):
            continue
        declared_sources.append(("output:%s" % key, candidate.name, candidate))
    for key, record in dict(payload.get("sourceArtifacts", {}) or {}).items():
        if not isinstance(record, dict):
            continue
        raw_path = str(record.get("path", "") or "").strip()
        if not raw_path:
            continue
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            candidate = candidate.resolve()
            candidate.relative_to(root.resolve())
        except (OSError, ValueError):
            continue
        declared_sources.append(
            ("source:%s" % key, "source_%s_%s" % (key, candidate.name), candidate)
        )
    records = []
    seen = set()
    for role, target_name, source in sorted(
        declared_sources,
        key=lambda item: (item[1].casefold(), item[0].casefold()),
    ):
        try:
            source = source.resolve()
        except OSError:
            continue
        if target_name.casefold() in seen or not source.is_file():
            continue
        seen.add(target_name.casefold())
        target = snapshot_dir / target_name
        shutil.copy2(str(source), str(target))
        records.append(
            {
                "role": role,
                "name": target_name,
                "path": _relative(target, root),
                "originalPath": _relative(source, root),
                "sha256": _sha256(target),
                "sizeBytes": int(target.stat().st_size),
            }
        )
    snapshot_manifest = snapshot_dir / "habitat_model_snapshot_manifest.json"
    _write_json(
        snapshot_manifest,
        {
            "schema": "huangsir.radiomics.habitat_model_snapshot.v1",
            "createdAt": datetime.now().isoformat(timespec="seconds"),
            "runId": str(payload.get("runId", "") or ""),
            "selectedK": payload.get("selectedK"),
            "sourceParameterFingerprint": payload.get("sourceParameterFingerprint", ""),
            "sourceManifest": "habitat_model_figure_manifest.json",
            "files": records,
            "automaticReuse": False,
        },
    )
    return snapshot_manifest


def _finalize_model_payload(
    root: Path,
    figure_dir: Path,
    manifest_path: Path,
    run_dir: Optional[Path],
    payload: Dict[str, object],
) -> Dict[str, object]:
    """Persist the current manifest and a fresh non-reused local snapshot."""

    _write_json(manifest_path, payload)
    snapshot = _snapshot_model_outputs(root, figure_dir, run_dir, payload)
    if snapshot is not None:
        payload["versionedSnapshotManifest"] = _relative(snapshot, root)
        payload["versionedSnapshotManifestSha256"] = _sha256(snapshot)
        _write_json(manifest_path, payload)
    return payload


def _figure_entry(
    figure_id: str,
    title_zh: str,
    title_en: str,
    caption: str,
    status: str,
    sources: Sequence[str],
    path: str = "",
    caveats: Optional[Sequence[str]] = None,
    evidence_status: str = "derived_from_observed_data",
) -> Dict[str, object]:
    return {
        "figureId": figure_id,
        "uiStage": "habitat_model_post_analysis",
        "titleZh": title_zh,
        "titleEn": title_en,
        "caption": caption,
        "path": path,
        "status": status,
        "sourceArtifacts": list(sources),
        "evidenceStatus": evidence_status,
        "caveats": list(caveats or []),
    }


def _omitted(
    figure_id: str,
    title_zh: str,
    title_en: str,
    caption: str,
    status: str,
    sources: Sequence[str],
    reason: str,
) -> Dict[str, object]:
    return _figure_entry(
        figure_id,
        title_zh,
        title_en,
        caption,
        status,
        sources,
        caveats=[reason],
        evidence_status="omitted",
    )


def _find_id_column(frame: pd.DataFrame) -> Optional[str]:
    candidates = [ID_COLUMN, "ID", "id", "patient_id", "patientId", "case_id", "caseId"]
    for candidate in candidates:
        if candidate in frame.columns:
            return candidate
    folded = {str(column).casefold(): str(column) for column in frame.columns}
    for candidate in candidates:
        if candidate.casefold() in folded:
            return folded[candidate.casefold()]
    return None


def _normal_label(value: object) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip().casefold()


def _positive_class(
    predictions: pd.DataFrame,
    analysis_summary: Optional[Dict[str, object]],
) -> Optional[object]:
    if "positive_class" in predictions.columns:
        values = predictions["positive_class"].dropna().unique().tolist()
        if len(values) == 1:
            return values[0]
    summary = analysis_summary if isinstance(analysis_summary, dict) else {}
    for key in ("positiveClass", "positive_class", "thresholdTargetClass"):
        if summary.get(key) not in (None, ""):
            return summary.get(key)
    labels = predictions.get("target", pd.Series(dtype=object)).dropna().unique().tolist()
    if len(labels) != 2:
        return None
    preferred = {"1", "true", "yes", "positive", "malignant", "恶性", "event"}
    for label in labels:
        if _normal_label(label) in preferred:
            return label
    return sorted(labels, key=lambda item: _normal_label(item))[-1]


def _habitat_columns(frame: pd.DataFrame, selected_k: int) -> Tuple[Dict[int, List[str]], Dict[str, Tuple[int, str]]]:
    groups: Dict[int, List[str]] = {index: [] for index in range(1, selected_k + 1)}
    parsed: Dict[str, Tuple[int, str]] = {}
    # A true single-timepoint column is preferred.  T0 columns are accepted only
    # for precomputed tables that explicitly name their sole timepoint T0.
    exact = []
    baseline = []
    for column in frame.columns:
        match = HABITAT_PATTERN.match(str(column))
        if not match:
            continue
        if int(match.group("k")) != int(selected_k):
            continue
        row = (str(column), int(match.group("habitat")), str(match.group("feature")))
        if match.group("timepoint"):
            baseline.append(row)
        else:
            exact.append(row)
    selected = exact if exact else baseline
    for column, habitat, feature in selected:
        groups[habitat].append(column)
        parsed[column] = (habitat, feature)
    return groups, parsed


def _numeric(frame: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    import numpy as np

    return pd.DataFrame(
        {
            str(column): pd.to_numeric(frame[column], errors="coerce")
            .astype(float)
            .replace([np.inf, -np.inf], np.nan)
            for column in columns
        },
        index=frame.index,
    )


def _composition_frame(
    features: pd.DataFrame,
    groups: Dict[int, List[str]],
    parsed: Dict[str, Tuple[int, str]],
    selected_k: int,
) -> Optional[pd.DataFrame]:
    import numpy as np

    columns = {}
    preferred = ("volume_ratio", "area_fraction", "volume_fraction")
    fallback = ("element_count", "pixel_count", "voxel_count", "area_mm2", "volume_mm3")
    for habitat in range(1, selected_k + 1):
        by_suffix = {parsed[column][1].casefold(): column for column in groups.get(habitat, [])}
        selected = next((by_suffix[item] for item in preferred if item in by_suffix), None)
        if selected is None:
            selected = next((by_suffix[item] for item in fallback if item in by_suffix), None)
        if selected is None:
            return None
        columns[habitat] = selected
    values = _numeric(features, [columns[index] for index in range(1, selected_k + 1)]).fillna(0.0)
    values.columns = ["H%d" % index for index in range(1, selected_k + 1)]
    values[values < 0] = 0.0
    totals = values.sum(axis=1).replace(0.0, np.nan)
    values = values.div(totals, axis=0)
    if values.dropna(how="all").empty:
        return None
    return values.fillna(0.0)


def _whole_tumor_features(
    features: pd.DataFrame,
    groups: Dict[int, List[str]],
    parsed: Dict[str, Tuple[int, str]],
    excluded: Iterable[str],
    selected_k: int,
) -> Tuple[pd.DataFrame, str, List[str]]:
    import numpy as np

    excluded_set = {str(item) for item in excluded}
    habitat_set = set(parsed)
    explicit = []
    for column in features.columns:
        name = str(column)
        lower = name.casefold()
        if name in excluded_set or name in habitat_set:
            continue
        if lower in {"target", "label", "class", "outcome", "split"}:
            continue
        if lower.startswith("habitat_k") and not lower.startswith("habitat_k%d_whole_" % selected_k):
            continue
        if any(token in lower for token in ("whole", "radiomics", "original_", "rad__")):
            values = pd.to_numeric(features[column], errors="coerce")
            if values.notna().any():
                explicit.append(name)
    if explicit:
        return _numeric(features, explicit), "explicit_whole_tumor_columns", []

    composition = _composition_frame(features, groups, parsed, selected_k)
    if composition is None:
        return pd.DataFrame(index=features.index), "unavailable", [
            "未发现独立 whole-tumor 特征，且无法从 H1-H%d 面积/体积构成计算聚合描述符。" % selected_k
        ]
    suffix_columns: Dict[str, Dict[int, str]] = {}
    for column, (habitat, suffix) in parsed.items():
        suffix_columns.setdefault(suffix, {})[habitat] = column
    result = pd.DataFrame(index=features.index)
    sum_suffixes = {"element_count", "pixel_count", "voxel_count", "area_mm2", "volume_mm3"}
    ignored = {"volume_ratio", "area_fraction", "volume_fraction"}
    for suffix, per_habitat in sorted(suffix_columns.items()):
        if len(per_habitat) != selected_k or suffix.casefold() in ignored:
            continue
        matrix = _numeric(features, [per_habitat[index] for index in range(1, selected_k + 1)])
        matrix.columns = ["H%d" % index for index in range(1, selected_k + 1)]
        if suffix.casefold() in sum_suffixes:
            result["whole_aggregate_%s" % suffix] = matrix.sum(axis=1, min_count=1)
        else:
            result["whole_aggregate_%s" % suffix] = (matrix * composition).sum(axis=1, min_count=1)
    result["whole_aggregate_habitat_entropy"] = -(
        composition.where(composition > 0.0, 1.0)
        * np.log(composition.where(composition > 0.0, 1.0))
    ).sum(axis=1)
    if result.empty:
        return result, "unavailable", ["无法计算 whole-tumor 聚合描述符。"]
    return result, "reconstructed_from_habitat_aggregates", [
        "未发现独立 whole-ROI 影像组学列；Whole-tumor 使用 H1-H%d 实测面积/体积加权聚合描述符，不能等同于独立 whole-ROI PyRadiomics 模型。" % selected_k
    ]


def _shared_oof_splits(y, sample_ids: Sequence[str]):
    import numpy as np
    from sklearn.model_selection import StratifiedKFold

    y_array = np.asarray(y).astype(int)
    counts = pd.Series(y_array).value_counts()
    if len(counts) != 2 or int(counts.min()) < 2:
        raise ValueError("二分类每一类至少需要 2 例才能生成同折 OOF 预测。")
    folds = min(5, int(counts.min()))
    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=RANDOM_STATE)
    splits = []
    assignment = np.full(len(y_array), -1, dtype=int)
    placeholder = np.zeros((len(y_array), 1), dtype=float)
    for fold_index, (train_index, test_index) in enumerate(splitter.split(placeholder, y_array), 1):
        assignment[test_index] = fold_index
        splits.append((train_index, test_index, fold_index))
    if (assignment < 1).any():
        raise ValueError("OOF 折分未覆盖全部患者。")
    return splits, assignment, folds


def _fixed_development_test_split(
    cohort: pd.DataFrame,
    y,
    split_table: pd.DataFrame,
) -> Tuple[List[Tuple[object, object, int]], object, object]:
    import numpy as np

    split_id = _find_id_column(split_table)
    role_column = next(
        (
            str(column)
            for column in split_table.columns
            if str(column).casefold() in {"cohort_role", "cohortrole", "role", "split"}
        ),
        None,
    )
    if split_id is None or role_column is None:
        raise ValueError("habitat_cohort_split.csv 缺少 ID/cohort_role 列。")
    working = split_table[[split_id, role_column]].copy()
    working["__habitat_join_id"] = working[split_id].map(_normal_label)
    if working["__habitat_join_id"].duplicated().any():
        raise ValueError("habitat_cohort_split.csv 的患者 ID 不唯一。")
    role_map = dict(zip(working["__habitat_join_id"], working[role_column].map(_normal_label)))
    roles = cohort["__habitat_join_id"].map(role_map)
    if roles.isna().any():
        raise ValueError("固定 split 未覆盖全部 habitat 特征患者。")
    development_names = {"development", "develop", "train", "training"}
    test_names = {"test", "testing", "validation", "heldout", "held-out"}
    development = np.where(roles.isin(development_names).values)[0]
    test = np.where(roles.isin(test_names).values)[0]
    unknown = sorted(set(roles.tolist()) - development_names - test_names)
    if unknown:
        raise ValueError("固定 split 含未知 cohort_role：%s。" % "、".join(unknown))
    if len(development) < 4 or len(test) < 2:
        raise ValueError("固定 split 的 development/test 样本不足。")
    y_array = np.asarray(y).astype(int)
    if len(np.unique(y_array[development])) != 2 or len(np.unique(y_array[test])) != 2:
        raise ValueError("固定 split 的 development 与 test 均必须包含两个类别。")
    assignment = np.zeros(len(cohort), dtype=int)
    assignment[test] = 1
    return [(development, test, 1)], assignment, test


def _fit_oof_model(
    model_name: str,
    matrix: pd.DataFrame,
    y,
    splits,
    evaluation_indices=None,
) -> Dict[str, object]:
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    X = matrix.copy()
    X.columns = [str(column) for column in X.columns]
    X = _numeric(X, list(X.columns))
    y_array = np.asarray(y).astype(int)
    probabilities = np.full(len(X), np.nan, dtype=float)
    shap_values = pd.DataFrame(0.0, index=X.index, columns=X.columns)
    scaled_values = pd.DataFrame(0.0, index=X.index, columns=X.columns)
    active_by_fold = []
    coefficients_by_fold = []
    for train_index, test_index, fold_index in splits:
        train = X.iloc[train_index]
        test = X.iloc[test_index]
        active = []
        medians = {}
        means = {}
        scales = {}
        for column in X.columns:
            train_values = train[column]
            finite = train_values.dropna()
            if finite.empty:
                continue
            median = float(finite.median())
            filled = train_values.fillna(median).astype(float)
            mean = float(filled.mean())
            scale = float(filled.std(ddof=0))
            if not math.isfinite(scale) or scale <= 1e-12:
                continue
            active.append(column)
            medians[column] = median
            means[column] = mean
            scales[column] = scale
        if not active:
            raise ValueError("%s 在 OOF fold %d 的训练折没有可用非恒定特征。" % (model_name, fold_index))
        median_series = pd.Series(medians)
        mean_series = pd.Series(means)
        scale_series = pd.Series(scales)
        train_scaled = (
            train[active].fillna(median_series) - mean_series
        ).div(scale_series)
        test_scaled = (
            test[active].fillna(median_series) - mean_series
        ).div(scale_series)
        estimator = LogisticRegression(
            C=1.0,
            penalty="l2",
            solver="liblinear",
            max_iter=4000,
            random_state=RANDOM_STATE,
        )
        estimator.fit(train_scaled.values, y_array[train_index])
        probabilities[test_index] = estimator.predict_proba(test_scaled.values)[:, 1]
        coefficients = estimator.coef_[0].astype(float)
        # Exact linear-logit SHAP with the fold's training distribution as the
        # background.  Standardized training means are approximately zero; use
        # their observed values instead of assuming exact floating-point zero.
        background = train_scaled.mean(axis=0)
        fold_shap = (test_scaled - background) * coefficients
        shap_values.loc[test.index, active] = fold_shap.values
        scaled_values.loc[test.index, active] = test_scaled.values
        active_by_fold.append({"fold": int(fold_index), "features": list(active)})
        coefficients_by_fold.append(
            {
                "fold": int(fold_index),
                "coefficients": {column: float(value) for column, value in zip(active, coefficients)},
            }
        )
    expected = (
        np.arange(len(X), dtype=int)
        if evaluation_indices is None
        else np.asarray(evaluation_indices).astype(int)
    )
    if not np.isfinite(probabilities[expected]).all():
        raise ValueError("%s 没有为全部评估患者生成概率。" % model_name)
    return {
        "probabilities": probabilities,
        "shap": shap_values,
        "scaled": scaled_values,
        "activeByFold": active_by_fold,
        "coefficientsByFold": coefficients_by_fold,
        "sourceFeatureCount": int(X.shape[1]),
    }


def _classification_metrics(y, probability) -> Dict[str, float]:
    import numpy as np
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        balanced_accuracy_score,
        brier_score_loss,
        confusion_matrix,
        roc_auc_score,
    )

    y_array = np.asarray(y).astype(int)
    probability_array = np.asarray(probability).astype(float)
    predicted = (probability_array >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_array, predicted, labels=[0, 1]).ravel()
    return {
        "auc": float(roc_auc_score(y_array, probability_array)),
        "averagePrecision": float(average_precision_score(y_array, probability_array)),
        "brierScore": float(brier_score_loss(y_array, probability_array)),
        "accuracyAt0_5": float(accuracy_score(y_array, predicted)),
        "balancedAccuracyAt0_5": float(balanced_accuracy_score(y_array, predicted)),
        "sensitivityAt0_5": float(tp / max(1, tp + fn)),
        "specificityAt0_5": float(tn / max(1, tn + fp)),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


def _save_figure(fig, path: Path) -> None:
    plt = _plt()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _plot_bootstrap_rank(
    y,
    predictions: Dict[str, object],
    output_path: Path,
    table_path: Path,
    colors: Sequence[str],
    model_order: Sequence[str],
    iterations: int = 1000,
) -> bool:
    import numpy as np
    from sklearn.metrics import roc_auc_score

    names = [name for name in model_order if name in predictions]
    if len(names) < 2:
        return False
    y_array = np.asarray(y).astype(int)
    matrix = np.column_stack([np.asarray(predictions[name]).astype(float) for name in names])
    rng = np.random.RandomState(RANDOM_STATE)
    ranks = np.zeros((len(names), len(names)), dtype=int)
    successful = 0
    attempts = 0
    while successful < iterations and attempts < iterations * 10:
        attempts += 1
        indices = rng.randint(0, len(y_array), len(y_array))
        if len(np.unique(y_array[indices])) != 2:
            continue
        aucs = [roc_auc_score(y_array[indices], matrix[indices, column]) for column in range(len(names))]
        order = sorted(range(len(names)), key=lambda index: (-float(aucs[index]), names[index]))
        for rank, model_index in enumerate(order):
            ranks[model_index, rank] += 1
        successful += 1
    if successful < max(100, iterations // 2):
        return False
    probabilities = ranks.astype(float) / float(successful)
    rows = []
    for model_index, name in enumerate(names):
        for rank in range(len(names)):
            rows.append(
                {
                    "model": name,
                    "rank": rank + 1,
                    "probability": float(probabilities[model_index, rank]),
                    "successfulBootstrapSamples": int(successful),
                    "randomState": RANDOM_STATE,
                }
            )
    pd.DataFrame(rows).to_csv(table_path, index=False, encoding="utf-8-sig")
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8.6, max(4.5, 0.62 * len(names) + 1.5)))
    left = np.zeros(len(names), dtype=float)
    y_positions = np.arange(len(names))
    cmap = plt.get_cmap("YlGnBu")
    for rank in range(len(names)):
        values = probabilities[:, rank]
        ax.barh(
            y_positions,
            values,
            left=left,
            color=cmap(0.28 + 0.66 * rank / max(1, len(names) - 1)),
            edgecolor="white",
            linewidth=0.45,
            label="Rank %d" % (rank + 1),
        )
        left += values
    ax.set_yticks(y_positions)
    ax.set_yticklabels(names)
    ax.invert_yaxis()
    ax.set_xlim(0.0, 1.0)
    ax.set_xlabel("Bootstrap rank probability")
    ax.set_title("Habitat model rank probability")
    ax.legend(frameon=False, bbox_to_anchor=(1.02, 1.0), loc="upper left", fontsize=8)
    ax.grid(axis="x", color="#E7EBEF", linewidth=0.7)
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True


def _plot_confusion_grid(y, predictions: Dict[str, object], output_path: Path, model_order: Sequence[str]) -> bool:
    import numpy as np
    from sklearn.metrics import confusion_matrix

    names = [name for name in model_order if name in predictions]
    if not names:
        return False
    plt = _plt()
    columns = 4 if len(names) > 6 else 3
    rows = int(math.ceil(len(names) / float(columns)))
    fig, axes = plt.subplots(
        rows,
        columns,
        figsize=(3.35 * columns, 3.45 * rows),
        squeeze=False,
        constrained_layout=True,
    )
    y_array = np.asarray(y).astype(int)
    for index, name in enumerate(names):
        ax = axes[index // columns][index % columns]
        predicted = (np.asarray(predictions[name]).astype(float) >= 0.5).astype(int)
        matrix = confusion_matrix(y_array, predicted, labels=[0, 1])
        ax.imshow(matrix, cmap="Blues", vmin=0, vmax=max(1, int(matrix.max())))
        for row in range(2):
            for column in range(2):
                ax.text(column, row, str(int(matrix[row, column])), ha="center", va="center", fontsize=12)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["Negative", "Positive"])
        ax.set_yticks([0, 1])
        ax.set_yticklabels(["Negative", "Positive"])
        ax.set_xlabel("Predicted (threshold 0.5)")
        ax.set_ylabel("True")
        ax.set_title(name)
    for index in range(len(names), rows * columns):
        axes[index // columns][index % columns].axis("off")
    fig.suptitle("Shared-split evaluation confusion matrices", fontsize=15, y=1.01)
    _save_figure(fig, output_path)
    return True


def _plot_net_benefit(
    y,
    predictions: Dict[str, object],
    output_path: Path,
    table_path: Path,
    model_order: Sequence[str],
    evaluation_cohort: str,
) -> bool:
    import numpy as np

    try:
        from medradiomics.pipeline.step4_modeling_validation.research_analysis import decision_curve_points
    except Exception:  # noqa: BLE001
        return False
    names = [name for name in model_order if name in predictions]
    if not names:
        return False
    rows = []
    matrix = []
    thresholds = None
    for name in names:
        model_thresholds, model_values, _ = decision_curve_points(y, predictions[name])
        thresholds = model_thresholds
        matrix.append(model_values)
        rows.extend(
            {
                "model": name,
                "threshold": float(threshold),
                "netBenefit": float(value),
                "evaluationCohort": evaluation_cohort,
            }
            for threshold, value in zip(model_thresholds, model_values)
        )
    pd.DataFrame(rows).to_csv(table_path, index=False, encoding="utf-8-sig")
    values = np.asarray(matrix, dtype=float)
    finite = values[np.isfinite(values)]
    if not finite.size:
        return False
    bound = max(abs(float(np.nanpercentile(finite, 2))), abs(float(np.nanpercentile(finite, 98))), 1e-6)
    plt = _plt()
    fig, ax = plt.subplots(figsize=(10.0, max(4.4, 0.55 * len(names) + 1.7)))
    image = ax.imshow(values, aspect="auto", cmap="RdYlGn_r", vmin=-bound, vmax=bound)
    positions = np.linspace(0, len(thresholds) - 1, 7).astype(int)
    ax.set_xticks(positions)
    ax.set_xticklabels(["%.2f" % float(thresholds[index]) for index in positions])
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names)
    ax.set_xlabel("Threshold probability")
    ax.set_title("Net benefit heatmap (shared evaluation cohort)")
    bar = fig.colorbar(image, ax=ax, fraction=0.025, pad=0.025)
    bar.set_label("Net benefit")
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True


def _plot_river(
    composition: pd.DataFrame,
    probability,
    output_path: Path,
    colors: Sequence[str],
    selected_k: int,
) -> bool:
    import numpy as np

    if composition is None or len(composition) < 2:
        return False
    probability_array = np.asarray(probability).astype(float)
    order = np.argsort(probability_array)
    data = composition.iloc[order].values.astype(float).T
    risk = probability_array[order]
    x = np.arange(len(order))
    plt = _plt()
    fig, ax = plt.subplots(figsize=(11.0, 5.0))
    ax.stackplot(x, data, labels=["H%d" % index for index in range(1, selected_k + 1)], colors=colors[:selected_k], alpha=0.96)
    ax.set_xlim(0, max(1, len(order) - 1))
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Patients sorted by Habitat-fusion evaluation risk")
    ax.set_ylabel("Habitat composition")
    twin = ax.twinx()
    twin.plot(x, risk, color="#20262D", linewidth=1.8, label="Evaluation risk")
    twin.set_ylim(0.0, 1.0)
    twin.set_ylabel("Predicted positive probability")
    ax.set_title("Patient habitat-composition river")
    handles, labels = ax.get_legend_handles_labels()
    handles2, labels2 = twin.get_legend_handles_labels()
    ax.legend(handles + handles2, labels + labels2, frameon=False, ncol=6, loc="upper center", bbox_to_anchor=(0.5, 1.16))
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True


def _plot_risk_landscape(
    composition: pd.DataFrame,
    probability,
    output_path: Path,
) -> bool:
    import numpy as np

    if composition is None or len(composition) < 3:
        return False
    probability_array = np.asarray(probability).astype(float)
    clipped = np.clip(probability_array, 1e-6, 1.0 - 1e-6)
    score = np.log(clipped / (1.0 - clipped))
    values = composition.values.astype(float)
    safe = np.where(values > 0.0, values, 1.0)
    entropy = -np.sum(np.where(values > 0.0, values * np.log(safe), 0.0), axis=1)
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8.2, 5.6))
    scatter = ax.scatter(score, entropy, c=probability_array, cmap="magma_r", s=38, alpha=0.78, edgecolor="#397DA5", linewidth=0.5)
    ax.axvline(0.0, color="#8C8C86", linestyle="--", linewidth=1.0)
    ax.set_xlabel("Habitat score (evaluation log-odds)")
    ax.set_ylabel("Habitat diversity (Shannon entropy)")
    ax.set_title("Habitat risk landscape")
    bar = fig.colorbar(scatter, ax=ax, fraction=0.035, pad=0.03)
    bar.set_label("Evaluation positive probability")
    ax.grid(color="#E7EBEF", linewidth=0.65)
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True


def _aggregate_shap_by_habitat(shap_frame: pd.DataFrame, parsed: Dict[str, Tuple[int, str]], selected_k: int) -> pd.DataFrame:
    result = pd.DataFrame(index=shap_frame.index)
    for habitat in range(1, selected_k + 1):
        columns = [column for column in shap_frame.columns if parsed.get(str(column), (None, ""))[0] == habitat]
        result["H%d" % habitat] = shap_frame[columns].sum(axis=1) if columns else 0.0
    return result


def _plot_shap_waterfall(
    aggregate: pd.DataFrame,
    probability,
    output_path: Path,
    colors: Sequence[str],
    selected_k: int,
) -> bool:
    import numpy as np

    if aggregate.empty:
        return False
    order = np.argsort(np.asarray(probability).astype(float))
    values = aggregate.iloc[order].values.astype(float)
    x = np.arange(len(values))
    positive_bottom = np.zeros(len(values), dtype=float)
    negative_bottom = np.zeros(len(values), dtype=float)
    plt = _plt()
    fig, ax = plt.subplots(figsize=(11.0, 4.8))
    for habitat in range(selected_k):
        current = values[:, habitat]
        positive = np.where(current > 0.0, current, 0.0)
        negative = np.where(current < 0.0, current, 0.0)
        ax.bar(x, positive, bottom=positive_bottom, width=1.0, color=colors[habitat], label="H%d" % (habitat + 1))
        ax.bar(x, negative, bottom=negative_bottom, width=1.0, color=colors[habitat])
        positive_bottom += positive
        negative_bottom += negative
    ax.axhline(0.0, color="#383D42", linewidth=0.8)
    ax.set_xlim(-1, len(values))
    ax.set_xlabel("Patients sorted by Habitat-fusion evaluation risk")
    ax.set_ylabel("Evaluation linear-logit SHAP contribution")
    ax.set_title("Habitat SHAP stacked waterfall")
    ax.legend(frameon=False, ncol=min(selected_k, 7), loc="upper center", bbox_to_anchor=(0.5, 1.15))
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True


def _plot_force_strip(
    aggregate: pd.DataFrame,
    probability,
    output_path: Path,
    selected_k: int,
) -> bool:
    import numpy as np

    if aggregate.empty:
        return False
    order = np.argsort(np.asarray(probability).astype(float))
    values = aggregate.iloc[order].values.astype(float).T
    finite = np.abs(values[np.isfinite(values)])
    bound = float(np.nanpercentile(finite, 98)) if finite.size else 1.0
    bound = max(bound, 1e-6)
    plt = _plt()
    fig, ax = plt.subplots(figsize=(11.0, 3.5))
    image = ax.imshow(values, aspect="auto", cmap="RdBu_r", vmin=-bound, vmax=bound)
    ax.set_yticks(range(selected_k))
    ax.set_yticklabels(["H%d" % index for index in range(1, selected_k + 1)])
    ax.set_xlabel("Patients sorted by Habitat-fusion evaluation risk")
    ax.set_title("Habitat SHAP force strip")
    bar = fig.colorbar(image, ax=ax, fraction=0.018, pad=0.02)
    bar.set_label("Evaluation linear-logit contribution")
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True


def _phenotype_matrix(
    features: pd.DataFrame,
    groups: Dict[int, List[str]],
    parsed: Dict[str, Tuple[int, str]],
    composition: Optional[pd.DataFrame],
    selected_k: int,
) -> Tuple[pd.DataFrame, List[str]]:
    import numpy as np

    concepts = [
        ("Area", ("volume_ratio", "area_fraction", "volume_fraction", "area_mm2", "volume_mm3")),
        ("Entropy", ("texture_entropy", "entropy")),
        ("Signal", ("mean_intensity", "mean")),
        ("Heterogeneity", ("std_intensity", "std")),
        ("Boundary", ("boundary_contact", "edge")),
    ]
    raw = pd.DataFrame(index=["H%d" % index for index in range(1, selected_k + 1)])
    caveats = []
    for concept, suffixes in concepts:
        values = []
        for habitat in range(1, selected_k + 1):
            if concept == "Area" and composition is not None:
                values.append(float(composition["H%d" % habitat].mean()))
                continue
            candidates = []
            for column in groups.get(habitat, []):
                suffix = parsed[column][1].casefold()
                if suffix in suffixes or any(suffix.endswith("_" + token) for token in suffixes):
                    candidates.append(column)
            if not candidates:
                values.append(float("nan"))
            else:
                numeric = _numeric(features, candidates)
                values.append(float(numeric.mean(axis=1).mean()))
        raw[concept] = values
    normalized = raw.copy()
    for column in normalized.columns:
        values = pd.to_numeric(normalized[column], errors="coerce").astype(float)
        finite = values[np.isfinite(values)]
        if finite.empty:
            normalized[column] = np.nan
            caveats.append("%s 无可用特征列。" % column)
            continue
        low, high = float(finite.min()), float(finite.max())
        normalized[column] = (values - low) / (high - low) if high > low else 0.5
    return normalized, caveats


def _plot_phenotype_bubble(matrix: pd.DataFrame, output_path: Path, colors: Sequence[str]) -> bool:
    import numpy as np

    if matrix.empty or not np.isfinite(matrix.values.astype(float)).any():
        return False
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8.6, 5.0))
    for row, habitat in enumerate(matrix.index):
        for column, concept in enumerate(matrix.columns):
            value = float(matrix.loc[habitat, concept])
            if not math.isfinite(value):
                continue
            ax.scatter(column, row, s=120 + value * 1050, color=colors[row % len(colors)], alpha=0.86, edgecolor="white", linewidth=0.8)
            ax.text(column, row, "%.2f" % value, ha="center", va="center", fontsize=8)
    ax.set_xticks(range(len(matrix.columns)))
    ax.set_xticklabels(list(matrix.columns), rotation=25, ha="right")
    ax.set_yticks(range(len(matrix.index)))
    ax.set_yticklabels(list(matrix.index))
    ax.invert_yaxis()
    ax.set_xlim(-0.7, len(matrix.columns) - 0.3)
    ax.set_ylim(len(matrix.index) - 0.3, -0.7)
    ax.set_title("Habitat phenotype-feature matrix")
    ax.grid(color="#E7EBEF", linewidth=0.7)
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True


def _plot_outcome_matrices(
    y,
    probability,
    composition: pd.DataFrame,
    aggregate_shap: pd.DataFrame,
    output_path: Path,
    table_path: Path,
    selected_k: int,
) -> bool:
    import numpy as np

    if composition is None or aggregate_shap.empty:
        return False
    y_array = np.asarray(y).astype(int)
    predicted = (np.asarray(probability).astype(float) >= 0.5).astype(int)
    labels = np.where((y_array == 0) & (predicted == 0), "TN", np.where((y_array == 1) & (predicted == 1), "TP", np.where((y_array == 0) & (predicted == 1), "FP", "FN")))
    order = ["TN", "TP", "FP", "FN"]
    composition_rows = []
    contribution_rows = []
    for label in order:
        mask = labels == label
        composition_rows.append(composition.loc[mask].mean(axis=0) if mask.any() else pd.Series([float("nan")] * selected_k, index=composition.columns))
        contribution_rows.append(aggregate_shap.loc[mask].mean(axis=0) if mask.any() else pd.Series([float("nan")] * selected_k, index=aggregate_shap.columns))
    composition_matrix = pd.DataFrame(composition_rows, index=order)
    contribution_matrix = pd.DataFrame(contribution_rows, index=order)
    rows = []
    for outcome in order:
        for habitat in composition.columns:
            rows.append(
                {
                    "outcome": outcome,
                    "habitat": habitat,
                    "meanComposition": composition_matrix.loc[outcome, habitat],
                    "meanShapContribution": contribution_matrix.loc[outcome, habitat],
                    "threshold": 0.5,
                    "patients": int((labels == outcome).sum()),
                }
            )
    pd.DataFrame(rows).to_csv(table_path, index=False, encoding="utf-8-sig")
    plt = _plt()
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.8))
    image_a = axes[0].imshow(composition_matrix.values.astype(float), cmap="YlGnBu", vmin=0.0, vmax=max(1e-6, float(np.nanmax(composition_matrix.values))))
    bound = max(1e-6, float(np.nanpercentile(np.abs(contribution_matrix.values.astype(float)), 98)))
    image_b = axes[1].imshow(contribution_matrix.values.astype(float), cmap="RdBu_r", vmin=-bound, vmax=bound)
    for ax, matrix, title in ((axes[0], composition_matrix, "Habitat composition"), (axes[1], contribution_matrix, "Habitat contribution")):
        ax.set_xticks(range(selected_k))
        ax.set_xticklabels(["H%d" % index for index in range(1, selected_k + 1)])
        ax.set_yticks(range(4))
        ax.set_yticklabels(order)
        ax.set_title(title)
        for row in range(4):
            for column in range(selected_k):
                value = float(matrix.iloc[row, column])
                ax.text(column, row, "%.2f" % value if math.isfinite(value) else "NA", ha="center", va="center", fontsize=8)
    fig.colorbar(image_a, ax=axes[0], fraction=0.035, pad=0.03, label="Mean fraction")
    fig.colorbar(image_b, ax=axes[1], fraction=0.035, pad=0.03, label="Mean evaluation SHAP")
    fig.suptitle("Correct and incorrect classification strata (threshold 0.5)")
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True


def _plot_signature_network(
    features: pd.DataFrame,
    parsed: Dict[str, Tuple[int, str]],
    shap_frame: pd.DataFrame,
    output_path: Path,
    table_path: Path,
    colors: Sequence[str],
    selected_k: int,
) -> Tuple[bool, str]:
    import numpy as np

    adjacency = [
        str(column)
        for column in features.columns
        if str(column).casefold().startswith("habitat_k%d_" % selected_k)
        and any(token in str(column).casefold() for token in ADJACENCY_TOKENS)
    ]
    if not adjacency:
        return False, "habitat_features.csv 未包含 adjacency/transition/interaction 特征列；未用相关性伪造空间邻接。"
    edge_values: Dict[Tuple[int, int], List[float]] = {}
    pair_pattern = re.compile(r"(?:^|_)h([1-7])_h([1-7])(?:_|$)", re.IGNORECASE)
    for column in adjacency:
        match = pair_pattern.search(str(column))
        if not match:
            continue
        first, second = int(match.group(1)), int(match.group(2))
        if first == second or first > selected_k or second > selected_k:
            continue
        pair = tuple(sorted((first, second)))
        value = float(pd.to_numeric(features[column], errors="coerce").mean())
        if math.isfinite(value):
            edge_values.setdefault(pair, []).append(abs(value))
    if not edge_values:
        return False, "邻接特征列无法解析为 H1-H%d 成对关系；未绘制替代网络。" % selected_k
    edges = {pair: float(np.mean(values)) for pair, values in edge_values.items()}
    rows = [{"habitatA": "H%d" % pair[0], "habitatB": "H%d" % pair[1], "meanAbsoluteAdjacency": value} for pair, value in sorted(edges.items())]
    pd.DataFrame(rows).to_csv(table_path, index=False, encoding="utf-8-sig")
    plt = _plt()
    fig, ax = plt.subplots(figsize=(9.2, 6.2))
    angles = np.linspace(0.0, 2.0 * np.pi, selected_k + 1)[:-1] + np.pi / 2.0
    positions = {index + 1: (math.cos(angle), math.sin(angle)) for index, angle in enumerate(angles)}
    maximum = max(edges.values()) or 1.0
    for (first, second), value in edges.items():
        x_values = [positions[first][0], positions[second][0]]
        y_values = [positions[first][1], positions[second][1]]
        ax.plot(x_values, y_values, color="#7C8791", alpha=0.35 + 0.55 * value / maximum, linewidth=0.8 + 5.2 * value / maximum)
    for habitat in range(1, selected_k + 1):
        x_value, y_value = positions[habitat]
        ax.scatter([x_value], [y_value], s=1250, color=colors[habitat - 1], edgecolor="white", linewidth=1.5, zorder=3)
        ax.text(x_value, y_value, "H%d" % habitat, ha="center", va="center", color="white", fontweight="bold", zorder=4)
    importance = shap_frame.abs().mean().sort_values(ascending=False).head(8)
    text = "Top mean |evaluation SHAP|\n" + "\n".join("%s  %.3f" % (str(name)[-38:], float(value)) for name, value in importance.items())
    ax.text(1.35, 0.9, text, ha="left", va="top", fontsize=8.5, bbox={"facecolor": "#F5F7F9", "edgecolor": "#DCE2E7", "boxstyle": "round,pad=0.5"})
    ax.set_xlim(-1.45, 2.45)
    ax.set_ylim(-1.35, 1.35)
    ax.axis("off")
    ax.set_title("Habitat adjacency signature and top evaluation SHAP features")
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True, ""


def _plot_patient_embedding(
    features: pd.DataFrame,
    groups: Dict[int, List[str]],
    parsed: Dict[str, Tuple[int, str]],
    output_path: Path,
    table_path: Path,
    colors: Sequence[str],
    selected_k: int,
) -> Tuple[bool, str, str]:
    import numpy as np

    try:
        import umap
    except Exception:  # noqa: BLE001
        return False, "omitted_missing_dependency", "缺少 umap-learn；按证据规则未用 PCA 冒充 UMAP。"
    suffixes = set(parsed[column][1] for column in groups.get(1, []))
    for habitat in range(2, selected_k + 1):
        suffixes &= set(parsed[column][1] for column in groups.get(habitat, []))
    excluded = {"volume_ratio", "element_count", "pixel_count", "voxel_count", "area_mm2", "volume_mm3"}
    suffixes = sorted(suffix for suffix in suffixes if suffix.casefold() not in excluded)
    if len(suffixes) < 2 or len(features) < 4:
        return False, "omitted_insufficient_data", "患者级 UMAP 至少需要 2 个共享亚区特征和 4 名患者。"
    by_habitat = {habitat: {parsed[column][1]: column for column in groups[habitat]} for habitat in range(1, selected_k + 1)}
    rows = []
    patient_indices = []
    habitat_labels = []
    for patient_index in range(len(features)):
        for habitat in range(1, selected_k + 1):
            rows.append([pd.to_numeric(pd.Series([features.iloc[patient_index][by_habitat[habitat][suffix]]]), errors="coerce").iloc[0] for suffix in suffixes])
            patient_indices.append(patient_index)
            habitat_labels.append(habitat)
    matrix = np.asarray(rows, dtype=float)
    finite = np.isfinite(matrix)
    medians = np.nanmedian(matrix, axis=0)
    medians[~np.isfinite(medians)] = 0.0
    matrix = np.where(finite, matrix, medians)
    means = matrix.mean(axis=0)
    scales = matrix.std(axis=0)
    scales[scales <= 1e-12] = 1.0
    matrix = (matrix - means) / scales
    neighbors = min(15, max(2, len(matrix) - 1))
    reducer = umap.UMAP(n_components=2, n_neighbors=neighbors, min_dist=0.15, metric="euclidean", random_state=RANDOM_STATE)
    coordinates = reducer.fit_transform(matrix)
    output = pd.DataFrame(
        {
            "patientIndex": patient_indices,
            "habitat": ["H%d" % value for value in habitat_labels],
            "UMAP1": coordinates[:, 0],
            "UMAP2": coordinates[:, 1],
            "randomState": RANDOM_STATE,
        }
    )
    output.to_csv(table_path, index=False, encoding="utf-8-sig")
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8.6, 6.4))
    for patient_index in sorted(set(patient_indices)):
        mask = output["patientIndex"] == patient_index
        ax.plot(output.loc[mask, "UMAP1"], output.loc[mask, "UMAP2"], color="#B7C1C9", alpha=0.15, linewidth=0.55)
    for habitat in range(1, selected_k + 1):
        mask = output["habitat"] == "H%d" % habitat
        ax.scatter(output.loc[mask, "UMAP1"], output.loc[mask, "UMAP2"], s=15, alpha=0.68, color=colors[habitat - 1], label="H%d" % habitat)
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")
    ax.set_title("Patient-level multi-habitat embedding")
    ax.legend(frameon=False, ncol=min(selected_k, 7), loc="upper center", bbox_to_anchor=(0.5, 1.10))
    fig.tight_layout()
    _save_figure(fig, output_path)
    return True, "generated", ""


def render_habitat_model_figures(
    output_dir,
    analysis_summary,
    colors=None,
) -> Dict[str, object]:
    """Render evidence-bound single-timepoint selected-K habitat model figures.

    Parameters
    ----------
    output_dir:
        Pipeline run root containing ``habitat_features.csv`` and ``analysis``.
    analysis_summary:
        Classification analysis summary dictionary.  It is used only for task
        and positive-class metadata; persisted prediction tables remain the
        row-level evidence source.
    colors:
        Optional H1-HK palette (K=2..7).

    Returns
    -------
    dict
        Manifest payload.  It is also written to
        ``analysis/habitat_figures/habitat_model_figure_manifest.json``.
    """
    import numpy as np

    root = Path(output_dir)
    figure_dir = root / "analysis" / "habitat_figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = figure_dir / "habitat_model_figure_manifest.json"
    model_prefixes = (
        "habitat_model_",
        "habitat_net_benefit",
        "habitat_composition_",
        "habitat_risk_",
        "habitat_fusion_",
        "habitat_shap_",
        "habitat_phenotype_",
        "habitat_outcome_",
        "habitat_signature_",
        "habitat_patient_level_",
    )
    for stale in figure_dir.iterdir():
        if stale.is_file() and stale.name.startswith(model_prefixes):
            stale.unlink()
    summary = analysis_summary if isinstance(analysis_summary, dict) else {}
    try:
        run_contract = _run_contract(root, summary)
    except ValueError as exc:
        payload = {
            "schema": "huangsir.radiomics.habitat_model_figure_manifest.v2",
            "status": "omitted",
            "figures": [_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "selectedK 必须来自当前运行契约且位于 2–7。", "omitted_invalid_run_contract", [], str(exc))],
            "artifacts": {},
        }
        return _finalize_model_payload(root, figure_dir, manifest_path, None, payload)
    selected_k = int(run_contract["selectedK"])
    model_order = _model_order(selected_k)
    palette = list(colors or DEFAULT_COLORS)
    if len(palette) < selected_k:
        palette = (palette + DEFAULT_COLORS)[:selected_k]
    else:
        palette = palette[:selected_k]

    feature_path = run_contract["selectedFeatureTable"]
    evaluation_path = root / "analysis" / "classification_predictions.csv"
    apparent_path = root / "analysis" / "final_model_apparent_predictions.csv"
    map_index_path = run_contract["mapIndexPath"]
    split_path = run_contract["cohortSplitPath"]
    sources = {
        "features": _relative(feature_path, root),
        "evaluation": _relative(evaluation_path, root),
        "apparent": _relative(apparent_path, root),
        "mapIndex": _relative(map_index_path, root),
        "cohortSplit": _relative(split_path, root),
    }
    source_records = {
        key: {"path": value, "sha256": _sha256(path)}
        for key, value, path in (
            ("features", sources["features"], feature_path),
            ("evaluation", sources["evaluation"], evaluation_path),
            ("apparent", sources["apparent"], apparent_path),
            ("mapIndex", sources["mapIndex"], map_index_path),
            ("cohortSplit", sources["cohortSplit"], split_path),
            ("checkpoint", _relative(run_contract["checkpointPath"], root), run_contract["checkpointPath"]),
            ("habitatSummary", _relative(run_contract["habitatSummaryPath"], root), run_contract["habitatSummaryPath"]),
            ("backendConfig", _relative(run_contract["backendConfigPath"], root), run_contract["backendConfigPath"]),
        )
    }
    entries: List[Dict[str, object]] = []
    artifacts: Dict[str, str] = {}
    payload: Dict[str, object] = {
        "schema": "huangsir.radiomics.habitat_model_figure_manifest.v2",
        "analysisType": "single_timepoint_selected_k_classification_post_analysis",
        "runId": run_contract["runId"],
        "selectedK": selected_k,
        "selectedKSource": run_contract["selectedKSource"],
        "sourceArtifacts": source_records,
        "reusePolicy": "current_run_explicit_artifacts_only",
        "reuseGuard": "no_implicit_reuse_renderer_recomputes_from_declared_current_run_sources",
        "manifestPath": _relative(manifest_path, root),
        "figures": entries,
        "artifacts": artifacts,
    }

    features = _read_csv(feature_path)
    evaluation = _read_csv(evaluation_path)
    apparent = _read_csv(apparent_path)
    if str(summary.get("task", "classification")).casefold() not in ("", "classification"):
        reason = "analysis_summary.task 不是 classification。"
        entries.append(_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "仅支持二分类单时间点 selected-K 后置分析。", "omitted_incompatible_task", list(sources.values()), reason))
        payload["status"] = "omitted"
        return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)
    if features is None or apparent is None:
        missing = []
        if features is None:
            missing.append(sources["features"])
        if apparent is None:
            missing.append(sources["apparent"])
        reason = "缺少或无法读取必要源文件：%s。" % "、".join(missing)
        entries.append(_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "需要患者级 selected-K 特征与分类标签。", "omitted_missing_source_artifact", list(sources.values()), reason))
        payload["status"] = "omitted"
        return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)

    feature_id = _find_id_column(features)
    apparent_id = _find_id_column(apparent)
    if feature_id is None or apparent_id is None or "target" not in apparent.columns:
        reason = "habitat_features 或 apparent predictions 缺少唯一患者 ID/target 列。"
        entries.append(_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "需要可核对的一对一患者连接。", "omitted_invalid_source_schema", [sources["features"], sources["apparent"]], reason))
        payload["status"] = "omitted"
        return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)
    features = features.copy()
    apparent = apparent.copy()
    features["__habitat_join_id"] = features[feature_id].map(_normal_label)
    apparent["__habitat_join_id"] = apparent[apparent_id].map(_normal_label)
    if features["__habitat_join_id"].duplicated().any() or apparent["__habitat_join_id"].duplicated().any():
        reason = "患者 ID 在源表中不唯一；为避免错配未生成模型。"
        entries.append(_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "患者级连接必须是一对一。", "omitted_invalid_source_schema", [sources["features"], sources["apparent"]], reason))
        payload["status"] = "omitted"
        return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)
    label_columns = ["__habitat_join_id", "target"]
    if "positive_class" in apparent.columns:
        label_columns.append("positive_class")
    cohort = features.merge(apparent[label_columns], on="__habitat_join_id", how="inner", validate="one_to_one")
    cohort = cohort.sort_values("__habitat_join_id").reset_index(drop=True)
    positive_source = evaluation if evaluation is not None and "target" in evaluation.columns else apparent
    positive = _positive_class(positive_source, summary)
    labels = cohort["target"].dropna().unique().tolist()
    positive_matches = [
        value for value in labels if _normal_label(value) == _normal_label(positive)
    ] if positive is not None else []
    if positive is None or len(labels) != 2 or len(positive_matches) != 1:
        reason = "仅支持有明确正类的二分类；当前 target 类别数=%d。" % len(labels)
        entries.append(_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "需要明确二分类正类。", "omitted_incompatible_task", [sources["features"], sources["apparent"]], reason))
        payload["status"] = "omitted"
        return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)
    positive = positive_matches[0]
    y = np.asarray([1 if _normal_label(value) == _normal_label(positive) else 0 for value in cohort["target"]], dtype=int)
    negative = next(
        value for value in labels if _normal_label(value) != _normal_label(positive)
    )
    groups, parsed = _habitat_columns(cohort, selected_k)
    missing_habitats = [index for index in range(1, selected_k + 1) if not groups.get(index)]
    if missing_habitats:
        reason = "habitat_features.csv 缺少 K=%d 的 %s 特征列。" % (selected_k, "、".join("H%d" % value for value in missing_habitats))
        entries.append(_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "需要完整 H1-HK selected-K 特征。", "omitted_missing_source_artifact", [sources["features"]], reason))
        payload["status"] = "omitted"
        return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)
    split_table = _read_csv(split_path)
    try:
        if split_path.is_file():
            if split_table is None:
                raise ValueError("固定 split 文件存在但无法读取；拒绝回退 OOF。")
            splits, fold_assignment, evaluation_indices = _fixed_development_test_split(cohort, y, split_table)
            fold_count = 1
            evaluation_cohort = "fixed_test"
            preprocessing_scope = "development_only"
            evidence_status = "internal_fixed_test"
        else:
            splits, fold_assignment, fold_count = _shared_oof_splits(y, cohort["__habitat_join_id"].tolist())
            evaluation_indices = np.arange(len(cohort), dtype=int)
            evaluation_cohort = "same_fold_oof"
            preprocessing_scope = "training_fold_only"
            evidence_status = "exploratory_same_fold_oof"
    except Exception as exc:  # noqa: BLE001
        entries.append(_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "固定 split 存在时必须有效；仅在其不存在时使用同折 OOF。", "omitted_insufficient_data", [sources["features"], sources["apparent"], sources["cohortSplit"]], str(exc)))
        payload["status"] = "omitted"
        return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)

    composition_all = _composition_frame(cohort, groups, parsed, selected_k)
    whole_frame, whole_source, whole_caveats = _whole_tumor_features(
        cohort,
        groups,
        parsed,
        excluded=[feature_id, apparent_id, "__habitat_join_id", "target", "positive_class"],
        selected_k=selected_k,
    )
    model_frames: Dict[str, pd.DataFrame] = {
        "H%d" % index: _numeric(cohort, groups[index]) for index in range(1, selected_k + 1)
    }
    habitat_columns = [column for index in range(1, selected_k + 1) for column in groups[index]]
    adjacency_columns = [
        str(column)
        for column in cohort.columns
        if str(column).casefold().startswith("habitat_k%d_" % selected_k)
        and any(token in str(column).casefold() for token in ADJACENCY_TOKENS)
    ]
    fusion_columns = list(dict.fromkeys(habitat_columns + adjacency_columns))
    model_frames["Habitat-fusion"] = _numeric(cohort, fusion_columns)
    if not whole_frame.empty:
        model_frames["Whole-tumor"] = whole_frame
        model_frames["Whole-tumor + Habitat"] = pd.concat(
            [whole_frame.reset_index(drop=True), _numeric(cohort, fusion_columns).reset_index(drop=True)],
            axis=1,
        )

    results: Dict[str, Dict[str, object]] = {}
    failures: Dict[str, str] = {}
    for name in model_order:
        if name not in model_frames:
            failures[name] = "无可用 whole-tumor 特征。"
            continue
        try:
            results[name] = _fit_oof_model(name, model_frames[name], y, splits, evaluation_indices=evaluation_indices)
        except Exception as exc:  # noqa: BLE001
            failures[name] = str(exc)
    y_evaluation = y[evaluation_indices]
    evaluation_view = cohort.iloc[evaluation_indices].reset_index(drop=True)
    composition = composition_all.iloc[evaluation_indices].reset_index(drop=True) if composition_all is not None else None
    probabilities = {
        name: np.asarray(result["probabilities"])[evaluation_indices]
        for name, result in results.items()
    }
    if "Habitat-fusion" not in results:
        reason = failures.get("Habitat-fusion", "Habitat-fusion OOF 模型不可用。")
        entries.append(_omitted("habitat-model-suite", "生境分类模型图组", "Habitat classification model suite", "后续图要求可复现的 Habitat-fusion OOF 预测。", "omitted_model_fit_failed", [sources["features"], sources["apparent"]], reason))
        payload["status"] = "omitted"
        payload["modelFailures"] = failures
        return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)

    prediction_rows = []
    metric_rows = []
    for name in model_order:
        if name not in results:
            continue
        metrics = _classification_metrics(y_evaluation, probabilities[name])
        metric_rows.append(
            dict(
                {
                    "model": name,
                    "selectedK": selected_k,
                    "evaluationCohort": evaluation_cohort,
                    "foldCount": int(fold_count),
                    "preprocessingScope": preprocessing_scope,
                    "threshold": 0.5,
                    "sourceFeatureCount": results[name]["sourceFeatureCount"],
                    "wholeTumorFeatureSource": whole_source if "Whole-tumor" in name else "not_applicable",
                },
                **metrics
            )
        )
        for evaluation_row, source_index in enumerate(evaluation_indices):
            predicted_binary = int(float(probabilities[name][evaluation_row]) >= 0.5)
            prediction_rows.append(
                {
                    ID_COLUMN: cohort.loc[source_index, feature_id],
                    "model": name,
                    "selectedK": selected_k,
                    "fold": int(fold_assignment[source_index]),
                    "target": cohort.loc[source_index, "target"],
                    "targetBinary": int(y[source_index]),
                    "positiveClass": positive,
                    "probabilityPositive": float(probabilities[name][evaluation_row]),
                    "predictedAt0_5": predicted_binary,
                    "evaluationCohort": evaluation_cohort,
                    "split": "test" if evaluation_cohort == "fixed_test" else "oof",
                    "probability": float(probabilities[name][evaluation_row]),
                    "predicted_class": positive if predicted_binary == 1 else negative,
                }
            )
    predictions_path = figure_dir / "habitat_model_predictions.csv"
    metrics_path = figure_dir / "habitat_model_metrics.csv"
    pd.DataFrame(prediction_rows).to_csv(predictions_path, index=False, encoding="utf-8-sig")
    pd.DataFrame(metric_rows).to_csv(metrics_path, index=False, encoding="utf-8-sig")
    artifacts["modelPredictions"] = _relative(predictions_path, root)
    artifacts["modelMetrics"] = _relative(metrics_path, root)

    fold_contract_path = figure_dir / "habitat_model_fold_contract.json"
    _write_json(
        fold_contract_path,
        {
            "schema": "huangsir.radiomics.habitat_model_fold_contract.v1",
            "randomState": RANDOM_STATE,
            "foldCount": int(fold_count),
            "preprocessingScope": preprocessing_scope,
            "evaluationCohort": evaluation_cohort,
            "selectedK": selected_k,
            "threshold": 0.5,
            "positiveClass": positive,
            "patientFoldAssignments": [
                {
                    ID_COLUMN: cohort.loc[index, feature_id],
                    "fold": int(fold_assignment[index]),
                    "cohortRole": (
                        "oof"
                        if evaluation_cohort == "same_fold_oof"
                        else ("test" if index in set(int(item) for item in evaluation_indices) else "development")
                    ),
                }
                for index in range(len(cohort))
            ],
            "models": {
                name: {
                    "sourceFeatureCount": result["sourceFeatureCount"],
                    "activeFeaturesByFold": result["activeByFold"],
                }
                for name, result in results.items()
            },
        },
    )
    artifacts["foldContract"] = _relative(fold_contract_path, root)

    common_sources = [sources["features"], sources["apparent"], artifacts["foldContract"], artifacts["modelPredictions"]]
    if split_path.is_file():
        common_sources.append(sources["cohortSplit"])
    model_caveats = [
        "所有比较模型共用同一评估划分；缺失值、零方差过滤、标准化和 Logistic 均仅在训练数据拟合。",
        "Logistic 使用预先固定的 L2、C=1.0；本后置比较不在评估数据上选择超参数。",
        "固定 0.5 阈值用于模型间可比的混淆矩阵，不替代预注册临床阈值。",
    ] + whole_caveats

    rank_path = figure_dir / "habitat_model_rank_probability.png"
    rank_table = figure_dir / "habitat_model_rank_probability.csv"
    if _plot_bootstrap_rank(y_evaluation, probabilities, rank_path, rank_table, palette, model_order):
        artifacts["rankProbabilityTable"] = _relative(rank_table, root)
        entries.append(_figure_entry("habitat-model-rank-probability", "生境模型 Bootstrap 排名概率", "Habitat model bootstrap rank probability", "基于同一评估队列 AUC 的 1000 次病例级 bootstrap 排名概率。", "generated", common_sources + [artifacts["rankProbabilityTable"]], _relative(rank_path, root), model_caveats, evidence_status))
    else:
        entries.append(_omitted("habitat-model-rank-probability", "生境模型 Bootstrap 排名概率", "Habitat model bootstrap rank probability", "需要至少两个完整同折 OOF 模型。", "omitted_insufficient_data", common_sources, "有效模型或 bootstrap 有效重复不足。"))

    confusion_path = figure_dir / "habitat_model_confusion_grid.png"
    if _plot_confusion_grid(y_evaluation, probabilities, confusion_path, model_order):
        entries.append(_figure_entry("habitat-confusion-grid", "各 Habitat 模型混淆矩阵", "Habitat model confusion matrices", "H1-H%d、融合与 whole-tumor 模型在统一 0.5 阈值下的评估混淆矩阵。" % selected_k, "generated", common_sources + [artifacts["modelMetrics"]], _relative(confusion_path, root), model_caveats, evidence_status))

    benefit_path = figure_dir / "habitat_net_benefit_heatmap.png"
    benefit_table = figure_dir / "habitat_net_benefit.csv"
    if _plot_net_benefit(y_evaluation, probabilities, benefit_path, benefit_table, model_order, evaluation_cohort):
        artifacts["netBenefitTable"] = _relative(benefit_table, root)
        entries.append(_figure_entry("habitat-net-benefit-heatmap", "生境模型净获益热图", "Habitat model net-benefit heatmap", "使用同一评估队列概率按阈值计算净获益；未经外部验证，仅用于探索性模型比较。", "generated", common_sources + [artifacts["netBenefitTable"]], _relative(benefit_path, root), model_caveats + ["决策曲线未建模检查伤害、资源成本或竞争风险。"], evidence_status))
    else:
        entries.append(_omitted("habitat-net-benefit-heatmap", "生境模型净获益热图", "Habitat model net-benefit heatmap", "需要完整同折 OOF 概率。", "omitted_insufficient_data", common_sources, "无法计算有限净获益。"))

    fusion_probability = probabilities["Habitat-fusion"]
    river_path = figure_dir / "habitat_composition_river.png"
    if _plot_river(composition, fusion_probability, river_path, palette, selected_k):
        entries.append(_figure_entry("habitat-composition-river", "患者级生境轨迹河流图", "Patient habitat-composition river", "患者按 Habitat-fusion 评估风险排序，堆叠区域为 H1-H%d 实测面积/体积比例。" % selected_k, "generated", common_sources, _relative(river_path, root), ["面积构成与风险的可视关系不等同于因果关系。"], evidence_status))
    else:
        entries.append(_omitted("habitat-composition-river", "患者级生境轨迹河流图", "Patient habitat-composition river", "需要完整 H1-HK 面积/体积比例。", "omitted_missing_source_artifact", [sources["features"]], "未找到完整 H1-H%d volume_ratio/area_fraction 或计数列。" % selected_k))

    landscape_path = figure_dir / "habitat_risk_landscape.png"
    if _plot_risk_landscape(composition, fusion_probability, landscape_path):
        entries.append(_figure_entry("habitat-risk-landscape", "Habitat 风险景观图", "Habitat risk landscape", "横轴为评估 log-odds，纵轴为 H1-H%d 构成的 Shannon entropy，颜色为正类概率。" % selected_k, "generated", common_sources, _relative(landscape_path, root), ["该图为探索性相关结构，不证明生境多样性导致风险变化。"], evidence_status))
    else:
        entries.append(_omitted("habitat-risk-landscape", "Habitat 风险景观图", "Habitat risk landscape", "需要完整 H1-HK 构成。", "omitted_missing_source_artifact", [sources["features"]], "无法计算生境 Shannon entropy。"))

    fusion_shap = results["Habitat-fusion"]["shap"].iloc[evaluation_indices].reset_index(drop=True)
    fusion_scaled = results["Habitat-fusion"]["scaled"].iloc[evaluation_indices].reset_index(drop=True)
    shap_values_path = figure_dir / "habitat_fusion_evaluation_shap_values.csv"
    shap_export = fusion_shap.copy()
    shap_export.insert(0, ID_COLUMN, evaluation_view[feature_id].values)
    shap_export.insert(1, "fold", fold_assignment[evaluation_indices])
    shap_export.to_csv(shap_values_path, index=False, encoding="utf-8-sig")
    artifacts["fusionEvaluationShapValues"] = _relative(shap_values_path, root)
    shap_sources = common_sources + [artifacts["fusionEvaluationShapValues"]]

    beeswarm_path = figure_dir / "habitat_fusion_shap_beeswarm.png"
    beeswarm_generated = False
    try:
        from medradiomics.pipeline.step4_modeling_validation.research_analysis import plot_shap_summary

        beeswarm_generated = bool(plot_shap_summary(fusion_shap, fusion_scaled, beeswarm_path, palette, title="SHAP summary beeswarm: Habitat-fusion"))
    except Exception:  # noqa: BLE001
        beeswarm_generated = False
    if beeswarm_generated:
        entries.append(_figure_entry("habitat-fusion-shap-beeswarm", "Habitat-fusion SHAP 汇总蜂群图", "Habitat-fusion SHAP summary beeswarm", "每个点为评估患者的精确线性-logit SHAP；颜色为训练参数标准化后的特征值。", "generated", shap_sources, _relative(beeswarm_path, root), ["OOF 模式下不同折 Logistic 系数可能不同；贡献均在各自验证折尺度计算。"], evidence_status))
    else:
        entries.append(_omitted("habitat-fusion-shap-beeswarm", "Habitat-fusion SHAP 汇总蜂群图", "Habitat-fusion SHAP summary beeswarm", "需要 Habitat-fusion 折内线性贡献。", "omitted_plot_failed", shap_sources, "SHAP 汇总绘图失败。"))

    aggregate_shap = _aggregate_shap_by_habitat(fusion_shap, parsed, selected_k)
    aggregate_path = figure_dir / "habitat_fusion_evaluation_shap_by_habitat.csv"
    aggregate_export = aggregate_shap.copy()
    aggregate_export.insert(0, ID_COLUMN, evaluation_view[feature_id].values)
    aggregate_export.insert(1, "fold", fold_assignment[evaluation_indices])
    aggregate_export.to_csv(aggregate_path, index=False, encoding="utf-8-sig")
    artifacts["fusionEvaluationShapByHabitat"] = _relative(aggregate_path, root)
    aggregate_sources = shap_sources + [artifacts["fusionEvaluationShapByHabitat"]]
    waterfall_path = figure_dir / "habitat_shap_stacked_waterfall.png"
    if _plot_shap_waterfall(aggregate_shap, fusion_probability, waterfall_path, palette, selected_k):
        entries.append(_figure_entry("habitat-shap-stacked-waterfall", "Habitat 级 SHAP 堆叠瀑布图", "Habitat-level SHAP stacked waterfall", "评估患者按风险排序，每柱汇总 H1-H%d 的线性-logit SHAP。" % selected_k, "generated", aggregate_sources, _relative(waterfall_path, root), ["柱为聚合贡献，不是单患者传统 waterfall 的基线到终点路径。"], evidence_status))
    force_path = figure_dir / "habitat_shap_force_strip.png"
    if _plot_force_strip(aggregate_shap, fusion_probability, force_path, selected_k):
        entries.append(_figure_entry("habitat-shap-force-strip", "Habitat 级 SHAP force strip", "Habitat-level SHAP force strip", "红色表示推动正类预测，蓝色表示推动负类预测；患者按评估风险排序。", "generated", aggregate_sources, _relative(force_path, root), ["颜色范围按贡献绝对值第 98 百分位截断，仅影响显示，不改写 CSV 数值。"], evidence_status))

    phenotype, phenotype_caveats = _phenotype_matrix(cohort, groups, parsed, composition_all, selected_k)
    phenotype_table = figure_dir / "habitat_phenotype_feature_matrix.csv"
    phenotype.to_csv(phenotype_table, encoding="utf-8-sig")
    artifacts["phenotypeFeatureMatrix"] = _relative(phenotype_table, root)
    phenotype_path = figure_dir / "habitat_phenotype_feature_bubble.png"
    if _plot_phenotype_bubble(phenotype, phenotype_path, palette):
        entries.append(_figure_entry("habitat-phenotype-feature-bubble", "Habitat 表型-特征气泡矩阵", "Habitat phenotype-feature bubble matrix", "基于真实 H1-H%d 特征的队列均值，并在每个表型维度内缩放到 0-1 以比较亚区。" % selected_k, "generated", [sources["features"], artifacts["phenotypeFeatureMatrix"]], _relative(phenotype_path, root), ["0-1 值是本队列内相对尺度，不是跨队列绝对生物学单位。"] + phenotype_caveats, "descriptive_observed_cohort"))
    else:
        entries.append(_omitted("habitat-phenotype-feature-bubble", "Habitat 表型-特征气泡矩阵", "Habitat phenotype-feature bubble matrix", "需要面积、纹理、信号或边界特征。", "omitted_missing_source_artifact", [sources["features"]], "没有可绘制的表型特征。"))

    outcome_path = figure_dir / "habitat_outcome_composition_contribution.png"
    outcome_table = figure_dir / "habitat_outcome_composition_contribution.csv"
    if _plot_outcome_matrices(y_evaluation, fusion_probability, composition, aggregate_shap, outcome_path, outcome_table, selected_k):
        artifacts["outcomeCompositionContribution"] = _relative(outcome_table, root)
        entries.append(_figure_entry("habitat-outcome-composition-contribution", "正确与错误分类的 Habitat 构成与贡献", "Habitat composition and contribution by classification outcome", "TN/TP/FP/FN 按固定 0.5 阈值定义；左图为平均构成，右图为平均评估 SHAP。", "generated", aggregate_sources + [artifacts["outcomeCompositionContribution"]], _relative(outcome_path, root), ["空的 TN/TP/FP/FN 分层显示 NA，不通过补样本伪造矩阵。"], evidence_status))
    else:
        entries.append(_omitted("habitat-outcome-composition-contribution", "正确与错误分类的 Habitat 构成与贡献", "Habitat composition and contribution by classification outcome", "需要构成与 SHAP。", "omitted_missing_source_artifact", aggregate_sources, "缺少完整 H1-H%d 构成。" % selected_k))

    signature_path = figure_dir / "habitat_signature_network.png"
    signature_table = figure_dir / "habitat_signature_edges.csv"
    signature_ok, signature_reason = _plot_signature_network(cohort, parsed, fusion_shap, signature_path, signature_table, palette, selected_k)
    if signature_ok:
        artifacts["signatureEdges"] = _relative(signature_table, root)
        entries.append(_figure_entry("habitat-signature-network", "Habitat signature 空间邻接网络", "Habitat spatial-adjacency signature network", "网络边来自已持久化的 habitat adjacency/transition/interaction 特征；右侧列出平均绝对评估 SHAP 最高的特征。", "generated", [sources["features"], artifacts["fusionEvaluationShapValues"], artifacts["signatureEdges"]], _relative(signature_path, root), ["边权为源邻接特征绝对值的队列均值；其定义应结合上游特征字典解释。"], "descriptive_observed_cohort"))
    else:
        entries.append(_omitted("habitat-signature-network", "Habitat signature 空间邻接网络", "Habitat spatial-adjacency signature network", "只接受真实 adjacency/transition/interaction 特征。", "omitted_missing_source_artifact", [sources["features"], sources["mapIndex"]], signature_reason))

    embedding_path = figure_dir / "habitat_patient_level_umap.png"
    embedding_table = figure_dir / "habitat_patient_level_umap.csv"
    embedding_ok, embedding_status, embedding_reason = _plot_patient_embedding(cohort, groups, parsed, embedding_path, embedding_table, palette, selected_k)
    if embedding_ok:
        artifacts["patientLevelUmap"] = _relative(embedding_table, root)
        entries.append(_figure_entry("habitat-patient-level-umap", "患者级多生境 UMAP 嵌入", "Patient-level multi-habitat UMAP embedding", "每名患者的 H1-H%d 在共享亚区特征空间中嵌入并连接。" % selected_k, "generated", [sources["features"], artifacts["patientLevelUmap"]], _relative(embedding_path, root), ["UMAP 是探索性非线性投影，坐标轴无直接生物学单位。"], "descriptive_observed_cohort"))
    else:
        entries.append(_omitted("habitat-patient-level-umap", "患者级多生境 UMAP 嵌入", "Patient-level multi-habitat UMAP embedding", "优先且只使用 umap-learn；不以 PCA 替代。", embedding_status, [sources["features"]], embedding_reason))

    payload["status"] = "generated_with_omissions" if any(str(item["status"]).startswith("omitted") for item in entries) else "generated"
    payload["modeling"] = {
        "modelsGenerated": [name for name in model_order if name in results],
        "modelFailures": failures,
        "foldCount": int(fold_count),
        "randomState": RANDOM_STATE,
        "threshold": 0.5,
        "evaluationCohort": evaluation_cohort,
        "preprocessingScope": preprocessing_scope,
        "selectedK": selected_k,
        "positiveClass": positive,
        "wholeTumorFeatureSource": whole_source,
        "wholeTumorCaveats": whole_caveats,
    }
    payload["artifactRecords"] = {
        key: {
            "path": path,
            "sha256": _sha256(root / Path(path)),
        }
        for key, path in artifacts.items()
    }
    for entry in entries:
        figure_path = str(entry.get("path", "") or "")
        if not figure_path:
            continue
        payload["artifactRecords"]["figure:%s" % entry["figureId"]] = {
            "path": figure_path,
            "sha256": _sha256(root / Path(figure_path)),
        }
    fingerprint_payload = {
        "runId": run_contract["runId"],
        "selectedK": selected_k,
        "evaluationCohort": evaluation_cohort,
        "randomState": RANDOM_STATE,
        "positiveClass": positive,
        "decisionThreshold": 0.5,
        "modelFamily": "l2_logistic_liblinear_C1",
        "models": [name for name in model_order if name in results],
        "sourceSha256": {
            key: record.get("sha256", "") for key, record in source_records.items()
        },
    }
    payload["sourceParameterFingerprint"] = hashlib.sha256(
        json.dumps(fingerprint_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    payload["runIdentityStatus"] = "recorded" if run_contract["runId"] else "missing_run_id"
    return _finalize_model_payload(root, figure_dir, manifest_path, run_contract["runDirectory"], payload)


__all__ = ["render_habitat_model_figures"]
