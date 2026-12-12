#!/usr/bin/env python
"""构建 KEGG 通路富集（基因版）背景快照：通路 → 基因符号，人/小鼠各一份。

用法
    python scripts/build_kegg_gene_background.py
    python scripts/build_kegg_gene_background.py --min-size 5 --max-size 1000

为什么不直接调 KEGG REST
    rest.kegg.jp 在当前网络下不通（http 502 / https 连接被中断），
    所以改用 Enrichr 维护的 KEGG 快照（GMT，符号为键）：
        KEGG_2021_Human  320 条通路
        KEGG_2019_Mouse  303 条通路
    Enrichr 的 KEGG 库本身来自 KEGG 官方通路图，名称与官方一致；
    代价是不带 hsa/mmu 通路编号（GMT 只有名称），所以本页表格的「通路 ID」列用名称代替。

输出
    webapp/var/kegg_gene/{hsa,mmu}.json
        {"built": "...", "library": "KEGG_2021_Human",
         "genes": 8000, "pathways": {"ABC transporters": {"g": ["ABCA1", ...]}},
         "ens2sym": {...}, "sym2ens": {...}}      # 仅人：用 HGNC 做 Ensembl ↔ 符号
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT_DIR = REPO / "webapp" / "var" / "kegg_gene"
HGNC = REPO / "webapp" / "var" / "do" / "hgnc_complete_set.txt"

LIBS = {
    "hsa": ("KEGG_2021_Human", "人 Homo sapiens"),
    "mmu": ("KEGG_2019_Mouse", "小鼠 Mus musculus"),
}
ENRICHR = "https://maayanlab.cloud/Enrichr/geneSetLibrary?mode=text&libraryName="
UA = "Mozilla/5.0 (compatible; kunai-kegg-builder/1.0; academic use)"


def fetch_gmt(lib: str) -> list[tuple[str, list[str]]]:
    req = urllib.request.Request(ENRICHR + lib, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode("utf-8", "replace")
    out = []
    for line in text.splitlines():
        c = line.rstrip("\n").split("\t")
        if len(c) < 3:
            continue
        name = c[0].strip()
        genes = [g.strip() for g in c[2:] if g.strip()]
        if name and genes:
            out.append((name, genes))
    return out


def load_hgnc() -> tuple[dict[str, str], dict[str, str]]:
    """(symbol → Ensembl, Ensembl → symbol)，只取有 Ensembl 的记录。"""
    s2e: dict[str, str] = {}
    e2s: dict[str, str] = {}
    path = HGNC if HGNC.exists() else HGNC.with_suffix(".txt.gz")
    if not path.exists():
        print("!! 没有 HGNC 表，人类数据的 ENSEMBL/SYMBOL 互转将不可用", file=sys.stderr)
        return s2e, e2s
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        i_sym, i_ens = head.index("symbol"), head.index("ensembl_gene_id")
        for line in fh:
            c = line.rstrip("\n").split("\t")
            if len(c) <= max(i_sym, i_ens):
                continue
            sym, ens = c[i_sym].strip(), c[i_ens].strip().split(".")[0]
            if not sym or not ens:
                continue
            s2e.setdefault(sym.upper(), ens)
            e2s.setdefault(ens, sym)
    return s2e, e2s


def build(org: str, min_size: int, max_size: int) -> dict:
    lib, cn = LIBS[org]
    sets = fetch_gmt(lib)
    pathways: dict[str, dict] = {}
    all_genes: set[str] = set()
    for name, genes in sets:
        if not (min_size <= len(genes) <= max_size):
            continue
        pathways[name] = {"g": sorted(set(genes))}
        all_genes |= set(genes)

    data = {
        "built": dt.date.today().isoformat(),
        "species": org,
        "speciesCn": cn,
        "library": lib + "（Enrichr 快照，源自 KEGG 官方通路）",
        "genes": len(all_genes),
        "nPathways": len(pathways),
        "pathways": {k: pathways[k] for k in sorted(pathways, key=lambda k: -len(pathways[k]["g"]))},
    }

    if org == "hsa":
        s2e, e2s = load_hgnc()
        genes_upper = {g.upper() for g in all_genes}
        data["sym2ens"] = {k: v for k, v in s2e.items() if k in genes_upper}
        data["ens2sym"] = {k: v for k, v in e2s.items() if v.upper() in genes_upper}
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-size", type=int, default=5)
    ap.add_argument("--max-size", type=int, default=1000)
    ap.add_argument("--only", default="", help="只构建某个物种，如 hsa")
    a = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for org in (['hsa', 'mmu'] if not a.only else [a.only]):
        data = build(org, a.min_size, a.max_size)
        dst = OUT_DIR / f"{org}.json"
        dst.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        extra = ""
        if org == "hsa":
            extra = f"、符号↔Ensembl {len(data.get('sym2ens') or {})} 对"
        print(f"{org} {LIBS[org][0]}：通路 {data['nPathways']} 条、基因 {data['genes']} 个{extra}"
              f" → {dst.name}（{dst.stat().st_size / 1e6:.2f} MB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
