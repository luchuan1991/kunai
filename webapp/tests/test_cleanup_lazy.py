"""惰性清理（``cleanup_expired``）的契约测试。

这个函数每次跑分析都会被调一次，但它此前**零测试覆盖**，而且和 ``cleanup.py``
的文档对不上：文档说「惰性清理也有回收站保护」，代码却直接 ``rmtree``。
所以这里锁的是行为，不是实现：

1. 超期的上传/产物**进回收站**，不是消失——删错要能捞回来
2. 没超期的一个都不动
3. 回收站批次自身按 ``trash_keep_days`` 真的删除，否则磁盘只进不出
4. ``KUNAI_CLEANUP_DISABLE=1`` 时整体不动（与定时清理同一个开关）
5. 没有超期项时不产生空批次（每次分析都建一个目录等于制造垃圾）
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from app import analysis_artifacts, cleanup


# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

@pytest.fixture()
def var(tmp_path, monkeypatch):
    """把 var 整棵树搬到临时目录，并指好两个模块的常量。"""
    root = tmp_path / "var"
    dirs = {k: root / k for k in ("uploads", "analysis", "_trash", "cleanup")}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(analysis_artifacts, "UPLOADS_DIR", dirs["uploads"])
    monkeypatch.setattr(analysis_artifacts, "ANALYSIS_DIR", dirs["analysis"])
    monkeypatch.setattr(analysis_artifacts, "RETENTION_DAYS", 14)
    monkeypatch.setattr(cleanup, "VAR_DIR", root)
    monkeypatch.setattr(cleanup, "TRASH_DIR", dirs["_trash"])
    monkeypatch.setattr(cleanup, "STATE_DIR", dirs["cleanup"])
    monkeypatch.setattr(cleanup, "CONFIG_FILE", dirs["cleanup"] / "config.json")
    monkeypatch.setenv("KUNAI_AUDIT_DIR", str(tmp_path / "audit"))
    monkeypatch.delenv("KUNAI_CLEANUP_DISABLE", raising=False)
    return dirs


def _write(path: Path, days_old: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("age,event\n50,1\n", encoding="utf-8")
    ts = time.time() - days_old * 86400
    os.utime(path, (ts, ts))
    return path


def _batches(trash: Path) -> list[Path]:
    return sorted(p for p in trash.glob("cleanup-*") if p.is_dir())


# ---------------------------------------------------------------------------
# 一、超期项进回收站，不是消失
# ---------------------------------------------------------------------------
def test_stale_upload_moves_into_trash(var) -> None:
    f = _write(var["uploads"] / "abc123.csv", days_old=20)
    n = analysis_artifacts.cleanup_expired()
    assert n == 1, n
    assert not f.exists(), "原位置应已移走"
    batches = _batches(var["_trash"])
    assert len(batches) == 1, batches
    moved = list((batches[0] / "files").rglob("abc123.csv"))
    assert moved, "回收站里找不到原文件——等于直删"
    assert "惰性清理" in (batches[0] / "manifest.json").read_text(encoding="utf-8")


def test_stale_analysis_dir_moves_into_trash(var) -> None:
    d = var["analysis"] / "run-1"
    _write(d / "table1.xlsx", days_old=30)
    ts = time.time() - 30 * 86400
    os.utime(d, (ts, ts))
    assert analysis_artifacts.cleanup_expired() == 1
    assert not d.exists()
    assert list(var["_trash"].glob("cleanup-*/files/analysis/run-1"))


def test_fresh_items_untouched(var) -> None:
    f = _write(var["uploads"] / "new.csv", days_old=2)
    d = var["analysis"] / "run-new"
    _write(d / "a.csv", days_old=1)
    assert analysis_artifacts.cleanup_expired() == 0
    assert f.exists() and d.exists()
    assert _batches(var["_trash"]) == [], "没有超期项就不该建空批次"


def test_boundary_just_under_retention(var) -> None:
    """13.9 天不能删：保留期是硬线，差一小时也不行。"""
    f = _write(var["uploads"] / "edge.csv", days_old=13.9)
    assert analysis_artifacts.cleanup_expired() == 0
    assert f.exists()


# ---------------------------------------------------------------------------
# 二、回收站自身要过期
# ---------------------------------------------------------------------------
def test_expired_trash_batch_is_purged(var) -> None:
    old = var["_trash"] / "cleanup-20200101-000000-001"
    (old / "files").mkdir(parents=True)
    (old / "manifest.json").write_text(json.dumps({"reason": "x", "entries": []}),
                                       encoding="utf-8")
    ts = time.time() - (cleanup.load_config()["trash_keep_days"] + 1) * 86400
    os.utime(old, (ts, ts))

    n = analysis_artifacts.cleanup_expired()
    assert n == 1, n
    assert not old.exists(), "过期批次应被真删，否则磁盘只进不出"


def test_recent_trash_batch_kept(var) -> None:
    recent = var["_trash"] / "cleanup-20261129-000000-001"
    (recent / "files").mkdir(parents=True)
    os.utime(recent, None)          # 现在
    analysis_artifacts.cleanup_expired()
    assert recent.exists(), "保留期内的批次不能删——那是刚给别人捞回来的机会"


def test_trash_glob_does_not_touch_other_dirs(var) -> None:
    """只认 cleanup-* 批次；_trash 下手写的其他东西一律不动。"""
    keep = var["_trash"] / "manual-backup"
    keep.mkdir()
    (keep / "x.txt").write_text("别删我", encoding="utf-8")
    ts = time.time() - 400 * 86400
    os.utime(keep, (ts, ts))
    analysis_artifacts.cleanup_expired()
    assert keep.exists()


# ---------------------------------------------------------------------------
# 三、开关
# ---------------------------------------------------------------------------
def test_disable_switch_stops_everything(var, monkeypatch) -> None:
    monkeypatch.setenv("KUNAI_CLEANUP_DISABLE", "1")
    f = _write(var["uploads"] / "abc.csv", days_old=90)
    old = var["_trash"] / "cleanup-20200101-000000-001"
    (old / "files").mkdir(parents=True)
    ts = time.time() - 400 * 86400
    os.utime(old, (ts, ts))

    assert analysis_artifacts.cleanup_expired() == 0
    assert f.exists() and old.exists()


# ---------------------------------------------------------------------------
# 四、残留 PHI：不进回收站，直接销毁并留痕
# ---------------------------------------------------------------------------
def _audit(fid: str, level: str) -> None:
    from app import audit_log

    audit_log.record("deidentify", fid, "自动脱敏", detail={"level": level})


def _purges() -> list[dict]:
    from app import audit_log

    return [e for e in audit_log.list_events(None, limit=1000)["events"]
            if e["event"] == "purge"]


def test_phi_warn_upload_is_destroyed_not_trashed(var) -> None:
    """warn 级＝检出了准标识但没自动处理（精确日期/自由文本）。这类数据不留可恢复副本。"""
    _audit("phi01", "warn")
    f = _write(var["uploads"] / "phi01.csv", days_old=20)

    assert analysis_artifacts.cleanup_expired() == 1
    assert not f.exists()
    assert _batches(var["_trash"]) == [], "含残留 PHI 的文件不该进回收站"
    purges = _purges()
    assert len(purges) == 1 and purges[0]["file_id"] == "phi01"
    assert "准标识" in purges[0]["detail"]["reason"]


def test_unknown_level_treated_as_phi(var) -> None:
    """扫描失败过的文件按「可能有 PHI」处理——宁可多一分谨慎。"""
    _audit("unk01", "unknown")
    f = _write(var["uploads"] / "unk01.csv", days_old=20)
    analysis_artifacts.cleanup_expired()
    assert not f.exists() and _batches(var["_trash"]) == []


def test_clean_upload_still_goes_to_trash(var) -> None:
    """没残留 PHI 的照常进回收站——「可恢复」这层保护不能因为上面那条被砍掉。"""
    _audit("ok01", "block")          # block 级的标识已被自动处理
    f = _write(var["uploads"] / "ok01.csv", days_old=20)
    analysis_artifacts.cleanup_expired()
    assert not f.exists()
    assert len(_batches(var["_trash"])) == 1
    assert _purges() == [], "能恢复的数据不该记为销毁"


def test_analysis_run_follows_its_input(var) -> None:
    """产物跟着它读的那份上传走：表格里照样带自由文本列。"""
    _audit("phi02", "warn")
    run = var["analysis"] / "run-9"
    _write(run / "table1.xlsx", days_old=30)
    (run / "provenance.json").write_text(
        json.dumps({"input": {"file_id": "phi02"}}), encoding="utf-8")
    ts = time.time() - 30 * 86400
    os.utime(run, (ts, ts))

    analysis_artifacts.cleanup_expired()
    assert not run.exists()
    assert not list(var["_trash"].glob("cleanup-*/files/analysis/run-9"))


def test_trash_purge_is_logged(var) -> None:
    """回收站批次到期清除也要留痕——这是数据生命周期的最后一站。"""
    old = var["_trash"] / "cleanup-20200101-000000-001"
    (old / "files").mkdir(parents=True)
    (old / "files" / "a.csv").write_text("x", encoding="utf-8")
    ts = time.time() - 400 * 86400
    os.utime(old, (ts, ts))

    analysis_artifacts.cleanup_expired()
    purges = _purges()
    assert purges and purges[0]["detail"]["batch"].startswith("cleanup-")
    assert purges[0]["detail"]["n_entries"] >= 1


# ---------------------------------------------------------------------------
# 五、到期预警：说清「什么时候没、以什么方式没」
# ---------------------------------------------------------------------------
def test_expiring_uploads_lists_and_marks_action(var) -> None:
    _audit("phi03", "warn")
    soon = _write(var["uploads"] / "phi03.csv", days_old=13.0)     # 还剩 1 天
    later = _write(var["uploads"] / "clear01.csv", days_old=12.0)  # 还剩 2 天
    _write(var["uploads"] / "fresh.csv", days_old=1.0)             # 还早，不该出现

    d = analysis_artifacts.expiring_uploads(within_days=3)
    ids = {i["file_id"]: i for i in d["items"]}
    assert set(ids) == {"phi03", "clear01"}, ids
    assert ids["phi03"]["action"] == "purge" and ids["phi03"]["level"] == "warn"
    assert ids["clear01"]["action"] == "trash"
    assert ids["phi03"]["left_days"] < ids["clear01"]["left_days"]
    assert d["counts"] == {"purge": 1, "trash": 1}
    assert d["retention_days"] == analysis_artifacts.RETENTION_DAYS


def test_expiring_action_matches_real_cleanup(var) -> None:
    """预警说「直接销毁」，真清理就必须直接销毁——两边规则不一致，预警就成了骗人。"""
    _audit("phi04", "warn")
    _write(var["uploads"] / "phi04.csv", days_old=15)
    d = analysis_artifacts.expiring_uploads(within_days=3)
    assert d["items"][0]["action"] == "purge"

    analysis_artifacts.cleanup_expired()
    assert _batches(var["_trash"]) == [], "预警说销毁却进了回收站"
    assert any(e["file_id"] == "phi04" for e in _purges())


def test_expiring_marks_overdue(var) -> None:
    _write(var["uploads"] / "late.csv", days_old=20)
    d = analysis_artifacts.expiring_uploads(within_days=3)
    assert d["items"][0]["overdue"] is True and d["items"][0]["left_days"] == 0.0


def test_expiring_api() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).get("/api/cleanup/expiring?within_days=3")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True and "items" in d and "counts" in d and d["retention_days"] > 0


# ---------------------------------------------------------------------------
# 六、销毁记录：回答「我的数据还在不在」
# ---------------------------------------------------------------------------
def test_block_applied_but_residual_warn_is_destroyed(var) -> None:
    """姓名删了、精确日期还在：残留仍是 warn，不能因为「处理过」就丢进回收站。

    这条测的是等级口径：上传时 level=block，处理后 level_after=warn。
    按 block 判会让这份带准标识的文件在回收站多躺 15 天。
    """
    from app import audit_log

    audit_log.record("upload", "mix01", "上传", detail={"level": "block"})
    audit_log.record("deidentify", "mix01", "自动脱敏：姓名 整列移除",
                     detail={"level": "block", "level_after": "warn",
                             "applied": [{"column": "姓名", "action": "drop", "what": "整列移除"}]})
    _write(var["uploads"] / "mix01.csv", days_old=20)

    d = analysis_artifacts.expiring_uploads(within_days=3)
    assert d["items"][0]["level"] == "warn" and d["items"][0]["action"] == "purge"

    analysis_artifacts.cleanup_expired()
    assert _batches(var["_trash"]) == [], "残留 warn 的文件被丢进了回收站"
    assert any(e["file_id"] == "mix01" for e in _purges())


# ---------------------------------------------------------------------------
# 七、留存策略：上传当场就要说清「到期会怎样」
# ---------------------------------------------------------------------------
def test_retention_policy_purge_vs_trash() -> None:
    warn = analysis_artifacts.retention_policy("warn")
    assert warn["purge_on_expiry"] is True
    assert "直接销毁" in warn["note"] and str(warn["retention_days"]) in warn["note"]

    clean = analysis_artifacts.retention_policy("clean")
    assert clean["purge_on_expiry"] is False
    assert "回收站" in clean["note"]

    assert analysis_artifacts.retention_policy("unknown")["purge_on_expiry"] is True


def test_upload_response_carries_retention(tmp_path, monkeypatch) -> None:
    """上传响应必须自带留存结论：含残留准标识 → 到期直接销毁。

    用「姓名 + 精确随访日期」的真实组合：姓名（block）被删掉，
    随访日期（warn）留着——残留等级是 warn，不是 block。
    """
    import csv
    import io

    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("KUNAI_AUDIT_DIR", str(tmp_path / "audit"))
    c = TestClient(app)

    buf = io.StringIO()
    csv.writer(buf).writerows([["姓名", "age", "event", "随访日期"],
                               ["张三", 60, 1, "2024-03-05"],
                               ["李四", 55, 0, "2024-04-11"]])
    d = c.post("/api/workbench/upload",
               files={"file": ("mixed.csv", buf.getvalue().encode(), "text/csv")}).json()
    assert d["guard"]["level"] == "block"
    assert d["retention"]["residual_level"] == "warn"
    assert d["retention"]["purge_on_expiry"] is True

    buf2 = io.StringIO()
    csv.writer(buf2).writerows([["age", "event", "egfr"], [60, 1, 45.0], [55, 0, 88.0]])
    d2 = c.post("/api/workbench/upload",
                files={"file": ("clean.csv", buf2.getvalue().encode(), "text/csv")}).json()
    assert d2["retention"]["purge_on_expiry"] is False


def test_purges_api_reports_destruction(var) -> None:
    _audit("phi05", "warn")
    _write(var["uploads"] / "phi05.csv", days_old=20)
    analysis_artifacts.cleanup_expired()          # 触发一次真销毁 + purge 流水

    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).get("/api/cleanup/purges?limit=10")
    assert r.status_code == 200
    d = r.json()
    assert d["count"] >= 1
    row = d["rows"][0]
    assert row["file_id"] == "phi05"
    assert row["n_entries"] == 1
    assert "准标识" in row["reason"]
    assert row["ts"]


def test_purges_api_empty_is_not_error(var) -> None:
    """没有销毁记录时要返回空表，而不是 404——「没删过」是正常状态。"""
    from fastapi.testclient import TestClient

    from app.main import app

    d = TestClient(app).get("/api/cleanup/purges").json()
    assert d["ok"] is True and d["count"] == 0 and d["rows"] == []


def test_purges_limit_is_clamped(var) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/api/cleanup/purges?limit=0").status_code == 200
    assert TestClient(app).get("/api/cleanup/purges?limit=99999").status_code == 200
