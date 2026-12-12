"""因果中介分析（NDE / NIE）模块。

对应资产库第四十五章，需求 R-12。

用回归法（Baron-Kenny 现代版）估计自然直接效应（NDE）、自然间接效应（NIE）
及中介比例，补充 bootstrap SE/CI、协变量调整、二值结局支持。

模型（连续结局）：
    M = a0 + a*T + e1          （中介方程）
    Y = b0 + c'*T + b*M + e2   （结局方程）
则 NIE = a*b，NDE = c'，总效应 TE = NDE + NIE = c' + a*b。

用法：
    from medcausal import mediation_analysis
    result = mediation_analysis(treatment, mediator, outcome)
    result["NIE"], result["NDE"], result["prop_mediated"]
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from medcausal._utils import (
    _as_float_array,
    _bootstrap,
    _check_lengths_equal,
    _ci_bounds,
    _percentile_ci,
    _z_to_p,
)


def _residualize(y, covariates):
    """把 y 对 covariates 线性回归后返回残差。"""
    X = np.column_stack([np.ones(len(y)), covariates])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return y - X @ beta


def _mediation_effects(treatment, mediator, outcome, covariates=None,
                       binary_outcome: bool = False) -> dict:
    """计算中介效应点估计（供 bootstrap 复用）。

    返回 {total_effect, NDE, NIE, prop_mediated}。
    """
    treatment = _as_float_array(treatment, name="处理 treatment")
    mediator = _as_float_array(mediator, name="中介 mediator")
    outcome = _as_float_array(outcome, name="结局 outcome")

    t = treatment
    m = mediator
    y = outcome
    if covariates is not None:
        covariates = _as_float_array(covariates, name="协变量 covariates")
        if covariates.ndim == 1:
            covariates = covariates.reshape(-1, 1)
        t = _residualize(t, covariates)
        m = _residualize(m, covariates)
        y = _residualize(y, covariates)

    # 中介方程 M = a0 + a*T
    from sklearn.linear_model import LinearRegression

    a = float(LinearRegression().fit(t.reshape(-1, 1), m).coef_[0])

    if binary_outcome:
        # 结局方程：logit(P(Y=1)) = b0 + c'*T + b*M（乘积法，对数比值尺度）
        from sklearn.linear_model import LogisticRegression

        y_bin = _as_float_array(outcome, name="结局 outcome")
        if not np.all(np.isin(np.unique(y_bin), [0.0, 1.0])):
            raise ValueError("binary_outcome=True 时结局必须为 0/1")
        X = np.column_stack([t, m])
        clf = LogisticRegression(max_iter=1000).fit(X, y_bin)
        c_prime = float(clf.coef_[0, 0])
        b = float(clf.coef_[0, 1])
    else:
        X = np.column_stack([t, m])
        coef = LinearRegression().fit(X, y).coef_
        c_prime = float(coef[0])
        b = float(coef[1])

    nie = a * b
    nde = c_prime
    te = nde + nie
    prop = nie / te if abs(te) > 1e-8 else 0.0
    return {
        "total_effect": float(te),
        "NDE": float(nde),
        "NIE": float(nie),
        "prop_mediated": float(prop),
    }


def mediation_analysis(treatment, mediator, outcome, covariates=None,
                       binary_outcome: bool = False, n_bootstrap: int = 1000,
                       random_state: int = 42) -> dict:
    """因果中介分析（含 bootstrap SE/CI、协变量调整、二值结局）。（R-12）

    参数:
        treatment: 处理变量 (n,)。
        mediator: 中介变量 (n,)（连续）。
        outcome: 结局变量 (n,)；binary_outcome=True 时须 0/1。
        covariates: 可选协变量 (n, q)；传入时先对 T/M/Y 回归残差化。
        binary_outcome: 结局是否二值（True 走 logistic 乘积法，效应在对数比值尺度）。
        n_bootstrap: bootstrap 次数。
        random_state: 随机种子。

    返回:
        dict，键：total_effect / NDE / NIE / prop_mediated（旧 4 键保留），
        以及 se_te / se_nde / se_nie / se_prop，
        ci_low_nde / ci_high_nde / ci_low_nie / ci_high_nie，
        p_nde / p_nie / p_prop。
    """
    treatment = _as_float_array(treatment, name="处理 treatment")
    mediator = _as_float_array(mediator, name="中介 mediator")
    outcome = _as_float_array(outcome, name="结局 outcome")
    _check_lengths_equal({"treatment": treatment, "mediator": mediator, "outcome": outcome})

    point = _mediation_effects(treatment, mediator, outcome,
                               covariates=covariates, binary_outcome=binary_outcome)

    arrays = [treatment, mediator, outcome]
    if covariates is not None:
        covariates = _as_float_array(covariates, name="协变量 covariates")
        if covariates.ndim == 1:
            covariates = covariates.reshape(-1, 1)
        arrays.append(covariates)

    def _boot_fn(key: str):
        def fn(*arrs):
            t = arrs[0]
            m = arrs[1]
            o = arrs[2]
            cov = arrs[3] if len(arrs) > 3 else None
            return _mediation_effects(t, m, o, covariates=cov,
                                      binary_outcome=binary_outcome)[key]
        return fn

    boot_te = _bootstrap(_boot_fn("total_effect"), *arrays,
                         n_bootstrap=n_bootstrap, random_state=random_state)
    boot_nde = _bootstrap(_boot_fn("NDE"), *arrays,
                          n_bootstrap=n_bootstrap, random_state=random_state)
    boot_nie = _bootstrap(_boot_fn("NIE"), *arrays,
                          n_bootstrap=n_bootstrap, random_state=random_state)
    boot_prop = _bootstrap(_boot_fn("prop_mediated"), *arrays,
                           n_bootstrap=n_bootstrap, random_state=random_state)

    se_te = float(np.std(boot_te, ddof=1))
    se_nde = float(np.std(boot_nde, ddof=1))
    se_nie = float(np.std(boot_nie, ddof=1))
    se_prop = float(np.std(boot_prop, ddof=1))

    ci_low_nde, ci_high_nde = _percentile_ci(boot_nde)
    ci_low_nie, ci_high_nie = _percentile_ci(boot_nie)
    ci_low_te, ci_high_te = _percentile_ci(boot_te)
    ci_low_prop, ci_high_prop = _percentile_ci(boot_prop)

    p_nde = _z_to_p(point["NDE"] / se_nde) if se_nde > 0 else 1.0
    p_nie = _z_to_p(point["NIE"] / se_nie) if se_nie > 0 else 1.0
    p_prop = _z_to_p(point["prop_mediated"] / se_prop) if se_prop > 0 else 1.0
    p_te = _z_to_p(point["total_effect"] / se_te) if se_te > 0 else 1.0

    return {
        "total_effect": float(point["total_effect"]),
        "NDE": float(point["NDE"]),
        "NIE": float(point["NIE"]),
        "prop_mediated": float(point["prop_mediated"]),
        "se_te": se_te,
        "se_nde": se_nde,
        "se_nie": se_nie,
        "se_prop": se_prop,
        "ci_low_te": float(ci_low_te),
        "ci_high_te": float(ci_high_te),
        "ci_low_nde": float(ci_low_nde),
        "ci_high_nde": float(ci_high_nde),
        "ci_low_nie": float(ci_low_nie),
        "ci_high_nie": float(ci_high_nie),
        "ci_low_prop": float(ci_low_prop),
        "ci_high_prop": float(ci_high_prop),
        "p_te": p_te,
        "p_nde": p_nde,
        "p_nie": p_nie,
        "p_prop": p_prop,
    }


__all__ = ["mediation_analysis"]
