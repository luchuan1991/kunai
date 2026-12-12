"""中药名标准化（正异名统一 + 炮制拆分 + 去产地）与共享枚举常量。

对应需求 TCM-2。所有四气/五味/归经枚举在**本模块单点定义**，其余模块一律
``from medtcm.normalize import FOUR_QI, FIVE_FLAVORS, TWELVE_MERIDIANS`` 引用，
禁止在别处重复硬编码。

标准化三步（顺序固定，见 docs/tcm-P1-ARCH.md §8.2）：
    ① 正异名统一（对接 HERB 异名表 + 内置表，如 ``元参 -> 玄参``）
    ② 炮制拆分（``炒/炙/生/酒/醋/盐/煅/制/姜/蜜/焦/炭`` 等前缀剥离到 ``paozhi``）
    ③ 去产地（``川/广/云/浙/怀/杭/建/潞/苏/亳/岷/北/南`` 等前缀剥离）

炮制与正名分字段存，统计按正名聚合。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

import pandas as pd

# ---------------------------------------------------------------------------
# 共享枚举常量（单点定义）
# ---------------------------------------------------------------------------
FOUR_QI = ("寒", "热", "温", "凉", "平")
FIVE_FLAVORS = ("酸", "苦", "甘", "辛", "咸")
TWELVE_MERIDIANS = (
    "肝", "心", "脾", "肺", "肾", "心包", "三焦",
    "胆", "小肠", "胃", "大肠", "膀胱",
)

# 五味「淡/涩」归口映射（可配置）：淡 -> 甘、涩 -> 酸。归口后仍落在标准五味枚举内。
FLAVOR_ALIAS = {"淡": "甘", "涩": "酸"}

# 四气扩展写法归口到标准四气（大寒/微寒 -> 寒，微温 -> 温，微凉 -> 凉，平性 -> 平）。
QI_ALIAS = {
    "大寒": "寒", "微寒": "寒", "小寒": "寒",
    "大热": "热", "微热": "热",
    "微温": "温", "小温": "温",
    "微凉": "凉",
    "平性": "平",
}

# 炮制前缀词表（前缀剥离到 paozhi 字段）。**二字词排前面，最长匹配优先**，
# 单字炮制（炒/炙/生/…）排后面，保证「蜜炙甘草」先剥「蜜炙」而非「蜜」。
PAOZHI_MARKS = (
    # 二字炮制（最长匹配优先）
    "蜜炙", "酒炙", "醋炙", "盐炙", "姜炙",
    "麸炒", "土炒", "米炒", "酒蒸", "酒炒",
    "姜制", "醋制", "酒制", "盐制", "蜜制",
    # 单字炮制
    "炒", "炙", "生", "酒", "醋", "盐", "煅", "制", "姜", "蜜",
    "焦", "炭", "熟", "蒸", "煨", "漂", "烫", "麸", "土", "砂",
    "米", "霜", "油", "胆", "朱", "竹", "甘",
)

# 产地前缀（剥离到正名，仅当剥离后剩余可识别为正名时生效，见 normalize()）。
PLACE_PREFIX = (
    "川", "广", "云", "浙", "怀", "杭", "建", "潞", "苏", "亳",
    "岷", "北", "南", "东", "西", "滇", "辽", "吉", "台", "贵",
    "湘", "鄂", "赣", "鲁", "豫", "冀", "晋", "秦", "蜀",
)

# 内置异名表（与 HERB 异名表合并使用）。键=异名，值=正名。
BUILTIN_ALIAS = {
    "元参": "玄参",
    "元胡": "延胡索",
    "枣仁": "酸枣仁",
    "山萸肉": "山茱萸",
    "丹皮": "牡丹皮",
    "双花": "金银花",
    "公英": "蒲公英",
    "田七": "三七",
    "田三七": "三七",
    "云苓": "茯苓",
    "茯神": "茯苓",
    "怀山": "山药",
    "淮山": "山药",
    "白芍药": "白芍",
    "赤芍药": "赤芍",
    "生芪": "黄芪",
    "绵芪": "黄芪",
    "北芪": "黄芪",
    "粉葛": "葛根",
    "广木香": "木香",
    "川军": "大黄",
    "锦纹": "大黄",
    "当门子": "麝香",
}


@dataclass
class HerbName:
    """标准化后的中药名。

    herb   : 正名（如 ``酸枣仁``）
    paozhi : 炮制（如 ``炒``；无则 ``""``）
    raw    : 原始输入名（如 ``炒枣仁``）
    """

    herb: str
    paozhi: str = ""
    raw: str = ""


class HerbNormalizer:
    """中药名标准化器（表驱动，三步固定顺序）。"""

    def __init__(self, alias: Optional[dict] = None, herb_df: Optional[pd.DataFrame] = None):
        # 异名 -> 正名；内置表 + 可选 HERB 异名表 + 外部 alias 覆盖
        self._alias: dict[str, str] = dict(BUILTIN_ALIAS)
        if herb_df is not None:
            self._alias.update(self.load_alias_from_herb(herb_df))
        if alias:
            self._alias.update({str(k).strip(): str(v).strip() for k, v in alias.items()})

        # 已知正名集合（用于「仅当剥离后剩余可识别为正名时才拆分/去产地」的守卫）
        self._known: set[str] = set(self._alias.keys())
        if herb_df is not None:
            name_col = self._find_name_column(herb_df)
            if name_col is not None:
                for v in herb_df[name_col].dropna().astype(str):
                    self._known.add(v.strip())

    # ------------------------------------------------------------------ 构建
    @staticmethod
    def _find_name_column(herb_df: pd.DataFrame) -> Optional[str]:
        """从 HERB 表中定位「正名」列（列名容错映射）。"""
        candidates = (
            "name", "中文名", "中药名", "Chinese_name", "Chinese Name",
            "Herb_Chinese_name", "herb_name", "Herb_Name", "药名", "正名",
        )
        for c in candidates:
            if c in herb_df.columns:
                return c
        # 兜底：取第一个 object 类型列
        for c in herb_df.columns:
            if herb_df[c].dtype == object:
                return str(c)
        return None

    def load_alias_from_herb(self, herb_df: pd.DataFrame) -> dict[str, str]:
        """从 HERB 表构建「异名 -> 正名」映射。

        支持列名容错：``Aliases / Alias / 异名 / Chinese_alias`` 等，多个异名按
        ``,、；;|/`` 分隔。正名列缺失时返回空字典。
        """
        name_col = self._find_name_column(herb_df)
        if name_col is None:
            return {}
        alias_col = None
        for c in ("aliases", "Aliases", "Alias", "异名", "Chinese_alias", "Chinese_Alias", "别名"):
            if c in herb_df.columns:
                alias_col = c
                break
        if alias_col is None:
            return {}

        mapping: dict[str, str] = {}
        for _, row in herb_df.iterrows():
            canonical = str(row[name_col]).strip()
            if not canonical or canonical == "nan":
                continue
            raw = row[alias_col]
            if pd.isna(raw):
                continue
            for alias in self._split_sep(str(raw)):
                alias = alias.strip()
                if alias and alias != canonical and alias not in mapping:
                    mapping[alias] = canonical
        return mapping

    @staticmethod
    def _split_sep(text: str) -> list[str]:
        """按常见分隔符拆分多值字段。"""
        for sep in ("，", ",", "、", "；", ";", "|", "/", " "):
            text = text.replace(sep, "\x00")
        return [p for p in text.split("\x00") if p]

    # ------------------------------------------------------------------ 查询
    def _alias_resolve(self, name: str) -> str:
        """① 正异名统一：递归查异名表，带循环保护。"""
        cur = name
        seen: set[str] = set()
        while cur in self._alias and cur not in seen:
            seen.add(cur)
            cur = self._alias[cur]
        return cur

    def _is_known(self, name: str) -> bool:
        """判断某名是否为正名或异名（用于拆分/去产地的守卫）。"""
        return name in self._known or name in self._alias

    # ------------------------------------------------------------------ 主流程
    def normalize(self, name: str) -> HerbName:
        """对单个中药名执行三步标准化，返回 HerbName。"""
        raw = str(name).strip() if name is not None else ""
        if not raw:
            return HerbName("", "", raw)

        herb = raw
        paozhi = ""

        # ① 正异名统一（整名）
        herb = self._alias_resolve(herb)

        # ② 炮制拆分：按炮制词表（二字词优先，最长匹配）剥离前缀，直到剩余为正名。
        #    仅当整名本身不是已知正名时才剥离，避免把「生地黄」误拆成「(地黄, 生)」。
        while herb and not self._is_known(herb):
            matched = None
            for mark in PAOZHI_MARKS:  # 已按长度降序：二字炮制先于单字
                if herb.startswith(mark):
                    matched = mark
                    break
            if matched is None:
                break
            rest = herb[len(matched):]
            resolved = self._alias_resolve(rest)
            if self._is_known(resolved) or self._is_known(rest):
                paozhi = matched + paozhi
                herb = resolved
            else:
                break

        # ③ 去产地：剥离产地前缀，仅当整名非已知正名且剩余可识别为正名。
        if herb and herb[0] in PLACE_PREFIX and not self._is_known(herb):
            rest = herb[1:]
            resolved = self._alias_resolve(rest)
            if self._is_known(resolved):
                herb = resolved

        return HerbName(herb=herb, paozhi=paozhi, raw=raw)

    def normalize_many(self, names: Iterable[str]) -> list[HerbName]:
        """批量标准化，返回 HerbName 列表。"""
        return [self.normalize(n) for n in names]

    def to_canonical(self, name: str) -> str:
        """返回正名（忽略炮制），供聚合用。"""
        return self.normalize(name).herb
