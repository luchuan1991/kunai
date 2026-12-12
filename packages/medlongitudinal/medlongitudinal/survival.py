"""生存分析模块（对应需求 R5 时变 Cox、R6 固定时点预测）。

顶层仅 import numpy + ``medlongitudinal._utils``；lifelines / statsmodels 在函数体内
局部 import，保证 ``import medlongitudinal`` 不触发重依赖。
"""

from __future__ import annotations

import warnings
from typing import List, Optional

import numpy as np

from medlongitudinal._utils import (
    _auc_roc,
    _check_binary,
    _ci_bounds,
    _confusion,
    _get_pandas,
    _lazy,
    _result,
    _z_to_p,
)

__all__ = ["time_varying_cox", "fixed_timepoint_predict"]


def _summary_to_params_df(summary, covariate_names: List[str]):
    """把 lifelines summary DataFrame 转成统一 params DataFrame（snake_case 列）。"""
    pd = _get_pandas()
    rows = []
    for name in covariate_names:
        if name not in summary.index:
            continue
        s = summary.loc[name]
        rows.append(
            {
                "term": name,
                "coefficient": float(s["coef"]),
                "hazard_ratio": float(s["exp(coef)"]),
                "std_error": float(s["se(coef)"]),
                "z": float(s["z"]),
                "p_value": float(s["p"]),
                "ci_low": float(s["coef lower 95%"]),
                "ci_high": float(s["coef upper 95%"]),
            }
        )
    return pd.DataFrame(rows)


def time_varying_cox(data, subject_id: str = "subject_id", start: str = "start",
                     stop: str = "stop", event: str = "event", covariates=None) -> dict:
    """时变 Cox（lifelines.CoxTimeVaryingFitter，计数过程 start/stop）（R5）。

    参数:
        data: 长格式计数过程 DataFrame（每行一个 [start, stop) 区间，event 仅末区间可为 1）。
        subject_id: 患者 ID 列名。
        start: 区间起点列名。
        stop: 区间终点列名。
        event: 事件指示列名（0/1）。
        covariates: 时变协变量列名列表；None 时用除 id/start/stop/event 外的所有列。

    返回:
        dict 键：
        - effect / se / ci_low / ci_high / p_value（系数尺度，effect=log HR）；
        - hazard_ratio / hr_ci_low / hr_ci_high（exp 变换）；
        - params（DataFrame，全部协变量系数）；
        - model（CoxTimeVaryingFitter）。
    """
    pd = _get_pandas()
    lifelines_mod = _lazy("lifelines", "lifelines", extra="lifelines")
    CoxTimeVaryingFitter = lifelines_mod.CoxTimeVaryingFitter

    if not isinstance(data, pd.DataFrame):
        raise ValueError("data 必须是 pandas.DataFrame（计数过程长格式）")
    required = [subject_id, start, stop, event]
    missing = [c for c in required if c not in data.columns]
    if missing:
        raise ValueError(f"计数过程数据缺少必需列：{missing}")

    if covariates is None:
        covariates = [c for c in data.columns if c not in required]
    covariates = list(covariates)
    if len(covariates) == 0:
        raise ValueError("未指定时变协变量（covariates 为空）")
    for c in covariates:
        if c not in data.columns:
            raise ValueError(f"缺少协变量列：{c}")

    df = data[[subject_id, start, stop, event] + covariates].copy()
    df[start] = pd.to_numeric(df[start], errors="coerce")
    df[stop] = pd.to_numeric(df[stop], errors="coerce")
    df = df.dropna(subset=[start, stop])

    ctv = CoxTimeVaryingFitter()
    ctv.fit(df, id_col=subject_id, event_col=event, start_col=start, stop_col=stop)

    summary = ctv.summary
    main = covariates[0]
    effect = float(summary.loc[main, "coef"])
    se = float(summary.loc[main, "se(coef)"])
    ci_low = float(summary.loc[main, "coef lower 95%"])
    ci_high = float(summary.loc[main, "coef upper 95%"])
    p_value = _z_to_p(effect / se)
    hazard_ratio = float(summary.loc[main, "exp(coef)"])
    hr_ci_low = float(summary.loc[main, "exp(coef) lower 95%"])
    hr_ci_high = float(summary.loc[main, "exp(coef) upper 95%"])

    return _result(
        effect,
        se,
        ci_low,
        ci_high,
        p_value,
        hazard_ratio=hazard_ratio,
        hr_ci_low=hr_ci_low,
        hr_ci_high=hr_ci_high,
        params=_summary_to_params_df(summary, covariates),
        model=ctv,
    )


def fixed_timepoint_predict(data, timepoint, subject_id: str = "subject_id",
                            feature_columns=None, outcome: str = "event",
                            model_type: str = "logistic", random_state: int = 42) -> dict:
    """固定时点特征预测远期结局（R6）。

    抽取 time==timepoint 的患者特征；缺该时点患者剔除并告警计数。
    model_type="logistic"（statsmodels Logit）→ performance 含 auc/accuracy/sensitivity/specificity；
    model_type="cox"（lifelines CoxPHFitter，需 data 含 duration 列）→ performance 含 c_index，
    且顶层附 hazard_ratio/hr_ci_low/hr_ci_high（effect=log HR 的 exp 变换）。
    用 random_state 固定 70/30 切分（numpy 置换），两次运行一致。

    参数:
        data: 长格式 DataFrame（含 subject_id/time/feature_columns/outcome 列）。
        timepoint: 目标时点。
        subject_id: 患者 ID 列名。
        feature_columns: 特征列名列表；None 时用除 id/time/outcome/duration 外的所有数值列。
        outcome: 二分类结局列名（0/1）。
        model_type: "logistic" 或 "cox"。
        random_state: 切分随机种子。

    返回:
        dict 键：effect/se/ci_low/ci_high/p_value（主特征系数）、coefficients（DataFrame）、
        performance（dict）、model；model_type="cox" 追加 hazard_ratio/hr_ci_low/hr_ci_high。
    """
    pd = _get_pandas()
    if not isinstance(data, pd.DataFrame):
        raise ValueError("data 必须是 pandas.DataFrame")
    if model_type not in ("logistic", "cox"):
        raise ValueError(f"未知 model_type：{model_type}（可选 logistic/cox）")

    time_col = "time"
    if time_col not in data.columns:
        raise ValueError("data 缺少 time 列")
    if subject_id not in data.columns or outcome not in data.columns:
        raise ValueError("data 缺少 subject_id 或 outcome 列")

    if feature_columns is None:
        exclude = {subject_id, time_col, outcome, "duration"}
        feature_columns = [c for c in data.columns if c not in exclude]
    feature_columns = list(feature_columns)
    for c in feature_columns:
        if c not in data.columns:
            raise ValueError(f"缺少特征列：{c}")

    # 抽取固定时点
    df = data.copy()
    df[time_col] = pd.to_numeric(df[time_col], errors="coerce")
    tp_df = df[df[time_col] == timepoint].drop_duplicates(subject_id, keep="first")
    n_missing = int(df[subject_id].nunique() - tp_df[subject_id].nunique())
    if n_missing > 0:
        warnings.warn(
            f"有 {n_missing} 个患者缺失时点 {timepoint}，已剔除",
            stacklevel=2,
        )

    X = tp_df[feature_columns].to_numpy(dtype=float)
    y = _check_binary(tp_df[outcome].to_numpy(), name=outcome)
    n = len(X)
    if n < 10:
        raise ValueError(f"固定时点 {timepoint} 有效样本量不足（{n}）")

    # 固定 70/30 切分（numpy 置换，可复现）
    rng = np.random.default_rng(random_state)
    idx = rng.permutation(n)
    n_train = int(0.7 * n)
    train_idx = idx[:n_train]
    X_train, y_train = X[train_idx], y[train_idx]

    if model_type == "logistic":
        statsmodels_api = _lazy("statsmodels.api", "statsmodels", extra="statsmodels")
        X_tr = statsmodels_api.add_constant(
            pd.DataFrame(X_train, columns=feature_columns), has_constant="add"
        )
        model = statsmodels_api.Logit(y_train, X_tr).fit(disp=0)
        proba = np.asarray(model.predict(X_tr), dtype=float)
        auc = _auc_roc(y_train, proba)
        pred_class = (proba >= 0.5).astype(float)
        conf = _confusion(y_train, pred_class)
        performance = {
            "auc": auc,
            "accuracy": conf["accuracy"],
            "sensitivity": conf["sensitivity"],
            "specificity": conf["specificity"],
        }
        # 主特征系数
        main = feature_columns[0]
        effect = float(model.params[main])
        se = float(model.bse[main])
        ci_low, ci_high = _ci_bounds(effect, se)
        p_value = _z_to_p(effect / se)
        coef_rows = []
        for c in model.params.index:
            coef_rows.append(
                {
                    "term": c,
                    "coefficient": float(model.params[c]),
                    "std_error": float(model.bse[c]),
                    "z": float(model.params[c] / model.bse[c]),
                    "p_value": _z_to_p(float(model.params[c] / model.bse[c])),
                    "ci_low": _ci_bounds(float(model.params[c]), float(model.bse[c]))[0],
                    "ci_high": _ci_bounds(float(model.params[c]), float(model.bse[c]))[1],
                }
            )
        coefficients = pd.DataFrame(coef_rows)
        return _result(
            effect,
            se,
            ci_low,
            ci_high,
            p_value,
            coefficients=coefficients,
            performance=performance,
            model=model,
        )

    # cox
    lifelines_mod = _lazy("lifelines", "lifelines", extra="lifelines")
    CoxPHFitter = lifelines_mod.CoxPHFitter
    if "duration" not in tp_df.columns:
        raise ValueError("model_type='cox' 需要 data 含 duration 列")
    train_df = tp_df.iloc[train_idx].reset_index(drop=True)
    cph = CoxPHFitter()
    cph.fit(
        train_df[["duration", outcome] + feature_columns],
        duration_col="duration",
        event_col=outcome,
    )
    main = feature_columns[0]
    effect = float(cph.summary.loc[main, "coef"])
    se = float(cph.summary.loc[main, "se(coef)"])
    ci_low = float(cph.summary.loc[main, "coef lower 95%"])
    ci_high = float(cph.summary.loc[main, "coef upper 95%"])
    p_value = _z_to_p(effect / se)
    hazard_ratio = float(cph.summary.loc[main, "exp(coef)"])
    hr_ci_low = float(cph.summary.loc[main, "exp(coef) lower 95%"])
    hr_ci_high = float(cph.summary.loc[main, "exp(coef) upper 95%"])
    performance = {"c_index": float(cph.concordance_index_)}
    coefficients = _summary_to_params_df(cph.summary, feature_columns)
    return _result(
        effect,
        se,
        ci_low,
        ci_high,
        p_value,
        hazard_ratio=hazard_ratio,
        hr_ci_low=hr_ci_low,
        hr_ci_high=hr_ci_high,
        coefficients=coefficients,
        performance=performance,
        model=cph,
    )
