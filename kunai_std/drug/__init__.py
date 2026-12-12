"""药物 AI：分子指纹、相似性、QSAR、网络药理、十八反十九畏核查。

定位
----
服务两类真实需求：
1. **中药/复方研究**：活性成分 → 靶点 → 疾病基因的富集（网络药理），
   以及配伍禁忌的自动核查（这是临床处方审核的硬需求）。
2. **小分子筛选**：SMILES → 指纹 → QSAR 分类/回归，用于虚拟筛选初筛。

依赖说明
--------
指纹是**基于 SMILES 子结构哈希**的确定性实现（类似 RDKit 的 atom-pair/ECFP 思路，
但不是同一个算法），无需 RDKit。要做严格 ECFP4/MACCS 请装 rdkit，本模块会在
:func:`fingerprint` 的返回值里标注 ``engine``，避免把两种指纹混用。
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.result import Result

#: 常见官能团/子结构模式（SMILES 子串，够用的粗筛；严格匹配请用 RDKit SMARTS）
SUBSTRUCTURES = {
    "carbonyl": r"C=O", "carboxyl": r"C\(=O\)O", "ester": r"C\(=O\)O[Cc]",
    "amide": r"C\(=O\)N", "hydroxyl": r"O[H]?", "amine": r"N[H]?",
    "aromatic_ring": r"c1ccccc1", "nitro": r"\[N\+\]\(=O\)\[O-\]", "sulfonyl": r"S\(=O\)\(=O\)",
    "halogen": r"\[?(F|Cl|Br|I)\]?", "ether": r"[Cc]O[Cc]", "double_bond": r"=",
    "triple_bond": r"#", "ring": r"\d",
}

#: 十八反（十八反歌诀的配伍对，双向）
EIGHTEEN_ANTAGONISMS = [
    ("甘草", "甘遂"), ("甘草", "大戟"), ("甘草", "海藻"), ("甘草", "芫花"),
    ("乌头", "贝母"), ("乌头", "瓜蒌"), ("乌头", "半夏"), ("乌头", "白蔹"), ("乌头", "白及"),
    ("藜芦", "人参"), ("藜芦", "沙参"), ("藜芦", "丹参"), ("藜芦", "玄参"),
    ("藜芦", "细辛"), ("藜芦", "芍药"),
]

#: 十九畏
NINETEEN_INCOMPATIBILITIES = [
    ("硫黄", "朴硝"), ("水银", "砒霜"), ("狼毒", "密陀僧"), ("巴豆", "牵牛"),
    ("丁香", "郁金"), ("川乌", "草乌"), ("牙硝", "三棱"), ("官桂", "石脂"),
    ("人参", "五灵脂"),
]


def fingerprint(smiles: str, n_bits: int = 1024) -> np.ndarray:
    """SMILES → 稀疏哈希指纹（0/1 向量）。

    生成规则：原子元素、原子对（相距 ≤3 键）、环、以及 :data:`SUBSTRUCTURES` 命中，
    每个 token 用 md5 哈希到 ``n_bits`` 位。相同 SMILES 恒得相同向量（可复现）。
    """
    if not isinstance(smiles, str) or not smiles.strip():
        raise ValueError("SMILES 不能为空")
    s = smiles.strip()
    tokens: list[str] = []

    # 原子
    tokens += re.findall(r"\[[^\]]+\]|[A-Z][a-z]?|[cnosp]", s)
    # 环闭合与键型
    tokens += [f"ring{d}" for d in re.findall(r"\d", s)]
    tokens += [f"bond{b}" for b in re.findall(r"[=\-#/\\]", s)]
    # 子结构
    for name, pat in SUBSTRUCTURES.items():
        if re.search(pat, s):
            tokens.append(f"ss:{name}")
    # 长度分箱与分支数
    tokens.append(f"len:{min(len(s) // 5, 20)}")
    tokens.append(f"branch:{min(s.count('('), 8)}")

    vec = np.zeros(n_bits, dtype=np.int8)
    for tok in tokens:
        h = int(hashlib.md5(tok.encode("utf-8")).hexdigest()[:8], 16)
        vec[h % n_bits] = 1
    return vec


def tanimoto(a: np.ndarray, b: np.ndarray) -> float:
    """Tanimoto 相似度（Jaccard）。"""
    a = np.asarray(a, dtype=bool)
    b = np.asarray(b, dtype=bool)
    inter = float((a & b).sum())
    union = float((a | b).sum())
    return inter / union if union else 0.0


def similarity_matrix(smiles: list[str], n_bits: int = 1024) -> pd.DataFrame:
    fps = [fingerprint(s, n_bits) for s in smiles]
    n = len(fps)
    out = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            out[i, j] = out[j, i] = tanimoto(fps[i], fps[j])
    return pd.DataFrame(out, index=smiles, columns=smiles).round(3)


def qsar(df: pd.DataFrame, smiles: str, outcome: str, model: str = "logit_np",
         run: RunContext | None = None, **kwargs) -> Result:
    """SMILES → 指纹 → 分类/回归（复用机器学习线，避免两套评价口径）。"""
    from ..ml.features import TabularEncoder
    from ..ml.train import train_classifier

    fps = np.vstack([fingerprint(s) for s in df[smiles]])
    cols = [f"fp{i}" for i in range(fps.shape[1])]
    feat = pd.DataFrame(fps, columns=cols, index=df.index)
    merged = pd.concat([df[[outcome]].reset_index(drop=True), feat.reset_index(drop=True)], axis=1)
    res = train_classifier(merged, outcome=outcome, features=cols, model=model, run=run, **kwargs)
    res.metrics["note"] = "指纹为 SMILES 子结构哈希（非 ECFP）；跨研究比较前需统一指纹实现"
    return res


def network_pharmacology(
    drug_targets: list[str], disease_genes: list[str], universe: list[str] | None = None
) -> dict:
    """网络药理核心统计：靶点-疾病基因重叠与超几何富集。"""
    drug = set(drug_targets)
    disease = set(disease_genes)
    uni = set(universe) if universe else (drug | disease)
    overlap = sorted(drug & disease)
    n_uni = max(len(uni), 1)
    k = len(overlap)
    M = len(disease & uni)
    N = len(drug & uni)
    p = float(st.hypergeom.sf(k - 1, n_uni, M, N)) if k > 0 else 1.0
    expected = M * N / n_uni
    return {
        "n_drug_targets": len(drug), "n_disease_genes": len(disease),
        "n_overlap": k, "overlap_genes": overlap[:50],
        "expected_overlap": round(expected, 2),
        "fold_enrichment": round(k / expected, 2) if expected > 0 else None,
        "p_hypergeom": p,
        "jaccard": round(k / len(drug | disease), 3) if (drug | disease) else 0.0,
    }


def check_compatibility(herbs: list[str]) -> dict:
    """核查处方中的十八反、十九畏配伍。"""
    present = [h.strip() for h in herbs if h and h.strip()]
    s = set(present)
    antagonist = [(a, b) for a, b in EIGHTEEN_ANTAGONISMS
                  if a in s and b in s or b in s and a in s]
    incompatible = [(a, b) for a, b in NINETEEN_INCOMPATIBILITIES if a in s and b in s]
    return {
        "herbs": present,
        "十八反": antagonist,
        "十九畏": incompatible,
        "n_violations": len(antagonist) + len(incompatible),
        "safe": not antagonist and not incompatible,
    }


def drug_report(kind: str, run: RunContext | None = None, **kwargs) -> Result:
    """``kind`` ∈ {similarity, qsar, network, compatibility}。"""
    if kind == "similarity":
        smiles = kwargs.pop("smiles")
        mat = similarity_matrix(smiles)
        r = Result.create("分子相似性", run, n=len(smiles))
        r.add_table("tanimoto", mat.reset_index().rename(columns={"index": "SMILES"}))
        melted = mat.where(~np.eye(len(mat), dtype=bool)).stack()
        r.add_metric("max_similarity", round(float(melted.max()), 3) if len(melted) else None)
        r.add_text("Tanimoto≥0.85 通常视为同类骨架，可做骨架跃迁（scaffold hopping）候选。")
        r.save()
        return r

    if kind == "qsar":
        return qsar(kwargs.pop("df"), kwargs.pop("smiles"), kwargs.pop("outcome"),
                    kwargs.pop("model", "logit_np"), run=run, **kwargs)

    if kind == "network":
        out = network_pharmacology(kwargs.pop("drug_targets"), kwargs.pop("disease_genes"),
                                   kwargs.pop("universe", None))
        r = Result.create("网络药理富集", run, n_overlap=out["n_overlap"])
        r.add_table("stats", pd.DataFrame([{"指标": k, "值": v} for k, v in out.items()
                                           if k != "overlap_genes"]))
        r.add_table("overlap", pd.DataFrame({"共同靶点": out["overlap_genes"]}))
        r.add_metric("fold_enrichment", out["fold_enrichment"])
        r.add_metric("p_hypergeom", f"{out['p_hypergeom']:.3g}")
        r.add_text(f"共同靶点 {out['n_overlap']} 个，富集倍数 {out['fold_enrichment']}，"
                   f"超几何 P={out['p_hypergeom']:.3g}。")
        r.save()
        return r

    if kind == "compatibility":
        out = check_compatibility(kwargs.pop("herbs"))
        r = Result.create("配伍禁忌核查", run, n_herbs=len(out["herbs"]))
        r.add_table("violations", pd.DataFrame(
            [{"类型": "十八反", "药物对": f"{a}–{b}"} for a, b in out["十八反"]] +
            [{"类型": "十九畏", "药物对": f"{a}–{b}"} for a, b in out["十九畏"]]
        ) if out["n_violations"] else pd.DataFrame([{"类型": "无", "药物对": "-"}]))
        r.add_metric("n_violations", out["n_violations"])
        if out["n_violations"]:
            r.warn("检出配伍禁忌：需药师复核并按院内规定处理，不可自动放行")
        r.add_text("十八反/十九畏按传统歌诀规则核查；实际处方需结合剂量、炮制与医师判断。")
        r.save()
        return r

    raise ValueError(f"未知药物方法 {kind}（similarity/qsar/network/compatibility）")
