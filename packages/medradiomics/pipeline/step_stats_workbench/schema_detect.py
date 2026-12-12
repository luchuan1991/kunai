"""Work out what a student's columns actually mean.

The existing pipeline (``pipeline/core/queue_match.py``) resolves clinical
columns by exact alias lookup: the table must literally contain ``ID``,
``OS_time``, ``OS_event``. Real student tables do not cooperate. The project's
own sample cohort names its endpoints ``dead``/``deadtime``,
``relapse``/``relapsetime``, ``progress``/``progresstime`` and
``moveornot``/``movetime``, and its identifier column holds values like
``10069981.nii.npy``. None of that matches an alias list.

So this module scores rather than matches:

* the ID column is chosen from name evidence *and* uniqueness evidence;
* survival endpoints are discovered by pairing a time-like column with an
  event-like column that share a **word stem**, which is what makes
  ``deadtime`` <-> ``dead`` and ``movetime`` <-> ``moveornot`` fall out for free.

Everything returned is a suggestion carrying a confidence and a human-readable
reason, so the UI can show its work and let the student override it.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .errors import StatsInputError


# --------------------------------------------------------------------------------------
# name normalisation
# --------------------------------------------------------------------------------------

def normalize_name(value: object) -> str:
    """'OS status' -> 'osstatus', 'PFS_time' -> 'pfstime'."""

    text = str(value or "").strip().lower()
    text = re.sub(r"[^0-9a-z一-鿿]+", "", text)
    return text


# --------------------------------------------------------------------------------------
# identifier detection
# --------------------------------------------------------------------------------------

ID_NAME_KEYWORDS = (
    ("patientid", 8.0),
    ("caseid", 8.0),
    ("subjectid", 8.0),
    ("pid", 6.0),
    ("id", 6.0),
    ("patient", 4.0),
    ("case", 3.0),
    ("subject", 3.0),
    ("number", 1.5),
    ("no", 1.5),
    ("name", 2.0),
    ("病历号", 8.0),
    ("病例号", 8.0),
    ("住院号", 8.0),
    ("门诊号", 8.0),
    ("编号", 7.0),
    ("序号", 5.0),
    ("姓名", 6.0),
    ("患者", 4.0),
)

# Values like "10069981.nii.npy" or "case001.nii.gz" are identifiers wearing a filename.
FILENAME_SUFFIX_PATTERN = re.compile(
    r"\.(nii\.gz|nii|npy|npz|nrrd|mha|mhd|dcm|png|jpg|jpeg|tif|tiff|csv|xlsx)$",
    re.IGNORECASE,
)


def strip_identifier_decoration(value: object) -> str:
    """Normalise an ID value: drop file extensions and Excel's float artefacts."""

    if pd.isna(value):
        return ""
    text = str(value).strip()
    if not text:
        return ""
    previous = None
    while previous != text:
        previous = text
        text = FILENAME_SUFFIX_PATTERN.sub("", text).strip()
    # Excel turns the integer 10069981 into the float 10069981.0 on round-trip.
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    return text


def _id_name_score(column: str) -> Tuple[float, str]:
    normalized = normalize_name(column)
    if not normalized:
        return 0.0, ""
    best = 0.0
    matched = ""
    for keyword, weight in ID_NAME_KEYWORDS:
        if normalized == keyword:
            score = weight * 1.5
        elif normalized.startswith(keyword) or normalized.endswith(keyword):
            score = weight
        elif keyword in normalized:
            score = weight * 0.6
        else:
            continue
        if score > best:
            best = score
            matched = keyword
    return best, matched


def detect_id_column(table: pd.DataFrame) -> Dict[str, object]:
    """Pick the identifier column, or report why no column qualifies."""

    total = len(table)
    if total == 0:
        raise StatsInputError("数据表没有数据行，无法识别 ID 列。")

    candidates = []  # type: List[Dict[str, object]]
    for position, column in enumerate(table.columns):
        series = table[column]
        non_missing = int(series.notna().sum())
        if non_missing == 0:
            continue

        cleaned = series.map(strip_identifier_decoration)
        cleaned = cleaned[cleaned != ""]
        if cleaned.empty:
            continue

        unique_ratio = float(cleaned.nunique()) / float(len(cleaned))
        completeness = float(non_missing) / float(total)
        name_score, matched_keyword = _id_name_score(column)

        # An identifier is, above all, unique and complete.
        score = name_score
        score += 10.0 * unique_ratio
        score += 3.0 * completeness
        # Left-most columns are identifiers far more often than right-most ones.
        score += max(0.0, 1.5 - 0.15 * position)

        # A case identifier is a label, not a measurement. Any numeric column
        # carrying fractional values is a measurement -- and radiomics tables are
        # full of traps here: PyRadiomics emits a GLCM feature literally named
        # 'Id' which is float, ~100% unique, and would otherwise ride the 'id'
        # keyword straight past the real ID column.
        if pd.api.types.is_numeric_dtype(series):
            numeric = pd.to_numeric(series, errors="coerce").dropna()
            has_fraction = bool((numeric % 1 != 0).any()) if not numeric.empty else False
            if has_fraction:
                score -= 25.0
            elif name_score == 0:
                score -= 2.0

        # A column that repeats values is not an identifier, whatever it is called.
        if unique_ratio < 0.95:
            score -= 12.0

        candidates.append(
            {
                "column": str(column),
                "score": round(score, 3),
                "uniqueRatio": round(unique_ratio, 4),
                "completeness": round(completeness, 4),
                "nameKeyword": matched_keyword,
                "position": position,
            }
        )

    if not candidates:
        raise StatsInputError("所有列都是空列，无法识别 ID 列。")

    candidates.sort(key=lambda item: float(item["score"]), reverse=True)
    best = candidates[0]

    qualified = float(best["uniqueRatio"]) >= 0.95 and float(best["score"]) > 0
    if not qualified:
        return {
            "column": "",
            "confidence": 0.0,
            "reason": "没有找到取值唯一的 ID 列；分析将按行号作为样本编号。",
            "candidates": candidates[:5],
        }

    runner_up = float(candidates[1]["score"]) if len(candidates) > 1 else 0.0
    margin = float(best["score"]) - runner_up
    confidence = min(1.0, max(0.35, 0.55 + 0.05 * margin))

    reasons = []
    if best["nameKeyword"]:
        reasons.append("列名含「{0}」".format(best["nameKeyword"]))
    reasons.append("取值唯一性 {0:.0%}".format(float(best["uniqueRatio"])))
    reasons.append("完整率 {0:.0%}".format(float(best["completeness"])))

    return {
        "column": str(best["column"]),
        "confidence": round(confidence, 2),
        "reason": "，".join(reasons),
        "candidates": candidates[:5],
    }


# --------------------------------------------------------------------------------------
# survival endpoint detection
# --------------------------------------------------------------------------------------

# Tokens that mark a column as *when something happened*.
TIME_TOKENS = (
    "survivaltime",
    "followup",
    "duration",
    "months",
    "month",
    "years",
    "year",
    "weeks",
    "week",
    "days",
    "day",
    "times",
    "time",
    "fu",
    "时间",
    "天数",
    "月数",
    "生存期",
    "随访",
)

# Tokens that mark a column as *whether it happened*.
EVENT_TOKENS = (
    "censored",
    "censor",
    "indicator",
    "status",
    "state",
    "event",
    "ornot",
    "yesno",
    "flag",
    "结局",
    "状态",
    "是否",
)

# Tokens that name the endpoint itself. These are what a stem collapses to.
ENDPOINT_KEYWORDS = {
    "os": ("OS", "总生存期", "Overall survival"),
    "overallsurvival": ("OS", "总生存期", "Overall survival"),
    "dead": ("OS", "总生存期", "Overall survival"),
    "death": ("OS", "总生存期", "Overall survival"),
    "died": ("OS", "总生存期", "Overall survival"),
    "mortality": ("OS", "总生存期", "Overall survival"),
    "survival": ("OS", "总生存期", "Overall survival"),
    "死亡": ("OS", "总生存期", "Overall survival"),
    "生存": ("OS", "总生存期", "Overall survival"),
    "pfs": ("PFS", "无进展生存期", "Progression-free survival"),
    "progression": ("PFS", "无进展生存期", "Progression-free survival"),
    "progress": ("PFS", "无进展生存期", "Progression-free survival"),
    "进展": ("PFS", "无进展生存期", "Progression-free survival"),
    "dfs": ("DFS", "无病生存期", "Disease-free survival"),
    "diseasefree": ("DFS", "无病生存期", "Disease-free survival"),
    "rfs": ("RFS", "无复发生存期", "Recurrence-free survival"),
    "recurrence": ("RFS", "无复发生存期", "Recurrence-free survival"),
    "relapse": ("RFS", "无复发生存期", "Recurrence-free survival"),
    "recur": ("RFS", "无复发生存期", "Recurrence-free survival"),
    "复发": ("RFS", "无复发生存期", "Recurrence-free survival"),
    "mfs": ("MFS", "无转移生存期", "Metastasis-free survival"),
    "metastasis": ("MFS", "无转移生存期", "Metastasis-free survival"),
    "metastatic": ("MFS", "无转移生存期", "Metastasis-free survival"),
    "move": ("MFS", "无转移生存期", "Metastasis-free survival"),
    "转移": ("MFS", "无转移生存期", "Metastasis-free survival"),
    "ttp": ("TTP", "疾病进展时间", "Time to progression"),
}

POSITIVE_EVENT_VALUES = {
    "1",
    "yes",
    "y",
    "true",
    "dead",
    "death",
    "died",
    "event",
    "progress",
    "progression",
    "relapse",
    "recurrence",
    "是",
    "有",
    "死亡",
    "复发",
    "进展",
    "转移",
}

NEGATIVE_EVENT_VALUES = {
    "0",
    "no",
    "n",
    "false",
    "alive",
    "censored",
    "否",
    "无",
    "存活",
}


def _strip_tokens(stem: str, tokens) -> str:
    """Remove leading/trailing marker tokens until the stem stops shrinking."""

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
                stem = stem[len(token) :]
                changed = True
                break
    return stem.strip("_-")


def _is_event_like(series: pd.Series) -> bool:
    values = series.dropna()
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


def _is_time_like(series: pd.Series) -> bool:
    if not pd.api.types.is_numeric_dtype(series):
        return False
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return False
    if float(values.min()) < 0:
        return False
    # A follow-up time is a measurement, not a two-level code.
    return int(values.nunique()) >= 4


def _endpoint_identity(stem: str) -> Tuple[str, str, str]:
    """Map a stem onto a named endpoint; unknown stems keep their own name."""

    if stem in ENDPOINT_KEYWORDS:
        return ENDPOINT_KEYWORDS[stem]
    for keyword in sorted(ENDPOINT_KEYWORDS, key=len, reverse=True):
        if keyword and keyword in stem:
            return ENDPOINT_KEYWORDS[keyword]
    upper = stem.upper() if stem else "ENDPOINT"
    return (upper, upper, upper)


def positive_event_level(series: pd.Series) -> object:
    """Which of the two levels means 'the event happened'."""

    values = series.dropna().unique()
    if len(values) != 2:
        return None
    for value in values:
        if str(value).strip().lower() in POSITIVE_EVENT_VALUES:
            return value
    # 0/1 and 1/2 codings both put the event on the larger number.
    try:
        return max(values, key=lambda value: float(value))
    except (TypeError, ValueError):
        return values[-1]


def encode_event_series(series: pd.Series) -> pd.Series:
    """Recode any two-level event column into 1 = event, 0 = censored."""

    positive = positive_event_level(series)
    if positive is None:
        return pd.to_numeric(series, errors="coerce")
    encoded = series.map(
        lambda value: float("nan") if pd.isna(value) else (1.0 if value == positive else 0.0)
    )
    return pd.to_numeric(encoded, errors="coerce")


def detect_survival_pairs(
    table: pd.DataFrame,
    exclude: Optional[List[str]] = None,
) -> List[Dict[str, object]]:
    """Discover every (time, event) endpoint pair present in the table.

    Pairing is by shared word stem, which is what recovers the four endpoints in
    the project's own sample cohort:

        dead      + deadtime      -> stem 'dead'      -> OS
        relapse   + relapsetime   -> stem 'relapse'   -> RFS
        progress  + progresstime  -> stem 'progress'  -> PFS
        moveornot + movetime      -> stem 'move'      -> MFS
    """

    excluded = set(str(name) for name in (exclude or []))

    time_columns = {}  # type: Dict[str, List[str]]
    event_columns = {}  # type: Dict[str, List[str]]

    for column in table.columns:
        if str(column) in excluded:
            continue
        series = table[column]
        normalized = normalize_name(column)
        if not normalized:
            continue

        name_says_time = any(token in normalized for token in TIME_TOKENS)
        name_says_event = any(token in normalized for token in EVENT_TOKENS)

        if _is_event_like(series):
            stem = _strip_tokens(normalized, EVENT_TOKENS)
            if not name_says_time:
                stem = _strip_tokens(stem, TIME_TOKENS)
            stem = stem or normalized
            event_columns.setdefault(stem, []).append(str(column))
            continue

        if not _is_time_like(series):
            continue

        if name_says_time:
            stem = _strip_tokens(normalized, TIME_TOKENS) or normalized
            time_columns.setdefault(stem, []).append(str(column))
            continue

        # A bare 'OS' column holding follow-up months carries no time token at all.
        if normalized in ENDPOINT_KEYWORDS and not name_says_event:
            time_columns.setdefault(normalized, []).append(str(column))

    pairs = []  # type: List[Dict[str, object]]
    for stem in sorted(set(time_columns) & set(event_columns)):
        time_column = time_columns[stem][0]
        event_column = event_columns[stem][0]
        code, label_zh, label_en = _endpoint_identity(stem)
        events = encode_event_series(table[event_column])
        event_count = int(events.fillna(0).sum())
        paired = table[[time_column, event_column]].dropna()
        pairs.append(
            {
                "endpoint": code,
                "labelZh": label_zh,
                "labelEn": label_en,
                "stem": stem,
                "timeColumn": time_column,
                "eventColumn": event_column,
                "eventCount": event_count,
                "sampleSize": int(paired.shape[0]),
                "positiveLevel": str(positive_event_level(table[event_column])),
                "reason": "「{0}」与「{1}」共享词干「{2}」，且一列连续非负、一列二值".format(
                    time_column, event_column, stem
                ),
            }
        )

    # Overall survival first, then by how many events are available to model.
    priority = {"OS": 0, "PFS": 1, "DFS": 2, "RFS": 3, "MFS": 4, "TTP": 5}
    pairs.sort(
        key=lambda item: (
            priority.get(str(item["endpoint"]), 9),
            -int(item["eventCount"]),
        )
    )
    return pairs


# --------------------------------------------------------------------------------------
# binary outcome detection
# --------------------------------------------------------------------------------------

OUTCOME_NAME_KEYWORDS = (
    "label",
    "target",
    "outcome",
    "group",
    "class",
    "response",
    "efficacy",
    "结局",
    "分组",
    "疗效",
    "标签",
)


def detect_binary_outcomes(
    table: pd.DataFrame,
    exclude: Optional[List[str]] = None,
) -> List[Dict[str, object]]:
    """Two-level columns that could serve as a classification endpoint."""

    excluded = set(str(name) for name in (exclude or []))
    results = []  # type: List[Dict[str, object]]
    for column in table.columns:
        if str(column) in excluded:
            continue
        series = table[column].dropna()
        if series.empty or int(series.nunique()) != 2:
            continue
        normalized = normalize_name(column)
        name_hit = any(keyword in normalized for keyword in OUTCOME_NAME_KEYWORDS)
        counts = series.value_counts()
        results.append(
            {
                "column": str(column),
                "levels": [str(value) for value in counts.index.tolist()],
                "counts": [int(value) for value in counts.tolist()],
                "minorityCount": int(counts.min()),
                "nameEvidence": bool(name_hit),
                "positiveLevel": str(positive_event_level(table[column])),
            }
        )
    results.sort(key=lambda item: (not item["nameEvidence"], -int(item["minorityCount"])))
    return results


# --------------------------------------------------------------------------------------
# top-level schema
# --------------------------------------------------------------------------------------

def detect_schema(table: pd.DataFrame) -> Dict[str, object]:
    """Full auto-detection pass over a student table."""

    identifier = detect_id_column(table)
    id_column = str(identifier.get("column", "") or "")

    reserved = [id_column] if id_column else []
    survival_pairs = detect_survival_pairs(table, exclude=reserved)

    endpoint_columns = []  # type: List[str]
    for pair in survival_pairs:
        endpoint_columns.append(str(pair["timeColumn"]))
        endpoint_columns.append(str(pair["eventColumn"]))

    binary_outcomes = detect_binary_outcomes(table, exclude=reserved + endpoint_columns)

    feature_columns = [
        str(column)
        for column in table.columns
        if str(column) != id_column and str(column) not in endpoint_columns
    ]

    warnings = []  # type: List[str]
    if not id_column:
        warnings.append("未识别到 ID 列，重复病例检查将被跳过。")
    if not survival_pairs:
        warnings.append("未识别到成对的生存时间与生存状态列，生存分析不可用。")

    return {
        "idColumn": id_column,
        "idDetection": identifier,
        "survivalPairs": survival_pairs,
        "binaryOutcomes": binary_outcomes,
        "featureColumns": feature_columns,
        "rowCount": int(len(table)),
        "columnCount": int(len(table.columns)),
        "warnings": warnings,
    }


__all__ = [
    "detect_binary_outcomes",
    "detect_id_column",
    "detect_schema",
    "detect_survival_pairs",
    "encode_event_series",
    "normalize_name",
    "positive_event_level",
    "strip_identifier_decoration",
]
