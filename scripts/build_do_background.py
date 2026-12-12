#!/usr/bin/env python
"""构建 DO（Disease Ontology）富集背景快照：疾病术语 → Ensembl 基因。

用法
    python scripts/build_do_background.py
    python scripts/build_do_background.py --min-size 5 --max-size 500

输入（放在 webapp/var/do/）
    HDO.sqlite             Bioconductor 注释包 HDO.db 里的 sqlite（DO 术语 + 基因关联）
    hgnc_complete_set.txt[.gz]  HGNC 官方基因表，用于 Entrez → Ensembl 换算

输出
    webapp/var/do/hsa.json
        {"built": "...", "genes": 9xxx, "terms": {"DOID:1612": {"n": "breast cancer", "g": ["ENSG..."]}}}

取数口径
    - 术语名与层级：HDO.sqlite 的 do_term / do_parent（源头 HumanDO.obo，2024-07-23 快照）；
    - 基因关联：HDO.sqlite 的 do_gene，主键是 NCBI Gene ID（Entrez），
      与 clusterProfiler::enrichDO 用的是同一份注释（DO 官方 annotation 汇总）；
    - 只保留「直接注释」，不沿 is_a 向上传播：与 GO 那边一致（GAF 本身已含传播注释，
      DO 的 do_gene 是直接关联，向上传播会让父术语（disease、cancer）吞掉所有子类基因）；
    - 背景 = 至少被一个 DO 术语注释到的基因数（去重后）。

依赖下载
    HDO.db 包：https://bioconductor.org/packages/release/data/annotation/html/HDO.db.html
        解包后 inst/extdata/HDO.sqlite 拷到 webapp/var/do/（约 8.6 MB）
    HGNC：https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT_DIR = REPO / "webapp" / "var" / "do"
SQLITE = OUT_DIR / "HDO.sqlite"
HGNC = OUT_DIR / "hgnc_complete_set.txt"


def open_hgnc(p: Path):
    if p.exists():
        return open(p, encoding="utf-8", errors="replace")
    gz = p.with_suffix(".txt.gz")
    if gz.exists():
        return gzip.open(gz, "rt", encoding="utf-8", errors="replace")
    raise FileNotFoundError(f"找不到 HGNC 表：{p}（或 {gz.name}）")


def load_hgnc(hgnc: Path) -> tuple[dict[str, str], dict[str, str]]:
    """一次读完 HGNC，返回 (Entrez → Ensembl, Ensembl → symbol)。"""
    e2e: dict[str, str] = {}
    ens2sym: dict[str, str] = {}
    fh = open_hgnc(hgnc)
    head = fh.readline().rstrip("\n").split("\t")
    i_entrez = head.index("entrez_id")
    i_ens = head.index("ensembl_gene_id")
    i_sym = head.index("symbol")
    for line in fh:
        c = line.rstrip("\n").split("\t")
        if len(c) <= max(i_entrez, i_ens, i_sym):
            continue
        ent, ens, sym = c[i_entrez].strip(), c[i_ens].strip(), c[i_sym].strip()
        if not ens or not sym:
            continue
        e = ens.split(".")[0]
        ens2sym.setdefault(e, sym)
        if ent:
            e2e.setdefault(ent, e)
    fh.close()
    return e2e, ens2sym


def build(min_size: int, max_size: int) -> dict:
    if not SQLITE.exists():
        raise FileNotFoundError(f"缺少 {SQLITE}：从 HDO.db 包里拷 inst/extdata/HDO.sqlite 过来")
    con = sqlite3.connect(str(SQLITE))
    cur = con.cursor()

    names = {doid: term for doid, term in cur.execute("SELECT doid, term FROM do_term")}
    raw = list(cur.execute("SELECT doid, gene FROM do_gene"))

    e2e, ens2sym = load_hgnc(HGNC)
    terms: dict[str, set[str]] = {}
    miss = 0
    for doid, gene in raw:
        ens = e2e.get(str(gene).strip())
        if not ens:
            miss += 1
            continue
        terms.setdefault(doid, set()).add(ens)

    all_genes: set[str] = set()
    out_terms: dict[str, dict] = {}
    for doid, genes in terms.items():
        if not (min_size <= len(genes) <= max_size):
            continue
        nm = names.get(doid)
        if not nm:
            continue
        out_terms[doid] = {"n": nm, "g": sorted(genes)}
        all_genes |= genes

    order = sorted(out_terms, key=lambda k: -len(out_terms[k]["g"]))
    out_terms = {k: out_terms[k] for k in order}
    # 只给背景内的基因留符号，出图时标签用符号比 ENSG 好读
    sym = {g: ens2sym[g] for g in sorted(all_genes) if g in ens2sym}

    return {
        "built": dt.date.today().isoformat(),
        "source": "HDO.db 1.0.0 (HumanDO.obo 2024-07-23) + HGNC complete set",
        "genes": len(all_genes),
        "nTerms": len(out_terms),
        "sym": sym,
        "terms": out_terms,
        "stat": {"pairs": len(raw), "unmapped": miss, "minSize": min_size, "maxSize": max_size},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-size", type=int, default=5)
    ap.add_argument("--max-size", type=int, default=500)
    a = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = build(a.min_size, a.max_size)
    dst = OUT_DIR / "hsa.json"
    dst.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"术语 {data['nTerms']} 个、背景基因 {data['genes']} 个、"
          f"未映射 Entrez {data['stat']['unmapped']} 条")
    print(f"写出 {dst}（{dst.stat().st_size / 1e6:.2f} MB）")
    top = list(data["terms"].items())[:5]
    for doid, t in top:
        print(f"  {doid}  {t['n'][:40]:42s} {len(t['g'])} genes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
