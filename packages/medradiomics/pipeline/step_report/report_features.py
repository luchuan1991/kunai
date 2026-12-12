from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, Optional, Tuple

import pandas as pd

from medradiomics.pipeline.core.ai_runtime import run_ai_action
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
from medradiomics.pipeline.core.safe_paths import (
    UnsafePathError,
    find_preferred_file_no_reparse,
    is_reparse_point,
    iter_files_no_reparse,
)
from medradiomics.pipeline.core.report_time_zero import (
    apply_verified_report_window,
    assess_report_time_zero_contract,
    parse_report_time_values,
)
from medradiomics.models.nlp.report_nlp import build_report_corpus, extract_rules_and_hashing


TABLE_EXTENSIONS = {".csv", ".xlsx", ".xls"}
TEXT_EXTENSIONS = {".txt", ".md", ".json"}
REPORT_SUFFIXES = ("_report", "-report", "_radiology", "-radiology", "_case", "-case", "_record", "-record")
ProgressCallback = Callable[[int, int, str], None]
REPORT_KEYWORDS = {
    "enhancement": ["enhancement", "enhancing", "强化", "增强"],
    "necrosis": ["necrosis", "necrotic", "坏死"],
    "edema": ["edema", "oedema", "水肿"],
    "invasion": ["invasion", "invasive", "侵犯", "浸润"],
    "metastasis": ["metastasis", "metastatic", "转移"],
    "lymph_node": ["lymph node", "lymphadenopathy", "淋巴结"],
    "hemorrhage": ["hemorrhage", "haemorrhage", "bleeding", "出血"],
    "recurrence": ["recurrence", "recurrent", "复发"],
}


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
    raise PipelineInputError(f"报告特征表只支持 .csv / .xlsx / .xls：{path}")


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def require_unique_patient_ids(table: pd.DataFrame, label: str) -> None:
    duplicate_mask = table[ID_COLUMN].duplicated(keep=False)
    if duplicate_mask.any():
        duplicate_patients = int(table.loc[duplicate_mask, ID_COLUMN].nunique())
        raise PipelineInputError(
            f"{label}存在重复 ID（{duplicate_patients} 个患者）；患者级特征表必须每个 ID 仅一行。"
        )


def report_id_from_path(path: Path) -> str:
    stem = path.stem.strip()
    lower = stem.lower()
    for suffix in REPORT_SUFFIXES:
        if lower.endswith(suffix):
            return stem[: -len(suffix)].strip()
    return stem


def find_precomputed_report_table(report_path: Optional[object]) -> Optional[Path]:
    if not report_path:
        return None
    path = Path(str(report_path))
    preferred = [
        "report_features.csv",
        "report_features.xlsx",
        "radiology_report_features.csv",
        "clinical_note_features.csv",
        "features.csv",
        "features.xlsx",
    ]
    try:
        return find_preferred_file_no_reparse(
            path,
            preferred,
            ("*report*feature*.csv", "*note*feature*.csv", "*.csv", "*.xlsx"),
            direct_suffixes=TABLE_EXTENSIONS,
            missing_ok=True,
        )
    except UnsafePathError as exc:
        raise PipelineInputError("报告预计算路径不安全：%s" % exc) from exc


def read_text_file(path: Path) -> str:
    if path.suffix.lower() == ".json":
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = path.read_text(encoding="utf-8", errors="ignore")
        if isinstance(payload, dict):
            return " ".join(str(value) for value in payload.values() if isinstance(value, (str, int, float)))
        if isinstance(payload, list):
            return " ".join(str(value) for value in payload)
        return str(payload)
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def collect_report_files(report_path: Path) -> Dict[str, Path]:
    if report_path.exists() and (report_path.is_symlink() or is_reparse_point(report_path)):
        raise PipelineInputError(f"报告输入不能是符号链接或 junction：{report_path}")
    if report_path.is_file():
        if report_path.suffix.lower() not in TEXT_EXTENSIONS:
            raise PipelineInputError(f"报告文件类型暂不支持：{report_path.suffix}")
        return {report_id_from_path(report_path): report_path}
    if not report_path.exists() or not report_path.is_dir():
        raise PipelineInputError(f"报告路径不存在：{report_path}")
    files = {}
    duplicates = {}
    try:
        candidates = iter_files_no_reparse(report_path)
        paths = list(candidates)
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    for path in paths:
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        patient_id = report_id_from_path(path)
        if patient_id in files:
            duplicates.setdefault(patient_id, [str(files[patient_id])]).append(str(path))
        else:
            files[patient_id] = path
    if duplicates:
        preview = "、".join(sorted(duplicates.keys())[:8])
        raise PipelineInputError(f"临床报告存在重复 ID：{preview}")
    return files


def feature_row_from_text(patient_id: str, text: str, source_path: str = "") -> Dict[str, object]:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    lowered = clean.lower()
    tokens = re.findall(r"[\w\u4e00-\u9fff]+", clean)
    sentences = [item for item in re.split(r"[。！？!?;；\n]+", clean) if item.strip()]
    row: Dict[str, object] = {
        ID_COLUMN: patient_id,
        "report_char_count": int(len(clean)),
        "report_token_count": int(len(tokens)),
        "report_sentence_count": int(len(sentences)),
        "report_numeric_count": int(len(re.findall(r"\d+(?:\.\d+)?", clean))),
        "report_has_size_mm": int(bool(re.search(r"\d+(?:\.\d+)?\s*(mm|cm|毫米|厘米)", clean, flags=re.I))),
        "report_hash_code": int(hashlib.md5(clean.encode("utf-8")).hexdigest()[:8], 16) % 100000 if clean else 0,
    }
    for key, keywords in REPORT_KEYWORDS.items():
        row[f"report_kw_{key}"] = int(any(keyword.lower() in lowered for keyword in keywords))
    if source_path:
        row["report_source_depth"] = len(Path(source_path).parts)
    return row


def text_columns(table: pd.DataFrame) -> list[str]:
    columns = []
    for column in table.columns:
        if column == ID_COLUMN:
            continue
        if not pd.api.types.is_object_dtype(table[column]):
            continue
        values = table[column].dropna().astype(str)
        if not values.empty and float(values.map(len).mean()) >= 20:
            columns.append(column)
    return columns


def load_precomputed_report_features(path: Path, clinical: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, object]]:
    table = read_table(path)
    table.columns = [str(column).strip() for column in table.columns]
    if ID_COLUMN not in table.columns:
        lower_map = {column.lower(): column for column in table.columns}
        if "id" in lower_map:
            table = table.rename(columns={lower_map["id"]: ID_COLUMN})
        else:
            raise PipelineInputError(f"报告表缺少 ID 列：{path}")
    table[ID_COLUMN] = table[ID_COLUMN].map(normalize_id)
    require_unique_patient_ids(table, "报告预计算特征表")
    text_cols = text_columns(table)
    if text_cols:
        rows = []
        for _, row in table.iterrows():
            report_text = " ".join(str(row[column]) for column in text_cols if pd.notna(row[column]))
            rows.append(feature_row_from_text(normalize_id(row[ID_COLUMN]), report_text))
        feature_table = pd.DataFrame(rows)
        mode = "table_text_nlp"
    else:
        feature_table = table.copy()
        mode = "precomputed"
    merged = clinical[[ID_COLUMN]].merge(feature_table, on=ID_COLUMN, how="left", validate="one_to_one")
    missing = int(merged.drop(columns=[ID_COLUMN]).isna().all(axis=1).sum())
    return merged, {
        "mode": mode,
        "source": str(path),
        "missingRows": missing,
        "note": "已读取报告表，并生成结构化报告特征。" if text_cols else "已读取外部预计算报告特征表。",
    }


def build_report_manifest(
    task_id: str,
    clinic_path: Path,
    report_path: Path,
    output_dir: Path,
    clinical: pd.DataFrame,
    matched: pd.DataFrame,
    unmatched: pd.DataFrame,
    feature_table: pd.DataFrame,
    schema: Dict[str, object],
) -> Dict[str, object]:
    queue_dir = output_dir / "report_queue"
    queue_dir.mkdir(parents=True, exist_ok=True)
    matched_path = queue_dir / "matched_report.csv"
    unmatched_path = queue_dir / "unmatched_report.csv"
    clinical_features_path = queue_dir / "clinical_features.csv"
    matched_clinical_path = queue_dir / "matched_clinical.csv"
    matched.to_csv(matched_path, index=False, encoding="utf-8-sig")
    unmatched.to_csv(unmatched_path, index=False, encoding="utf-8-sig")
    feature_columns = list(schema.get("featureColumns", []) or [])
    clinical[[ID_COLUMN] + feature_columns].to_csv(clinical_features_path, index=False, encoding="utf-8-sig")
    matched_export = clinical_export_without_identity(
        clinical[clinical[ID_COLUMN].isin(matched[ID_COLUMN])],
        schema,
    )
    matched_export.to_csv(matched_clinical_path, index=False, encoding="utf-8-sig")
    manifest = {
        "schema": "huangsir.radiomics.report_queue_manifest.v1",
        "taskId": task_id,
        "experimentId": "clinical_report",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "inputs": {"clinic": str(clinic_path), "reportPath": str(report_path)},
        "outputs": {
            "outputDir": str(output_dir),
            "queueDir": str(queue_dir),
            "matchedCohort": str(matched_path),
            "unmatchedCohort": str(unmatched_path),
            "clinicalFeatures": str(clinical_features_path),
            "matchedClinical": str(matched_clinical_path),
            "reportFeatures": str(output_dir / "report_features.csv"),
        },
        "counts": {
            "clinicalRows": int(len(clinical)),
            "matched": int(len(matched)),
            "unmatched": int(len(unmatched)),
            "reportFeatures": max(0, int(len(feature_table.columns) - 1)),
        },
        "clinicalSchema": schema,
    }
    write_json(output_dir / "queue_manifest.json", manifest)
    return manifest


def extract_report_features_from_inputs(
    task_id: str,
    clinic_path: object,
    report_path: object,
    output_dir: object,
    protocol_config: Optional[Dict[str, object]] = None,
    survival_endpoint: object = "",
    positive_class: object = "",
    classification_target: object = "",
    time_zero_config: Optional[Dict[str, object]] = None,
    survival_time_unit: object = "",
    progress_callback: Optional[ProgressCallback] = None,
) -> Dict[str, object]:
    clinic = Path(str(clinic_path))
    report_source = Path(str(report_path))
    out = Path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    selected_protocol = protocol_config or load_protocol_config(out, task_id, "clinical_report", create_default=True)
    protocol = selected_protocol.get("protocol", {}) if isinstance(selected_protocol.get("protocol", {}), dict) else {}
    nlp_config = protocol.get("reportNlp", {}) if isinstance(protocol.get("reportNlp", {}), dict) else {}

    if progress_callback:
        progress_callback(0, 100, "检查临床与报告输入")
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

    time_zero_assessment = assess_report_time_zero_contract(
        clinical,
        report_source,
        time_zero_config,
    )
    corpus, precomputed_table, source_meta = build_report_corpus(
        report_source,
        clinical[ID_COLUMN].tolist(),
        report_time_column=(
            time_zero_assessment.get("reportTimeColumn", "")
            if str(time_zero_assessment.get("status", "") or "") == "verified"
            else ""
        ),
        progress_callback=_scaled_progress_callback(
            progress_callback,
            5,
            30,
            "读取报告文档",
        ),
    )
    if progress_callback:
        progress_callback(30, 100, "报告语料已建立")
    transformer_summary: Dict[str, object] = {}
    rule_summary: Dict[str, object] = {}
    if precomputed_table is not None:
        if str(nlp_config.get("engine", "rules_hashing")) == "transformer":
            raise PipelineInputError("当前选择了 Transformer 报告方案，但上传的是无原始文本的预计算特征表。请上传报告文本或改选结构化报告基线。")
        table = precomputed_table.copy()
        table[ID_COLUMN] = table[ID_COLUMN].map(normalize_id)
        require_unique_patient_ids(table, "报告预计算特征表")
        if str(time_zero_assessment.get("status", "") or "") == "error":
            raise PipelineInputError(str(time_zero_assessment.get("message", "") or "报告时零合同未通过。"))
        feature_table = clinical[[ID_COLUMN]].merge(table, on=ID_COLUMN, how="left", validate="one_to_one")
        if progress_callback:
            progress_callback(90, 100, "预计算报告特征已校验")
        meta = {
            "mode": "precomputed_report_features",
            "source": str(report_source),
            "sourceMeta": source_meta,
            "timeZeroContract": time_zero_assessment,
            "formalValidationEligible": False,
            "note": (
                "已读取外部预计算报告特征；该输入没有文档级时间溯源，"
                "仅允许显式探索性分析，不能冒充已验证的 time-zero 特征。"
            ),
        }
    else:
        if str(time_zero_assessment.get("status", "") or "") == "error":
            raise PipelineInputError(str(time_zero_assessment.get("message", "") or "报告时零合同未通过。"))
        if corpus.empty:
            raise PipelineInputError("没有任何 Clinic ID 与报告文本匹配。")
        corpus, time_zero_assessment = apply_verified_report_window(
            clinical,
            corpus,
            time_zero_assessment,
        )
        corpus = corpus.copy()
        corpus["__parsedDate"] = parse_report_time_values(corpus["date"])
        corpus = corpus.sort_values([ID_COLUMN, "__parsedDate", "documentIndex"], na_position="first")
        max_reports = max(1, int(nlp_config.get("maxReportsPerPatient", 100) or 100))
        corpus = corpus.groupby(ID_COLUMN, group_keys=False).tail(max_reports)
        if not bool(nlp_config.get("longitudinal", False)):
            corpus = corpus.groupby(ID_COLUMN, group_keys=False).tail(1)
        corpus = corpus.drop(columns=["__parsedDate"], errors="ignore").reset_index(drop=True)
        if progress_callback:
            progress_callback(40, 100, "报告时间窗已锁定")
        source_meta["retainedDocuments"] = int(len(corpus))
        source_meta["maxReportsPerPatient"] = max_reports
        source_meta["longitudinal"] = bool(nlp_config.get("longitudinal", False))
        rule_features, rule_summary = extract_rules_and_hashing(
            corpus,
            out / "report_nlp",
            dimensions=int(nlp_config.get("baselineDimensions", 96) or 96),
            progress_callback=_scaled_progress_callback(
                progress_callback,
                40,
                85,
                "提取报告规则与哈希特征",
            ),
        )
        if not bool(nlp_config.get("extractMeasurements", True)):
            rule_features = rule_features.drop(
                columns=[column for column in rule_features.columns if str(column).startswith("report_measurement_")],
                errors="ignore",
            )
        if not bool(nlp_config.get("extractEntities", True)):
            rule_features = rule_features.drop(
                columns=[column for column in rule_features.columns if str(column).startswith("report_entity_")],
                errors="ignore",
            )
        feature_table = rule_features
        if str(nlp_config.get("engine", "rules_hashing")) == "transformer":
            if progress_callback:
                progress_callback(85, 100, "执行报告 Transformer")
            transformer_summary = run_ai_action(
                "report_transformer",
                {
                    "outputDir": str(out / "report_transformer"),
                    "corpusPath": str(rule_summary.get("corpusPath", "")),
                    "config": nlp_config,
                    "protocolId": selected_protocol.get("protocolId", ""),
                },
                out,
                timeout_seconds=12 * 60 * 60,
                request_name="report_transformer",
            )
            transformer_path = Path(str(transformer_summary.get("featurePath", "") or ""))
            if not transformer_path.exists():
                raise PipelineInputError("报告 Transformer 已返回，但没有生成特征表。")
            transformer_features = read_table(transformer_path)
            transformer_features[ID_COLUMN] = transformer_features[ID_COLUMN].map(normalize_id)
            require_unique_patient_ids(transformer_features, "报告 Transformer 特征表")
            feature_table = feature_table.merge(transformer_features, on=ID_COLUMN, how="left", validate="one_to_one")
            if progress_callback:
                progress_callback(95, 100, "Transformer 特征已合并")
        elif progress_callback:
            progress_callback(95, 100, "报告规则特征已汇总")
        require_unique_patient_ids(feature_table, "报告患者级特征表")
        feature_table = clinical[[ID_COLUMN]].merge(feature_table, on=ID_COLUMN, how="left", validate="one_to_one")
        meta = {
            "mode": "transformer_medical_report_features" if transformer_summary else "rules_negation_timeline_hashing",
            "source": str(report_source),
            "sourceMeta": source_meta,
            "ruleSummary": rule_summary,
            "transformerSummary": transformer_summary,
            "timeZeroContract": time_zero_assessment,
            "reportFeatureEvidenceEligible": bool(
                time_zero_assessment.get("timeZeroEvidenceEligible", False)
            ),
            "formalValidationEligible": (
                None
                if time_zero_assessment.get("timeZeroEvidenceEligible") is True
                else False
            ),
            "note": "已输出章节、实体、否定、测量值、时间线和文本表征；Transformer 方案同时记录模型资产指纹。",
        }

    feature_columns = [column for column in feature_table.columns if column != ID_COLUMN]
    if not feature_columns:
        raise PipelineInputError("报告特征表没有可融合的特征列。")
    matched_mask = ~feature_table[feature_columns].isna().all(axis=1)
    matched_ids = set(feature_table.loc[matched_mask, ID_COLUMN])
    matched = pd.DataFrame(
        {
            ID_COLUMN: [item for item in clinical[ID_COLUMN] if item in matched_ids],
            "status": "matched",
            "report_path": str(report_source),
        }
    )
    unmatched = pd.DataFrame(
        {
            ID_COLUMN: [item for item in clinical[ID_COLUMN] if item not in matched_ids],
            "status": "missing_report",
            "report_path": "",
        }
    )
    feature_table = feature_table[feature_table[ID_COLUMN].isin(matched_ids)].reset_index(drop=True)

    output_path = out / "report_features.csv"
    feature_table.to_csv(output_path, index=False, encoding="utf-8-sig")
    request = {
        "schema": "huangsir.radiomics.report_feature_request.v1",
        "action": "extract_report_entities_and_embeddings",
        "status": "completed",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "protocolId": selected_protocol.get("protocolId", ""),
        "engine": nlp_config.get("engine", "rules_hashing"),
        "modelId": nlp_config.get("modelId", ""),
        "completedModules": (
            (["medical_dictionary", "negation"] if bool(nlp_config.get("extractEntities", True)) else [])
            + (["measurement"] if bool(nlp_config.get("extractMeasurements", True)) else [])
            + ["timeline", "stateless_char_hashing"]
            + (["transformer_embedding"] if transformer_summary else [])
        ),
        "timeZeroContract": time_zero_assessment,
        "reportFeatureEvidenceEligible": bool(
            time_zero_assessment.get("timeZeroEvidenceEligible", False)
        ),
        "formalValidationEligible": (
            None
            if time_zero_assessment.get("timeZeroEvidenceEligible") is True
            else False
        ),
        "notes": (
            "已按研究方案执行报告结构化；模型 ID、版本和指纹写入对应 asset 文件。"
            if bool(time_zero_assessment.get("timeZeroEvidenceEligible", False))
            else "本次为显式探索性执行，报告相对 time zero 的可用性未验证。"
        ),
    }
    write_json(out / "report_feature_request.json", request)
    manifest = build_report_manifest(task_id, clinic, report_source, out, clinical, matched, unmatched, feature_table, schema)
    manifest["reportTimeZeroContract"] = time_zero_assessment
    summary = {
        "schema": "huangsir.radiomics.report_feature_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "output": str(output_path),
        "samples": int(len(feature_table)),
        "features": max(0, int(len(feature_table.columns) - 1)),
        "matched": int(len(matched)),
        "unmatched": int(len(unmatched)),
        "manifest": str(out / "queue_manifest.json"),
        "requestPath": str(out / "report_feature_request.json"),
        "protocolId": selected_protocol.get("protocolId", ""),
        "protocolLabel": selected_protocol.get("protocolLabel", ""),
        **meta,
    }
    write_json(out / "report_feature_summary.json", summary)
    manifest.setdefault("outputs", {})["reportSummary"] = str(out / "report_feature_summary.json")
    write_json(out / "queue_manifest.json", manifest)
    if progress_callback:
        progress_callback(100, 100, "报告特征与队列清单已写入")
    return summary


def load_report_feature_summary(output_dir: object) -> Optional[Dict[str, object]]:
    path = Path(str(output_dir)) / "report_feature_summary.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare clinical/radiology report features and queue manifest.")
    parser.add_argument("--task", default="survival", choices=["survival", "classification"])
    parser.add_argument("--clinic", required=True, help="Clinic table path")
    parser.add_argument("--report", required=True, help="Report folder/table path")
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
    parser.add_argument("--index-time-column", default="", help="Clinic time-zero/index timestamp column")
    parser.add_argument("--report-time-column", default="", help="Per-document report timestamp column")
    parser.add_argument("--exploratory-unverified-time-zero", action="store_true", help="Allow clearly labelled exploratory execution without a verified report time-zero contract")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        summary = extract_report_features_from_inputs(
            args.task,
            args.clinic,
            args.report,
            args.output,
            survival_endpoint=args.survival_endpoint,
            survival_time_unit=args.survival_time_unit,
            positive_class=args.positive_class,
            classification_target=args.classification_target,
            time_zero_config={
                "indexTimeColumn": args.index_time_column,
                "reportTimeColumn": args.report_time_column,
                "exploratory": bool(args.exploratory_unverified_time_zero),
            },
        )
    except PipelineInputError as exc:
        print("临床报告工作流失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
