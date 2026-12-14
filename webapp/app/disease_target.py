"""疾病-靶点预测（Disease–Target Prediction）：本地执行，数据取 Open Targets Platform v4。

为什么不是照抄云端那套「CTD + TTD + Open Targets」三源合并：
- CTD 的基因-疾病全库（CTD_genes_diseases.tsv.gz）实测 3.25 GB，本机不下载、不做一次性索引；
- TTD 需要学术授权账号，拿不到原始表；
- Open Targets 是开放的 GraphQL 接口（无需 key），且它本身就把遗传关联、表达、文献、
  通路、已知药物、动物模型这些证据分开给出（datasourceScores），
  正好对应面板上的「多源证据」页——所以这里的「多源」是同一个库内的多类证据，
  不是三个库拼起来。CTD / TTD 在界面上明确标「未接入」，不假装有。

口径：
- 疾病名先经内置中英词典转英文（只做翻译与同义扩展，不含任何关联数据），
  再用 Open Targets 的 search 命中标准疾病实体（MONDO / EFO / Orphanet）；
- 疾病→靶点：`disease.associatedTargets`，score = overall association score，降序；
- 靶点→疾病：`target.associatedDiseases`，score 同上；
- 一个输入可命中多个实体时取匹配度最高者，其余在同义词里列出，供人工换选；
- 全部结果按 7 天落盘缓存（var/cache/disease_target），重跑不再打网络。
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "var" / "cache" / "disease_target"
DICT_PATH = Path(__file__).resolve().parent / "data" / "disease_cn.json"
CACHE_DAYS = 7

OT_URL = "https://api.platform.opentargets.org/api/v4/graphql"
MAX_INPUT = 3
LIMITS = [1000, 2000, 5000, 0]  # 0 = 无限制


# HGNC protein-coding_gene.txt，2026-12-14 下载，取 Approved 记录的 symbol 列。
@lru_cache(maxsize=1)
def _coding_genes() -> frozenset[str]:
    with gzip.open(DICT_PATH.with_name("hgnc_protein_coding.txt.gz"), "rt", encoding="utf8") as f:
        return frozenset(line.strip().upper() for line in f if line.strip())



CJK = re.compile(r"[\u4e00-\u9fff]")


class DiseaseTargetFailed(RuntimeError):
    pass


# ---------------------------------------------------------------- 词典与输入

def _dict() -> dict[str, list[str]]:
    try:
        raw = json.loads(DICT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in raw.items() if not k.startswith("_") and isinstance(v, list)}


def dict_size() -> int:
    return len(_dict())


def to_english(name: str) -> tuple[str, str]:
    """中文病名转英文。返回 (检索词, 命中方式)；命中不了抛 ValueError。"""
    name = (name or "").strip()
    if not name:
        raise ValueError("疾病名为空")
    if not CJK.search(name):
        return name, "原文"
    table = _dict()
    if name in table:
        return table[name][0], "词典精确"
    # 「慢性萎缩性胃炎」里含「胃炎」也算沾边，但只认最长的那个键，避免短词乱命中
    hits = [k for k in table if k in name]
    if hits:
        best = max(hits, key=len)
        return table[best][0], f"词典近似（{best}）"
    raise ValueError(
        f"「{name}」不在内置中英词典里（共 {dict_size()} 条）。"
        "请直接输入英文标准名，例如 atherosclerosis、diabetic nephropathy。")


# ---------------------------------------------------------------- 网络

def _post(query: str, variables: dict | None = None) -> dict:
    payload = json.dumps({"query": query, "variables": variables or {}})
    key = hashlib.md5(payload.encode()).hexdigest()[:18]
    CACHE.mkdir(parents=True, exist_ok=True)
    fp = CACHE / f"{key}.json"
    if fp.exists() and (time.time() - fp.stat().st_mtime) < CACHE_DAYS * 86400:
        try:
            return json.loads(fp.read_text(encoding="utf-8"))
        except ValueError:
            pass

    body = payload.encode("utf-8")
    data = None
    last = ""
    for _ in range(2):
        try:
            req = urllib.request.Request(
                OT_URL, data=body,
                headers={"Content-Type": "application/json",
                         "User-Agent": "kunai-platform/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
            break
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            last = type(exc).__name__
            time.sleep(1.2)
    if data is None:
        # 这台机器走代理隧道，urllib 偶尔吃 502；curl 走同一代理更稳
        try:
            out = subprocess.run(
                ["curl", "-s", "--max-time", "70", "-X", "POST", OT_URL,
                 "-H", "Content-Type: application/json",
                 "--data-binary", payload],
                capture_output=True, timeout=90)
            if out.returncode == 0 and out.stdout:
                data = json.loads(out.stdout.decode("utf-8", "ignore"))
        except Exception as exc:  # noqa: BLE001
            last = type(exc).__name__
    if data is None:
        raise DiseaseTargetFailed(
            f"Open Targets 查询失败（{last}）。网络或代理异常，稍后重试；"
            "已缓存过的疾病不受影响。")
    if data.get("errors"):
        msg = data["errors"][0].get("message") or "GraphQL 报错"
        raise DiseaseTargetFailed(f"Open Targets 返回错误：{msg}")

    fp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def _search(q: str, entity: str) -> list[dict]:
    d = _post(
        "query($q:String!){ search(queryString:$q, entityNames:[\"" + entity + "\"])"
        "{ hits { id name entity } } }", {"q": q})
    return ((d.get("data") or {}).get("search") or {}).get("hits") or []


def status() -> dict:
    """连通性：用一次极小的查询探活，缓存 10 分钟。"""
    try:
        hits = _search("hypertension", "disease")
        return {"ok": bool(hits), "source": "Open Targets Platform",
                "url": "https://platform.opentargets.org", "msg": "预测服务可用"}
    except DiseaseTargetFailed as exc:
        return {"ok": False, "source": "Open Targets Platform",
                "url": "https://platform.opentargets.org", "msg": str(exc)}


# ---------------------------------------------------------------- 实体解析

def resolve_disease(name: str, *, hits: list[dict] | None = None) -> dict:
    en, via = to_english(name)
    en = en.strip()
    if re.match(r"^(MONDO|EFO|Orphanet|DOID|HP)_?\d", en, re.I):
        d = _post("query($id:String!){ disease(efoId:$id){ id name } }",
                  {"id": en.replace("_", "_")})
        dis = (d.get("data") or {}).get("disease")
        if not dis:
            raise ValueError(f"疾病实体 {en} 不存在")
        return {"input": name, "query": en, "via": via, "id": dis["id"],
                "name": dis["name"], "score": 1.0, "candidates": []}

    if hits is None:
        hits = _search(en, "disease")
    if not hits:
        raise ValueError(f"Open Targets 找不到与「{en}」匹配的疾病，换个标准英文名试试")
    # 英文检索词与命中名完全一致时直接用，避免「atherosclerosis」被更长的近义词抢走
    exact = [x for x in hits if x["name"].lower() == en.lower()]
    best = exact[0] if exact else hits[0]
    return {"input": name, "query": en, "via": via, "id": best["id"],
            "name": best["name"], "score": 1.0,
            "candidates": [{"id": x["id"], "name": x["name"]} for x in hits[1:6]]}


def resolve_target(symbol: str) -> dict:
    sym = (symbol or "").strip()
    if not sym:
        raise ValueError("靶点符号为空")
    if sym.upper().startswith("ENSG"):
        d = _post("query($id:String!){ target(ensemblId:$id){ id approvedSymbol approvedName } }",
                  {"id": sym.upper()})
        t = (d.get("data") or {}).get("target")
        if not t:
            raise ValueError(f"靶点 {sym} 不存在")
        return t
    hits = _search(sym, "target")
    if not hits:
        raise ValueError(f"Open Targets 找不到基因符号「{sym}」")
    exact = [x for x in hits if (x.get("name") or "").upper() == sym.upper()]
    if not exact:
        raise ValueError(f"未精确匹配基因符号 {sym}，请从联想列表选择标准符号")
    best = exact[0]
    d = _post("query($id:String!){ target(ensemblId:$id){ id approvedSymbol approvedName } }",
              {"id": best["id"]})
    t = (d.get("data") or {}).get("target")
    if not t:
        raise ValueError(f"靶点 {sym} 解析失败")
    return t


def _associations(entity: str, identifier: str, limit: int, pages: list | None) -> tuple[list, int]:
    """固定页宽查询。评分相同的记录有时跨页重复，按稳定 ID 补齐并核对总量。"""
    if limit < 0:
        raise ValueError("返回条数不能为负数")
    if pages is not None:
        rows = [r for page in pages for r in page["rows"]]
        count = pages[0]["count"]
        if len(rows) != count:
            raise ValueError("本地关联数据不完整，请更新快照")
        return rows[:limit or None], count

    if entity == "disease":
        field, relation = "target", "associatedTargets"
        query = ("query($id:String!,$i:Int!,$n:Int!){ disease(efoId:$id){"
                 " associatedTargets(page:{index:$i,size:$n}){ count"
                 " rows { score target { id approvedSymbol approvedName } } } } }")
    else:
        field, relation = "disease", "associatedDiseases"
        query = ("query($id:String!,$i:Int!,$n:Int!){ target(ensemblId:$id){"
                 " associatedDiseases(page:{index:$i,size:$n}){ count"
                 " rows { score disease { id name } } } } }")
    unique = {}
    total = None
    for width in (2500, 2100, 3000):
        size = min(width, limit or width)
        page = 0
        while True:
            result = _post(query, {"id": identifier, "i": page, "n": size})
            block = ((result.get("data") or {}).get(entity) or {}).get(relation)
            if not block or "count" not in block:
                raise DiseaseTargetFailed("关联查询缺少记录总数，请重试")
            if total is not None and total != block["count"]:
                raise DiseaseTargetFailed("分页期间数据总量发生变化，请重新查询")
            total = block["count"]
            wanted = min(limit or total, total)
            for row in block["rows"]:
                unique[row[field]["id"]] = row
            page += 1
            if page * size >= wanted:
                break
        if len(unique) >= wanted:
            rows = sorted(unique.values(), key=lambda r: (-r["score"], r[field]["id"]))
            return rows[:wanted], total
    raise DiseaseTargetFailed(f"关联数据分页不完整，去重后仅 {len(unique)} 条，请缩小范围重试")


def _local_disease(name: str) -> dict:
    from .analysis_examples import snapshot

    db = snapshot("disease")
    if name != db["name"]:
        raise ValueError("本地快照仅覆盖示例疾病，请重新载入示例")
    return db


# ---------------------------------------------------------------- 疾病 → 靶点

def disease_targets(names: list[str], limit: int = 1000, *, local_example: bool = False) -> dict:
    names = list(dict.fromkeys(n.strip() for n in names if n.strip()))
    if len(names) > MAX_INPUT:
        raise ValueError("最多选择 3 个疾病")
    if limit < 0:
        raise ValueError("返回条数不能为负数")
    if not names:
        raise ValueError("至少选择 1 个疾病")

    if local_example and len(names) != 1:
        raise ValueError("本地快照仅支持示例疾病")
    db = _local_disease(names[0]) if local_example else None
    resolved, failed = [], []
    for n in names:
        try:
            resolved.append(resolve_disease(n, hits=db["hits"] if db else None))
        except (ValueError, DiseaseTargetFailed) as exc:
            failed.append({"input": n, "error": str(exc)})
    if not resolved:
        raise ValueError("；".join(x["error"] for x in failed) or "疾病名无法解析")

    per, pool = [], {}
    for dis in resolved:
        got, n_total = _associations("disease", dis["id"], limit, db["pages"] if db else None)
        rows = []
        for i, r in enumerate(got, 1):
            t = r.get("target") or {}
            g = (t.get("approvedSymbol") or "").strip()
            if not g:
                continue
            rows.append({"rank": i, "target_id": t.get("id", ""), "gene": g,
                         "target_name": t.get("approvedName", ""),
                         "score": round(float(r.get("score") or 0), 6)})
            prev = pool.get(g)
            if prev is None or rows[-1]["score"] > prev["score"]:
                pool[g] = {"target_id": rows[-1]["target_id"], "gene": g,
                           "target_name": rows[-1]["target_name"],
                           "score": rows[-1]["score"],
                           "hits": sorted(set((prev or {}).get("hits", [])) | {dis["name"]})}
            else:
                prev["hits"] = sorted(set(prev["hits"]) | {dis["name"]})

        per.append({"disease": dis, "rows": rows, "count": n_total,
                    "kept": len(rows)})

    summary = sorted(pool.values(), key=lambda x: (-x["score"], x["gene"]))
    return {
        "mode": "disease_to_targets",
        "inputs": names,
        "resolved": resolved,
        "failed": failed,
        "limit": limit,
        "per_disease": per,
        "rows": summary,
        "n_rows": len(summary),
        "n_tables": sum(p["count"] for p in per),
        "sources": [db["source"] if db else "Open Targets Platform"],
        "note": ((db["source"] + " · 本地快照。" if db else "") + "score 为 Open Targets overall association score（0–1，已综合遗传关联、"
                 "表达、文献、通路、已知药物等证据）。同一基因在多个疾病下出现时取最高分，"
                 "命中疾病数给出交集线索。"),
    }


# ---------------------------------------------------------------- 靶点 → 疾病

def target_diseases(symbols: list[str], limit: int = 1000, *, local_example: bool = False) -> dict:
    symbols = list(dict.fromkeys(s.strip().upper() for s in symbols if s.strip()))
    if limit < 0 or len(symbols) > MAX_INPUT:
        raise ValueError("最多选择 3 个靶点，返回条数须为非负数")
    if not symbols:
        raise ValueError("至少输入 1 个靶点")

    db = None
    if local_example:
        from .analysis_examples import snapshot
        db = snapshot("disease")
        if not set(symbols) <= db["reverse"].keys():
            raise ValueError("本地快照仅覆盖示例靶点，请重新载入示例")
    resolved, failed = [], []
    for s in symbols:
        try:
            resolved.append(db["reverse"][s]["target"] if db else resolve_target(s))
        except (ValueError, DiseaseTargetFailed) as exc:
            failed.append({"input": s, "error": str(exc)})
    if not resolved:
        raise ValueError("；".join(x["error"] for x in failed) or "靶点无法解析")

    per, pool = [], {}
    for t in resolved:
        pages = db["reverse"][t["approvedSymbol"]]["pages"] if db else None
        got, n_total = _associations("target", t["id"], limit, pages)
        rows = []
        for i, r in enumerate(got, 1):
            dis = r.get("disease") or {}
            if not dis.get("name"):
                continue
            sc = round(float(r.get("score") or 0), 6)
            rows.append({"rank": i, "disease_id": dis.get("id", ""),
                         "disease": dis.get("name", ""), "score": sc})
            key = dis.get("id") or dis.get("name")
            prev = pool.get(key)
            if prev is None:
                pool[key] = {"disease_id": dis.get("id", ""), "disease": dis.get("name", ""),
                             "score": sc, "hits": [t["approvedSymbol"]]}
            else:
                prev["score"] = max(prev["score"], sc)
                prev["hits"] = sorted(set(prev["hits"]) | {t["approvedSymbol"]})
        per.append({"target": t, "rows": rows, "count": n_total, "kept": len(rows)})

    summary = sorted(pool.values(), key=lambda x: (-x["score"], x["disease"]))
    return {
        "mode": "targets_to_diseases",
        "inputs": symbols,
        "resolved": resolved,
        "failed": failed,
        "limit": limit,
        "per_target": per,
        "rows": summary,
        "n_rows": len(summary),
        "n_tables": sum(p["count"] for p in per),
        "sources": [db["source"] if db else "Open Targets Platform"],
        "note": ((db["source"] + " · 本地快照。" if db else "") + "score 为 Open Targets overall association score。命中靶点数 = 该疾病在本次输入"
                 "的靶点里出现过几次，用于判读多靶点共同指向的疾病。"),
    }


# ---------------------------------------------------------------- 多源证据

DATASET_CN = {
    "genetic_association": "遗传关联",
    "genetic_literature": "遗传文献",
    "somatic_mutation": "体细胞突变",
    "known_drug": "已知药物",
    "clinical_precedence": "临床先例",
    "affected_pathway": "通路 / 系统生物学",
    "reactome": "Reactome 通路",
    "rna_expression": "RNA 表达",
    "expression_atlas": "表达图谱",
    "literature": "文献（EuropePMC）",
    "europepmc": "EuropePMC 文献",
    "animal_model": "动物模型",
    "gene_burden": "基因负荷",
    "gwas_credible_sets": "GWAS 可信集",
    "uniprot_literature": "UniProt 文献",
    "uniprot_variants": "UniProt 变异",
    "crispr_screen": "CRISPR 筛选",
    "cancer_gene_census": "肿瘤基因普查",
}


def _label(ds: str) -> str:
    if ds in DATASET_CN:
        return DATASET_CN[ds]
    return ds.replace("_", " ").title()


def evidence(disease_name: str, symbols: list[str] | None = None, top: int = 10,
             *, local_example: bool = False) -> dict:
    db = _local_disease(disease_name) if local_example else None
    dis = resolve_disease(disease_name, hits=db["hits"] if db else None)
    symbols = list(dict.fromkeys(s.strip().upper() for s in symbols or [] if s.strip()))
    if len(symbols) > 8:
        raise ValueError("一次最多指定 8 个靶点")
    top = max(1, min(top, 25))
    if db:
        rows = [r for page in db["pages"] for r in page["rows"]]
        by_key = {}
        for row in rows:
            t = row["target"]
            by_key[t["id"]] = t
            by_key.setdefault(t["approvedSymbol"].upper(), t)
        unknown = [s for s in symbols if s not in by_key]
        if unknown:
            raise ValueError("本地快照未收录以下靶点，请核对符号或切换在线查询：" + "、".join(unknown))
        targets = [by_key[s] for s in symbols] if symbols else [r["target"] for r in rows[:top]]
    else:
        targets = [resolve_target(s) for s in symbols]
        # 直接在疾病关联中按 Ensembl ID 筛选，避免截断靶点的反向疾病列表。
        query = ("query($id:String!,$ids:[String!],$n:Int!){ disease(efoId:$id){ "
                 "associatedTargets(Bs:$ids,page:{index:0,size:$n}){ rows { score "
                 "target { id approvedSymbol approvedName } datasourceScores { id score } } } } }")
        result = _post(query, {"id": dis["id"], "ids": [t["id"] for t in targets] or None,
                               "n": len(targets) or top})
        block = ((result.get("data") or {}).get("disease") or {}).get("associatedTargets")
        if not block:
            raise DiseaseTargetFailed("未收到疾病关联证据，请稍后重试")
        rows = block["rows"]
        if not targets:
            targets = [row["target"] for row in rows]
    hits = {r["target"]["id"]: r for r in rows}
    out = []
    for t in {t["id"]: t for t in targets}.values():
        hit = hits.get(t["id"])
        out.append({
            "gene": t["approvedSymbol"], "target_id": t["id"],
            "target_name": t.get("approvedName", ""),
            "score": round(float(hit["score"]), 6) if hit else None,
            "found": bool(hit),
            "datasources": sorted(
                [{"id": x["id"], "label": _label(x["id"]),
                  "score": round(float(x.get("score") or 0), 6)}
                 for x in (hit or {}).get("datasourceScores", []) if x.get("score")],
                key=lambda x: -x["score"]),
        })
    source = db["source"] if db else "Open Targets Platform"
    return {"mode": "evidence", "disease": dis, "targets": out, "source": source,
            "note": source + "。关联评分和各来源证据分数分别展示。未命中表示本次查询未返回该关联。"}


def _gene_set(text: str) -> set[str]:
    tokens = re.split(r"[\s,;，；]+", text.strip("\ufeff \r\n\t").upper())
    if tokens[0] in {"GENE", "GENES", "SYMBOL", "GENE_SYMBOL", "基因符号"}:
        tokens = tokens[1:]
    return {s for s in tokens if s}


def overlap(disease_name: str, target_text: str, limit: int = 5000, *,
            background: str = "", local_example: bool = False) -> dict:
    """在同一可测背景中，按基因符号去重，进行单侧超几何富集检验。"""
    from scipy.stats import hypergeom

    custom = bool(background.strip())
    universe = _gene_set(background) if custom else _coding_genes()
    if not universe or (custom and any(not re.fullmatch(r"[A-Z0-9][A-Z0-9_.-]*", g) for g in universe)):
        raise ValueError("请提供有效的背景基因符号，每行一个或用逗号分隔")
    genes = _gene_set(target_text)
    mine = genes & universe
    if not mine:
        raise ValueError("输入靶点与背景基因没有交集，请检查基因符号和背景范围")
    dis = disease_targets([disease_name], limit, local_example=local_example)
    d_genes = {r["gene"].upper(): r for r in dis["rows"] if r["gene"].upper() in universe}
    if not d_genes:
        raise ValueError("所选背景内没有疾病关联基因，请检查背景或调整疾病靶点范围")
    shared = sorted(mine & d_genes.keys(), key=lambda g: (-d_genes[g]["score"], g))
    M, n, N, k = len(universe), len(d_genes), len(mine), len(shared)
    expected = n * N / M
    label = "自定义可测基因" if custom else "HGNC 蛋白编码基因（2026-12-14）"
    return {
        "mode": "overlap", "disease": dis["resolved"][0],
        "source": dis["sources"][0], "limit": limit, "universe": M, "background": label,
        "excluded_input": sorted(genes - universe), "excluded_disease": dis["n_rows"] - n,
        "n_input": N, "n_disease": n, "n_shared": k,
        "expected": expected, "fold": k / expected,
        "p_value": float(hypergeom.sf(k - 1, M, n, N)),
        "rows": [dict(gene=g, target_id=d_genes[g]["target_id"],
                      target_name=d_genes[g]["target_name"], score=d_genes[g]["score"]) for g in shared],
        "only_disease": n - k, "only_mine": N - k,
        "note": (f"{dis['sources'][0]}。背景为{label}，共 {M:,} 个。两组均限于背景内并按符号去重。"
                 "倍数为观察交集与期望交集之比。单侧超几何检验给出本次富集的原始 p 值。"),
    }


# ---------------------------------------------------------------- 目录

def manifest() -> dict:
    return {
        "max_input": MAX_INPUT,
        "limits": LIMITS,
        "dict_size": dict_size(),
        "universe": len(_coding_genes()),
        "sources": [
            {"id": "opentargets", "name": "Open Targets Platform", "ok": True,
             "detail": "GraphQL 公开接口，无需 key；结果缓存 7 天"},
            {"id": "ctd", "name": "CTD", "ok": False,
             "detail": "基因-疾病全库 3.25 GB，未做离线初始化"},
            {"id": "ttd", "name": "TTD", "ok": False,
             "detail": "需学术授权账号，无法取原始表"},
        ],
        "datasets": DATASET_CN,
    }
