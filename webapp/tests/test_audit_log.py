"""审计留痕（audit_log）的契约测试。

留痕这件事最容易做成"看起来有、其实没用"，所以测的是四条硬约束：

1. **只追加。** 历史可改的日志不算日志，所以没有 update/delete，只有 append。
2. **不写原始值。** detail 走白名单，塞进去的陌生字段会被丢掉；
   日志若含 PHI，等于把泄漏面从数据表挪到了没人管权限的日志文件。
3. **失败不拖垮主流程。** 审计是旁路：写不进去只降级，不能让上传失败。
4. **导出能直接放进补充材料。** 有表、有说明、有文件名的 Markdown。
"""
from __future__ import annotations

import io
import json

import pandas as pd
import pytest

from app import audit_log


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """每个测试用独立目录：审计是全局副作用，不隔离就会互相污染。"""
    monkeypatch.setenv("KUNAI_AUDIT_DIR", str(tmp_path))
    yield tmp_path


def _make_id(prefix17: str) -> str:
    w = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    c = "10X98765432"
    return prefix17 + c[sum(int(prefix17[i]) * w[i] for i in range(17)) % 11]


# ---------------------------------------------------------------------------
# 一、写入与读取
# ---------------------------------------------------------------------------
def test_append_only(tmp_path) -> None:
    audit_log.record("upload", "f1", "第一次")
    audit_log.record("analysis", "f1", "第二次")
    files = list(tmp_path.glob("*.jsonl"))
    assert len(files) == 1
    lines = files[0].read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["summary"] == "第一次"
    assert json.loads(lines[1])["summary"] == "第二次"


def test_list_filters_by_file_id() -> None:
    audit_log.record("upload", "f1", "甲")
    audit_log.record("upload", "f2", "乙")
    audit_log.record("analysis", "f1", "丙")
    got = audit_log.list_events("f1")
    assert got["count"] == 2
    assert all(e["file_id"] == "f1" for e in got["events"])
    # 新的在前
    assert got["events"][0]["summary"] == "丙"


def test_list_filters_by_event() -> None:
    """「销毁记录」就是在同一条流水上换个视角，不另建存储。"""
    audit_log.record("upload", "f1", "上传")
    audit_log.record("purge", "f1", "过期销毁", detail={"reason": "含未处理的准标识"})
    got = audit_log.list_events(None, event="purge")
    assert got["count"] == 1
    assert got["events"][0]["event"] == "purge"
    assert audit_log.list_events(None)["count"] == 2


def test_list_rejects_unknown_event() -> None:
    """事件名写错要立刻报错，不能静默返回空表让人以为「没有销毁记录」。"""
    with pytest.raises(ValueError):
        audit_log.list_events(None, event="deleted")


# ---------------------------------------------------------------------------
# 一·补、残留等级：看「处理后的样子」，不是「收到时的样子」
# ---------------------------------------------------------------------------
def test_residual_level_prefers_level_after() -> None:
    """block 级被删掉后残留仍是 warn（精确日期还在）——按 block 判会把它丢进回收站。

    这是「用处理过当干净」的典型错：上传时 level=block，deidentify 时
    level_after=warn。决定到期处置的必须是后者。
    """
    audit_log.record("upload", "a", "上传", detail={"level": "block"})
    audit_log.record("deidentify", "a", "脱敏",
                     detail={"level": "block", "level_after": "warn"})
    assert audit_log.residual_level(["a"]) == {"a": "warn"}


def test_residual_level_clean_after_treatment() -> None:
    audit_log.record("deidentify", "b", "脱敏",
                     detail={"level": "block", "level_after": "clean"})
    assert audit_log.residual_level(["b"]) == {"b": "clean"}


def test_residual_level_takes_latest_event() -> None:
    """后来的事件覆盖先前的：先 warn 后 clean，就算 clean。"""
    audit_log.record("deidentify", "c", "第一次", detail={"level": "warn"})
    audit_log.record("deidentify", "c", "第二次",
                     detail={"level": "warn", "level_after": "clean"})
    assert audit_log.residual_level(["c"]) == {"c": "clean"}


def test_residual_level_ignores_events_without_level() -> None:
    """分析、销毁这类事件不带等级，不能把已有结论冲掉。"""
    audit_log.record("deidentify", "d", "脱敏", detail={"level": "warn"})
    audit_log.record("analysis", "d", "跑分析", detail={"task": "table1"})
    assert audit_log.residual_level(["d"]) == {"d": "warn"}


def test_unknown_event_rejected() -> None:
    with pytest.raises(ValueError):
        audit_log.record("随便写点什么", "f1", "x")


def test_summary_is_truncated() -> None:
    e = audit_log.record("upload", "f1", "长" * 1000)
    assert len(e["summary"]) == 400


# ---------------------------------------------------------------------------
# 二、不写原始值
# ---------------------------------------------------------------------------
def test_detail_whitelist_drops_unknown_keys() -> None:
    """detail 只收白名单字段。防止有人顺手把整行数据塞进日志。"""
    e = audit_log.record("upload", "f1", "上传", detail={
        "rows": 10, "cols": 5,
        "patient_name": "张三", "raw_row": {"姓名": "张三", "身份证": "110101199003071233"},
    })
    assert e["detail"] == {"rows": 10, "cols": 5}
    blob = json.dumps(audit_log.list_events("f1"), ensure_ascii=False)
    assert "张三" not in blob
    assert "110101199003071233" not in blob


def test_phi_upload_log_contains_no_raw_values(tmp_path) -> None:
    """端到端：带姓名/身份证的行，日志里一个字都不能出现。"""
    import app.analysis_service as svc

    df = pd.DataFrame({
        "姓名": ["张三", "李四"],
        "身份证号": [_make_id("11010119900307123"), _make_id("11010119851212002")],
        "住院号": ["ZY2024001", "ZY2024002"],
        "age": [56, 38],
    })
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    info = svc.save_upload("phi.csv", buf.getvalue().encode())
    blob = json.dumps(audit_log.list_events(info["file_id"]), ensure_ascii=False)
    for v in ["张三", "李四", "ZY2024001", _make_id("11010119900307123")]:
        assert v not in blob, f"日志里出现了原始值：{v}"
    # 但列名与动作必须在（否则就查不到"删了什么"）
    assert "姓名" in blob and "身份证号" in blob


# ---------------------------------------------------------------------------
# 三、失败不拖垮主流程
# ---------------------------------------------------------------------------
def test_write_failure_returns_flag_not_exception(tmp_path) -> None:
    """审计目录不可写时只降级，绝不抛。"""
    blocker = tmp_path / "blocked"
    blocker.write_text("我是文件，不是目录", encoding="utf-8")
    import os
    os.environ["KUNAI_AUDIT_DIR"] = str(blocker / "sub")
    try:
        r = audit_log.record("upload", "f1", "x")
        assert r["ok"] is False
        assert "reason" in r
    finally:
        os.environ["KUNAI_AUDIT_DIR"] = str(tmp_path)


def test_upload_succeeds_even_if_audit_dir_broken(tmp_path, monkeypatch) -> None:
    import app.analysis_service as svc

    blocker = tmp_path / "blocked2"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("KUNAI_AUDIT_DIR", str(blocker / "sub"))
    buf = io.StringIO()
    pd.DataFrame({"age": [1, 2, 3]}).to_csv(buf, index=False)
    info = svc.save_upload("t.csv", buf.getvalue().encode())
    assert info["file_id"], "审计写不进去，上传仍必须成功"


def test_partial_line_does_not_break_reading(tmp_path) -> None:
    """写入被中断会留下半行 JSON，读取必须跳过它而不是整份报错。"""
    audit_log.record("upload", "f1", "完整的一条")
    p = next(tmp_path.glob("*.jsonl"))
    with p.open("a", encoding="utf-8") as f:
        f.write('{"ts": "2026-11-29T00:00:00", "event": "upload"')   # 半行
    got = audit_log.list_events("f1")
    assert got["count"] == 1


# ---------------------------------------------------------------------------
# 四、导出
# ---------------------------------------------------------------------------
def test_export_has_table_and_statement() -> None:
    audit_log.record("upload", "f1", "上传 cohort.csv（2 KB）",
                     detail={"rows": 240, "cols": 9, "sha256": "a" * 64})
    audit_log.record("deidentify", "f1", "自动脱敏：姓名 整列移除",
                     detail={"applied": [{"column": "姓名", "action": "drop",
                                          "what": "整列移除"}],
                             "level": "block", "level_after": "info"})
    out = audit_log.export_markdown("f1")
    md = out["markdown"]
    assert "| 时间 | 事件 | 说明 |" in md
    assert "上传" in md and "去标识化" in md
    assert "240 行" in md
    assert "## 数据处理说明（可改写进 Methods）" in md
    # 这次只做了 drop，所以说明里只能说「整列移除」，不能提哈希
    assert "整列移除" in md
    assert "不能替代伦理批件与知情同意材料" in md
    assert out["filename"].endswith(".md")


def test_export_without_records_says_so() -> None:
    out = audit_log.export_markdown("从未上传过")
    assert out["count"] == 0
    assert "没有任何审计记录" in out["markdown"]


# ---------------------------------------------------------------------------
# 五、与上传 / 分析的接线
# ---------------------------------------------------------------------------
def test_upload_records_upload_event() -> None:
    import app.analysis_service as svc

    buf = io.StringIO()
    pd.DataFrame({"age": [1, 2, 3], "event": [0, 1, 1]}).to_csv(buf, index=False)
    info = svc.save_upload("clean.csv", buf.getvalue().encode())
    ev = audit_log.list_events(info["file_id"])["events"]
    assert [e["event"] for e in ev] == ["upload"]
    assert ev[0]["detail"]["rows"] == 3
    assert ev[0]["detail"]["cols"] == 2


def test_phi_upload_records_deidentify_event() -> None:
    import app.analysis_service as svc

    df = pd.DataFrame({"姓名": ["张三", "李四"], "年龄": [50, 60]})
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    info = svc.save_upload("phi.csv", buf.getvalue().encode())
    ev = audit_log.list_events(info["file_id"])["events"]
    kinds = [e["event"] for e in ev]
    assert "upload" in kinds and "deidentify" in kinds
    deid = next(e for e in ev if e["event"] == "deidentify")
    assert "姓名" in deid["summary"]
    assert deid["detail"]["level"] == "block"


def test_analysis_run_is_recorded() -> None:
    """分析执行要留痕；执行未开启时不该产生记录（也不该报错）。"""
    import app.analysis_service as svc

    if not getattr(svc, "ALLOW_SCRIPT_EXECUTION", False):
        pytest.skip("分析执行未开启")
    buf = io.StringIO()
    pd.DataFrame({"age": [50, 60, 70, 80], "event": [0, 1, 0, 1]}
                 ).to_csv(buf, index=False)
    info = svc.save_upload("a.csv", buf.getvalue().encode())
    svc.run_analysis(info["file_id"], "descriptive", {}, actor="audit-test")
    ev = audit_log.list_events(info["file_id"])["events"]
    runs = [e for e in ev if e["event"] == "analysis"]
    assert runs, [e["event"] for e in ev]
    assert runs[0]["detail"]["task"] == "descriptive"
    assert runs[0]["actor"] == "audit-test"


# ---------------------------------------------------------------------------
# 六、HTTP
# ---------------------------------------------------------------------------
def test_api_audit_endpoints() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    audit_log.record("upload", "http-f1", "上传测试文件", detail={"rows": 5, "cols": 3})
    c = TestClient(app)
    r = c.get("/api/workbench/audit", params={"file_id": "http-f1"})
    assert r.status_code == 200
    assert r.json()["count"] == 1
    e = c.get("/api/workbench/audit/export", params={"file_id": "http-f1"})
    assert e.status_code == 200
    assert "数据处理记录" in e.json()["markdown"]


def test_api_audit_unknown_file_returns_empty() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).get("/api/workbench/audit", params={"file_id": "no-such"})
    assert r.status_code == 200
    assert r.json()["count"] == 0


# ---------------------------------------------------------------------------
# 七、说明只写实际做过的动作（Methods 里的假陈述比不说更糟）
# ---------------------------------------------------------------------------
def test_statement_only_mentions_actions_actually_applied() -> None:
    """只删了姓名、没有出生日期列时，说明里不能出现「出生日期归并为出生年代」。"""
    audit_log.record("upload", "f-only-drop", "上传 a.csv", detail={"rows": 10, "cols": 3})
    audit_log.record("deidentify", "f-only-drop", "自动脱敏：姓名 整列移除",
                     detail={"applied": [{"column": "姓名", "action": "drop",
                                          "what": "整列移除"}],
                             "level": "block"})
    md = audit_log.export_markdown("f-only-drop")["markdown"]
    assert "姓名" in md and "整列移除" in md
    assert "出生日期" not in md, "没有出生日期列却声称做了归并"
    assert "SHA-256" not in md, "没有哈希动作却声称做了哈希"


def test_statement_lists_hash_and_year_band_when_used() -> None:
    audit_log.record("deidentify", "f-full", "自动脱敏",
                     detail={"applied": [
                         {"column": "住院号", "action": "hash", "what": "加盐 SHA-256"},
                         {"column": "出生日期", "action": "year_band", "what": "保留年代"}],
                         "level": "block"})
    md = audit_log.export_markdown("f-full")["markdown"]
    assert "住院号" in md and "SHA-256" in md
    assert "出生日期" in md and "出生年代" in md


def test_statement_says_unspecified_columns_untouched() -> None:
    audit_log.record("deidentify", "f-x", "自动脱敏",
                     detail={"applied": [{"column": "姓名", "action": "drop", "what": "整列移除"}],
                             "level": "block"})
    md = audit_log.export_markdown("f-x")["markdown"]
    assert "未列出的列未做自动修改" in md
