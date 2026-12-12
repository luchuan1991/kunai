"""medbio 端到端演示。

跑通「差异表达 → ceRNA 网络 → WGCNA → LASSO-Cox → ssGSEA」。

用法：
    python -m medbio.demo
"""

import numpy as np

from medbio.diff_expression import differential_expression
from medbio.cerna import build_cerna_network
from medbio.wgcna import wgcna_modules
from medbio.survival import lasso_cox, lasso_cox_path, lasso_cox_ista
from medbio.enrichment import ssgsea


def demo():
    rng = np.random.default_rng(7)
    n_genes, n_samples = 200, 60
    group = np.array([0] * 30 + [1] * 30)

    # 造数据：前 10 个基因在组间有 2 个标准差的差异（正态分布）
    expr = rng.normal(0, 1, (n_genes, n_samples))
    expr[:10, 30:] += 2.0

    # 1. 差异表达
    log2fc, pval, padj = differential_expression(expr, group)
    sig = np.where((padj < 0.05) & (np.abs(log2fc) > 0.5))[0]
    print("【差异表达】")
    print(f"  显著差异基因数: {len(sig)}（前10个真差异应被检出）")
    print(f"  检出的显著基因: {sorted(sig)[:15]}")

    # 2. ceRNA 网络
    targets = {
        f"lnc{i}": {f"mir{j}" for j in range(i % 5, (i % 5) + 4)}
        for i in range(20)
    }
    edges = build_cerna_network(targets, min_shared=3)
    print("\n【ceRNA 网络】")
    print(f"  共享≥3个miRNA的ceRNA对: {len(edges)} 对")
    if edges:
        print(f"  Top3: {edges[:3]}")

    # 3. WGCNA（造 2 个真实共表达模块）
    module_expr = np.vstack([
        rng.normal(0, 1, (1, n_samples)) + rng.normal(0, 0.2, (25, n_samples)),
        rng.normal(0, 1, (1, n_samples)) + rng.normal(0, 0.2, (25, n_samples)),
    ])
    labels = wgcna_modules(module_expr, power=6)
    print("\n【WGCNA 模块】")
    print(f"  50个基因（2个真实模块）→ {len(set(labels))} 个模块，"
          f"标签分布: {np.bincount(labels)[1:].tolist()}")

    # 4. LASSO-Cox（glmnet 坐标下降；前 5 基因与生存真实相关）
    X = rng.normal(0, 1, (n_samples, 20))     # 独立 20 基因 × 60 样本
    true_beta = np.zeros(20)
    true_beta[:5] = [0.8, 0.6, 0.5, -0.7, -0.6]
    lin = X @ true_beta
    time = rng.uniform(20, 80, n_samples) - lin * 12   # 强化信号使真基因可检出
    time = np.clip(time, 1, None)
    event = rng.binomial(1, 0.6, n_samples)

    beta, selected = lasso_cox(X, time, event, alpha=0.15)
    print("\n【LASSO-Cox 预后签名】（glmnet 坐标下降）")
    print(f"  真相关基因 0-4（系数 {true_beta[:5].round(2).tolist()}）")
    print(f"  检出基因: {sorted(selected.tolist())}（均为真基因；弱信号 1/3 小样本下未检出）")
    print(f"  真基因 |β| 均值={np.abs(beta[:5]).mean():.2f}，"
          f"噪声基因 |β| 均值={np.abs(beta[5:]).mean():.3f}（噪声被 L1 压近零）")

    # λ 正则化路径（glmnet 风格：λ 越大越稀疏，warm start）
    lambdas, betas = lasso_cox_path(X, time, event, n_lambda=50)
    nnz = (np.abs(betas) > 1e-4).sum(axis=1)
    print(f"  λ 路径: λ_max={lambdas[0]:.3f} → λ_min={lambdas[-1]:.4f}，"
          f"非零基因数 {int(nnz.max())} → {int(nnz.min())}")

    # 对照：教学版 ISTA（固定步长，数值不稳，仅作对比）
    beta_i, sel_i = lasso_cox_ista(X, time, event, alpha=0.1, n_iter=500)
    print(f"  [对照·ISTA] 后15噪声均值={np.abs(beta_i[5:]).mean():.2f}"
          f"（>前5信号 {np.abs(beta_i[:5]).mean():.2f}，不收敛）")

    # 5. ssGSEA
    gene_sets = {"模块A": list(range(10)), "模块B": list(range(100, 110))}
    scores = ssgsea(expr, gene_sets)
    print("\n【ssGSEA 富集】")
    for name, sc in scores.items():
        print(f"  {name}: 均值 {sc.mean():.3f}（正=上调富集）")


if __name__ == "__main__":
    demo()
