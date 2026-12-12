from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, Optional

import pandas as pd

from medradiomics.pipeline.core.queue_match import ID_COLUMN, PipelineInputError
from medradiomics.pipeline.core.research_readiness import merge_exploratory_readiness


def read_json(path: Path, label: str) -> Dict[str, object]:
    if not path.exists():
        raise PipelineInputError(f"{label} 不存在：{path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PipelineInputError(f"{label} 格式错误：{path}") from exc


def read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    if suffix == ".xlsx":
        return pd.read_excel(path, engine="openpyxl")
    if suffix == ".xls":
        return pd.read_excel(path, engine="xlrd")
    raise PipelineInputError(f"融合表只支持 .csv / .xlsx / .xls：{path}")


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def require_unique_patient_ids(table: pd.DataFrame, source: str) -> None:
    duplicate_mask = table[ID_COLUMN].duplicated(keep=False)
    if duplicate_mask.any():
        duplicate_patients = int(table.loc[duplicate_mask, ID_COLUMN].nunique())
        raise PipelineInputError(
            f"{source} 特征表存在重复 ID（{duplicate_patients} 个患者）；患者级特征表必须每个 ID 仅一行。"
        )


def normalize_table(table: pd.DataFrame, source: str) -> pd.DataFrame:
    table = table.copy()
    table.columns = [str(column).strip() for column in table.columns]
    if ID_COLUMN not in table.columns:
        lower_map = {column.lower(): column for column in table.columns}
        if "id" in lower_map:
            table = table.rename(columns={lower_map["id"]: ID_COLUMN})
        else:
            raise PipelineInputError(f"{source} 特征表缺少 ID 列。")
    table[ID_COLUMN] = table[ID_COLUMN].map(normalize_id)
    require_unique_patient_ids(table, source)
    rename_map = {
        column: f"{source}__{column}"
        for column in table.columns
        if column != ID_COLUMN and not str(column).startswith(f"{source}__")
    }
    return table.rename(columns=rename_map)


def existing_first(paths: Iterable[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def load_manifest(manifest_path: object) -> Dict[str, object]:
    return read_json(Path(str(manifest_path)), "队列清单")


def output_dir_from_manifest(manifest: Dict[str, object]) -> Path:
    outputs = manifest.get("outputs", {})
    output_dir = outputs.get("outputDir") if isinstance(outputs, dict) else ""
    if not output_dir:
        raise PipelineInputError("队列清单缺少 outputs.outputDir。")
    return Path(str(output_dir))


def ordered_ids_from_manifest(manifest: Dict[str, object]) -> pd.DataFrame:
    outputs = manifest.get("outputs", {})
    matched_path = Path(str(outputs.get("preprocessedQueue") or outputs.get("matchedCohort", ""))) if isinstance(outputs, dict) else Path("")
    if not matched_path.exists():
        raise PipelineInputError(f"没有找到匹配队列表：{matched_path}")
    table = pd.read_csv(matched_path, encoding="utf-8-sig")
    if "status" in table.columns:
        table = table[table["status"].isin(["matched", "preprocessed", "copied"])].copy()
    if ID_COLUMN not in table.columns:
        raise PipelineInputError("匹配队列表缺少 ID 列。")
    ordered = pd.DataFrame({ID_COLUMN: table[ID_COLUMN].map(normalize_id)})
    require_unique_patient_ids(ordered, "匹配队列")
    return ordered


def source_paths_from_manifest(manifest: Dict[str, object], output_dir: Path) -> Dict[str, Optional[Path]]:
    outputs = manifest.get("outputs", {})
    clinical = Path(str(outputs.get("clinicalFeatures", ""))) if isinstance(outputs, dict) else None
    return {
        "clinic": clinical if clinical and clinical.exists() else None,
        "rad": existing_first([output_dir / "features.csv", output_dir / "radiomics_features.csv"]),
        "deep": existing_first([output_dir / "deep_features.csv"]),
        "habitat": existing_first([output_dir / "habitat_features.csv"]),
        "he": existing_first([output_dir / "he_features.csv"]),
        "report": existing_first([output_dir / "report_features.csv"]),
        "twin": existing_first([output_dir / "twin_features.csv"]),
    }


def build_feature_fusion_table(
    manifest_path: object,
    output_csv: Optional[object] = None,
    include_sources: Optional[Iterable[str]] = None,
) -> Dict[str, object]:
    manifest = load_manifest(manifest_path)
    output_dir = output_dir_from_manifest(manifest)
    output_dir.mkdir(parents=True, exist_ok=True)
    include = set(include_sources or ["clinic", "rad", "deep", "habitat", "he", "report", "twin"])
    source_paths = source_paths_from_manifest(manifest, output_dir)

    fused = ordered_ids_from_manifest(manifest)
    used_sources = []
    source_feature_counts: Dict[str, int] = {}
    missing_sources = []

    for source in ["clinic", "rad", "deep", "habitat", "he", "report", "twin"]:
        if source not in include:
            continue
        path = source_paths.get(source)
        if not path:
            missing_sources.append(source)
            continue
        table = normalize_table(read_table(path), source)
        source_feature_counts[source] = max(0, int(len(table.columns) - 1))
        row_count = int(len(fused))
        try:
            fused = fused.merge(table, on=ID_COLUMN, how="left", validate="one_to_one")
        except pd.errors.MergeError as exc:
            raise PipelineInputError(f"{source} 特征表无法按患者一对一融合。") from exc
        if len(fused) != row_count:
            raise PipelineInputError(f"{source} 特征融合导致患者行数变化，已停止运行。")
        used_sources.append({"source": source, "path": str(path), "features": source_feature_counts[source]})

    if len(fused.columns) <= 1:
        raise PipelineInputError("没有找到可融合的特征表。")

    output_path = Path(str(output_csv)) if output_csv else output_dir / "fusion_table.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fused.to_csv(output_path, index=False, encoding="utf-8-sig")

    summary = {
        "schema": "huangsir.radiomics.feature_fusion_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "output": str(output_path),
        "samples": int(len(fused)),
        "features": max(0, int(len(fused.columns) - 1)),
        "usedSources": used_sources,
        "missingSources": missing_sources,
        "sourceFeatureCounts": source_feature_counts,
    }
    readiness_sources = [manifest]
    for source, summary_name in (
        ("deep", "deep_feature_summary.json"),
        ("habitat", "habitat_feature_summary.json"),
    ):
        if source not in include:
            continue
        source_summary_path = output_dir / summary_name
        if not source_summary_path.is_file():
            continue
        try:
            source_summary = json.loads(source_summary_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            source_summary = {}
        if isinstance(source_summary, dict):
            readiness_sources.append(source_summary)
    merge_exploratory_readiness(summary, *readiness_sources)
    summary_path = output_path.with_name("fusion_summary.json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest.setdefault("outputs", {})["fusionTable"] = str(output_path)
    manifest["fusionSummary"] = str(summary_path)
    merge_exploratory_readiness(manifest, summary)
    Path(str(manifest_path)).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary


def load_fusion_summary(output_dir: object) -> Optional[Dict[str, object]]:
    path = Path(str(output_dir)) / "fusion_summary.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build a fusion table from clinical, radiomics, deep, habitat, HE, report, and digital-twin features.")
    parser.add_argument("--manifest", required=True, help="Path to queue_manifest.json")
    parser.add_argument("--output", default="", help="Output fusion_table.csv")
    parser.add_argument("--sources", default="clinic,rad,deep,habitat,he,report,twin", help="Comma-separated sources to include")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    sources = [item.strip() for item in args.sources.split(",") if item.strip()]
    try:
        summary = build_feature_fusion_table(
            manifest_path=args.manifest,
            output_csv=args.output or None,
            include_sources=sources,
        )
    except PipelineInputError as exc:
        print("特征融合失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
