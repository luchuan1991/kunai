"""医案抽取管线：去标识化 → medkg NER 抽取 → 中药名标准化 → 对齐医案 schema。

对应需求 TCM-9。复用 ``medkg.TCMNER`` + ``medkg.RelationExtractor``，补 ``custom_lexicon``
（中药/月经/病性/病位/治则，见 custom_lexicon），中药名对接 HERB 正异名做标准化
（正名 + 炮制 + 剂量 + 单位分列）。

诚实标注：规则词典法对古籍/未见术语抽取有限，验收以「示例医案可抽取 + 人工可校正」为准，
不承诺高 F1；本模块不含 LLM。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import pandas as pd

from .custom_lexicon import build_custom_lexicon
from .data_loader import load_herb
from .deidentify import Deidentifier
from .normalize import PAOZHI_MARKS, HerbName, HerbNormalizer

# 医案 schema 字段（严格对齐 docs/tcm-数据源选型.md §3.2，不新增字段）
CASE_SCHEMA_FIELDS = [
    "医案ID", "医家", "书名", "出处", "科别", "就诊时间",
    "性别", "年龄",
    "主诉", "现病史", "既往史", "个人史", "过敏史", "家族史", "刻下症",
    "舌质", "舌苔", "脉象", "月经",
    "症状", "病性", "病位", "证型", "中医诊断", "西医诊断",
    "治则治法", "方剂", "中药正名", "炮制", "剂量", "单位", "用法", "医嘱",
    "疗效转归", "原始文本",
]

# 剂量 + 单位（就近匹配）
_DOSE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(克|g|G|钱|两|分|ml|毫升|枚|片|粒|kg|公斤)")

# 元信息字段名 -> 中文 schema 字段
_META_MAP = {
    "医案ID": "医案ID", "case_id": "医案ID", "id": "医案ID",
    "医家": "医家", "doctor": "医家", "医师": "医家",
    "书名": "书名", "book": "书名", "来源": "出处", "source": "出处", "出处": "出处",
    "科别": "科别", "department": "科别", "科室": "科别",
    "就诊时间": "就诊时间", "date": "就诊时间", "时间": "就诊时间",
    "性别": "性别", "sex": "性别", "gender": "性别",
    "年龄": "年龄", "age": "年龄",
}


class MedicalCaseProcessor:
    """医案抽取管线（复用 medkg NER/Relation + HERB 标准化 + 去标识化）。"""

    def __init__(self, ner=None, normalizer: Optional[HerbNormalizer] = None,
                 deidentifier: Optional[Deidentifier] = None):
        self.deidentifier = deidentifier or Deidentifier()
        self._ner = ner
        self._relation = None
        self._normalizer = normalizer
        self._herb_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ 内部
    def _ensure_herb_df(self) -> pd.DataFrame:
        """加载 HERB 属性表（供 NER 词典 + 标准化），失败返回空表。"""
        if self._herb_df is None:
            try:
                self._herb_df = load_herb()
            except Exception:  # noqa: BLE001 - HERB 不可用则退回内置词典
                self._herb_df = pd.DataFrame()
        return self._herb_df

    def _get_normalizer(self) -> HerbNormalizer:
        """返回以 HERB 属性表为底的正名标准化器（识别正名 + 拆分炮制/产地）。"""
        if self._normalizer is None:
            df = self._ensure_herb_df()
            self._normalizer = HerbNormalizer(herb_df=df if not df.empty else None)
        return self._normalizer

    def _get_ner(self):
        if self._ner is None:
            from medkg import TCMNER  # 延迟导入，避免包加载顺序依赖

            lexicon = build_custom_lexicon(self._herb_names())
            self._ner = TCMNER(custom_lexicon=lexicon)
        return self._ner

    def _get_relation(self):
        if self._relation is None:
            from medkg import RelationExtractor

            self._relation = RelationExtractor()
        return self._relation

    def _herb_names(self) -> set[str]:
        """加载 HERB 正名 + 异名（供 NER 词典 + 标准化）。加载失败返回空集合。"""
        df = self._ensure_herb_df()
        if df.empty:
            return set()
        names = set(df["name"].dropna().astype(str).str.strip())
        for _, row in df.iterrows():
            aliases = str(row.get("aliases", "")).replace("、", ",").replace(";", ",")
            for a in aliases.split(","):
                a = a.strip()
                if a:
                    names.add(a)
        return {n for n in names if n}

    def build_custom_lexicon(self, herb_names: list[str]) -> dict:
        """构造 TCMNER custom_lexicon（对接 HERB 正异名）。"""
        return build_custom_lexicon(herb_names)

    # ------------------------------------------------------------------ 剂量
    @staticmethod
    def _match_herb_doses(text: str, herbs: list[str]) -> list[tuple[str, str]]:
        """为每个中药就近匹配 (剂量, 单位)，缺失填 ("", "")。规则近似，诚实标注。"""
        doses: list[tuple[str, str]] = []
        search_from = 0
        for h in herbs:
            idx = text.find(h, search_from)
            if idx == -1:
                idx = text.find(h)
            if idx == -1:
                doses.append(("", ""))
                continue
            window = text[idx + len(h): idx + len(h) + 12]
            m = _DOSE_RE.search(window)
            doses.append((m.group(1), m.group(2)) if m else ("", ""))
            search_from = idx + len(h)
        return doses

    # ------------------------------------------------------------------ 主流程
    def process(self, text: str, meta: Optional[dict] = None) -> dict:
        """对单条医案文本做去标识化 + 抽取 + 标准化，返回对齐 schema 的 dict。"""
        meta = meta or {}
        deid_text = self.deidentifier.deidentify(text)
        normalizer = self._get_normalizer()

        ner = self._get_ner()
        entities = ner.extract(deid_text)
        by_type: dict[str, list[str]] = {}
        for name, etype in entities:
            by_type.setdefault(etype, []).append(name)

        # 中药名标准化（正名 + 炮制 + 剂量 + 单位）。
        # 说明：TCMNER 词典按「正名」匹配，会丢失「炙甘草」中的「炙」前缀；这里回到原文
        # 按出现位置定位每个药名，捕获其紧邻的炮制前缀，并按文本顺序重排后再标准化。
        herb_raws = by_type.get("中药", [])
        located: list[tuple[int, str]] = []
        for hr in herb_raws:
            idx = deid_text.find(hr)
            full = hr
            if idx > 0 and deid_text[idx - 1] in PAOZHI_MARKS:
                full = deid_text[idx - 1] + hr
            located.append((idx if idx != -1 else len(deid_text), full))
        located.sort(key=lambda x: x[0])
        full_raws = [full for _, full in located]

        herb_names: list[HerbName] = [normalizer.normalize(n) for n in full_raws]
        canon_list = [h.herb for h in herb_names if h.herb]
        paozhi_list = [h.paozhi for h in herb_names]
        dose_pairs = self._match_herb_doses(deid_text, full_raws)

        # 舌象拆分：苔* -> 舌苔，舌* -> 舌质
        tongue = by_type.get("舌象", [])
        tongue_body = [t for t in tongue if t.startswith("舌")]
        tongue_coat = [t for t in tongue if t.startswith("苔")]
        tongue_other = [t for t in tongue if not t.startswith("舌") and not t.startswith("苔")]

        result = {f: "" for f in CASE_SCHEMA_FIELDS}
        result.update({
            "舌质": "、".join(tongue_body + tongue_other),
            "舌苔": "、".join(tongue_coat),
            "脉象": "、".join(by_type.get("脉象", [])),
            "月经": "、".join(by_type.get("月经", [])),
            "症状": "、".join(by_type.get("症状", [])),
            "病性": "、".join(by_type.get("病性", [])),
            "病位": "、".join(by_type.get("病位", [])),
            "证型": "、".join(by_type.get("证型", [])),
            "治则治法": "、".join(by_type.get("治则", [])),
            "方剂": "、".join(by_type.get("方剂", [])),
            "中药正名": "、".join(canon_list),
            "炮制": "、".join(paozhi_list),
            "剂量": "、".join(d for d, _ in dose_pairs if d),
            "单位": "、".join(u for _, u in dose_pairs if u),
            "原始文本": deid_text,
        })

        # 元信息（医家/书名/科别/性别/年龄等）
        for k, v in meta.items():
            field = _META_MAP.get(k, k)
            if field in CASE_SCHEMA_FIELDS:
                result[field] = "" if v is None else str(v)

        return result

    def batch(self, inputs: list[dict]) -> pd.DataFrame:
        """批量处理：``inputs`` 为 ``[{"text": ..., "meta": {...}}, ...]``，返回对齐 schema 的表格。"""
        rows = [self.process(item.get("text", ""), item.get("meta") or {}) for item in inputs]
        df = pd.DataFrame(rows, columns=CASE_SCHEMA_FIELDS)
        return df

    def export_excel(self, df: pd.DataFrame, path: str | Path) -> Path:
        """导出对齐 schema 的 Excel，返回文件路径。"""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_excel(path, index=False, engine="openpyxl")
        return path
