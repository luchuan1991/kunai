"""线性回归逐步控制混杂：粗模型 → 逐步校正模型。"""
from __future__ import annotations

import pandas as pd
import statsmodels.api as sm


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

    支持：
      - None：使用默认三模型；
      - list of dict：每个 dict 含 ``name`` 与 ``covariates`` 键；
      - list of tuple：每个 tuple 为 ``(name, cov_list)``。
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
    依次拟合多个线性回归模型，返回暴露变量的效应对比表。

    每个模型以暴露变量为核心，逐步加入协变量以控制混杂：
      - 默认 Model1（粗模型）：outcome ~ exposure；
      - 默认 Model2：outcome ~ exposure + 前一半协变量；
      - 默认 Model3（全校正）：outcome ~ exposure + 全部协变量。

    参数
    ----
    df : DataFrame
        数据，需包含 outcome、exposure 及 covariates 列。
    outcome : str
        连续结局变量名。
    exposure : str
        核心暴露变量名。
    covariates : list
        协变量名列表。
    model_specs : None 或 list, 可选
        自定义模型序列，元素为 dict（``{"name":..., "covariates":[...]}``）
        或 tuple（``(name, cov_list)``）。为 None 时使用默认三模型。

    返回
    ----
    DataFrame
        每行一个模型，列：model、exposure_beta、se、p、ci_lower、ci_upper、
        adjusted_covariates。
    """
    covariates = list(covariates)
    cols_needed = [outcome, exposure] + covariates
    df = df.dropna(subset=cols_needed).copy()
    y = df[outcome].astype(float)

    rows = []
    for name, covs in _normalize_specs(model_specs, covariates):
        X = sm.add_constant(df[[exposure] + covs].astype(float))
        res = sm.OLS(y, X).fit()

        beta = float(res.params[exposure])
        se = float(res.bse[exposure])
        p = float(res.pvalues[exposure])
        ci = res.conf_int(alpha=0.05).loc[exposure]

        rows.append({
            "model": name,
            "exposure_beta": beta,
            "se": se,
            "p": p,
            "ci_lower": float(ci.iloc[0]),
            "ci_upper": float(ci.iloc[1]),
            "adjusted_covariates": ", ".join(covs) if covs else "None",
        })

    return pd.DataFrame(rows)
