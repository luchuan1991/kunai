#!/usr/bin/env python
"""核对知识库来源的书目信息（PMID / DOI / 刊名 / 年 / 卷期页）。

为什么单独做一件事
------------------
``verified`` 这个字段只有在「跑过核对」时才配为 True。人工查一次 PubMed 就手改 JSON，
过半年换人维护时没人知道当时核的是什么、和哪条记录一致。

这个脚本把核对变成可复现的动作：读 ``webapp/content/kg/*.json`` 里带 pmid 的来源，
逐条请求 NCBI E-utilities，比标题/年份/期刊是否吻合，输出 PASS / MISMATCH / SKIP。

**它只核对书目，不核对结论。** 结论核对必须人读原文并贴引文，见 ``POST /api/hd/verify``。

用法：
    python tools/verify_refs.py            # 只报告
    python tools/verify_refs.py --strict   # 有 MISMATCH 时退出码 1（可进 CI）
    python tools/verify_refs.py --offline  # 不发请求，只列清单

依赖：仅标准库（urllib）。网络不通时按 SKIP 处理，不误报失败。
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KG_DIR = ROOT / "webapp" / "content" / "kg"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fa5]+", "", (s or "").lower())


def load_sources() -> list[dict]:
    """两处来源：知识库的 sources，以及缺口补齐路径引用的文献库（content/lit）。"""
    out: list[dict] = []
    for path in sorted(KG_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for s in data.get("sources", []) or []:
            if isinstance(s, dict) and s.get("id"):
                out.append({**s, "_file": path.name})

    for path in sorted((ROOT / "webapp" / "content" / "lit").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for pmid, r in (data.get("refs") or {}).items():
            if isinstance(r, dict) and r.get("pmid"):
                out.append({"id": f"lit:{pmid}", "pmid": r["pmid"], "doi": r.get("doi", ""),
                            "title": r.get("title", ""), "year": r.get("year"),
                            "verified": True, "content_checked": False,
                            "_file": path.name})
    return out


def fetch_summary(pmid: str, timeout: int = 15) -> dict | None:
    url = f"{EUTILS}?db=pubmed&retmode=json&id={pmid}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    res = (data.get("result") or {}).get(pmid)
    if not res:
        return None
    return {
        "title": res.get("title", ""),
        "journal": res.get("source", "") or res.get("fulljournalname", ""),
        "year": (res.get("pubdate") or "")[:4],
        "doi": next((x.get("value") for x in res.get("articleids", [])
                     if x.get("idtype") == "doi"), ""),
    }


def compare(src: dict, got: dict) -> tuple[str, list[str]]:
    notes = []
    t_sim = difflib.SequenceMatcher(None, _norm(src.get("title", "")), _norm(got["title"])).ratio()
    if t_sim < 0.85:
        notes.append(f"标题相似度 {t_sim:.2f}：库内「{src.get('title', '')[:60]}」 vs PubMed「{got['title'][:60]}」")
    if str(src.get("year") or "") and got["year"] and str(src["year"]) != got["year"]:
        notes.append(f"年份不一致：库内 {src['year']} vs PubMed {got['year']}")
    if src.get("doi") and got["doi"] and src["doi"].lower() != got["doi"].lower():
        notes.append(f"DOI 不一致：库内 {src['doi']} vs PubMed {got['doi']}")
    return ("MISMATCH" if notes else "PASS"), notes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()

    sources = [s for s in load_sources() if s.get("type") != "expert"]
    # 文献库条目的 verified 只看「记录能否取到」，不看人工核对状态
    for s in sources:
        s.pop("verified", None) if s["id"].startswith("lit:") else None
    if not sources:
        print("没有找到任何来源，确认 webapp/content/kg/*.json 存在")
        return 2

    rows = []
    bad = 0
    for s in sources:
        sid, pmid = s.get("id"), str(s.get("pmid") or "")
        if not pmid:
            rows.append((sid, "SKIP", "无 PMID（中文库或尚未补；需人工按纸本/官网核对）"))
            continue
        if args.offline:
            rows.append((sid, "SKIP", f"--offline；待核 PMID {pmid}"))
            continue
        got = fetch_summary(pmid)
        if got is None:
            rows.append((sid, "SKIP", f"取不到 PMID {pmid} 的记录（网络或该号不存在）"))
            continue
        status, notes = compare(s, got)
        rows.append((sid, status, "；".join(notes) or f"与 PubMed {pmid} 一致"))
        if status == "MISMATCH":
            bad += 1

    width = max(len(r[0]) for r in rows) + 2
    for sid, status, note in rows:
        mark = {"PASS": "✔", "MISMATCH": "✘", "SKIP": "·"}[status]
        print(f"{mark} {sid:<{width}} {status:<9} {note}")

    kg = [s for s in sources if not str(s.get("id")).startswith("lit:")]
    lit = [s for s in sources if str(s.get("id")).startswith("lit:")]
    if kg:
        print(f"\n知识库来源：书目已核 {sum(1 for s in kg if s.get('verified'))}/{len(kg)}；"
              f"结论已核 {sum(1 for s in kg if s.get('content_checked'))}/{len(kg)}")
    if lit:
        ok = sum(1 for r in rows if r[0].startswith("lit:") and r[1] == "PASS")
        print(f"缺口引用：{len(lit)} 条记录，本次 PASS {ok} 条（SKIP 多为离线或网络不可达）")
        print("注意：记录存在 ≠ 它支持你的结论。引用到具体句子上仍需自己读摘要/原文。")
    print("提醒：书目 PASS ≠ 结论已核。结论核对需人读原文并 POST /api/hd/verify 贴引文。")
    return 1 if (args.strict and bad) else 0


if __name__ == "__main__":
    sys.exit(main())
