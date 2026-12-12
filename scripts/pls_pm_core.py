# -*- coding: utf-8 -*-
"""PLS-PM（偏最小二乘路径建模）核心实现。

对齐 R 包 plspm 的默认口径：
- 外部模型 Mode A（反映性），指标先 z-score 标准化
- 内部估计 scheme = centroid（内部权重取相关系数符号）
- 迭代至外部权重收敛（Lohmöller 算法）
- 路径系数用 OLS 估计，R² 为决定系数
- GoF = sqrt(mean(communality) * mean(R²))，communality = mean(λ²)
- 显著性用 bootstrap 重采样（t = β/SE）

无第三方依赖（numpy/pandas 即可）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class PLSPMResult:
    lv_names: list[str]
    weights: pd.DataFrame          # 外部权重 (指标 × LV)
    loadings: pd.DataFrame         # 外部载荷 (指标 × LV)
    scores: pd.DataFrame           # 潜变量得分 (样本 × LV)
    paths: pd.DataFrame            # 路径系数 (行=内生, 列=外生)
    r2: pd.Series                  # 各内生 LV 的 R²
    communality: pd.Series         # 各块 communality
    gof: float
    n_iter: int
    converged: bool
    extra: dict = field(default_factory=dict)


def _standardize(a: np.ndarray) -> np.ndarray:
    mu = a.mean(axis=0)
    sd = a.std(axis=0, ddof=1)
    sd[sd == 0] = 1.0
    return (a - mu) / sd


def pls_pm(
    X: pd.DataFrame,
    blocks: list[list[str]],
    path_matrix: pd.DataFrame,
    tol: float = 1e-7,
    max_iter: int = 500,
    scheme: str = "centroid",
) -> PLSPMResult:
    """估计 PLS 路径模型。

    Parameters
    ----------
    X : 指标数据框（已剔除 id 等非指标列）
    blocks : 每个潜变量对应的指标名列表，顺序即潜变量顺序
    path_matrix : 内部模型布尔矩阵，index=行(被影响), columns=列(施加影响)；
                  1 表示「列 → 行」
    """
    lv_names = list(path_matrix.index)
    if len(blocks) != len(lv_names):
        raise ValueError("blocks 数量与潜变量数量不一致")

    n = len(X)
    Xs = pd.DataFrame(_standardize(X.to_numpy(float)), columns=X.columns)

    # 初始外部权重
    W = {lv: np.ones(len(cols)) for lv, cols in zip(lv_names, blocks)}
    E = path_matrix.to_numpy(float)

    Y = {}
    for lv, cols in zip(lv_names, blocks):
        y = Xs[cols].to_numpy() @ W[lv]
        Y[lv] = (y - y.mean()) / y.std(ddof=1)

    converged = False
    it = 0
    for it in range(1, max_iter + 1):
        Ymat = np.column_stack([Y[lv] for lv in lv_names])
        # 内部估计 Z = Y @ Ew.T：内部关系取路径矩阵的无向并集，
        # 否则纯外生块（如 IMAG）没有入边，内部估计恒为 0，权重会塌成 0
        Adj = ((E + E.T) > 0).astype(float)
        if scheme == "centroid":
            C = np.corrcoef(Ymat, rowvar=False)
            Ew = np.sign(C) * Adj
        elif scheme == "factorial":
            C = np.corrcoef(Ymat, rowvar=False)
            Ew = C * Adj
        else:
            Ew = Adj
        Zmat = Ymat @ Ew.T

        W_new = {}
        delta = 0.0
        for k, (lv, cols) in enumerate(zip(lv_names, blocks)):
            z = Zmat[:, k]
            w = Xs[cols].to_numpy().T @ z / n
            y = Xs[cols].to_numpy() @ w
            sd = y.std(ddof=1)
            if sd == 0:
                raise RuntimeError(f"{lv} 的潜变量得分为常数，检查块内指标")
            y = (y - y.mean()) / sd
            w = w / sd
            delta += np.abs(w - W[lv]).sum()
            W_new[lv] = w
            Y[lv] = y
        W = W_new
        if delta < tol:
            converged = True
            break

    # 载荷与权重矩阵
    w_rows, l_rows = [], []
    for lv, cols in zip(lv_names, blocks):
        y = Y[lv]
        for j, c in enumerate(cols):
            w_rows.append((c, lv, W[lv][j]))
            l_rows.append((c, lv, float(np.corrcoef(Xs[c].to_numpy(), y)[0, 1])))
    weights = pd.DataFrame(w_rows, columns=["indicator", "lv", "weight"])
    loadings = pd.DataFrame(l_rows, columns=["indicator", "lv", "loading"])
    w_tab = weights.pivot(index="indicator", columns="lv", values="weight")[lv_names]
    l_tab = loadings.pivot(index="indicator", columns="lv", values="loading")[lv_names]

    scores = pd.DataFrame({lv: Y[lv] for lv in lv_names})

    # 路径系数：对每个内生 LV 做 OLS
    paths = pd.DataFrame(0.0, index=lv_names, columns=lv_names)
    r2 = {}
    communality = {}
    for k, lv in enumerate(lv_names):
        preds = [lv_names[j] for j in range(len(lv_names)) if E[k, j] != 0]
        yv = scores[lv].to_numpy()
        if preds:
            A = np.column_stack([scores[p].to_numpy() for p in preds])
            A1 = np.column_stack([np.ones(n), A])
            beta, *_ = np.linalg.lstsq(A1, yv, rcond=None)
            for j, p in enumerate(preds):
                paths.loc[lv, p] = beta[j + 1]
            resid = yv - A1 @ beta
            r2[lv] = 1 - resid.var(ddof=1) / yv.var(ddof=1)
        else:
            r2[lv] = np.nan
        communality[lv] = float((l_tab[lv] ** 2).mean())

    r2s = pd.Series(r2)[[lv for lv in lv_names if not np.isnan(r2[lv])]]
    gof = float(np.sqrt(np.mean(list(communality.values())) * r2s.mean()))

    return PLSPMResult(
        lv_names=lv_names, weights=w_tab, loadings=l_tab, scores=scores,
        paths=paths, r2=pd.Series(r2), communality=pd.Series(communality),
        gof=gof, n_iter=it, converged=converged,
        extra={"outer_weights_raw": weights},
    )


# 各块的质量指标：Cronbach's alpha / DG.rho / AVE / CR
def block_quality(res: PLSPMResult, X: pd.DataFrame, blocks: list[list[str]]) -> pd.DataFrame:
    rows = []
    for lv, cols in zip(res.lv_names, blocks):
        R = np.corrcoef(X[cols].to_numpy(float), rowvar=False)
        p = len(cols)
        alpha = (p / (p - 1)) * (1 - np.trace(R) / (R.sum() - np.trace(R))) if p > 1 else np.nan
        lam = res.loadings[lv].dropna().to_numpy()
        ave = float((lam ** 2).mean())
        cr = float(lam.sum() ** 2 / (lam.sum() ** 2 + (1 - lam ** 2).sum()))
        rows.append({"lv": lv, "n_ind": p, "cronbach_alpha": alpha,
                     "dg_rho": cr, "ave": ave,
                     "communality": res.communality[lv]})
    return pd.DataFrame(rows)


def bootstrap_paths(
    X: pd.DataFrame,
    blocks: list[list[str]],
    path_matrix: pd.DataFrame,
    n_boot: int = 500,
    seed: int = 2026,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """bootstrap 重采样估计路径系数的 SE / t / p。

    返回 (se, t, p)，形状同 paths；只含非零路径。
    """
    base = pls_pm(X, blocks, path_matrix)
    lv = base.lv_names
    E = path_matrix.to_numpy(float)
    edges = [(lv[k], lv[j]) for k in range(len(lv)) for j in range(len(lv)) if E[k, j] != 0]
    base_vals = np.array([base.paths.loc[t, s] for t, s in edges])

    rng = np.random.default_rng(seed)
    n = len(X)
    rec = np.full((n_boot, len(edges)), np.nan)
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        Xb = X.iloc[idx].reset_index(drop=True)
        try:
            rb = pls_pm(Xb, blocks, path_matrix)
        except Exception:
            continue
        vals = np.array([rb.paths.loc[t, s] for t, s in edges])
        # 潜变量方向可能在重采样中翻转，按与基准解的相关性对齐符号
        if np.corrcoef(vals, base_vals)[0, 1] < 0:
            vals = -vals
        rec[b] = vals

    se_vals = np.nanstd(rec, axis=0, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        t_vals = base_vals / se_vals
    from scipy import stats
    p_vals = 2 * stats.t.sf(np.abs(t_vals), df=n - 1)

    se = pd.DataFrame(0.0, index=lv, columns=lv)
    tt = pd.DataFrame(0.0, index=lv, columns=lv)
    pp = pd.DataFrame(1.0, index=lv, columns=lv)
    for (target, src), s_, t_, p_ in zip(edges, se_vals, t_vals, p_vals):
        se.loc[target, src] = s_
        tt.loc[target, src] = t_
        pp.loc[target, src] = p_
    return se, tt, pp


def star(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"
