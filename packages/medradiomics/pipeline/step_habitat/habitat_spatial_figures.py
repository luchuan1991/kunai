"""Evidence-bound spatial figures for the single-timepoint habitat route.

This renderer deliberately consumes only artifacts persisted by the *current*
habitat run.  It never invents a label map, outcome, prediction, uncertainty
surface or example image.  When the required evidence is unavailable the
figure is recorded as omitted in a machine-readable manifest instead.

The module is independent of Streamlit and remains compatible with Python 3.7.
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


DEFAULT_HABITAT_COLORS = [
    "#1687B8",
    "#E9AA16",
    "#14A57A",
    "#DE6B0A",
    "#CB7CAB",
    "#6B63B5",
    "#6E8A43",
]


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
        except Exception:  # noqa: BLE001 - font registration is optional
            continue
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt

    return plt


def _read_json(path: Optional[Path]) -> Dict[str, object]:
    if path is None or not path.exists() or not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _normalize_id(value: object) -> str:
    text = str(value or "").strip()
    return text[:-2] if text.endswith(".0") else text


def _strict_habitat_k(value: object) -> int:
    if isinstance(value, bool) or value in (None, ""):
        return 0
    try:
        numeric = float(str(value).strip())
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(numeric) or numeric != int(numeric):
        return 0
    selected_k = int(numeric)
    return selected_k if 2 <= selected_k <= 7 else 0


def _path_from(value: object, bases: Iterable[Path]) -> Optional[Path]:
    text = str(value or "").strip()
    if not text:
        return None
    candidate = Path(text)
    if candidate.is_absolute():
        return candidate
    for base in bases:
        resolved = Path(base) / candidate
        if resolved.exists():
            return resolved
    bases = list(bases)
    return (Path(bases[0]) / candidate) if bases else candidate


def _first_existing(values: Iterable[object], bases: Iterable[Path]) -> Optional[Path]:
    base_list = list(bases)
    for value in values:
        candidate = _path_from(value, base_list)
        if candidate is not None and candidate.exists() and candidate.is_file():
            return candidate
    return None


def _confined_path(path: Optional[Path], root: Path, require_directory: bool = False) -> Optional[Path]:
    """Return an existing path only when it stays below ``root``.

    Habitat manifests are persisted artifacts and may be interrupted or edited.
    Treat every path read from them as untrusted so a damaged ``active_run``
    cannot make the renderer read or write outside the current pipeline output.
    """

    if path is None:
        return None
    try:
        lexical_root = Path(os.path.abspath(str(root)))
        lexical_path = Path(os.path.abspath(str(path)))
        relative = lexical_path.relative_to(lexical_root)
        if lexical_root.exists() and (
            int(getattr(lexical_root.lstat(), "st_file_attributes", 0)) & 0x400
        ):
            return None
        current = lexical_root
        for part in (Path() / relative).parts:
            current = current / part
            if current.exists() and (
                int(getattr(current.lstat(), "st_file_attributes", 0)) & 0x400
            ):
                return None
        resolved = Path(path).resolve()
        resolved.relative_to(Path(root).resolve())
    except (OSError, ValueError):
        return None
    if require_directory:
        return resolved if resolved.is_dir() else None
    return resolved if resolved.is_file() else None


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except (OSError, ValueError):
        return str(path).replace("\\", "/")


def _sha256(path: Path) -> str:
    if not path.is_file():
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _finalize_spatial_bundle(
    output_root: Path,
    figures_dir: Path,
    run_dir: Optional[Path],
    manifest_path: Path,
    manifest: Dict[str, object],
    result: Dict[str, str],
) -> Dict[str, str]:
    """Write current outputs and copy this invocation to a new local version."""

    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if run_dir is not None and run_dir.is_dir():
        snapshot_id = datetime.now().strftime("%Y%m%dT%H%M%S%f")
        snapshot_dir = run_dir / "post_analysis" / ("spatial_%s" % snapshot_id)
        snapshot_dir.mkdir(parents=True, exist_ok=False)
        sources = [manifest_path]
        for entry in list(manifest.get("figures", []) or []):
            if not isinstance(entry, dict):
                continue
            raw_path = str(entry.get("outputPath", "") or "").strip()
            if not raw_path:
                continue
            candidate = Path(raw_path)
            if not candidate.is_absolute():
                candidate = output_root / candidate
            confined = _confined_path(candidate, figures_dir)
            if confined is not None:
                sources.append(confined)
        records = []
        seen = set()
        for source in sorted(sources, key=lambda item: item.name.casefold()):
            source = source.resolve()
            if source in seen or not source.is_file():
                continue
            seen.add(source)
            target = snapshot_dir / source.name
            shutil.copy2(str(source), str(target))
            records.append(
                {
                    "name": source.name,
                    "path": _relative(target, output_root),
                    "sha256": _sha256(target),
                    "sizeBytes": int(target.stat().st_size),
                }
            )
        snapshot_manifest = snapshot_dir / "habitat_spatial_snapshot_manifest.json"
        snapshot_manifest.write_text(
            json.dumps(
                {
                    "schema": "huangsir.radiomics.habitat_spatial_snapshot.v1",
                    "createdAt": datetime.now().isoformat(timespec="seconds"),
                    "runId": str(manifest.get("runId", "") or ""),
                    "selectedK": manifest.get("selectedHabitatCount"),
                    "sourceManifest": "habitat_spatial_figure_manifest.json",
                    "files": records,
                    "automaticReuse": False,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        manifest["versionedSnapshotManifest"] = _relative(
            snapshot_manifest, output_root
        )
        manifest["versionedSnapshotManifestSha256"] = _sha256(snapshot_manifest)
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        result["habitatSpatialVersionedSnapshotManifestPath"] = str(
            snapshot_manifest
        )
    result["habitatSpatialFigureManifestPath"] = str(manifest_path)
    return result


def _summary_value(summary: Dict[str, object], *names: str) -> object:
    for name in names:
        value = summary.get(name)
        if value not in (None, ""):
            return value
    for container_name in ("habitat", "outputs", "analysis", "metadata"):
        container = summary.get(container_name)
        if not isinstance(container, dict):
            continue
        for name in names:
            value = container.get(name)
            if value not in (None, ""):
                return value
    return ""


def _active_context(output_dir: Path, summary: Dict[str, object]):
    output_dir = Path(output_dir)
    habitat_root = output_dir / "habitat"
    versions_root = output_dir / "habitat_versions"
    active_path = habitat_root / "active_run.json"
    active_path = _confined_path(active_path, habitat_root)
    if active_path is None:
        return None, {}, None, None, 0
    active = _read_json(active_path)
    if not active:
        raise ValueError("active_run.json 不是可验证的对象。")
    run_dir = _path_from(active.get("runDirectory"), [output_dir])
    run_dir = _confined_path(run_dir, versions_root, require_directory=True)
    if run_dir is None:
        raise ValueError("active_run.json 的 runDirectory 不在 habitat_versions 内。")
    run_manifest = _path_from(
        active.get("runManifest") or (run_dir / "run_manifest.json"),
        [run_dir, output_dir],
    )
    run_manifest = _confined_path(run_manifest, run_dir)
    manifest_payload = _read_json(run_manifest)
    if run_manifest is None or run_manifest != (run_dir / "run_manifest.json").resolve():
        raise ValueError("当前 Habitat run 必须使用 runDirectory 内的 run_manifest.json。")
    if str(manifest_payload.get("status", "") or "") != "completed":
        raise ValueError("当前 Habitat run 尚未标记 completed。")
    active_run_id = str(active.get("runId", "") or "").strip()
    manifest_run_id = str(manifest_payload.get("runId", "") or "").strip()
    if not active_run_id or not manifest_run_id:
        raise ValueError("active_run 与 run_manifest 都必须声明非空 runId。")
    if active_run_id != manifest_run_id:
        raise ValueError("active_run 与 run_manifest 的 runId 不一致。")
    map_index = _path_from(manifest_payload.get("mapIndex"), [run_dir])
    map_index = _confined_path(map_index, run_dir)
    if map_index is None:
        raise ValueError("当前 Habitat run_manifest 缺少 runDirectory 内的 mapIndex。")
    expected_map_index_sha256 = str(
        manifest_payload.get("mapIndexSha256", "") or ""
    ).strip().lower()
    if re.fullmatch(r"[0-9a-f]{64}", expected_map_index_sha256) is None:
        raise ValueError("当前 Habitat run_manifest 缺少有效的 mapIndexSha256。")
    if _sha256(map_index).lower() != expected_map_index_sha256:
        raise ValueError("当前 Habitat mapIndex SHA-256 校验失败。")
    active_selected = active.get(
        "selectedHabitatCount",
        active.get("selectedK"),
    )
    manifest_selected = manifest_payload.get(
        "selectedHabitatCount",
        manifest_payload.get("selectedK"),
    )
    selected_k = _strict_habitat_k(active_selected)
    manifest_k = _strict_habitat_k(manifest_selected)
    if selected_k <= 0 or manifest_k <= 0:
        raise ValueError("active_run 与 run_manifest 都必须声明 2–7 的 selectedK。")
    if selected_k != manifest_k:
        raise ValueError("active_run 与 run_manifest 的 selectedK 不一致。")
    return active_path, active, run_dir, map_index, selected_k


def _row_value(row: pd.Series, names: Sequence[str]) -> object:
    normalized = {str(column).strip().lower(): column for column in row.index}
    for name in names:
        column = normalized.get(str(name).strip().lower())
        if column is not None:
            value = row.get(column)
            if not pd.isna(value) and str(value).strip():
                return value
    return ""


def _load_spatial_array(path: Optional[Path]):
    import numpy as np

    if path is None or not path.exists():
        return None
    suffixes = "".join(path.suffixes).lower()
    if suffixes.endswith(".npy"):
        return np.asarray(np.load(str(path), allow_pickle=False))
    if suffixes.endswith(".npz"):
        with np.load(str(path), allow_pickle=False) as payload:
            if not payload.files:
                return None
            return np.asarray(payload[payload.files[0]])
    try:
        import SimpleITK as sitk

        return np.asarray(sitk.GetArrayFromImage(sitk.ReadImage(str(path))))
    except Exception:  # noqa: BLE001 - caller records evidence omission
        return None


def _squeeze_spatial(values):
    import numpy as np

    array = np.asarray(values)
    while array.ndim > 2 and 1 in array.shape:
        array = np.squeeze(array, axis=list(array.shape).index(1))
    return array


def _load_case(
    row: pd.Series,
    bases: Sequence[Path],
    run_dir: Path,
) -> Optional[Dict[str, object]]:
    import numpy as np

    def verified_row_file(
        path_names: Sequence[str],
        sha_names: Sequence[str],
        label: str,
    ) -> Optional[Path]:
        path = _confined_path(
            _path_from(_row_value(row, path_names), bases),
            run_dir,
        )
        expected = str(_row_value(row, sha_names) or "").strip().lower()
        if expected:
            if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
                raise ValueError("%s 声明了无效的 SHA-256。" % label)
            if path is None or _sha256(path).lower() != expected:
                raise ValueError("%s SHA-256 校验失败。" % label)
        return path

    label_path = verified_row_file(
        ["habitatMap", "habitat_map", "labelMap", "mapPath"],
        ["habitatMapSha256", "labelMapSha256", "mapSha256"],
        "habitatMap",
    )
    labels = _load_spatial_array(label_path)
    if labels is None:
        return None
    labels = _squeeze_spatial(labels).astype("int16")
    descriptor_path = verified_row_file(
        ["descriptorMap", "descriptor_map", "featureMap"],
        ["descriptorMapSha256", "featureMapSha256"],
        "descriptorMap",
    )
    image = None
    mask = labels > 0
    if descriptor_path is not None and descriptor_path.exists():
        try:
            with np.load(str(descriptor_path), allow_pickle=False) as payload:
                if "mask" in payload:
                    descriptor_mask = _squeeze_spatial(payload["mask"]).astype(bool)
                    if descriptor_mask.shape == labels.shape:
                        mask = descriptor_mask
                if "channel_stack" in payload:
                    channel_stack = np.asarray(payload["channel_stack"])
                    if channel_stack.ndim >= labels.ndim + 1:
                        image = _squeeze_spatial(channel_stack[0]).astype("float32")
                    else:
                        image = _squeeze_spatial(channel_stack).astype("float32")
                    if image.shape != labels.shape:
                        image = None
        except Exception:  # noqa: BLE001 - the label map remains usable
            image = None
    entropy_path = verified_row_file(
        ["assignmentEntropyMap", "assignmentUncertaintyMap", "uncertaintyMap"],
        [
            "assignmentEntropyMapSha256",
            "assignmentUncertaintyMapSha256",
            "uncertaintyMapSha256",
        ],
        "assignmentEntropyMap",
    )
    consistency_path = verified_row_file(
        ["localConsistencyMap", "local_consistency_map"],
        ["localConsistencyMapSha256", "local_consistency_map_sha256"],
        "localConsistencyMap",
    )
    entropy = _load_spatial_array(entropy_path)
    consistency = _load_spatial_array(consistency_path)
    entropy = _squeeze_spatial(entropy).astype("float32") if entropy is not None else None
    consistency = (
        _squeeze_spatial(consistency).astype("float32")
        if consistency is not None
        else None
    )
    if entropy is not None and entropy.shape != labels.shape:
        entropy = None
    if consistency is not None and consistency.shape != labels.shape:
        consistency = None
    return {
        "id": _normalize_id(_row_value(row, [ID_COLUMN, "patient_id", "case_id", "id"])),
        "labels": labels,
        "mask": mask,
        "image": image,
        "entropy": entropy,
        "consistency": consistency,
        "dimension": int(labels.ndim),
    }


def _case_2d(case: Dict[str, object]) -> Optional[Dict[str, object]]:
    import numpy as np

    labels = np.asarray(case["labels"])
    mask = np.asarray(case["mask"], dtype=bool)
    image = case.get("image")
    entropy = case.get("entropy")
    consistency = case.get("consistency")
    if labels.ndim == 2:
        index = None
    elif labels.ndim == 3:
        areas = mask.reshape(mask.shape[0], -1).sum(axis=1)
        index = int(np.argmax(areas))
        labels = labels[index]
        mask = mask[index]
    else:
        return None
    if index is not None:
        image = np.asarray(image)[index] if image is not None else None
        entropy = np.asarray(entropy)[index] if entropy is not None else None
        consistency = np.asarray(consistency)[index] if consistency is not None else None
    return {
        "id": case.get("id", ""),
        "labels": labels,
        "mask": mask,
        "image": image,
        "entropy": entropy,
        "consistency": consistency,
    }


def _normalized_image(image, mask):
    import numpy as np

    values = np.asarray(image, dtype="float32")
    finite = np.isfinite(values)
    support = finite & np.asarray(mask, dtype=bool)
    reference = values[support] if bool(support.any()) else values[finite]
    if reference.size == 0:
        return np.zeros(values.shape, dtype="float32")
    low, high = np.percentile(reference, [1.0, 99.0])
    if not math.isfinite(float(low)) or not math.isfinite(float(high)) or high <= low:
        low = float(reference.min())
        high = float(reference.max())
    if high <= low:
        return np.zeros(values.shape, dtype="float32")
    return np.clip((values - low) / (high - low), 0.0, 1.0)


def _label_overlay(labels, mask, colors: Sequence[str], alpha: float = 0.55):
    import numpy as np
    from matplotlib.colors import to_rgb

    labels = np.asarray(labels)
    mask = np.asarray(mask, dtype=bool)
    rgba = np.zeros(labels.shape + (4,), dtype="float32")
    for habitat in sorted(int(value) for value in np.unique(labels[mask]) if int(value) > 0):
        habitat_mask = mask & (labels == habitat)
        rgba[habitat_mask, :3] = to_rgb(colors[(habitat - 1) % len(colors)])
        rgba[habitat_mask, 3] = float(alpha)
    return rgba


def _draw_case(ax, case_2d: Dict[str, object], colors: Sequence[str], show_roi=True):
    import numpy as np

    mask = np.asarray(case_2d["mask"], dtype=bool)
    image = case_2d.get("image")
    if image is None:
        image = np.zeros(mask.shape, dtype="float32")
    ax.imshow(_normalized_image(image, mask), cmap="gray", vmin=0.0, vmax=1.0)
    ax.imshow(_label_overlay(case_2d["labels"], mask, colors))
    if show_roi and bool(mask.any()) and not bool(mask.all()):
        try:
            ax.contour(mask.astype(float), levels=[0.5], colors=["white"], linewidths=0.65)
        except Exception:  # noqa: BLE001 - contour is decorative
            pass
    ax.set_axis_off()


def _load_clinical_table(
    clinical_table: object,
    summary: Dict[str, object],
    output_dir: Path,
) -> Tuple[pd.DataFrame, str]:
    if isinstance(clinical_table, pd.DataFrame):
        table = clinical_table.copy()
        source = "provided clinical table"
    else:
        values = [clinical_table]
        values.extend(
            [
                _summary_value(
                    summary,
                    "clinicalFeatures",
                    "clinicalTable",
                    "clinicalFeaturePath",
                )
            ]
        )
        path = _first_existing(values, [output_dir, output_dir / "analysis"])
        if path is None:
            return pd.DataFrame(), ""
        try:
            table = pd.read_csv(path, encoding="utf-8-sig")
        except Exception:  # noqa: BLE001
            return pd.DataFrame(), ""
        source = str(path)
    id_column = _find_column(table, [ID_COLUMN, "patient_id", "case_id", "id"])
    if id_column:
        table[id_column] = table[id_column].map(_normalize_id)
    return table, source


def _find_column(table: pd.DataFrame, candidates: Sequence[str]) -> str:
    normalized = {str(column).strip().lower(): str(column) for column in table.columns}
    for candidate in candidates:
        found = normalized.get(str(candidate).strip().lower())
        if found:
            return found
    return ""


def _target_column(table: pd.DataFrame, summary: Dict[str, object]) -> str:
    explicit = str(
        _summary_value(summary, "classificationTarget", "targetColumn", "target") or ""
    ).strip()
    if explicit in table.columns:
        return explicit
    named = _find_column(
        table,
        [
            "target",
            "targetBinary",
            "label",
            "outcome",
            "class",
            "diagnosis",
            "malignancy",
        ],
    )
    if named:
        return named
    excluded = {
        _find_column(table, [ID_COLUMN, "patient_id", "case_id", "id"]),
        "split",
        "fold",
        "status",
    }
    for column in table.columns:
        if str(column) in excluded:
            continue
        unique = table[column].dropna().astype(str).str.strip().nunique()
        if unique == 2:
            return str(column)
    return ""


def _binary_values(series: pd.Series) -> Dict[str, int]:
    values = [str(value).strip() for value in series.dropna().unique() if str(value).strip()]
    if len(values) != 2:
        return {}
    result: Dict[str, int] = {}
    negative_tokens = ("benign", "negative", "normal", "false")
    positive_tokens = ("malignant", "positive", "cancer", "true")
    for value in values:
        lowered = value.lower()
        if any(token in lowered for token in negative_tokens):
            result[value] = 0
        elif any(token in lowered for token in positive_tokens):
            result[value] = 1
    if len(result) == 2 and len(set(result.values())) == 2:
        return result
    try:
        ordered = sorted(values, key=lambda value: float(value))
    except (TypeError, ValueError):
        ordered = sorted(values)
    return {ordered[0]: 0, ordered[1]: 1}


def _outcome_map(
    clinical: pd.DataFrame,
    summary: Dict[str, object],
    predictions: pd.DataFrame,
) -> Tuple[Dict[str, int], Dict[int, str], str]:
    source = ""
    table = clinical
    id_column = _find_column(table, [ID_COLUMN, "patient_id", "case_id", "id"])
    target_column = _target_column(table, summary) if not table.empty else ""
    if not id_column or not target_column:
        table = predictions
        id_column = _find_column(table, [ID_COLUMN, "patient_id", "case_id", "id"])
        target_column = _find_column(table, ["targetBinary", "target", "label"])
        source = "habitat model evaluation predictions"
    if table.empty or not id_column or not target_column:
        return {}, {}, ""
    mapping = _binary_values(table[target_column])
    if not mapping:
        return {}, {}, ""
    outcome: Dict[str, int] = {}
    for _, row in table[[id_column, target_column]].dropna().drop_duplicates(id_column).iterrows():
        raw = str(row[target_column]).strip()
        if raw in mapping:
            outcome[_normalize_id(row[id_column])] = int(mapping[raw])
    labels = {0: "Reference negative", 1: "Reference positive"}
    joined = " ".join(str(value).lower() for value in table[target_column].dropna().unique())
    positive_column = _find_column(predictions, ["positiveClass"])
    positive_text = (
        " ".join(predictions[positive_column].dropna().astype(str).str.lower().unique())
        if positive_column
        else ""
    )
    if "benign" in joined or "malignant" in joined or "malignant" in positive_text:
        labels = {0: "Benign", 1: "Malignant"}
    return outcome, labels, source


def _load_predictions(
    output_dir: Path,
    run_dir: Path,
    run_id: str,
    selected_k: int,
) -> Tuple[pd.DataFrame, str]:
    figures_dir = output_dir / "analysis" / "habitat_figures"
    manifest = _read_json(figures_dir / "habitat_model_figure_manifest.json")
    try:
        manifest_k = int(manifest.get("selectedK", 0) or 0)
    except (TypeError, ValueError):
        manifest_k = 0
    if (
        str(manifest.get("runId", "") or "") != str(run_id or "")
        or manifest_k != int(selected_k)
    ):
        return pd.DataFrame(), ""
    records = manifest.get("artifactRecords", {})
    record = records.get("modelPredictions", {}) if isinstance(records, dict) else {}
    raw_path = record.get("path", "") if isinstance(record, dict) else ""
    path = _path_from(raw_path, [output_dir])
    path = _confined_path(path, figures_dir)
    if path is None:
        return pd.DataFrame(), ""
    expected_sha256 = str(record.get("sha256", "") or "").strip().lower()
    if not expected_sha256 or _sha256(path).lower() != expected_sha256:
        return pd.DataFrame(), ""
    try:
        table = pd.read_csv(path, encoding="utf-8-sig")
    except Exception:  # noqa: BLE001
        return pd.DataFrame(), ""
    selected_column = _find_column(table, ["selectedK", "habitatK"])
    if selected_column and selected_k:
        numeric = pd.to_numeric(table[selected_column], errors="coerce")
        table = table.loc[numeric == int(selected_k)].copy()
    return table, str(path)


def _prediction_representatives(
    predictions: pd.DataFrame,
    available_ids: set,
) -> Tuple[Dict[str, Dict[str, object]], str]:
    if predictions.empty:
        return {}, "missing_predictions"
    model_column = _find_column(predictions, ["model", "modelName", "model_name"])
    table = predictions.copy()
    selected_model = ""
    if model_column:
        models = [str(value) for value in table[model_column].dropna().unique()]
        preferred = next(
            (value for value in models if value.strip().lower() == "habitat-fusion"),
            "",
        )
        if not preferred:
            preferred = next(
                (value for value in models if "whole-tumor + habitat" in value.lower()),
                "",
            )
        if not preferred:
            return {}, "missing_habitat_fusion_predictions"
        table = table.loc[table[model_column].astype(str) == preferred].copy()
        selected_model = preferred
    split_column = _find_column(table, ["split", "evaluationCohort", "cohortRole"])
    if not split_column:
        return {}, "missing_explicit_evaluation_partition"
    evaluation_tokens = {
        "test",
        "holdout",
        "heldout",
        "validation",
        "external",
        "oof",
        "fixed_test",
        "same_fold_oof",
        "evaluation",
    }
    split = table[split_column].astype(str).str.strip().str.lower()
    table = table.loc[split.isin(evaluation_tokens)].copy()
    if table.empty:
        return {}, "missing_test_or_oof_predictions"
    id_column = _find_column(table, [ID_COLUMN, "patient_id", "case_id", "id"])
    target_column = _find_column(table, ["targetBinary", "target", "label"])
    predicted_column = _find_column(
        table,
        ["predictedAt0_5", "predicted_class", "predictedClass"],
    )
    probability_column = _find_column(
        table,
        ["probabilityPositive", "probability", "probability_positive"],
    )
    if not id_column or not target_column or not probability_column:
        return {}, "incomplete_prediction_schema"
    target_mapping = _binary_values(table[target_column])
    if not target_mapping:
        return {}, "non_binary_prediction_target"
    table["__id"] = table[id_column].map(_normalize_id)
    table = table.loc[table["__id"].isin(available_ids)].copy()
    table["__target"] = table[target_column].map(
        lambda value: target_mapping.get(str(value).strip())
    )
    table["__probability"] = pd.to_numeric(table[probability_column], errors="coerce")
    if predicted_column:
        predicted_mapping = _binary_values(table[predicted_column])
        if predicted_mapping:
            table["__predicted"] = table[predicted_column].map(
                lambda value: predicted_mapping.get(str(value).strip())
            )
        else:
            table["__predicted"] = pd.to_numeric(
                table[predicted_column], errors="coerce"
            )
    else:
        table["__predicted"] = (table["__probability"] >= 0.5).astype(int)
    table = table.dropna(subset=["__target", "__predicted", "__probability"])
    categories = {
        "TN": table[(table["__target"] == 0) & (table["__predicted"] == 0)],
        "TP": table[(table["__target"] == 1) & (table["__predicted"] == 1)],
        "FP": table[(table["__target"] == 0) & (table["__predicted"] == 1)],
        "FN": table[(table["__target"] == 1) & (table["__predicted"] == 0)],
    }
    if any(value.empty for value in categories.values()):
        return {}, "evaluation_partition_does_not_contain_all_tn_tp_fp_fn"
    result = {}
    for category, frame in categories.items():
        ascending = category in {"TN", "FN"}
        row = frame.sort_values("__probability", ascending=ascending).iloc[0]
        result[category] = {
            "id": str(row["__id"]),
            "probability": float(row["__probability"]),
        }
    return result, selected_model or "evaluation model"


def _resize_nearest(values, size: int = 128):
    import numpy as np

    values = np.asarray(values)
    if values.ndim != 2 or values.shape[0] == 0 or values.shape[1] == 0:
        return np.zeros((size, size), dtype=values.dtype)
    y = np.rint(np.linspace(0, values.shape[0] - 1, size)).astype(int)
    x = np.rint(np.linspace(0, values.shape[1] - 1, size)).astype(int)
    return values[np.ix_(y, x)]


def _normalized_roi(case: Dict[str, object], size: int = 128):
    import numpy as np

    view = _case_2d(case)
    if view is None:
        return None
    mask = np.asarray(view["mask"], dtype=bool)
    if not bool(mask.any()):
        return None
    y, x = np.where(mask)
    y0, y1 = int(y.min()), int(y.max()) + 1
    x0, x1 = int(x.min()), int(x.max()) + 1
    cropped_labels = np.asarray(view["labels"])[y0:y1, x0:x1]
    cropped_mask = mask[y0:y1, x0:x1]
    return _resize_nearest(cropped_labels, size), _resize_nearest(cropped_mask, size).astype(bool)


def _plot_raw_examples(cases, output_path: Path, colors):
    usable = [view for view in (_case_2d(case) for case in cases) if view is not None and view.get("image") is not None]
    usable = usable[:6]
    if not usable:
        return False
    plt = _plt()
    fig, axes = plt.subplots(1, len(usable), figsize=(3.1 * len(usable), 3.25), dpi=180)
    axes = [axes] if len(usable) == 1 else list(axes)
    for index, (ax, view) in enumerate(zip(axes, usable), start=1):
        mask = view["mask"]
        ax.imshow(_normalized_image(view["image"], mask), cmap="gray", vmin=0, vmax=1)
        try:
            ax.contour(mask.astype(float), levels=[0.5], colors=[colors[0]], linewidths=1.0)
        except Exception:  # noqa: BLE001
            pass
        ax.set_title("Anonymous sample %d" % index, fontsize=9)
        ax.set_axis_off()
    fig.suptitle("Deidentified ultrasound input and ROI (persisted run artifact)", fontsize=13)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(output_path), bbox_inches="tight")
    plt.close(fig)
    return True


def _plot_gallery(cases, outcomes, group_labels, output_path: Path, colors, selected_k):
    grouped: Dict[object, List[Dict[str, object]]] = {}
    if outcomes:
        for case in cases:
            if str(case.get("id", "")) in outcomes:
                grouped.setdefault(outcomes[str(case.get("id", ""))], []).append(case)
    if not grouped:
        grouped = {"cohort": list(cases)}
    grouped = {key: values[:6] for key, values in sorted(grouped.items(), key=lambda item: str(item[0])) if values}
    if not grouped:
        return False
    columns = max(len(values) for values in grouped.values())
    plt = _plt()
    fig, axes = plt.subplots(len(grouped), columns, figsize=(2.75 * columns, 2.75 * len(grouped) + 0.8), dpi=180, squeeze=False)
    for row_index, (group, group_cases) in enumerate(grouped.items()):
        label = group_labels.get(group, "Single cohort") if group != "cohort" else "Single cohort"
        for column_index in range(columns):
            ax = axes[row_index, column_index]
            if column_index >= len(group_cases):
                ax.set_axis_off()
                continue
            view = _case_2d(group_cases[column_index])
            if view is None:
                ax.set_axis_off()
                continue
            _draw_case(ax, view, colors)
            ax.set_title("Anonymous case %d" % (column_index + 1), fontsize=8)
            if column_index == 0:
                ax.text(-0.08, 0.5, label, transform=ax.transAxes, rotation=90, ha="right", va="center", fontsize=10, fontweight="bold")
    fig.suptitle("Selected-K habitat map gallery (K=%d)" % int(selected_k), fontsize=14)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(output_path), bbox_inches="tight")
    plt.close(fig)
    return True


def _plot_atlas(cases, outcomes, group_labels, output_path: Path, colors, selected_k):
    import numpy as np
    from matplotlib.colors import ListedColormap

    grouped: Dict[object, List[Tuple[object, object]]] = {}
    for case in cases:
        normalized = _normalized_roi(case)
        if normalized is None:
            continue
        group = outcomes.get(str(case.get("id", "")), "cohort") if outcomes else "cohort"
        grouped.setdefault(group, []).append(normalized)
    if not grouped:
        return False
    groups = sorted(grouped, key=str)
    plt = _plt()
    fig, axes = plt.subplots(len(groups), selected_k + 1, figsize=(2.45 * (selected_k + 1), 2.65 * len(groups) + 0.8), dpi=180, squeeze=False)
    cmap = ListedColormap(list(colors[:selected_k]))
    for row_index, group in enumerate(groups):
        support = np.zeros((128, 128), dtype="float64")
        counts = np.zeros((selected_k, 128, 128), dtype="float64")
        for labels, mask in grouped[group]:
            support += mask.astype(float)
            for habitat in range(1, selected_k + 1):
                counts[habitat - 1] += ((labels == habitat) & mask).astype(float)
        probabilities = counts / np.maximum(support[None, :, :], 1.0)
        dominant = probabilities.argmax(axis=0) + 1
        confidence = probabilities.max(axis=0)
        dominant[support <= 0] = 0
        composite = np.ma.masked_where(dominant == 0, dominant)
        axes[row_index, 0].imshow(composite, cmap=cmap, vmin=1, vmax=selected_k, alpha=np.where(support > 0, 0.25 + 0.75 * confidence, 0.0))
        axes[row_index, 0].set_title("Dominant habitat", fontsize=9)
        for habitat in range(1, selected_k + 1):
            image = axes[row_index, habitat].imshow(probabilities[habitat - 1], cmap="magma", vmin=0.0, vmax=1.0)
            axes[row_index, habitat].set_title("H%d occupancy" % habitat, fontsize=9, color=colors[(habitat - 1) % len(colors)])
        label = group_labels.get(group, "Single cohort") if group != "cohort" else "Single cohort"
        axes[row_index, 0].text(-0.08, 0.5, "%s (n=%d)" % (label, len(grouped[group])), transform=axes[row_index, 0].transAxes, rotation=90, ha="right", va="center", fontsize=9, fontweight="bold")
        for ax in axes[row_index]:
            ax.set_axis_off()
    fig.colorbar(image, ax=axes[:, 1:].ravel().tolist(), fraction=0.012, pad=0.01, label="Mean occupancy probability")
    fig.suptitle("ROI bounding-box normalized exploratory atlas — not anatomical registration", fontsize=13)
    fig.subplots_adjust(top=0.87, wspace=0.08, hspace=0.18)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(output_path), bbox_inches="tight")
    plt.close(fig)
    return True


def _plot_uncertainty(cases, output_path: Path, colors):
    import numpy as np

    usable = []
    for case in cases:
        view = _case_2d(case)
        if view is None or view.get("entropy") is None:
            continue
        mask = np.asarray(view["mask"], dtype=bool)
        if not bool(mask.any()):
            continue
        score = float(np.nanmean(np.asarray(view["entropy"])[mask]))
        if math.isfinite(score):
            usable.append((score, view))
    usable = sorted(usable, key=lambda item: item[0], reverse=True)[:4]
    if not usable:
        return False
    plt = _plt()
    fig, axes = plt.subplots(2, len(usable), figsize=(3.15 * len(usable), 6.0), dpi=180, squeeze=False)
    image = None
    for index, (score, view) in enumerate(usable):
        _draw_case(axes[0, index], view, colors)
        axes[0, index].set_title("Anonymous case %d\nmean entropy %.2f" % (index + 1, score), fontsize=9)
        mask = np.asarray(view["mask"], dtype=bool)
        entropy = np.ma.masked_where(~mask, np.asarray(view["entropy"], dtype=float))
        image = axes[1, index].imshow(entropy, cmap="inferno", vmin=0.0, vmax=1.0)
        axes[1, index].set_axis_off()
    if image is not None:
        fig.colorbar(image, ax=axes[1, :].tolist(), fraction=0.02, pad=0.015, label="Assignment entropy [0, 1]")
    fig.suptitle("Operational habitat assignment uncertainty (distance-softmax; not calibrated)", fontsize=13)
    fig.subplots_adjust(top=0.88, wspace=0.08, hspace=0.06)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(output_path), bbox_inches="tight")
    plt.close(fig)
    return True


def _plot_consistency(cases_by_category, predictions, output_path: Path, colors):
    import numpy as np

    categories = ["TN", "TP", "FP", "FN"]
    if any(category not in cases_by_category for category in categories):
        return False
    plt = _plt()
    fig, axes = plt.subplots(2, 4, figsize=(12.6, 6.1), dpi=180, squeeze=False)
    image = None
    for index, category in enumerate(categories):
        view = _case_2d(cases_by_category[category])
        if view is None or view.get("consistency") is None:
            plt.close(fig)
            return False
        _draw_case(axes[0, index], view, colors)
        probability = float(predictions[category]["probability"])
        axes[0, index].set_title("%s | P(positive)=%.2f" % (category, probability), fontsize=10)
        mask = np.asarray(view["mask"], dtype=bool)
        values = np.ma.masked_where(~mask, np.asarray(view["consistency"], dtype=float))
        image = axes[1, index].imshow(values, cmap="viridis", vmin=0.0, vmax=1.0)
        axes[1, index].set_axis_off()
    if image is not None:
        fig.colorbar(image, ax=axes[1, :].tolist(), fraction=0.02, pad=0.015, label="Local neighborhood consistency")
    fig.suptitle("Evaluation outcomes: selected-K maps and within-map local consistency", fontsize=13)
    fig.subplots_adjust(top=0.88, wspace=0.06, hspace=0.05)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(output_path), bbox_inches="tight")
    plt.close(fig)
    return True


def _adjacency_evidence(cases, selected_k):
    import numpy as np

    adjacency = np.zeros((selected_k, selected_k), dtype="float64")
    area = np.zeros(selected_k, dtype="float64")
    dimensions = set()
    used = 0
    for case in cases:
        labels = np.asarray(case["labels"], dtype="int16")
        mask = np.asarray(case["mask"], dtype=bool)
        if labels.shape != mask.shape or labels.ndim not in (2, 3):
            continue
        dimensions.add(int(labels.ndim))
        for habitat in range(1, selected_k + 1):
            area[habitat - 1] += int(np.count_nonzero(mask & (labels == habitat)))
        for axis in range(labels.ndim):
            left = [slice(None)] * labels.ndim
            right = [slice(None)] * labels.ndim
            left[axis] = slice(0, -1)
            right[axis] = slice(1, None)
            a = labels[tuple(left)]
            b = labels[tuple(right)]
            valid = mask[tuple(left)] & mask[tuple(right)] & (a != b)
            if not bool(valid.any()):
                continue
            low = a[valid].astype(int) - 1
            high = b[valid].astype(int) - 1
            for first, second in zip(low, high):
                if 0 <= first < selected_k and 0 <= second < selected_k:
                    adjacency[first, second] += 1.0
                    adjacency[second, first] += 1.0
        used += 1
    return adjacency, area, dimensions, used


def _plot_adjacency_network(adjacency, area, output_path: Path, colors):
    import numpy as np

    if float(adjacency.sum()) <= 0 or float(area.sum()) <= 0:
        return False
    k = int(adjacency.shape[0])
    angles = np.linspace(math.pi / 2, math.pi / 2 + 2 * math.pi, k, endpoint=False)
    positions = np.column_stack([np.cos(angles), np.sin(angles)])
    maximum = float(adjacency.max())
    plt = _plt()
    fig, ax = plt.subplots(figsize=(7.2, 6.7), dpi=180)
    for first in range(k):
        for second in range(first + 1, k):
            weight = float(adjacency[first, second])
            if weight <= 0:
                continue
            ax.plot(
                [positions[first, 0], positions[second, 0]],
                [positions[first, 1], positions[second, 1]],
                color="#6D7D88",
                alpha=0.18 + 0.72 * weight / maximum,
                linewidth=0.45 + 7.0 * weight / maximum,
                zorder=1,
            )
    fractions = area / max(float(area.sum()), 1.0)
    for index in range(k):
        ax.scatter(
            positions[index, 0],
            positions[index, 1],
            s=520 + 2600 * fractions[index],
            color=colors[index % len(colors)],
            edgecolor="white",
            linewidth=1.5,
            zorder=2,
        )
        ax.text(positions[index, 0], positions[index, 1], "H%d" % (index + 1), ha="center", va="center", color="white", fontweight="bold", zorder=3)
    ax.text(0, 0, "Shared-boundary\nnetwork", ha="center", va="center", fontsize=12, fontweight="bold")
    ax.set_xlim(-1.45, 1.45)
    ax.set_ylim(-1.35, 1.35)
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title("Spatial habitat adjacency network", fontsize=14)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(output_path), bbox_inches="tight")
    plt.close(fig)
    return True


def _plot_adjacency_heatmap(adjacency, output_path: Path):
    import numpy as np

    if float(adjacency.sum()) <= 0:
        return False
    row_sum = adjacency.sum(axis=1, keepdims=True)
    normalized = adjacency / np.maximum(row_sum, 1.0)
    plt = _plt()
    k = int(adjacency.shape[0])
    fig, ax = plt.subplots(figsize=(6.8, 5.8), dpi=180)
    image = ax.imshow(normalized, cmap="YlOrRd", vmin=0.0, vmax=max(0.01, float(normalized.max())))
    for row in range(k):
        for column in range(k):
            ax.text(column, row, "%.2f" % normalized[row, column], ha="center", va="center", fontsize=8, color="#1E293B")
    labels = ["H%d" % value for value in range(1, k + 1)]
    ax.set_xticks(range(k))
    ax.set_yticks(range(k))
    ax.set_xticklabels(labels)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Adjacent habitat")
    ax.set_ylabel("Index habitat")
    ax.set_title("Row-normalized shared-boundary adjacency (4/6-neighbor)")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04, label="Boundary-contact fraction")
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(output_path), bbox_inches="tight")
    plt.close(fig)
    return True


def render_habitat_spatial_figures(
    output_dir: object,
    habitat_summary: object,
    clinical_table: object = None,
    colors: Optional[Sequence[str]] = None,
) -> Dict[str, str]:
    """Render current-run spatial evidence and write an omission-aware manifest.

    The function returns only paths that were actually generated, plus the
    manifest path.  Omitted outputs are retained in the manifest with the
    evidence requirement that was not met.
    """

    output_root = Path(str(output_dir))
    summary = habitat_summary if isinstance(habitat_summary, dict) else {}
    palette = list(colors or DEFAULT_HABITAT_COLORS)
    contract_error = ""
    try:
        active_path, active, run_dir, map_index_path, selected_k = _active_context(
            output_root, summary
        )
    except ValueError as exc:
        candidate_active = output_root / "habitat" / "active_run.json"
        active_path = candidate_active if candidate_active.is_file() else None
        active = {}
        run_dir = None
        map_index_path = None
        selected_k = 0
        contract_error = str(exc)
    figures_dir = output_root / "analysis" / "habitat_figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    spatial_prefixes = (
        "habitat_raw_image_",
        "habitat_case_map_",
        "habitat_spatial_",
        "habitat_assignment_",
        "habitat_local_consistency",
    )
    for stale in figures_dir.iterdir():
        if stale.is_file() and stale.name.startswith(spatial_prefixes):
            stale.unlink()
    manifest_path = figures_dir / "habitat_spatial_figure_manifest.json"
    source_labels = []
    if active_path is not None:
        source_labels.append(str(active_path))
    if map_index_path is not None:
        source_labels.append(str(map_index_path))
    manifest: Dict[str, object] = {
        "schema": "huangsir.radiomics.habitat_spatial_figures.v1",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "runId": str(active.get("runId", "") or "") if not contract_error else "",
        "selectedHabitatCount": int(selected_k) if selected_k else None,
        "sourcePolicy": "current persisted run only; no synthetic values or static screenshots",
        "figures": [],
    }
    result: Dict[str, str] = {}

    def record(
        key: str,
        status: str,
        title: str,
        caption: str,
        ui_stage: int,
        output_path: Optional[Path] = None,
        caveats: Optional[Sequence[str]] = None,
        sources: Optional[Sequence[str]] = None,
        reason: str = "",
    ) -> None:
        path_text = str(output_path) if output_path is not None and output_path.exists() else ""
        entry = {
            "key": key,
            "status": status,
            "title": title,
            "caption": caption,
            "sources": list(sources or source_labels),
            "caveats": list(caveats or []),
            "uiStage": int(ui_stage),
            "outputPath": path_text,
            "reason": reason,
        }
        manifest["figures"].append(entry)
        if status == "completed" and path_text:
            result[key] = path_text

    spatial_outputs = (
        ("habitatRawImageExamplesPath", "Deidentified ultrasound input and ROI", 2),
        ("habitatCaseMapGalleryPath", "Selected-K habitat map gallery", 2),
        ("habitatSpatialAtlasPath", "ROI shape-normalized exploratory atlas", 2),
        ("habitatAssignmentUncertaintyPath", "Assignment uncertainty gallery", 2),
        ("habitatLocalConsistencyPath", "TN/TP/FP/FN local consistency", 2),
        ("habitatSpatialAdjacencyNetworkPath", "Spatial adjacency network", 3),
        ("habitatSpatialAdjacencyHeatmapPath", "Spatial adjacency heatmap", 3),
    )

    def omit_all_spatial(status: str, reason: str, caption: str) -> Dict[str, str]:
        for key, title, stage in spatial_outputs:
            record(key, status, title, caption, stage, reason=reason)
        return _finalize_spatial_bundle(
            output_root,
            figures_dir,
            run_dir,
            manifest_path,
            manifest,
            result,
        )

    if map_index_path is None or not map_index_path.exists():
        return omit_all_spatial(
            "omitted_invalid_run_contract" if contract_error else "omitted_missing_input",
            contract_error or "missing_current_run_map_index",
            "Not generated because the active Habitat run contract is invalid."
            if contract_error
            else "Not generated because the current run map index is unavailable.",
        )

    try:
        map_index = pd.read_csv(map_index_path, encoding="utf-8-sig")
    except Exception as exc:  # noqa: BLE001
        return omit_all_spatial(
            "omitted_invalid_run_contract",
            "map_index_unreadable: %s" % exc,
            "Not generated because the current run map index cannot be verified.",
        )
    if map_index.empty:
        return omit_all_spatial(
            "omitted_invalid_run_contract",
            "empty_current_run_map_index",
            "Not generated because the current run map index is empty.",
        )
    run_id = str(active.get("runId", "") or "").strip()
    run_column = _find_column(map_index, ["runId", "run_id"])
    k_column = _find_column(map_index, ["habitatK", "selectedK", "habitatCount", "K"])
    if not run_id or not run_column or not k_column:
        return omit_all_spatial(
            "omitted_invalid_run_contract",
            "map_index_missing_run_id_or_k_identity",
            "Not generated because the map index lacks current-run identity columns.",
        )
    run_values = map_index[run_column].astype(str).str.strip()
    if run_values.eq("").any() or not run_values.eq(run_id).all():
        return omit_all_spatial(
            "omitted_invalid_run_contract",
            "map_index_run_id_mismatch",
            "Not generated because the map index contains a foreign or blank runId.",
        )
    numeric_k = pd.to_numeric(map_index[k_column], errors="coerce")
    if (
        numeric_k.isna().any()
        or ((numeric_k % 1) != 0).any()
        or (~numeric_k.between(2, 7)).any()
        or not (numeric_k == selected_k).any()
    ):
        return omit_all_spatial(
            "omitted_invalid_run_contract",
            "map_index_invalid_or_missing_selected_k",
            "Not generated because the map index K identity is invalid.",
        )
    map_index = map_index.loc[numeric_k == selected_k].copy()

    bases = [Path(run_dir)]
    cases = []
    try:
        for _, row in map_index.iterrows():
            case = _load_case(row, bases, Path(run_dir))
            if case is not None:
                cases.append(case)
    except ValueError as exc:
        return omit_all_spatial(
            "omitted_invalid_run_contract",
            "immutable_spatial_artifact_hash_mismatch: %s" % exc,
            "Not generated because an immutable current-run spatial artifact failed verification.",
        )
    predictions, prediction_source = _load_predictions(
        output_root,
        Path(run_dir),
        str(active.get("runId", "") or ""),
        selected_k,
    )
    clinical, clinical_source = _load_clinical_table(clinical_table, summary, output_root)
    outcomes, group_labels, outcome_source = _outcome_map(clinical, summary, predictions)

    raw_path = figures_dir / "habitat_raw_image_examples.png"
    try:
        drawn = _plot_raw_examples(cases, raw_path, palette)
    except Exception:  # noqa: BLE001
        drawn = False
    if drawn:
        record(
            "habitatRawImageExamplesPath",
            "completed",
            "匿名超声输入与 ROI 示例 Deidentified ultrasound input + ROI",
            "当前运行持久化描述符产物中的首通道强度与 ROI 轮廓；不显示患者 ID 或源文件名。",
            2,
            raw_path,
            ["强度为流水线持久化的 ROI 标准化输入显示，不等同于原始位深 DICOM 导出。"],
        )
    else:
        record("habitatRawImageExamplesPath", "omitted_missing_input", "匿名超声输入与 ROI 示例", "需要当前运行的 descriptorMap（channel_stack 与 mask）。", 2, reason="missing_persisted_descriptor_image_or_roi")

    gallery_path = figures_dir / "habitat_case_map_gallery.png"
    try:
        drawn = bool(selected_k >= 2) and _plot_gallery(cases, outcomes, group_labels, gallery_path, palette, selected_k)
    except Exception:  # noqa: BLE001
        drawn = False
    if drawn:
        record(
            "habitatCaseMapGalleryPath",
            "completed",
            "所选 K 生境病例图谱 Selected-K habitat maps",
            "按真实分类结局分组；没有可用分类标签时明确显示为单队列匿名图谱。",
            2,
            gallery_path,
            ["H1–HK 是当前运行冻结的群体中心标签，不代表组织学真值。"],
            source_labels + ([clinical_source or outcome_source] if clinical_source or outcome_source else []),
        )
    else:
        record("habitatCaseMapGalleryPath", "omitted_missing_input", "所选 K 生境病例图谱", "需要所选 K 的真实 label map。", 2, reason="missing_selected_k_label_maps")

    atlas_path = figures_dir / "habitat_spatial_atlas.png"
    try:
        drawn = bool(selected_k >= 2) and _plot_atlas(cases, outcomes, group_labels, atlas_path, palette, selected_k)
    except Exception:  # noqa: BLE001
        drawn = False
    if drawn:
        record(
            "habitatSpatialAtlasPath",
            "completed",
            "ROI 形状标准化探索性空间图谱 Shape-normalized exploratory atlas",
            "各 ROI 外接框缩放到统一网格后，计算 H1–HK 的平均空间占据概率。",
            2,
            atlas_path,
            ["仅为 ROI bounding-box 形状标准化；未进行解剖配准，不得解释为解剖学群体图谱。", "三维病例使用 ROI 最大截面作展示。"],
            source_labels + ([clinical_source or outcome_source] if clinical_source or outcome_source else []),
        )
    else:
        record("habitatSpatialAtlasPath", "omitted_missing_input", "ROI 形状标准化探索性空间图谱", "需要所选 K 标签图及 ROI mask。", 2, reason="missing_label_maps_or_roi_masks")

    uncertainty_path = figures_dir / "habitat_assignment_uncertainty.png"
    try:
        drawn = _plot_uncertainty(cases, uncertainty_path, palette)
    except Exception:  # noqa: BLE001
        drawn = False
    if drawn:
        record(
            "habitatAssignmentUncertaintyPath",
            "completed",
            "生境归属不确定性 Assignment uncertainty",
            "按 ROI 内平均 assignment entropy 选择匿名代表病例，上排为分区，下排为像素级归属熵。",
            2,
            uncertainty_path,
            ["由到冻结中心的距离 softmax 得到，属于操作性归属熵，不是经校准的概率或模型预测不确定性。"],
        )
    else:
        record("habitatAssignmentUncertaintyPath", "omitted_missing_input", "生境归属不确定性", "需要当前运行的 assignmentEntropyMap。", 2, reason="missing_assignment_entropy_maps")

    representatives, representative_model = _prediction_representatives(
        predictions, {str(case.get("id", "")) for case in cases}
    )
    case_lookup = {str(case.get("id", "")): case for case in cases}
    category_cases = {
        category: case_lookup.get(str(item["id"]))
        for category, item in representatives.items()
        if case_lookup.get(str(item["id"])) is not None
    }
    consistency_path = figures_dir / "habitat_local_consistency.png"
    try:
        drawn = bool(representatives) and _plot_consistency(category_cases, representatives, consistency_path, palette)
    except Exception:  # noqa: BLE001
        drawn = False
    if drawn:
        record(
            "habitatLocalConsistencyPath",
            "completed",
            "TN/TP/FP/FN 生境分区与局部一致性 Evaluation outcomes + local consistency",
            "来自 %s 的真实 test/OOF 评估预测；固定阈值 0.5，各类别仅展示匿名代表病例。" % representative_model,
            2,
            consistency_path,
            ["局部一致性为同一标签图的 4/6 邻域一致比例，不是 test-retest、重分割或跨设备稳健性。"],
            source_labels + ([prediction_source] if prediction_source else []),
        )
    else:
        reason = representative_model if not representatives else "missing_local_consistency_maps"
        record("habitatLocalConsistencyPath", "omitted_insufficient_evidence", "TN/TP/FP/FN 生境分区与局部一致性", "仅当同一评估分区包含 TN、TP、FP、FN 且有真实 localConsistencyMap 时生成。", 2, sources=source_labels + ([prediction_source] if prediction_source else []), reason=reason)

    adjacency, area, dimensions, used = _adjacency_evidence(cases, selected_k) if selected_k >= 2 else (None, None, set(), 0)
    adjacency_caveat = "二维采用 4-neighbor、三维采用 6-neighbor，共享边界按相邻像素/体素面对计数；不是特征相关或 SHAP interaction。"
    if len(dimensions) > 1:
        adjacency_caveat += " 当前汇总同时包含二维与三维病例，应分层复核维度效应。"
    network_path = figures_dir / "habitat_spatial_adjacency_network.png"
    try:
        drawn = adjacency is not None and _plot_adjacency_network(adjacency, area, network_path, palette)
    except Exception:  # noqa: BLE001
        drawn = False
    if drawn:
        record("habitatSpatialAdjacencyNetworkPath", "completed", "空间生境邻接网络 Spatial adjacency network", "节点大小表示总体生境面积，边宽表示标签图中跨生境共享边界计数。", 3, network_path, [adjacency_caveat], source_labels)
    else:
        record("habitatSpatialAdjacencyNetworkPath", "omitted_insufficient_evidence", "空间生境邻接网络", "需要至少一个真实标签图及跨生境共享边界。", 3, reason="no_cross_habitat_shared_boundaries")

    heatmap_path = figures_dir / "habitat_spatial_adjacency_heatmap.png"
    try:
        drawn = adjacency is not None and _plot_adjacency_heatmap(adjacency, heatmap_path)
    except Exception:  # noqa: BLE001
        drawn = False
    if drawn:
        record("habitatSpatialAdjacencyHeatmapPath", "completed", "空间邻接热图 Spatial adjacency heatmap", "行归一化的跨生境共享边界比例，H1–HK 均来自所选 K 的冻结标签词汇。", 3, heatmap_path, [adjacency_caveat], source_labels)
    else:
        record("habitatSpatialAdjacencyHeatmapPath", "omitted_insufficient_evidence", "空间邻接热图", "需要至少一个真实标签图及跨生境共享边界。", 3, reason="no_cross_habitat_shared_boundaries")

    manifest["evidenceSummary"] = {
        "selectedMapRows": int(len(map_index)),
        "loadedLabelMaps": int(len(cases)),
        "loadedOutcomeLabels": int(len(outcomes)),
        "adjacencyCases": int(used),
        "spatialDimensions": sorted(int(value) for value in dimensions),
        "patientIdentifiersExposedInFigures": False,
        "sourceFileNamesExposedInFigures": False,
    }
    return _finalize_spatial_bundle(
        output_root,
        figures_dir,
        run_dir,
        manifest_path,
        manifest,
        result,
    )


__all__ = ["render_habitat_spatial_figures"]
