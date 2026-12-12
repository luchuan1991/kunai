"""存储清理 API 契约测试：预览 → 执行 → 恢复 → 配置。

跑法::

    cd webapp && python tests/test_cleanup_api.py

在临时 var 目录上跑，不碰真实数据。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBAPP))

TMP = Path(tempfile.mkdtemp(prefix="kunai-cln-api-"))
os.environ["KUNAI_VAR_DIR"] = str(TMP)
os.environ["KUNAI_CLEANUP_DISABLE"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSED
    if cond:
        PASSED += 1
        print(f"✓ {name}" + (f"（{detail}）" if detail else ""))
    else:
        FAILED.append(name)
        print(f"✗ {name} {detail}")


def seed() -> None:
    ts = time.time() - 40 * 86400

    def touch(rel: str, size: int) -> None:
        p = TMP / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"z" * size)
        os.utime(p, (ts, ts))

    touch("edge_old/a.bin", 4096)
    touch("go/b.log", 1024)
    touch("db/kunai.sqlite3", 8192)
    touch("uploads/keep.csv", 2048)


def _admin_headers() -> dict:
    """清理接口（preview/run/restore/config）挂了 admin_guard：在临时库里建一个管理员会话。

    不走 /api/account/register：注册策略默认关闭，且与本脚本要测的东西无关。
    """
    from app import accounts

    accounts.ACCOUNTS_DIR = TMP / "accounts"
    accounts.DB_PATH = TMP / "accounts" / "account.db"
    accounts._PHONE_SALT = None
    accounts.init_db()
    user = accounts.create_user("13900009999", "清理测试管理员", "kunai123", "")
    accounts.set_role(user["id"], "admin")
    return {"Authorization": "Bearer " + accounts.issue_session(user["id"], "test")}


def main() -> int:
    seed()
    c = TestClient(app, headers=_admin_headers())

    r = c.get("/api/cleanup/status")
    data = r.json()
    check("状态可读", r.status_code == 200 and data.get("ok"))
    check("返回六个目标", len(data.get("targets", [])) == 6, str(len(data.get("targets", []))))
    check("保护目录已声明", "db" in data.get("protected", []), ",".join(data.get("protected", [])))
    check("体积统计非零", data["overview"]["var_kb"] > 0, f"{data['overview']['var_kb']} KB")

    r = c.post("/api/cleanup/preview")
    prev = r.json()
    check("预览可用", r.status_code == 200 and prev["count"] > 0, f"{prev['count']} 项")
    rels = [i["rel"] for i in prev["items"]]
    check("预览含调试产物", any(x.startswith("edge_old") for x in rels), ",".join(rels[:4]))
    check("预览不含数据库", not any(x.startswith("db") for x in rels))
    check("预览不含上传", not any(x.startswith("uploads") for x in rels))

    r = c.post("/api/cleanup/run", json={"confirm": False})
    check("无确认被拒", r.status_code == 400, r.json().get("detail", "")[:30])

    r = c.post("/api/cleanup/run", json={"confirm": True})
    report = r.json().get("report", {})
    check("执行成功", r.status_code == 200 and report.get("moved", 0) > 0,
          f"移动 {report.get('moved')} 项")
    check("原目录已移走", not (TMP / "edge_old").exists())
    check("数据库仍在", (TMP / "db/kunai.sqlite3").exists())

    r = c.get("/api/cleanup/trash")
    batches = r.json().get("items", [])
    check("回收站有一批", len(batches) == 1, batches[0]["run_id"] if batches else "")
    run_id = batches[0]["run_id"] if batches else ""

    r = c.get("/api/cleanup/history?limit=5")
    hist = r.json().get("items", [])
    check("执行日志已写入", len(hist) >= 1, f"{len(hist)} 条")

    if run_id:
        r = c.post(f"/api/cleanup/restore/{run_id}")
        res = r.json()
        check("恢复成功", r.status_code == 200 and res.get("restored", 0) > 0,
              f"恢复 {res.get('restored')} 项")
        check("文件回到原位", (TMP / "edge_old/a.bin").exists())

    r = c.post("/api/cleanup/restore/..%2Fetc")
    check("非法批次被拒", r.status_code in (400, 404), f"HTTP {r.status_code}")

    r = c.put("/api/cleanup/config", json={
        "enabled": False, "interval_hours": 12, "trash_keep_days": 20,
        "exclude": ["uploads/*.csv"],
        "targets": {"uploads": {"enabled": True, "keep_days": 3}},
    })
    cfg = r.json().get("config", {})
    check("配置保存", r.status_code == 200 and cfg.get("enabled") is False)
    check("周期已改", cfg.get("interval_hours") == 12, str(cfg.get("interval_hours")))
    check("排除规则已存", cfg.get("exclude") == ["uploads/*.csv"], str(cfg.get("exclude")))
    check("上传保留期被夹住", cfg["targets"]["uploads"]["keep_days"] >= 7,
          str(cfg["targets"]["uploads"]["keep_days"]))

    r = c.get("/api/cleanup/status")
    check("停用后下次执行时间为 0", r.json().get("next_run_at") == 0)

    print(f"\n{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        print("失败项：" + "、".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
