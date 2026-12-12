from __future__ import annotations

import json
import math
import re
import stat
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

from medradiomics.pipeline.core.queue_match import ID_COLUMN, PipelineInputError
from medradiomics.pipeline.core.report_time_zero import parse_report_time_values
from medradiomics.pipeline.core.safe_paths import UnsafePathError, inspect_path_no_reparse, iter_files_no_reparse


ENTITY_DICTIONARY = {
    "enhancement": ["enhancement", "enhancing", "强化", "增强"],
    "necrosis": ["necrosis", "necrotic", "坏死"],
    "edema": ["edema", "oedema", "水肿"],
    "invasion": ["invasion", "invasive", "侵犯", "浸润"],
    "metastasis": ["metastasis", "metastatic", "转移"],
    "lymph_node": ["lymph node", "lymphadenopathy", "淋巴结"],
    "hemorrhage": ["hemorrhage", "haemorrhage", "bleeding", "出血"],
    "recurrence": ["recurrence", "recurrent", "复发"],
    "progression": ["progression", "progressive", "进展"],
    "response": ["response", "remission", "缓解", "退缩"],
    "stable": ["stable disease", "unchanged", "稳定", "无明显变化"],
    "mass": ["mass", "lesion", "nodule", "肿块", "病灶", "结节"],
    "vessel": ["vascular", "vessel", "血管", "包绕血管"],
    "bone": ["bone invasion", "osseous", "骨质破坏", "骨侵犯"],
}

NEGATION_PATTERNS = ["no ", "not ", "without ", "negative for", "denies ", "无", "未见", "未发现", "否认", "不伴"]
UNCERTAIN_PATTERNS = ["possible", "possibly", "suspected", "cannot exclude", "考虑", "可能", "疑似", "待排", "不除外"]
HISTORY_PATTERNS = ["history of", "previous", "prior", "既往", "曾", "术后", "治疗后"]
DATE_ALIASES = ["date", "report_date", "exam_date", "time", "datetime", "日期", "检查日期", "报告日期", "时间"]
ProgressCallback = Callable[[int, int, str], None]


def normalize_id(value: object) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def read_table(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    if path.suffix.lower() == ".xlsx":
        return pd.read_excel(path, engine="openpyxl")
    if path.suffix.lower() == ".xls":
        return pd.read_excel(path, engine="xlrd")
    raise PipelineInputError(f"报告表类型不支持：{path}")


def read_text_file(path: Path) -> str:
    if path.suffix.lower() == ".json":
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                return " ".join(str(value) for value in payload.values() if isinstance(value, (str, int, float)))
            if isinstance(payload, list):
                return " ".join(str(value) for value in payload)
            return str(payload)
        except Exception:  # noqa: BLE001
            pass
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def text_columns(table: pd.DataFrame) -> List[str]:
    columns = []
    for column in table.columns:
        if str(column) == ID_COLUMN or not pd.api.types.is_object_dtype(table[column]):
            continue
        values = table[column].dropna().astype(str)
        if not values.empty and float(values.map(len).mean()) >= 12:
            columns.append(str(column))
    return columns


def date_column(table: pd.DataFrame) -> Optional[str]:
    lower_map = {str(column).strip().lower(): str(column) for column in table.columns}
    for alias in DATE_ALIASES:
        if alias.lower() in lower_map:
            return lower_map[alias.lower()]
    for column in table.columns:
        if pd.api.types.is_datetime64_any_dtype(table[column]):
            return str(column)
    return None


def _date_from_filename(path: Path) -> str:
    match = re.search(r"(20\d{2})[-_]?([01]\d)[-_]?([0-3]\d)", path.stem)
    if match:
        return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
    return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")


def _match_patient_id(stem: str, clinical_ids: Sequence[str]) -> Optional[str]:
    normalized = stem.strip()
    lower = normalized.lower()
    suffixes = ("_report", "-report", "_radiology", "-radiology", "_case", "-case", "_record", "-record")
    for suffix in suffixes:
        if lower.endswith(suffix):
            normalized = normalized[: -len(suffix)]
            break
    if normalized in set(clinical_ids):
        return normalized
    for patient_id in sorted(clinical_ids, key=len, reverse=True):
        if normalized == patient_id or normalized.startswith(patient_id + "_") or normalized.startswith(patient_id + "-"):
            return patient_id
    return None


def build_report_corpus(
    source: Path,
    clinical_ids: Iterable[object],
    report_time_column: object = "",
    progress_callback: Optional[ProgressCallback] = None,
) -> Tuple[pd.DataFrame, Optional[pd.DataFrame], Dict[str, object]]:
    ids = [normalize_id(value) for value in clinical_ids]
    records: List[Dict[str, object]] = []
    try:
        source_status = inspect_path_no_reparse(source, allow_missing=True)
    except UnsafePathError as exc:
        raise PipelineInputError("报告来源路径不安全：%s" % exc) from exc
    if source_status is None:
        if progress_callback:
            progress_callback(1, 1, "报告来源检查")
        return pd.DataFrame(records), None, {"sourceType": "text_files", "textColumns": [], "dateColumn": "filename_or_mtime"}
    if stat.S_ISREG(source_status.st_mode) and source.suffix.lower() in {".csv", ".xlsx", ".xls"}:
        table = read_table(source)
        table.columns = [str(column).strip() for column in table.columns]
        if ID_COLUMN not in table.columns:
            lower_map = {str(column).lower(): str(column) for column in table.columns}
            if "id" in lower_map:
                table = table.rename(columns={lower_map["id"]: ID_COLUMN})
            else:
                raise PipelineInputError(f"报告表缺少 ID 列：{source}")
        table[ID_COLUMN] = table[ID_COLUMN].map(normalize_id)
        requested_time_column = str(report_time_column or "").strip()
        if requested_time_column:
            column_lookup = {
                str(column).strip().casefold(): str(column).strip()
                for column in table.columns
            }
            date_col = column_lookup.get(requested_time_column.casefold())
            if not date_col:
                raise PipelineInputError(
                    "报告文本表不存在显式配置的报告时间列：%s。" % requested_time_column
                )
        else:
            date_col = date_column(table)
        text_cols = [
            column
            for column in text_columns(table)
            if not date_col or str(column) != str(date_col)
        ]
        if not text_cols:
            if progress_callback:
                progress_callback(1, 1, "预计算报告表检查")
            return pd.DataFrame(), table, {"sourceType": "precomputed_features", "textColumns": []}
        total_rows = max(1, int(len(table)))
        if progress_callback:
            progress_callback(0, total_rows, "读取报告文本表")
        for completed, (row_index, row) in enumerate(table.iterrows(), start=1):
            patient_id = normalize_id(row[ID_COLUMN])
            text = " ".join(str(row[column]) for column in text_cols if pd.notna(row[column])).strip()
            if patient_id not in ids or not text:
                if progress_callback:
                    progress_callback(completed, total_rows, "读取报告文本表")
                continue
            date_value = str(row[date_col]) if date_col and pd.notna(row[date_col]) else ""
            records.append({ID_COLUMN: patient_id, "text": text, "date": date_value, "sourcePath": str(source), "documentIndex": int(row_index)})
            if progress_callback:
                progress_callback(completed, total_rows, "读取报告文本表")
        return pd.DataFrame(records), None, {"sourceType": "text_table", "textColumns": text_cols, "dateColumn": date_col or ""}

    try:
        candidates = list(iter_files_no_reparse(source))
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    total_paths = max(1, int(len(candidates)))
    if progress_callback:
        progress_callback(0, total_paths, "读取报告文档")
    for completed, path in enumerate(candidates, start=1):
        if path.suffix.lower() not in {".txt", ".md", ".json"}:
            if progress_callback:
                progress_callback(completed, total_paths, "读取报告文档")
            continue
        patient_id = _match_patient_id(path.stem, ids)
        if not patient_id:
            if progress_callback:
                progress_callback(completed, total_paths, "读取报告文档")
            continue
        text = read_text_file(path).strip()
        if not text:
            if progress_callback:
                progress_callback(completed, total_paths, "读取报告文档")
            continue
        records.append({ID_COLUMN: patient_id, "text": text, "date": _date_from_filename(path), "sourcePath": str(path), "documentIndex": int(len(records))})
        if progress_callback:
            progress_callback(completed, total_paths, "读取报告文档")
    return pd.DataFrame(records), None, {"sourceType": "text_files", "textColumns": [], "dateColumn": "filename_or_mtime"}


def _entity_mentions(text: str, entity: str, keywords: Sequence[str]) -> Dict[str, object]:
    lowered = text.lower()
    present = 0
    negated = 0
    uncertain = 0
    historical = 0
    snippets = []
    spans = []
    for keyword in keywords:
        keyword_lower = keyword.lower()
        start = 0
        while True:
            position = lowered.find(keyword_lower, start)
            if position < 0:
                break
            left = lowered[max(0, position - 24):position]
            right = lowered[position: min(len(lowered), position + len(keyword_lower) + 24)]
            context = left + right
            is_negated = any(pattern in left for pattern in NEGATION_PATTERNS)
            is_uncertain = any(pattern in context for pattern in UNCERTAIN_PATTERNS)
            is_historical = any(pattern in left for pattern in HISTORY_PATTERNS)
            if is_negated:
                negated += 1
            else:
                present += 1
            uncertain += int(is_uncertain)
            historical += int(is_historical)
            snippet_start = max(0, position - 20)
            snippet_end = min(len(text), position + len(keyword) + 20)
            snippet = text[snippet_start:snippet_end]
            snippets.append(snippet)
            spans.append(
                {
                    "start": int(position),
                    "end": int(position + len(keyword)),
                    "keyword": text[position:position + len(keyword)],
                    "assertion": "negated" if is_negated else "uncertain" if is_uncertain else "historical" if is_historical else "present",
                    "evidence": snippet,
                }
            )
            start = position + max(1, len(keyword_lower))
    return {
        "entity": entity,
        "present": present,
        "negated": negated,
        "uncertain": uncertain,
        "historical": historical,
        "snippets": snippets[:5],
        "evidenceSpans": spans[:20],
    }


def _measurement_features(text: str) -> Dict[str, float]:
    values_mm = []
    for value, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(mm|cm|毫米|厘米)", text, flags=re.I):
        numeric = float(value)
        if unit.lower() in {"cm", "厘米"}:
            numeric *= 10.0
        values_mm.append(numeric)
    return {
        "report_measurement_count": float(len(values_mm)),
        "report_max_measurement_mm": float(max(values_mm)) if values_mm else 0.0,
        "report_mean_measurement_mm": float(sum(values_mm) / len(values_mm)) if values_mm else 0.0,
    }


def extract_rules_and_hashing(
    corpus: pd.DataFrame,
    output_dir: Path,
    dimensions: int = 96,
    progress_callback: Optional[ProgressCallback] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    import numpy as np

    if corpus.empty:
        raise PipelineInputError("没有可用于报告 NLP 的文本记录。")
    output_dir.mkdir(parents=True, exist_ok=True)
    corpus = corpus.copy()
    corpus[ID_COLUMN] = corpus[ID_COLUMN].map(normalize_id)
    corpus["text"] = corpus["text"].fillna("").astype(str).map(lambda value: re.sub(r"\s+", " ", value).strip())
    corpus["parsedDate"] = parse_report_time_values(corpus["date"])
    sort_columns = [ID_COLUMN, "parsedDate"]
    if "documentIndex" in corpus.columns:
        sort_columns.append("documentIndex")
    corpus = corpus.sort_values(
        sort_columns,
        na_position="last",
        kind="mergesort",
    ).reset_index(drop=True)
    entity_rows = []
    document_rows = []
    total_documents = max(1, int(len(corpus)))
    if progress_callback:
        progress_callback(0, total_documents, "报告规则特征")
    for completed, (_, record) in enumerate(corpus.iterrows(), start=1):
        text = str(record["text"])
        patient_id = str(record[ID_COLUMN])
        tokens = re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]", text)
        sentences = [item for item in re.split(r"[。！？!?;；\n]+", text) if item.strip()]
        row: Dict[str, object] = {
            ID_COLUMN: patient_id,
            "report_document_count": 1.0,
            "report_char_count": float(len(text)),
            "report_token_count": float(len(tokens)),
            "report_sentence_count": float(len(sentences)),
            "report_numeric_count": float(len(re.findall(r"\d+(?:\.\d+)?", text))),
            "report_section_findings": float(len(re.findall(r"findings|所见|检查所见", text, flags=re.I))),
            "report_section_impression": float(len(re.findall(r"impression|conclusion|诊断|结论|提示", text, flags=re.I))),
            "report_section_history": float(len(re.findall(r"history|clinical information|病史|主诉", text, flags=re.I))),
            **_measurement_features(text),
        }
        for entity, keywords in ENTITY_DICTIONARY.items():
            mention = _entity_mentions(text, entity, keywords)
            row[f"report_entity_{entity}_present"] = float(mention["present"])
            row[f"report_entity_{entity}_negated"] = float(mention["negated"])
            row[f"report_entity_{entity}_uncertain"] = float(mention["uncertain"])
            row[f"report_entity_{entity}_historical"] = float(mention["historical"])
            if mention["present"] or mention["negated"] or mention["uncertain"]:
                entity_rows.append({ID_COLUMN: patient_id, "date": str(record.get("date", "")), **mention})
        document_rows.append(row)
        if progress_callback:
            progress_callback(completed, total_documents, "报告规则特征")
    document_features = pd.DataFrame(document_rows)
    aggregate = document_features.groupby(ID_COLUMN, as_index=False).sum(numeric_only=True)
    date_summary = corpus.groupby(ID_COLUMN).agg(
        report_first_date=("parsedDate", "min"),
        report_last_date=("parsedDate", "max"),
        report_longitudinal_documents=("text", "count"),
    ).reset_index()
    date_summary["report_timeline_days"] = (date_summary["report_last_date"] - date_summary["report_first_date"]).dt.total_seconds().div(86400).fillna(0.0)
    date_summary = date_summary.drop(columns=["report_first_date", "report_last_date"])
    aggregate = aggregate.merge(date_summary, on=ID_COLUMN, how="left")

    grouped = corpus.groupby(ID_COLUMN)["text"].apply(lambda values: " [DOC] ".join(values)).reset_index()
    from sklearn.feature_extraction.text import HashingVectorizer

    hashing_dimensions = max(16, min(4096, int(dimensions or 96)))
    vectorizer = HashingVectorizer(
        analyzer="char",
        ngram_range=(2, 4),
        n_features=hashing_dimensions,
        alternate_sign=False,
        norm="l2",
        lowercase=True,
    )
    matrix = vectorizer.transform(grouped["text"].tolist())
    embedding = matrix.toarray().astype(np.float32, copy=False)
    embedding_table = pd.DataFrame(
        embedding,
        columns=[f"report_char_hash_{index:04d}" for index in range(hashing_dimensions)],
    )
    embedding_table.insert(0, ID_COLUMN, grouped[ID_COLUMN].values)
    aggregate = aggregate.merge(embedding_table, on=ID_COLUMN, how="left")
    vectorizer_path = output_dir / "text_hashing_summary.json"
    write_json(
        vectorizer_path,
        {
            "schema": "huangsir.radiomics.stateless_text_hashing.v1",
            "analyzer": "character",
            "ngramRange": [2, 4],
            "dimensions": hashing_dimensions,
            "fittedVocabulary": False,
            "cohortFittedReduction": False,
            "note": "无状态字符哈希不读取全队列词表，避免在验证前拟合 TF-IDF/SVD 造成信息泄漏。",
        },
    )
    entity_path = output_dir / "report_entities.jsonl"
    with entity_path.open("w", encoding="utf-8") as handle:
        for row in entity_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    corpus_path = output_dir / "report_corpus.jsonl"
    with corpus_path.open("w", encoding="utf-8") as handle:
        for _, row in corpus.iterrows():
            payload = {ID_COLUMN: str(row[ID_COLUMN]), "text": str(row["text"]), "date": str(row.get("date", "")), "sourcePath": str(row.get("sourcePath", ""))}
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
    feature_path = output_dir / "report_rule_features.csv"
    aggregate.to_csv(feature_path, index=False, encoding="utf-8-sig")
    return aggregate, {
        "mode": "rules_negation_timeline_hashing",
        "documents": int(len(corpus)),
        "patients": int(aggregate[ID_COLUMN].nunique()),
        "entities": int(len(entity_rows)),
        "hashingDimensions": hashing_dimensions,
        "statelessVectorizer": True,
        "vectorizerPath": str(vectorizer_path),
        "corpusPath": str(corpus_path),
        "entityPath": str(entity_path),
        "featurePath": str(feature_path),
    }


def extract_rules_and_tfidf(
    corpus: pd.DataFrame,
    output_dir: Path,
    dimensions: int = 96,
    progress_callback: Optional[ProgressCallback] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Compatibility alias for projects saved before the leakage-safe baseline."""

    return extract_rules_and_hashing(
        corpus,
        output_dir,
        dimensions=dimensions,
        progress_callback=progress_callback,
    )


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
