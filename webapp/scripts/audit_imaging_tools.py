# -*- coding: utf-8 -*-
"""40 个影像工具端到端体检：同前端一样提交参数、轮询任务、核对产物。

输入全部来自 data/_derived/imaging（由 data/*.png 派生的合成体模），
因此不依赖真实病例，也不接触 PHI。
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WB = ROOT / "webapp"
sys.path.insert(0, str(WB))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_tools_pipeline import get, post, serve  # noqa: E402

D = ROOT / "data" / "_derived" / "imaging"
OUT_CSV = ROOT / "figures" / "tool_imaging_audit.csv"
OUT_JSON = WB / "var" / "tool_audit" / "imaging_jobs.json"


def ensure_modal() -> None:
    """多模态/多通道工具要求「每个子目录一个模态」，这里按同名样本摆两份。"""
    root = D / "modal"
    for tag, src in (("t1", D / "nii_feat_a"), ("t2", D / "nii_feat_b")):
        dst = root / tag
        if not dst.exists():
            shutil.copytree(src, dst)
    # mask 专用目录：ROI 类工具会把目录里每个文件都当 mask，
    # 混着原图会把 0-255 的灰度值误当标签（之前 split_roi 数出 200 个标签就是这个原因）。
    mdir = D / "nii_mask"
    if mdir.exists():
        shutil.rmtree(mdir)
    mdir.mkdir(parents=True, exist_ok=True)
    for i in range(1, 3):
        shutil.copy2(D / "nii" / f"mask_{i:02d}.nii.gz", mdir / f"img_{i:02d}.nii.gz")


def specs() -> list[dict]:
    from app.imaging_examples import specs as examples

    return examples(D / "_out")


def poll(job_id: str, timeout: float = 420.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        job = get(f"/api/tools/jobs/{job_id}")["job"]
        if job["status"] != "running":
            return job
        time.sleep(1.5)
    raise TimeoutError(f"任务 {job_id} 超过 {timeout:.0f}s 未结束")


def count_outputs(params: dict) -> int:
    for key in ("output_dir",):
        v = params.get(key)
        if v and Path(v).exists():
            return len([p for p in Path(v).rglob("*") if p.is_file()])
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8131)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    import audit_tools_pipeline as atp
    atp.BASE = base

    ensure_modal()
    # 每次全量跑前清空产物：同名输出存在时工具会走 skip 分支，
    # 上一轮的产物会让这一轮看起来「成功但 0 产物」。
    out_root = D / "_out"
    if out_root.exists():
        shutil.rmtree(out_root, ignore_errors=True)
    items = specs()
    if args.only:
        keep = {x.strip() for x in args.only.split(",") if x.strip()}
        items = [x for x in items if x["id"] in keep]

    srv = serve(args.port)
    rows = []
    try:
        for k, it in enumerate(items, 1):
            t0 = time.time()
            try:
                r = post("/api/tools/run", {"tool": it["id"], "params": it["params"]})
                job = poll(r["job"]["id"])
                status = {"done": "ok", "skip": "skip", "fail": "failed"}.get(
                    job["status"], job["status"])
                rows.append({"id": it["id"], "status": status,
                             "seconds": round(time.time() - t0, 1),
                             "metrics": job.get("metrics") or {},
                             "outputs": count_outputs(it["params"]),
                             "error": (job.get("error") or "")[:400]})
                print(f"[{k:>2}/{len(items)}] {it['id']:<30} {status:<7} "
                      f"{time.time() - t0:>6.1f}s out={count_outputs(it['params'])} "
                      f"{json.dumps(job.get('metrics') or {}, ensure_ascii=False)[:90]}",
                      flush=True)
                if status != "ok":
                    print("      ", (job.get("error") or job.get("trace", ""))[:400], flush=True)
            except Exception as exc:  # noqa: BLE001
                rows.append({"id": it["id"], "status": "failed",
                             "seconds": round(time.time() - t0, 1), "metrics": {},
                             "outputs": 0, "error": f"{type(exc).__name__}: {exc}"[:400]})
                print(f"[{k:>2}/{len(items)}] {it['id']:<30} failed  {exc}"[:240], flush=True)
    finally:
        srv.should_exit = True
        time.sleep(0.8)

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "status", "秒", "产物数", "关键指标", "错误"])
        for r in rows:
            w.writerow([r["id"], r["status"], r["seconds"], r["outputs"],
                        json.dumps(r["metrics"], ensure_ascii=False), r["error"]])
    ok = sum(1 for r in rows if r["status"] == "ok")
    print(f"\n合计 {len(rows)}，通过 {ok}，失败/跳过 {len(rows) - ok}")
    print("台账：", OUT_CSV)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
