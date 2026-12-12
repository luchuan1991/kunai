"""医案去标识化（规则式，可测、不可逆）。

对应需求 TCM-10。用正则把姓名 / 身份证 / 电话 / 住址 / 病历号替换为占位符
（``[姓名]`` / ``[身份证]`` / ``[电话]`` / ``[住址]`` / ``[病历号]``），保留性别/年龄等
非身份属性（``keep_demographics=True``）。替换不可逆（原文不保留），满足「不可逆」验收。
"""

from __future__ import annotations

import re
from typing import Optional

import pandas as pd

# 占位符（不可逆替换）
_MASK_NAME = "[姓名]"
_MASK_ID = "[身份证]"
_MASK_PHONE = "[电话]"
_MASK_ADDR = "[住址]"
_MASK_MRN = "[病历号]"
_MASK_SEX = "[性别]"
_MASK_AGE = "[年龄]"

# 身份证：18 位（末位可为 X）+ 15 位。用数字边界（lookaround）替代 \b，避免中文紧邻时
# \b（Unicode 下中文也算 \w）无法识别边界导致漏匹配。
_RE_ID = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)|(?<!\d)\d{15}(?!\d)")
# 手机号（1[3-9]xxxxxxxxx）+ 座机（区号-号码），数字边界防止在身份证等长数字串中误匹配。
_RE_PHONE = re.compile(r"(?<!\d)(?:1[3-9]\d{9}|0\d{2,3}[-—]?\d{7,8})(?!\d)")
# 病历号 / 住院号 / 门诊号 / 病案号（含可选冒号）
_RE_MRN = re.compile(r"(病历号|住院号|门诊号|病案号|就诊号|挂号号)\s*[:：]?\s*[A-Za-z0-9\-]+")
# 住址：标签后的整段非标点内容 + 通用「省市区路号」模式
_RE_ADDR_LABEL = re.compile(
    r"(地址|住址|现住址|家庭住址|户籍地|居住地)\s*[:：]?\s*([^\s，,。；;]+)")
_RE_ADDR_GENERIC = re.compile(
    r"[\u4e00-\u9fa5]{2,20}(?:省|自治区|市|区|县|乡|镇|街道|路|巷|村|号|栋|单元|室)"
    r"[0-9\u4e00-\u9fa5\-]{1,20}(?:号|室)")
# 姓名：标签后的 2~4 个汉字（患者/姓名/病人/家属/联系人）
_RE_NAME_LABEL = re.compile(r"(姓名|患者|病人|患者姓名|家属|联系人)\s*[:：]?\s*([\u4e00-\u9fa5]{2,4})")
# 性别（keep_demographics=False 时脱敏）：标签式「性别:女」、角色式「患者男」、裸「男/女」
_RE_SEX = re.compile(
    r"(性别|sex|gender)\s*[:：]?\s*(男|女|Male|Female|M|F)"
    r"|(患者|病人|家属|联系人)\s*(男|女)"
    r"|(?<=[,，、\s])(男|女)(?=\s*[,，。;；]|$)",
    re.IGNORECASE,
)
# 年龄（keep_demographics=False 时脱敏）：「45岁/45 岁」或「年龄:45」
_RE_AGE = re.compile(
    r"(?<!\d)\d{1,3}(?=\s*(?:岁|周岁))"
    r"|(年龄|age)\s*[:：]?\s*(\d{1,3})",
    re.IGNORECASE,
)


def _mask_sex(m: "re.Match") -> str:
    if m.group(1):
        return f"{m.group(1)}:{_MASK_SEX}"
    if m.group(3):
        return f"{m.group(3)}{_MASK_SEX}"
    return _MASK_SEX


def _mask_age(m: "re.Match") -> str:
    if m.group(1):
        return f"{m.group(1)}:{_MASK_AGE}"
    return _MASK_AGE


class Deidentifier:
    """医案去标识化器。"""

    def __init__(self, keep_demographics: bool = True):
        self.keep_demographics = keep_demographics

    def deidentify(self, text: str) -> str:
        """对文本做不可逆去标识化，返回脱敏文本。"""
        if not text:
            return text
        out = text
        # 顺序：身份证/电话/病历号先替换（避免被地址/姓名模式误吞），再地址，最后姓名
        out = _RE_ID.sub(_MASK_ID, out)
        out = _RE_PHONE.sub(_MASK_PHONE, out)
        out = _RE_MRN.sub(lambda m: f"{m.group(1)}{_MASK_MRN}", out)
        out = _RE_ADDR_LABEL.sub(lambda m: f"{m.group(1)}:{_MASK_ADDR}", out)
        out = _RE_ADDR_GENERIC.sub(_MASK_ADDR, out)
        out = _RE_NAME_LABEL.sub(lambda m: f"{m.group(1)}:{_MASK_NAME}", out)
        # 性别/年龄属于非身份属性：默认保留（keep_demographics=True），False 时一并脱敏。
        if not self.keep_demographics:
            out = _RE_SEX.sub(_mask_sex, out)
            out = _RE_AGE.sub(_mask_age, out)
        return out

    def deidentify_df(self, df: pd.DataFrame, cols: Optional[list[str]] = None) -> pd.DataFrame:
        """对 DataFrame 的指定列（默认全部 object 文本列）做脱敏，返回新 DataFrame。"""
        out = df.copy()
        if cols is None:
            cols = [c for c in out.columns if out[c].dtype == object]
        for c in cols:
            if c in out.columns:
                out[c] = out[c].astype(str).map(self.deidentify)
        return out
