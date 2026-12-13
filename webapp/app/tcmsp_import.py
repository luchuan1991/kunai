"""从两个 TCMSP 查询器（xlsm）里抽出药材-成分-靶点三层关系，落到 data/herb/mapping/。

源文件（用户提供）：
- `成分信息查询器.xlsm -new.xlsm`：InfoHerb（500 味）、Herb_Molecule（29,385 条）、InfoMolecule（13,730 个成分）
- `根据成分查找靶点的数据查询器-new.xlsm`：A（86,032 条成分-靶点）、B（3,979 个靶点）

产出两个 TSV（都是纯文本，便于入库与人工核对）：
- `herb_ingredient.tsv`：herb, ingredient, mol_id, ob, dl, mw, logp, inchikey
- `molecule_target.tsv`：mol_id, tar_id, target_name, drugbank_id, kegg

SMILES 不在这些表里，用 inchikey 去 HERB 成分表里反查（后续 ADMET 计算要用）。

用法：`python -m app.tcmsp_import`（幂等，重复跑会覆盖）
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = DATA / "herb" / "mapping"
XLS_HERB = DATA / "tcm" / "成分信息查询器.xlsm -new.xlsm"
XLS_TARGET = DATA / "tcm" / "根据成分查找靶点的数据查询器-new.xlsm"


def _rows(path: Path, sheet: str):
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet]
    it = ws.iter_rows(values_only=True)
    head = [str(x or "").strip() for x in next(it)]
    for r in it:
        yield dict(zip(head, r))
    wb.close()


def _num(v):
    try:
        f = float(str(v).strip())
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def run() -> dict:
    if not XLS_HERB.exists() or not XLS_TARGET.exists():
        raise SystemExit(f"找不到源文件：{XLS_HERB} / {XLS_TARGET}")
    OUT.mkdir(parents=True, exist_ok=True)

    herbs = {}
    for r in _rows(XLS_HERB, "InfoHerb"):
        hid = str(r.get("herb_ID") or "").strip()
        cn = str(r.get("herb_cn_name") or "").strip()
        if hid and cn:
            herbs[hid] = cn

    mols = {}
    for r in _rows(XLS_HERB, "InfoMolecule"):
        mid = str(r.get("MOL_ID") or "").strip()
        if not mid:
            continue
        mols[mid] = {
            "name": str(r.get("molecule_name") or "").strip(),
            "ob": _num(r.get("ob")), "dl": _num(r.get("drug-likeness")),
            "mw": _num(r.get("mw")), "logp": _num(r.get("alogp")),
            "inchikey": str(r.get("inchikey") or "").strip(),
        }

    links = []
    for r in _rows(XLS_HERB, "Herb_Molecule"):
        hid = str(r.get("herb_ID") or "").strip()
        mid = str(r.get("molecule_ID") or "").strip()
        if hid in herbs and mid in mols:
            links.append((herbs[hid], mid))

    with open(OUT / "herb_ingredient.tsv", "w", encoding="utf-8", newline="") as f:
        f.write("herb\tingredient\tmol_id\tob\tdl\tmw\tlogp\tinchikey\n")
        for herb, mid in links:
            m = mols[mid]
            f.write("\t".join([
                herb, m["name"].replace("\t", " "), mid,
                "" if m["ob"] is None else f"{m['ob']:.4f}",
                "" if m["dl"] is None else f"{m['dl']:.4f}",
                "" if m["mw"] is None else f"{m['mw']:.2f}",
                "" if m["logp"] is None else f"{m['logp']:.3f}",
                m["inchikey"],
            ]) + "\n")

    targets = {}
    for r in _rows(XLS_TARGET, "B"):
        tid = str(r.get("TAR_ID") or "").strip()
        if tid:
            targets[tid] = {
                "name": str(r.get("target_name") or "").strip(),
                "drugbank": str(r.get("drugbank_ID") or "").strip(),
                "kegg": str(r.get("kegg") or "").strip(),
            }
    mt = []
    for r in _rows(XLS_TARGET, "A"):
        mid = str(r.get("molecule_ID") or "").strip()
        tid = str(r.get("target_ID") or "").strip()
        if mid and tid:
            mt.append((mid, tid))
    with open(OUT / "molecule_target.tsv", "w", encoding="utf-8", newline="") as f:
        f.write("mol_id\ttar_id\ttarget_name\tdrugbank_id\tkegg\tvalidated\n")
        for mid, tid in mt:
            t = targets.get(tid, {})
            f.write("\t".join([mid, tid, t.get("name", "").replace("\t", " "),
                               t.get("drugbank", ""), t.get("kegg", ""), ""]) + "\n")

    return {"herbs": len(herbs), "molecules": len(mols), "links": len(links),
            "targets": len(targets), "molecule_target": len(mt),
            "out": str(OUT)}


if __name__ == "__main__":
    info = run()
    print(f"药材 {info['herbs']} 味 · 成分 {info['molecules']} 个 · 关系 {info['links']} 条 "
          f"· 靶点 {info['targets']} 个 · 成分-靶点 {info['molecule_target']} 条")
    print("输出目录：", info["out"])
    sys.exit(0)
