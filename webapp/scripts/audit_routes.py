# -*- coding: utf-8 -*-
"""全站路由冒烟：每页渲染出非空 #view，且没有「找不到 / 未定义」这类硬错误。

为什么用 DOM 而不是截图：截图无法逐页比对，而「页面有没有内容、有没有报错」
可以直接判定；加上 --virtual-time-budget 让异步目录请求有时间落地。
"""
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WB = ROOT / "webapp"
sys.path.insert(0, str(WB))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_tools_pipeline import serve  # noqa: E402

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
OUT = ROOT / "figures" / "route_smoke_20261127.csv"

ROUTES = [
    "", "stats", "tools", "figures", "figures/commands", "papers", "datasets",
    "ml", "figlab", "net", "omics", "causal", "rad-mech", "cfd", "md-bind",
    "mr", "sample-size", "figspec", "uncertainty", "fairness",
    "docking", "admet", "enrich", "ppi", "formula", "virtual-ko", "scrna",
    "disease-target", "absorbed", "drug-target", "consilia", "pbpk",
    "target-calc", "database", "formula-db", "cases", "projects", "assistant",
    "planner", "gaps", "code", "jobs", "table", "studio",
    "microbiome", "tumor", "sc", "tr", "om",
]

BAD = ("找不到", "未定义", "Cannot read", "is not a function", "Uncaught",
       "Internal Server Error", "加载失败")


def dump(url: str) -> str:
    try:
        r = subprocess.run(
            [EDGE, "--headless=new", "--disable-gpu", "--virtual-time-budget=6000",
             "--dump-dom", url], capture_output=True, timeout=60)
        return r.stdout.decode("utf-8", errors="ignore")
    except Exception as exc:  # noqa: BLE001
        return f"__FAIL__{exc}"


def judge(html: str) -> tuple[str, str]:
    if html.startswith("__FAIL__"):
        return "dump_failed", html[:100]
    i = html.find('id="view"')
    if i < 0:
        return "no_view", ""
    view = html[i:]
    if len(view) < 400:
        return "empty", f"len={len(view)}"
    hit = next((b for b in BAD if b in view), None)
    if hit:
        return "error_text", hit
    return "ok", f"len={len(view)}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8200)
    args = ap.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    srv = serve(args.port)
    rows = []
    try:
        for k, route in enumerate(ROUTES, 1):
            t0 = time.time()
            html = dump(f"{base}/#/{route}" if route else f"{base}/")
            state, note = judge(html)
            rows.append({"route": route or "(home)", "state": state, "note": note,
                         "seconds": round(time.time() - t0, 1)})
            print(f"[{k:02d}/{len(ROUTES)}] {route or '(home)':<18} {state:<12} {note}",
                  flush=True)
    finally:
        srv.should_exit = True
        time.sleep(0.8)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["route", "state", "note", "seconds"])
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    print("汇总：", dict(Counter(r["state"] for r in rows)))
    print("台账：", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
