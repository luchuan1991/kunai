"""Shared, auditable import helpers for student tabular data.

The product receives spreadsheets exported by many hospital systems and office
versions.  This module keeps source-specific parsing in one place and returns
import diagnostics alongside the cleaned frame so callers never have to guess
which sheet, header row, encoding, or coercion rule was used.
"""

from __future__ import annotations

import csv
import math
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd


SUPPORTED_TABLE_SUFFIXES = (".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".xls")

# Deliberately excludes semantically meaningful negative values such as 无, 否 and 0.
DEFAULT_MISSING_TOKENS = {
    "",
    "-",
    "--",
    "---",
    "/",
    "na",
    "n/a",
    "null",
    "none",
    "nan",
    "#n/a",
    "#null!",
    "#div/0!",
    "?",
    "未知",
    "不详",
    "缺失",
    "空白",
}

SUMMARY_ROW_TOKENS = {
    "合计",
    "总计",
    "小计",
    "汇总",
    "平均",
    "均值",
    "total",
    "subtotal",
    "sum",
    "mean",
    "average",
}

HEADER_HINTS = {
    "id",
    "pid",
    "patient",
    "case",
    "subject",
    "age",
    "sex",
    "gender",
    "group",
    "label",
    "target",
    "time",
    "event",
    "status",
    "outcome",
    "患者",
    "病例",
    "编号",
    "年龄",
    "性别",
    "分组",
    "结局",
    "时间",
    "状态",
}

_LEADING_ZERO_INTEGER = re.compile(r"^[+-]?0\d+$")
_LEADING_ZERO_SCIENTIFIC = re.compile(r"^[+-]?0\d+[eE][+-]?\d+$")
_LONG_INTEGER_TEXT = re.compile(r"^[+-]?\d{16,}$")
_ZERO_NUMBER_FORMAT = re.compile(r"^0{2,}$")
_NUMERIC_TEXT = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


class TabularImportError(ValueError):
    """Raised when a spreadsheet cannot be imported safely."""


def _normalise_token(value: object) -> str:
    # A stray partial row (e.g. a value typed into an otherwise blank row) leaves
    # pd.NA in some cells.  ``str(value or "")`` would evaluate ``bool(pd.NA)``
    # and raise, so guard missing values explicitly before formatting.
    if _is_blank(value):
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    return text.strip().casefold()


def _is_blank(value: object) -> bool:
    if value is None:
        return True
    try:
        if bool(pd.isna(value)):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(value, str) and not value.strip()


def _clean_column_name(value: object, position: int) -> str:
    if _is_blank(value):
        return "列{0}".format(position + 1)
    text = unicodedata.normalize("NFKC", str(value)).replace("\ufeff", "")
    text = text.replace("\n", " ").replace("\r", " ").strip()
    text = re.sub(r"\s+", " ", text)
    if not text or text.casefold().startswith("unnamed:"):
        return "列{0}".format(position + 1)
    return text


def _deduplicate_columns(columns: Sequence[str]) -> Tuple[List[str], List[Dict[str, object]]]:
    seen = {}  # type: Dict[str, int]
    output = []  # type: List[str]
    duplicates = []  # type: List[Dict[str, object]]
    for position, name in enumerate(columns):
        key = _normalise_token(name)
        count = seen.get(key, 0) + 1
        seen[key] = count
        if count == 1:
            output.append(name)
            continue
        renamed = "{0}.{1}".format(name, count)
        output.append(renamed)
        duplicates.append(
            {
                "position": position + 1,
                "original": name,
                "renamed": renamed,
                "normalised": key,
            }
        )
    return output, duplicates


def _candidate_encoding(path: Path) -> List[str]:
    try:
        with path.open("rb") as handle:
            prefix = handle.read(4)
    except OSError:
        prefix = b""
    ordered = []  # type: List[str]
    if prefix.startswith(b"\xef\xbb\xbf"):
        ordered.append("utf-8-sig")
    elif prefix.startswith((b"\xff\xfe", b"\xfe\xff")):
        ordered.append("utf-16")
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        if encoding not in ordered:
            ordered.append(encoding)
    return ordered


def _detect_delimiter(path: Path, encoding: str, suffix: str) -> str:
    if suffix == ".tsv":
        return "\t"
    try:
        with path.open("r", encoding=encoding, newline="") as handle:
            sample = handle.read(65536)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return str(dialect.delimiter)
    except (OSError, UnicodeError, csv.Error):
        return "," if suffix == ".csv" else "\t"


def _read_delimited_raw(path: Path, suffix: str) -> Tuple[pd.DataFrame, Dict[str, object]]:
    last_error = None  # type: Optional[Exception]
    for encoding in _candidate_encoding(path):
        delimiter = _detect_delimiter(path, encoding, suffix)
        try:
            frame = pd.read_csv(
                path,
                encoding=encoding,
                sep=delimiter,
                header=None,
                dtype=object,
                keep_default_na=False,
                na_filter=False,
                skip_blank_lines=False,
                engine="python",
            )
            return frame, {"encoding": encoding, "delimiter": delimiter}
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
    raise TabularImportError(
        "数据表编码或分隔符无法识别（已尝试 UTF-8 / UTF-16 / GB18030）：{0}；{1}".format(
            path.name, last_error
        )
    )


def _excel_engine(path: Path) -> str:
    return "xlrd" if path.suffix.lower() == ".xls" else "openpyxl"


def excel_sheet_names(path: object) -> List[str]:
    source = Path(str(path or "").strip().strip('"')).expanduser()
    if source.suffix.lower() not in (".xlsx", ".xlsm", ".xls") or not source.is_file():
        return []
    try:
        with pd.ExcelFile(source, engine=_excel_engine(source)) as book:
            return [str(name) for name in book.sheet_names]
    except Exception:  # noqa: BLE001
        return []


def _read_excel_raw(path: Path, sheet: object) -> Tuple[pd.DataFrame, Dict[str, object]]:
    names = excel_sheet_names(path)
    if not names:
        raise TabularImportError("Excel 工作簿无法打开或没有工作表：{0}".format(path.name))
    target = 0 if sheet is None or sheet == "" else sheet
    try:
        frame = pd.read_excel(
            path,
            sheet_name=target,
            header=None,
            dtype=object,
            keep_default_na=False,
            engine=_excel_engine(path),
        )
    except Exception as exc:  # noqa: BLE001
        raise TabularImportError(
            "Excel 读取失败：{0}；可用工作表：{1}；{2}".format(
                path.name, "、".join(names), exc
            )
        ) from exc

    selected = names[int(target)] if isinstance(target, int) else str(target)
    return frame, {
        "sheet": selected,
        "sheetNames": names,
        "multipleSheets": len(names) > 1,
    }


def _row_values(raw: pd.DataFrame, index: int) -> List[object]:
    return [value for value in raw.iloc[index].tolist() if not _is_blank(value)]


def _header_score(raw: pd.DataFrame, index: int, max_filled: int) -> float:
    values = _row_values(raw, index)
    filled = len(values)
    if filled < 2:
        return float("-inf")

    cleaned = [_clean_column_name(value, position) for position, value in enumerate(values)]
    text_count = sum(1 for value in values if isinstance(value, str))
    numeric_count = sum(
        1
        for value in values
        if isinstance(value, (int, float, np.number)) and not isinstance(value, bool)
    )
    unique_ratio = float(len(set(_normalise_token(value) for value in cleaned))) / float(filled)
    coverage = float(filled) / float(max(1, max_filled))
    hint_hits = 0
    for value in cleaned:
        normalised = _normalise_token(value)
        if any(hint in normalised for hint in HEADER_HINTS):
            hint_hits += 1

    below = raw.iloc[index + 1 : index + 6]
    below_rows = 0
    if not below.empty:
        below_rows = sum(
            1 for _, row in below.iterrows() if sum(not _is_blank(value) for value in row) >= 2
        )

    score = 5.0 * coverage
    score += 3.0 * (float(text_count) / float(filled))
    score += 2.0 * unique_ratio
    score += min(2.0, float(hint_hits))
    score += min(1.0, float(below_rows) * 0.25)
    score -= 2.5 * (float(numeric_count) / float(filled))
    score -= 0.08 * float(index)
    if coverage < 0.5:
        score -= 4.0
    return score


def detect_header_row(raw: pd.DataFrame, preview_rows: int = 30) -> Dict[str, object]:
    if raw is None or raw.empty:
        raise TabularImportError("数据表没有可识别的内容。")
    limit = min(int(preview_rows), int(len(raw)))
    filled_counts = [len(_row_values(raw, index)) for index in range(limit)]
    max_filled = max(filled_counts) if filled_counts else 0
    if max_filled < 2:
        raise TabularImportError("数据表至少需要 2 列。")

    scored = [
        {"rowIndex": index, "score": _header_score(raw, index, max_filled)}
        for index in range(limit)
    ]
    scored.sort(key=lambda entry: float(entry["score"]), reverse=True)
    best = scored[0]
    runner_up = float(scored[1]["score"]) if len(scored) > 1 else float("-inf")
    margin = float(best["score"]) - runner_up
    confidence = max(0.35, min(0.99, 0.55 + 0.08 * max(0.0, margin)))
    return {
        "rowIndex": int(best["rowIndex"]),
        "rowNumber": int(best["rowIndex"]) + 1,
        "confidence": round(confidence, 2),
        "candidates": [
            {"rowNumber": int(entry["rowIndex"]) + 1, "score": round(float(entry["score"]), 3)}
            for entry in scored[:5]
            if math.isfinite(float(entry["score"]))
        ],
    }


def _audit_excel_cells(
    path: Path,
    sheet_name: str,
    raw: pd.DataFrame,
    scan_limit: int = 500000,
) -> Dict[str, object]:
    if path.suffix.lower() not in (".xlsx", ".xlsm"):
        return {}
    try:
        from openpyxl import load_workbook
        from openpyxl.utils import get_column_letter

        # Normal mode releases the underlying ZipFile reliably on Windows.  The
        # workbook has already been loaded by pandas, so this audit is bounded by
        # the same practical file size as the analysis itself.
        values_book = load_workbook(str(path), read_only=False, data_only=True, keep_links=False)
        formulas_book = load_workbook(str(path), read_only=False, data_only=False, keep_links=False)
        values_sheet = values_book[sheet_name]
        formulas_sheet = formulas_book[sheet_name]
    except Exception as exc:  # noqa: BLE001
        return {"auditWarning": "Excel 公式与编号格式检查未完成：{0}".format(exc)}

    formula_count = 0
    uncached = []  # type: List[str]
    restored = []  # type: List[str]
    precision_risk = []  # type: List[str]
    scanned = 0
    row_limit = min(int(raw.shape[0]), int(values_sheet.max_row or 0))
    col_limit = min(int(raw.shape[1]), int(values_sheet.max_column or 0))

    try:
        for row_index in range(1, row_limit + 1):
            for column_index in range(1, col_limit + 1):
                scanned += 1
                if scanned > scan_limit:
                    break
                value_cell = values_sheet.cell(row=row_index, column=column_index)
                formula_cell = formulas_sheet.cell(row=row_index, column=column_index)
                coordinate = "{0}{1}".format(get_column_letter(column_index), row_index)

                if formula_cell.data_type == "f":
                    formula_count += 1
                    if value_cell.value in (None, "") and len(uncached) < 20:
                        uncached.append(coordinate)

                value = value_cell.value
                number_format = str(value_cell.number_format or "").strip()
                if (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and float(value).is_integer()
                    and _ZERO_NUMBER_FORMAT.match(number_format)
                ):
                    raw.iat[row_index - 1, column_index - 1] = str(int(value)).zfill(
                        len(number_format)
                    )
                    if len(restored) < 20:
                        restored.append(coordinate)
                elif (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and abs(float(value)) >= 1e15
                    and len(precision_risk) < 20
                ):
                    precision_risk.append(coordinate)
            if scanned > scan_limit:
                break
    finally:
        values_book.close()
        formulas_book.close()

    return {
        "formulaCount": formula_count,
        "uncachedFormulaCells": uncached,
        "restoredLeadingZeroCells": restored,
        "precisionRiskCells": precision_risk,
        "excelAuditTruncated": scanned > scan_limit,
    }


def _normalise_missing_values(
    table: pd.DataFrame,
    missing_tokens: Iterable[str],
) -> Tuple[pd.DataFrame, Dict[str, int]]:
    tokens = set(_normalise_token(value) for value in missing_tokens)
    counts = {}  # type: Dict[str, int]
    output = table.copy()
    for column in output.columns:
        if pd.api.types.is_datetime64_any_dtype(output[column]):
            continue

        def convert(value):
            if _is_blank(value):
                counts["<blank>"] = counts.get("<blank>", 0) + 1
                return pd.NA
            if isinstance(value, str):
                stripped = value.strip()
                normalised = _normalise_token(stripped)
                if normalised in tokens:
                    counts[normalised or "<blank>"] = counts.get(normalised or "<blank>", 0) + 1
                    return pd.NA
                return stripped
            return value

        output[column] = output[column].map(convert)
    return output, counts


def _drop_repeated_headers(table: pd.DataFrame) -> Tuple[pd.DataFrame, int]:
    expected = [_normalise_token(column) for column in table.columns]
    repeated = []
    for index, row in table.iterrows():
        values = [_normalise_token(value) if not _is_blank(value) else "" for value in row.tolist()]
        matches = sum(1 for left, right in zip(values, expected) if left and left == right)
        if matches >= max(2, int(math.ceil(len(expected) * 0.6))):
            repeated.append(index)
    if not repeated:
        return table, 0
    return table.drop(index=repeated), len(repeated)


def read_tabular_file(
    path: object,
    sheet: object = None,
    header_row: Optional[int] = None,
    missing_tokens: Optional[Iterable[str]] = None,
    drop_summary_rows: bool = True,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Read a delimited or Excel table and return ``(frame, diagnostics)``.

    ``header_row`` is zero-based.  Leave it as ``None`` to score the first 30
    rows.  Diagnostics expose the selected row as a one-based number for users.
    """

    source = Path(str(path or "").strip().strip('"')).expanduser()
    if not str(path or "").strip():
        raise TabularImportError("数据表路径为空。")
    if not source.exists():
        raise TabularImportError("数据表不存在：{0}".format(source))
    if not source.is_file():
        raise TabularImportError("数据表需要是文件，不是文件夹：{0}".format(source))
    if source.stat().st_size == 0:
        raise TabularImportError("数据表是空文件：{0}".format(source.name))

    suffix = source.suffix.lower()
    if suffix not in SUPPORTED_TABLE_SUFFIXES:
        raise TabularImportError(
            "只支持 {0} 格式的数据表。".format(" / ".join(SUPPORTED_TABLE_SUFFIXES))
        )

    metadata = {
        "source": str(source),
        "suffix": suffix,
        "fileSizeBytes": int(source.stat().st_size),
        "warnings": [],
    }  # type: Dict[str, object]

    if suffix in (".xlsx", ".xlsm", ".xls"):
        raw, source_meta = _read_excel_raw(source, sheet)
        metadata.update(source_meta)
        excel_audit = _audit_excel_cells(source, str(source_meta["sheet"]), raw)
        metadata.update(excel_audit)
    else:
        raw, source_meta = _read_delimited_raw(source, suffix)
        metadata.update(source_meta)

    if raw is None or raw.empty:
        raise TabularImportError("数据表没有数据行：{0}".format(source.name))

    detection = detect_header_row(raw)
    if header_row is None:
        resolved_header = int(detection["rowIndex"])
        header_source = "auto"
    else:
        resolved_header = int(header_row)
        header_source = "manual"
        if resolved_header < 0 or resolved_header >= len(raw):
            raise TabularImportError(
                "表头行超出范围：第 {0} 行；工作表共 {1} 行。".format(
                    resolved_header + 1, len(raw)
                )
            )

    raw_headers = [_clean_column_name(value, index) for index, value in enumerate(raw.iloc[resolved_header])]
    columns, duplicate_columns = _deduplicate_columns(raw_headers)
    table = raw.iloc[resolved_header + 1 :].copy()
    table.columns = columns

    table, missing_counts = _normalise_missing_values(
        table, missing_tokens if missing_tokens is not None else DEFAULT_MISSING_TOKENS
    )
    table = table.dropna(axis=0, how="all").dropna(axis=1, how="all")
    table, repeated_header_count = _drop_repeated_headers(table)

    summary_rows_removed = 0
    if drop_summary_rows and len(table.columns) > 0:
        first = table[table.columns[0]].map(_normalise_token)
        summary_mask = first.isin(SUMMARY_ROW_TOKENS)
        summary_rows_removed = int(summary_mask.sum())
        table = table.loc[~summary_mask].copy()

    table = table.reset_index(drop=True)
    if table.empty:
        raise TabularImportError("数据表清洗后没有剩余数据行：{0}".format(source.name))
    if len(table.columns) < 2:
        raise TabularImportError("数据表至少需要 2 列（ID 列 + 至少 1 个变量）。")

    warnings_out = list(metadata.get("warnings") or [])
    if int(metadata.get("fileSizeBytes") or 0) > 50 * 1024 * 1024:
        warnings_out.append("数据表超过 50 MB，首次识别和统计计算可能需要较长时间。")
    if len(table) > 200000:
        warnings_out.append("数据表超过 20 万行，建议先按研究队列拆分或使用分块流程。")
    if len(table.columns) > 1000:
        warnings_out.append(
            "数据表超过 1000 列，已按高维宽表处理；运行分析前必须缩小变量范围。"
        )
    if bool(metadata.get("multipleSheets")) and (sheet is None or sheet == ""):
        warnings_out.append(
            "工作簿包含多个工作表；当前使用「{0}」，请在运行前确认。".format(metadata.get("sheet"))
        )
    if duplicate_columns:
        warnings_out.append("发现重复列名，已确定性重命名；请确认同名变量不是重复导出。")
    if metadata.get("formulaCount"):
        warnings_out.append(
            "工作表含 {0} 个公式；系统读取的是 Excel 保存时的缓存值，不会执行宏或重新计算。".format(
                metadata.get("formulaCount")
            )
        )
    if metadata.get("uncachedFormulaCells"):
        warnings_out.append(
            "部分公式没有缓存结果：{0}；请先在 Excel 中重新计算并保存。".format(
                "、".join(str(value) for value in metadata.get("uncachedFormulaCells") or [])
            )
        )
    if metadata.get("precisionRiskCells"):
        warnings_out.append(
            "发现超过 15 位的数值型单元格，Excel 可能已丢失编号精度：{0}。".format(
                "、".join(str(value) for value in metadata.get("precisionRiskCells") or [])
            )
        )

    metadata.update(
        {
            "headerRow": resolved_header + 1,
            "headerSource": header_source,
            "headerConfidence": detection.get("confidence"),
            "headerCandidates": detection.get("candidates"),
            "originalColumnCount": int(raw.shape[1]),
            "rowCount": int(len(table)),
            "columnCount": int(len(table.columns)),
            "columns": [str(column) for column in table.columns],
            "duplicateColumns": duplicate_columns,
            "missingTokenCounts": missing_counts,
            "summaryRowsRemoved": summary_rows_removed,
            "repeatedHeaderRowsRemoved": repeated_header_count,
            "warnings": warnings_out,
        }
    )
    table.attrs["tableImport"] = metadata
    return table, metadata


def _is_datetime_value(value: object) -> bool:
    return isinstance(value, (pd.Timestamp, datetime, date, np.datetime64))


def _parse_numeric_value(value: object) -> Tuple[Optional[float], bool]:
    if _is_blank(value):
        return None, True
    if _is_datetime_value(value) or isinstance(value, bool):
        return None, False
    if isinstance(value, (int, float, np.number)):
        try:
            number = float(value)
            return (number, math.isfinite(number))
        except (TypeError, ValueError):
            return None, False
    if not isinstance(value, str):
        return None, False

    text = unicodedata.normalize("NFKC", value).strip()
    if not text:
        return None, True
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1].strip()
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    text = re.sub(r"^[¥￥$€£]", "", text).replace(" ", "")

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        if re.match(r"^[+-]?\d{1,3}(?:,\d{3})+$", text):
            text = text.replace(",", "")
        elif re.match(r"^[+-]?\d+,\d+$", text):
            text = text.replace(",", ".")

    if not _NUMERIC_TEXT.match(text):
        return None, False
    try:
        number = float(text)
    except ValueError:
        return None, False
    if negative:
        number = -number
    if percent:
        number /= 100.0
    return (number, math.isfinite(number))


def coerce_numeric_columns(
    table: pd.DataFrame,
    threshold: float = 0.85,
    exclude_columns: Optional[Iterable[str]] = None,
) -> pd.DataFrame:
    """Convert numeric-looking text with diagnostics and preserve IDs/dates."""

    output = table.copy()
    output.attrs = dict(table.attrs)
    excluded = set(str(value) for value in (exclude_columns or []))
    report = {}  # type: Dict[str, Dict[str, object]]
    warnings_out = list((output.attrs.get("tableImport") or {}).get("warnings") or [])

    for column in output.columns:
        name = str(column)
        series = output[column]
        if name in excluded or pd.api.types.is_datetime64_any_dtype(series):
            continue
        if pd.api.types.is_numeric_dtype(series):
            continue

        non_missing_values = [value for value in series.tolist() if not _is_blank(value)]
        non_missing = len(non_missing_values)
        if non_missing == 0 or any(_is_datetime_value(value) for value in non_missing_values[:50]):
            continue
        normalised_name = _normalise_token(name)
        identifier_name = normalised_name in {
            "id",
            "pid",
            "patientid",
            "caseid",
            "subjectid",
            "病历号",
            "病例号",
            "住院号",
            "编号",
        }
        identifier_value = any(
            isinstance(value, str)
            and (
                _LEADING_ZERO_INTEGER.match(value.strip())
                or _LEADING_ZERO_SCIENTIFIC.match(value.strip())
                or _LONG_INTEGER_TEXT.match(value.strip())
            )
            for value in non_missing_values[:200]
        ) or any(
            isinstance(value, (int, np.integer)) and abs(int(value)) >= 10 ** 15
            for value in non_missing_values[:200]
        )
        if identifier_name or identifier_value:
            report[name] = {
                "status": "preserved_text",
                "reason": "列名或取值符合编号特征",
                "nonMissing": non_missing,
            }
            continue

        converted = []  # type: List[Optional[float]]
        parsed = 0
        failed_examples = []  # type: List[str]
        for value in series.tolist():
            number, ok = _parse_numeric_value(value)
            if _is_blank(value):
                converted.append(None)
                continue
            if ok and number is not None:
                parsed += 1
                converted.append(number)
            else:
                converted.append(None)
                if len(failed_examples) < 5:
                    failed_examples.append(str(value))

        required = max(3, int(math.ceil(float(non_missing) * float(threshold))))
        if parsed < required:
            continue
        output[column] = pd.to_numeric(pd.Series(converted, index=series.index), errors="coerce")
        introduced = max(0, non_missing - parsed)
        report[name] = {
            "status": "converted",
            "nonMissing": non_missing,
            "parsed": parsed,
            "introducedMissing": introduced,
            "failedExamples": failed_examples,
        }
        if introduced:
            warnings_out.append(
                "变量「{0}」有 {1} 个非空值无法解析为数字，已记为缺失；示例：{2}。".format(
                    name, introduced, "、".join(failed_examples)
                )
            )

    import_meta = dict(output.attrs.get("tableImport") or {})
    import_meta["numericCoercion"] = report
    import_meta["warnings"] = list(dict.fromkeys(warnings_out))
    output.attrs["tableImport"] = import_meta
    return output


__all__ = [
    "DEFAULT_MISSING_TOKENS",
    "SUPPORTED_TABLE_SUFFIXES",
    "TabularImportError",
    "coerce_numeric_columns",
    "detect_header_row",
    "excel_sheet_names",
    "read_tabular_file",
]
