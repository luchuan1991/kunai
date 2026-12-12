"""逻辑回归逐步控制混杂：粗 OR → 校正 OR（aOR）。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .config import Z


def _default_specs(covariates: list):
    """默认模型序列：Model1=仅暴露，Model2=暴露+前一半协变量，Model3=暴露+全部协变量。"""
    covariates = list(covariates)
    half = len(covariates) // 2
    return [
        ("Model1", []),
        ("Model2", covariates[:half]),
        ("Model3", covariates),
    ]


def _normalize_specs(model_specs, covariates: list):
    """将 model_specs 规范化为 [(name, cov_list), ...]。

    支持 None / list of dict（``{"name":..., "covariates":[...]}``）/
    list of tuple（``(name, cov_list)``）。
    """
    if model_specs is None:
        return _default_specs(covariates)
    out = []
    for i, spec in enumerate(model_specs):
        if isinstance(spec, dict):
            name = spec.get("name", f"Model{i + 1}")
            covs = list(spec.get("covariates", []))
        else:
            name, covs = spec
            covs = list(covs)
        out.append((name, covs))
    return out


def fit_all(df: pd.DataFrame, outcome: str, exposure: str,
            covariates: list, model_specs=None) -> pd.DataFrame:
    """
    依次拟合多个逻辑回归模型，返回暴露变量的 OR 对比表。

    每个模型以暴露变量为核心，逐步加入协变量控制混杂：
      - 默认 Model1（粗 OR）：outcome ~ exposure；
      - 默认 Model2：outcome ~ exposure + 前一半协变量；
      - 默认 Model3（校正 OR / aOR）：outcome ~ exposure + 全部协变量。

    OR = exp(beta)，95% CI = exp(beta ± 1.96 * SE)。

    参数
    ----
    df : DataFrame
        数据，需包含 outcome、exposure 及 covariates 列。
    outcome : str
        二分类结局变量名（取值 0/1）。
    exposure : str
        核心暴露变量名。
    covariates : list
        协变量名列表。
    model_specs : None 或 list, 可选
        自定义模型序列，为 None 时使用默认三模型。

    返回
    ----
    DataFrame
        每行一个模型，列：model、OR、ci_lower、ci_upper、p、adjusted_covariates。
    """
    covariates = list(covariates)
    cols_needed = [outcome, exposure] + covariates
    df = df.dropna(subset=cols_needed).copy()
    y = df[outcome].astype(float)

    if y.nunique() != 2:
        raise ValueError(f"Outcome '{outcome}' must be binary (0/1).")

    rows = []
    for name, covs in _normalize_specs(model_specs, covariates):
        X = sm.add_constant(df[[exposure] + covs].astype(float))
        res = sm.Logit(y, X).fit(disp=0)

        beta = float(res.params[exposure])
        se = float(res.bse[exposure])
        p = float(res.pvalues[exposure])

        or_val = float(np.exp(beta))
        ci_lower = float(np.exp(beta - Z * se))
        ci_upper = float(np.exp(beta + Z * se))

        rows.append({
            "model": name,
            "OR": or_val,
            "ci_lower": ci_lower,
            "ci_upper": ci_upper,
            "p": p,
            "adjusted_covariates": ", ".join(covs) if covs else "None",
        })

    return pd.DataFrame(rows)
