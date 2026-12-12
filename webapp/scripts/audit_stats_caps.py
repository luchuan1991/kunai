# -*- coding: utf-8 -*-
"""临床统计全量回归：逐个跑通 91 个入口的内置示例。

做法与 ``audit_cards.py`` 一致，但针对临床统计：
1. 从 ``/api/caps/catalog`` 取 ``line == "stats"`` 的入口，用其 ``example``
   （示例数据 + 默认参数）直接提交 /api/caps/run；
2. 并发 4 路轮询任务，记录状态、图表数、表格数、耗时与报错原文；
3. 结果写 ``var/stats_audit.csv``，并在终端打印失败清单，便于逐条修。

为什么不在进程内直接调函数：网页端的坑大多在"参数绑定/类型纠偏/产物解析"
这一段，绕过 HTTP 就测不到。必须走真实链路。

用法：python webapp/scripts/audit_stats_caps.py [--only entry1,entry2] [--conc 4]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = os.getenv("KUNAI_AUDIT_BASE", "http://127.0.0.1:8000")
OUT = Path(__file__).resolve().parents[1] / "var" / "stats_audit.csv"


def _req(path: str, body: dict | None = None, timeout: int = 60):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        return json.load(r)


def get(path: str, timeout: int = 60):
    return _req(path, None, timeout)


def post(path: str, body: dict, timeout: int = 60):
    return _req(path, body, timeout)


def submit(cap: dict) -> tuple[str, str | None, str]:
    """提交一个示例任务；返回 (entry, job_id, 提交阶段错误)。"""
    entry = cap["entry"]
    ex = cap.get("example") or {}
    body = {"entry": entry, "params": ex.get("params") or {}}
    if ex.get("data"):
        body["data"] = ex["data"]
    if ex.get("data2"):
        body["data2"] = ex["data2"]
    try:
        d = post("/api/caps/run", body)
        return entry, d["job"]["id"], ""
    except Exception as exc:  # noqa: BLE001
        detail = ""
        if hasattr(exc, "read"):
            try:
                detail = exc.read().decode("utf-8", "ignore")[:300]
            except Exception:  # noqa: BLE001
                detail = ""
        return entry, None, f"{type(exc).__name__}: {exc} {detail}".strip()


def wait(job_id: str, timeout: float = 600) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = get(f"/api/caps/jobs/{job_id}")["job"]
        if d.get("status") not in ("running", "queued", "finishing"):
            return d
        time.sleep(1.0)
    return {"status": "timeout", "error": f"超过 {timeout:.0f}s 未结束"}


def summarize(job: dict) -> tuple[int, int, str]:
    res = job.get("result") or {}
    figs = res.get("figures") or []
    tables = res.get("tables") or {}
    err = job.get("error") or ""
    if not err and job.get("status") != "succeeded":
        err = "; ".join((res.get("warnings") or [])[:2]) or "未知错误"
    return len(figs), len(tables), str(err)[:400]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="只跑这些 entry（逗号分隔，支持冒号后的短名）")
    ap.add_argument("--conc", type=int, default=4)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--prune", action="store_true",
                    help="跑完把这轮的任务记录与产物移进 var/_trash/（可搬回）")
    args = ap.parse_args()

    caps = [c for c in get("/api/caps/catalog")["caps"] if c.get("line") == "stats"]
    if args.only:
        want = {x.strip() for x in args.only.split(",") if x.strip()}
        caps = [c for c in caps if c["entry"] in want or c["entry"].split(":")[-1] in want]
    print(f"待跑 {len(caps)} 个临床统计入口，并发 {args.conc}", flush=True)

    rows: list[list] = []
    out = Path(args.out)
    with ThreadPoolExecutor(max_workers=args.conc) as pool, \
            open(out, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(["entry", "name", "status", "n_fig", "n_tab", "elapsed", "error", "job"])

        def _attempt(cap: dict):
            entry, job_id, err = submit(cap)
            t0 = time.time()
            if not job_id:
                return [entry, cap.get("desc", ""), "submit_failed", 0, 0, 0, err, ""]
            job = wait(job_id)
            figs, tabs, jerr = summarize(job)
            return [entry, cap.get("desc", ""), job.get("status"), figs, tabs,
                    round(time.time() - t0, 1), jerr, job_id]

        def run_one(cap: dict):
            row = _attempt(cap)
            # Windows 上任务进程偶发以 -1 (4294967295) 退出（杀软/并发抢占），
            # 不是数值错误；原样重试一次，避免把偶发当成回归。
            if row[2] != "succeeded" and "4294967295" in str(row[6]):
                time.sleep(2.0)
                row2 = _attempt(cap)
                if row2[2] == "succeeded":
                    row2[5] = round(float(row2[5]) + float(row[5]), 1)
                    row2[7] = row2[7] or row[7]      # 重试成功后归档的是新 id
                    return row2
                return row2
            return row

        futures = [pool.submit(run_one, c) for c in caps]
        for i, fut in enumerate(futures, 1):
            row = fut.result()
            rows.append(row)
            writer.writerow(row)
            fh.flush()
            flag = "OK " if row[2] == "succeeded" else "FAIL"
            print(f"[{i:03d}/{len(caps)}] {flag} {row[0].split(':')[-1]:24s} "
                  f"图{row[3]} 表{row[4]} {row[5]}s {row[6][:110]}", flush=True)

    ok = [r for r in rows if r[2] == "succeeded"]
    print(f"\n完成：成功 {len(ok)} / {len(rows)}", flush=True)
    bad = [r for r in rows if r[2] != "succeeded"]
    if bad:
        print("失败清单：")
        for r in bad:
            print(f"  - {r[0]}  [{r[2]}]  {r[6][:180]}")
    print(f"明细：{out}")
    if args.prune:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from _audit_archive import archive_jobs
        archive_jobs([r[7] for r in rows if len(r) > 7 and r[7]], label="statsaudit")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
