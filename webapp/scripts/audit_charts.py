# -*- coding: utf-8 -*-
"""作图卡片全量复核：每张卡的示例数据 → /api/caps/run → 产物数。

与旧版 `audit_cards.py` 的区别：
1. 服务在本进程起，不依赖常驻 8000；
2. 并发 3，不再每批等 40 秒；
3. 对 Windows 偶发退出码 -1 自动重试一次；
4. 记录每张卡实际用的示例文件，便于复核「缺列」是否真的补齐。

用法：.venv\\Scripts\\python.exe scripts\\audit_charts.py [--only id1,id2]
输出：figures/chart_audit_20261127.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WB = ROOT / "webapp"
sys.path.insert(0, str(WB))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_tools_pipeline import get, post, serve  # noqa: E402

OUT = ROOT / "figures" / "chart_audit_20261127.csv"


def demo_path(chart: dict) -> str | None:
    """按 demo → demo_file → clinic 的顺序找示例数据。"""
    demo = chart.get("demo") or {}
    for key in ("data", "file"):
        v = demo.get(key)
        if isinstance(v, str) and v:
            return v
    name = chart.get("demo_file") or "clinic"
    for cand in (f"_data/demo/{name}_demo.csv", f"_data/demo/{name}.csv"):
        if (ROOT / cand).exists():
            return cand
    return "_data/demo/clinic.csv" if (ROOT / "_data/demo/clinic.csv").exists() else None


def poll(job_id: str, timeout: float = 300.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = get(f"/api/caps/jobs/{job_id}")["job"]
        if j.get("status") not in ("running", "queued", "finishing"):
            return j
        time.sleep(0.8)
    return {"status": "timeout", "error": f">{timeout:.0f}s"}


def attempt(chart: dict) -> dict:
    data = demo_path(chart)
    params = {**(chart.get("preset") or {}), **(chart.get("demo") or {})}
    params.pop("data", None)
    params.pop("file", None)
    body = {"entry": chart["entry"], "params": params}
    if data:
        body["data"] = data
    t0 = time.time()
    try:
        job = poll(post("/api/caps/run", body)["job"]["id"])
        res = job.get("result") or {}
        figs = len(res.get("figures") or [])
        tabs = len(res.get("tables") or {})
        err = (job.get("error") or "").strip()
        if not err and job.get("status") != "succeeded":
            err = "; ".join((res.get("warnings") or [])[:2]) or "未知错误"
        return {"id": chart["id"], "name": chart["name"], "entry": chart["entry"],
                "data": data or "", "status": job.get("status") or "",
                "figures": figs, "tables": tabs, "seconds": round(time.time() - t0, 1),
                "error": str(err)[:300]}
    except Exception as exc:  # noqa: BLE001
        return {"id": chart["id"], "name": chart["name"], "entry": chart["entry"],
                "data": data or "", "status": "submit_failed", "figures": 0,
                "tables": 0, "seconds": round(time.time() - t0, 1),
                "error": f"{type(exc).__name__}: {exc}"[:300]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8195)
    ap.add_argument("--only", default="")
    ap.add_argument("--conc", type=int, default=3)
    args = ap.parse_args()
    import audit_tools_pipeline as atp
    atp.BASE = f"http://127.0.0.1:{args.port}"

    srv = serve(args.port)
    try:
        charts = [c for c in get("/api/charts/catalog")["charts"]
                  if not c.get("tool") and not c.get("no_data")
                  and c.get("ready") is not False and c.get("entry")]
        if args.only:
            keep = {x.strip() for x in args.only.split(",") if x.strip()}
            charts = [c for c in charts if c["id"] in keep]
        print(f"待跑 {len(charts)} 张作图卡，并发 {args.conc}", flush=True)

        rows: list[dict] = []
        with ThreadPoolExecutor(max_workers=args.conc) as pool:
            futs = {pool.submit(attempt, c): c for c in charts}
            for k, (fut, c) in enumerate(futs.items(), 1):
                r = fut.result()
                if r["status"] != "succeeded" and "4294967295" in r["error"]:
                    time.sleep(2.0)
                    r2 = attempt(c)
                    if r2["status"] == "succeeded":
                        r2["seconds"] = round(r["seconds"] + r2["seconds"], 1)
                        r = r2
                rows.append(r)
                print(f"[{k:03d}/{len(charts)}] {r['id']:<20} {r['status']:<10} "
                      f"图{r['figures']:<2} 表{r['tables']:<2} {r['seconds']:>5}s "
                      f"{r['error'][:70]}", flush=True)
    finally:
        srv.should_exit = True
        time.sleep(0.8)

    rows.sort(key=lambda x: x["id"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    ok = [r for r in rows if r["status"] == "succeeded" and (r["figures"] or r["tables"])]
    print(f"\n完成：成功 {len(ok)} / {len(rows)}")
    bad = [r for r in rows if r not in ok]
    for r in bad:
        print(f"  - {r['id']} [{r['status']}] {r['error'][:160]}")
    print("台账：", OUT)
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
