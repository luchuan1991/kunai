#!/usr/bin/env python
"""构建 GO 富集（基因版）背景快照：GO 术语 → 基因符号，按物种各一份。

与 scripts/build_go_background.py 的区别
    那个脚本给「蛋白组」页用，键是 UniProt accession；
    这个脚本给「转录组 · GO 富集」用，键是基因符号（GAF 第 3 列），
    再附一份人类 symbol↔Ensembl 映射，页面就能直接吃 Ensembl ID。

用法
    python scripts/build_go_gene_background.py              # 9 个物种全建
    python scripts/build_go_gene_background.py --only hsa,mmu
    python scripts/build_go_gene_background.py --min-size 2 # 术语最小基因数（默认 2）

输入（下载到 webapp/var/go/，已存在则跳过）
    https://current.geneontology.org/annotations/{gaf}.gz
输出
    webapp/var/go_gene/{org}.json
        {"genes": 19000, "terms": {"GO:0006096": {"n": "glycolytic process", "a": "BP", "g": ["HK1", ...]}},
         "sym2ens": {...}, "ens2sym": {...}}      # 仅人

口径
    - 只用带 "P"/"C"/"F" 方面的注释，剔除 qualifier 含 NOT 的行（"不参与"≠"参与"）；
    - 基因标识取 GAF 第 3 列的 symbol（跨物种通用），同一术语内按符号去重；
    - GAF 里的注释已含沿 DAG 传播后的结果（goa/mgi 等文件都是"直接+继承"混合），不再二次传播。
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
RAW = REPO / "webapp" / "var" / "go"
OUT = REPO / "webapp" / "var" / "go_gene"
HGNC = REPO / "webapp" / "var" / "do" / "hgnc_complete_set.txt"
BASE = "https://current.geneontology.org/annotations/"
OBO_URL = "https://current.geneontology.org/ontology/go-basic.obo"
HGNC_URL = "https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt"
UA = "Mozilla/5.0 (compatible; kunai-go-gene-builder/1.0; academic use)"

# 猿猴（Macaca mulatta）在 GO 的注释下载里没有公开 GAF（goa_macaque.gaf.gz 返回 403），
# 所以本页不提供该物种；其余 8 个都有官方注释文件。
GAF = {
    "hsa": ("goa_human.gaf.gz", "人 Homo sapiens"),
    "mmu": ("mgi.gaf.gz", "小鼠 Mus musculus"),
    "rno": ("rgd.gaf.gz", "大鼠 Rattus norvegicus"),
    "dme": ("fb.gaf.gz", "果蝇 Drosophila melanogaster"),
    "dre": ("zfin.gaf.gz", "斑马鱼 Danio rerio"),
    "bta": ("goa_cow.gaf.gz", "牛 Bos taurus"),
    "cfa": ("goa_dog.gaf.gz", "犬 Canis lupus familiaris"),
    "gga": ("goa_chicken.gaf.gz", "鸡 Gallus gallus"),
}
ASPECT = {"P": "BP", "C": "CC", "F": "MF"}


def ensure(name: str, url: str | None = None) -> Path:
    p = RAW / name
    if p.exists() and p.stat().st_size > 1000:
        return p
    RAW.mkdir(parents=True, exist_ok=True)
    url = url or BASE + name
    print(f"  下载 {name} …", flush=True)
    # 优先用 curl：GO 的下载站对 urllib 的默认请求头直接 403，curl 反而正常
    try:
        import subprocess
        subprocess.run(["curl", "-sL", "--max-time", "300", "-o", str(p), url], check=True)
        if p.exists() and p.stat().st_size > 1000:
            return p
    except Exception:
        pass
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=300) as r, open(p, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    return p


def term_names() -> dict[str, tuple[str, str]]:
    """GO 术语名与方面（只收未废弃的）。"""
    p = RAW / "go-basic.obo"
    if not p.exists():
        # 本体文件在 /ontology/ 下，不在 /annotations/（那里取 obo 返回 403）
        ensure("go-basic.obo", OBO_URL)
    out: dict[str, tuple[str, str]] = {}
    cur_id = cur_name = ns = None
    obsolete = False
    with open(p, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if line == "[Term]":
                if cur_id and cur_name and ns and not obsolete:
                    out[cur_id] = (cur_name, ns)
                cur_id = cur_name = ns = None
                obsolete = False
            elif line.startswith("id: GO:"):
                cur_id = line[4:].strip()
            elif line.startswith("name: "):
                cur_name = line[6:].strip()
            elif line.startswith("namespace: "):
                ns = line[11:].strip()
            elif line.startswith("is_obsolete: true"):
                obsolete = True
    if cur_id and cur_name and ns and not obsolete:
        out[cur_id] = (cur_name, ns)
    short = {"biological_process": "BP", "cellular_component": "CC", "molecular_function": "MF"}
    return {k: (v[0], short.get(v[1], v[1])) for k, v in out.items()}


def load_hgnc() -> tuple[dict[str, str], dict[str, str]]:
    path = HGNC if HGNC.exists() else HGNC.with_suffix(".txt.gz")
    if not path.exists():
        # 人类 Ensembl ↔ 符号映射：本地没有就从 HGNC 官方镜像取一份
        try:
            HGNC.parent.mkdir(parents=True, exist_ok=True)
            print("  下载 hgnc_complete_set.txt …", flush=True)
            import subprocess
            subprocess.run(["curl", "-sL", "--max-time", "300", "-o", str(HGNC), HGNC_URL], check=True)
            path = HGNC
        except Exception as e:  # 下载失败不阻断：只是人类页不能直接吃 Ensembl ID
            print(f"!! HGNC 下载失败（{e}），ENSEMBL/SYMBOL 互转不可用", file=sys.stderr)
            return {}, {}
        if not path.exists() or path.stat().st_size < 1000:
            return {}, {}
    opener = gzip.open if str(path).endswith(".gz") else open
    s2e: dict[str, str] = {}
    e2s: dict[str, str] = {}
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


def build_one(org: str, names: dict[str, tuple[str, str]], min_size: int,
              s2e: dict[str, str], e2s: dict[str, str]) -> dict:
    gaf_name, cn = GAF[org]
    p = ensure(gaf_name)
    terms: dict[str, set[str]] = {}
    noqual = 0
    with gzip.open(p, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("!"):
                continue
            c = line.rstrip("\n").split("\t")
            if len(c) < 9:
                continue
            sym, go_id, qual, aspect = c[2].strip(), c[4].strip(), c[3], c[8]
            if not sym or go_id not in names:
                continue
            if "NOT" in qual.split("|"):
                noqual += 1
                continue
            a = ASPECT.get(aspect)
            if not a:
                continue
            terms.setdefault(go_id, set()).add(sym)

    kept = {}
    all_genes: set[str] = set()
    for go_id, genes in terms.items():
        if len(genes) < min_size:
            continue
        nm, a = names[go_id]
        kept[go_id] = {"n": nm, "a": a, "g": sorted(genes)}
        all_genes |= genes

    data = {
        "built": dt.date.today().isoformat(),
        "species": org,
        "speciesCn": cn,
        "source": gaf_name + " + go-basic.obo",
        "genes": len(all_genes),
        "nTerms": len(kept),
        "terms": {k: kept[k] for k in sorted(kept, key=lambda k: -len(kept[k]["g"]))},
        "stat": {"notQualified": noqual, "minSize": min_size},
    }
    if org == "hsa":
        g = {x.upper() for x in all_genes}
        data["sym2ens"] = {k: v for k, v in s2e.items() if k in g}
        data["ens2sym"] = {k: v for k, v in e2s.items() if v.upper() in g}
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--min-size", type=int, default=2)
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    names = term_names()
    print(f"GO 术语 {len(names)} 个（未废弃）")
    s2e, e2s = load_hgnc()
    orgs = [x.strip() for x in a.only.split(",") if x.strip()] or list(GAF)
    for org in orgs:
        data = build_one(org, names, a.min_size, s2e, e2s)
        dst = OUT / f"{org}.json"
        dst.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        extra = f"、符号↔Ensembl {len(data.get('sym2ens') or {})} 对" if org == "hsa" else ""
        print(f"{org} {GAF[org][1]}：术语 {data['nTerms']}、基因 {data['genes']}{extra}"
              f" → {dst.name}（{dst.stat().st_size / 1e6:.2f} MB）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
