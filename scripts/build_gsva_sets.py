#!/usr/bin/env python
"""构建 GSVA 用的基因集库（前端直接 fetch 的小 JSON）。

为什么另做一份而不复用 var/go_gene（13k 术语 / 5 MB）
    GSVA 要对**每个样本 × 每条基因集**算一次评分，13k 条术语 × 若干样本在浏览器里算不动；
    平台本身也只展示前 20 条。所以这里每个物种取 300 条规模适中的术语，够画图、也算得快。

用法
    python scripts/build_gsva_sets.py

输入
    webapp/var/go_gene/{org}.json         GO 术语（scripts/build_go_gene_background.py 产物）
    webapp/var/kegg_gene/hsa.json,mmu.json KEGG 通路（scripts/build_kegg_gene_background.py 产物）
    Enrichr MSigDB_Hallmark_2020          50 条 hallmark 基因集（仅人）
输出
    webapp/static/tools/gsva/sets_{org}.json
        {"GO": [{"name": "...", "genes": [...]}], "KEGG": [...], "MSigDB": [...]}
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GO_DIR = REPO / "webapp" / "var" / "go_gene"
KEGG_DIR = REPO / "webapp" / "var" / "kegg_gene"
OUT = REPO / "webapp" / "static" / "tools" / "gsva"

SPECIES = ["hsa", "mmu", "rno", "dme", "dre", "bta", "cfa", "gga"]
KEGG_SPECIES = ["hsa", "mmu"]
MIN_GENES, MAX_GENES, TOP_N = 20, 300, 300


def go_sets(org: str) -> list[dict]:
    p = GO_DIR / f"{org}.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    terms = d.get("terms") or {}
    picked = [(k, t) for k, t in terms.items()
              if MIN_GENES <= len(t["g"]) <= MAX_GENES and t.get("a") == "BP"]
    picked.sort(key=lambda kv: -len(kv[1]["g"]))
    return [{"name": t["n"], "genes": t["g"]} for _, t in picked[:TOP_N]]


def kegg_sets(org: str) -> list[dict]:
    p = KEGG_DIR / f"{org}.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    paths = d.get("pathways") or {}
    items = [(k, v) for k, v in paths.items() if 15 <= len(v["g"]) <= 500]
    items.sort(key=lambda kv: -len(kv[1]["g"]))
    return [{"name": k, "genes": v["g"]} for k, v in items]


def hallmark() -> list[dict]:
    url = "https://maayanlab.cloud/Enrichr/geneSetLibrary?mode=text&libraryName=MSigDB_Hallmark_2020"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        print(f"  !! Hallmark 下载失败：{type(e).__name__} {e}")
        return []
    out = []
    for line in text.splitlines():
        c = line.rstrip("\n").split("\t")
        if len(c) < 3:
            continue
        out.append({"name": c[0].strip(), "genes": [g.strip() for g in c[2:] if g.strip()]})
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    hm = hallmark()
    print(f"MSigDB Hallmark：{len(hm)} 条")
    for org in SPECIES:
        lib = {"GO": go_sets(org)}
        if org in KEGG_SPECIES:
            lib["KEGG"] = kegg_sets(org)
        if org == "hsa" and hm:
            lib["MSigDB"] = hm
        if not any(lib.values()):
            print(f"{org}: 无可用基因集，跳过")
            continue
        dst = OUT / f"sets_{org}.json"
        dst.write_text(json.dumps(lib, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        parts = "、".join(f"{k} {len(v)}" for k, v in lib.items() if v)
        print(f"{org}: {parts} → {dst.name}（{dst.stat().st_size / 1e6:.2f} MB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
