"""预测模型完整流程：Logit 拟合 -> 预测概率 -> AUC / 校准 / DCA。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .calibration import calibration_table
from .dca import dca
from .roc import auc, roc_curve


def fit_logit(df, outcome, features):
    """
    拟合 logistic 回归模型。

    Returns
    -------
    result : statsmodels 拟合结果对象
    X : 含截距的设计矩阵
    """
    X = df[features].astype(float)
    X = sm.add_constant(X)
    y = df[outcome].astype(float)
    result = sm.Logit(y, X).fit(disp=0)
    return result, X


def run_pipeline(df, outcome, features, n_bins=10, dca_thresholds=None):
    """
    临床预测模型完整流程。

    Parameters
    ----------
    df : pandas.DataFrame
        原始数据。
    outcome : str
        结局变量列名（0/1）。
    features : list of str
        预测特征列名。
    n_bins : int
        校准曲线分箱数。
    dca_thresholds : array-like, optional
        DCA 阈值序列。

    Returns
    -------
    dict
        含 model、coef_table、auc、roc（fpr/tpr/thresholds）、
        calibration（DataFrame）、dca（DataFrame）等。
    """
    result, X = fit_logit(df, outcome, features)
    y = df[outcome].astype(float)
    y_score = result.predict(X)

    # ROC / AUC
    fpr, tpr, thresholds = roc_curve(y.values, y_score.values)
    auc_val = auc(fpr, tpr)

    # 校准表
    calib = calibration_table(y.values, y_score.values, n_bins=n_bins)

    # DCA 表
    dca_df = dca(y.values, y_score.values, thresholds=dca_thresholds)

    # 系数表（OR + 95%CI + p）
    coef = pd.DataFrame({
        "term": X.columns,
        "coef": result.params.values,
        "se": result.bse.values,
        "z": result.tvalues.values,
        "p_value": result.pvalues.values,
        "or": np.exp(result.params.values),
        "ci_low": np.exp(result.conf_int().values[:, 0]),
        "ci_high": np.exp(result.conf_int().values[:, 1]),
    })

    return {
        "model": result,
        "coef_table": coef,
        "auc": auc_val,
        "roc": {"fpr": fpr, "tpr": tpr, "thresholds": thresholds},
        "calibration": calib,
        "dca": dca_df,
        "y_score": y_score,
    }
