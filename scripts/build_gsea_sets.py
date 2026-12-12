#!/usr/bin/env python
"""构建 GSEA 用的基因集库（符号为键，含 Ensembl→符号映射）。

与 GSVA 那套（每物种 300 条）不同：GSEA 是「在排序表上扫全部基因集」，
基因集越多越有意义，所以这里 GO 取到 2,000 条、并补 Reactome / DO / MSigDB。

用法
    python scripts/build_gsea_sets.py

输入
    webapp/var/go_gene/{org}.json      GO（BP，10–500 基因）
    webapp/var/kegg_gene/{org}.json    KEGG（仅人/小鼠）
    webapp/var/do/hsa.json             DO 疾病术语（Ensembl→符号后使用）
    Enrichr Reactome_2022 / MSigDB_Hallmark_2020
输出
    webapp/static/tools/gsea/sets_{org}.json
        {"GO":[{name,genes}], "KEGG":[...], "Reactome":[...], "DO":[...], "MSigDB":[...],
         "ens2sym": {"ENSG...": "TP53"}}
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GO_DIR = REPO / "webapp" / "var" / "go_gene"
KEGG_DIR = REPO / "webapp" / "var" / "kegg_gene"
DO_FILE = REPO / "webapp" / "var" / "do" / "hsa.json"
OUT = REPO / "webapp" / "static" / "tools" / "gsea"

SPECIES = ["hsa", "mmu", "rno", "dme", "dre", "bta", "cfa", "gga"]
MIN_GENES, MAX_GENES = 10, 500
GO_CAP, DO_CAP = 2000, 800


def enrichr(lib: str) -> list[dict]:
    url = "https://maayanlab.cloud/Enrichr/geneSetLibrary?mode=text&libraryName=" + lib
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        print(f"  !! {lib} 下载失败：{type(e).__name__} {e}")
        return []
    out, seen = [], set()
    for line in text.splitlines():
        c = line.rstrip("\n").split("\t")
        if len(c) < 3:
            continue
        name = c[0].strip()
        genes = [g.strip() for g in c[2:] if g.strip()]
        if name in seen or not (MIN_GENES <= len(genes) <= 1000):
            continue
        seen.add(name)
        out.append({"name": name, "genes": sorted(set(genes))})
    out.sort(key=lambda s: -len(s["genes"]))
    return out


def go_sets(org: str) -> tuple[list[dict], dict[str, str]]:
    p = GO_DIR / f"{org}.json"
    if not p.exists():
        return [], {}
    d = json.loads(p.read_text(encoding="utf-8"))
    terms = d.get("terms") or {}
    picked = [(k, t) for k, t in terms.items()
              if MIN_GENES <= len(t["g"]) <= MAX_GENES and t.get("a") == "BP"]
    picked.sort(key=lambda kv: -len(kv[1]["g"]))
    sets = [{"name": t["n"], "genes": t["g"]} for _, t in picked[:GO_CAP]]
    return sets, d.get("ens2sym") or {}


def kegg_sets(org: str) -> list[dict]:
    p = KEGG_DIR / f"{org}.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    items = [(k, v["g"]) for k, v in (d.get("pathways") or {}).items()
             if MIN_GENES <= len(v["g"]) <= 1000]
    items.sort(key=lambda kv: -len(kv[1]))
    return [{"name": k, "genes": g} for k, g in items]


def do_sets() -> list[dict]:
    if not DO_FILE.exists():
        return []
    d = json.loads(DO_FILE.read_text(encoding="utf-8"))
    sym = d.get("sym") or {}
    out = []
    for doid, t in (d.get("terms") or {}).items():
        genes = sorted({sym[g] for g in t["g"] if g in sym})
        if MIN_GENES <= len(genes) <= 1000:
            out.append({"name": t["n"] + " (" + doid + ")", "genes": genes})
    out.sort(key=lambda s: -len(s["genes"]))
    return out[:DO_CAP]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    reac = enrichr("Reactome_2022")
    hm = enrichr("MSigDB_Hallmark_2020")
    print(f"Reactome_2022：{len(reac)} 条；Hallmark：{len(hm)} 条")
    dos = do_sets()
    print(f"DO：{len(dos)} 条")

    for org in SPECIES:
        go, ens2sym = go_sets(org)
        lib: dict = {"GO": go}
        if org in ("hsa", "mmu"):
            lib["KEGG"] = kegg_sets(org)
        if org == "hsa":
            if reac:
                lib["Reactome"] = reac
            if dos:
                lib["DO"] = dos
            if hm:
                lib["MSigDB"] = hm
            if ens2sym:
                lib["ens2sym"] = ens2sym
        if not go and not any(lib.values()):
            print(f"{org}: 无数据，跳过")
            continue
        dst = OUT / f"sets_{org}.json"
        dst.write_text(json.dumps(lib, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        parts = "、".join(f"{k} {len(v)}" for k, v in lib.items() if isinstance(v, list) and v)
        extra = f"、ens2sym {len(lib.get('ens2sym') or {})}" if lib.get("ens2sym") else ""
        print(f"{org}: {parts}{extra} → {dst.name}（{dst.stat().st_size / 1e6:.2f} MB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
