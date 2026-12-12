"""数据校验与 PHI 扫描：在算法之前把"脏数据"和"隐私风险"拦住。

三条规则
--------
1. **必需列先断言**，报错信息要告诉医生"缺哪一列、现有列有哪些"。
2. **结局变量做规范化**（0/1、是/否、阳性/阴性 → 0/1），不猜别的。
3. **PHI 扫描只提示不阻断**（除非显式 ``strict=True``），因为列名规范程度差异很大。
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

#: 药监局/等保语境下常见的直接标识符列名关键词
PHI_KEYWORDS = (
    "姓名", "name", "患者名", "住院号", "门诊号", "病案号", "mrn", "病历号",
    "身份证", "idcard", "id_card", "证件号", "手机", "电话", "phone", "tel",
    "地址", "address", "邮箱", "email", "生日", "birth", "工作单位", "家属",
)

#: 形似身份证/手机号的值（用于值级扫描，列名不规范时兜底）
_ID_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")

_TRUE_TOKENS = {"1", "yes", "y", "true", "阳性", "是", "有", "发生", "死亡", "复发", "event"}
_FALSE_TOKENS = {"0", "no", "n", "false", "阴性", "否", "无", "未发生", "存活", "censored"}

# 临床表里的两水平分组很少写成 0/1：更常见「干预/对照」「试验组/对照组」「A方案/B方案」。
# 只认是/否词表会把这类数据全部挡在门外（实测 psm、subgroup 直接报错），所以补一层
# 语义优先的两水平自动编码：先认「对照侧」，再认「处理侧」，都不中才按字典序。
_ZERO_TOKENS = {
    "对照", "对照组", "control", "ctrl", "placebo", "安慰剂", "常规", "常规治疗",
    "标准", "标准治疗", "soc", "0", "无", "否", "阴性", "未发生", "存活", "censored",
    "低", "low", "非暴露", "未暴露",
}
_ONE_TOKENS = {
    "干预", "干预组", "试验", "试验组", "治疗", "治疗组", "处理", "新药", "观察组",
    "treat", "treatment", "intervention", "case", "1", "有", "是", "阳性", "发生",
    "死亡", "复发", "event", "高", "high", "暴露",
}


def require_columns(df: pd.DataFrame, cols: list[str], context: str = "") -> None:
    """缺列立刻失败，并把可用列名回显，减少来回沟通。"""
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise KeyError(
            f"{context}缺少必需列：{missing}\n可用列：{list(df.columns)[:30]}"
        )


def binary_array(s, name: str = "outcome") -> np.ndarray:
    """二分类列 → numpy int 数组。

    需要 numpy 整型的场合（AUC、McNemar、配对检验）用它，而不是
    ``coerce_binary(...).astype(int)``：后者在有缺失时会抛 pandas 内部的
    IntCastingNaNError，提示信息对临床用户毫无意义。这里直接说清「哪一列有缺失」。
    """
    v = coerce_binary(s, name)
    if v.isna().any():
        raise ValueError(f"{name} 含 {int(v.isna().sum())} 个缺失值，请先剔除这些样本再分析")
    return v.astype("int64").to_numpy()


def coerce_binary(s: pd.Series, name: str = "outcome") -> pd.Series:
    """把临床常见的二分类写法统一成 0/1。无法识别时报错而不是静默变 NaN。"""
    if pd.api.types.is_bool_dtype(s):
        return s.astype(int)
    if pd.api.types.is_numeric_dtype(s):
        uniq = set(pd.unique(s.dropna()))
        if uniq <= {0, 1, 0.0, 1.0}:
            # 有缺失时不能 astype(int)：NaN 转 int 会抛 IntCastingNaNError，
            # 而这个异常来自 pandas 内部，医生在界面上只看到
            # 「Cannot convert non-finite values (NA or inf) to integer」，
            # 完全不知道是自己那列有空值。返回可空整数，由调用方决定要不要剔除。
            return s.astype("Int64")
        raise ValueError(f"{name} 是数值但取值不止 0/1：{sorted(uniq)[:6]}")

    norm = s.astype("string").str.strip().str.lower()
    mapped = norm.map(
        lambda v: 1 if v in _TRUE_TOKENS else 0 if v in _FALSE_TOKENS else pd.NA
    )
    if mapped.isna().sum() <= norm.notna().sum() * 0.2:
        return mapped.astype("Int64")

    # ---- 兜底：任意两水平自动编码（中文分组名最常踩这里）----
    levels = [v for v in pd.unique(norm.dropna()) if str(v) != ""]
    if len(levels) != 2:
        raise ValueError(
            f"{name} 无法识别为二分类（示例取值：{levels[:6]}）。"
            "请改成 0/1 或 是/否；多分类请用多分类模型。"
        )
    a, b = str(levels[0]), str(levels[1])
    zero, one = None, None
    if a in _ZERO_TOKENS or b in _ZERO_TOKENS:
        zero = a if a in _ZERO_TOKENS else b
    if a in _ONE_TOKENS or b in _ONE_TOKENS:
        one = a if a in _ONE_TOKENS else b
    if zero is None and one is None:
        # 都不在语义表里（如「A方案/B方案」）：按字典序，0 为较小者，稳定可复现
        zero, one = sorted([a, b])
    elif zero is None:
        zero = b if one == a else a
    elif one is None:
        one = b if zero == a else a
    if zero == one:
        raise ValueError(f"{name} 两水平无法区分：{levels}")

    out = norm.map(lambda v: 0 if v == zero else 1 if v == one else pd.NA).astype("Int64")
    missing = int(out.isna().sum())
    if missing > len(out) * 0.2:
        raise ValueError(
            f"{name} 自动编码后缺失过多（{missing}/{len(out)}），示例取值：{levels[:6]}"
        )
    # 把映射挂到 Series 上，调用方可原样展示（不改变数值语义）
    out.attrs["binary_map"] = {zero: 0, one: 1}
    out.attrs["binary_name"] = name
    return out


def scan_phi(df: pd.DataFrame, strict: bool = False) -> list[str]:
    """扫描可能的直接标识符。返回命中的列名列表；``strict=True`` 时直接抛错。"""
    hits: list[str] = []
    for c in df.columns:
        low = str(c).lower()
        if any(k in low for k in PHI_KEYWORDS):
            hits.append(c)
    # 值级兜底：整列字符串里大量命中身份证/手机号
    for c in df.select_dtypes(include="object").columns:
        sample = df[c].dropna().astype(str).head(200)
        if sample.empty:
            continue
        id_rate = sample.str.contains(_ID_RE).mean()
        phone_rate = sample.str.contains(_PHONE_RE).mean()
        if id_rate > 0.5 or phone_rate > 0.5:
            if c not in hits:
                hits.append(c)
    if hits and strict:
        raise ValueError(f"检测到可能的患者标识信息列：{hits}，请先去标识化再分析")
    return hits


def drop_incomplete(df: pd.DataFrame, cols: list[str], min_keep: float = 0.5) -> pd.DataFrame:
    """按列删除缺失过多的行；删除后保留率低于 ``min_keep`` 时抛错（数据质量红线）。"""
    out = df.dropna(subset=[c for c in cols if c in df.columns])
    if len(df) and len(out) / len(df) < min_keep:
        raise ValueError(
            f"关键变量缺失过多：{len(df)} → {len(out)} 行（保留 {len(out)/len(df):.0%}），"
            "请先补数据或改用缺失值插补方案"
        )
    return out


def numeric_frame(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """强制转数值；转换后全空或含非法字符的列直接报错（不静默丢列）。"""
    out = pd.DataFrame(index=df.index)
    for c in cols:
        converted = pd.to_numeric(df[c], errors="coerce")
        if converted.notna().sum() == 0:
            raise ValueError(f"列 {c} 无法转为数值（示例：{df[c].dropna().unique()[:3]}）")
        bad = (df[c].notna() & converted.isna()).mean()
        if bad > 0.05:
            raise ValueError(f"列 {c} 有 {bad:.0%} 的非数值内容，请先清洗")
        out[c] = converted
    return out
