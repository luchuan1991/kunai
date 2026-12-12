"""逐张验证工具页卡片（88 张）在浏览器里是否真的渲染出内容。

做法：用 Edge headless 的 --dump-dom 拿渲染后的 DOM，按三条规则判定：

  1. 出现「做不出来 / 绘图失败 / 出表失败」等字样  → failed
  2. #view 内出现 <svg>                            → ok_figure
  3. #view 内出现 <table> 且无 svg                 → ok_table
  4. 都没有                                        → empty（多半是没自动加载示例）

为什么用 dump-dom 而不是截图：88 张截图无法逐张人眼核对，而 DOM 里的
svg / table 计数与错误文案可以直接程序判定；截图只用来复核被判失败的那几张。

串行执行（每次启动浏览器约 3 秒，88 张约 6–8 分钟），避免并发把机器压满。
"""
from __future__ import annotations

import csv
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "webapp"))

from app import chart_catalog as cc  # noqa: E402

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
BASE = "http://127.0.0.1:8000/#/figure/"
OUT = ROOT / "figures" / "tool_card_audit.csv"

ERR_PAT = re.compile(
    r"做不出来|绘图失败|出表失败|渲染失败|解析失败|取不到|Cannot read|"
    r"is not a function|is not defined|Unexpected token",
    re.I,
)


def dump(url: str, budget: int = 6000) -> str:
    cmd = [EDGE, "--headless=new", "--disable-gpu",
           f"--virtual-time-budget={budget}", "--dump-dom", url]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=45)
        return r.stdout.decode("utf-8", errors="ignore")
    except Exception as e:  # 超时或浏览器崩溃
        return f"__DUMP_FAIL__ {e}"


def judge(html: str):
    if html.startswith("__DUMP_FAIL__"):
        return "dump_failed", 0, 0, html[:80]
    i = html.find('id="view"')
    view = html[i:] if i >= 0 else html
    # 两种承载方式都要算：TK.shell 类直接把 <svg> 塞进 #tk-plot；
    # pages_*.js（拟合散点、二次回归）用 <img src="data:image/svg+xml,..."> 包一层，
    # DOM 里没有 <svg> 标签，只数 svg 会把这两张误判成空白。
    n_svg = view.count("<svg") + view.count("data:image/svg+xml")
    n_tab = view.count("<table")
    m = re.search(r'id="tk-status"[^>]*>([^<]*)<', view)
    status = (m.group(1).strip() if m else "")
    bad = ERR_PAT.search(view)
    if bad:
        return "failed", n_svg, n_tab, bad.group(0)
    if n_svg >= 1:
        return "ok_figure", n_svg, n_tab, status[:70]
    if n_tab >= 1:
        return "ok_table", n_svg, n_tab, status[:70]
    return "empty", n_svg, n_tab, status[:70]


def main() -> int:
    charts = [c for c in cc.CHARTS if c.get("tool")]
    only = set(sys.argv[1:])
    if only:
        charts = [c for c in charts if c["id"] in only or c["tool"] in only]
    print(f"工具页卡片 {len(charts)} 张，开始逐张验证…", flush=True)
    rows = []
    for k, c in enumerate(charts, 1):
        html = dump(BASE + c["id"])
        state, n_svg, n_tab, note = judge(html)
        rows.append({
            "id": c["id"], "name": c["name"], "tool": c["tool"],
            "state": state, "n_svg": n_svg, "n_table": n_tab, "note": note,
        })
        print(f"  [{k:>2}/{len(charts)}] {c['id']:<22} {state:<10} svg={n_svg:<3} tab={n_tab}",
              flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    # 定点补测时写另一份，避免覆盖全量结果
    out_path = (OUT.parent / "tool_card_audit_retest.csv") if only else OUT
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    from collections import Counter
    cnt = Counter(r["state"] for r in rows)
    print("\n汇总：", dict(cnt))
    print("清单：", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
