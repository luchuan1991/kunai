"""回归脚本的收尾件：把这轮跑出来的任务记录与产物移进 var/_trash/。

为什么需要它：一次全量回归会往「运行记录」里塞上百条，盖住用户自己跑的结果。
移走而不是删掉 —— manifest 里记着每条的 run_dir，要复看时按清单搬回来即可。

调用方：``audit_fig_demo.py --prune``、``audit_stats_caps.py --prune``。
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
JOBS_DIR = WEBAPP / "var" / "gap_jobs"


def archive_jobs(job_ids: list[str], label: str = "audit") -> Path | None:
    """按任务 id 归档；返回归档目录（没有可归档的返回 None）。"""
    ids = [j for j in dict.fromkeys(job_ids) if j and (JOBS_DIR / j).is_dir()]
    if not ids:
        return None
    trash = WEBAPP / "var" / "_trash" / f"{label}_{time.strftime('%Y%m%d_%H%M')}"
    (trash / "jobs").mkdir(parents=True, exist_ok=True)
    (trash / "runs").mkdir(parents=True, exist_ok=True)
    moved = []
    for jid in ids:
        src = JOBS_DIR / jid
        run_dir = None
        try:
            run_dir = json.loads((src / "job.json").read_text(encoding="utf-8")).get("run_dir")
        except (OSError, ValueError):
            pass
        dest_run = ""
        if run_dir and Path(run_dir).exists():
            dest = trash / "runs" / Path(run_dir).name
            shutil.move(str(run_dir), str(dest))
            dest_run = str(dest)
        shutil.move(str(src), str(trash / "jobs" / jid))
        moved.append({"job": jid, "run_dir": dest_run})
    (trash / "manifest.json").write_text(
        json.dumps(moved, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已归档 {len(moved)} 条运行记录到 {trash}", flush=True)
    return trash


def jobs_since(ts: float) -> list[str]:
    """按创建时间找任务 id：给没记 id 的老脚本补一次收尾用。"""
    out = []
    for d in JOBS_DIR.iterdir():
        f = d / "job.json"
        if not f.exists():
            continue
        try:
            if (json.loads(f.read_text(encoding="utf-8")).get("created") or 0) >= ts:
                out.append(d.name)
        except (OSError, ValueError):
            continue
    return sorted(out)
