#!/usr/bin/env python
"""构建 GO 富集背景快照：某个物种的 GO 注释（GAF）+ 术语名（OBO）。

用法：
    python scripts/build_go_background.py                # 默认人
    python scripts/build_go_background.py --species mmu  # 小鼠（会先下载 mgi.gaf.gz）

输入（下载到 webapp/var/go/）
    {gaf}.gz        GO Consortium 注释文件
    go-basic.obo    GO 本体（取术语名与 BP/CC/MF）
输出
    webapp/var/go/{sp}.json
        {"built": "...", "genes": 20500,
         "terms": {"GO:0006096": {"n": "glycolytic process", "a": "BP", "g": ["P04406", ...]}}}

口径
    - 只用 UniProtKB 条目，剔除带 NOT 的注释（"不参与"不能当"参与"用）；
    - 背景 = 该物种所有被注释过的基因数；每个术语的 M = 该术语注释到的基因数；
    - 祖传术语（is_a 上游）GAF 里已含传播后的注释（goa 文件是"直接+继承"混合），
      这里直接用文件里的，不再沿 DAG 传播。
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WEBAPP = REPO / "webapp"
RAW = WEBAPP / "var" / "go"
OUT = RAW

# GO Consortium 的注释文件（文件名以 current.geneontology.org 为准）
GAF = {
    "hsa": "goa_human.gaf.gz",
    "mmu": "mgi.gaf.gz",
    "rno": "rgd.gaf.gz",
    "dme": "flybase.gaf.gz",
    "dre": "zfin.gaf.gz",
    "bta": "goa_cow.gaf.gz",
    "cfa": "goa_dog.gaf.gz",
    "gga": "goa_chicken.gaf.gz",
    "mcc": "goa_macaque.gaf.gz",
}
UA = "Mozilla/5.0 (compatible; kunai-go-builder/1.0; academic use)"


def fetch(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 10000:
        return True
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=600) as r, open(tmp, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        tmp.replace(dest)
        print(f"[get] {dest.name} {dest.stat().st_size // 1024} KB")
        return True
    except Exception as e:                                        # noqa: BLE001
        print(f"[skip] {dest.name}: {e}")
        if tmp.exists():
            tmp.unlink()
        return False


def parse_obo(path: Path) -> dict:
    """只取 id / name / namespace / is_obsolete。"""
    terms = {}
    cur = None
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("["):
                # 相邻的 [Term] 块之间只隔空行，必须先保存上一个再开新的
                if cur and cur.get("id"):
                    terms[cur["id"]] = cur
                cur = {} if line == "[Term]" else None
                continue
            if cur is None or not line or line.startswith("!"):
                continue
            if line.startswith("id: "):
                cur["id"] = line[4:]
            elif line.startswith("name: "):
                cur["name"] = line[6:]
            elif line.startswith("namespace: "):
                cur["ns"] = line[11:]
            elif line.startswith("is_obsolete: true"):
                cur["obs"] = True
    if cur and cur.get("id"):
        terms[cur["id"]] = cur
    return terms


ASPECT = {"P": "BP", "F": "MF", "C": "CC"}
NS2A = {"biological_process": "BP", "cellular_component": "CC", "molecular_function": "MF"}


def parse_gaf(gz_path: Path) -> tuple[dict, set]:
    """返回 ({term: {"genes": set, "aspect": "BP"}}, 全基因集合)。"""
    terms: dict[str, dict] = {}
    genes: set = set()
    with gzip.open(gz_path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("!"):
                continue
            c = line.rstrip("\n").split("\t")
            if len(c) < 9:
                continue
            db, acc, _sym, qual, go_id, _ref, _ev, _with, aspect = c[:9]
            if db != "UniProtKB":
                continue
            if "NOT" in qual.split("|"):
                continue
            if aspect not in ("P", "F", "C"):
                continue
            if not re.match(r"^GO:\d{7}$", go_id):
                continue
            acc = acc.split("-")[0]        # 去掉 isoform 后缀
            t = terms.setdefault(go_id, {"genes": set(), "aspect": ASPECT.get(aspect, "?")})
            t["genes"].add(acc)
            genes.add(acc)
    return terms, genes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--species", default="hsa", choices=sorted(GAF))
    args = ap.parse_args()
    sp = args.species
    RAW.mkdir(parents=True, exist_ok=True)

    gaf_name = GAF[sp]
    ok = fetch(f"https://current.geneontology.org/annotations/{gaf_name}", RAW / gaf_name)
    if not ok:
        print(f"[error] {sp} 的注释文件下载失败：{gaf_name} 可能已改名，见 "
              f"https://current.geneontology.org/products/pages/downloads.html")
        return 2
    fetch("https://current.geneontology.org/ontology/go-basic.obo", RAW / "go-basic.obo")

    obo = parse_obo(RAW / "go-basic.obo")
    terms, genes = parse_gaf(RAW / gaf_name)
    print(f"[gaf] {len(terms)} 个术语 / {len(genes)} 个基因")

    out = {}
    for go_id, t in terms.items():
        meta = obo.get(go_id) or {}
        if meta.get("obs"):
            continue
        out[go_id] = {
            "n": meta.get("name") or go_id,
            "a": t["aspect"],
            "g": sorted(t["genes"]),
        }
    payload = {
        "built": dt.datetime.now().strftime("%Y-%m-%d"),
        "species": sp,
        "source": f"GO Consortium {gaf_name} + go-basic.obo（学术使用）",
        "genes": len(genes),
        "terms": out,
    }
    dest = OUT / f"{sp}.json"
    dest.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[done] {len(out)} 个术语 → {dest} ({dest.stat().st_size // 1024 // 1024} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
