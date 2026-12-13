"""KEGG 通路富集（基因版）：本地快照 + 超几何 + BH。

与 app/kegg_service.py 的分工：
  - kegg_service.py 是**代谢物**富集（化合物 C 号，200 多条参考通路）；
  - 本文件是**基因**富集（人 320 / 小鼠 302 条通路，符号为键），给转录组差异基因用。

快照由 scripts/build_kegg_gene_background.py 生成（Enrichr 的 KEGG 快照，rest.kegg.jp 不通）：
    webapp/var/kegg_gene/hsa.json
    {"pathways": {"ABC transporters": {"g": ["ABCA1", ...]}},
     "ens2sym": {...}, "sym2ens": {...}}        # 仅人：HGNC 提供 Ensembl ↔ 符号

口径
  - 背景 N = 所有保留通路基因的并集（不含 map01100/01110/01120 这类总览图，
    Enrichr 的 KEGG 库本来也不含它们）；
  - p 用超几何右尾，复用 kegg_service 里与 scipy 对表过的实现；BH 校正；
  - RichFactor = k / M；GeneRatio = k/n、BgRatio = M/N（与 clusterProfiler 写法一致）。
"""
from __future__ import annotations

import json
from pathlib import Path

from .config import VAR_DIR
from .kegg_service import bh_adjust, hyper_sf

DIR = VAR_DIR / "kegg_gene"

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


def storey_q(pvals: list[float], lam: float = 0.5) -> list[float]:
    """Storey q 值（单点 λ 版）：π0 = #{p > λ} / (m(1−λ))，q = π0 · BH。

    qvalue 包用 λ 平滑样条估 π0，这里只取 λ=0.5 一个点；π0 触顶 1 时 q 与 padj 相同。
    富集条目少（<20 条）时 π0 估不稳，qvalue 与 padj 哪个都别单独当结论。
    """
    m = len(pvals)
    if not m:
        return []
    pi0 = sum(1 for p in pvals if p > lam) / (m * (1.0 - lam))
    pi0 = min(1.0, max(1.0 / m, pi0))
    return [min(1.0, pi0 * q) for q in bh_adjust(pvals)]


def available() -> list[str]:
    if not DIR.exists():
        return []
    return sorted(p.stem for p in DIR.glob("*.json"))


def load(sp: str = "hsa") -> dict:
    p = DIR / f"{sp}.json"
    if not p.exists():
        cn = dict(SPECIES).get(sp, sp)
        raise FileNotFoundError(
            f"{cn} 的 KEGG 通路注释还没落地。KEGG 官方 REST 在当前网络下不通，"
            f"目前只内置了人和小鼠；运行 python scripts/build_kegg_gene_background.py 可补齐已支持的两个物种。")
    mt = p.stat().st_mtime
    hit = _cache.get(sp)
    if hit and hit[0] == mt:
        return hit[1]
    data = json.loads(p.read_text(encoding="utf-8"))
    _cache[sp] = (mt, data)
    return data


def info() -> dict:
    built = available()
    out = {
        "ready": bool(built),
        "species": [{"id": i, "cn": c} for i, c in SPECIES],
        "built": [{"id": i, "cn": dict(SPECIES).get(i, i)} for i in built],
        "libraries": {},
    }
    for sp in built:
        d = load(sp)
        out["libraries"][sp] = {
            "library": d.get("library"), "pathways": d.get("nPathways"),
            "genes": d.get("genes"), "builtAt": d.get("built"),
            "ensembl": bool(d.get("ens2sym")),
        }
    return out


def _norm_ens(x: str) -> str:
    return str(x).strip().upper().split(".")[0]


def enrich(ids: list[str], species: str = "hsa", id_type: str = "ENSEMBL",
           min_size: int = 5, max_size: int = 1000, p_cut: float = 1.0,
           fc: dict[str, float] | None = None) -> dict:
    data = load(species)
    paths: dict = data.get("pathways") or {}
    ens2sym: dict = data.get("ens2sym") or {}
    sym2ens: dict = data.get("sym2ens") or {}

    raw = [str(x).strip() for x in ids if str(x).strip()]
    id_type = (id_type or "ENSEMBL").upper()

    if id_type == "ENSEMBL":
        if not ens2sym:
            raise ValueError(
                f"{dict(SPECIES).get(species, species)} 没有内置 Ensembl 映射，"
                f"请把「ID 类型」改成 SYMBOL（人或小鼠都可以用 SYMBOL）。")
        syms = [ens2sym.get(_norm_ens(x)) for x in raw]
        unknown = [x for x, s in zip(raw, syms) if not s]
        query = {s.upper() for s in syms if s}
    else:
        unknown = []
        query = {x.upper() for x in raw}

    all_genes: set[str] = set()
    display: dict[str, str] = {}          # 大写键 → 原始写法（小鼠是 Abca2 这种首字母大写）
    for p in paths.values():
        for g in p["g"]:
            all_genes.add(g.upper())
            display.setdefault(g.upper(), g)
    N = len(all_genes)
    query &= all_genes
    n = len(query)
    if n == 0:
        raise ValueError(
            "输入的 ID 一个都没对上 KEGG 通路。人/小鼠要 SYN 写法（ABCA1），"
            "ENSEMBL 需要 ENSG00000… 形式，且只对人开放。")

    # log2FC 也按符号归一到通路
    fc_map: dict[str, float] = {}
    if fc:
        for k, v in fc.items():
            sym = ens2sym.get(_norm_ens(k)) if id_type == "ENSEMBL" else str(k).strip()
            if sym and isinstance(v, (int, float)):
                fc_map[sym.upper()] = float(v)

    rows = []
    for name, p in paths.items():
        members = [g.upper() for g in p["g"]]
        M = len(members)
        if M < min_size or M > max_size:
            continue
        hit = sorted(query.intersection(members))
        k = len(hit)
        if k < 1:
            continue
        ups = [g for g in hit if fc_map.get(g, 0) > 0]
        dns = [g for g in hit if fc_map.get(g, 0) < 0]
        row = {
            "id": name,
            "name": name,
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
            row["nUp"] = len(ups)
            row["nDown"] = len(dns)
            row["meanFC"] = round(sum(vals) / len(vals), 4) if vals else None
        rows.append(row)

    q = bh_adjust([r["p"] for r in rows])
    qv_storey = storey_q([r["p"] for r in rows])
    for r, qv, sv in zip(rows, q, qv_storey):
        r["padj"] = qv
        r["qvalue"] = sv
    rows.sort(key=lambda r: (r["p"], -r["hits"]))
    if p_cut < 1:
        rows = [r for r in rows if r["p"] <= p_cut]

    return {
        "species": species,
        "idType": id_type,
        "library": data.get("library"),
        "background": {"genes": N, "pathways": len(paths)},
        "input": {"total": len(raw), "mapped": n,
                  "unknown": unknown[:20], "unknownCount": len(unknown)},
        "params": {"minSize": min_size, "maxSize": max_size, "pCut": p_cut},
        "rows": rows,
    }


def demo_ids(limit: int = 300) -> dict:
    """示例：与 data/enrichment/kegg2.xlsx 同源的一批 Ensembl ID + log2FC。"""
    import csv
    p = Path(__file__).resolve().parent / "data" / "kegg2_demo.csv"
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
    return {"rows": rows[:limit], "source": "data/enrichment/kegg2.xlsx"}
