"""入血成分预测：多参数规则筛选。

TCMSP 的判定口径是「OB ≥ 30% 且 DL ≥ 0.18」。这两个值来自它自己的预测模型，
本地没有权重，所以这里不伪造 OB/DL，改用 6 项可算、可解释的判据：

| 判据 | 阈值 | 依据 |
|---|---|---|
| 分子量 | ≤ 500 | Lipinski 五规则 |
| LogP | ≤ 5 | Lipinski |
| 氢键供体 | ≤ 5 | Lipinski |
| 氢键受体 | ≤ 10 | Lipinski |
| TPSA | ≤ 140 | Veber 口服生物利用度规则 |
| 水溶性 LogS | > −5 | 一般认为 < −5 吸收受限 |
| Caco-2 分级 | 高/中 | 本地经验规则 |

判据可勾选、阈值可改。结论按「通过项数」给出，并写明这一版**没有** OB/DL 模型——
等 `admet_train` 把 OB 与 DL 训出来，这里会自动切换成官方口径。

不做的一件事：不把 QED 当成 DL 塞进判定。QED 值域 0.3–0.9，与 TCMSP 的 DL 0.01–0.05 
不是同一把尺，直接套 0.18 会让所有分子都"通过"，那是假阳性流水线。
"""

from __future__ import annotations

from rdkit import Chem, RDLogger
from rdkit.Chem import Crippen, Descriptors

from . import herb
from .admet import _esol_logs, _hba_no, _hbd_h, _standardize, split_smiles

RDLogger.DisableLog("rdApp.*")

MAX_MOLECULES = 100

#: 六项判据：(key, 中文名, 阈值, 比较方向, 说明)
CRITERIA = [
    {"key": "mw", "cn": "分子量", "op": "<=", "thr": 500, "src": "Lipinski"},
    {"key": "alogp", "cn": "LogP", "op": "<=", "thr": 5, "src": "Lipinski"},
    {"key": "hbd", "cn": "氢键供体", "op": "<=", "thr": 5, "src": "Lipinski"},
    {"key": "hba", "cn": "氢键受体", "op": "<=", "thr": 10, "src": "Lipinski"},
    {"key": "tpsa", "cn": "TPSA", "op": "<=", "thr": 140, "src": "Veber"},
    {"key": "logs", "cn": "水溶性 LogS", "op": ">", "thr": -5, "src": "ESOL"},
]

DEFAULT_PASS = 5          # 6 项里至少过 5 项
OB_THR = 30.0             # TCMSP 口径：口服生物利用度 ≥ 30%
DL_THR = 0.18             # TCMSP 口径：类药性 ≥ 0.18（注意 HERB 的 DL 尺度更高）


def _pass(val: float, op: str, thr: float) -> bool:
    if val is None:
        return False
    return val <= thr if op == "<=" else val > thr


def screen(smiles_text: str, criteria: list[dict] | None = None,
           min_pass: int = DEFAULT_PASS) -> dict:
    crit = criteria or CRITERIA
    smis = split_smiles(smiles_text)[:MAX_MOLECULES]
    rows = []
    for smi in smis:
        mol, err = _standardize(smi)
        if mol is None:
            rows.append({"input": smi, "status": "failed", "error": err,
                         **{c["key"]: None for c in crit}, "passed": 0,
                         "total": len(crit), "verdict": "解析失败",
                         "ob": None, "ob_ref": None, "dl": None,
                         "source": "", "basis": "", "herb_name": ""})
            continue
        vals = {
            "mw": round(Descriptors.MolWt(mol), 2),
            "alogp": round(Crippen.MolLogP(mol), 2),
            "hbd": _hbd_h(mol),
            "hba": _hba_no(mol),
            "tpsa": round(Descriptors.TPSA(mol), 2),
            "logs": round(_esol_logs(mol), 2),
        }
        hits = {c["key"]: _pass(vals.get(c["key"]), c["op"], c["thr"]) for c in crit}
        npass = sum(1 for v in hits.values() if v)
        canonical = Chem.MolToSmiles(mol)

        # 先查 HERB：命中就拿官方的 OB / DL，比任何本地近似都可靠
        hb = herb.lookup(smiles=canonical, inchikey=Chem.MolToInchiKey(mol))
        ob_val, dl_val, src = None, None, "本地规则"
        ob_ref = None
        if hb:
            ob_val = hb.get("ob")
            dl_val = hb.get("dl")
            src = "HERB 查表"
            if ob_val is None:
                # HERB 的 OB 只覆盖 26.8%。缺的部分给一个模型估计值**仅供参照**：
                # 这个模型 CV R² 只有 0.30、MAE 14.5，用它当门槛会把槲皮素（真值 46.4）
                # 判成不通过，属于用低精度工具做高代价判断。判定仍走 6 项规则。
                try:
                    from . import admet_train
                    pred = admet_train.predict(canonical, ["ob"]).get("ob")
                    if pred is not None:
                        ob_ref = round(float(pred), 2)
                        src = "HERB 查表（OB 为模型参考值）"
                except Exception:
                    pass

        # 判定：只有 HERB 的**真值** OB 才按 TCMSP 口径；模型值不参与判定
        if ob_val is not None:
            ok = ob_val >= OB_THR and (dl_val is None or dl_val >= DL_THR)
            verdict = "可能入血" if ok else "不通过"
            basis = f"OB {ob_val:.2f}% {'≥' if ob_val >= OB_THR else '<'} 30" + (
                f"；DL {dl_val:.3f} {'≥' if dl_val >= DL_THR else '<'} 0.18" if dl_val is not None else "")
        else:
            verdict = "可能入血" if npass >= min_pass else "不通过"
            basis = f"6 项规则通过 {npass}/{len(crit)}"
            if ob_ref is not None:
                basis += f"（模型 OB 参考 {ob_ref:.1f}%）"

        rows.append({
            "input": smi, "status": "ok", "error": "",
            "canonical": canonical,
            **vals, **{f"ok_{k}": v for k, v in hits.items()},
            "passed": npass, "total": len(crit),
            "ob": ob_val, "ob_ref": ob_ref, "dl": dl_val,
            "source": src, "basis": basis,
            "herb_name": hb["name"] if hb else "",
            "verdict": verdict,
        })

    ok = [r for r in rows if r["status"] == "ok"]
    npass = sum(1 for r in ok if r["verdict"] == "可能入血")
    return {
        "rows": rows,
        "criteria": crit,
        "min_pass": min_pass,
        "n_total": len(rows),
        "n_ok": len(ok),
        "n_pass": npass,
        "note": "判定优先用 HERB 的官方 OB / DL（TCMSP 口径 OB≥30% 且 DL≥0.18）；"
                "HERB 查不到的成分退回 6 项公开规则。"
                "注意 HERB 的 Drug_likeness 中位 0.446，比 TCMSP 的 DL（0.01–0.05）高一个量级，"
                "同一阈值在两库间不等价，结论里已标明每行的判定依据",
    }


def manifest() -> dict:
    from . import admet_train
    trained = admet_train.available()
    return {
        "criteria": CRITERIA,
        "default_min_pass": DEFAULT_PASS,
        "max_molecules": MAX_MOLECULES,
        "ob_dl_ready": bool(trained.get("ob") and trained.get("dl")),
        "trained": trained,
    }
