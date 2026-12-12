"""逐个真跑上游自测块，给出"这 82 个到底能不能用"的实测清单。

为什么要真跑
------------
"迁移完成"最容易注水：文件在、import 通，但一前向就形状错或依赖缺。本脚本对每个模块
**起独立进程**执行其 `if __name__ == '__main__'` 自测块（这是上游作者自己写的用例，
输入形状与构造参数都是官方的），PASS/FAIL 全是实测，不做推断。

跑法::

    python -m kunai_std.dl.pnp.zoo._check                 # 全部 82 个
    python -m kunai_std.dl.pnp.zoo._check --series attention
    python -m kunai_std.dl.pnp.zoo._check --jobs 4        # 并行（本机 4 核以上再用）

产物：``kunai_std/dl/pnp/zoo/_check_report.csv``（可贴进论文附录或给同事看）。
"""
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import SERIES, ZOO

REPO = Path(__file__).resolve().parents[4]
REPORT = Path(__file__).resolve().parent / "_check_report.csv"


def _run_one(key: str, spec: dict, timeout: int) -> dict:
    mod = spec["module"]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", mod],
            cwd=str(REPO), capture_output=True, text=True, timeout=timeout,
        )
        rc, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        rc, out, err = -9, "", f"超时（>{timeout}s）"
    dt = time.perf_counter() - t0

    tail = ""
    for line in (out or "").strip().splitlines()[::-1]:
        if line.strip():
            tail = line.strip()[:80]
            break
    if rc == 0:
        status = "PASS"
    elif "ModuleNotFoundError" in err:
        miss = [ln.split("No module named")[-1].strip().strip("'\"") for ln in err.splitlines()
                if "No module named" in ln]
        status = f"FAIL 缺依赖 {miss[0] if miss else '?'}"
    else:
        last = [ln for ln in err.strip().splitlines() if ln.strip()]
        status = f"FAIL {last[-1][:70] if last else '未知错误'}"
    return {
        "key": key, "系列": SERIES.get(spec["series"], spec["series"]),
        "主类": spec["cls"] or "（函数式）", "依赖": ",".join(spec["needs"]) or "torch",
        "自测块": "有" if spec["has_selftest"] else "无",
        "状态": status, "输出末行": tail, "耗时s": round(dt, 1),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="逐模块实测上游自测块")
    ap.add_argument("--series", default=None, help="只跑某个系列：attention/backbone/conv/mlp/rep")
    ap.add_argument("--jobs", type=int, default=1, help="并行进程数（默认 1，稳妥）")
    ap.add_argument("--timeout", type=int, default=180, help="单个模块超时（秒）")
    args = ap.parse_args(argv)

    items = [(k, v) for k, v in ZOO.items() if not args.series or v["series"] == args.series]
    print(f"待测 {len(items)} 个模块（jobs={args.jobs}, timeout={args.timeout}s）\n")

    rows: list[dict] = []
    if args.jobs > 1:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            futs = [pool.submit(_run_one, k, v, args.timeout) for k, v in items]
            for f in futs:
                r = f.result()
                rows.append(r)
                print(f"{r['状态'][:34]:<36}{r['key']}")
    else:
        for k, v in items:
            r = _run_one(k, v, args.timeout)
            rows.append(r)
            print(f"{r['状态'][:34]:<36}{r['key']}")

    with REPORT.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    ok = sum(1 for r in rows if r["状态"] == "PASS")
    print("\n" + "-" * 70)
    print(f"PASS {ok} / {len(rows)}；报告：{REPORT.relative_to(REPO)}")
    if ok < len(rows):
        print("\n未通过清单：")
        for r in rows:
            if r["状态"] != "PASS":
                print(f"  {r['key']:<34} {r['状态']}")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
