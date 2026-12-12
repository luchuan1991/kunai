# -*- coding: utf-8 -*-
"""shap_clf —— SHAP 可解释性（开源重实现，去 onekey 化）。"""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd


def get_explainer(model_path, feature_path):
    """加载模型与特征，返回 (explainer, model, features, shap_values)。"""
    model = joblib.load(model_path)
    features = pd.read_csv(feature_path)
    id_col = "ID" if "ID" in features.columns else None
    label_col = "label" if "label" in features.columns else None
    X = features.drop(columns=[c for c in (id_col, label_col) if c],
                      errors="ignore")
    try:
        import shap
        if hasattr(model, "predict_proba"):
            explainer = shap.Explainer(model.predict_proba, X)
        else:
            explainer = shap.Explainer(model, X)
        shap_values = explainer(X)
    except Exception:
        explainer, shap_values = None, None
    return explainer, model, features, shap_values


def get_shap_value(shap_values, analysis_label=1, samples=None):
    """提取某个类别的 SHAP 值矩阵（二维或三维时取 ``analysis_label`` 维度）。"""
    if shap_values is None:
        return None
    try:
        import shap
        if hasattr(shap_values, "values"):
            vals = shap_values.values
        else:
            vals = np.asarray(shap_values)
    except Exception:
        vals = np.asarray(shap_values)
    vals = np.asarray(vals)
    if vals.ndim == 3:
        idx = analysis_label if analysis_label < vals.shape[-1] else -1
        vals = vals[:, :, idx]
    if samples is not None:
        vals = vals[:samples]
    return vals
