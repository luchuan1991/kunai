"""本地 ADME 六项初筛。Caco-2 按经验分级评估，DL 可选 HERB 尺度。
缺少任一指标且其余全部满足时，判为待评估。结构文件与表格共用输入编号。
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem, Crippen, Descriptors, Draw

from . import herb
from .admet import _caco2, _hba_no, _hbd_h, _standardize, split_smiles

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "var" / "output" / "blood"
MAX_MOLECULES = 50
RULESET_ID = "blood_entry_default_v1"

#: 六项判据。op: gte=大于等于；range=闭区间。
#: DL 的官方阈值 0.08 是 TCMSP 自己的尺度（同类成分 0.01–0.4），
#: 而本机唯一的 DL 模型训自 HERB 的 Drug_likeness（中位 0.446，与 TCMSP 尺度相关 r=0.115），
#: 直接套 0.08 等于不管。所以默认关掉这一条，另给「HERB 尺度 ≥ 0.18」的备选口径。
RULES = [
    {"key": "ob", "label": "OB", "cn": "口服生物利用度", "unit": "%", "op": "gte", "thr": 7.0},
    {"key": "dl", "label": "DL", "cn": "类药性", "unit": "", "op": "gte", "thr": 0.08},
    {"key": "caco2", "label": "Caco-2", "cn": "通透性经验分级", "unit": "",
     "op": "in", "accepted": ["中", "高"]},
    {"key": "alogp", "label": "AlogP", "cn": "脂水分配系数", "unit": "", "op": "range",
     "lo": 0.0, "hi": 6.0},
    {"key": "hdon", "label": "Hdon", "cn": "氢键供体", "unit": "", "op": "gte", "thr": 1},
    {"key": "hacc", "label": "Hacc", "cn": "氢键受体", "unit": "", "op": "gte", "thr": 1},
]

#: DL 的三种口径
DL_MODES = {
    "off": "不评估（默认）：本地没有 TCMSP 尺度的 DL 模型",
    "herb": "本地模型，HERB 尺度 ≥ 0.18（与 TCMSP 尺度不等价，仅作粗筛）",
}


def manifest() -> dict:
    from . import admet_train
    trained = admet_train.available()
    return {
        "ruleset": RULESET_ID,
        "rules": RULES,
        "dl_modes": DL_MODES,
        "max_molecules": MAX_MOLECULES,
        "trained": trained,
        "ob_model": bool(trained.get("ob")),
        "dl_model": bool(trained.get("dl")),
        "caco2_model": False,
        "caco2_note": ("Caco-2 无本地回归模型：按 TPSA / MW / 可旋转键 / LogP 分高、中、低三级，"
                       "中、高两级通过本地初筛。"),
    }


# ---------------------------------------------------------------- 参数

def _ob_dl(mol, canonical: str, dl_mode: str = "off") -> dict:
    """OB：HERB 真值优先，缺了用本地模型；DL 只在明确要求时给（HERB 尺度）。"""
    hb = herb.lookup(smiles=canonical, inchikey=Chem.MolToInchiKey(mol))
    ob = None
    dl = None
    src_ob = src_dl = ""
    name = ""
    if hb:
        ob = hb.get("ob")
        name = hb.get("name") or ""
        if ob is not None:
            src_ob = "HERB 查表"
    try:
        from . import admet_train
        pred = admet_train.predict(canonical, ["ob", "dl"] if dl_mode == "herb" else ["ob"])
        if ob is None and pred.get("ob") is not None:
            ob = round(float(pred["ob"]), 2)
            src_ob = "OB 模型（CV R²=0.30）"
        if dl_mode == "herb" and pred.get("dl") is not None:
            dl = round(float(pred["dl"]), 2)
            src_dl = "DL 模型（HERB 尺度）"
    except Exception:  # noqa: BLE001 - 模型缺失不影响其余五项
        pass
    return {"ob": ob, "dl": dl, "src": " / ".join(x for x in (src_ob, src_dl) if x) or "无",
            "herb": name}


def _rule_state(rule: dict, vals: dict) -> bool | None:
    k = rule["key"]
    v = vals.get(k)
    if v is None:
        return None
    if rule["op"] == "in":
        return v in rule["accepted"]
    if rule["op"] == "gte":
        return float(v) >= float(rule["thr"])
    return float(rule["lo"]) <= float(v) <= float(rule["hi"])


# ---------------------------------------------------------------- 结构图

CPK = {"C": "#3a3a3a", "N": "#3050F8", "O": "#FF0D0D", "H": "#e8e8e8", "S": "#FFFF30",
       "P": "#FF8000", "F": "#90E050", "Cl": "#1FF01F", "Br": "#A62929", "I": "#940094"}


def _fig2d(mol, fp: Path) -> bool:
    try:
        img = Draw.MolToImage(mol, size=(320, 320), kekulize=True)
        img.save(fp)
        return True
    except Exception:  # noqa: BLE001
        return False


def _fig3d(mol, fp: Path) -> bool:
    """用 RDKit 的三维坐标画球棍模型。没有坐标就先 ETKDG 生成、MMFF 优化。"""
    try:
        if mol.GetNumConformers() == 0 or not mol.GetConformer().Is3D():
            mol = Chem.AddHs(mol)
            params = AllChem.ETKDGv3()
            params.randomSeed = 0xC0FFEE
            if AllChem.EmbedMolecule(mol, params) != 0:
                return False
            try:
                AllChem.MMFFOptimizeMolecule(mol, maxIters=200)
            except Exception:  # noqa: BLE001 - 力场缺失就用原始构象
                pass
        conf = mol.GetConformer()
        pos = np.array([list(conf.GetAtomPosition(i)) for i in range(mol.GetNumAtoms())])

        fig = plt.figure(figsize=(3.2, 3.2), dpi=150)
        ax = fig.add_subplot(111, projection="3d")
        for b in mol.GetBonds():
            i, j = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
            ax.plot([pos[i, 0], pos[j, 0]], [pos[i, 1], pos[j, 1]], [pos[i, 2], pos[j, 2]],
                    color="#8a8a8a", linewidth=2.2, solid_capstyle="round", alpha=.9)
        colors = [CPK.get(a.GetSymbol(), "#B784A7") for a in mol.GetAtoms()]
        sizes = [130 if a.GetSymbol() != "H" else 45 for a in mol.GetAtoms()]
        ax.scatter(pos[:, 0], pos[:, 1], pos[:, 2], s=sizes, c=colors,
                   edgecolors="#555", linewidths=.4, depthshade=True)
        ax.set_box_aspect((np.ptp(pos[:, 0]), np.ptp(pos[:, 1]), np.ptp(pos[:, 2])))
        ax.set_axis_off()
        fig.tight_layout(pad=0)
        fig.savefig(fp, transparent=False, facecolor="white")
        plt.close(fig)
        return True
    except Exception:  # noqa: BLE001
        try:
            plt.close("all")
        except Exception:  # noqa: BLE001
            pass
        return False


def _sdf3d(mol) -> str | None:
    m = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = 0xC0FFEE
    if AllChem.EmbedMolecule(m, params) != 0:
        return None
    try:
        AllChem.MMFFOptimizeMolecule(m, maxIters=200)
    except Exception:  # noqa: BLE001
        pass
    m.SetProp("_Name", "kunai_blood_entry")
    return Chem.MolToMolBlock(m)


# ---------------------------------------------------------------- 主流程

def validate(text: str) -> dict:
    """「校验 SMILES」按钮：只解析，不算参数，先把格式问题挡在前面。"""
    smis = split_smiles(text)[:MAX_MOLECULES]
    out = []
    for i, s in enumerate(smis, 1):
        mol, err = _standardize(s)
        if mol is None:
            out.append({"id": i, "smiles": s, "ok": False, "error": err or "无法解析"})
        else:
            out.append({"id": i, "smiles": s, "ok": True, "error": "",
                        "canonical": Chem.MolToSmiles(mol),
                        "formula": Chem.rdMolDescriptors.CalcMolFormula(mol),
                        "mw": round(Descriptors.MolWt(mol), 2)})
    bad = [x for x in out if not x["ok"]]
    return {"count": len(out), "ok": len(out) - len(bad), "failed": len(bad),
            "limit": MAX_MOLECULES, "rows": out,
            "trimmed": len(split_smiles(text)) > MAX_MOLECULES}


def screen(text: str, with_figures: bool = True, dl_mode: str = "off") -> dict:
    dl_mode = dl_mode if dl_mode in DL_MODES else "off"
    # DL 换成 HERB 尺度时，阈值跟着换，并把这件事写进返回的规则表
    rules = [dict(r) for r in RULES]
    for r in rules:
        if r["key"] == "dl":
            if dl_mode == "herb":
                r["thr"] = 0.18
                r["note"] = "HERB 尺度（非 TCMSP 口径）"
            else:
                r["skipped"] = True
                r["note"] = "本地缺少 TCMSP 尺度模型，记为待评估"
    smis = split_smiles(text)[:MAX_MOLECULES]
    if not smis:
        raise ValueError("没有可解析的 SMILES")

    job = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    outdir = OUT / job
    outdir.mkdir(parents=True, exist_ok=True)

    rows, sdf_parts = [], []
    n_pass = n_fail = n_pend = n_invalid = 0
    for i, s in enumerate(smis, 1):
        mol, err = _standardize(s)
        if mol is None:
            rows.append({"id": i, "smiles": s, "status": "failed", "error": err or "无法解析",
                         "blood_entry": None, "passed": [], "failed": [], "pending": [],
                         "ob": None, "dl": None, "caco2": None, "alogp": None,
                         "hdon": None, "hacc": None, "src": "", "formula": "", "mw": None,
                         "fig2d": "", "fig3d": "", "herb": ""})
            n_invalid += 1
            continue

        canonical = Chem.MolToSmiles(mol)
        od = _ob_dl(mol, canonical, dl_mode)
        grade, grade_why = _caco2(mol)
        vals = {
            "ob": od["ob"], "dl": od["dl"],
            "caco2": grade if grade in {"高", "中", "低"} else None,
            "alogp": round(Crippen.MolLogP(mol), 2),
            "hdon": _hbd_h(mol),
            "hacc": _hba_no(mol),
        }
        passed, failed, pending = [], [], []
        for rule in rules:
            st = None if rule.get("skipped") else _rule_state(rule, vals)
            if st is None:
                pending.append(rule["label"])
            elif st:
                passed.append(rule["label"])
            else:
                failed.append(rule["label"])

        if failed:
            verdict = False
            n_fail += 1
        elif pending:
            verdict = None
            n_pend += 1
        else:
            verdict = True
            n_pass += 1

        f2 = f3 = ""
        if with_figures:
            p2 = outdir / f"{i:02d}_2d.png"
            if _fig2d(mol, p2):
                f2 = p2.name
            p3 = outdir / f"{i:02d}_3d.png"
            if _fig3d(mol, p3):
                f3 = p3.name

        block = _sdf3d(mol)
        if block:
            sdf_parts.append(block.rstrip() + f"\n>  <ID>\n{i}\n\n>  <SMILES>\n{canonical}\n\n$$$$\n")

        rows.append({
            "id": i, "smiles": s, "canonical": canonical, "status": "succeeded", "error": "",
            "blood_entry": verdict, "passed": passed, "failed": failed, "pending": pending,
            "ob": od["ob"], "dl": od["dl"], "caco2": grade, "caco2_why": grade_why,
            "alogp": vals["alogp"], "hdon": vals["hdon"], "hacc": vals["hacc"],
            "src": od["src"], "herb": od["herb"],
            "formula": Chem.rdMolDescriptors.CalcMolFormula(mol),
            "mw": round(Descriptors.MolWt(mol), 2),
            "fig2d": f2, "fig3d": f3,
        })

    sdf_name = ""
    if sdf_parts:
        fp = outdir / "structures_3d.sdf"
        fp.write_text("".join(sdf_parts), encoding="utf-8")
        sdf_name = fp.name

    return {
        "job": job,
        "ruleset": RULESET_ID,
        "rules": rules,
        "dl_mode": dl_mode,
        "rows": rows,
        "n_total": len(rows),
        "n_pass": n_pass,
        "n_fail": n_fail,
        "n_pending": n_pend,
        "n_invalid": n_invalid,
        "sdf": sdf_name,
        "trimmed": len(split_smiles(text)) > MAX_MOLECULES,
        "note": (f"DL 口径为{DL_MODES[dl_mode]}。通过要求六项均满足。任一项未达标即未通过，"
                 "其余有缺项的记录列为待评估。Caco-2 使用经验分级，结果用于初筛。"),
    }
