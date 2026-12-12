# -*- coding: utf-8 -*-
"""核对「能用 R 的入口是否真的走了 R」。

只检查引擎标记不够：结果里必须出现 r:xxx 或 R 的说明，且不能出现
「已回退 Python」这类警告。跑法：

    .venv\\Scripts\\python.exe scripts\\verify_r_engines.py
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WB = ROOT / "webapp"
sys.path.insert(0, str(WB))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_tools_pipeline import get, post, serve  # noqa: E402

TARGETS = [
    "kunai_std.stats.survey:survey_regression",
    "kunai_std.stats.missing:impute_and_pool",
    "kunai_std.stats.competing:competing_risk",
    "kunai_std.stats.penalized:penalized_regression",
    "kunai_std.stats.r_advanced:r_cfa_ordinal",
]


def poll(job_id: str, timeout: float = 600.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = get(f"/api/caps/jobs/{job_id}")["job"]
        if j["status"] not in ("running", "queued"):
            return j
        time.sleep(1.0)
    raise TimeoutError(job_id)


def flatten_text(res: dict) -> str:
    parts = []
    for k in ("text", "notes", "warnings", "summary"):
        v = res.get(k)
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, list):
            parts.extend(str(x) for x in v)
    return " ".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8150)
    args = ap.parse_args()
    import audit_tools_pipeline as atp
    atp.BASE = f"http://127.0.0.1:{args.port}"

    srv = serve(args.port)
    try:
        cat = get("/api/caps/catalog")["caps"]
        by = {c["entry"]: c for c in cat}
        for entry in TARGETS:
            cap = by.get(entry)
            if not cap:
                print(f"{entry:<52} 目录里没有")
                continue
            ex = cap.get("example") or {}
            body = {"entry": entry, "params": dict(ex.get("params") or {})}
            if ex.get("data"):
                body["data"] = ex["data"]
            if ex.get("data2"):
                body["data2"] = ex["data2"]
            t0 = time.time()
            try:
                job = poll(post("/api/caps/run", body)["job"]["id"])
                res = job.get("result") or {}
                m = res.get("metrics") or {}
                txt = flatten_text(res) + " " + json.dumps(m, ensure_ascii=False)
                engine = m.get("engine") or m.get("engine_detail") or "(无 engine 字段)"
                fallback = "回退 Python" in txt or "未找到 Rscript" in txt
                eng0 = str(m.get("engine") or "")
                mark = "R" if (eng0.startswith("r") or "lavaan" in txt or "survey::" in txt
                               or "mice::" in txt or "cmprsk" in txt or "glmnet" in txt) else "PY"
                print(f"{entry:<52} {job['status']:<10} {mark:<2} "
                      f"{str(engine)[:60]:<60} fallback={fallback} {time.time() - t0:.1f}s")
                if fallback:
                    print("    ", txt[:260].replace("\n", " "))
            except Exception as exc:  # noqa: BLE001
                print(f"{entry:<52} ERROR {exc}")
    finally:
        srv.should_exit = True
        time.sleep(0.8)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
