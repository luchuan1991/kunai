"""Canonical feature-family registry shared by extraction, UI and figures.

Feature family (GLCM, deep learning, clinical, and so on) is deliberately kept
separate from statistical variable type (continuous, ordinal, nominal).
"""

from __future__ import annotations

from typing import Dict, Iterable, List


FEATURE_FAMILIES = (
    {"key": "firstorder", "labelZh": "一阶", "labelEn": "First order", "aliases": ("firstorder",)},
    {"key": "shape", "labelZh": "形状", "labelEn": "Shape", "aliases": ("shape", "shape2d")},
    {"key": "glcm", "labelZh": "GLCM", "labelEn": "GLCM", "aliases": ("glcm",)},
    {"key": "glrlm", "labelZh": "GLRLM", "labelEn": "GLRLM", "aliases": ("glrlm",)},
    {"key": "glszm", "labelZh": "GLSZM", "labelEn": "GLSZM", "aliases": ("glszm",)},
    {"key": "gldm", "labelZh": "GLDM", "labelEn": "GLDM", "aliases": ("gldm",)},
    {"key": "ngtdm", "labelZh": "NGTDM", "labelEn": "NGTDM", "aliases": ("ngtdm",)},
    {
        "key": "deep",
        "labelZh": "深度学习",
        "labelEn": "Deep learning",
        "aliases": ("deep", "embedding", "dl_feature", "dl__"),
    },
    {"key": "clinic", "labelZh": "临床", "labelEn": "Clinical", "aliases": ("clinic", "clinical")},
    {"key": "habitat", "labelZh": "生境", "labelEn": "Habitat", "aliases": ("habitat",)},
    {"key": "pathology", "labelZh": "病理", "labelEn": "Pathology", "aliases": ("pathology", "wsi", "he__")},
    {"key": "report", "labelZh": "报告 NLP", "labelEn": "Report NLP", "aliases": ("report", "nlp")},
    {"key": "other", "labelZh": "其他", "labelEn": "Other", "aliases": ()},
)

RADIOMICS_FEATURE_CLASSES = (
    "firstorder",
    "shape",
    "shape2D",
    "glcm",
    "glrlm",
    "glszm",
    "gldm",
    "ngtdm",
)


def public_feature_families() -> List[Dict[str, object]]:
    return [dict(entry, aliases=list(entry["aliases"])) for entry in FEATURE_FAMILIES]


def feature_family_key(name: object) -> str:
    text = str(name or "").strip().casefold()
    if text == "id":
        return "id"
    if text.startswith("dl_"):
        return "deep"
    for entry in FEATURE_FAMILIES:
        if entry["key"] == "other":
            continue
        if any(str(alias).casefold() in text for alias in entry["aliases"]):
            return str(entry["key"])
    return "other"


def feature_family_label(key_or_name: object, language: str = "en") -> str:
    key = str(key_or_name or "")
    known = {str(entry["key"]): entry for entry in FEATURE_FAMILIES}
    if key not in known:
        key = feature_family_key(key_or_name)
    entry = known.get(key, known["other"])
    return str(entry["labelZh"] if language == "zh" else entry["labelEn"])


def feature_family_counts(columns: Iterable[object]) -> Dict[str, int]:
    counts = {}  # type: Dict[str, int]
    for column in columns:
        key = feature_family_key(column)
        if key == "id":
            continue
        counts[key] = counts.get(key, 0) + 1
    return counts


__all__ = [
    "FEATURE_FAMILIES",
    "RADIOMICS_FEATURE_CLASSES",
    "feature_family_counts",
    "feature_family_key",
    "feature_family_label",
    "public_feature_families",
]
