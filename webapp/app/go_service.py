"""GO 富集（基因/蛋白）：本地快照 + 超几何 + BH。

与 KEGG 那套（app/kegg_service.py）的分工一样：统计在后端，出图在前端。
数据快照由 scripts/build_go_background.py 生成，每个物种一个 JSON：
    {"genes": 19795, "terms": {"GO:0006096": {"n": "glycolytic process", "a": "BP", "g": [...]}}}

口径：
  - 背景 N = 该物种所有被 GO 注释过的基因数；
  - 每个术语 M = 该术语注释到的基因数，k = 输入 ∩ M；
  - p 用超几何右尾，直接复用 kegg_service 里已与 scipy 对表过的实现；
  - 带 NOT 的注释在构建快照时已剔除（"不参与"不等于"参与"）。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .config import VAR_DIR
from .kegg_service import bh_adjust, hyper_sf

GO_DIR = VAR_DIR / "go"
UNIPROT_RE = re.compile(r"^[A-NR-Z][0-9][A-Z0-9]{3}[0-9]|[OPQ][0-9][A-Z0-9]{3}[0-9]|"
                        r"[A-NR-Z][0-9][A-Z0-9]{3}[0-9][A-Z0-9]{2}[0-9]$")

SPECIES_CN = {
    "hsa": "人 Homo sapiens", "mmu": "小鼠 Mus musculus", "rno": "大鼠 Rattus norvegicus",
    "dme": "果蝇 Drosophila melanogaster", "dre": "斑马鱼 Danio rerio", "bta": "牛 Bos taurus",
    "mcc": "猿猴 Macaca mulatta", "cfa": "犬 Canis lupus familiaris", "gga": "鸡 Gallus gallus",
}

_cache: dict[str, tuple[float, dict]] = {}


def snapshot_path(sp: str) -> Path:
    return GO_DIR / f"{sp}.json"


def available() -> list[str]:
    if not GO_DIR.exists():
        return []
    return sorted(p.stem for p in GO_DIR.glob("*.json"))


def load(sp: str) -> dict:
    p = snapshot_path(sp)
    if not p.exists():
        raise FileNotFoundError(
            f"{SPECIES_CN.get(sp, sp)} 的 GO 注释还没落地。运行 "
            f"python scripts/build_go_background.py --species {sp} 生成后刷新。")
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
        "species": [{"id": s, "cn": SPECIES_CN.get(s, s)} for s in SPECIES_CN],
        "built": [{"id": s, "cn": SPECIES_CN.get(s, s)} for s in built],
    }
    if built:
        d = load(built[0])
        out["builtAt"] = d.get("built")
        out["genes"] = d.get("genes")
        out["terms"] = len(d.get("terms") or {})
    return out


def _norm(acc: str) -> str:
    return str(acc).strip().upper().split("-")[0]


def enrich(ids, species: str = "hsa", min_size: int = 5, max_size: int = 2000, aspect: str = "ALL") -> dict:
    data = load(species)
    terms: dict = data.get("terms") or {}
    all_genes: set = set()
    for t in terms.values():
        all_genes.update(t["g"])
    N = len(all_genes)

    query = {_norm(x) for x in ids if str(x).strip()}
    query.discard("")
    unknown = sorted(query - all_genes)
    query &= all_genes
    n = len(query)
    if n == 0:
        raise ValueError("这些 ID 都不在该物种的 GO 注释里，检查是否为 UniProt accession（如 P04406）")

    rows = []
    for go_id, t in terms.items():
        if aspect in ("BP", "CC", "MF") and t.get("a") != aspect:
            continue
        members = t["g"]
        M = len(members)
        if M < min_size or M > max_size:
            continue
        hit = sorted(query.intersection(members))
        k = len(hit)
        if k < 1:
            continue
        rows.append({
            "id": go_id,
            "name": t.get("n", go_id),
            "aspect": t.get("a", "?"),
            "hits": k,
            "size": M,
            "richFactor": k / M,
            "p": hyper_sf(k, N, M, n),
            # 出图复用 KEGG 那套渲染器，字段名保持 compounds（其实是基因）
            "compounds": hit,
        })
    q = bh_adjust([r["p"] for r in rows])
    for r, qv in zip(rows, q):
        r["padj"] = qv
    rows.sort(key=lambda r: (r["p"], -r["hits"]))

    return {
        "species": species,
        "aspect": aspect,
        "background": {"genes": N, "terms": len(terms)},
        "input": {"total": len(query) + len(unknown), "mapped": n,
                  "unknown": unknown[:20], "unknownCount": len(unknown)},
        "rows": rows,
    }


def demo_ids(limit: int = 40) -> dict:
    """示例：取「糖酵解过程」注释到的基因，带上人为 log2FC。

    这条通路是刻意挑的，只为让图有明确结果；换成别的研究对象请直接上传自己的 ID 表。
    """
    data = load("hsa")
    terms = data.get("terms") or {}
    target = None
    for gid, t in terms.items():
        if (t.get("n") or "").lower() == "glycolytic process":
            target = t
            break
    genes = (target or {}).get("g", [])[:limit]
    if not genes:                       # 兜底：取注释基因最多的前 40 个
        genes = sorted(terms, key=lambda g: -len(terms[g]["g"]))[:0]
    rows = []
    for i, acc in enumerate(genes):
        rows.append({"id": acc, "log2FC": round(((i * 29) % 13 - 6) * 0.35, 3)})
    return {"rows": rows, "source": (target or {}).get("n", "")}
