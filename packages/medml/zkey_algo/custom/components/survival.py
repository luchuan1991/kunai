# -*- coding: utf-8 -*-
"""
survival —— 生存分析（开源实现，基于 lifelines）。

提供 uni_cox / multi_cox / lasso_cox_cv / get_x_y_survival /
concordance_index / get_time_dependent_auc 等。
"""
import numpy as np
import pandas as pd


def _rename(df, duration_col, event_col):
    return df.rename(columns={duration_col: 'duration', event_col: 'event'})


def _cox(df, cols):
    from lifelines import CoxPHFitter
    cph = CoxPHFitter()
    cph.fit(df, duration_col='duration', event_col='event')
    return cph


def uni_cox(data, duration_col='duration', event_col='event', cols=None,
            verbose=False, pvalue_thres=0.05, topk=None, return_info=False, **kwargs):
    """单因素 Cox 回归。

    返回 p < pvalue_thres 的特征名列表（按 p 升序）；``topk`` 可限制最多取前 k 个。
    当显著特征为空时，退化为取 p 最小的 topk 个特征（避免后续空集崩溃）。
    当 ``return_info=True`` 时返回 ``(sel_features, uni_info)``，uni_info 为
    DataFrame（covariate/p/HR/lower/upper），供单因素+多因素对比表使用。
    """
    from lifelines import CoxPHFitter
    data = pd.DataFrame(data)
    if cols is None:
        cols = [c for c in data.columns
                if c not in (duration_col, event_col, 'ID', 'group')]
    rows = []
    for c in cols:
        if c not in data.columns:
            continue
        df = data[[duration_col, event_col, c]].dropna()
        df = _rename(df, duration_col, event_col)
        df[c] = pd.to_numeric(df[c], errors='coerce')
        df = df.dropna()
        if df.shape[0] < 10 or df['event'].nunique() < 1:
            continue
        try:
            cph = CoxPHFitter()
            cph.fit(df, duration_col='duration', event_col='event')
            s = cph.summary.loc[c]
            p = float(s['p'])
            rows.append((c, p, float(s['exp(coef)']),
                         float(s['exp(coef) lower 95%']),
                         float(s['exp(coef) upper 95%'])))
            if verbose:
                print(f"[uni_cox] {c}: p={p:.4f} HR={rows[-1][2]:.3f}")
        except Exception as e:
            if verbose:
                print(f"[uni_cox] {c}: skipped ({str(e)[:40]})")
    rows.sort(key=lambda r: r[1])
    uni_info = pd.DataFrame(rows, columns=['covariate', 'p', 'HR', 'lower', 'upper']) \
        if rows else pd.DataFrame(columns=['covariate', 'p', 'HR', 'lower', 'upper'])

    sel = [r[0] for r in rows if r[1] < pvalue_thres]
    if topk and len(sel) > int(topk):
        sel = sel[: int(topk)]
    if not sel and rows:
        sel = [r[0] for r in rows[: (int(topk) if topk else len(rows))]]
    if return_info:
        return sel, uni_info
    return sel


def multi_cox(data, duration_col='duration', event_col='event', cols=None, **kwargs):
    """多因素 Cox 回归，返回拟合好的 CoxPHFitter。"""
    from lifelines import CoxPHFitter
    data = pd.DataFrame(data)
    if cols is None:
        cols = [c for c in data.columns
                if c not in (duration_col, event_col, 'ID', 'group')]
    cols = [c for c in cols if c in data.columns]
    df = data[cols + [duration_col, event_col]].dropna()
    df = _rename(df, duration_col, event_col)
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors='coerce')
    df = df.dropna()
    cph = CoxPHFitter()
    cph.fit(df, duration_col='duration', event_col='event')
    return cph


def lasso_cox_cv(data, y=None, duration_col='duration', event_col='event', cols=None,
                 verbose=False, **kwargs):
    """LASSO-Cox 特征筛选。

    兼容两种调用：
    1. ``lasso_cox_cv(X, y, ...)`` —— X 为特征 DataFrame，y 为 (event, duration)
       两列 DataFrame（get_x_y_survival 的返回），返回 Series（index=特征名，
       值=系数），供 ``list(sel.index)`` 取特征名。
    2. ``lasso_cox_cv(data, duration_col=..., event_col=..., cols=...)`` —— 旧式，
       返回特征名 list。

    实现为 sklearn LassoCV 拟合生存时间代理目标（duration），并带全零退化逻辑，
    避免 Lasso 全系数为零时崩溃。
    """
    # 方式 2：旧式 DataFrame 单参调用（第二参 y 为空）
    if y is None:
        sel = uni_cox(data, duration_col=duration_col, event_col=event_col,
                      cols=cols, verbose=verbose, pvalue_thres=0.2)
        return sel

    # 方式 1：(X, y)
    from sklearn.linear_model import LassoCV
    X = pd.DataFrame(data)
    y_df = pd.DataFrame(y)
    target = y_df.iloc[:, 1].astype(float) if y_df.shape[1] >= 2 else y_df.iloc[:, 0].astype(float)
    target = target.values

    Xz = (X - X.mean()) / (X.std() + 1e-8)
    Xz = Xz.fillna(0.0)
    n = X.shape[0]
    try:
        model = LassoCV(cv=min(5, n), n_alphas=50, max_iter=3000, random_state=0)
        model.fit(Xz.values, target)
        coef = model.coef_
    except Exception:
        coef = np.zeros(X.shape[1])

    feat_coef = pd.Series(coef, index=X.columns)
    if (np.abs(coef) < 1e-8).all():
        # 全零退化：用与 target 的相关系数绝对值排序
        corr = {}
        for c in X.columns:
            s = X[c].astype(float)
            if s.std() > 1e-8 and np.std(target) > 1e-8:
                corr[c] = abs(np.corrcoef(s.values, target)[0, 1])
            else:
                corr[c] = 0.0
        feat_coef = pd.Series(corr).sort_values(ascending=False)
        feat_coef = feat_coef[feat_coef > 1e-8]
    else:
        feat_coef = feat_coef[feat_coef.abs() > 1e-8]
    if feat_coef.empty:
        feat_coef = pd.Series(1.0, index=X.columns)
    return feat_coef


def get_x_y_survival(data, duration_col='duration', event_col='event',
                     feature_cols=None, val_outcome=1, **kwargs):
    """提取特征 X 与生存标签 y（(event, time) 两列）。``val_outcome`` 兼容原版签名。"""
    data = pd.DataFrame(data)
    if feature_cols is None:
        feature_cols = [c for c in data.columns
                        if c not in (duration_col, event_col, 'ID', 'group')]
    X = data[feature_cols]
    y = data[[event_col, duration_col]]
    return X, y


def concordance_index(duration, risk_score, event):
    """C-index（lifelines）。risk_score 越大风险越高。"""
    from lifelines.utils import concordance_index as _ci
    return float(_ci(np.asarray(duration).ravel(),
                     np.asarray(risk_score).ravel(),
                     np.asarray(event).ravel()))


def get_time_dependent_auc(duration, event, risk_score, time_point=None, **kwargs):
    """time-dependent ROC AUC（转发 metrics 实现）。"""
    from .metrics import get_time_dependent_auc as _f
    return _f(duration, event, risk_score, time_point=time_point)


def get_time_dependent_gt(duration, event, time_point=None, **kwargs):
    """time-dependent 真实标签（转发 metrics 实现）。"""
    from .metrics import get_time_dependent_gt as _f
    return _f(None, duration, event, time_point=time_point)
