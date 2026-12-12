"""PPI 蛋白互作网络：调 STRING REST API 取互作边 + 算连接度。

为什么走在线接口而不是内置快照
------------------------------
STRING v12 的 9606.protein.links 全表压缩后 300+ MB，27 个蛋白只会用到其中极小一块；
按需查询更合理。代价是需要联网，所以做了本地缓存（同一批 ID + 参数只请求一次），
断网时若缓存命中仍可出图。

接口（https://string-db.org/help/api/）
  /api/tsv/get_string_ids  ID → STRING 内部 ID + preferredName（基因名）
  /api/tsv/network         输入集内部的互作边（required_score 为千分制，400=中置信度）

注意：STRING 的 score 是 0–1000 的整数，前端图例里显示为除掉 1000 的概率；
本模块只做"取边 + 计数"，不做显著性推断——PPI 网络本身不是统计检验。
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parent / "data" / "ppi_cache"
API = "https://string-db.org/api/tsv"
TIMEOUT = 45
MAX_IDS = 400               # STRING network 接口上限 500，留余量

SPECIES = {
    "human": ("9606", "人 (Homo sapiens)"),
    "mouse": ("10090", "小鼠 (Mus musculus)"),
    "rat": ("10116", "大鼠 (Rattus norvegicus)"),
    "fly": ("7227", "果蝇 (Drosophila melanogaster)"),
    "zebrafish": ("7955", "斑马鱼 (Danio rerio)"),
    "cow": ("9913", "牛 (Bos taurus)"),
    "macaque": ("9544", "猕猴 (Macaca mulatta)"),
    "dog": ("9615", "犬 (Canis lupus familiaris)"),
    "chicken": ("9031", "鸡 (Gallus gallus)"),
}


def info() -> dict:
    """前端启动时调用：支持哪些物种、缓存了多少批结果。"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return {
        "ready": True,
        "species": [{"key": k, "taxon": v[0], "label": v[1]} for k, v in SPECIES.items()],
        "idTypes": ["uniprot", "symbol"],
        "maxIds": MAX_IDS,
        "cached": len(list(CACHE_DIR.glob("*.json"))),
        "endpoint": API,
    }


def _tsv(url: str) -> list[dict]:
    """取 TSV 并转成 list[dict]；网络错误统一换成一句人话。"""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001 — 上游异常类型太多，统一转成 ValueError
        raise ValueError(
            "访问 STRING 失败（" + type(e).__name__ + "）。该工具需要联网访问 string-db.org；"
            "若本机无外网，可先在有网环境跑一次，结果会缓存到 app/data/ppi_cache。"
        ) from e
    lines = [ln for ln in raw.replace("\r\n", "\n").split("\n") if ln.strip()]
    if not lines:
        return []
    head = lines[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in lines[1:]]


def _cache_key(ids: list[str], taxon: str, id_type: str, min_score: int,
               fc: dict[str, float] | None = None) -> Path:
    """同一批 ID + 参数只请求一次；log2FC 也进 key，否则换颜色会命中旧图。"""
    sig = "\x1f".join(ids) + f"|{taxon}|{id_type}|{min_score}"
    if fc:
        sig += "|" + ",".join(f"{k}={v}" for k, v in sorted(fc.items()))
    h = hashlib.sha1(sig.encode()).hexdigest()[:16]
    return CACHE_DIR / f"ppi_{taxon}_{h}.json"


def network(ids: list[str], species: str = "human", id_type: str = "uniprot",
            min_score: int = 400, use_cache: bool = True,
            log2fc: dict[str, float] | None = None) -> dict:
    """输入蛋白列表 → 节点（含连接度、可选 log2FC）+ 边。

    log2fc 的 key 用输入时的 ID（大小写不敏感），值会贴到对应的基因名节点上。
    """
    ids = [str(i).strip() for i in ids if str(i).strip()]
    if not ids:
        raise ValueError("没有输入蛋白 ID")
    if len(ids) > MAX_IDS:
        raise ValueError(f"输入 {len(ids)} 个，超过单次上限 {MAX_IDS} 个；请先按差异显著性筛一批")
    seen, uniq = set(), []
    for i in ids:
        k = i.upper()
        if k not in seen:
            seen.add(k)
            uniq.append(i)

    species = (species or "human").lower()
    if species not in SPECIES:
        raise ValueError(f"不支持的物种：{species}，可选 {list(SPECIES)}")
    taxon, _ = SPECIES[species]
    min_score = max(150, min(1000, int(min_score)))

    # log2FC 按输入 ID 归一（大小写不敏感），后续贴到基因名节点上
    fc = {k.upper(): v for k, v in (log2fc or {}).items()}
    cache = _cache_key([i.upper() for i in uniq], taxon, id_type, min_score, fc)
    if use_cache and cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        data["meta"]["fromCache"] = True
        return data

    # --- 1) ID → STRING 内部 ID 与基因名 ---
    # 注意：该接口默认不回显输入 ID，只有 queryIndex；加 echo_query=1 才会带 queryItem 列
    q = urllib.parse.quote("\r".join(uniq))
    mapped = _tsv(f"{API}/get_string_ids?identifiers={q}&species={taxon}"
                  f"&limit=1&echo_query=1&caller_identity=kunai")
    id2name: dict[str, str] = {}
    for row in mapped:
        name = (row.get("preferredName") or "").strip()
        if not name:
            continue
        item = (row.get("queryItem") or "").strip()
        if item:
            id2name[item.upper()] = name
            continue
        try:
            idx = int(row.get("queryIndex") or -1)
        except ValueError:
            idx = -1
        if 0 <= idx < len(uniq):
            id2name[uniq[idx].upper()] = name

    # log2FC 贴到基因名上
    name2fc: dict[str, float] = {}
    for raw_id, name in id2name.items():
        if raw_id in fc and fc[raw_id] is not None:
            name2fc[name] = fc[raw_id]
    use_fc = bool(name2fc)

    # --- 2) 输入集内部的互作边 ---
    edges_raw = _tsv(f"{API}/network?identifiers={q}&species={taxon}"
                     f"&required_score={min_score}&caller_identity=kunai")

    edges: list[dict] = []
    seen_edge: set[tuple] = set()
    for row in edges_raw:
        a = (row.get("preferredName_A") or "").strip()
        b = (row.get("preferredName_B") or "").strip()
        if not a or not b:
            continue
        k = tuple(sorted((a, b)))
        if k in seen_edge:
            continue
        seen_edge.add(k)
        try:
            score = float(row.get("score") or 0)
        except ValueError:
            score = 0.0
        edges.append({"source": a, "target": b, "score": round(score, 3)})

    deg: dict[str, int] = {}
    for e in edges:
        deg[e["source"]] = deg.get(e["source"], 0) + 1
        deg[e["target"]] = deg.get(e["target"], 0) + 1

    # 节点取"输入的基因名"并集（孤立蛋白也要出现，否则看不出它是孤岛）
    nodes: list[dict] = []
    for i in uniq:
        name = id2name.get(i.upper())
        if not name:
            continue
        nodes.append({"id": name, "degree": deg.get(name, 0),
                      "log2FC": name2fc.get(name)})
    # 边上出现但输入映射没覆盖的（极少见），补进来
    have = {n["id"] for n in nodes}
    for e in edges:
        for nm in (e["source"], e["target"]):
            if nm not in have:
                have.add(nm)
                nodes.append({"id": nm, "degree": deg.get(nm, 0),
                              "log2FC": name2fc.get(nm)})

    nodes.sort(key=lambda n: (-n["degree"], n["id"]))
    data = {
        "meta": {
            "nInput": len(ids), "nUnique": len(uniq), "nMapped": len(id2name),
            "nNodes": len(nodes), "nEdges": len(edges),
            "nIsolated": sum(1 for n in nodes if n["degree"] == 0),
            "species": species, "taxon": taxon, "idType": id_type,
            "minScore": min_score, "fromCache": False, "hasLog2FC": use_fc,
            "log2FCRange": [round(min(name2fc.values()), 3), round(max(name2fc.values()), 3)] if use_fc else None,
            "fetchedAt": time.strftime("%Y-%m-%d %H:%M"),
        },
        "nodes": nodes,
        "edges": edges,
    }
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # 缓存写失败不影响本次出图
    return data


def demo() -> dict:
    """示例：人源 27 个 UniProt ID（与 static/tools/ppi/demo.csv 同源）。"""
    ids = [
        "Q86X27", "Q9C0D6", "P36543", "Q99418", "Q9NYI0", "Q8N5M4", "P14672", "Q9UJY5",
        "Q96I51", "P62987", "O14653", "P54762", "Q9H8Y8", "Q96QD9", "P08581", "Q9H853",
        "Q7Z4S6", "Q00610", "P31689", "Q68CZ1", "Q02045", "P49770", "P56192", "Q92733",
        "P43405", "P63151", "Q9H0U4",
    ]
    return {"rows": [{"id": i, "log2FC": None} for i in ids]}
