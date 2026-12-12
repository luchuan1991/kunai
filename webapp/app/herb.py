"""HERB 中药数据库本地索引。

数据来源：`data/herb/` 下的 HERB v2 文本表（成分 44,595 / 靶点 15,515 / 药材 6,892 /
方剂 6,743 / 疾病 30,170 / 文献 / 临床试验 / 实验）。

用途是**查表补值**，不是重新计算：命中 HERB 的成分直接给出官方的 OB、Drug-likeness、
分子量与 LogP，省得自己再预测一遍。命中不了才回落到本地规则。

**一个必须注意的尺度差异**：
HERB 的 `Drug_likeness` 值域 0.006–0.945、中位 0.446，与 TCMSP 的 DL（0.01–0.05）
不是同一把尺。所以这里输出的 DL 会带 `source` 标记，使用者要按自己引用的数据库
选阈值——把 TCMSP 的 0.18 套在 HERB 的 DL 上会放行 57% 的成分。

覆盖情况（v2 表实测）：OB 26.8%（11,958 条）、DL 与 SMILES 69.4%（30,964 条）。
"""

from __future__ import annotations

import pickle
import time
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "herb"
CACHE = Path(__file__).resolve().parents[2] / "var" / "cache" / "herb.pkl"

INGREDIENT = DATA / "HERB_ingredient_info_v2.txt"
TARGET = DATA / "HERB_target_info_v2.txt"
HERB = DATA / "HERB_herb_info_v2.txt"
FORMULA = DATA / "HERB_formula_info_v2.txt"
DISEASE = DATA / "HERB_disease_info_v2.txt"


def _num(v):
    try:
        f = float(str(v).strip())
        return f if f == f else None          # 过滤 NaN
    except (TypeError, ValueError):
        return None


def _read_tsv(path: Path, keep: dict[str, str]) -> list[dict]:
    """按列名取子集，避免把 22 MB 全塞进内存。"""
    import csv
    if not path.exists():
        return []
    out = []
    with path.open(encoding="utf-8", errors="ignore") as fh:
        rd = csv.DictReader(fh, delimiter="\t")
        if not rd.fieldnames:
            return []
        for row in rd:
            rec = {}
            for src, dst in keep.items():
                rec[dst] = (row.get(src) or "").strip()
            out.append(rec)
    return out


def build(force: bool = False) -> dict:
    if CACHE.exists() and not force:
        try:
            return pickle.loads(CACHE.read_bytes())
        except Exception:
            pass

    t0 = time.time()
    ing = _read_tsv(INGREDIENT, {
        "Ingredient_id": "id", "Ingredient_name": "name", "Canonical_smiles": "smiles",
        "InChIKey": "inchikey", "MolWt": "mw", "MolLogP": "logp", "NumHAcceptors": "hba",
        "NumHDonors": "hbd", "NumRotatableBonds": "rbn", "Drug_likeness": "dl",
        "OB_score": "ob", "Molecular_formula": "formula", "CAS_id": "cas",
        "TCMSP_id": "tcmsp", "PubChem_id": "pubchem",
    })

    by_key: dict[str, dict] = {}
    by_smiles: dict[str, dict] = {}
    for r in ing:
        rec = {
            "id": r["id"], "name": r["name"],
            "mw": _num(r["mw"]), "logp": _num(r["logp"]),
            "hba": _num(r["hba"]), "hbd": _num(r["hbd"]), "rbn": _num(r["rbn"]),
            "dl": _num(r["dl"]), "ob": _num(r["ob"]),
            "formula": r["formula"], "cas": r["cas"],
            "tcmsp": r["tcmsp"], "pubchem": r["pubchem"],
            "smiles": r["smiles"], "source": "HERB",
        }
        if r["inchikey"]:
            by_key[r["inchikey"].upper()] = rec
        if r["smiles"]:
            by_smiles.setdefault(r["smiles"], rec)

    targets = _read_tsv(TARGET, {
        "Target_id": "id", "Gene_symbol": "gene", "Protein_name": "protein",
        "Type_of_gene": "type", "Entrez_id": "entrez", "HGNC_id": "hgnc",
        "TTD_target_type": "ttd",
    })
    herbs = _read_tsv(HERB, {
        "Herb_id": "id", "Herb_cn_name": "cn", "Herb_pinyin_name": "pinyin",
        "Herb_en_name": "en", "Herb_latin_name": "latin", "Properties": "prop",
        "Meridians": "meridian", "Toxicity": "toxicity", "TCMSP_id": "tcmsp",
    })
    formulas = _read_tsv(FORMULA, {
        "Formula_id": "id", "Formula_cn_name": "cn", "Formula_pinyin_name": "pinyin",
        "Formula_en_name": "en", "Herbs_in_Chinese": "herbs",
        "Indications_in_English": "indication", "Syndromes_in_Chinese": "syndrome",
    })
    diseases = _read_tsv(DISEASE, {
        "Disease_id": "id", "Disease_name": "name", "DisGeNET_id": "disgenet",
        "MeSH_id": "mesh", "ICD10_id": "icd10", "OMIM_id": "omim",
    })

    data = {
        "ingredients": {"n": len(ing), "by_key": by_key, "by_smiles": by_smiles},
        "targets": targets, "herbs": herbs, "formulas": formulas, "diseases": diseases,
        "built": time.strftime("%Y-%m-%d %H:%M"),
        "seconds": round(time.time() - t0, 1),
    }
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(pickle.dumps(data, protocol=4))
    return data


_LOADED: dict | None = None


def load() -> dict:
    global _LOADED
    if _LOADED is None:
        _LOADED = build()
    return _LOADED


def lookup(smiles: str = "", inchikey: str = "") -> dict | None:
    """按 InChIKey 优先、SMILES 兜底查成分。返回 None 表示 HERB 没有这条。"""
    lib = load()["ingredients"]
    if inchikey:
        rec = lib["by_key"].get(inchikey.upper())
        if rec:
            return rec
    if smiles:
        rec = lib["by_smiles"].get(smiles)
        if rec:
            return rec
    return None


def lookup_by_name(name: str) -> dict | None:
    q = (name or "").strip().lower()
    if not q:
        return None
    for rec in load()["ingredients"]["by_key"].values():
        if rec["name"].lower() == q:
            return rec
    return None


def stats() -> dict:
    lib = load()
    ing = lib["ingredients"]
    n = ing["n"]
    n_ob = sum(1 for r in ing["by_key"].values() if r["ob"] is not None)
    n_dl = sum(1 for r in ing["by_key"].values() if r["dl"] is not None)
    return {
        "available": INGREDIENT.exists(),
        "n_ingredients": n, "n_indexed": len(ing["by_key"]),
        "n_with_ob": n_ob, "n_with_dl": n_dl,
        "n_targets": len(lib["targets"]), "n_herbs": len(lib["herbs"]),
        "n_formulas": len(lib["formulas"]), "n_diseases": len(lib["diseases"]),
        "built": lib["built"],
        "note": "HERB 的 Drug_likeness 与 TCMSP 的 DL 尺度不同（中位 0.446 vs 0.01–0.05），阈值需分别设定",
    }
