"""medtcm 中医包单元测试 + mindmap/cases API 冒烟测试。

运行：cd webapp && python -m pytest tests/test_medtcm.py -v
覆盖：normalize 四例、herb_stats 多值展开、apriori、cluster、deidentify、medical_case
抽取，以及 /api/mindmap、/api/cases 冒烟。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# 注入 packages 入口，使 medtcm 可 import（与 report_service 同源）
from app.config import package_paths  # noqa: E402

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd  # noqa: E402

from medtcm import (  # noqa: E402
    Deidentifier,
    MedicalCaseProcessor,
    apriori_rules,
    cooccurrence_cluster,
    cooccurrence_network,
    hierarchical_cluster,
    herb_frequency,
    load_herb,
    property_distribution,
    query_herb,
    split_properties,
    HerbNormalizer,
)


def _sample_formula_df() -> pd.DataFrame:
    return pd.DataFrame({
        "formula": ["f1", "f1", "f1", "f2", "f2", "f2", "f2", "f3", "f3"],
        "herb": ["甘草", "茯苓", "白术", "甘草", "茯苓", "当归", "白芍", "甘草", "当归"],
    })


# --------------------------------------------------------------------------- normalize
def test_normalize_anchors():
    nz = HerbNormalizer(herb_df=load_herb())
    assert (nz.normalize("炒枣仁").herb, nz.normalize("炒枣仁").paozhi) == ("酸枣仁", "炒")
    assert (nz.normalize("炙甘草").herb, nz.normalize("炙甘草").paozhi) == ("甘草", "炙")
    assert (nz.normalize("川厚朴").herb, nz.normalize("川厚朴").paozhi) == ("厚朴", "")
    assert (nz.normalize("元参").herb, nz.normalize("元参").paozhi) == ("玄参", "")


def test_normalize_keeps_canonical_paozhi_variant():
    nz = HerbNormalizer(herb_df=load_herb())
    # 生地黄是正名，不应被误拆成 (地黄, 生)
    assert nz.normalize("生地黄").herb == "生地黄"


def test_normalize_two_char_paozhi():
    """二字炮制前缀（最长匹配优先）正确拆分。"""
    nz = HerbNormalizer(herb_df=load_herb())
    cases = {
        "蜜炙甘草": ("甘草", "蜜炙"),
        "酒炙黄连": ("黄连", "酒炙"),
        "制首乌": ("何首乌", "制"),
        "麸炒白术": ("白术", "麸炒"),
        "煅龙骨": ("龙骨", "煅"),
        "焦山楂": ("山楂", "焦"),   # 单字炮制行为不变
    }
    for raw, (herb, paozhi) in cases.items():
        got = nz.normalize(raw)
        assert (got.herb, got.paozhi) == (herb, paozhi), f"{raw} -> {got}"


def test_normalize_herb_alias_from_herb():
    """对接 HERB 异名表（load_alias_from_herb 读取小写 aliases 列）。"""
    herb_df = load_herb()
    nz = HerbNormalizer(herb_df=herb_df)
    alias = nz.load_alias_from_herb(herb_df)
    assert len(alias) > 0, "HERB 异名表应非空"
    cases = {
        "首乌": "何首乌",
        "熟地": "熟地黄",
        "国老": "甘草",
        "紫丹参": "丹参",
        "坤草": "益母草",
        "栝楼": "瓜蒌",
    }
    for raw, expected in cases.items():
        assert nz.normalize(raw).herb == expected, f"{raw} -> {nz.normalize(raw).herb}"


def test_split_properties_multi_value():
    qi, fl = split_properties("微温,甘,微苦")
    assert qi == ["温"]
    assert set(fl) == {"甘", "苦"}
    qi2, fl2 = split_properties("甘,淡")
    assert "甘" in fl2  # 淡归口为甘
    assert "淡" not in fl2


def test_query_herb():
    info = query_herb("甘草")
    assert "甘" in info["五味"]
    assert "归经" in info and info["归经"]


# --------------------------------------------------------------------------- herb_stats
def test_herb_frequency():
    freq = herb_frequency(_sample_formula_df(), "herb")
    top = freq.iloc[0]
    assert top["herb"] == "甘草"
    assert top["count"] == 3


def test_property_distribution_multi_value_expansion():
    herb_df = load_herb()
    df = pd.DataFrame({
        "herb": ["人参", "甘草", "甘草", "当归"],
    })
    dist = property_distribution(df, "herb", herb_df)
    # 人参归经脾肺心肾（4 经），每次出现各计 1
    assert "人参" in set(herb_df["name"])
    mer = dict(zip(dist["meridian"]["item"], dist["meridian"]["count"]))
    assert mer.get("心", 0) >= 1
    assert mer.get("脾", 0) >= 2  # 人参+甘草均归脾
    fl = dict(zip(dist["five_flavor"]["item"], dist["five_flavor"]["count"]))
    assert fl.get("甘", 0) >= 2


# --------------------------------------------------------------------------- association
def test_cooccurrence_network():
    edges = cooccurrence_network(_sample_formula_df(), "formula", "herb", min_count=2)
    # 甘草-茯苓 在 f1/f2 共现 2 次
    assert any((a == "甘草" and b == "茯苓" and c == 2) or (a == "茯苓" and b == "甘草" and c == 2)
               for a, b, c in edges)


def test_apriori_rules():
    pytest.importorskip("mlxtend")
    df = pd.DataFrame({
        "formula": ["f1"] * 3 + ["f2"] * 4 + ["f3"] * 4 + ["f4"] * 4,
        "herb": ["甘草", "茯苓", "白术",
                 "甘草", "茯苓", "当归", "白芍",
                 "甘草", "当归", "黄芪", "党参",
                 "甘草", "当归", "黄芪", "党参"],
    })
    freq, rules = apriori_rules(df, "formula", "herb", min_support=0.5, min_confidence=0.5)
    assert not freq.empty


# --------------------------------------------------------------------------- cluster
def test_cluster():
    df = _sample_formula_df()
    clusters = cooccurrence_cluster(df, "formula", "herb", min_count=1)
    assert not clusters.empty
    assert set(clusters.columns) == {"组合", "成员", "频次"}


# --------------------------------------------------------------------------- deidentify
def test_deidentify():
    de = Deidentifier()
    text = "患者张三，男，35岁，身份证110101199001011234，电话13800138000，住址：北京市海淀区中关村1号，病历号MR-20240101。主诉咳嗽。"
    out = de.deidentify(text)
    assert "张三" not in out
    assert "110101199001011234" not in out
    assert "13800138000" not in out
    assert "中关村1号" not in out
    assert "MR-20240101" not in out
    assert "[姓名]" in out and "[身份证]" in out and "[电话]" in out


def test_deidentify_keep_demographics():
    """keep_demographics=False 时性别/年龄也脱敏；默认保留。"""
    text = "患者男，45岁，主诉咳嗽。"
    de_strict = Deidentifier(keep_demographics=False)
    out = de_strict.deidentify(text)
    assert "男" not in out
    assert "45" not in out
    assert "[性别]" in out and "[年龄]" in out

    de_keep = Deidentifier(keep_demographics=True)
    out2 = de_keep.deidentify(text)
    assert "男" in out2 and "45岁" in out2


# --------------------------------------------------------------------------- medical_case
def test_medical_case_extraction():
    proc = MedicalCaseProcessor()
    case = proc.process(
        "患者女，32岁。月经后期，痛经，腰酸，舌淡，苔薄白，脉沉细。辨证：肾阳虚。"
        "治以温经散寒。方用温经汤加减。处方：当归10g，白芍15g，炙甘草6g。",
        meta={"医家": "佚名", "科别": "妇科", "性别": "女", "年龄": "32"},
    )
    assert case["证型"] == "肾阳虚"
    assert case["方剂"] == "温经汤"
    assert "当归" in case["中药正名"]
    assert "甘草" in case["中药正名"] and "炙" in case["炮制"]
    assert "痛经" in case["症状"]
    assert case["原始文本"]  # 保留脱敏后原文


# --------------------------------------------------------------------------- API 冒烟
def test_mindmap_api():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    net = client.get("/api/mindmap/network")
    assert net.status_code == 200
    assert net.json()["nodes"] and net.json()["links"]

    tree = client.get("/api/mindmap/efficacy-tree")
    assert tree.status_code == 200
    assert tree.json()["children"]

    card = client.get("/api/mindmap/herb/%E7%94%98%E8%8D%89")  # 甘草
    assert card.status_code == 200
    assert card.json()["found"] is True


def test_cases_api():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    # 脱敏
    deid = client.post("/api/cases/deidentify", json={"text": "患者张三，电话13800138000"})
    assert deid.status_code == 200
    assert "张三" not in deid.json()["text"]

    # 处理文本
    resp = client.post("/api/cases/process", data={"text": "患者女，30岁。痛经，舌淡，脉沉细。辨证：肾阳虚。方用温经汤。处方：当归10g，白芍15g。"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body["total"] == 1
    assert "中药正名" in body["schema_fields"]

    # 导出
    dl = client.get(f"/api/cases/export/{body['run_id']}")
    assert dl.status_code == 200
    assert dl.content[:2] == b"PK"  # xlsx 为 zip 容器
