"""数据合规执行层（data_guard）的契约测试。

这里测的不是"能不能扫出 PHI"，而是四条更容易被写坏的边界：

1. **误报要能挡住。** 「气虚证」这种 3 字中文不能被当成姓名；「filename」不能被当成
   姓名字段；18 位订单号不能被当成身份证（GB 11643 校验位）。
2. **漏报要认。** 列名叫「身份证号」但值是占位符/打码值时必须照样拦——
   只靠值匹配会放过真实的导出表。
3. **接口不许回显原始 PHI。** 报告里出现的样本必须是打码版；否则「提示你有 PHI」
   这件事本身就把 PHI 写进了日志与响应体。
4. **自动处理只做 block 级。** warn 级（精确日期）自动截断会悄悄改掉随访时间轴，
   所以只报告不代改。
"""
from __future__ import annotations

import io
import re

import pandas as pd
import pytest

from app import data_guard as dg


# ---------------------------------------------------------------------------
# 工具：算一个合法身份证号
# ---------------------------------------------------------------------------
# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

def _make_id(prefix17: str) -> str:
    w = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    c = "10X98765432"
    assert len(prefix17) == 17
    return prefix17 + c[sum(int(prefix17[i]) * w[i] for i in range(17)) % 11]


def _phi_frame() -> pd.DataFrame:
    return pd.DataFrame({
        "姓名": ["张三", "李四", "王五", "赵六"],
        "身份证号": [_make_id("11010119900307123"), _make_id("11010119851212002"),
                     _make_id("31010119700505123"), _make_id("44010120000101123")],
        "住院号": ["ZY2024001", "ZY2024002", "ZY2024003", "ZY2024004"],
        "age": [56, 38, 70, 25],
        "event": [1, 0, 1, 0],
    })


# ---------------------------------------------------------------------------
# 一、检测
# ---------------------------------------------------------------------------
def test_id_card_checksum_accepts_valid_and_rejects_fake() -> None:
    good = _make_id("11010119900307123")
    assert dg.valid_id_card(good)
    # 末位改一位 → 校验失败
    bad = good[:-1] + ("0" if good[-1] != "0" else "1")
    assert not dg.valid_id_card(bad)
    # 18 位订单号
    assert not dg.valid_id_card("123456789012345678")


def test_detects_name_id_and_mrn() -> None:
    r = dg.scan(_phi_frame())
    rules = {f["column"]: f["rule"] for f in r["findings"]}
    assert rules.get("姓名") == "name"
    assert rules.get("身份证号") == "id_card"
    assert rules.get("住院号") == "mrn"
    assert r["level"] == "block"


def test_name_column_with_placeholder_values_still_blocked() -> None:
    """列名叫身份证号、值全是占位符时，仍必须拦——只靠值匹配会漏掉真实导出表。"""
    df = pd.DataFrame({"身份证号": ["***", "***", "***", "***"], "age": [1, 2, 3, 4]})
    r = dg.scan(df)
    assert any(f["rule"] == "id_card" and f["severity"] == "block" for f in r["findings"])
    assert any("形态也像" in f["why"] or "即使当前值不像" in f["why"] for f in r["findings"])


def test_id_card_detected_without_column_hint() -> None:
    """列名无害但值全部通过校验位 → 也要拦（大概率是误导入）。"""
    df = pd.DataFrame({"col_a": [_make_id("11010119900307123"),
                                 _make_id("11010119851212002"),
                                 _make_id("31010119700505123")]})
    r = dg.scan(df)
    assert any(f["rule"] == "id_card" for f in r["findings"])


def test_no_false_positive_on_syndrome_and_filename() -> None:
    """证候名 / 文件名 / 年龄不能被当成 PHI。误报一次，用户就再也不信这套提示。"""
    df = pd.DataFrame({
        "证候": ["气虚证", "血瘀证", "阴虚证", "阳虚证"],
        "filename": ["a.csv", "b.csv", "c.csv", "d.csv"],
        "age": [56, 38, 70, 25],
        "event": [1, 0, 1, 0],
    })
    r = dg.scan(df)
    assert r["level"] == "clean", r["findings"]


def test_phone_and_email_detected() -> None:
    df = pd.DataFrame({"联系电话": ["13800001111", "13900002222", "13700003333"],
                       "邮箱": ["a@b.com", "c@d.org", "e@f.cn"]})
    r = dg.scan(df)
    rules = {f["rule"] for f in r["findings"]}
    assert "phone" in rules and "email" in rules


def test_birth_date_is_block_but_exact_date_is_only_warn() -> None:
    """出生日期直接标识 → block；入院日期是随访时间的原料 → 只能 warn。"""
    df = pd.DataFrame({"出生日期": ["1950-01-02", "1960-03-04", "1970-05-06"],
                       "入院日期": ["2024-01-02", "2024-03-04", "2024-05-06"]})
    r = dg.scan(df)
    by = {f["column"]: f for f in r["findings"]}
    assert by["出生日期"]["severity"] == "block"
    assert by["入院日期"]["severity"] == "warn"
    assert by["入院日期"]["action"] == "keep", "日期不能被自动截断"


# ---------------------------------------------------------------------------
# 二、不回显原始 PHI
# ---------------------------------------------------------------------------
def test_report_never_contains_raw_phi() -> None:
    df = _phi_frame()
    r = dg.scan(df)
    blob = str(r)
    for v in df["身份证号"].tolist():
        assert v not in blob, f"报告里出现了完整身份证号：{v}"
    for v in df["姓名"].tolist():
        assert v not in blob, f"报告里出现了姓名：{v}"
    for v in df["住院号"].tolist():
        assert v not in blob, f"报告里出现了住院号：{v}"
    # 打码样本应该长这样
    idf = next(f for f in r["findings"] if f["rule"] == "id_card")
    assert "*" in idf["sample_masked"]


# ---------------------------------------------------------------------------
# 三、执行
# ---------------------------------------------------------------------------
def test_enforce_drops_identifiers_and_hashes_mrn() -> None:
    clean, rep = dg.enforce(_phi_frame())
    # 姓名、身份证整列消失
    assert "姓名" not in clean.columns
    assert "身份证号" not in clean.columns
    # 住院号保留但已哈希：可连接、不可反查
    assert "住院号" in clean.columns
    assert all(re.fullmatch(r"[0-9a-f]{12}", v) for v in clean["住院号"])
    assert len(set(clean["住院号"])) == 4, "不同患者仍应得到不同哈希"
    assert {a["column"] for a in rep["applied"]} == {"姓名", "身份证号", "住院号"}
    assert rep["auto_redacted"] is True


def test_enforce_is_idempotent() -> None:
    """处理过的表再扫一遍不应再报 block——否则前端每次重扫都以为没处理干净。"""
    clean, _ = dg.enforce(_phi_frame())
    again, rep2 = dg.enforce(clean)
    assert rep2["applied"] == []
    assert again.shape == clean.shape
    assert dg.scan(clean)["level"] != "block"


def test_enforce_does_not_touch_warn_level() -> None:
    """warn 级（精确日期）不能被自动改——那会改掉随访时间轴。"""
    df = pd.DataFrame({"入院日期": ["2024-01-02", "2024-03-04", "2024-05-06"],
                       "age": [1, 2, 3]})
    clean, rep = dg.enforce(df)
    assert list(clean["入院日期"]) == list(df["入院日期"])
    assert rep["applied"] == []


def test_hash_keeps_joinability_but_not_raw_value() -> None:
    df = pd.DataFrame({"住院号": ["A001", "A002", "A001"]})
    clean, _ = dg.enforce(df)
    h = list(clean["住院号"])
    assert h[0] == h[2], "同一住院号必须得到同一哈希（否则连接断了）"
    assert h[0] != h[1]
    assert "A001" not in h


def test_text_scrub_removes_obvious_patterns() -> None:
    s = pd.Series(["患者：张三，56岁，住院号：ZY2024001，电话13800001111。",
                   "一般情况可，无特殊。"])
    out, n = dg.scrub_text(s)
    assert n == 1
    assert "13800001111" not in out[0]
    assert "ZY2024001" not in out[0]
    assert "张三" not in out[0]
    assert out[1] == "一般情况可，无特殊。"


# ---------------------------------------------------------------------------
# 四、上传链路（执行而不只是提示）
# ---------------------------------------------------------------------------
def _csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")


def test_upload_executes_redaction_before_returning() -> None:
    """落盘即脱敏：下游（分析 / 回填 / 稿件）不可能再拿到这些列。"""
    import app.analysis_service as svc

    info = svc.save_upload("phi.csv", _csv_bytes(_phi_frame()))
    guard = info["guard"]
    assert guard["level"] == "block"
    assert guard["auto_redacted"] is True
    df = svc.load_upload(info["file_id"])
    assert "姓名" not in df.columns and "身份证号" not in df.columns
    assert all(re.fullmatch(r"[0-9a-f]{12}", v) for v in df["住院号"])


def test_upload_without_phi_keeps_columns_untouched() -> None:
    import app.analysis_service as svc

    df = pd.DataFrame({"age": [50, 60, 70], "egfr": [90.1, 45.2, 12.3],
                       "event": [0, 1, 1]})
    info = svc.save_upload("clean.csv", _csv_bytes(df))
    assert info["guard"]["level"] == "clean"
    assert info["guard"]["applied"] == []
    back = svc.load_upload(info["file_id"])
    assert list(back.columns) == list(df.columns)
    assert back.shape == df.shape


def test_upload_guard_false_skips_scan() -> None:
    import app.analysis_service as svc

    info = svc.save_upload("phi.csv", _csv_bytes(_phi_frame()), guard=False)
    assert "guard" not in info
    assert "姓名" in svc.load_upload(info["file_id"]).columns


# ---------------------------------------------------------------------------
# 五、HTTP
# ---------------------------------------------------------------------------
def test_api_upload_returns_guard_and_redacts() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/workbench/upload",
               files={"file": ("phi.csv", _csv_bytes(_phi_frame()), "text/csv")})
    assert r.status_code == 200
    d = r.json()
    assert d["guard"]["level"] == "block"
    assert {a["column"] for a in d["guard"]["applied"]} == {"姓名", "身份证号", "住院号"}
    cols = [x["name"] for x in d["columns"]]
    assert "姓名" not in cols and "身份证号" not in cols


def test_api_guard_rescan_is_readonly() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    up = c.post("/api/workbench/upload",
                files={"file": ("phi.csv", _csv_bytes(_phi_frame()), "text/csv")}).json()
    r = c.post("/api/workbench/guard", json={"file_id": up["file_id"]})
    assert r.status_code == 200
    assert r.json()["level"] in ("info", "clean")


def test_api_deidentify_returns_new_file_and_keeps_original() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    up = c.post("/api/workbench/upload",
                files={"file": ("phi.csv", _csv_bytes(_phi_frame()), "text/csv")}).json()
    d = c.post("/api/workbench/deidentify", json={"file_id": up["file_id"]}).json()
    assert d["ok"] and d["file_id"] != up["file_id"]
    assert d["source_file_id"] == up["file_id"]
    # 原文件仍在（可对照）
    assert c.post("/api/workbench/guard", json={"file_id": up["file_id"]}).status_code == 200


def test_api_guard_unknown_file_404() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).post("/api/workbench/guard",
                                json={"file_id": "nope"}).status_code == 404
