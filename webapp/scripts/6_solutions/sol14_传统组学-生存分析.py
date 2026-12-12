"""sol14 传统组学 · 生存分析 — 接入平台核心库 medbio。

用 medbio.lasso_cox 完成「LASSO-Cox 预后签名筛选」，演示生存分析核心环节。
完整方案含 Cox 回归、时变 ROC、校准曲线，此处聚焦平台已封装的 LASSO-Cox。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

import numpy as np
from medbio.survival import lasso_cox

rng = np.random.default_rng(7)
n_genes, n_samples = 20, 60

# 模拟：前 5 个基因与生存真实相关，其余 15 个为噪声
X = rng.normal(0, 1, (n_genes, n_samples)).T   # 60 样本 × 20 基因
true_beta = np.zeros(n_genes)
true_beta[:5] = [0.8, 0.6, 0.5, -0.7, -0.6]
lin = X @ true_beta
time = np.clip(rng.uniform(20, 80, n_samples) - lin * 5, 1, None)
event = rng.binomial(1, 0.6, n_samples)

beta, selected = lasso_cox(X, time, event, alpha=0.1, max_iter=200)

print("【LASSO-Cox 预后签名】")
print(f"  系数非零基因数: {len(selected)}")
print(f"  |beta| 前5真相关均值 = {np.abs(beta[:5]).mean():.2f}")
print(f"  |beta| 后15噪声均值 = {np.abs(beta[5:]).mean():.2f}")
print("  注：教学版 ISTA，正式分析建议用 R glmnet / sksurv。")
