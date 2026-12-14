"""靶点计算：配体相似性靶点预测（ChEMBL 相似化合物 → 已知活性 → 靶点聚合）。

TCMSP 那套用 DrugCLIP（蛋白-配体对比学习模型，需要蛋白结构/序列嵌入和预训练权重）。
本机没有那个模型，也不去假装有：这里走的是**配体端证据**——
1. 把输入 SMILES 丢给 ChEMBL 做相似性检索（≥70%），取最相似的一批已知化合物；
2. 拉这些化合物在 ChEMBL 里的活性记录（pChEMBL，即 -log10 摩尔活性），只留有数值的；
3. 按靶点聚合：取最强证据（pChEMBL 最高）与最大相似度，算一个证据分：
   score = pChEMBL × 相似度 + 0.1 × log(1+证据条数)；
4. 对**该分子自身的靶点分布**做 Z 标准化，得到 z-score——所以「≥4 高优先级、3.5–4 推荐」
   这套阈值语义与面板一致，但它衡量的是「这个靶点相对同一分子其它候选有多突出」，
   不是 DrugCLIP 的打分。这一点在页面和返回里都写明。

没查到相似化合物（阈值 70% 太严）时，返回空并建议调低阈值，不编靶点。
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "var" / "cache" / "target_calc"
CACHE_DAYS = 30

BASE = "https://www.ebi.ac.uk/chembl/api/data"
MAX_MOL = 50
DEFAULT_TOPK = 100
SIM_THR = 70          # 相似度阈值（%）
MAX_SIM_HITS = 40     # 每个分子取多少个相似化合物
MAX_ACT = 1000        # 单次拉多少条活性记录
HIGH_Z = 4.0
REC_Z = 3.5


class TargetCalcFailed(RuntimeError):
    pass


def _get(url: str) -> dict:
    key = hashlib.md5(url.encode()).hexdigest()[:18]
    CACHE.mkdir(parents=True, exist_ok=True)
    fp = CACHE / f"{key}.json"
    if fp.exists() and (time.time() - fp.stat().st_mtime) < CACHE_DAYS * 86400:
        try:
            return json.loads(fp.read_text(encoding="utf-8"))
        except ValueError:
            pass
    data = None
    last = ""
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers={
                "Accept": "application/json", "User-Agent": "kunai-platform/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
            break
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            last = type(exc).__name__
            time.sleep(1.2)
    if data is None:
        try:
            out = subprocess.run(
                ["curl", "-s", "--max-time", "70", "-H", "Accept: application/json", url],
                capture_output=True, timeout=90)
            if out.returncode == 0 and out.stdout:
                data = json.loads(out.stdout.decode("utf-8", "ignore"))
        except Exception as exc:  # noqa: BLE001
            last = type(exc).__name__
    if data is None:
        raise TargetCalcFailed(f"ChEMBL 查询失败（{last}）。网络或代理异常，稍后重试。")
    fp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def validate(text: str) -> dict:
    from .admet import _standardize, split_smiles
    smis = split_smiles(text)[:MAX_MOL]
    rows = []
    for i, s in enumerate(smis, 1):
        mol, err = _standardize(s)
        rows.append({"id": i, "smiles": s, "ok": mol is not None,
                     "error": "" if mol else (err or "无法解析"),
                     "canonical": Chem.MolToSmiles(mol) if mol else ""})
    bad = [x for x in rows if not x["ok"]]
    return {"count": len(rows), "ok": len(rows) - len(bad), "failed": len(bad),
            "limit": MAX_MOL, "rows": rows,
            "trimmed": len(split_smiles(text)) > MAX_MOL}


def _targets_meta(ids: list[str]) -> dict[str, dict]:
    """靶点注释。和活性一样，__in 里混一个坏 ID 就会整批返回 0，所以对半拆。"""
    out: dict[str, dict] = {}

    def fetch(chunk: list[str]) -> None:
        if not chunk:
            return
        q = ";".join(chunk)
        d = _get(f"{BASE}/target.json?target_chembl_id__in={q}&limit=100")
        ts = d.get("targets") or []
        if not ts:
            if len(chunk) == 1:
                return
            mid = len(chunk) // 2
            fetch(chunk[:mid])
            fetch(chunk[mid:])
            return
        for t in ts:
            comp = (t.get("target_components") or [{}])[0]
            gene = ""
            for syn in comp.get("target_component_synonyms", []):
                if syn.get("syn_type") == "GENE_SYMBOL":
                    gene = syn.get("component_synonym", "")
                    break
            out[t["target_chembl_id"]] = {
                "uniprot": comp.get("accession", ""),
                "gene": gene,
                "protein": t.get("pref_name") or comp.get("component_description", ""),
                "organism": t.get("organism", ""),
            }

    for i in range(0, len(ids), 25):
        fetch(ids[i:i + 25])
    return out


OT_URL = "https://api.platform.opentargets.org/api/v4/graphql"


def known_drug_targets(chembl_ids: list[str]) -> dict[str, dict]:
    """Open Targets 的「已知药物机制」：药物 → 作用靶点 + 作用方式。

    这是查表，不是预测：输入分子如果本身就是已上市/在研药物，它的机制靶点属于硬证据。
    OT 只有药物侧接口，所以先用 ChEMBL 相似性里相似度 100% 的那几个 ID 去查。
    """
    out: dict[str, dict] = {}
    for cid in chembl_ids[:3]:
        q = ('{ drug(chemblId: "%s") { id name mechanismsOfAction { rows '
             '{ actionType targets { approvedSymbol } } } } }' % cid)
        payload = json.dumps({"query": q})
        key = hashlib.md5(payload.encode()).hexdigest()[:18]
        fp = CACHE / f"ot_{key}.json"
        data = None
        if fp.exists() and (time.time() - fp.stat().st_mtime) < CACHE_DAYS * 86400:
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
            except ValueError:
                data = None
        if data is None:
            try:
                req = urllib.request.Request(
                    OT_URL, data=payload.encode(),
                    headers={"Content-Type": "application/json",
                             "User-Agent": "kunai-platform/1.0"})
                with urllib.request.urlopen(req, timeout=45) as r:
                    data = json.loads(r.read().decode("utf-8", "ignore"))
                fp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            except Exception:  # noqa: BLE001 - OT 挂了不影响 ChEMBL 主流程
                continue
        drug = ((data or {}).get("data") or {}).get("drug") or {}
        _add_mechanisms(out, drug, cid)
    return out


def _add_mechanisms(out: dict, drug: dict, cid: str) -> None:
    for row in (drug.get("mechanismsOfAction") or {}).get("rows") or []:
        for target in row.get("targets") or []:
            sym = (target.get("approvedSymbol") or "").strip()
            if sym and sym not in out:
                out[sym] = {"drug": drug.get("name", cid), "action": row.get("actionType") or "",
                            "chembl": drug.get("id", cid)}


def _activities(ids: list[str]) -> list[dict]:
    """批量拉活性。__in 里只要混进一个 ChEMBL 不认的 ID，整条查询会静默返回 0 条，
    所以拿到 0 就对半拆开重查，最后落到单个 ID——比整批作废好。"""
    if not ids:
        return []
    q = ";".join(ids)          # 分号不能编码成 %3B，否则 __in 失效
    d = _get(f"{BASE}/activity.json?molecule_chembl_id__in={q}"
             f"&pchembl_value__isnull=false&limit={MAX_ACT}")
    if d.get("activities"):
        return d["activities"]
    if len(ids) == 1:
        return []
    mid = len(ids) // 2
    return _activities(ids[:mid]) + _activities(ids[mid:])


def predict_one(smiles: str, top_k: int = DEFAULT_TOPK, sim_thr: int = SIM_THR,
                *, db: dict | None = None) -> dict:
    from .admet import _standardize
    mol, err = _standardize(smiles)
    if mol is None:
        return {"smiles": smiles, "rows": [], "error": err or "无法解析", "n_ligands": 0}
    canonical = Chem.MolToSmiles(mol)
    enc = urllib.parse.quote(canonical, safe="")
    try:
        sim = db if db else _get(f"{BASE}/similarity/{enc}/{sim_thr}.json?limit={MAX_SIM_HITS}")
    except TargetCalcFailed as exc:
        return {"smiles": canonical, "rows": [], "error": str(exc), "n_ligands": 0}
    mols = sim.get("molecules") or []
    if not mols:
        return {"smiles": canonical, "rows": [],
                "error": f"ChEMBL 里没有相似度 ≥{sim_thr}% 的已知化合物，调低阈值或换结构类似物",
                "n_ligands": 0}

    sim_map = {}
    for m in mols:
        cid = m.get("molecule_chembl_id")
        if cid:
            sim_map[cid] = float(m.get("similarity") or 0) / 100.0

    # 相似度 100% 的即同一化合物，用它去查 OT 的已知药物机制
    exact = [cid for cid, v in sim_map.items() if v >= 0.999][:3]
    known = {}
    if db:
        drug = db["drug"]
        if drug["id"] in exact:
            _add_mechanisms(known, drug, drug["id"])
    elif exact:
        known = known_drug_targets(exact)

    ids = list(sim_map)[:MAX_SIM_HITS]
    try:
        acts = db["activities"] if db else _activities(ids)
    except TargetCalcFailed as exc:
        return {"smiles": canonical, "rows": [], "error": str(exc), "n_ligands": len(ids)}

    agg: dict[str, dict] = {}
    for a in acts:
        # 细胞系、组织及整生物的活性记录不能作为单个蛋白的直接证据。
        if a.get("bao_label") in {"cell-based format", "tissue-based format", "organism-based format"}:
            continue
        tid = a.get("target_chembl_id")
        p = a.get("pchembl_value")
        if not tid or p in (None, ""):
            continue
        try:
            pv = float(p)
        except (TypeError, ValueError):
            continue
        s = sim_map.get(a.get("molecule_chembl_id"), 0.7)
        org = a.get("target_organism") or ""
        rec = agg.setdefault(tid, {"pmax": 0.0, "sim": 0.0, "n": 0, "sum": 0.0,
                                   "protein": a.get("target_pref_name") or "", "org": org})
        rec["pmax"] = max(rec["pmax"], pv)
        rec["sim"] = max(rec["sim"], s)
        rec["n"] += 1
        rec["sum"] += pv * s
    if not agg:
        return {"smiles": canonical, "rows": [],
                "error": "相似化合物没有带数值的活性记录", "n_ligands": len(ids)}

    rows = []
    for tid, rec in agg.items():
        # 「Unchecked」是 ChEMBL 给未分类靶点的占位名，进表只会干扰判读
        if (rec["protein"] or "").strip().lower() in ("unchecked", "non-protein target", ""):
            continue
        score = rec["pmax"] * rec["sim"] + 0.1 * math.log1p(rec["n"])
        rows.append({"target_id": tid, "uniprot": "", "gene": "",
                     "protein": rec["protein"], "organism": rec["org"],
                     "score": score, "pmax": round(rec["pmax"], 2),
                     "sim": round(rec["sim"] * 100, 1), "n_evidence": rec["n"]})
    # 先补齐注释再按基因符号合并机制证据，避免重复计入同一靶点。
    if not db:
        try:
            meta = _targets_meta([r["target_id"] for r in sorted(
                rows, key=lambda r: -r["score"])[:25]])
        except TargetCalcFailed:
            meta = {}
        for row in rows:
            info = meta.get(row["target_id"])
            if info:
                row["uniprot"] = info["uniprot"]
                row["gene"] = info["gene"]
                row["organism"] = row["organism"] or info["organism"]
    # 已知药物机制靶点：直接加分并打标，让它们排在前面
    for r in rows:
        k = known.get(r.get("gene", ""))
        if k:
            r["known_drug"] = k["drug"]
            r["action"] = k["action"]
            r["score"] = r["score"] + 2.0
    # OT 说它是机制靶点、但 ChEMBL 活性表里没有的，补一行
    have = {r.get("gene") for r in rows}
    for sym, k in known.items():
        if sym in have:
            continue
        rows.append({"target_id": "", "uniprot": "", "gene": sym,
                     "protein": "已知药物机制靶点（Open Targets）", "organism": "Homo sapiens",
                     "score": 7.0 + 2.0, "pmax": None, "sim": 100.0, "n_evidence": 0,
                     "known_drug": k["drug"], "action": k["action"]})
    scores = np.array([r["score"] for r in rows], dtype=float)
    z = ((scores - scores.mean()) / scores.std()) if len(scores) > 2 and scores.std() > 0 \
        else np.zeros_like(scores)
    for r, zv in zip(rows, z):
        r["z_score"] = round(float(zv), 3)
        # 已知药物机制是人工策展的硬证据，直接判「高优先」，不跟着 Z 走
        r["grade"] = ("高优先" if r.get("known_drug") else
                      ("高优先" if zv >= HIGH_Z else ("推荐" if zv >= REC_Z else "参考")))
        r["score"] = round(r["score"], 3)
        r.setdefault("known_drug", "")
        r.setdefault("action", "")
    rows.sort(key=lambda x: (not x.get("known_drug"), -x["z_score"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    keep = rows[:max(1, top_k)]
    return {"smiles": canonical, "rows": keep, "error": "",
            "n_ligands": len(ids), "n_targets": len(rows)}


def run(text: str, top_k: int = DEFAULT_TOPK, sim_thr: int = SIM_THR,
        *, local_example: bool = False) -> dict:
    from .admet import split_smiles
    smis = split_smiles(text)[:MAX_MOL]
    if not smis:
        raise ValueError("没有可解析的 SMILES")
    db = None
    if local_example:
        from .analysis_examples import snapshot
        db = snapshot("target")
        if smis != [db["smiles"]] or sim_thr != 70:
            raise ValueError("本地快照仅覆盖示例化合物与 70% 相似度，请重新载入示例")
    out, t0 = [], time.time()
    for i, s in enumerate(smis, 1):
        r = predict_one(s, top_k, sim_thr, db=db)
        r["id"] = i
        out.append(r)
    rows = sum(len(x["rows"]) for x in out)
    n_ok = sum(1 for x in out if x["rows"])
    return {
        "results": out,
        "n_mol": len(out), "n_ok": n_ok, "n_rows": rows,
        "top_k": top_k, "sim_thr": sim_thr,
        "high": sum(1 for x in out for r in x["rows"] if r["grade"] == "高优先"),
        "rec": sum(1 for x in out for r in x["rows"] if r["grade"] == "推荐"),
        "seconds": round(time.time() - t0, 1),
        "note": ((db["source"] + " · 本地快照，未补充外部基因注释。" if db else "") +
                 "做法是配体端证据聚合：ChEMBL 相似性检索（≥" + str(sim_thr)
                 + "%）→ 相似化合物的 pChEMBL 活性 → 按靶点取最强证据并做 Z 标准化。"
                 "z-score 衡量该靶点在**同一分子**候选里的突出程度，阈值语义与面板一致，"
                 "但不是 DrugCLIP 的模型分。相似化合物越少、z 越不可靠，"
                 "建议优先看 gene 与证据条数都实在的靶点。"),
    }


def manifest() -> dict:
    return {
        "max_molecules": MAX_MOL,
        "default_topk": DEFAULT_TOPK,
        "sim_threshold": SIM_THR,
        "high_z": HIGH_Z,
        "rec_z": REC_Z,
        "source": "ChEMBL API（similarity + activity + target）",
        "unavailable": "DrugCLIP 模型（蛋白-配体对比学习，需预训练权重与蛋白嵌入），本机未部署",
        "columns": ["input_id", "smiles", "rank", "uniprot_id", "gene_symbol",
                    "protein_name", "z_score", "errors"],
    }
