"""中医医案抽取扩展词典（对接 medkg.TCMNER 的 ``custom_lexicon``）。

补齐 medkg 内置词典缺失的实体类型：中药（对接 HERB 正异名）、月经、病性、病位、治则、
方剂扩展。剂量用正则单独解析（见 medical_case._parse_dose）。

词典法确定性、可复现；对古籍/未见术语抽取有限（诚实标注，见 medical_case 模块）。
"""

from __future__ import annotations

from typing import Iterable

# 妇科「月经」专项术语（内科/非妇科医案可空）
MENSTRUAL_TERMS = [
    "月经先期", "月经后期", "月经先后不定期", "月经过多", "月经过少", "经期延长",
    "闭经", "痛经", "崩漏", "经行腹痛", "经行头痛", "经色淡", "经色暗", "经色鲜红",
    "经有血块", "经量多", "经量少", "带下", "带下清稀", "带下黄稠", "白带",
]

# 病性（中医辨证的邪正/寒热虚实属性）
NATURE_TERMS = [
    "气虚", "血虚", "阴虚", "阳虚", "气滞", "血瘀", "痰湿", "湿热", "寒湿", "实热",
    "虚寒", "实寒", "火热", "痰热", "痰饮", "瘀血", "食积", "肝郁", "郁火",
]

# 病位（脏腑/经络）
LOCATION_TERMS = [
    "肝", "心", "脾", "肺", "肾", "胃", "胆", "小肠", "大肠", "膀胱", "三焦",
    "心包", "胞宫", "冲任", "经络", "卫分", "气分", "营分", "血分", "上焦", "中焦", "下焦",
]

# 治则治法
PRINCIPLE_TERMS = [
    "疏肝解郁", "健脾益气", "补气养血", "活血化瘀", "清热利湿", "温补肾阳",
    "滋阴降火", "化痰止咳", "平肝潜阳", "养血调经", "补肾固冲", "益气养阴",
    "清热解毒", "理气止痛", "温经散寒", "化痰散结", "健脾化湿", "补益肝肾",
]

# 方剂扩展（在 medkg 内置方剂基础上补充）
FORMULA_TERMS = [
    "四君子汤", "四物汤", "八珍汤", "六味地黄丸", "金匮肾气丸", "逍遥散", "小柴胡汤",
    "补中益气汤", "归脾汤", "温经汤", "桂枝汤", "麻黄汤", "银翘散", "桑菊饮",
    "龙胆泻肝汤", "二陈汤", "半夏泻心汤", "藿香正气散", "血府逐瘀汤", "桃红四物汤",
]


def build_custom_lexicon(herb_names: Iterable[str] | None = None) -> dict[str, list[str]]:
    """构造 TCMNER ``custom_lexicon``（type -> [词表]）。

    ``herb_names`` 为 HERB 正名 + 异名集合（可空）。仅纳入长度 ≥2 的药名，避免
    单字药名（如「参」）导致子串误匹配；长词由 TCMNER 内部按长度降序优先匹配。
    """
    herbs = []
    if herb_names:
        seen: set[str] = set()
        for name in herb_names:
            name = str(name).strip()
            if len(name) >= 2 and name not in seen:
                seen.add(name)
                herbs.append(name)
        herbs.sort(key=len, reverse=True)

    return {
        "中药": herbs,
        "月经": list(MENSTRUAL_TERMS),
        "病性": list(NATURE_TERMS),
        "病位": list(LOCATION_TERMS),
        "治则": list(PRINCIPLE_TERMS),
        "方剂": list(FORMULA_TERMS),
    }
