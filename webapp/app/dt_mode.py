"""药物-靶点作用模式（激活 / 抑制）：输入校验 + 序列特征 + 待训练标签。

TCMSP 这一项用 DrugAI 多视图深度模型（分子指纹 + 蛋白序列 + 网络嵌入），权重不公开。
本地能做且有意义的是两件事：

1. **把输入校验做扎实**：SMILES 能否解析、蛋白序列是否只含合法氨基酸、
   多行粘贴是否被正确合并成一条序列——这三件事出错，任何模型都白算。
2. **序列与配体的理化特征真算**：序列长度、分子量、理论等电点、平均疏水指数、
   pH 7.4 净电荷、芳香族比例；配体侧复用 RDKit 描述符。这些都是确定性算法。

`predicted_label` 在有训练模型前一律返回 `待训练`，不给编造的 activation/inhibition。
训练入口见 `dt_mode_train`：需要 (SMILES, 序列, 标签) 三列，至少 50 对。
"""

from __future__ import annotations

import re

from rdkit import Chem, RDLogger
from rdkit.Chem import Crippen, Descriptors

RDLogger.DisableLog("rdApp.*")

MAX_PAIRS = 30

#: 20 种标准氨基酸 + 常见模糊码（X 未知、B Asx、Z Glx、U 硒代半胱氨酸）
AA = set("ACDEFGHIKLMNPQRSTVWYXBZUO")

#: Kyte-Doolittle 疏水指数（1982）
KD = {
    "A": 1.8, "R": -4.5, "N": -3.5, "D": -3.5, "C": 2.5, "Q": -3.5, "E": -3.5,
    "G": -0.4, "H": -3.2, "I": 4.5, "L": 3.8, "K": -3.9, "M": 1.9, "F": 2.8,
    "P": -1.6, "S": -0.8, "T": -0.7, "W": -0.9, "Y": -1.3, "V": 4.2,
    "X": 0.0, "B": -3.5, "Z": -3.5, "U": 2.5, "O": -3.9,
}

#: 残基平均质量（游离氨基酸减去一分子水，用于算蛋白分子量）
RESIDUE_MASS = {
    "A": 71.079, "R": 156.188, "N": 114.104, "D": 115.089, "C": 103.144,
    "Q": 128.131, "E": 129.116, "G": 57.052, "H": 137.142, "I": 113.160,
    "L": 113.160, "K": 128.174, "M": 131.198, "F": 147.177, "P": 97.117,
    "S": 87.078, "T": 101.105, "W": 186.213, "Y": 163.176, "V": 99.133,
    "X": 110.0, "B": 114.6, "Z": 128.6, "U": 150.04, "O": 255.31,
}

#: EMBOSS pKa 值，用于理论等电点与 pH 7.4 净电荷
PKA = {"N_term": 8.6, "C_term": 3.6, "D": 3.9, "E": 4.1, "C": 8.5,
       "Y": 10.1, "H": 6.5, "K": 10.8, "R": 12.5}


def clean_sequence(text: str) -> str:
    """把多行粘贴合并成一条序列：去空白、去数字（FASTA 行号）、统一大写。

    保留 `>` 开头的一行之前的 FASTA 头会被删掉——用户从 UniProt 复制时经常带着它。
    """
    lines = []
    for raw in (text or "").splitlines():
        ln = raw.strip()
        if not ln or ln.startswith(">"):
            continue
        lines.append(re.sub(r"[\s\d\-\*\.]+", "", ln))
    return "".join(lines).upper()


def validate_sequence(seq: str) -> tuple[bool, str]:
    if not seq:
        return False, "序列为空"
    bad = sorted({c for c in seq if c not in AA})
    if bad:
        return False, f"含非氨基酸字符：{''.join(bad)}"
    if len(seq) < 10:
        return False, "序列短于 10 个残基，无法提供有效特征"
    return True, ""


def _net_charge(seq: str, ph: float) -> float:
    """Henderson-Hasselbalch 求净电荷。"""
    q = 0.0
    n_term = 1.0 / (1.0 + 10 ** (ph - PKA["N_term"]))
    c_term = -1.0 / (1.0 + 10 ** (PKA["C_term"] - ph))
    q += n_term + c_term
    for aa, pka in (("K", PKA["K"]), ("R", PKA["R"]), ("H", PKA["H"])):
        q += seq.count(aa) / (1.0 + 10 ** (ph - pka))
    for aa, pka in (("D", PKA["D"]), ("E", PKA["E"]), ("C", PKA["C"]), ("Y", PKA["Y"])):
        q -= seq.count(aa) / (1.0 + 10 ** (pka - ph))
    return q


def isoelectric_point(seq: str) -> float:
    """二分求净电荷为 0 的 pH。"""
    lo, hi = 0.0, 14.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if _net_charge(seq, mid) > 0:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2, 2)


def sequence_features(seq: str) -> dict:
    n = len(seq)
    gravy = sum(KD.get(c, 0.0) for c in seq) / n
    aromatic = sum(1 for c in seq if c in "FWY") / n
    charged = sum(1 for c in seq if c in "DEKRH") / n
    mw = sum(RESIDUE_MASS.get(c, 110.0) for c in seq) + 18.015
    return {
        "length": n,
        "mw_kda": round(mw / 1000, 2),
        "gravy": round(gravy, 3),
        "pI": isoelectric_point(seq),
        "charge_ph74": round(_net_charge(seq, 7.4), 2),
        "aromatic_frac": round(aromatic, 3),
        "charged_frac": round(charged, 3),
    }


def ligand_features(smiles: str) -> dict | None:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None or not mol.GetNumAtoms():
        return None
    return {
        "mw": round(Descriptors.MolWt(mol), 2),
        "alogp": round(Crippen.MolLogP(mol), 2),
        "tpsa": round(Descriptors.TPSA(mol), 2),
        "rbn": Descriptors.NumRotatableBonds(mol),
        "rings": Descriptors.RingCount(mol),
        "aromatic_rings": Descriptors.NumAromaticRings(mol),
    }


def _trained() -> dict:
    """已训练的作用模式模型（若有）。"""
    from . import dt_mode_train
    return dt_mode_train.available()


def _known_action(smiles: str, sequence: str) -> dict:
    """只在分子与完整蛋白序列均匹配时显示本地数据库证据。"""
    from .analysis_examples import example, snapshot

    try:
        ref = example("drug-target")
        if sequence != clean_sequence(ref["sequence"]):
            return {}
        if Chem.MolToSmiles(Chem.MolFromSmiles(smiles)) != ref["smiles"]:
            return {}
        db = snapshot("target")
    except (OSError, ValueError):
        return {}
    drug = db["drug"]
    for mechanism in drug["mechanismsOfAction"]["rows"]:
        if any(t["approvedSymbol"] == "PTGS2" for t in mechanism["targets"]):
            return {"known_action": mechanism["actionType"],
                    "evidence": f'{db["source"]} · {drug["id"]} / PTGS2 (P35354)'}
    return {}


def predict(pairs: list[dict]) -> dict:
    """pairs: [{smiles, sequence}]。返回逐对结果与列定义。"""
    from . import dt_mode_train

    trained = _trained()
    has_model = "label" in trained
    rows = []
    for i, p in enumerate(pairs[:MAX_PAIRS], start=1):
        smi = (p.get("smiles") or "").strip()
        raw_seq = (p.get("sequence") or "").strip()
        multiple = any(line.lstrip().startswith(">") for line in raw_seq.splitlines()[1:])
        seq = "" if multiple else clean_sequence(raw_seq)
        row = {"pair": f"pair_{i}", "smiles": smi, "sequence": seq,
               "label": None, "errors": "", "note": ""}
        errs = []

        lig = ligand_features(smi)
        if lig is None:
            errs.append("SMILES 无法解析")
        else:
            row.update({f"lig_{k}": v for k, v in lig.items()})

        ok, msg = validate_sequence(seq)
        if multiple:
            errs.append("一组只支持一条 FASTA 记录，请将多条记录分组输入")
        elif not ok:
            errs.append(msg)
        else:
            row.update({f"seq_{k}": v for k, v in sequence_features(seq).items()})

        row["errors"] = "；".join(errs)
        if not errs:
            row.update(_known_action(smi, seq))
            if has_model:
                try:
                    row["label"] = dt_mode_train.predict_label(smi, seq)
                    if row["label"] is None:
                        row["errors"] = "模型未返回预测结果"
                    else:
                        row["note"] = "本地模型"
                except Exception as exc:
                    row["label"] = None
                    row["errors"] = f"模型预测失败：{type(exc).__name__}"
            else:
                row["label"] = None
                row["note"] = "模型待训练"
        rows.append(row)

    return {
        "rows": rows,
        "n_total": len(rows),
        "n_ok": sum(1 for r in rows if not r["errors"]),
        "has_model": has_model,
        "trained": trained,
        "max_pairs": MAX_PAIRS,
    }


def manifest() -> dict:
    from . import dt_mode_train
    return {
        "max_pairs": MAX_PAIRS,
        "labels": ["activation", "inhibition"],
        "trained": dt_mode_train.available(),
        "min_train_pairs": dt_mode_train.MIN_SAMPLES,
        "seq_feature_note": "序列特征为确定性计算：长度、分子量、GRAVY 疏水指数（Kyte-Doolittle）、"
                            "理论等电点（EMBOSS pKa + 二分求解）、pH 7.4 净电荷、芳香族与带电残基比例",
    }
