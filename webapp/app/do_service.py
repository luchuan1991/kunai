"""DO 富集（疾病本体）：本地快照 + 超几何 + BH。

与 GO / KEGG 那套分工一致：统计在后端，出图在前端。
快照由 scripts/build_do_background.py 生成：
    webapp/var/do/hsa.json
    {"genes": 8229, "terms": {"DOID:1612": {"n": "breast cancer", "g": ["ENSG..."]}}}

口径
  - 背景 N = 至少被一个 DO 术语注释到的基因数（去重）；
  - 术语 M = 该术语注释到的基因数（直接注释，不沿 is_a 向上传播，
    否则 disease / cancer 这类父术语会把所有子类基因吞掉、p 值必然显著）；
  - 输入用 Ensembl gene ID（ENSG…，也接受带版本号 .12 的写法）；
  - RichFactor = k / M（命中数 / 该术语背景基因数），与平台展示一致；
  - p 用超几何右尾，复用 kegg_service 里已与 scipy 对表过的实现；BH 校正。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .config import VAR_DIR
from .kegg_service import bh_adjust, hyper_sf

DO_DIR = VAR_DIR / "do"
ENSG_RE = re.compile(r"^ENSG\d{11}$")

_cache: dict[str, tuple[float, dict]] = {}


def snapshot_path(sp: str = "hsa") -> Path:
    return DO_DIR / f"{sp}.json"


def available() -> list[str]:
    if not DO_DIR.exists():
        return []
    return sorted(p.stem for p in DO_DIR.glob("*.json"))


def load(sp: str = "hsa") -> dict:
    p = snapshot_path(sp)
    if not p.exists():
        raise FileNotFoundError(
            "DO 注释快照还没落地。把 HDO.db 里的 HDO.sqlite 放到 webapp/var/do/，"
            "再运行 python scripts/build_do_background.py 生成后刷新。")
    mt = p.stat().st_mtime
    hit = _cache.get(sp)
    if hit and hit[0] == mt:
        return hit[1]
    data = json.loads(p.read_text(encoding="utf-8"))
    _cache[sp] = (mt, data)
    return data


def info() -> dict:
    built = available()
    out = {"ready": bool(built), "species": [{"id": "hsa", "cn": "人 Homo sapiens"}], "built": built}
    if built:
        d = load(built[0])
        out["builtAt"] = d.get("built")
        out["source"] = d.get("source")
        out["genes"] = d.get("genes")
        out["terms"] = d.get("nTerms") or len(d.get("terms") or {})
    return out


def _norm(x: str) -> str:
    """ENSG00000121410.12 → ENSG00000121410；也容忍大小写与空白。"""
    s = str(x).strip().upper()
    s = s.split(".")[0]
    return s


def enrich(ids: list[str], min_size: int = 5, max_size: int = 500,
           p_cut: float = 1.0, top: int = 0, *, demo: bool = False) -> dict:
    if demo:
        # 独立教学背景仅用于固定模拟 ID，用户上传始终查真实快照。
        if ids != _demo_query():
            raise ValueError("教学背景只支持内置示例。")
        data = _demo_background()
    else:
        data = load("hsa")
    terms: dict = data.get("terms") or {}
    sym: dict = data.get("sym") or {}
    all_genes: set[str] = set()
    for t in terms.values():
        all_genes.update(t["g"])
    N = len(all_genes)

    query = {_norm(x) for x in ids if str(x).strip()}
    query.discard("")
    unknown = sorted(query - all_genes)
    query &= all_genes
    n = len(query)
    if n == 0:
        raise ValueError("这些 ID 都不在 DO 注释里。本页要 Ensembl gene ID（ENSG00000…），"
                         "不是基因符号，也不是 UniProt。")

    rows = []
    for doid, t in terms.items():
        members = t["g"]
        M = len(members)
        if M < min_size or M > max_size:
            continue
        hit = sorted(query.intersection(members))
        k = len(hit)
        if k < 1:
            continue
        symbols = [sym.get(g, g) for g in hit]
        rows.append({
            "id": doid,
            "name": t["n"],
            "hits": k,
            "size": M,
            "richFactor": k / M,
            "geneRatio": f"{k}/{n}",
            "bgRatio": f"{M}/{N}",
            "p": hyper_sf(k, N, M, n),
            "genes": hit,
            "symbols": symbols,
            # 出图复用 KEGG 那套渲染器（柱/气泡/网络/圈图），它读 compounds 当叶子节点
            "compounds": symbols,
        })

    q = bh_adjust([r["p"] for r in rows])
    for r, qv in zip(rows, q):
        r["padj"] = qv
    rows.sort(key=lambda r: (r["p"], -r["hits"]))
    if p_cut < 1:
        rows = [r for r in rows if r["p"] <= p_cut]
    if top and top > 0:
        rows = rows[:top]

    return {
        "species": "demo" if demo else "hsa",
        "background": {"genes": N, "terms": len(terms)},
        "input": {"total": len(query) + len(unknown), "mapped": n,
                  "unknown": unknown[:20], "unknownCount": len(unknown)},
        "params": {"minSize": min_size, "maxSize": max_size, "pCut": p_cut},
        "rows": rows,
    }


def _demo_query() -> list[str]:
    return [f"DEMO{i:03d}" for i in range(1, 21)]


def _demo_background() -> dict:
    terms = {}
    for i, start in enumerate((1, 4, 7, 10, 13, 16, 19, 34, 49, 64, 79), 1):
        terms[f"DEMO:{i}"] = {
            "n": f"模拟术语 {i:02d}",
            "g": [f"DEMO{j:03d}" for j in range(start, start + 16)],
        }
    return {"terms": terms}


def demo_ids(limit: int = 200) -> dict:
    """示例：与 data/enrichment/DO富集.xlsx 同源的一批 Ensembl ID（前 limit 个）。"""
    if not snapshot_path().exists():
        return {"demo": True, "rows": [{"id": x} for x in _demo_query()], "source": "本地模拟注释"}
    import csv
    p = Path(__file__).resolve().parent / "data" / "do_demo.csv"
    ids: list[str] = []
    if p.exists():
        with p.open(encoding="utf-8-sig") as f:
            for i, row in enumerate(csv.reader(f)):
                if i == 0:
                    continue
                if row and row[0].strip():
                    ids.append(row[0].strip())
    return {"rows": [{"id": x} for x in ids[:limit]], "source": "data/enrichment/DO富集.xlsx"}
