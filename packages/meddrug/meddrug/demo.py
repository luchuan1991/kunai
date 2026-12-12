"""meddrug 端到端演示。

运行：python -m meddrug.demo
"""

from __future__ import annotations

import numpy as np

from meddrug.fingerprint import morgan_fingerprint, tanimoto, tanimoto_matrix
from meddrug.qsar import train_qsar, predict_qsar, q2_score
from meddrug.drug_repurpose import reverse_signature_score, repurpose_rank
from meddrug.herb_compat import check_incompatibility


def demo():
    # 1. 分子指纹 + 相似性
    smiles = ["CCO", "CCCCO", "CCCCCC", "c1ccccc1", "c1ccccc1O"]
    fps = [morgan_fingerprint(s) for s in smiles]
    print("【分子指纹 + Tanimoto 相似性】")
    print(f"  乙醇 vs 正丁醇: {tanimoto(fps[0], fps[1]):.3f}")
    print(f"  乙醇 vs 己烷:   {tanimoto(fps[0], fps[2]):.3f}")
    print(f"  苯 vs 苯酚:     {tanimoto(fps[3], fps[4]):.3f}")
    M = tanimoto_matrix(fps)
    print(f"  相似矩阵形状: {M.shape}，对角线 {M[0,0]}")

    # 2. QSAR（指纹 → 活性，用相似性构造合成活性）
    print("\n【QSAR 构效关系】")
    y = np.array([0.5, 0.8, 1.2, 0.3, 0.6])
    model = train_qsar(fps, y, method="ridge")
    yhat = predict_qsar(model, fps)
    print(f"  真实活性: {y}")
    print(f"  预测活性: {np.round(yhat, 2)}")
    print(f"  Q²: {q2_score(y, yhat):.3f}")

    # 3. 药物重定位（逆转签名）
    print("\n【药物重定位（逆转签名）】")
    genes = ["G1", "G2", "G3", "G4", "G5"]
    disease_sig = {"G1": 2.0, "G2": 1.5, "G3": -1.0, "G4": -2.0, "G5": 0.5}
    drug_sigs = {
        "候选药A（逆转）": {"G1": -1.5, "G2": -1.2, "G3": 1.8, "G4": 2.2, "G5": -0.3},
        "候选药B（同向）": {"G1": 1.5, "G2": 1.0, "G3": -1.5, "G4": -1.8, "G5": 0.3},
        "候选药C（无关）": {"G1": 0.1, "G2": -0.1, "G3": 0.2, "G4": -0.2, "G5": 0.0},
    }
    ranked = repurpose_rank(drug_sigs, disease_sig, genes)
    for name, s in ranked:
        print(f"  {name}: 逆转评分 {s:+.3f}")

    # 4. 配伍禁忌
    print("\n【中西药配伍互斥】")
    print(f"  甘草+海藻: {check_incompatibility(['甘草', '海藻'])}")
    print(f"  藜芦+人参: {check_incompatibility(['藜芦', '人参'])}")
    print(f"  人参+五灵脂: {check_incompatibility(['人参', '五灵脂'])}")
    print(f"  桂枝汤(无禁忌): {check_incompatibility(['桂枝', '芍药', '甘草', '生姜', '大枣'])}")


if __name__ == "__main__":
    demo()
