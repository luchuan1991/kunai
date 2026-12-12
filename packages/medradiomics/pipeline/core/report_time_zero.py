from __future__ import annotations

import math
import numbers
import re
import stat
from pathlib import Path
from typing import Dict, Mapping, Tuple

import pandas as pd

from .queue_match import ID_COLUMN, PipelineInputError, normalize_patient_id
from .safe_paths import UnsafePathError, inspect_path_no_reparse
from .tabular_io import TabularImportError, read_tabular_file


SUPPORTED_REPORT_TABLE_SUFFIXES = {".csv", ".xls", ".xlsx"}


def parse_report_time_values(values: pd.Series) -> pd.Series:
    """Parse clinical/report dates without treating numeric dates as nanoseconds.

    CSV/XLS imports commonly expose dates as ISO text, numeric ``YYYYMMDD``
    values, or Excel serial-day values.  Passing the latter two directly to
    ``pandas.to_datetime`` interprets them as Unix nanoseconds and can silently
    reverse the time-zero ordering.  Parse those representations explicitly and
    leave every unsupported or out-of-range value as ``NaT`` so callers fail
    closed.
    """

    def _parse_one(value: object) -> object:
        if value is None or isinstance(value, (bool,)):  # bool is not an Excel serial date.
            return pd.NaT
        try:
            if bool(pd.isna(value)):
                return pd.NaT
        except (TypeError, ValueError):
            return pd.NaT

        numeric_value = None
        if isinstance(value, numbers.Real):
            numeric_value = float(value)
        else:
            text = str(value).strip()
            if not text:
                return pd.NaT
            if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text):
                try:
                    numeric_value = float(text)
                except ValueError:
                    return pd.NaT
            else:
                return pd.to_datetime(text, errors="coerce", utc=True)

        if numeric_value is None or not math.isfinite(numeric_value):
            return pd.NaT
        integer_value = int(round(numeric_value))
        is_integer = abs(numeric_value - integer_value) < 1e-9
        if is_integer and len(str(abs(integer_value))) == 8:
            # An invalid 8-digit calendar value must not fall through and be
            # reinterpreted as an Excel serial day.
            return pd.to_datetime(
                str(integer_value),
                format="%Y%m%d",
                errors="coerce",
                utc=True,
            )
        if numeric_value < 1:
            return pd.NaT
        return pd.to_datetime(
            numeric_value,
            unit="D",
            origin="1899-12-30",
            errors="coerce",
            utc=True,
        )

    source = values if isinstance(values, pd.Series) else pd.Series(values)
    parsed = pd.Series((_parse_one(value) for value in source), index=source.index)
    return pd.to_datetime(parsed, errors="coerce", utc=True).dt.tz_convert(None)


def _column_by_name(columns: object, requested: object) -> str:
    requested_text = str(requested or "").strip()
    if not requested_text:
        return ""
    lookup = {str(column).strip().casefold(): str(column).strip() for column in columns}
    return str(lookup.get(requested_text.casefold(), "") or "")


def _text_columns(table: pd.DataFrame, excluded: object) -> list[str]:
    excluded_names = {str(value).strip() for value in (excluded or [])}
    columns = []
    for column in table.columns:
        name = str(column).strip()
        if name in excluded_names or not pd.api.types.is_object_dtype(table[column]):
            continue
        values = table[column].dropna().astype(str)
        if not values.empty and float(values.map(len).mean()) >= 12:
            columns.append(name)
    return columns


def normalize_report_time_zero_config(config: object) -> Dict[str, object]:
    mapping = config if isinstance(config, Mapping) else {}
    return {
        "indexTimeColumn": str(mapping.get("indexTimeColumn", "") or "").strip(),
        "reportTimeColumn": str(mapping.get("reportTimeColumn", "") or "").strip(),
        "exploratory": bool(mapping.get("exploratory", False)),
    }


def assess_report_time_zero_contract(
    clinical: pd.DataFrame,
    report_path: object,
    config: object,
) -> Dict[str, object]:
    """Assess whether report predictors are provably available at time zero.

    Formal report-NLP execution requires a tabular raw-text source with an
    explicit per-patient clinical index timestamp and an explicit per-document
    report timestamp. File mtimes, filename inference, and precomputed features
    cannot prove temporal availability and therefore require an explicit
    exploratory opt-in.
    """

    resolved = normalize_report_time_zero_config(config)
    result: Dict[str, object] = {
        "schema": "huangsir.radiomics.report_time_zero_contract.v1",
        "status": "error",
        "mode": "formal",
        "formalValidationEligible": False,
        "timeZeroEvidenceEligible": False,
        "temporalOrderingVerified": False,
        "indexTimeColumn": resolved["indexTimeColumn"],
        "reportTimeColumn": resolved["reportTimeColumn"],
        "reportSourceType": "unknown",
        "relevantDocuments": 0,
        "postIndexDocuments": 0,
        "message": "",
    }
    if bool(resolved["exploratory"]):
        result.update(
            {
                "status": "exploratory_unverified",
                "mode": "exploratory",
                "message": (
                    "已显式选择探索性报告路线；报告相对 time zero 的可用性未获验证，"
                    "输出不得表述为正式验证、临床可用或可发表的无泄漏结果。"
                ),
            }
        )
        return result

    index_requested = str(resolved["indexTimeColumn"] or "")
    report_requested = str(resolved["reportTimeColumn"] or "")
    if not index_requested or not report_requested:
        result["message"] = (
            "正式报告 NLP 必须显式配置 Clinic 索引时间列和报告时间列；"
            "否则无法证明预测变量在 time zero 已可用。"
        )
        return result

    index_column = _column_by_name(clinical.columns, index_requested)
    if not index_column:
        result["message"] = "Clinic 表不存在显式配置的索引时间列：%s。" % index_requested
        return result

    source = Path(str(report_path or ""))
    try:
        source_status = inspect_path_no_reparse(source, allow_missing=True)
    except UnsafePathError as exc:
        result["message"] = "报告来源路径不安全：%s" % exc
        return result
    if (
        source_status is None
        or not stat.S_ISREG(source_status.st_mode)
        or source.suffix.lower() not in SUPPORTED_REPORT_TABLE_SUFFIXES
    ):
        result["reportSourceType"] = "file_corpus_or_missing"
        result["message"] = (
            "正式报告 NLP 只接受带显式报告时间列的 CSV/XLS/XLSX 原始文本表；"
            "目录中文件名或文件修改时间不能作为可验证的 time-zero 证据。"
        )
        return result

    try:
        report_table, _ = read_tabular_file(source)
    except TabularImportError as exc:
        result["message"] = "报告表无法读取：%s" % exc
        return result
    report_table.columns = [str(column).strip() for column in report_table.columns]
    id_column = _column_by_name(report_table.columns, ID_COLUMN)
    report_column = _column_by_name(report_table.columns, report_requested)
    if not id_column:
        result["message"] = "报告文本表缺少 ID 列。"
        return result
    text_columns = _text_columns(report_table, {id_column, report_column})
    if not text_columns:
        result.update(
            {
                "reportSourceType": "precomputed_features",
                "message": (
                    "报告输入没有可识别的原始文本列，属于预计算特征；"
                    "仅凭患者级特征无法追溯每份报告是否在 time zero 前可见，正式路线已阻止。"
                ),
            }
        )
        return result
    if not report_column:
        result["message"] = "报告文本表不存在显式配置的报告时间列：%s。" % report_requested
        return result

    clinical_ids = clinical[ID_COLUMN].map(normalize_patient_id)
    clinical_index = pd.DataFrame(
        {
            ID_COLUMN: clinical_ids,
            "__indexTime": parse_report_time_values(clinical[index_column]),
        }
    )
    report_work = pd.DataFrame(
        {
            ID_COLUMN: report_table[id_column].map(normalize_patient_id),
            "__reportTime": parse_report_time_values(report_table[report_column]),
        }
    )
    report_work = report_work[report_work[ID_COLUMN].isin(set(clinical_ids))].copy()
    result["reportSourceType"] = "raw_text_table"
    result["relevantDocuments"] = int(len(report_work))
    if report_work.empty:
        result["message"] = "报告文本表没有任何 ID 与 Clinic 队列匹配。"
        return result
    if bool(report_work["__reportTime"].isna().any()):
        result["message"] = "匹配队列中存在无法解析的报告时间；正式路线不允许用文件顺序或缺失时间代替。"
        return result
    relevant_ids = set(report_work[ID_COLUMN])
    relevant_index = clinical_index[clinical_index[ID_COLUMN].isin(relevant_ids)].copy()
    if bool(relevant_index["__indexTime"].isna().any()):
        result["message"] = "存在已匹配患者但 Clinic 索引时间为空或无法解析。"
        return result
    timed = report_work.merge(relevant_index, on=ID_COLUMN, how="left", validate="many_to_one")
    if bool(timed["__indexTime"].isna().any()):
        result["message"] = "存在报告无法关联到唯一的患者索引时间。"
        return result
    post_index = timed["__reportTime"] > timed["__indexTime"]
    result.update(
        {
            "status": "verified",
            # Verifying temporal availability qualifies this one evidence
            # source; it cannot by itself certify the whole experiment's
            # sample size, reference standard, validation design or reporting.
            "formalValidationEligible": None,
            "timeZeroEvidenceEligible": True,
            "temporalOrderingVerified": True,
            "indexTimeColumn": index_column,
            "reportTimeColumn": report_column,
            "rawTextColumns": text_columns,
            "postIndexDocuments": int(post_index.sum()),
            "message": (
                "报告时零合同已验证；%d 份匹配报告中 %d 份晚于索引时间，"
                "执行时将排除这些文档。"
                % (int(len(timed)), int(post_index.sum()))
            ),
        }
    )
    return result


def apply_verified_report_window(
    clinical: pd.DataFrame,
    corpus: pd.DataFrame,
    assessment: Mapping[str, object],
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    status = str(assessment.get("status", "") or "")
    if status != "verified":
        return corpus.copy(), dict(assessment)
    index_column = str(assessment.get("indexTimeColumn", "") or "")
    if index_column not in clinical.columns:
        raise PipelineInputError("已验证的报告时零合同与当前 Clinic 索引时间列不一致。")
    work = corpus.copy()
    report_dates = work["date"] if "date" in work.columns else pd.Series([None] * len(work), index=work.index)
    work["__reportTime"] = parse_report_time_values(report_dates)
    index_table = clinical[[ID_COLUMN, index_column]].copy()
    index_table[ID_COLUMN] = index_table[ID_COLUMN].map(normalize_patient_id)
    index_table["__indexTime"] = parse_report_time_values(index_table[index_column])
    work = work.merge(
        index_table[[ID_COLUMN, "__indexTime"]],
        on=ID_COLUMN,
        how="left",
        validate="many_to_one",
    )
    if bool(work[["__reportTime", "__indexTime"]].isna().any().any()):
        raise PipelineInputError("报告时零合同在执行阶段出现缺失或不可解析时间，已拒绝继续。")
    retained = work[work["__reportTime"] <= work["__indexTime"]].copy()
    removed = int(len(work) - len(retained))
    retained = retained.drop(columns=["__reportTime", "__indexTime"], errors="ignore")
    updated = dict(assessment)
    updated["retainedDocuments"] = int(len(retained))
    updated["postIndexDocumentsExcluded"] = removed
    if retained.empty:
        raise PipelineInputError("所有匹配报告均晚于患者索引时间；正式路线没有可用的 time-zero 前文本。")
    return retained.reset_index(drop=True), updated


__all__ = [
    "apply_verified_report_window",
    "assess_report_time_zero_contract",
    "normalize_report_time_zero_config",
    "parse_report_time_values",
]
