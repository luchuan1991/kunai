"""已知真值仿真数据生成器（DGP）。

所有测试通过本模块获得已知真值的仿真数据，用于校验估计量偏差与覆盖率。
每个 DGP 函数均返回 dict（含数据数组与真值），默认 seed 固定保证可复现。

- DGP-1：线性同方差、ATE 真值 2.0（稳健方差覆盖率校验）
- DGP-2：PSM/IPTW 混杂（ATE 真值 1.0）
- DGP-3：因果中介（a=1.5, b=0.8, c'=1.0）
- DGP-4：孟德尔随机化 k=10 IV（真因果 0.8，注入多效性离群）
- DGP-5：3 时点时变混杂 MSM（cumulative 斜率真值 1.0）
- DGP-6：交错 DiD（3 组、处理时点错开、无预期效应动态效应）
- DGP-7：CATE 异质性（X 分两亚组，效应 1 vs 3）
"""

from __future__ import annotations

from typing import Dict

import numpy as np


def _expit(x: np.ndarray) -> np.ndarray:
    """数值稳定的 sigmoid。"""
    x = np.clip(np.asarray(x, dtype=float), -50, 50)
    return 1.0 / (1.0 + np.exp(-x))


def make_dgp1(n: int = 2000, seed: int = 42) -> Dict:
    """DGP-1：线性同方差，ATE 真值 2.0。

    用于 _sandwich_se / _hajek_iptw_se 的覆盖率与偏差校验。
    """
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, (n, 3))
    treatment = (rng.random(n) < _expit(0.8 * X[:, 0])).astype(float)
    y = 2.0 * treatment + 0.5 * X[:, 0] + 0.3 * X[:, 1] + rng.normal(0, 1, n)
    return {"y": y, "treatment": treatment, "X": X, "ate": 2.0}


def make_dgp2(n: int = 2000, seed: int = 42, confounding: float = 1.0) -> Dict:
    """DGP-2：PSM/IPTW 混杂，ATE 真值 1.0（混杂强度可调）。

    额外返回 ps_true（真实倾向得分），供已知 PS 下的稳健 SE 覆盖率校验。
    """
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, (n, 4))
    logit = confounding * (X[:, 0] + X[:, 1])
    ps_true = _expit(logit)
    treatment = (rng.random(n) < ps_true).astype(float)
    y = 1.0 * treatment + X[:, 0] + X[:, 1] + 0.3 * X[:, 2] + rng.normal(0, 1, n)
    return {"y": y, "treatment": treatment, "X": X, "ate": 1.0, "ps_true": ps_true}


def make_dgp3(n: int = 8000, seed: int = 42) -> Dict:
    """DGP-3：因果中介。M = a·T，Y = c'·T + b·M。

    真值：a=1.5, b=0.8, c'=1.0 → NIE=1.2, NDE=1.0, TE=2.2。
    n 默认较大，保证处理-中介高相关下直接/间接效应点估计足够精确。
    """
    rng = np.random.default_rng(seed)
    T = (rng.random(n) < 0.5).astype(float)
    M = 1.5 * T + rng.normal(0, 0.5, n)
    Y = 1.0 * T + 0.8 * M + rng.normal(0, 1, n)
    return {
        "treatment": T,
        "mediator": M,
        "outcome": Y,
        "a": 1.5,
        "b": 0.8,
        "cprime": 1.0,
        "te": 2.2,
        "nde": 1.0,
        "nie": 1.2,
    }


def make_dgp4(k: int = 10, seed: int = 42, n_outlier: int = 2,
              pleiotropy: float = 0.3) -> Dict:
    """DGP-4：孟德尔随机化 k 个 IV，真因果效应 0.8，注入水平多效性离群。

    离群 IV 的 beta_gy 额外加上 pleiotropy（直接效应）。
    """
    rng = np.random.default_rng(seed)
    beta_gx = rng.uniform(0.1, 0.5, k)
    se_gx = rng.uniform(0.02, 0.08, k)
    se_gy = rng.uniform(0.02, 0.08, k)
    true_causal = 0.8
    beta_gy = true_causal * beta_gx
    outlier_idx = np.array([], dtype=int)
    if n_outlier > 0:
        outlier_idx = rng.choice(k, size=n_outlier, replace=False)
        beta_gy = beta_gy.copy()
        beta_gy[outlier_idx] += pleiotropy
    return {
        "beta_gy": beta_gy,
        "se_gy": se_gy,
        "beta_gx": beta_gx,
        "se_gx": se_gx,
        "true_causal": true_causal,
        "outlier_idx": outlier_idx,
    }


def make_dgp5(n: int = 3000, seed: int = 42) -> Dict:
    """DGP-5：3 时点时变混杂 MSM。

    时变混杂 L_t 影响后续处理与结局，但不被处理影响（干净累积暴露模型）：
        L0 ~ N(0,1)
        A0 ~ Bern(expit(0.6·L0 - 0.2))
        L1 = 0.5·L0 + N(0,0.5)；  A1 ~ Bern(expit(0.6·L1 - 0.2 + 0.5·A0))
        L2 = 0.5·L1 + N(0,0.5)；  A2 ~ Bern(expit(0.6·L2 - 0.2 + 0.5·A1))
        Y  = 1.0·(A0+A1+A2) + 0.5·L0 + 0.3·L1 + 0.2·L2 + N(0,0.5)

    真值：cumulative 斜率 = 1.0；history 系数 = [1.0, 1.0, 1.0]；
    全程暴露 vs 全程不暴露 = 3.0。
    """
    rng = np.random.default_rng(seed)
    L0 = rng.normal(0, 1, n)
    A0 = (rng.random(n) < _expit(0.6 * L0 - 0.2)).astype(float)
    L1 = 0.5 * L0 + rng.normal(0, 0.5, n)
    A1 = (rng.random(n) < _expit(0.6 * L1 - 0.2 + 0.5 * A0)).astype(float)
    L2 = 0.5 * L1 + rng.normal(0, 0.5, n)
    A2 = (rng.random(n) < _expit(0.6 * L2 - 0.2 + 0.5 * A1)).astype(float)

    treatment_history = np.column_stack([A0, A1, A2])
    covariates = np.stack([L0, L1, L2], axis=1).reshape(n, 3, 1)  # (n, T, p)
    baseline_covariates = L0.reshape(-1, 1)  # (n, q)
    y = (1.0 * (A0 + A1 + A2) + 0.5 * L0 + 0.3 * L1 + 0.2 * L2
         + rng.normal(0, 0.5, n))
    return {
        "outcome": y,
        "treatment_history": treatment_history,
        "covariates": covariates,
        "baseline_covariates": baseline_covariates,
        "cumulative_slope": 1.0,
        "history_coef": np.array([1.0, 1.0, 1.0]),
        "contrast_always_vs_never": 3.0,
    }


def make_dgp6(n_per_group: int = 300, seed: int = 42) -> Dict:
    """DGP-6：交错 DiD（3 组：never / g=2 / g=3，T=5，无预期效应动态效应）。

    模型：y_it = α_i + λ_t + τ_it + ε_it，τ_it = δ·(t-g+1) 当 t>=g，否则 0。
    真值 δ=1.0。返回 pandas DataFrame + 分组真值。
    """
    import pandas as pd

    rng = np.random.default_rng(seed)
    T = 5
    groups = ["never", 2, 3]  # never 组 g=inf 表示
    rows = []
    unit_id = 0
    truth_att = {}  # (g, t) -> att
    for g in groups:
        for _ in range(n_per_group):
            alpha = rng.normal(0, 0.5)
            for t in range(T):
                lam = 0.5 * t
                if g == "never":
                    tau = 0.0
                else:
                    tau = 1.0 * (t - g + 1) if t >= g else 0.0
                y = alpha + lam + tau + rng.normal(0, 0.5)
                treat = 0 if g == "never" else int(t >= g)
                rows.append({
                    "unit": unit_id,
                    "time": t,
                    "y": y,
                    "treat": treat,
                    "treat_time": np.nan if g == "never" else float(g),
                })
            unit_id += 1
    df = pd.DataFrame(rows)
    # 真值 group-time ATT
    for g in [2, 3]:
        for t in range(g, T):
            truth_att[(g, t)] = 1.0 * (t - g + 1)
    # 事件研究真值（相对时期 e = t - g）
    event_truth = {e: 1.0 * (e + 1) for e in range(0, T - 2)}
    return {
        "data": df,
        "y_col": "y",
        "unit_col": "unit",
        "time_col": "time",
        "treat_time_col": "treat_time",
        "delta": 1.0,
        "truth_att": truth_att,
        "event_truth": event_truth,
        "T": T,
    }


def make_dgp7(n: int = 2000, seed: int = 42) -> Dict:
    """DGP-7：CATE 异质性。X[:,0]>0 亚组效应 3.0，否则 1.0。ATE 真值 2.0。"""
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, (n, 3))
    subgroup = (X[:, 0] > 0).astype(float)
    treatment = (rng.random(n) < 0.5).astype(float)
    tau = np.where(subgroup == 1, 3.0, 1.0)
    y = tau * treatment + 0.5 * X[:, 0] + 0.3 * X[:, 1] + rng.normal(0, 1, n)
    return {"y": y, "treatment": treatment, "X": X, "tau": tau, "ate": 2.0}


__all__ = [
    "make_dgp1",
    "make_dgp2",
    "make_dgp3",
    "make_dgp4",
    "make_dgp5",
    "make_dgp6",
    "make_dgp7",
]
