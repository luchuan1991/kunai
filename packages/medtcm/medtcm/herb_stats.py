"""中药属性统计：频次 / 四气 / 五味 / 归经 / 功效（多值展开计数）。

对应需求 TCM-3 / TCM-4 / TCM-5。所有统计前先跑中药名标准化（炮制保留字段、统计按正名
聚合）。四气/五味/归经为一味多值，需按分隔符展开后计数（多值正确展开是本模块关键）。

数据形态约定：输入 ``df`` 为「方剂-中药」长表（见 docs/tcm-P1-ARCH.md §8.3），
``herb_col`` 指向中药名列；``herb_df`` 为 HERB 属性表（``medtcm.data_loader.load_herb()``）。
"""

from __future__ import annotations

from collections import Counter
from typing import Optional

import pandas as pd

from .data_loader import (
    CLASSIFICATION_COL,
    FIVE_FLAVOR_COL,
    FOUR_QI_COL,
    FUNCTION_COL,
    MERIDIANS_COL,
    NAME_COL,
    load_herb,
)
from .normalize import HerbNormalizer


def _split_cell(val: object) -> list[str]:
    """把多值单元格（顿号/逗号分隔）拆成列表。"""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return []
    return [x for x in str(val).replace("、", ",").replace(";", ",").split(",") if x.strip()]


def expand_multi_value(series: pd.Series) -> Counter:
    """把多值序列展开为 Counter（四气/五味/归经通用）。"""
    counter: Counter = Counter()
    for val in series.dropna():
        for item in _split_cell(val):
            counter[item] += 1
    return counter


def _normalize_herb_col(df: pd.DataFrame, herb_col: str, normalizer: Optional[HerbNormalizer],
                        herb_df: Optional[pd.DataFrame] = None):
    """把中药名列标准化，返回 (正名 Series, 炮制 Series, normalizer)。

    ``normalizer`` 缺省时以 ``herb_df`` 为底构造 ``HerbNormalizer``，使统计路径真正
    对接 HERB 异名（如「首乌 -> 何首乌」「熟地 -> 熟地黄」）。
    """
    if normalizer is None:
        normalizer = HerbNormalizer(herb_df=herb_df)
    names = df[herb_col].dropna().astype(str).str.strip()
    canon = names.map(normalizer.to_canonical)
    paozhi = names.map(lambda n: normalizer.normalize(n).paozhi)
    return canon, paozhi, normalizer


def herb_frequency(df: pd.DataFrame, herb_col: str,
                   normalizer: Optional[HerbNormalizer] = None,
                   herb_df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """中药频次统计，返回 ``[herb, count]`` 降序表。"""
    if normalizer is None and herb_df is None:
        herb_df = load_herb()  # 让频次统计也对接 HERB 异名
    canon, _, _ = _normalize_herb_col(df, herb_col, normalizer, herb_df)
    counts = canon.value_counts().reset_index()
    counts.columns = ["herb", "count"]
    return counts.sort_values("count", ascending=False).reset_index(drop=True)


def property_distribution(df: pd.DataFrame, herb_col: str, herb_df: pd.DataFrame,
                          normalizer: Optional[HerbNormalizer] = None) -> dict:
    """四气/五味/归经分布，返回 ``{four_qi, five_flavor, meridian}``。

    每个 key 对应一个 ``pd.DataFrame``（``[item, count]`` 降序）；一味多归经/多味
    按出现次数正确展开（即每味药对其每个归经各计 1 次）。
    """
    canon, _, normalizer = _normalize_herb_col(df, herb_col, normalizer, herb_df)

    name_to_qi = {}
    name_to_flavor = {}
    name_to_meridian = {}
    if herb_df is not None and not herb_df.empty:
        herb_df = herb_df.copy()
        herb_df[NAME_COL] = herb_df[NAME_COL].astype(str).str.strip()
        # 以正名为索引（同名取首条）
        for _, row in herb_df.iterrows():
            name = row[NAME_COL]
            name_to_qi[name] = _split_cell(row.get(FOUR_QI_COL, ""))
            name_to_flavor[name] = _split_cell(row.get(FIVE_FLAVOR_COL, ""))
            name_to_meridian[name] = _split_cell(row.get(MERIDIANS_COL, ""))

    qi_counter: Counter = Counter()
    flavor_counter: Counter = Counter()
    meridian_counter: Counter = Counter()
    for herb in canon:
        if herb not in name_to_qi:
            continue
        for q in name_to_qi[herb]:
            qi_counter[q] += 1
        for f in name_to_flavor[herb]:
            flavor_counter[f] += 1
        for m in name_to_meridian[herb]:
            meridian_counter[m] += 1

    def _to_frame(counter: Counter) -> pd.DataFrame:
        out = pd.DataFrame(counter.items(), columns=["item", "count"])
        return out.sort_values("count", ascending=False).reset_index(drop=True)

    return {
        "four_qi": _to_frame(qi_counter),
        "five_flavor": _to_frame(flavor_counter),
        "meridian": _to_frame(meridian_counter),
    }


def effect_distribution(df: pd.DataFrame, herb_col: str, herb_df: pd.DataFrame,
                        normalizer: Optional[HerbNormalizer] = None) -> pd.DataFrame:
    """功效分类统计，返回 ``[effect_class, count]`` 降序表。"""
    canon, _, normalizer = _normalize_herb_col(df, herb_col, normalizer, herb_df)

    name_to_cls: dict[str, str] = {}
    if herb_df is not None and not herb_df.empty:
        h = herb_df.copy()
        h[NAME_COL] = h[NAME_COL].astype(str).str.strip()
        for _, row in h.iterrows():
            cls = str(row.get(CLASSIFICATION_COL, "")).strip()
            if cls and cls != "nan":
                name_to_cls[row[NAME_COL]] = cls

    counter: Counter = Counter()
    for herb in canon:
        cls = name_to_cls.get(herb)
        if cls:
            counter[cls] += 1
    out = pd.DataFrame(counter.items(), columns=["effect_class", "count"])
    return out.sort_values("count", ascending=False).reset_index(drop=True)


class HerbStats:
    """中药属性统计门面类（对应设计类图 HerbStats，委托给模块函数）。"""

    def __init__(self, herb_df: pd.DataFrame):
        self.herb_df = herb_df

    def frequency(self, df: pd.DataFrame, herb_col: str,
                  normalizer: Optional[HerbNormalizer] = None) -> pd.DataFrame:
        return herb_frequency(df, herb_col, normalizer, herb_df=self.herb_df)

    def property_distribution(self, df: pd.DataFrame, herb_col: str,
                              normalizer: Optional[HerbNormalizer] = None) -> dict:
        return property_distribution(df, herb_col, self.herb_df, normalizer)

    def effect_distribution(self, df: pd.DataFrame, herb_col: str,
                            normalizer: Optional[HerbNormalizer] = None) -> pd.DataFrame:
        return effect_distribution(df, herb_col, self.herb_df, normalizer)

    @staticmethod
    def expand_multi_value(series: pd.Series) -> Counter:
        return expand_multi_value(series)
