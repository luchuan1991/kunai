# -*- coding: utf-8 -*-
"""24 张分析卡片的页面级体检：路由能否打开、表单是否渲染、有没有报错文案。

只用 DOM 判定（Edge --dump-dom），不做截图比对：截图无法逐张复核，
而「有没有 input / button / 结果容器」「有没有异常文案」可以直接程序判定。
"""
from __future__ import annotations

import argparse
import csv
import re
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
OUT = ROOT / "figures" / "tool_ui_audit.csv"

ROUTES = {
    "admet": "admet", "target_calc": "target-calc", "enrich_go_kegg": "enrich",
    "docking": "docking", "ppi": "ppi", "formula_roles": "formula",
    "virtual_ko": "virtual-ko", "omics_fusion": "omics", "scrna": "scrna",
    "disease_target": "disease-target", "blood_absorbed": "absorbed",
    "drug_target_mode": "drug-target", "uncertainty": "uncertainty",
    "fairness": "fairness", "fig_spec": "figspec", "mr": "mr",
    "sample_size": "sample-size", "cfd_num": "cfd", "md_bind": "md-bind",
    "rad_mech": "rad-mech", "causal_effect": "causal", "net_perturb": "net",
    "consilia": "consilia", "pbpk": "pbpk",
}

ERR = re.compile(r"加载失败|请求失败|接口失败|Something went wrong|Cannot read|"
                 r"is not a function|is not defined|Unexpected token|"
                 r"Internal Server Error", re.I)


def dump(url: str, budget: int = 7000) -> str:
    cmd = [EDGE, "--headless=new", "--disable-gpu", f"--virtual-time-budget={budget}",
           "--dump-dom", url]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=60)
        return r.stdout.decode("utf-8", errors="ignore")
    except Exception as exc:  # noqa: BLE001
        return f"__DUMP_FAIL__{exc}"


def judge(html: str) -> tuple[str, str]:
    if html.startswith("__DUMP_FAIL__"):
        return "dump_failed", html[:120]
    i = html.find('id="view"')
    view = html[i:] if i >= 0 else ""
    if not view:
        return "no_view", "没有 #view"
    n_in = len(re.findall(r"<input|<select|<textarea", view))
    n_btn = len(re.findall(r"<button", view))
    bad = ERR.search(view)
    # 结果容器：各页命名不同，统一找「结果/图表/表格」类 id 或 svg/table
    has_out = bool(re.search(r'id="[a-z0-9-]*(result|out|fig|res|table)[a-z0-9-]*"', view)) \
        or "<svg" in view or "<table" in view
    if bad:
        return "error_text", bad.group(0)
    if n_in == 0:
        return "no_form", f"input={n_in} button={n_btn}"
    if not has_out:
        return "no_result_area", f"input={n_in} button={n_btn}"
    return "ok", f"input={n_in} button={n_btn}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8145)
    args = ap.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    srv = serve(args.port)
    rows = []
    try:
        for k, (tid, route) in enumerate(ROUTES.items(), 1):
            t0 = time.time()
            html = dump(f"{base}/#/{route}")
            state, note = judge(html)
            rows.append({"id": tid, "route": route, "state": state,
                         "note": note, "seconds": round(time.time() - t0, 1)})
            print(f"[{k:>2}/{len(ROUTES)}] {tid:<18} {route:<14} {state:<15} {note}",
                  flush=True)
    finally:
        srv.should_exit = True
        time.sleep(0.8)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["id", "route", "state", "note", "seconds"])
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    print("汇总：", dict(Counter(r["state"] for r in rows)))
    print("台账：", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
