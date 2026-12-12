"""Redundant, style-aware clinical column detection for student tables.

The main pipeline used to resolve clinical columns by exact alias lookup
(:mod:`pipeline.core.queue_match`): a table had to literally contain ``OS_time``
/ ``OS_event`` and so on.  Real student cohorts never cooperate.  The project's
own main dataset (``数据.xlsx``, 189 columns) names its endpoints
``死亡状态``/``死亡时间``, ``进展状态``/``进展时间`` beside English ``OS`` /
``OS status`` / ``PFS`` / ``DMFS`` / ``LRRFS`` -- and carries no colour markup
at all.  The distributed survival template, by contrast, marks every *key*
column with a distinctive header style (dark fill + bold coloured font) so a
teacher can tell students exactly which columns matter.

This module reads that intent two ways and degrades gracefully between them:

* **Colour is authoritative when present.**  If a spreadsheet's header row uses a
  highlight style on *some* columns but not others, only the highlighted columns
  are treated as key (ID / centre / split / survival endpoints).  A column that
  merely *looks* like an endpoint by name -- ``ABC_event``/``ABC_time`` in the
  template -- is deliberately left unhighlighted and is therefore ignored as an
  endpoint.  This is what lets one template disambiguate a wide table.
* **Name and value shape are the fallback.**  A plain ``.csv`` or an
  unhighlighted ``.xlsx`` (like the real main dataset) carries no usable markup,
  so roles are recovered from column names and value shapes instead.

Everything returned carries a human-readable reason and a warning list so the
caller can show its work.  Entirely empty columns are treated as absent so a
cohort that only recorded OS -- leaving DMFS/PFS blank -- resolves to OS alone.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd


# --------------------------------------------------------------------------------------
# name normalisation
# --------------------------------------------------------------------------------------

def normalize_name(value: object) -> str:
    """'OS status' -> 'osstatus', 'PFS_time' -> 'pfstime', keeps CJK."""

    text = unicodedata.normalize("NFKC", str(value or "")).strip().lower()
    text = re.sub(r"[^0-9a-z一-鿿]+", "", text)
    return text


# --------------------------------------------------------------------------------------
# header-style extraction (Excel only)
# --------------------------------------------------------------------------------------

# Excel encodes "no colour" a few ways: absent, fully transparent, or white.
_NEUTRAL_FILL_RGB = {None, "", "00000000", "FFFFFFFF", "FFFFFF", "FF000000"}
# A bold *black* header is just a bold header; only a bold coloured font marks a key.
_NEUTRAL_FONT_RGB = {None, "", "FF000000", "00000000", "000000"}


def _color_rgb(color: object) -> Optional[str]:
    """Return an explicit ARGB string, or ``None`` when the colour is themed/unset.

    ``openpyxl`` exposes ``Color.rgb`` as a descriptor that is *not* a plain
    string when the colour is theme- or index-based.  Only a real ``str`` is a
    dependable, comparable value, so anything else is reported as unset.
    """

    if color is None:
        return None
    rgb = getattr(color, "rgb", None)
    if isinstance(rgb, str) and rgb:
        return rgb.upper()
    return None


def _header_cell_is_marked(fill: object, font: object) -> Tuple[bool, Dict[str, object]]:
    """Decide whether one header cell carries a deliberate highlight."""

    fill_rgb = None
    pattern = getattr(fill, "patternType", None) if fill is not None else None
    if pattern == "solid":
        fill_rgb = _color_rgb(getattr(fill, "fgColor", None))
    has_fill = bool(fill_rgb) and fill_rgb not in _NEUTRAL_FILL_RGB

    font_rgb = _color_rgb(getattr(font, "color", None)) if font is not None else None
    is_bold = bool(getattr(font, "bold", False)) if font is not None else False
    has_colored_font = bool(font_rgb) and font_rgb not in _NEUTRAL_FONT_RGB
    bold_colored = is_bold and has_colored_font

    marked = has_fill or bold_colored
    evidence = {
        "fillRgb": fill_rgb,
        "fontRgb": font_rgb,
        "bold": is_bold,
        "hasFill": has_fill,
        "boldColoredFont": bold_colored,
    }
    return marked, evidence


def extract_header_marks(
    path: object,
    sheet: object = None,
    header_row_number: int = 1,
    columns: Optional[Sequence[object]] = None,
) -> Dict[str, object]:
    """Read per-column header styling and classify key vs plain columns.

    ``header_row_number`` is one-based (as surfaced by
    :func:`pipeline.core.tabular_io.read_tabular_file`).  Only ``.xlsx``/``.xlsm``
    carry styling; every other input returns ``supported=False``.  Marking is
    only ``usable`` when it *discriminates* -- some headers highlighted and some
    not -- because a uniformly styled header row tells us nothing about which
    columns are keys.
    """

    result = {
        "supported": False,
        "usable": False,
        "markedHeaders": [],
        "columns": [],
        "reason": "",
    }  # type: Dict[str, object]

    source = Path(str(path or "").strip().strip('"')).expanduser()
    if source.suffix.lower() not in (".xlsx", ".xlsm"):
        result["reason"] = "非 xlsx/xlsm，无表头样式可读"
        return result
    try:
        from io import BytesIO

        from openpyxl import load_workbook

        # read_only streams the sheet lazily and still exposes the shared style
        # table, so reading one header row's fill/font is orders of magnitude
        # cheaper than a full parse.  Loading from an in-memory copy avoids the
        # Windows file lock a read_only workbook otherwise keeps on the source.
        payload = BytesIO(source.read_bytes())
        book = load_workbook(payload, read_only=True, data_only=True, keep_links=False)
    except Exception as exc:  # noqa: BLE001 - styling is best-effort enrichment
        result["reason"] = "表头样式读取失败：{0}".format(exc)
        return result

    try:
        sheet_names = list(book.sheetnames)
        if not sheet_names:
            result["reason"] = "工作簿没有工作表"
            return result
        if sheet is None or sheet == "":
            worksheet = book[sheet_names[0]]
        elif isinstance(sheet, int):
            worksheet = book[sheet_names[sheet]]
        elif str(sheet) in sheet_names:
            worksheet = book[str(sheet)]
        else:
            worksheet = book[sheet_names[0]]

        header_row = max(1, int(header_row_number or 1))
        expected = [str(name) for name in columns] if columns is not None else None

        # read_only worksheets do not support random cell(row, column) access, so
        # the header row is streamed once via iter_rows.
        header_cells = []
        for row in worksheet.iter_rows(min_row=header_row, max_row=header_row):
            header_cells = list(row)
            break

        column_records = []  # type: List[Dict[str, object]]
        marked_headers = []  # type: List[str]
        marked_count = 0
        plain_count = 0
        for cell in header_cells:
            header_value = cell.value
            if header_value is None or str(header_value).strip() == "":
                continue
            marked, evidence = _header_cell_is_marked(cell.fill, cell.font)
            header_text = str(header_value).strip()
            record = {
                "index": int(getattr(cell, "column", 0) or 0),
                "header": header_text,
                "marked": marked,
            }
            record.update(evidence)
            column_records.append(record)
            if marked:
                marked_count += 1
                marked_headers.append(header_text)
            else:
                plain_count += 1

        result["supported"] = True
        result["columns"] = column_records
        result["markedHeaders"] = marked_headers
        # Marking discriminates only when it partitions the header row.
        usable = marked_count > 0 and plain_count > 0
        result["usable"] = usable
        if usable:
            result["reason"] = "表头有 {0} 个关键色标记列、{1} 个普通列".format(
                marked_count, plain_count
            )
        elif marked_count == 0:
            result["reason"] = "表头无关键色标记，回退到按列名/取值识别"
        else:
            result["reason"] = "表头所有列样式一致，无区分力，回退到按列名/取值识别"

        # A caller may pass the cleaned column list so downstream role logic can
        # match by name even when Excel column order differs from the frame.
        if expected is not None:
            marked_set = {record["header"] for record in column_records if record["marked"]}
            result["markedInFrame"] = [name for name in expected if name in marked_set]
        return result
    finally:
        book.close()


# --------------------------------------------------------------------------------------
# value-shape helpers
# --------------------------------------------------------------------------------------

def _non_empty(series: pd.Series) -> pd.Series:
    values = series.dropna()
    if values.empty:
        return values
    text = values.map(lambda value: str(value).strip())
    return values[text != ""]


def is_effectively_empty(series: pd.Series) -> bool:
    """A column with no usable value is treated as absent (redundant safety net)."""

    return _non_empty(series).empty


POSITIVE_EVENT_VALUES = {
    "1", "yes", "y", "true", "dead", "death", "died", "event",
    "progress", "progression", "relapse", "recurrence", "metastasis",
    "是", "有", "死亡", "复发", "进展", "转移",
}
NEGATIVE_EVENT_VALUES = {
    "0", "no", "n", "false", "alive", "censored",
    "否", "无", "存活", "生存",
}


def is_event_like(series: pd.Series) -> bool:
    """A two-level column that reads as an event/censoring indicator."""

    values = _non_empty(series)
    if values.empty:
        return False
    unique = values.unique()
    if len(unique) != 2:
        return False
    text = set(str(value).strip().lower() for value in unique)
    if text <= {"0", "1", "0.0", "1.0"}:
        return True
    if text <= {"1", "2", "1.0", "2.0"}:
        return True
    return text <= (POSITIVE_EVENT_VALUES | NEGATIVE_EVENT_VALUES)


def is_time_like(series: pd.Series) -> bool:
    """A non-negative continuous measurement, i.e. a follow-up duration."""

    numeric = pd.to_numeric(_non_empty(series), errors="coerce").dropna()
    if numeric.empty:
        return False
    if float(numeric.min()) < 0:
        return False
    return int(numeric.nunique()) >= 4


# --------------------------------------------------------------------------------------
# structural columns: ID / centre / split
# --------------------------------------------------------------------------------------

ID_NAME_KEYS = {
    "id", "patientid", "caseid", "subjectid", "pid",
    "病历号", "病例号", "住院号", "门诊号", "编号", "序号",
}
CENTER_NAME_KEYS = {
    "center", "centre", "site", "institution", "hospital", "source", "cohortsource",
    "中心", "医院", "机构", "单位", "院区", "分中心",
}
SPLIT_NAME_KEYS = {
    "group", "split", "set", "dataset", "cohort", "partition", "fold", "subset",
    "分组", "数据集", "队列", "划分", "集", "分层",
}
SPLIT_VALUE_LABELS = {
    "train", "training", "trainset", "test", "testing", "testset",
    "val", "valid", "validation", "tune", "tuning", "dev", "holdout",
    "internal", "external", "discovery", "primary",
    "训练", "训练集", "测试", "测试集", "验证", "验证集",
    "内部", "外部", "建模", "验证队列",
}


def _looks_like_split(series: pd.Series) -> bool:
    values = _non_empty(series)
    if values.empty:
        return False
    unique = set(normalize_name(value) for value in values.unique())
    if not unique or len(unique) > 6:
        return False
    return unique <= SPLIT_VALUE_LABELS


def _pick_structural(
    table: pd.DataFrame,
    candidates: Sequence[str],
    name_keys: set,
    *,
    require_split_values: bool = False,
) -> str:
    """Pick one structural column from candidates by name (and split-value shape)."""

    for column in candidates:
        if normalize_name(column) in name_keys:
            if require_split_values and not _looks_like_split(table[column]):
                continue
            return str(column)
    return ""


# --------------------------------------------------------------------------------------
# survival endpoints
# --------------------------------------------------------------------------------------

TIME_TOKENS = (
    "survivaltime", "followup", "duration", "months", "month", "years", "year",
    "weeks", "week", "days", "day", "times", "time", "fu",
    "时间", "天数", "月数", "生存期", "随访",
)
EVENT_TOKENS = (
    "censored", "censor", "indicator", "status", "state", "event",
    "ornot", "flag", "结局", "状态", "是否", "事件",
)
ENDPOINT_KEYWORDS = {
    "os": ("OS", "总生存期"),
    "overallsurvival": ("OS", "总生存期"),
    "dead": ("OS", "总生存期"),
    "death": ("OS", "总生存期"),
    "died": ("OS", "总生存期"),
    "mortality": ("OS", "总生存期"),
    "survival": ("OS", "总生存期"),
    "死亡": ("OS", "总生存期"),
    "生存": ("OS", "总生存期"),
    "pfs": ("PFS", "无进展生存期"),
    "progression": ("PFS", "无进展生存期"),
    "progress": ("PFS", "无进展生存期"),
    "进展": ("PFS", "无进展生存期"),
    "dfs": ("DFS", "无病生存期"),
    "diseasefree": ("DFS", "无病生存期"),
    "rfs": ("RFS", "无复发生存期"),
    "recurrence": ("RFS", "无复发生存期"),
    "relapse": ("RFS", "无复发生存期"),
    "recur": ("RFS", "无复发生存期"),
    "复发": ("RFS", "无复发生存期"),
    "dmfs": ("DMFS", "无远处转移生存期"),
    "mfs": ("MFS", "无转移生存期"),
    "metastasis": ("MFS", "无转移生存期"),
    "metastatic": ("MFS", "无转移生存期"),
    "转移": ("MFS", "无转移生存期"),
    "lrrfs": ("LRRFS", "无局部区域复发生存期"),
    "ttp": ("TTP", "疾病进展时间"),
    "efs": ("EFS", "无事件生存期"),
}
_ENDPOINT_PRIORITY = {
    "OS": 0, "PFS": 1, "DFS": 2, "RFS": 3, "DMFS": 4, "MFS": 5,
    "LRRFS": 6, "EFS": 7, "TTP": 8,
}


def _strip_tokens(stem: str, tokens: Sequence[str]) -> str:
    changed = True
    while changed and stem:
        changed = False
        for token in tokens:
            if len(stem) <= len(token):
                continue
            if stem.endswith(token):
                stem = stem[: -len(token)]
                changed = True
                break
            if stem.startswith(token):
                stem = stem[len(token):]
                changed = True
                break
    return stem.strip("_-")


def _endpoint_identity(stem: str) -> Tuple[str, str]:
    if stem in ENDPOINT_KEYWORDS:
        return ENDPOINT_KEYWORDS[stem]
    for keyword in sorted(ENDPOINT_KEYWORDS, key=len, reverse=True):
        if keyword and keyword in stem:
            return ENDPOINT_KEYWORDS[keyword]
    upper = stem.upper() if stem else "ENDPOINT"
    return (upper, upper)


def detect_survival_pairs(
    table: pd.DataFrame,
    candidate_columns: Sequence[str],
) -> List[Dict[str, object]]:
    """Pair a time-like and an event-like column by shared word stem.

    Restricting ``candidate_columns`` to colour-marked columns is what makes a
    wide table with many endpoint-like names resolve to only the ones a teacher
    highlighted.  Passing every column reproduces the name-only fallback.
    """

    time_columns = {}  # type: Dict[str, List[str]]
    event_columns = {}  # type: Dict[str, List[str]]

    for column in candidate_columns:
        if str(column) not in table.columns:
            continue
        series = table[column]
        if is_effectively_empty(series):
            continue
        normalized = normalize_name(column)
        if not normalized:
            continue
        name_says_time = any(token in normalized for token in TIME_TOKENS)
        name_says_event = any(token in normalized for token in EVENT_TOKENS)

        if is_event_like(series):
            stem = _strip_tokens(normalized, EVENT_TOKENS)
            if not name_says_time:
                stem = _strip_tokens(stem, TIME_TOKENS)
            stem = stem or normalized
            event_columns.setdefault(stem, []).append(str(column))
            continue
        if not is_time_like(series):
            continue
        if name_says_time:
            stem = _strip_tokens(normalized, TIME_TOKENS) or normalized
            time_columns.setdefault(stem, []).append(str(column))
            continue
        if normalized in ENDPOINT_KEYWORDS and not name_says_event:
            time_columns.setdefault(normalized, []).append(str(column))

    pairs = []  # type: List[Dict[str, object]]
    for stem in sorted(set(time_columns) & set(event_columns)):
        time_column = time_columns[stem][0]
        event_column = event_columns[stem][0]
        code, label_zh = _endpoint_identity(stem)
        paired = table[[time_column, event_column]].dropna()
        pairs.append(
            {
                "endpoint": code,
                "labelZh": label_zh,
                "stem": stem,
                "timeColumn": time_column,
                "eventColumn": event_column,
                "sampleSize": int(paired.shape[0]),
                "reason": "「{0}」与「{1}」共享词干「{2}」，一列连续非负、一列二值".format(
                    time_column, event_column, stem
                ),
            }
        )
    pairs.sort(key=lambda item: _ENDPOINT_PRIORITY.get(str(item["endpoint"]), 9))
    return pairs


# --------------------------------------------------------------------------------------
# top-level role resolution
# --------------------------------------------------------------------------------------

class ClinicalTemplateError(Exception):
    """Raised when a table violates the single mandatory clinical format rule."""


def resolve_clinical_roles(
    table: pd.DataFrame,
    marks: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Assign clinical roles under one rule: keys resolve, outcome required.

    One rule set, colour-first with a canonical-name fallback:

    * **ID and at least one outcome are mandatory.**  The outcome may be a
      survival (time, event) pair *or* a classification label.  ID is resolved by
      colour marking first, then by canonical name.  A colour-marked template
      that carries no marked outcome fails closed; naked tables defer the
      per-task outcome check to :func:`detect_clinical_schema`.
    * **centre and split are optional.**  They are recognised and reserved out of
      the feature set when present, and only warned about when absent, so the
      real ID-plus-endpoint main dataset keeps running.
    * **Colour is authoritative when it discriminates.**  A marked column that is
      neither ID/centre/split nor a survival pair is the outcome label; an
      unmarked look-alike (``ABC_event``/``ABC_time``) is a plain feature.

    Entirely empty columns are ignored so a cohort that only recorded one
    endpoint resolves to that endpoint alone.  The returned dict reports
    ``idColumn``/``centerColumn``/``groupColumn``/``survivalPairs``/
    ``classificationTargets``/``structuralColumns``/``featureColumns`` plus
    ``outcomePresent``, ``templateConformant`` and ``warnings``.
    """

    warnings = []  # type: List[str]
    all_columns = [str(column) for column in table.columns]
    present = [column for column in all_columns if not is_effectively_empty(table[column])]
    empty_columns = [column for column in all_columns if column not in present]
    if empty_columns:
        warnings.append(
            "以下列整列空白，已按“无数据”忽略：{0}".format("、".join(empty_columns))
        )

    marks = marks or {}
    marking_usable = bool(marks.get("usable"))
    marked_headers = set(str(name) for name in (marks.get("markedInFrame") or marks.get("markedHeaders") or []))
    marked_present = [column for column in present if column in marked_headers]

    # ID is required on every path.  A marked ID wins; otherwise fall back to the
    # canonical name keys, then any column literally named ID.
    id_pool = marked_present if marking_usable else present
    id_column = _pick_structural(table, id_pool, ID_NAME_KEYS)
    if not id_column and marking_usable:
        id_column = _pick_structural(table, present, ID_NAME_KEYS)
    if not id_column:
        id_column = next((column for column in present if normalize_name(column) == "id"), "")

    center_pool = marked_present if marking_usable else present
    center_column = _pick_structural(table, center_pool, CENTER_NAME_KEYS)
    if not center_column and marking_usable:
        center_column = _pick_structural(table, present, CENTER_NAME_KEYS)

    # A split column is a group/dataset-named column whose values read as split
    # labels.  Requiring split-shaped values keeps a genuine ``group`` outcome
    # (e.g. tumour grade) out of the structural bucket.
    split_pool = marked_present if marking_usable else present
    group_column = _pick_structural(
        table, split_pool, SPLIT_NAME_KEYS, require_split_values=True
    )
    if not group_column and marking_usable:
        group_column = _pick_structural(
            table, present, SPLIT_NAME_KEYS, require_split_values=True
        )

    structural = [column for column in (id_column, center_column, group_column) if column]

    endpoint_pool = [
        column for column in (marked_present if marking_usable else present)
        if column not in structural
    ]
    survival_pairs = detect_survival_pairs(table, endpoint_pool)
    endpoint_columns = []  # type: List[str]
    for pair in survival_pairs:
        endpoint_columns.append(str(pair["timeColumn"]))
        endpoint_columns.append(str(pair["eventColumn"]))

    # Colour authority for classification: a marked key that is neither
    # structural nor part of a survival pair is the outcome label -- whatever the
    # member renamed it to.  Naked tables leave label discovery to the name-based
    # alias logic in detect_clinical_schema, so nothing is guessed here.
    consumed = set(structural) | set(endpoint_columns)
    classification_targets = (
        [column for column in marked_present if column not in consumed]
        if marking_usable
        else []
    )

    reserved = set(structural) | set(endpoint_columns) | set(classification_targets)
    feature_columns = [column for column in present if column not in reserved]

    outcome_present = bool(survival_pairs) or bool(classification_targets)
    template_conformant = bool(marking_usable and id_column and outcome_present)

    # One mandatory rule: an ID and at least one outcome.  centre/split are
    # optional (warn only), which keeps the ID-plus-endpoint main dataset running.
    if not id_column:
        raise ClinicalTemplateError(
            "Clinic 表未识别到 ID 列；ID 是强制列，请按模板标注或使用标准列名 ID。"
        )
    if marking_usable and not outcome_present:
        raise ClinicalTemplateError(
            "模板文件未标注任何结局列（生存 time/event 对或分类 Label）；"
            "结局是强制列，请按模板标注结局后再运行。"
        )
    if not center_column:
        warnings.append("未识别到 center 列；多中心/外部验证不可用（center 为可选列）。")
    if not group_column:
        warnings.append("未识别到 train/test 划分列（group）；将按默认方式划分数据集（group 为可选列）。")
    if marking_usable and classification_targets and not survival_pairs:
        warnings.append(
            "已按颜色标记识别到分类结局列：{0}。".format("、".join(classification_targets))
        )
    elif not marking_usable and not survival_pairs:
        warnings.append(
            "未按列名识别到成对的生存 time/event 列；若为分类任务将按结局列检测，"
            "若为生存任务请确认时间与状态列命名。"
        )

    return {
        "idColumn": id_column,
        "centerColumn": center_column,
        "groupColumn": group_column,
        "structuralColumns": structural,
        "survivalPairs": survival_pairs,
        "endpointColumns": endpoint_columns,
        "classificationTargets": classification_targets,
        "featureColumns": feature_columns,
        "emptyColumns": empty_columns,
        "markingUsable": marking_usable,
        "markedHeaders": sorted(marked_present),
        "outcomePresent": outcome_present,
        "templateConformant": template_conformant,
        "warnings": warnings,
    }


__all__ = [
    "ClinicalTemplateError",
    "CENTER_NAME_KEYS",
    "SPLIT_NAME_KEYS",
    "SPLIT_VALUE_LABELS",
    "detect_survival_pairs",
    "extract_header_marks",
    "is_effectively_empty",
    "is_event_like",
    "is_time_like",
    "normalize_name",
    "resolve_clinical_roles",
]
