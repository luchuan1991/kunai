"""图库示例数据全量回归：127 张工作台卡片逐一「选中本卡示例 → 直接出图」。

由来：示例下拉曾把 _data/demo 下 31 张表全列出来，柱状图卡片也能选到
manhattan_demo.csv，点运行必报「找不到列」。修完之后要能回答一句话——
**每张卡的第一项示例，选中就能出图**。这个脚本就是这句话的证据。

用法（仓库根或 webapp/ 下均可）：
    python webapp/scripts/audit_fig_demo.py [--only bar,box] [--timeout 180] [--prune]

加 ``--prune`` 时，跑完把这轮的任务记录与产物移进 ``var/_trash/audit_<时间>/``
（带 manifest，可搬回）。不加就留在「运行记录」里，方便点开看每张图。

退出码 0 表示全部出图成功；有失败时按卡片 id 逐条打印报错原文。
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBAPP))

from app import chart_catalog, gap_service  # noqa: E402
from app.api.caps import RunBody, run  # noqa: E402
from _audit_archive import archive_jobs  # noqa: E402  scripts/ 目录随脚本一起在 sys.path

RUNNING = {"running", "finishing", "queued"}


def cards() -> list[dict]:
    # 只看真正落到「左图右面板」工作台的卡片：工具页/拼图页不读示例下拉
    return [c for c in chart_catalog.CHARTS
            if c.get("ready") and not c.get("tool") and not c.get("no_data")]


def one(c: dict, timeout: float) -> tuple[str, str, str]:
    plan = chart_catalog.demo_plan(c["id"])
    if not plan["ref"]:
        return "skip", plan.get("note") or "无示例", ""
    params = dict(c.get("preset") or {})
    params.update(plan["fills"])
    try:
        r = run(RunBody(entry=c["entry"], params=params, data=plan["ref"]))
    except Exception as exc:  # noqa: BLE001  接口层就拒绝的也算失败
        return "failed", f"{type(exc).__name__}: {exc}", ""
    job = r.get("job") or {}
    jid = job.get("id") if isinstance(job, dict) else job
    deadline = time.time() + timeout
    while time.time() < deadline:
        j = gap_service.get_job(jid)
        if j.get("status") not in RUNNING:
            return ("ok" if j.get("status") == "succeeded" else "failed",
                    (j.get("error") or "")[:400], jid)
        time.sleep(1)
    return "failed", f"超时 {timeout:.0f}s", jid


def prune(job_ids: list[str]) -> None:
    """把这轮回归产生的任务记录与产物移进 var/_trash/（见 _audit_archive）。"""
    archive_jobs(job_ids, label="figdemo")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="逗号分隔的卡片 id，只跑这些")
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument("--prune", action="store_true",
                    help="跑完把这轮的任务记录与产物移进 var/_trash/（可搬回）")
    args = ap.parse_args()
    ids = [x.strip() for x in args.only.split(",") if x.strip()]
    todo = [c for c in cards() if not ids or c["id"] in ids]
    print(f"共 {len(todo)} 张卡，逐张用本卡示例出图…", flush=True)
    bad: list[tuple[str, str]] = []
    done: list[str] = []
    for i, c in enumerate(todo, 1):
        state, msg, jid = one(c, args.timeout)
        print(f"[{i:3d}/{len(todo)}] {state:<6} {c['id']:<22} {msg}", flush=True)
        if jid:
            done.append(jid)
        if state == "failed":
            bad.append((c["id"], msg))
    print("-" * 60)
    print(f"成功 {len(todo) - len(bad)}/{len(todo)}，失败 {len(bad)}")
    for cid, msg in bad:
        print(f"  失败 {cid}: {msg}")
    if args.prune and done:
        prune(done)
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
