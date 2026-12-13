"""GO 富集（基因版）：Ensembl / SYMBOL → GO 术语，本地快照 + 超几何 + BH。

与 app/go_service.py 的区别
    那个是「蛋白组」页用的（键为 UniProt accession，输入是蛋白 ID）；
    这个是转录组页用的（键为基因符号，附加人类 Ensembl 映射），
    输入可以是 ENSG00000… 或 ABCA1，输出带 BP/CC/MF 分类。

快照由 scripts/build_go_gene_background.py 生成：
    webapp/var/go_gene/{org}.json
    {"genes": 38819, "terms": {"GO:0006096": {"n": "glycolytic process", "a": "BP", "g": ["HK1", ...]}},
     "sym2ens": {...}, "ens2sym": {...}}    # 仅人

口径
  - 背景 N = 该物种**所测方面**（BP/CC/MF，或全部）内保留术语的基因并集；
    只测 BP 时不要把 MF 独有的基因算进背景，否则 N 虚高、p 值偏保守；
  - p 用超几何右尾（复用 kegg_service 里与 scipy 对过表的实现），BH 校正；
  - RichFactor = k / M；GeneRatio = k/n、BgRatio = M/N。
"""
from __future__ import annotations

import json
from pathlib import Path

from .config import VAR_DIR
from .kegg_service import bh_adjust, hyper_sf

DIR = VAR_DIR / "go_gene"

SPECIES = [
    ("hsa", "人 Homo sapiens"),
    ("mmu", "小鼠 Mus musculus"),
    ("rno", "大鼠 Rattus norvegicus"),
    ("dme", "果蝇 Drosophila melanogaster"),
    ("dre", "斑马鱼 Danio rerio"),
    ("bta", "牛 Bos taurus"),
    ("mcc", "猿猴 Macaca mulatta"),
    ("cfa", "犬 Canis lupus familiaris"),
    ("gga", "鸡 Gallus gallus"),
]

_cache: dict[str, tuple[float, dict]] = {}


def available() -> list[str]:
    if not DIR.exists():
        return []
    return sorted(p.stem for p in DIR.glob("*.json"))


def load(sp: str = "hsa") -> dict:
    p = DIR / f"{sp}.json"
    if not p.exists():
        raise FileNotFoundError(
            f"{dict(SPECIES).get(sp, sp)} 的 GO 注释还没落地。"
            f"运行 python scripts/build_go_gene_background.py --only {sp} 生成后刷新。")
    mt = p.stat().st_mtime
    hit = _cache.get(sp)
    if hit and hit[0] == mt:
        return hit[1]
    data = json.loads(p.read_text(encoding="utf-8"))
    _cache[sp] = (mt, data)
    return data


def info() -> dict:
    built = available()
    out = {"ready": bool(built), "species": [{"id": i, "cn": c} for i, c in SPECIES],
           "built": [{"id": i, "cn": dict(SPECIES).get(i, i)} for i in built], "libraries": {}}
    for sp in built:
        d = load(sp)
        out["libraries"][sp] = {
            "source": d.get("source"), "terms": d.get("nTerms"), "genes": d.get("genes"),
            "builtAt": d.get("built"), "ensembl": bool(d.get("ens2sym")),
        }
    return out


def _norm_ens(x: str) -> str:
    return str(x).strip().upper().split(".")[0]


def enrich(ids: list[str], species: str = "hsa", id_type: str = "ENSEMBL",
           aspect: str = "ALL", min_size: int = 5, max_size: int = 500,
           p_cut: float = 1.0, fc: dict[str, float] | None = None) -> dict:
    data = load(species)
    terms: dict = data.get("terms") or {}
    ens2sym: dict = data.get("ens2sym") or {}
    sym2ens: dict = data.get("sym2ens") or {}

    raw = [str(x).strip() for x in ids if str(x).strip()]
    id_type = (id_type or "ENSEMBL").upper()
    if id_type == "ENSEMBL":
        if not ens2sym:
            raise ValueError(
                f"{dict(SPECIES).get(species, species)} 没有内置 Ensembl 映射，"
                f"请把「ID 类型」改成 SYMBOL。")
        syms = [ens2sym.get(_norm_ens(x)) for x in raw]
        unknown = [x for x, s in zip(raw, syms) if not s]
        query = {s.upper() for s in syms if s}
    else:
        unknown = []
        query = {x.upper() for x in raw}

    want = (aspect or "ALL").upper()
    picked = {k: t for k, t in terms.items()
              if want in ("ALL", "") or t.get("a") == want}
    all_genes: set[str] = set()
    display: dict[str, str] = {}
    for t in picked.values():
        for g in t["g"]:
            all_genes.add(g.upper())
            display.setdefault(g.upper(), g)
    N = len(all_genes)
    query &= all_genes
    n = len(query)
    if n == 0:
        raise ValueError(
            "输入的 ID 一个都没对上 GO 注释。ENSEMBL 需要 ENSG00000… 形式（仅人支持），"
            "其他物种请切成 SYMBOL。")

    fc_map: dict[str, float] = {}
    if fc:
        for k, v in fc.items():
            sym = ens2sym.get(_norm_ens(k)) if id_type == "ENSEMBL" else str(k).strip()
            if sym and isinstance(v, (int, float)):
                fc_map[sym.upper()] = float(v)

    rows = []
    for go_id, t in picked.items():
        members = [g.upper() for g in t["g"]]
        M = len(members)
        if M < min_size or M > max_size:
            continue
        hit = sorted(query.intersection(members))
        k = len(hit)
        if k < 1:
            continue
        row = {
            "id": go_id,
            "name": t["n"],
            "aspect": t.get("a", "?"),
            "hits": k,
            "size": M,
            "richFactor": k / M,
            "geneRatio": f"{k}/{n}",
            "bgRatio": f"{M}/{N}",
            "p": hyper_sf(k, N, M, n),
            "symbols": [display.get(g, g) for g in hit],
            "compounds": [display.get(g, g) for g in hit],
            "ensembl": [sym2ens.get(g, "") for g in hit],
        }
        if fc_map:
            vals = [fc_map[g] for g in hit if g in fc_map]
            row["nUp"] = len([g for g in hit if fc_map.get(g, 0) > 0])
            row["nDown"] = len([g for g in hit if fc_map.get(g, 0) < 0])
            row["meanFC"] = round(sum(vals) / len(vals), 4) if vals else None
        rows.append(row)

    q = bh_adjust([r["p"] for r in rows])
    for r, qv in zip(rows, q):
        r["padj"] = qv
    rows.sort(key=lambda r: (r["p"], -r["hits"]))
    if p_cut < 1:
        rows = [r for r in rows if r["p"] <= p_cut]

    return {
        "species": species,
        "idType": id_type,
        "aspect": want or "ALL",
        "source": data.get("source"),
        "background": {"genes": N, "terms": len(picked)},
        "input": {"total": len(raw), "mapped": n,
                  "unknown": unknown[:20], "unknownCount": len(unknown)},
        "params": {"minSize": min_size, "maxSize": max_size, "pCut": p_cut},
        "rows": rows,
    }


def demo_ids(limit: int = 300) -> dict:
    """示例：与 data/enrichment/GO富集.xlsx 同源的一批 Ensembl ID + log2FC。"""
    import csv
    p = Path(__file__).resolve().parent / "data" / "go_demo.csv"
    rows = []
    if p.exists():
        with p.open(encoding="utf-8-sig") as f:
            for i, row in enumerate(csv.reader(f)):
                if i == 0 or not row or not row[0].strip():
                    continue
                item = {"id": row[0].strip()}
                if len(row) > 1 and row[1].strip():
                    try:
                        item["log2FC"] = float(row[1])
                    except ValueError:
                        pass
                rows.append(item)
    return {"rows": rows[:limit], "source": "data/enrichment/GO富集.xlsx"}
