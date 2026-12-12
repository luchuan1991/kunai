"""Cox 比例风险回归逐步控制混杂：粗 HR → 校正 HR（aHR）。"""
from __future__ import annotations

import pandas as pd
from lifelines import CoxPHFitter


def _sanitize(name: str) -> str:
    """清洗列名：仅保留字母、数字与下划线，其余字符替换为下划线。

    lifelines 对列名有要求（不允许空格等非法字符），故先做清洗。
    """
    return "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in str(name))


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
    """将 model_specs 规范化为 [(name, cov_list), ...]。"""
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


def fit_all(df: pd.DataFrame, duration: str, event: str, exposure: str,
            covariates: list, model_specs=None) -> pd.DataFrame:
    """
    依次拟合多个 Cox 比例风险回归模型，返回暴露变量的 HR 对比表。

    每个模型以暴露变量为核心，逐步加入协变量控制混杂：
      - 默认 Model1（粗 HR）：duration/event ~ exposure；
      - 默认 Model2：~ exposure + 前一半协变量；
      - 默认 Model3（校正 HR / aHR）：~ exposure + 全部协变量。

    HR 与 95% CI 直接取自 ``CoxPHFitter.summary``（exp(coef) 及其置信区间）。

    参数
    ----
    df : DataFrame
        数据，需包含 duration、event、exposure 及 covariates 列。
    duration : str
        生存时间列名。
    event : str
        事件指示列名（0/1）。
    exposure : str
        核心暴露变量名。
    covariates : list
        协变量名列表。
    model_specs : None 或 list, 可选
        自定义模型序列，为 None 时使用默认三模型。

    返回
    ----
    DataFrame
        每行一个模型，列：model、HR、ci_lower、ci_upper、p、adjusted_covariates。
    """
    covariates = list(covariates)

    # 清洗列名以兼容 lifelines
    rename = {}
    for c in [duration, event, exposure] + covariates:
        clean = _sanitize(c)
        if clean != str(c):
            rename[str(c)] = clean
    if rename:
        df = df.rename(columns=rename)

    dur = _sanitize(duration)
    evt = _sanitize(event)
    exp = _sanitize(exposure)
    covs_clean = [_sanitize(c) for c in covariates]

    sub = df[[dur, evt, exp] + covs_clean].dropna()

    rows = []
    for name, covs in _normalize_specs(model_specs, covs_clean):
        model_cols = [dur, evt, exp] + covs
        cph = CoxPHFitter()
        cph.fit(sub[model_cols], duration_col=dur, event_col=evt)

        s = cph.summary
        hr = float(s.loc[exp, "exp(coef)"])
        ci_lower = float(s.loc[exp, "exp(coef) lower 95%"])
        ci_upper = float(s.loc[exp, "exp(coef) upper 95%"])
        p = float(s.loc[exp, "p"])

        rows.append({
            "model": name,
            "HR": hr,
            "ci_lower": ci_lower,
            "ci_upper": ci_upper,
            "p": p,
            "adjusted_covariates": ", ".join(covs) if covs else "None",
        })

    return pd.DataFrame(rows)
