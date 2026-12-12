# -*- coding: utf-8 -*-
"""临床统计全量回归（进程内版，不依赖 HTTP 服务）。

为什么另有一个版本：``audit_stats_caps.py`` 走真实 HTTP，能连前端契约一起验；
但开发机上服务进程常被反复重启（端口占用、并行会话），跑到一半就断。
这个版本直接调 ``gap_service.start_job``（与 `/api/caps/run` 同一条路径：
同样的 coerce、同样的驱动子进程、同样的产物解析），只是不经过网络，
适合在 CI 或本地一把跑完。

用法：python webapp/scripts/audit_stats_inproc.py [--conc 3] [--only a,b]
输出：webapp/var/stats_audit_inproc.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBAPP))
sys.path.insert(0, str(WEBAPP.parent))

from app import cap_catalog, gap_service  # noqa: E402

OUT = WEBAPP / "var" / "stats_audit_inproc.csv"


def run_one(cap: dict) -> list:
    entry = cap["entry"]
    ex = cap.get("example") or {}
    params = dict(ex.get("params") or {})
    if ex.get("data"):
        params["__data__"] = str((WEBAPP.parent / ex["data"]).resolve())
    if ex.get("data2"):
        params["__data2__"] = str((WEBAPP.parent / ex["data2"]).resolve())
    t0 = time.time()
    last = None
    # 开发机上并行会话会批量结束 python 进程 / 重启服务，任务偶尔被 TerminateProcess
    # （退出码 4294967295）或被标成"服务重启"。这类不算方法失败，串行重试即可。
    for attempt in range(3):
        try:
            job = gap_service.start_job(entry, params, kind="cap")
        except Exception as exc:  # noqa: BLE001
            return [entry, cap.get("desc", ""), "submit_failed", 0, 0, 0,
                    f"{type(exc).__name__}: {exc}"[:300]]
        jid = job["id"]
        while True:
            time.sleep(0.8)
            d = gap_service.get_job(jid)
            if d.get("status") not in ("running", "queued", "finishing"):
                break
            if time.time() - t0 > 900:
                return [entry, cap.get("desc", ""), "timeout", 0, 0, 900, "超过 900s"]
        res = d.get("result") or {}
        figs = len(res.get("figures") or [])
        tabs = len(res.get("tables") or {})
        err = str(d.get("error") or "")
        status = d.get("status")
        if not err and status != "succeeded":
            err = "; ".join((res.get("warnings") or [])[:2]) or "未知错误"
        last = [entry, cap.get("desc", ""), status, figs, tabs,
                round(time.time() - t0, 1), err[:300]]
        transient = ("4294967295" in err or "服务重启" in err or status == "unknown")
        if status == "succeeded" or not transient or attempt == 2:
            return last
        time.sleep(3 + 2 * attempt)
    return last


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conc", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--part", type=int, default=0, help="只跑第 N 段（从 1 开始）")
    ap.add_argument("--of", type=int, default=1, help="共分几段")
    args = ap.parse_args()

    caps = [c for c in cap_catalog.catalog()["caps"] if c.get("line") == "stats"]
    if args.only:
        want = {x.strip() for x in args.only.split(",") if x.strip()}
        caps = [c for c in caps if c["entry"] in want or c["entry"].split(":")[-1] in want]
    if args.part and args.of > 1:
        # 长任务分段：开发机上后台任务会被会话回收，一次跑太久容易被截断
        size = -(-len(caps) // args.of)
        caps = caps[(args.part - 1) * size: args.part * size]
    print(f"待跑 {len(caps)} 个入口，并发 {args.conc}", flush=True)

    rows = []
    with open(OUT, "w", newline="", encoding="utf-8-sig") as fh, \
            ThreadPoolExecutor(max_workers=args.conc) as pool:
        w = csv.writer(fh)
        w.writerow(["entry", "name", "status", "n_fig", "n_tab", "elapsed", "error"])
        for i, row in enumerate(pool.map(run_one, caps), 1):
            rows.append(row)
            w.writerow(row)
            fh.flush()
            flag = "OK " if row[2] == "succeeded" else "FAIL"
            print(f"[{i:03d}/{len(caps)}] {flag} {row[0].split(':')[-1]:26s} "
                  f"图{row[3]} 表{row[4]} {row[5]}s {row[6][:100]}", flush=True)

    bad = [r for r in rows if r[2] != "succeeded"]
    print(f"\n完成：成功 {len(rows) - len(bad)} / {len(rows)}")
    for r in bad:
        print(f"  - {r[0]} [{r[2]}] {r[6][:200]}")
    print(f"明细：{OUT}")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
