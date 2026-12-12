"""突变棒棒糖图的结构域注释：按基因名查 UniProt，取 DOMAIN / REGION 的位置。

为什么要后端代理：浏览器直连 rest.uniprot.org 会被 CORS 拦，而且一次查一个基因、
几十次点击就把请求打满。这里做一层缓存（app/data/domain_cache），查过的基因不再出网。

口径
----
* 优先用 UniProt 的 **DOMAIN**（语义清楚、数量少）；
* DOMAIN 为空时退到 **REGION**，并过滤掉 "Interaction with …" / "Disordered" /
  "Required for …" 这类交互与无序区——它们不是结构域，画上去只会把结构条塞满；
* 拿不到任何注释时返回空列表，前端降级为"全长条"，不报错。

注意：g3viz 用的是 Pfam 家族（PSI-PBI、Pkinase 这类短名），UniProt 用的是
PROSITE/InterPro 的命名（PI3K-ABD、PI3K/PI4K catalytic）。两边位置基本一致，
名字不同，写图注时说明来源即可。
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parent / "data" / "domain_cache"
API = "https://rest.uniprot.org/uniprotkb/search"
TIMEOUT = 25

FEAT_RE = re.compile(r'(DOMAIN|REGION)\s+(\d+)\.\.(\d+);\s*/note="([^"]*)"')
NOISE = ("interaction with", "disordered", "required for", "region of interest")


def _cache_path(gene: str, taxon: int) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", gene)
    return CACHE_DIR / f"{safe}_{taxon}.json"


def domains(gene: str, taxon: int = 9606) -> dict:
    """返回 {gene, accession, length, name, domains:[{name,start,end,kind}], fromCache}。"""
    gene = (gene or "").strip()
    if not gene:
        raise ValueError("缺少基因名")
    cache = _cache_path(gene, taxon)
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        data["fromCache"] = True
        return data

    q = urllib.parse.quote(f"(gene_exact:{gene}) AND (organism_id:{taxon}) AND (reviewed:true)")
    url = (f"{API}?query={q}&fields=accession,protein_name,length,ft_domain,ft_region"
           f"&format=tsv&size=1")
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        raise ValueError("访问 UniProt 失败（" + type(e).__name__ + "）：结构域注释需要联网，"
                         "查过的基因会缓存，断网时只能命中缓存") from e

    lines = [ln for ln in raw.replace("\r\n", "\n").split("\n") if ln.strip()]
    if len(lines) < 2:
        data = {"gene": gene, "accession": None, "length": None, "name": None,
                "domains": [], "fromCache": False, "note": "该基因在 UniProt 未找到 reviewed 条目"}
        _save(cache, data)
        return data

    head = lines[0].split("\t")
    vals = lines[1].split("\t")
    row = dict(zip(head, vals))
    acc = (row.get("Entry") or "").strip()
    try:
        length = int(row.get("Length") or 0)
    except ValueError:
        length = 0
    pname = (row.get("Protein names") or "").split(" (")[0].strip()

    dom_txt = row.get("Domain [FT]") or ""
    reg_txt = row.get("Region") or ""

    doms = []
    for kind, txt, strict in (("domain", dom_txt, False), ("region", reg_txt, True)):
        for m in FEAT_RE.finditer(txt):
            start, end, note = int(m.group(2)), int(m.group(3)), m.group(4).strip()
            if not note:
                continue
            if strict and any(n in note.lower() for n in NOISE):
                continue
            if end <= start:
                continue
            doms.append({"name": note, "start": start, "end": end, "kind": kind})

    # 只保留 DOMAIN 有内容时不画 REGION：两者叠在一起会看不清
    if any(d["kind"] == "domain" for d in doms):
        doms = [d for d in doms if d["kind"] == "domain"]
    doms.sort(key=lambda d: d["start"])
    if not doms and length:
        doms = [{"name": gene, "start": 1, "end": length, "kind": "full"}]

    data = {"gene": gene, "accession": acc or None, "length": length or None,
            "name": pname or None, "domains": doms, "fromCache": False,
            "note": "" if doms else "该条目没有可用的结构域注释，已降级为全长条"}
    _save(cache, data)
    return data


def _save(cache: Path, data: dict) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def info() -> dict:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return {"ready": True, "endpoint": API, "cached": len(list(CACHE_DIR.glob("*.json")))}
