"""把两轮审计结果合并成一张图库总台账。

来源：
  figures/图库卡片可用清单.csv  —— 102 张普通卡的**最终**状态（审计后又修了 9 张，
                                   card_audit.csv 停留在审计当时，不能再拿来合并）
  figures/tool_card_audit.csv   —— 88 张工具页卡（浏览器 dump-dom，判 DOM 里的 svg/table）

输出：figures/图库卡片总台账.csv
  列 = id / name / kind / state / evidence / note
  kind = 普通卡（后端出图）| 工具卡（浏览器渲染）
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "figures"

STATE_CN = {
    "ok_figure": "可用·出图",
    "ok_table": "可用·出表",
    "empty": "待确认·空白",
    "failed": "失败",
    "dump_failed": "失败·取不到页面",
}


def read(p: Path):
    with p.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main() -> int:
    normal = read(FIG / "图库卡片可用清单.csv")
    tools = read(FIG / "tool_card_audit.csv")

    rows = []
    for r in normal:
        st = r.get("state") or ""
        if st.startswith("可用·出图"):
            state = "可用·出图"
        elif st.startswith("可用·出表"):
            state = "可用·出表"
        else:
            state = st or "待确认"
        n = r.get("n_figures") or "0"
        rows.append({
            "id": r["id"], "name": r["name"], "kind": "普通卡（后端出图）",
            "state": state,
            "evidence": f"figures={n}" + (f" ({r.get('figure')})" if r.get("figure") else ""),
            "note": "",
        })
    for r in tools:
        rows.append({
            "id": r["id"], "name": r["name"], "kind": "工具卡（浏览器渲染）",
            "state": STATE_CN.get(r["state"], r["state"]),
            "evidence": f"svg={r['n_svg']} table={r['n_table']}",
            "note": (r.get("note") or "")[:90],
        })

    out = FIG / "图库卡片总台账.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["id", "name", "kind", "state", "evidence", "note"])
        w.writeheader()
        w.writerows(rows)

    print(f"总台账 {len(rows)} 行 → {out}")
    for k, v in Counter((r["kind"], r["state"]) for r in rows).most_common():
        print(f"  {k[0]:<22} {k[1]:<14} {v}")
    bad = [r for r in rows if r["state"] not in ("可用·出图", "可用·出表")]
    if bad:
        print(f"\n需处理 {len(bad)} 张：")
        for r in bad:
            print(f"  {r['id']:<24} {r['name']:<24} {r['state']:<16} {r['note'][:60]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
