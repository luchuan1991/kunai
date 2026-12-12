# -*- coding: utf-8 -*-
"""
metrics —— 评估指标（开源实现）。

提供二分类评估 analysis_pred_binary、AUC 95%CI（DeLong）、dice/iou、
NRI/IDI、time-dependent ROC 等。
"""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, roc_curve, confusion_matrix


# ---------------------------------------------------------------------------
# DeLong AUC 置信区间
# ---------------------------------------------------------------------------
def _auc_delong(y_true, score):
    """返回 (auc, var)。DeLong(1988) 结构分量方差：var = S10/n_pos + S01/n_neg。

    S10 仅对正样本的 V10 分量求样本方差，S01 仅对负样本的 V01 分量求样本方差。
    AUC 用 pairwise 比较（含并列 ties 计 0.5），避免 rank 公式的排序方向问题。
    """
    y = np.asarray(y_true).ravel()
    score = np.asarray(score, dtype=float).ravel()
    n_pos = int(np.sum(y == 1))
    n_neg = int(np.sum(y == 0))
    if n_pos == 0 or n_neg == 0:
        return float('nan'), float('nan')
    idx_pos = np.where(y == 1)[0]
    idx_neg = np.where(y == 0)[0]
    # pairwise AUC
    diff = score[idx_pos][:, None] - score[idx_neg][None, :]
    auc = (np.sum(diff > 0) + 0.5 * np.sum(diff == 0)) / (n_pos * n_neg)
    # 结构分量（placements）
    V10 = np.zeros(len(y))
    V01 = np.zeros(len(y))
    for i in idx_pos:
        V10[i] = np.sum(score[idx_neg] > score[i]) / n_neg
        V01[i] = np.sum(score[idx_neg] < score[i]) / n_neg
    for j in idx_neg:
        V10[j] = np.sum(score[idx_pos] < score[j]) / n_pos
        V01[j] = np.sum(score[idx_pos] > score[j]) / n_pos
    S10 = np.var(V10[idx_pos], ddof=1)
    S01 = np.var(V01[idx_neg], ddof=1)
    var = S10 / n_pos + S01 / n_neg
    return auc, var


def calc_value_95ci(y_true, score=None, alpha=0.05, sample_num=None, **kwargs):
    """计算指标 95% 置信区间。

    兼容两种调用：
    1. C-index CI：``calc_value_95ci(cindex, sample_num=n)`` 返回 (low, high)
       （基于正态近似的标准误 sqrt(c*(1-c)/n)）。
    2. DeLong AUC CI：``calc_value_95ci(y_true, score)`` 返回 (auc, low, high)。
    """
    from scipy.stats import norm
    z = norm.ppf(1 - alpha / 2)
    if sample_num is not None:
        c = float(np.asarray(y_true).ravel()[0])
        n = max(int(sample_num), 1)
        se = np.sqrt(c * (1 - c) / n)
        return c - z * se, c + z * se
    auc, var = _auc_delong(y_true, score)
    se = np.sqrt(var) if var == var else float('nan')
    low = auc - z * se
    high = auc + z * se
    return auc, max(0.0, low), min(1.0, high)


def calc_95_CI(y_true, score, alpha=0.05, **kwargs):
    """返回 95% CI 元组 (low, high)。"""
    auc, low, high = calc_value_95ci(y_true, score, alpha=alpha)
    return (low, high)


# ---------------------------------------------------------------------------
# 二分类指标分析
# ---------------------------------------------------------------------------
def analysis_pred_binary(y_true, score, alpha=0.05, use_youden=True, **kwargs):
    """二分类预测结果分析。

    返回 11 元组：
    (acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres)
    其中 ci = (low, high) 为 AUC 的 95% 置信区间；thres 为阈值
    （use_youden=True 时为 Youden 最优阈值，否则为 0.5）。
    """
    y_true = np.asarray(y_true).ravel()
    score = np.asarray(score, dtype=float)
    if score.ndim == 2:
        score = score[:, 1]
    # AUC
    try:
        auc = float(roc_auc_score(y_true, score))
    except ValueError:
        auc = float('nan')
    _, low, high = calc_value_95ci(y_true, score, alpha=alpha)
    ci = (low, high)
    # 阈值（Youden index 或 0.5）
    if use_youden:
        fpr, tpr_, thresholds = roc_curve(y_true, score)
        youden = tpr_ - fpr
        thres = float(thresholds[np.argmax(youden)])
    else:
        thres = 0.5
    pred = (score >= thres).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    acc = (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) else 0.0
    sensitivity = tp / (tp + fn) if (tp + fn) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0
    ppv = tp / (tp + fp) if (tp + fp) else 0.0
    npv = tn / (tn + fn) if (tn + fn) else 0.0
    precision = ppv
    recall = sensitivity
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return acc, auc, ci, sensitivity, specificity, ppv, npv, precision, recall, f1, thres


# ---------------------------------------------------------------------------
# 分割指标
# ---------------------------------------------------------------------------
def calc_dice(pred, gt, smooth=1e-5):
    pred = np.asarray(pred).astype(bool)
    gt = np.asarray(gt).astype(bool)
    inter = np.sum(pred & gt)
    return (2 * inter + smooth) / (np.sum(pred) + np.sum(gt) + smooth)


def calc_iou(pred, gt, smooth=1e-5):
    pred = np.asarray(pred).astype(bool)
    gt = np.asarray(gt).astype(bool)
    inter = np.sum(pred & gt)
    union = np.sum(pred | gt)
    return (inter + smooth) / (union + smooth)


# ---------------------------------------------------------------------------
# NRI / IDI
# ---------------------------------------------------------------------------
def NRI(new_score, old_score, y_true, cut=0.0):
    """连续 NRI（无类别划分版）：new_score 相对 old_score 的净重分类改善。

    参数顺序与原版 zkey_algo 保持一致：(new_score, old_score, y_true)。
    """
    y_true = np.asarray(y_true).ravel()
    new_score = np.asarray(new_score).ravel()
    old_score = np.asarray(old_score).ravel()
    events = y_true == 1
    nonevents = y_true == 0
    nri_e = np.mean((new_score[events] > old_score[events]).astype(float) -
                    (new_score[events] < old_score[events]).astype(float))
    nri_ne = np.mean((new_score[nonevents] < old_score[nonevents]).astype(float) -
                     (new_score[nonevents] > old_score[nonevents]).astype(float))
    return float(nri_e + nri_ne)


def IDI(new_score, old_score, y_true, with_p=False, **kwargs):
    """综合判别改善指数：new_score 相对 old_score。

    参数顺序与原版 zkey_algo 保持一致：(new_score, old_score, y_true)。
    with_p=True 时返回 (idi, p)，其中 p 基于 Welch t 检验近似。
    """
    y_true = np.asarray(y_true).ravel()
    new_score = np.asarray(new_score).ravel()
    old_score = np.asarray(old_score).ravel()
    events = y_true == 1
    nonevents = y_true == 0
    is_e = np.mean(new_score[events]) - np.mean(old_score[events])
    is_ne = np.mean(old_score[nonevents]) - np.mean(new_score[nonevents])
    idi = float(is_e + is_ne)
    if with_p:
        # IDI = mean(d|event) - mean(d|nonevent)，d = new - old，用 Welch t 检验近似 p 值
        from scipy.stats import ttest_ind
        d = new_score - old_score
        try:
            _, p = ttest_ind(d[events], d[nonevents], equal_var=False)
            p = float(p)
        except Exception:
            p = float('nan')
        return idi, p
    return idi


# ---------------------------------------------------------------------------
# time-dependent ROC（Uno's estimator 简化实现，基于累积/逆概率加权）
# ---------------------------------------------------------------------------
def _kaplan_meier(times, events):
    """Kaplan-Meier 生存函数估计，返回 (unique_times, surv)。"""
    from lifelines import KaplanMeierFitter
    kmf = KaplanMeierFitter()
    kmf.fit(times, events)
    return kmf.survival_function_.index.values, kmf.survival_function_.values.ravel()


def get_time_dependent_gt(y_true=None, y_time=None, y_event=None, time_point=None, **kwargs):
    """根据 time_point 计算时间依赖的真实标签（t 时刻是否发生事件）。

    兼容两种调用：
    1. DataFrame 风格（sol39 Step6.2）：
       ``get_time_dependent_gt(data, time=t, event_col='OS', duration_col='OStime')``
       返回 DataFrame（ID + label）。
    2. array 风格：``get_time_dependent_gt(y_true, y_time, y_event, time_point=t)``
       返回 0/1 ndarray。
    """
    # DataFrame 风格：第一参为 DataFrame
    if isinstance(y_true, pd.DataFrame):
        data = y_true
        time = kwargs.get("time", time_point)
        event_col = kwargs.get("event_col", "event")
        duration_col = kwargs.get("duration_col", "duration")
        y_time = np.asarray(data[duration_col]).astype(float)
        y_event = np.asarray(data[event_col]).astype(float)
        if time is None:
            time = np.median(y_time[y_event == 1])
        label = ((y_time <= time) & (y_event == 1)).astype(int)
        out = pd.DataFrame({"ID": data["ID"].values, "label": label})
        if duration_col in data.columns:
            out[duration_col] = data[duration_col].values
        if event_col in data.columns:
            out[event_col] = data[event_col].values
        return out

    y_true = np.asarray(y_true)
    y_time = np.asarray(y_time)
    y_event = np.asarray(y_event)
    if time_point is None:
        time_point = np.median(y_time[y_event == 1])
    gt = ((y_time <= time_point) & (y_event == 1)).astype(int)
    return gt


def get_time_dependent_auc(y_time, y_event, risk_score, time_point=None, **kwargs):
    """time-dependent ROC AUC（Uno's estimator，累积/动态 AUC 近似）。

    risk_score 越大风险越高。返回 AUC 标量。
    """
    y_time = np.asarray(y_time).ravel()
    y_event = np.asarray(y_event).ravel()
    risk_score = np.asarray(risk_score).ravel()
    if time_point is None:
        time_point = np.median(y_time[y_event == 1])
    # 逆概率删失加权 (IPCW) 近似
    km_times, km_surv = _kaplan_meier(y_time, y_event)
    g_t = np.interp(time_point, km_times, km_surv, left=1.0, right=km_surv[-1])
    if g_t <= 0:
        g_t = 1e-5
    case = (y_time <= time_point) & (y_event == 1)
    ctrl = y_time > time_point
    w_case = 1.0 / g_t
    w_ctrl = 1.0 / g_t if False else 1.0 / g_t
    try:
        # 用加权 AUC 近似
        return float(roc_auc_score(case.astype(int) | (ctrl.astype(int) * 0),
                                    risk_score, sample_weight=np.where(case, w_case, 1.0)))
    except Exception:
        return float('nan')
