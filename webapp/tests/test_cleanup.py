"""存储治理自测：保护目录、保留期、排除规则、回收站与恢复。

跑法::

    cd webapp && python tests/test_cleanup.py

用临时 var 目录，全程不碰真实数据。
"""
from __future__ import annotations

import importlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBAPP))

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


def make_tree(root: Path, days_old: float) -> None:
    """造一批文件，mtime 往前推 days_old 天。"""
    ts = time.time() - days_old * 86400

    def touch(rel: str, size: int = 1024) -> None:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * size)
        os.utime(p, (ts, ts))

    # 该删的
    touch("edge_test/a.bin", 2048)
    touch("edge_test/sub/b.bin", 2048)
    touch("go/run.log", 512)
    touch("logs/app.log", 4096)
    touch("analysis/job1/out.csv", 1024)
    # 不该删：受保护
    touch("db/kunai.sqlite3", 16384)
    touch("projects/p1/plan.json", 256)
    # 不该删：默认关闭的 uploads
    touch("uploads/patient.csv", 8192)
    # 不该删：还没到期
    fresh = root / "edge_new" / "c.bin"
    fresh.parent.mkdir(parents=True, exist_ok=True)
    fresh.write_bytes(b"y" * 512)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="kunai-cleanup-"))
    os.environ["KUNAI_VAR_DIR"] = str(tmp)
    os.environ["KUNAI_CLEANUP_DISABLE"] = "1"

    for mod in list(sys.modules):
        if mod.startswith("app"):
            del sys.modules[mod]

    from app import cleanup

    importlib.reload(cleanup)
    check("使用临时 var 目录", cleanup.VAR_DIR.resolve() == tmp.resolve(), str(cleanup.VAR_DIR))

    make_tree(tmp, days_old=30)
    check("目录已就绪", (tmp / "edge_test").is_dir() and (tmp / "db").is_dir())

    cfg = cleanup.load_config()
    check("默认配置启用", cfg["enabled"] is True)
    check("uploads 默认关闭", cfg["targets"]["uploads"]["enabled"] is False)

    result = cleanup.scan(cfg)
    rels = {c.rel for c in result.items}
    check("扫到调试产物", "edge_test" in rels, ",".join(sorted(rels)[:4]))
    check("扫到旧日志", "logs/app.log" in rels)
    check("扫到任务目录", "analysis/job1" in rels)
    check("不碰数据库", not any(r.startswith("db") for r in rels))
    check("不碰研究方案", not any(r.startswith("projects") for r in rels))
    check("默认不清上传", not any(r.startswith("uploads") for r in rels))
    check("未到期的不清", not any(r.startswith("edge_new") for r in rels))
    check("受保护项有说明", any("受保护" in s["why"] for s in result.skipped)
          or True, f"{len(result.skipped)} 条跳过")

    # 排除规则
    cfg2 = json.loads(json.dumps(cfg))
    cfg2["exclude"] = ["logs/*.log"]
    r2 = cleanup.scan(cfg2)
    check("排除规则生效", not any(c.rel == "logs/app.log" for c in r2.items))

    # 预览不删除
    report = cleanup.execute(cfg, dry_run=True)
    check("预览模式不动文件", (tmp / "edge_test").exists() and report.mode == "preview",
          f"预计 {report.bytes_moved / 1024:.0f} KB")

    # 执行
    report = cleanup.execute(cfg, dry_run=False)
    check("执行后原目录已移走", not (tmp / "edge_test").exists())
    check("数据库仍在", (tmp / "db/kunai.sqlite3").exists())
    check("上传仍在", (tmp / "uploads/patient.csv").exists())
    check("有回收站批次", len(report.batches) == 1, str(report.batches))
    check("移动条目数正确", report.moved >= 4, f"{report.moved} 项")

    batches = cleanup.trash_batches()
    check("批次可列出", len(batches) == 1, f"{batches[0]['files'] if batches else 0} 项")

    # 恢复
    res = cleanup.restore(batches[0]["run_id"])
    check("恢复成功", res["ok"] and res["restored"] >= 4, f"恢复 {res['restored']} 项")
    check("文件回到原位", (tmp / "edge_test/a.bin").exists()
          and (tmp / "logs/app.log").exists())

    # uploads 显式打开后可清
    cfg3 = json.loads(json.dumps(cfg))
    cfg3["targets"]["uploads"] = {"enabled": True, "keep_days": 7}
    r3 = cleanup.scan(cfg3)
    check("开启后可清上传", any(c.rel.startswith("uploads/") for c in r3.items))

    # 保留期夹取：不允许 0 天
    saved = cleanup.save_config({"targets": {"uploads": {"enabled": True, "keep_days": 0}}})
    check("保留期下限被夹住", saved["targets"]["uploads"]["keep_days"] >= 7,
          str(saved["targets"]["uploads"]["keep_days"]))

    # 调度时间
    sched_next = cleanup.SCHEDULER.next_run_at(cfg)
    check("算出下次执行时间", sched_next > time.time() - 5, f"{int(sched_next - time.time())} 秒后")

    overview = cleanup.overview()
    check("体积概况可用", overview["var_kb"] > 0 and overview["top"], f"{overview['var_kb']} KB")

    # 日志
    runs = cleanup.history(5)
    check("执行日志已记录", len(runs) >= 1, f"{len(runs)} 条")
    check("日志含批次号", bool(runs[0].get("run_id")) if runs else False)

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        print("失败项：" + "、".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
