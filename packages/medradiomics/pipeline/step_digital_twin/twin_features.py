from __future__ import annotations

import argparse
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import pandas as pd

from medradiomics.pipeline.core.protocols import load_protocol_config
from medradiomics.pipeline.core.queue_match import (
    ID_COLUMN,
    SURVIVAL_TIME_UNITS,
    PipelineInputError,
    clinical_export_without_identity,
    detect_clinical_schema,
    read_clinical_table,
    validate_selected_classification_target,
    validate_selected_survival_outcome,
)
from medradiomics.pipeline.core.safe_paths import UnsafePathError, is_reparse_point, iter_files_no_reparse
from medradiomics.pipeline.step_digital_twin.twin_analysis import run_digital_twin_analysis


TABLE_EXTENSIONS = {".csv", ".xlsx", ".xls"}
SOURCE_KEYWORDS = {
    "image": ["image", "radiomics", "deep", "imaging", "影像", "影像组学"],
    "record": ["report", "note", "ehr", "record", "病历", "报告"],
    "gene": ["gene", "genomic", "mutation", "rna", "cnv", "基因", "转录"],
    "bioinfo": ["bioinfo", "pathway", "signature", "生信", "通路"],
    "protein": ["protein", "proteomic", "蛋白"],
    "pathology": ["he", "pathology", "wsi", "病理"],
}
TIME_COLUMN_ALIASES = ["date", "time", "datetime", "visit", "timepoint", "日期", "时间", "随访时间", "访视"]
ProgressCallback = Callable[[int, int, str], None]


def _scaled_progress_callback(
    progress_callback: Optional[ProgressCallback],
    start: int,
    end: int,
    stage_name: str,
):
    if progress_callback is None:
        return None

    def callback(completed: int, total: int, _detail: str) -> None:
        ratio = float(completed) / float(max(1, int(total)))
        scaled = int(round(start + (end - start) * max(0.0, min(1.0, ratio))))
        progress_callback(scaled, 100, stage_name)

    return callback


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def atomic_write_csv(path: Path, table: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(".%s.%s.%s.tmp" % (path.name, os.getpid(), uuid.uuid4().hex))
    try:
        table.to_csv(temporary, index=False, encoding="utf-8-sig")
        os.replace(str(temporary), str(path))
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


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
    raise PipelineInputError(f"数字孪生表只支持 .csv / .xlsx / .xls：{path}")


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def source_name_from_path(path: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]+", "_", path.stem.strip()).strip("_").lower()
    if not stem:
        stem = "modality"
    for source, keywords in SOURCE_KEYWORDS.items():
        if any(keyword.lower() in stem for keyword in keywords):
            return source
    return stem[:24]


def collect_tables(multimodal_path: Path) -> list[Path]:
    if multimodal_path.exists() and (multimodal_path.is_symlink() or is_reparse_point(multimodal_path)):
        raise PipelineInputError(f"数字孪生输入不能是符号链接或 junction：{multimodal_path}")
    if multimodal_path.is_file():
        if multimodal_path.suffix.lower() not in TABLE_EXTENSIONS:
            raise PipelineInputError(f"数字孪生暂只读取表格型多模态特征：{multimodal_path.suffix}")
        if multimodal_path.stat().st_size <= 0:
            raise PipelineInputError(f"数字孪生多模态特征表为空：{multimodal_path}")
        return [multimodal_path]
    if not multimodal_path.exists() or not multimodal_path.is_dir():
        raise PipelineInputError(f"数字孪生数据路径不存在：{multimodal_path}")
    tables = []
    try:
        candidates = sorted(iter_files_no_reparse(multimodal_path), key=lambda item: str(item).casefold())
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    for path in candidates:
        if path.suffix.lower() in TABLE_EXTENSIONS and path.stat().st_size > 0:
            tables.append(path)
    if not tables:
        raise PipelineInputError(
            f"数字孪生多模态目录没有可读取的非空 CSV/XLS/XLSX 特征表：{multimodal_path}"
        )
    return tables


def validated_longitudinal_time_order(table: pd.DataFrame) -> Tuple[str, pd.Series, str]:
    duplicate_mask = table[ID_COLUMN].duplicated(keep=False)
    if not duplicate_mask.any():
        return "", pd.Series(index=table.index, dtype=float), ""

    lower_map = {str(column).strip().lower(): str(column) for column in table.columns}
    time_column = next(
        (lower_map[alias.lower()] for alias in TIME_COLUMN_ALIASES if alias.lower() in lower_map),
        "",
    )
    if not time_column:
        raise PipelineInputError(
            "多模态患者级横截面特征表存在重复 ID，但没有可靠时间列；"
            "请先去重，或提供 date/time/datetime/visit/timepoint 等纵向时间列。"
        )

    raw_time = table[time_column]
    numeric_time = pd.to_numeric(raw_time, errors="coerce")
    repeated_numeric = numeric_time.loc[duplicate_mask]
    if repeated_numeric.notna().all():
        order = numeric_time.astype(float)
        time_kind = "numeric"
    else:
        if repeated_numeric.notna().any():
            raise PipelineInputError(
                f"多模态纵向时间列 {time_column} 混合了数值访视序号与日期，无法可靠排序。"
            )
        parsed_time = pd.to_datetime(raw_time, errors="coerce")
        if parsed_time.loc[duplicate_mask].isna().any():
            raise PipelineInputError(
                f"多模态特征表存在重复 ID，但时间列 {time_column} 含空值或不可解析值，无法可靠排序。"
            )
        order = parsed_time
        time_kind = "datetime"

    repeated_times = pd.DataFrame(
        {ID_COLUMN: table.loc[duplicate_mask, ID_COLUMN], "__time_order": order.loc[duplicate_mask]}
    )
    if repeated_times.duplicated([ID_COLUMN, "__time_order"], keep=False).any():
        raise PipelineInputError(
            f"多模态特征表的同一患者在时间列 {time_column} 存在重复时间点，无法确定纵向顺序。"
        )
    return time_column, order, time_kind


def collapse_longitudinal_rows(table: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, object]]:
    if not table[ID_COLUMN].duplicated().any():
        return table, {"longitudinal": False, "repeatedRows": 0, "timeColumn": ""}
    time_column, time_order, time_kind = validated_longitudinal_time_order(table)
    working = table.copy()
    working["__time_order"] = time_order
    working = working.sort_values([ID_COLUMN, "__time_order"], na_position="last")
    numeric_columns = []
    categorical_columns = []
    for column in working.columns:
        if column in {ID_COLUMN, time_column, "__time_order"}:
            continue
        converted = pd.to_numeric(working[column], errors="coerce")
        if float(converted.notna().sum()) / max(1, int(working[column].notna().sum())) >= 0.8:
            working[column] = converted
            numeric_columns.append(str(column))
        else:
            categorical_columns.append(str(column))
    rows = []
    for patient_id, group in working.groupby(ID_COLUMN, sort=False):
        row: Dict[str, object] = {ID_COLUMN: patient_id, "longitudinal_visit_count": int(len(group))}
        for column in numeric_columns:
            values = pd.to_numeric(group[column], errors="coerce").dropna()
            if values.empty:
                continue
            row[f"{column}__baseline"] = float(values.iloc[0])
            row[f"{column}__latest"] = float(values.iloc[-1])
            row[f"{column}__delta"] = float(values.iloc[-1] - values.iloc[0])
            row[f"{column}__mean"] = float(values.mean())
            if len(values) >= 2:
                row[f"{column}__slope_index"] = float((values.iloc[-1] - values.iloc[0]) / max(1, len(values) - 1))
        for column in categorical_columns:
            values = group[column].dropna().astype(str)
            if not values.empty:
                row[f"{column}__latest"] = values.iloc[-1]
        if time_kind == "datetime" and group["__time_order"].notna().sum() >= 2:
            row["longitudinal_span_days"] = float(
                (group["__time_order"].max() - group["__time_order"].min()).total_seconds() / 86400.0
            )
        rows.append(row)
    return pd.DataFrame(rows), {
        "longitudinal": True,
        "repeatedRows": int(len(table) - table[ID_COLUMN].nunique()),
        "timeColumn": time_column,
        "timeKind": time_kind,
        "patients": int(table[ID_COLUMN].nunique()),
    }


def longitudinal_holdout_backtest(table: pd.DataFrame, source: str) -> pd.DataFrame:
    """Fit on earlier visits and predict the final visit for each patient."""

    import numpy as np

    if not table[ID_COLUMN].duplicated().any():
        return pd.DataFrame()
    time_column, time_order, time_kind = validated_longitudinal_time_order(table)
    working = table.copy()
    working["__time_order"] = time_order
    working = working.sort_values([ID_COLUMN, "__time_order"], na_position="last")
    numeric_columns: List[str] = []
    for column in working.columns:
        if column in {ID_COLUMN, time_column, "__time_order"}:
            continue
        converted = pd.to_numeric(working[column], errors="coerce")
        denominator = max(1, int(working[column].notna().sum()))
        if float(converted.notna().sum()) / denominator >= 0.8:
            working[column] = converted
            numeric_columns.append(str(column))
        if len(numeric_columns) >= 64:
            break
    records = []
    for patient_id, group in working.groupby(ID_COLUMN, sort=False):
        for column in numeric_columns:
            valid = group[[column, "__time_order"]].dropna(subset=[column, "__time_order"]).copy()
            if len(valid) < 3:
                continue
            values = pd.to_numeric(valid[column], errors="coerce").to_numpy(dtype=float)
            if time_kind == "datetime":
                timestamps = pd.to_datetime(valid["__time_order"])
                x_values = (timestamps - timestamps.iloc[0]).dt.total_seconds().div(86400.0).to_numpy(dtype=float)
            else:
                x_values = pd.to_numeric(valid["__time_order"], errors="coerce").to_numpy(dtype=float)
            if len(np.unique(x_values[:-1])) < 2:
                continue
            slope, intercept = np.polyfit(x_values[:-1], values[:-1], deg=1)
            predicted = float(intercept + slope * x_values[-1])
            observed = float(values[-1])
            records.append(
                {
                    ID_COLUMN: str(patient_id),
                    "source": source,
                    "feature": str(column),
                    "trainingVisits": int(len(values) - 1),
                    "heldOutTime": float(x_values[-1]),
                    "observed": observed,
                    "predicted": predicted,
                    "error": float(predicted - observed),
                    "absoluteError": float(abs(predicted - observed)),
                    "trajectorySlope": float(slope),
                }
            )
    return pd.DataFrame(records)


def normalize_feature_table(path: Path) -> Tuple[pd.DataFrame, str, Dict[str, object], pd.DataFrame]:
    table = read_table(path)
    table.columns = [str(column).strip() for column in table.columns]
    if ID_COLUMN not in table.columns:
        lower_map = {column.lower(): column for column in table.columns}
        if "id" in lower_map:
            table = table.rename(columns={lower_map["id"]: ID_COLUMN})
        else:
            raise PipelineInputError(f"多模态表缺少 ID 列：{path}")
    table[ID_COLUMN] = table[ID_COLUMN].map(normalize_id)
    source = source_name_from_path(path)
    backtest = longitudinal_holdout_backtest(table, source)
    table, longitudinal_meta = collapse_longitudinal_rows(table)
    rename = {
        column: f"twin_{source}__{column}"
        for column in table.columns
        if column != ID_COLUMN and not str(column).startswith(f"twin_{source}__")
    }
    return table.rename(columns=rename), source, longitudinal_meta, backtest


def build_twin_table(
    clinical: pd.DataFrame,
    tables: Iterable[Path],
    progress_callback: Optional[ProgressCallback] = None,
) -> Tuple[pd.DataFrame, Dict[str, object], pd.DataFrame]:
    table_paths = list(tables)
    source_paths: Dict[str, List[Path]] = {}
    for path in table_paths:
        source_paths.setdefault(source_name_from_path(path), []).append(path)
    duplicate_sources = {
        source: paths
        for source, paths in source_paths.items()
        if len(paths) > 1
    }
    if duplicate_sources:
        details = "；".join(
            "%s=%s" % (
                source,
                "、".join(path.name for path in paths),
            )
            for source, paths in sorted(duplicate_sources.items())
        )
        raise PipelineInputError(
            "数字孪生输入存在重复来源命名空间（%s）；"
            "同一 gene/image/record 等来源当前只允许一个患者级表，请先在来源内按 ID 合并并复核列语义。"
            % details
        )

    fused = clinical[[ID_COLUMN]].copy()
    source_rows = []
    used_sources = []
    backtest_tables = []
    total_tables = max(1, len(table_paths))
    if progress_callback:
        progress_callback(0, total_tables, "对齐多模态特征表")
    for completed, path in enumerate(table_paths, start=1):
        table, source, longitudinal_meta, backtest = normalize_feature_table(path)
        feature_columns = [column for column in table.columns if column != ID_COLUMN]
        if not feature_columns:
            if progress_callback:
                progress_callback(completed, total_tables, "对齐多模态特征表")
            continue
        available_column = f"twin_{source}__available"
        table[available_column] = 1
        row_count = int(len(fused))
        fused = fused.merge(table, on=ID_COLUMN, how="left", validate="one_to_one")
        if len(fused) != row_count:
            raise PipelineInputError(f"多模态来源 {source} 融合后患者行数发生变化，已停止运行。")
        fused[available_column] = fused[available_column].fillna(0).astype(int)
        source_rows.append(
            {
                "source": source,
                "path": str(path),
                "features": int(len(feature_columns)),
                "matched": int((fused[available_column] == 1).sum()),
                "backtestRows": int(len(backtest)),
                **longitudinal_meta,
            }
        )
        if not backtest.empty:
            backtest_tables.append(backtest)
        used_sources.append(source)
        if progress_callback:
            progress_callback(completed, total_tables, "对齐多模态特征表")

    if len(fused.columns) == 1:
        raise PipelineInputError("数字孪生没有任何可融合的多模态患者级特征，不能以 Clinic-only 模式运行。")
    availability_columns = [column for column in fused.columns if column.endswith("__available")]
    if availability_columns:
        fused["twin_available_modality_count"] = fused[availability_columns].sum(axis=1)
        fused["twin_missing_modality_count"] = len(availability_columns) - fused["twin_available_modality_count"]
    numeric_payload = fused.drop(columns=[ID_COLUMN], errors="ignore").apply(pd.to_numeric, errors="coerce")
    fused["twin_feature_missing_rate"] = numeric_payload.isna().mean(axis=1).round(4)
    backtest_table = pd.concat(backtest_tables, ignore_index=True) if backtest_tables else pd.DataFrame()
    return fused, {
        "sources": source_rows,
        "usedSourceLabels": used_sources,
        "availabilityColumns": availability_columns,
        "longitudinalBacktestRows": int(len(backtest_table)),
        "longitudinalBacktestPatients": int(backtest_table[ID_COLUMN].nunique()) if not backtest_table.empty else 0,
    }, backtest_table


def build_twin_manifest(
    task_id: str,
    clinic_path: Path,
    multimodal_path: Path,
    output_dir: Path,
    clinical: pd.DataFrame,
    feature_table: pd.DataFrame,
    schema: Dict[str, object],
) -> Dict[str, object]:
    queue_dir = output_dir / "twin_queue"
    queue_dir.mkdir(parents=True, exist_ok=True)
    matched_path = queue_dir / "matched_twin.csv"
    unmatched_path = queue_dir / "unmatched_twin.csv"
    clinical_features_path = queue_dir / "clinical_features.csv"
    matched_clinical_path = queue_dir / "matched_clinical.csv"
    matched = pd.DataFrame({ID_COLUMN: clinical[ID_COLUMN].tolist(), "status": "matched"})
    unmatched = pd.DataFrame(columns=[ID_COLUMN, "status"])
    matched.to_csv(matched_path, index=False, encoding="utf-8-sig")
    unmatched.to_csv(unmatched_path, index=False, encoding="utf-8-sig")
    feature_columns = list(schema.get("featureColumns", []) or [])
    clinical[[ID_COLUMN] + feature_columns].to_csv(clinical_features_path, index=False, encoding="utf-8-sig")
    clinical_export_without_identity(clinical, schema).to_csv(
        matched_clinical_path,
        index=False,
        encoding="utf-8-sig",
    )
    manifest = {
        "schema": "huangsir.radiomics.twin_queue_manifest.v1",
        "taskId": task_id,
        "experimentId": "digital_twin",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "inputs": {"clinic": str(clinic_path), "multimodalPath": str(multimodal_path)},
        "outputs": {
            "outputDir": str(output_dir),
            "queueDir": str(queue_dir),
            "matchedCohort": str(matched_path),
            "unmatchedCohort": str(unmatched_path),
            "clinicalFeatures": str(clinical_features_path),
            "matchedClinical": str(matched_clinical_path),
            "twinFeatures": str(output_dir / "twin_features.csv"),
        },
        "counts": {
            "clinicalRows": int(len(clinical)),
            "matched": int(len(matched)),
            "unmatched": 0,
            "twinFeatures": max(0, int(len(feature_table.columns) - 1)),
        },
        "clinicalSchema": schema,
    }
    write_json(output_dir / "queue_manifest.json", manifest)
    return manifest


def extract_twin_features_from_inputs(
    task_id: str,
    clinic_path: object,
    multimodal_path: object,
    output_dir: object,
    protocol_config: Optional[Dict[str, object]] = None,
    survival_endpoint: object = "",
    positive_class: object = "",
    classification_target: object = "",
    survival_time_unit: object = "",
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    clinic = Path(str(clinic_path))
    multimodal_source = Path(str(multimodal_path))
    out = Path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    longitudinal_backtest_path = out / "twin_longitudinal_backtest.csv"
    if longitudinal_backtest_path.exists():
        longitudinal_backtest_path.unlink()
    selected_protocol = protocol_config or load_protocol_config(out, task_id, "digital_twin", create_default=True)

    if progress_callback:
        progress_callback(0, 100, "检查数字孪生输入")
    clinical = read_clinical_table(clinic)
    schema = detect_clinical_schema(
        clinical,
        task_id,
        survival_endpoint=survival_endpoint,
        positive_class=positive_class,
        classification_target=classification_target,
        survival_time_unit=survival_time_unit,
    )
    if task_id == "survival" and schema.get("missingSurvivalColumns"):
        missing = "、".join(schema["missingSurvivalColumns"])
        raise PipelineInputError("生存任务至少需要一组完整结局对；当前缺少：" + missing)
    if task_id == "survival":
        validate_selected_survival_outcome(clinical, schema)
    else:
        validate_selected_classification_target(clinical, schema)
    if progress_callback:
        progress_callback(5, 100, "临床结局合同已校验")

    tables = collect_tables(multimodal_source)
    if progress_callback:
        progress_callback(10, 100, "多模态表清单已建立")
    feature_table, source_meta, longitudinal_backtest = build_twin_table(
        clinical,
        tables,
        progress_callback=_scaled_progress_callback(
            progress_callback,
            10,
            40,
            "对齐多模态特征表",
        ),
    )
    output_path = out / "twin_features.csv"
    atomic_write_csv(output_path, feature_table)
    if not longitudinal_backtest.empty:
        atomic_write_csv(longitudinal_backtest_path, longitudinal_backtest)

    request = {
        "schema": "huangsir.radiomics.digital_twin_request.v1",
        "action": "fit_multimodal_patient_twin",
        "status": "accepted",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "allowedMissingness": True,
        "protocolId": selected_protocol.get("protocolId", ""),
        "requestedModules": list(((selected_protocol.get("protocol", {}) or {}).get("digitalTwin", {}) or {}).get("modules", [])),
        "notes": "已执行缺失感知表示与患者相似网络；纵向/反事实模块是否运行由固定研究方案和数据字段共同决定。",
    }
    write_json(out / "digital_twin_request.json", request)
    manifest = build_twin_manifest(task_id, clinic, multimodal_source, out, clinical, feature_table, schema)
    twin_analysis = run_digital_twin_analysis(
        manifest,
        clinical,
        feature_table,
        selected_protocol,
        out / "digital_twin",
        longitudinal_backtest=longitudinal_backtest,
        progress_callback=_scaled_progress_callback(
            progress_callback,
            40,
            95,
            "数字孪生分析",
        ),
    )
    request["status"] = "completed_with_readiness_checks"
    request["requestedMaturityLevel"] = twin_analysis.get("requestedMaturityLevel", "L1")
    request["achievedMaturityLevel"] = twin_analysis.get("achievedMaturityLevel", "L1")
    request["moduleStatus"] = {
        "trajectory": ((twin_analysis.get("trajectory", {}) or {}).get("status", "not_requested")),
        "individualCalibration": ((twin_analysis.get("individualCalibration", {}) or {}).get("status", "not_requested")),
        "counterfactual": ((twin_analysis.get("counterfactual", {}) or {}).get("status", "not_requested")),
    }
    write_json(out / "digital_twin_request.json", request)
    summary = {
        "schema": "huangsir.radiomics.twin_feature_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "output": str(output_path),
        "samples": int(len(feature_table)),
        "features": max(0, int(len(feature_table.columns) - 1)),
        "manifest": str(out / "queue_manifest.json"),
        "requestPath": str(out / "digital_twin_request.json"),
        "tables": int(len(tables)),
        "mode": "multimodal_digital_twin",
        "protocolId": selected_protocol.get("protocolId", ""),
        "protocolLabel": selected_protocol.get("protocolLabel", ""),
        "digitalTwinAnalysis": twin_analysis,
        "longitudinalBacktestPath": str(longitudinal_backtest_path) if longitudinal_backtest_path.exists() else "",
        **source_meta,
    }
    write_json(out / "twin_feature_summary.json", summary)
    manifest.setdefault("outputs", {})["twinSummary"] = str(out / "twin_feature_summary.json")
    write_json(out / "queue_manifest.json", manifest)
    if progress_callback:
        progress_callback(100, 100, "数字孪生结果与队列清单已写入")
    return summary


def load_twin_feature_summary(output_dir: object) -> Optional[Dict[str, object]]:
    path = Path(str(output_dir)) / "twin_feature_summary.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare digital twin multimodal feature table and queue manifest.")
    parser.add_argument("--task", default="survival", choices=["survival", "classification"])
    parser.add_argument("--clinic", required=True, help="Clinic table path")
    parser.add_argument("--multimodal", required=True, help="Multimodal feature table/folder")
    parser.add_argument("--output", required=True, help="Output folder")
    parser.add_argument(
        "--survival-endpoint",
        default="",
        choices=["", "OS", "PFS", "DFS"],
        help="Explicit OS/PFS/DFS endpoint when more than one pair is present",
    )
    parser.add_argument(
        "--survival-time-unit",
        default="",
        choices=[""] + list(SURVIVAL_TIME_UNITS),
        help="Explicit days/weeks/months/years follow-up unit; omitted legacy input is never guessed",
    )
    parser.add_argument("--positive-class", default="", help="Explicit positive class label for binary classification")
    parser.add_argument("--classification-target", default="", help="Explicit classification target column when multiple candidates are present")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        summary = extract_twin_features_from_inputs(
            args.task,
            args.clinic,
            args.multimodal,
            args.output,
            survival_endpoint=args.survival_endpoint,
            survival_time_unit=args.survival_time_unit,
            positive_class=args.positive_class,
            classification_target=args.classification_target,
        )
    except PipelineInputError as exc:
        print("数字孪生工作流失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
