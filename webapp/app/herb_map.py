"""药材-成分映射：把 HERB 的 4.4 万成分挂到具体药材上。

HERB v2 的成分表没有「属于哪味药」这一列，方剂库也不带成分，所以本地一直缺这层关系。
这里做的是**可导入的映射层**：

支持的输入（放进 `data/herb/mapping/` 即自动生效）
1. `<拼音>_ingredients.xlsx` —— TCMSP 单味药导出（列含 MOL_ID / molecule_name / ob / dl / mw / alogp）；
2. `herb_ingredient.tsv|csv` —— 自定义两列表：herb（中文）、ingredient（名称或 MOL_ID），可带 smiles 列。

拼音与中文名靠 HERB 药材表（Herb_pinyin_name）对齐，"Mahuang" ≈ "Ma Huang" → 麻黄。

为什么要这层：有了它，复方君臣佐使才能给出「每味药几个活性成分」，方剂大数据才能做
「成分—属性—类药性/毒性提示」的药理解析。没有它，那些格子只能空着。
"""

from __future__ import annotations

import csv
import pickle
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAPDIR = ROOT / "data" / "herb" / "mapping"
CACHE = ROOT / "var" / "cache" / "herb_map.pkl"
HERB_DIR = ROOT / "data" / "herb"


def _pinyin_key(s: str) -> str:
    return re.sub(r"[^a-z]", "", (s or "").lower())


def _herb_index() -> dict[str, str]:
    """拼音 → 中文名，取 HERB 药材表。"""
    out: dict[str, str] = {}
    fp = HERB_DIR / "HERB_herb_info_v2.txt"
    if not fp.exists():
        return out
    with open(fp, encoding="utf-8", errors="ignore") as f:
        head = f.readline().rstrip("\n").split("\t")
        try:
            i_cn = head.index("Herb_cn_name")
            i_py = head.index("Herb_pinyin_name")
        except ValueError:
            return out
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) <= max(i_cn, i_py):
                continue
            cn = p[i_cn].strip()
            py = _pinyin_key(p[i_py])
            if cn and py:
                out.setdefault(py, cn)
    return out


def _inchikey_smiles() -> dict[str, str]:
    """InChIKey → SMILES。TCMSP 的查询器表只有 InChIKey，没有 SMILES，
    靠这一层把 SMILES 补回来，ADMET 才有得算。"""
    out: dict[str, str] = {}
    fp = HERB_DIR / "HERB_ingredient_info_v2.txt"
    if not fp.exists():
        return out
    with open(fp, encoding="utf-8", errors="ignore") as f:
        head = f.readline().rstrip("\n").split("\t")
        try:
            i_k = head.index("InChIKey")
            i_s = head.index("Canonical_smiles")
        except ValueError:
            return out
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) <= max(i_k, i_s):
                continue
            k = p[i_k].strip().upper()
            smi = p[i_s].strip()
            if k and k != "NA" and smi and smi != "NA":
                out.setdefault(k, smi)
    return out


def _ingredient_smiles() -> dict[str, str]:
    """MOL/TCMSP id → SMILES，取 HERB 成分表，用来给成分补 ADMET 预测。"""
    out: dict[str, str] = {}
    fp = HERB_DIR / "HERB_ingredient_info_v2.txt"
    if not fp.exists():
        return out
    with open(fp, encoding="utf-8", errors="ignore") as f:
        head = f.readline().rstrip("\n").split("\t")
        try:
            i_t = head.index("TCMSP_id")
            i_s = head.index("Canonical_smiles")
        except ValueError:
            return out
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) <= max(i_t, i_s):
                continue
            tid = p[i_t].strip()
            smi = p[i_s].strip()
            if tid and tid != "NA" and smi and smi != "NA":
                out[tid] = smi
    return out


def build(force: bool = False) -> dict:
    if CACHE.exists() and not force:
        try:
            return pickle.loads(CACHE.read_bytes())
        except Exception:  # noqa: BLE001
            pass

    t0 = time.time()
    py2cn = _herb_index()
    herbs: dict[str, list[dict]] = {}
    sources = []

    if MAPDIR.exists():
        for fp in sorted(MAPDIR.glob("*_ingredients.xlsx")):
            stem = fp.stem.replace("_ingredients", "")
            cn = py2cn.get(_pinyin_key(stem)) or stem
            try:
                import pandas as pd
                df = pd.read_excel(fp)
            except Exception:  # noqa: BLE001
                continue
            rows = []
            for _, r in df.iterrows():
                rows.append({
                    "mol_id": str(r.get("MOL_ID") or ""),
                    "name": str(r.get("molecule_name") or ""),
                    "ob": float(r["ob"]) if r.get("ob") == r.get("ob") else None,
                    "dl": float(r["dl"]) if r.get("dl") == r.get("dl") else None,
                    "mw": float(r["mw"]) if r.get("mw") == r.get("mw") else None,
                    "logp": float(r["alogp"]) if r.get("alogp") == r.get("alogp") else None,
                })
            if rows:
                herbs.setdefault(cn, []).extend(rows)
                sources.append({"file": fp.name, "herb": cn, "n": len(rows)})

        for fp in list(MAPDIR.glob("herb_ingredient.tsv")) + list(MAPDIR.glob("herb_ingredient.csv")):
            sep = "\t" if fp.suffix == ".tsv" else ","
            n = 0
            with open(fp, encoding="utf-8", errors="ignore", newline="") as f:
                for r in csv.DictReader(f, delimiter=sep):
                    h = (r.get("herb") or r.get("药材") or "").strip()
                    ing = (r.get("ingredient") or r.get("成分") or "").strip()
                    if not h or not ing:
                        continue
                    def _f(k):
                        v = (r.get(k) or "").strip()
                        try:
                            return float(v) if v else None
                        except ValueError:
                            return None
                    herbs.setdefault(h, []).append({
                        "mol_id": (r.get("mol_id") or "").strip(),
                        "name": ing,
                        "smiles": (r.get("smiles") or "").strip(),
                        "inchikey": (r.get("inchikey") or "").strip(),
                        "ob": _f("ob"), "dl": _f("dl"), "mw": _f("mw"), "logp": _f("logp"),
                    })
                    n += 1
            sources.append({"file": fp.name, "herb": "*", "n": n})

    # 把 MOL_ID 换算成 SMILES（供 ADMET 用），并去重
    smi = _ingredient_smiles()
    ik2smi = _inchikey_smiles()
    for h, items in herbs.items():
        seen = set()
        uniq = []
        for it in items:
            key = it["mol_id"] or it["name"]
            if key in seen:
                continue
            seen.add(key)
            if not it.get("smiles"):
                it["smiles"] = smi.get(it["mol_id"]) or ik2smi.get(
                    (it.get("inchikey") or "").upper(), "")
            uniq.append(it)
        herbs[h] = uniq

    # 成分 → 靶点（TCMSP 的 A 表）
    m2t: dict[str, list[dict]] = {}
    tf = MAPDIR / "molecule_target.tsv"
    if tf.exists():
        with open(tf, encoding="utf-8", errors="ignore", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                mid = (r.get("mol_id") or "").strip()
                if not mid:
                    continue
                m2t.setdefault(mid, []).append({
                    "target": (r.get("target_name") or "").strip(),
                    "drugbank": (r.get("drugbank_id") or "").strip(),
                    "kegg": (r.get("kegg") or "").strip(),
                })
        sources.append({"file": tf.name, "herb": "*", "n": sum(len(v) for v in m2t.values())})

    data = {"herbs": herbs, "sources": sources, "molecule_target": m2t,
            "n_herbs": len(herbs),
            "n_links": sum(len(v) for v in herbs.values()),
            "n_molecule_target": sum(len(v) for v in m2t.values()),
            "covered": bool(herbs),
            "built": time.strftime("%Y-%m-%d %H:%M"),
            "seconds": round(time.time() - t0, 1)}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(pickle.dumps(data, protocol=4))
    return data


_LOADED: dict | None = None


def load() -> dict:
    global _LOADED
    if _LOADED is None:
        _LOADED = build()
    return _LOADED


def counts() -> dict[str, int]:
    """药名 → 成分数，供其他模块直接查。"""
    return {h: len(v) for h, v in load()["herbs"].items()}


def _items_for(herb: str) -> list[dict]:
    """按别名族逐个查：本方写「炙甘草」，映射里只有「甘草」，也能对上。"""
    from . import herb_alias
    data = load()["herbs"]
    seen, out = set(), []
    for name in herb_alias.family(herb):
        for it in data.get(name, []):
            key = it.get("mol_id") or it.get("name")
            if key in seen:
                continue
            seen.add(key)
            out.append(it)
    return out


def count_of(herb: str) -> int | None:
    items = _items_for(herb)
    return len(items) if items else None


def _unique_structures(herbs: dict) -> dict[str, str]:
    """同一 TCMSP 编号仅在全库结构一致时跨药味补齐，兼容已有缓存。"""
    structures = {}
    for items in herbs.values():
        for item in items:
            mol_id = item.get("mol_id") or ""
            smiles = (item.get("smiles") or "").strip()
            if smiles and re.fullmatch(r"MOL[0-9]+", mol_id):
                if structures.setdefault(mol_id, smiles) != smiles:
                    structures[mol_id] = ""
    return structures


def explain(herbs: list[str], top: int = 6) -> dict:
    """药理解析：逐味药的成分清单 + 属性聚合；有 SMILES 的顺带跑本地 ADMET 提示。"""
    from . import herg

    data = load()
    model = herg.metadata()
    structures = None
    out, missing = [], []
    actives = 0
    scored = 0
    toxic_hint = 0
    for h in herbs:
        items = _items_for(h)
        if not items:
            missing.append(h)
            continue
        ob_ok = sum(1 for x in items if (x["ob"] or 0) >= 30)
        dl_ok = sum(1 for x in items if (x["dl"] or 0) >= 0.18)
        rows = []
        tset = set()
        for it in sorted(items, key=lambda x: -(x["ob"] or 0))[:top]:
            tg = (data.get("molecule_target") or {}).get(it["mol_id"], [])
            tset.update(x["target"] for x in tg if x["target"])
            row = {"mol_id": it["mol_id"], "name": it["name"],
                   "ob": it["ob"], "dl": it["dl"], "mw": it["mw"], "logp": it["logp"],
                   "n_targets": len(tg),
                   "targets": "、".join(sorted({x["target"] for x in tg if x["target"]})[:5])}
            smi = (it.get("smiles") or "").strip()
            if not smi and it["mol_id"]:
                if structures is None:
                    structures = _unique_structures(data["herbs"])
                smi = structures.get(it["mol_id"], "")
                if smi:
                    row["structure_source"] = "TCMSP 同编号成分补全"
            row["hERG"] = None
            row["hERG_note"] = "缺少分子结构"
            if smi:
                try:
                    from .admet import calc
                    v0 = calc(smi, ["ames", "cyp3a4", "herg"])["rows"][0]
                    row["ames"] = v0.get("ames", "")
                    row["cyp3a4"] = v0.get("cyp3a4", "")
                    row["canonical"] = v0.get("canonical", "")
                    row["hERG"] = v0.get("herg")
                    if row["hERG"] is not None:
                        scored += 1
                        row["hERG_note"] = "预测阳性" if row["hERG"] >= model["threshold"] else "低于阈值"
                    else:
                        row["hERG_note"] = v0.get("herg_note") or v0.get("error") or "未评分"
                except Exception:  # 单个成分失败时保留其余成分和属性
                    row["hERG_note"] = "结构解析或计算失败"
            rows.append(row)
        actives += ob_ok
        toxic_hint += sum(1 for r in rows if (r.get("ames") or "").startswith("检出"))
        all_t = set()
        for it in items:
            for x in (data.get("molecule_target") or {}).get(it["mol_id"], []):
                if x["target"]:
                    all_t.add(x["target"])
        out.append({"herb": h, "n_ingredients": len(items),
                    "n_ob30": ob_ok, "n_dl018": dl_ok, "n_targets": len(all_t),
                    "target_set": sorted(all_t), "rows": rows})
    return {
        "rows": out, "missing": missing,
        "n_herbs": len(out),
        "n_ingredients": sum(x["n_ingredients"] for x in out),
        "n_active": actives,
        "n_toxic_hint": toxic_hint,
        "n_herg_scored": scored,
        "herg_model": model,
        "n_targets": len({t for r in out for t in (r.get("target_set") or [])}),
        "note": ("成分与属性取自映射层（TCMSP 导出），Ames / CYP3A4 为本地药效团规则"
                 "给出的「检出/未检出」提示。映射未覆盖的药材不参与统计。"
                 + (herg.NOTE if model else "hERG 本地模型不可用。")),
        "coverage": merged_coverage(),
    }


def merged_coverage() -> dict:
    d = load()
    return {"n_herbs": d["n_herbs"], "n_links": d["n_links"],
            "sources": d["sources"], "built": d["built"]}


def manifest() -> dict:
    d = load()
    return {
        "covered": d["covered"],
        "n_herbs": d["n_herbs"],
        "n_links": d["n_links"],
        "sources": d["sources"],
        "dir": str(MAPDIR),
        "built": d["built"],
        "contract": {
            "per_herb": "<拼音>_ingredients.xlsx（TCMSP 单味药导出，列含 MOL_ID/molecule_name/ob/dl/mw/alogp）",
            "table": "herb_ingredient.tsv：两列 herb / ingredient，可加 smiles",
            "note": "放进 data/herb/mapping/ 后重启服务即自动生效",
        },
    }
