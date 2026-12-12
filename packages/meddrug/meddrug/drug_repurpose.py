"""药物重定位：扰动谱相似性（CMap / LINCS 范式）。

对应资产库第三十五章（Perturbomics、CMap/LINCS-L1000、扰动谱相似性、
药物重定位四步、中药 vs 西药扰动谱比较）。

核心思想：若药物 A 的扰动谱与疾病 D 的扰动谱"反向相似"（A 上调 D 中下调的基因、
下调 D 中上调的基因），则 A 可能逆转 D，是重定位候选。

用法：
    from meddrug.drug_repurpose import reverse_signature_score, repurpose_rank
    score = reverse_signature_score(drug_sig, disease_sig, gene_names)
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np


def reverse_signature_score(drug_sig: Dict[str, float],
                            disease_sig: Dict[str, float],
                            gene_names: List[str]) -> float:
    """逆转签名评分：drug 上调 disease 下调、drug 下调 disease 上调的基因越多，分越高。

    drug_sig / disease_sig: {gene: log2FC}
    返回 [-1, 1] 区间分数，越接近 1 表示药物越可能逆转疾病。
    """
    scores = []
    for g in gene_names:
        if g not in drug_sig or g not in disease_sig:
            continue
        d_drug = np.sign(drug_sig[g])
        d_dis = np.sign(disease_sig[g])
        if d_drug == 0 or d_dis == 0:
            continue
        # 方向相反则 +，相同则 -
        scores.append(-d_drug * d_dis)
    if not scores:
        return 0.0
    return float(np.mean(scores))


def spearman_similarity(drug_sig: Dict[str, float],
                        disease_sig: Dict[str, float],
                        gene_names: List[str]) -> float:
    """扰动谱的 Spearman 秩相关（衡量整体一致性，非仅方向）。"""
    common = [g for g in gene_names if g in drug_sig and g in disease_sig]
    if len(common) < 3:
        return 0.0
    x = np.array([drug_sig[g] for g in common])
    y = np.array([disease_sig[g] for g in common])
    rx = np.argsort(np.argsort(x))
    ry = np.argsort(np.argsort(y))
    if np.std(rx) == 0 or np.std(ry) == 0:
        return 0.0
    return float(np.corrcoef(rx, ry)[0, 1])


def repurpose_rank(drug_sigs: Dict[str, Dict[str, float]],
                   disease_sig: Dict[str, float],
                   gene_names: List[str]) -> List[Tuple[str, float]]:
    """对所有候选药物按逆转签名评分排序（药物重定位四步的第 4 步）。"""
    scored = []
    for name, sig in drug_sigs.items():
        s = reverse_signature_score(sig, disease_sig, gene_names)
        scored.append((name, s))
    scored.sort(key=lambda x: -x[1])
    return scored
