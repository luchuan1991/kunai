"""HERB 中药属性库数据层：下载 / 导入 / 缓存 / 查询 / 许可日志 + 四气五味归经枚举拆分。

对应需求 TCM-1。HERB（本草组鉴，http://herb.ac.cn）「Herb info」表为 TSV 结构化表格，
运行时下载到**仓库外缓存目录**（默认 ``~/.kunai/tcm/``，可用 ``KUNAI_TCM_DATA_DIR`` 覆盖），
导入后归一化为 ``herb.pkl``（快速加载）+ ``herb_normalized.tsv``（可审计/兜底），并写
``license_log.tsv``（来源 + 日期 + 许可）供审计。缓存目录位于用户 home，天然不进 git。

数据策略（主理人已拍板）：优先联网下载完整 7263 味；若网络不通 / 下载失败，用内置
小样本属性表（约 55 味公开属性）兜底，保证 TCM-3/4/5 验收可跑通。完整数据量下载作为
可选步骤由 ``download_herb()`` 脚本提供。
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import urllib.request
from pathlib import Path
from typing import Optional

import pandas as pd

from .normalize import FIVE_FLAVORS, FLAVOR_ALIAS, FOUR_QI, QI_ALIAS, TWELVE_MERIDIANS

# ---------------------------------------------------------------------------
# 常量与缓存路径
# ---------------------------------------------------------------------------
HERB_DOWNLOAD_URL = "http://herb.ac.cn/Download"

HERB_CACHE_DIR = Path(
    os.getenv("KUNAI_TCM_DATA_DIR", "") or (Path.home() / ".kunai" / "tcm")
)

RAW_DIR = HERB_CACHE_DIR / "raw"
PKL_PATH = HERB_CACHE_DIR / "herb.pkl"
NORMALIZED_TSV = HERB_CACHE_DIR / "herb_normalized.tsv"
LICENSE_LOG = HERB_CACHE_DIR / "license_log.tsv"

HERB_LICENSE = "论文 Open Access（学术用途为主）；商用前需官网二次确认"

# 标准化内部列
NAME_COL = "name"
PROPERTIES_COL = "properties"
FOUR_QI_COL = "four_qi"
FIVE_FLAVOR_COL = "five_flavor"
MERIDIANS_COL = "meridians"
FUNCTION_COL = "function"
CLASSIFICATION_COL = "classification"
ALIASES_COL = "aliases"
PINYIN_COL = "pinyin"
TOXICITY_COL = "toxicity"
USE_PART_COL = "use_part"

# 四气/五味字符集（从 normalize 枚举派生，避免重复硬编码；五味含淡/涩原始字符，
# 归口映射见 FLAVOR_ALIAS）。
_QI_CHARS = "".join(FOUR_QI)
_FLAVOR_CHARS = "".join(FIVE_FLAVORS) + "".join(FLAVOR_ALIAS.keys())

# 归经匹配正则（长词优先，避免「心」先于「心包」命中）
_MERIDIAN_PATTERN = re.compile("|".join(sorted(TWELVE_MERIDIANS, key=len, reverse=True)))


# ---------------------------------------------------------------------------
# 枚举拆分
# ---------------------------------------------------------------------------
def _split_sep(text: str) -> list[str]:
    for sep in ("，", ",", "、", "；", ";", "|", "/", "\u3000", " "):
        text = text.replace(sep, "\x00")
    return [p for p in text.split("\x00") if p.strip()]


def split_properties(text: str) -> tuple[list[str], list[str]]:
    """把 ``Properties``（如「温,辛,苦」「微寒」「甘,淡」）拆为 (四气列表, 五味列表)。

    规则：四气归口到 ``寒热温凉平``（微/大/小 前缀仅表程度，忽略）；五味归口到
    ``酸苦甘辛咸``（淡→甘、涩→酸，见 normalize.FLAVOR_ALIAS，可配置）。
    """
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return [], []
    qi: list[str] = []
    flavor: list[str] = []
    for tok in _split_sep(str(text)):
        t = tok.strip()
        if not t:
            continue
        # 微寒/大热/微温/微凉/平性 等整词四气别名（单点定义于 normalize.QI_ALIAS）
        if t in QI_ALIAS:
            base = QI_ALIAS[t]
            if base not in qi:
                qi.append(base)
            continue
        for ch in t:
            if ch in "微大小":
                continue
            if ch in _QI_CHARS:
                if ch not in qi:
                    qi.append(ch)
            elif ch in _FLAVOR_CHARS:
                c = FLAVOR_ALIAS.get(ch, ch)
                if c not in flavor:
                    flavor.append(c)
    return qi, flavor


def split_meridians(text: str) -> list[str]:
    """把 ``Meridians``（如「肝,胃」「心肺脾胃」）拆为十二经列表（去重保序）。"""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return []
    found = _MERIDIAN_PATTERN.findall(str(text))
    out: list[str] = []
    seen: set[str] = set()
    for m in found:
        if m not in seen:
            seen.add(m)
            out.append(m)
    return out


# ---------------------------------------------------------------------------
# 内置兜底小样本属性表（约 55 味，公开属性）
# ---------------------------------------------------------------------------
_FALLBACK_COLUMNS = [
    NAME_COL, PROPERTIES_COL, MERIDIANS_COL, FUNCTION_COL,
    CLASSIFICATION_COL, ALIASES_COL, PINYIN_COL, TOXICITY_COL, USE_PART_COL,
]

# (name, properties, meridians, function, classification, aliases, toxicity, use_part)
_FALLBACK_HERBS = [
    ("人参", "微温,甘,微苦", "脾,肺,心,肾", "大补元气，复脉固脱，补脾益肺，生津养血，安神益智", "补气药", "圆参", "无毒", "根"),
    ("党参", "平,甘", "脾,肺", "健脾益肺，养血生津", "补气药", "潞党参", "无毒", "根"),
    ("黄芪", "温,甘", "脾,肺", "补气升阳，固表止汗，利水消肿，生津养血", "补气药", "绵芪;北芪", "无毒", "根"),
    ("白术", "温,甘,苦", "脾,胃", "健脾益气，燥湿利水，止汗，安胎", "补气药", "于术", "无毒", "根茎"),
    ("甘草", "平,甘", "心,肺,脾,胃", "补脾益气，清热解毒，祛痰止咳，缓急止痛，调和诸药", "补气药", "国老", "无毒", "根及根茎"),
    ("山药", "平,甘", "脾,肺,肾", "补脾养胃，生津益肺，补肾涩精", "补气药", "怀山;淮山", "无毒", "根茎"),
    ("当归", "温,甘,辛", "肝,心,脾", "补血活血，调经止痛，润肠通便", "补血药", "干归", "无毒", "根"),
    ("熟地黄", "微温,甘", "肝,肾", "补血滋阴，益精填髓", "补血药", "熟地", "无毒", "根茎"),
    ("生地黄", "寒,甘,苦", "心,肝,肾", "清热凉血，养阴生津", "清热药", "生地;干地黄", "无毒", "根茎"),
    ("白芍", "微寒,苦,酸", "肝,脾", "养血调经，敛阴止汗，柔肝止痛，平抑肝阳", "补血药", "白芍药", "无毒", "根"),
    ("何首乌", "微温,苦,甘,涩", "肝,心,肾", "补肝肾，益精血，乌须发，强筋骨", "补血药", "首乌", "无毒", "块根"),
    ("川芎", "温,辛", "肝,胆,心包", "活血行气，祛风止痛", "活血化瘀药", "芎穷", "无毒", "根茎"),
    ("丹参", "微寒,苦", "心,肝", "活血祛瘀，通经止痛，清心除烦，凉血消痈", "活血化瘀药", "紫丹参", "无毒", "根及根茎"),
    ("红花", "温,辛", "心,肝", "活血通经，散瘀止痛", "活血化瘀药", "草红花", "无毒", "花"),
    ("桃仁", "平,苦,甘", "心,肝,大肠", "活血祛瘀，润肠通便，止咳平喘", "活血化瘀药", "", "小毒", "种子"),
    ("益母草", "微寒,苦,辛", "肝,心包,膀胱", "活血调经，利尿消肿，清热解毒", "活血化瘀药", "坤草", "无毒", "全草"),
    ("牛膝", "平,苦,甘,酸", "肝,肾", "逐瘀通经，补肝肾，强筋骨，利尿通淋，引血下行", "活血化瘀药", "怀牛膝", "无毒", "根"),
    ("延胡索", "温,辛,苦", "肝,脾", "活血，行气，止痛", "活血化瘀药", "元胡", "无毒", "块茎"),
    ("三七", "温,甘,微苦", "肝,胃", "散瘀止血，消肿定痛", "止血药", "田七", "无毒", "根"),
    ("黄连", "寒,苦", "心,脾,胃,肝,胆,大肠", "清热燥湿，泻火解毒", "清热药", "川连", "无毒", "根茎"),
    ("黄芩", "寒,苦", "肺,胆,脾,大肠,小肠", "清热燥湿，泻火解毒，止血，安胎", "清热药", "枯芩", "无毒", "根"),
    ("黄柏", "寒,苦", "肾,膀胱", "清热燥湿，泻火除蒸，解毒疗疮", "清热药", "川黄柏", "无毒", "树皮"),
    ("金银花", "寒,甘", "肺,心,胃", "清热解毒，疏散风热", "清热药", "双花;忍冬花", "无毒", "花蕾"),
    ("连翘", "微寒,苦", "肺,心,小肠", "清热解毒，消肿散结，疏散风热", "清热药", "青翘", "无毒", "果实"),
    ("蒲公英", "寒,苦,甘", "肝,胃", "清热解毒，消肿散结，利尿通淋", "清热药", "公英", "无毒", "全草"),
    ("玄参", "微寒,甘,苦,咸", "肺,胃,肾", "清热凉血，滋阴降火，解毒散结", "清热药", "元参", "无毒", "根"),
    ("牡丹皮", "微寒,苦,辛", "心,肝,肾", "清热凉血，活血化瘀", "清热药", "丹皮", "无毒", "根皮"),
    ("菊花", "微寒,甘,苦", "肺,肝", "散风清热，平肝明目，清热解毒", "解表药", "甘菊", "无毒", "花"),
    ("柴胡", "微寒,苦,辛", "肝,胆,肺", "疏散退热，疏肝解郁，升举阳气", "解表药", "北柴胡", "无毒", "根"),
    ("薄荷", "凉,辛", "肺,肝", "疏散风热，清利头目，利咽，透疹，疏肝行气", "解表药", "苏薄荷", "无毒", "全草"),
    ("桂枝", "温,辛,甘", "心,肺,膀胱", "发汗解肌，温通经脉，助阳化气，平冲降气", "解表药", "桂尖", "无毒", "嫩枝"),
    ("麻黄", "温,辛,苦", "肺,膀胱", "发汗散寒，宣肺平喘，利水消肿", "解表药", "龙沙", "无毒", "草质茎"),
    ("生姜", "微温,辛", "肺,脾,胃", "解表散寒，温中止呕，化痰止咳，解鱼蟹毒", "解表药", "", "无毒", "根茎"),
    ("干姜", "热,辛", "脾,胃,肾,心,肺", "温中散寒，回阳通脉，温肺化饮", "温里药", "白姜", "无毒", "根茎"),
    ("附子", "大热,辛,甘", "心,肾,脾", "回阳救逆，补火助阳，散寒止痛", "温里药", "川附子", "有毒", "子根"),
    ("肉桂", "大热,辛,甘", "肾,脾,心,肝", "补火助阳，引火归元，散寒止痛，温通经脉", "温里药", "桂皮", "无毒", "树皮"),
    ("大黄", "寒,苦", "脾,胃,大肠,肝,心包", "泻下攻积，清热泻火，凉血解毒，逐瘀通经", "泻下药", "川军;锦纹", "无毒", "根及根茎"),
    ("芒硝", "寒,咸,苦", "胃,大肠", "泻下通便，润燥软坚，清火消肿", "泻下药", "朴硝", "无毒", "矿物"),
    ("火麻仁", "平,甘", "脾,胃,大肠", "润肠通便", "泻下药", "麻子仁", "无毒", "种子"),
    ("半夏", "温,辛", "脾,胃,肺", "燥湿化痰，降逆止呕，消痞散结", "化痰止咳平喘药", "法半夏", "有毒", "块茎"),
    ("桔梗", "平,苦,辛", "肺", "宣肺，利咽，祛痰，排脓", "化痰止咳平喘药", "", "无毒", "根"),
    ("川贝母", "微寒,苦,甘", "肺,心", "清热润肺，化痰止咳，散结消痈", "化痰止咳平喘药", "川贝", "无毒", "鳞茎"),
    ("杏仁", "微温,苦", "肺,大肠", "降气止咳平喘，润肠通便", "化痰止咳平喘药", "苦杏仁", "小毒", "种子"),
    ("陈皮", "温,辛,苦", "脾,肺", "理气健脾，燥湿化痰", "理气药", "橘皮", "无毒", "果皮"),
    ("木香", "温,辛,苦", "脾,胃,大肠,三焦,胆", "行气止痛，健脾消食", "理气药", "广木香;云木香", "无毒", "根"),
    ("香附", "平,辛,微苦,微甘", "肝,脾,三焦", "疏肝解郁，理气宽中，调经止痛", "理气药", "香附子", "无毒", "根茎"),
    ("枳实", "微寒,苦,辛,酸", "脾,胃", "破气消积，化痰散痞", "理气药", "", "无毒", "幼果"),
    ("山楂", "微温,酸,甘", "脾,胃,肝", "消食健胃，行气散瘀，化浊降脂", "消食药", "山里红", "无毒", "果实"),
    ("麦芽", "平,甘", "脾,胃,肝", "行气消食，健脾开胃，回乳消胀", "消食药", "大麦芽", "无毒", "发芽果实"),
    ("茯苓", "平,甘,淡", "心,肺,脾,肾", "利水渗湿，健脾，宁心", "利水渗湿药", "云苓;茯灵", "无毒", "菌核"),
    ("泽泻", "寒,甘,淡", "肾,膀胱", "利水渗湿，泄热，化浊降脂", "利水渗湿药", "水泽", "无毒", "块茎"),
    ("猪苓", "平,甘,淡", "肾,膀胱", "利水渗湿", "利水渗湿药", "野猪苓", "无毒", "菌核"),
    ("藿香", "微温,辛", "脾,胃,肺", "芳香化浊，和中止呕，发表解暑", "化湿药", "广藿香;土藿香", "无毒", "全草"),
    ("砂仁", "温,辛", "脾,胃,肾", "化湿开胃，温脾止泻，理气安胎", "化湿药", "缩砂仁", "无毒", "果实"),
    ("酸枣仁", "平,甘,酸", "心,肝,胆", "养心补肝，宁心安神，敛汗，生津", "安神药", "枣仁", "无毒", "种子"),
    ("远志", "温,苦,辛", "心,肾,肺", "安神益智，交通心肾，祛痰，消肿", "安神药", "", "无毒", "根"),
    ("天麻", "平,甘", "肝", "息风止痉，平抑肝阳，祛风通络", "平肝息风药", "明天麻", "无毒", "块茎"),
    ("钩藤", "凉,甘", "肝,心包", "息风定惊，清热平肝", "平肝息风药", "双钩藤", "无毒", "带钩茎枝"),
    ("枸杞子", "平,甘", "肝,肾", "滋补肝肾，益精明目", "补阴药", "枸杞;甘杞子", "无毒", "果实"),
    ("杜仲", "温,甘", "肝,肾", "补肝肾，强筋骨，安胎", "补阳药", "思仙", "无毒", "树皮"),
    ("山茱萸", "微温,酸,涩", "肝,肾", "补益肝肾，收涩固脱", "收涩药", "山萸肉;枣皮", "无毒", "果肉"),
    ("厚朴", "温,苦,辛", "脾,胃,肺,大肠", "燥湿消痰，下气除满", "化湿药", "川朴", "无毒", "干皮"),
    ("苍术", "温,辛,苦", "脾,胃,肝", "燥湿健脾，祛风散寒，明目", "化湿药", "茅苍术", "无毒", "根茎"),
    ("薏苡仁", "凉,甘,淡", "脾,胃,肺", "利水渗湿，健脾止泻，除痹，排脓，解毒散结", "利水渗湿药", "薏米;苡仁", "无毒", "种仁"),
    ("车前子", "寒,甘", "肝,肾,肺,小肠", "清热利尿通淋，渗湿止泻，明目，祛痰", "利水渗湿药", "车前实", "无毒", "种子"),
    ("茵陈", "微寒,苦,辛", "脾,胃,肝,胆", "清利湿热，利胆退黄", "利水渗湿药", "茵陈蒿", "无毒", "全草"),
    ("麦冬", "微寒,甘,微苦", "心,肺,胃", "养阴生津，润肺清心", "补阴药", "麦门冬", "无毒", "块根"),
    ("赤芍", "微寒,苦", "肝", "清热凉血，散瘀止痛", "清热药", "赤芍药", "无毒", "根"),
    ("栀子", "寒,苦", "心,肺,三焦", "泻火除烦，清热利湿，凉血解毒", "清热药", "山栀", "无毒", "果实"),
    ("知母", "寒,苦,甘", "肺,胃,肾", "清热泻火，滋阴润燥", "清热药", "肥知母", "无毒", "根茎"),
    ("龙胆草", "寒,苦", "肝,胆", "清热燥湿，泻肝胆火", "清热药", "龙胆", "无毒", "根"),
    ("青蒿", "寒,苦,辛", "肝,胆", "清虚热，除骨蒸，解暑热，截疟", "清热药", "蒿子", "无毒", "全草"),
    ("地骨皮", "寒,甘", "肺,肝,肾", "凉血除蒸，清肺降火", "清热药", "枸杞根皮", "无毒", "根皮"),
    ("吴茱萸", "热,辛,苦", "肝,脾,胃,肾", "散寒止痛，降逆止呕，助阳止泻", "温里药", "吴萸", "小毒", "果实"),
    ("小茴香", "温,辛", "肝,肾,脾,胃", "散寒止痛，理气和胃", "温里药", "茴香", "无毒", "果实"),
    ("神曲", "温,甘,辛", "脾,胃", "消食和胃", "消食药", "六神曲", "无毒", "发酵品"),
    ("大枣", "温,甘", "脾,胃,心", "补中益气，养血安神", "补气药", "红枣", "无毒", "果实"),
    ("龙眼肉", "温,甘", "心,脾", "补益心脾，养血安神", "补血药", "桂圆肉", "无毒", "假种皮"),
    ("牛蒡子", "寒,辛,苦", "肺,胃", "疏散风热，宣肺透疹，解毒利咽", "解表药", "大力子", "无毒", "果实"),
    ("荆芥", "微温,辛", "肺,肝", "解表散风，透疹，消疮", "解表药", "假苏", "无毒", "全草"),
    ("桑白皮", "寒,甘", "肺", "泻肺平喘，利水消肿", "化痰止咳平喘药", "桑根白皮", "无毒", "根皮"),
    ("瓜蒌", "寒,甘,微苦", "肺,胃,大肠", "清热涤痰，宽胸散结，润燥滑肠", "化痰止咳平喘药", "栝楼", "无毒", "果实"),
    ("蒲黄", "平,甘", "肝,心包", "止血，化瘀，通淋", "止血药", "蒲花", "无毒", "花粉"),
    ("五灵脂", "温,苦,咸,甘", "肝,脾", "活血止痛，化瘀止血", "活血化瘀药", "药本", "无毒", "粪便"),
    ("龙骨", "平,甘,涩", "心,肝,肾", "镇惊安神，平肝潜阳，收敛固涩", "安神药", "五花龙骨", "无毒", "化石"),
]


def _fallback_herb_df() -> pd.DataFrame:
    """构造内置兜底小样本属性表（已含枚举拆分字段）。"""
    rows = []
    for name, props, meridians, func, cls, aliases, tox, use_part in _FALLBACK_HERBS:
        qi, flavor = split_properties(props)
        mer = split_meridians(meridians)
        rows.append({
            NAME_COL: name,
            PROPERTIES_COL: props,
            FOUR_QI_COL: "、".join(qi),
            FIVE_FLAVOR_COL: "、".join(flavor),
            MERIDIANS_COL: "、".join(mer),
            FUNCTION_COL: func,
            CLASSIFICATION_COL: cls,
            ALIASES_COL: aliases.replace(";", "、"),
            PINYIN_COL: "",
            TOXICITY_COL: tox,
            USE_PART_COL: use_part,
        })
    return pd.DataFrame(rows, columns=[
        NAME_COL, PROPERTIES_COL, FOUR_QI_COL, FIVE_FLAVOR_COL, MERIDIANS_COL,
        FUNCTION_COL, CLASSIFICATION_COL, ALIASES_COL, PINYIN_COL, TOXICITY_COL, USE_PART_COL,
    ])


# ---------------------------------------------------------------------------
# HERB TSV 列名容错映射（首跑对真实表头做一次映射）
# ---------------------------------------------------------------------------
def _find_column(df: pd.DataFrame, candidates: tuple[str, ...]) -> Optional[str]:
    for c in candidates:
        if c in df.columns:
            return c
    # 模糊匹配（忽略大小写与空格/下划线差异）
    norm = {str(c).strip().lower().replace(" ", "").replace("_", ""): c for c in df.columns}
    for c in candidates:
        key = c.strip().lower().replace(" ", "").replace("_", "")
        if key in norm:
            return norm[key]
    return None


def _parse_raw_tsv(raw_path: Path) -> pd.DataFrame:
    """读取 HERB「Herb info」TSV 并映射为标准内部列。"""
    df = pd.read_csv(raw_path, sep="\t", dtype=str)
    name = _find_column(df, (
        "中文名", "中药名", "Chinese_name", "Chinese Name", "Herb_Chinese_name",
        "herb_name", "Herb_Name", "药名", "正名", "name",
    ))
    props = _find_column(df, ("Properties", "properties", "性味", "四气五味", "Nature_Flavor"))
    meri = _find_column(df, ("Meridians", "meridians", "归经"))
    func = _find_column(df, ("Function", "Functions", "function", "功效", "Functions_Chinese"))
    cls = _find_column(df, ("Therapeutic_class", "Therapeutic_Class", "功效分类", "分类", "Category"))
    alias = _find_column(df, ("Aliases", "Alias", "异名", "Chinese_alias", "别名"))
    pinyin = _find_column(df, ("Pinyin_name", "Pinyin", "拼音", "Herb_pinyin_name"))
    tox = _find_column(df, ("Toxicity", "toxicity", "毒性"))
    use_part = _find_column(df, ("UsePart", "Use_Part", "药用部位", "Part_used"))

    if name is None:
        raise ValueError("HERB TSV 未识别到「中药名」列，请核对表头。")

    out = pd.DataFrame()
    out[NAME_COL] = df[name].astype(str).str.strip()
    out[PROPERTIES_COL] = df[props].astype(str) if props else ""
    out[MERIDIANS_COL] = df[meri].astype(str) if meri else ""
    out[FUNCTION_COL] = df[func].astype(str) if func else ""
    out[CLASSIFICATION_COL] = df[cls].astype(str) if cls else ""
    out[ALIASES_COL] = df[alias].astype(str) if alias else ""
    out[PINYIN_COL] = df[pinyin].astype(str) if pinyin else ""
    out[TOXICITY_COL] = df[tox].astype(str) if tox else ""
    out[USE_PART_COL] = df[use_part].astype(str) if use_part else ""
    return out


def _normalize_frame(df: pd.DataFrame) -> pd.DataFrame:
    """对标准内部列做枚举拆分，追加 four_qi / five_flavor / meridians 标准化列。"""
    out = df.copy()
    qi_list: list[str] = []
    fl_list: list[str] = []
    me_list: list[str] = []
    for _, row in out.iterrows():
        qi, fl = split_properties(row.get(PROPERTIES_COL, ""))
        me = split_meridians(row.get(MERIDIANS_COL, ""))
        qi_list.append("、".join(qi))
        fl_list.append("、".join(fl))
        me_list.append("、".join(me))
    out[FOUR_QI_COL] = qi_list
    out[FIVE_FLAVOR_COL] = fl_list
    out[MERIDIANS_COL] = me_list
    # 统一列顺序
    ordered = [
        NAME_COL, PROPERTIES_COL, FOUR_QI_COL, FIVE_FLAVOR_COL, MERIDIANS_COL,
        FUNCTION_COL, CLASSIFICATION_COL, ALIASES_COL, PINYIN_COL, TOXICITY_COL, USE_PART_COL,
    ]
    for c in ordered:
        if c not in out.columns:
            out[c] = ""
    return out[ordered]


# ---------------------------------------------------------------------------
# 许可日志
# ---------------------------------------------------------------------------
def write_license_log(source: str, date: str, license: str, url: str) -> None:
    """向 license_log.tsv 追加一条来源/日期/许可记录（列：source|date|license|url）。"""
    HERB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    header = "source\tdate\tlicense\turl\n"
    exists = LICENSE_LOG.exists()
    with open(LICENSE_LOG, "a", encoding="utf-8") as f:
        if not exists:
            f.write(header)
        f.write(f"{source}\t{date}\t{license}\t{url}\n")


# ---------------------------------------------------------------------------
# 下载 / 导入 / 加载 / 查询
# ---------------------------------------------------------------------------
def download_herb(url: str = HERB_DOWNLOAD_URL) -> Path:
    """联网下载 HERB「Herb info」表到 ``<cache>/raw/herb_info.tsv``，返回文件路径。

    下载失败（网络不通 / 站点不可达）抛出异常；调用方（import_herb）会回退到内置兜底
    小样本属性表，保证统计功能可跑通。
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target = RAW_DIR / "herb_info.tsv"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 kunai-medtcm/0.1"})
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - 固定官方下载地址
        data = resp.read()
    target.write_bytes(data)
    write_license_log(source="HERB (herb.ac.cn)", date=_dt.date.today().isoformat(),
                      license=HERB_LICENSE, url=url)
    return target


def import_herb(raw_path: Optional[Path] = None) -> pd.DataFrame:
    """导入 HERB 数据：TSV → 枚举拆分 → 写 ``herb.pkl + herb_normalized.tsv``。

    - ``raw_path`` 显式给定时读取该文件；
    - 否则尝试读默认 ``raw/herb_info.tsv``；
    - 两者都不可得时回退到内置兜底小样本属性表（并如实写入许可日志）。
    """
    HERB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if raw_path is not None:
        raw_path = Path(raw_path)
        if not raw_path.exists():
            raise FileNotFoundError(f"HERB 源文件不存在: {raw_path}")
        df = _parse_raw_tsv(raw_path)
        source = str(raw_path)
    else:
        default_raw = RAW_DIR / "herb_info.tsv"
        if default_raw.exists():
            df = _parse_raw_tsv(default_raw)
            source = "HERB (herb.ac.cn)"
        else:
            df = _fallback_herb_df()
            source = "builtin-fallback-sample"

    df = _normalize_frame(df)
    df.to_pickle(PKL_PATH)
    df.to_csv(NORMALIZED_TSV, sep="\t", index=False)
    write_license_log(source=source, date=_dt.date.today().isoformat(),
                      license=HERB_LICENSE, url=HERB_DOWNLOAD_URL)
    return df


def load_herb(force_reimport: bool = False) -> pd.DataFrame:
    """读取 HERB 缓存表。

    优先级：``herb.pkl`` → ``herb_normalized.tsv`` → 自动 import（raw 或内置兜底）。
    ``force_reimport=True`` 时强制重跑 import_herb。
    """
    if force_reimport:
        return import_herb()
    if PKL_PATH.exists():
        return pd.read_pickle(PKL_PATH)
    if NORMALIZED_TSV.exists():
        return pd.read_csv(NORMALIZED_TSV, sep="\t", dtype=str).fillna("")
    return import_herb()


def query_herb(name: str) -> dict:
    """按药名（正名或异名）查询，返回属性 dict。

    返回键：``name/四气/五味/归经/功效/分类/异名/毒性/药用部位``；未命中返回空字段。
    """
    df = load_herb()
    key = str(name).strip()
    row = None
    # 1) 正名精确匹配
    mask = df[NAME_COL].astype(str).str.strip() == key
    if mask.any():
        row = df[mask].iloc[0]
    else:
        # 2) 异名匹配
        for _, r in df.iterrows():
            aliases = str(r.get(ALIASES_COL, "")).replace("、", ",").replace(";", ",").split(",")
            aliases = {a.strip() for a in aliases if a.strip()}
            if key in aliases:
                row = r
                break
    if row is None:
        return {"name": key, "四气": [], "五味": [], "归经": [], "功效": "",
                "分类": "", "异名": [], "毒性": "", "药用部位": ""}

    def _list(val: str) -> list[str]:
        return [x for x in str(val).replace("、", ",").replace(";", ",").split(",") if x.strip()]

    return {
        "name": str(row.get(NAME_COL, key)),
        "四气": _list(row.get(FOUR_QI_COL, "")),
        "五味": _list(row.get(FIVE_FLAVOR_COL, "")),
        "归经": _list(row.get(MERIDIANS_COL, "")),
        "功效": str(row.get(FUNCTION_COL, "")),
        "分类": str(row.get(CLASSIFICATION_COL, "")),
        "异名": _list(row.get(ALIASES_COL, "")),
        "毒性": str(row.get(TOXICITY_COL, "")),
        "药用部位": str(row.get(USE_PART_COL, "")),
    }


class HerbDatabase:
    """HERB 数据层的轻量门面类（对应设计类图 HerbDatabase，委托给模块函数）。"""

    def __init__(self, cache_dir: Optional[Path] = None):
        self.cache_dir = Path(cache_dir) if cache_dir else HERB_CACHE_DIR
        self.raw_path = self.cache_dir / "raw" / "herb_info.tsv"
        self.normalized_tsv = self.cache_dir / "herb_normalized.tsv"
        self.pkl_path = self.cache_dir / "herb.pkl"
        self.license_log = self.cache_dir / "license_log.tsv"

    def download_herb(self, url: str = HERB_DOWNLOAD_URL) -> Path:
        return download_herb(url)

    def import_herb(self, raw_path: Optional[Path] = None) -> pd.DataFrame:
        return import_herb(raw_path)

    def load_herb(self, force: bool = False) -> pd.DataFrame:
        return load_herb(force)

    def query_herb(self, name: str) -> dict:
        return query_herb(name)

    def write_license_log(self, source: str, date: str, license: str, url: str) -> None:
        write_license_log(source, date, license, url)
