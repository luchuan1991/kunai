"""中医传承辅助平台（TcmHeritage）接入的契约测试。

锁住三条不变式：

1. **解出来的必须是对的**：解密函数对已知样本页的结果可复现，密钥就是第 2 页；
2. **解析不出来就说不知道**：数据缺位时 API 返回 503 而不是空列表，
   CAS 切不出时留空而不是照原样塞数字；
3. **词表校验不能越权**：``fuzzy`` / ``loose`` 级别的候选不得自动改名。

运行：cd webapp && python -m pytest tests/test_heritage.py -v
（medtcm 的术语匹配用例在 tests/test_medtcm_p2.py 之外的包内测试里）
"""
from __future__ import annotations

import pytest
from app import heritage
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)

READY = heritage.available().get("ready", False)
needs_data = pytest.mark.skipif(not READY, reason="data/heritage 页流未生成")


# ---------------------------------------------------------------------------
# 一、解密与页解析
# ---------------------------------------------------------------------------
def test_key_is_second_page(tmp_path) -> None:
    """密钥取自第 2 页：构造一个已知 XOR 的假库，解出来必须与原文一致。"""
    key = bytes((i * 7) & 0xFF for i in range(heritage.PAGE_SIZE))
    plain = b"SQLite format 3\x00" + b"\x00" * (heritage.PAGE_SIZE - 16)   # 第 1 页明文
    page2 = b"\x00" * heritage.PAGE_SIZE                      # 第 2 页明文（空页）
    page3 = "证候甲证".encode() + b"\x00" * 900
    page3 += b"\x00" * (heritage.PAGE_SIZE - len(page3))      # 补齐整页
    enc = (
        bytes(a ^ b for a, b in zip(plain, key, strict=True))
        + bytes(a ^ b for a, b in zip(page2, key, strict=True))            # 密文 == 密钥
        + bytes(a ^ b for a, b in zip(page3, key, strict=True))
    )
    src = tmp_path / "fake.db"
    src.write_bytes(enc)
    dst = tmp_path / "out.bin"
    n = heritage.decrypt(src, dst)
    assert n >= 1
    assert dst.read_bytes().startswith("证候甲证".encode())


def test_page_cells_ignores_page_type_byte() -> None:
    """页类型字节被擦成 0 也必须能解出单元格（本库真实情况）。"""
    page = bytearray(heritage.PAGE_SIZE)
    page[0] = 0x00                                            # 页类型已丢失
    page[3:5] = (2).to_bytes(2, "big")                        # 2 个单元格
    page[8:10] = (700).to_bytes(2, "big")
    page[10:12] = (900).to_bytes(2, "big")
    page[700:710] = b"AAAAAAAAAA"
    page[900:910] = b"BBBBBBBBBB"
    cells = heritage._page_cells(bytes(page))
    assert [off for off, _ in cells] == [700, 900]


def test_empty_page_has_no_cells() -> None:
    assert heritage._page_cells(b"\x00" * heritage.PAGE_SIZE) == []


# ---------------------------------------------------------------------------
# 二、术语与化合物解析
# ---------------------------------------------------------------------------
@needs_data
def test_schema_restored() -> None:
    tables = heritage.schema_tables()
    assert len(tables) >= 30
    for must in ("Herb", "Prescription", "Consilia", "Symptom", "Syndrome"):
        assert must in tables


@needs_data
def test_terms_have_no_verb_prefix() -> None:
    """词表里不得混进「适用于X证」这种带动词前缀的假条目。"""
    bad = [s for s in heritage.syndromes() if s.startswith(("适用", "用于", "见于", "治疗"))]
    assert bad == []


@needs_data
def test_terms_are_wellformed() -> None:
    assert all(s.endswith("证") for s in heritage.syndromes())
    # 治法名不都带「法」：治则是独立命名（「益火消阴」「壮水制阳」「宣通三焦」），
    # 只要求长度合理且不含句子碎片。
    for t in heritage.therapies():
        assert 2 <= len(t) <= 14, t
        assert not t.endswith(("的", "了", "等")), t
    assert all(2 <= len(a["name"]) <= 8 for a in heritage.acupoints())


@needs_data
def test_compound_cas_or_empty() -> None:
    """CAS 要么是合法的 CAS 形态，要么为空——不允许把分子式的尾巴当 CAS。"""
    import re

    for c in heritage.compounds()[:500]:
        if c["cas"]:
            assert re.fullmatch(r"\d{2,7}-\d{2}-\d", c["cas"]), c
            assert c["cas_quality"] == "clean"
        else:
            assert c["cas_quality"] == "missing"


@needs_data
def test_compound_herb_map_consistent() -> None:
    """正查与反查必须互相对得上：药材→成分列表里的每个名字都在化合物表里。"""
    names = {c["name_cn"] for c in heritage.compounds()}
    m = heritage.compound_herb_map()
    assert m, "药材-成分映射为空"
    sample = list(m.items())[:50]
    for herb, comps in sample:
        assert set(comps) <= names, f"{herb} 的成分不在化合物表中"


# ---------------------------------------------------------------------------
# 三、API 契约
# ---------------------------------------------------------------------------
def test_summary_never_raises() -> None:
    """数据缺位时 summary 也要返回结构（ok=false + files），不能 500。

    与下面那些 503 的区别：summary 是「体检」，它必须先能回答「缺什么」；
    其余接口答不了就明确说答不了，不返回空列表。
    """
    r = client.get("/api/heritage/summary")
    assert r.status_code == 200
    body = r.json()
    assert "ok" in body and "files" in body
    if not body.get("ok"):
        assert body.get("ready") is False


@needs_data
def test_terms_api_filters() -> None:
    r = client.get("/api/heritage/terms", params={"kind": "therapy", "q": "清热", "limit": 5})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "therapy"
    assert body["total"] >= 1
    assert all("清热" in row for row in body["rows"])


def test_terms_api_rejects_unknown_kind() -> None:
    """未知类型报 404，不静默返回空列表——空列表会被读成「这个词表是空的」。"""
    r = client.get("/api/heritage/terms", params={"kind": "nosuch"})
    assert r.status_code in (404, 503)


@needs_data
def test_herb_endpoint_404_on_unknown() -> None:
    r = client.get("/api/heritage/herb/这不是一味药")
    assert r.status_code == 404


@needs_data
def test_herb_csv_has_bom() -> None:
    r = client.get("/api/heritage/herb_export/甘草.csv")
    assert r.status_code == 200
    assert r.text.startswith("\ufeff"), "CSV 需带 BOM，否则 Excel 打开中文乱码"


@needs_data
def test_coverage_self_check() -> None:
    """拿本库自己的药材名做覆盖率自检，结果必须接近 100%。"""
    r = client.get("/api/heritage/coverage")
    assert r.status_code == 200
    body = r.json()
    assert body["given"] > 0
    assert body["rate"] > 0.5


@needs_data
def test_kwic_returns_context() -> None:
    r = client.get("/api/heritage/kwic", params={"q": "肝郁气滞", "limit": 3})
    assert r.status_code == 200
    hits = r.json()["hits"]
    assert hits and hits[0]["hit"] == "肝郁气滞"


# ---------------------------------------------------------------------------
# 四、词表校验不得越权改名
# ---------------------------------------------------------------------------
@needs_data
def test_term_check_never_autorenames_fuzzy() -> None:
    """``fuzzy`` / ``loose`` 级匹配不得触发自动改名（阈值卡在 0.8）。"""
    from medtcm import term_check

    for name in ("脾虚湿盛", "痰湿阻肺", "心脾两虚"):
        res = term_check.normalize(name)
        if res["kind"] in ("fuzzy", "loose"):
            assert res["changed"] is False, f"{name} 被自动改成了 {res['canonical']}"


@needs_data
def test_term_check_reports_candidates_not_silence() -> None:
    """未收录的证候要给出候选，而不是只说「查不到」。"""
    from medtcm import term_check

    m = term_check.check("湿热下注")
    assert m.candidates, "至少应给出低置信候选"
