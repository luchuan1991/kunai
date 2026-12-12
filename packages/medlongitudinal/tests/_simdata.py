"""已知真值仿真 DGP 生成器（测试共用）。

每个 DGP 都带明确真值，供各任务单测断言数值正确性；统一 ``np.random.default_rng(seed)``
保证可复现（默认 seed=42）。
"""

from __future__ import annotations

import numpy as np


def _get_pd():
    """局部 import pandas（测试环境已安装）。"""
    import pandas as pd

    return pd


def make_delta_data():
    """R1 的 2 患者 × 3 时点案例。

    真值：P1 = [10, 12, 16] → 绝对变化 +6、相对 +0.6；
          P2 = [10, 8, 6]  → 绝对变化 -4、相对 -0.4。
    """
    pd = _get_pd()
    rows = [
        {"subject_id": "P1", "time": 0.0, "value": 10.0},
        {"subject_id": "P1", "time": 6.0, "value": 12.0},
        {"subject_id": "P1", "time": 12.0, "value": 16.0},
        {"subject_id": "P2", "time": 0.0, "value": 10.0},
        {"subject_id": "P2", "time": 6.0, "value": 8.0},
        {"subject_id": "P2", "time": 12.0, "value": 6.0},
    ]
    return pd.DataFrame(rows)


def make_trajectory_linear():
    """R2 线性轨迹：X=[1,2,3], t=[0,1,2]。

    真值：slope=1、velocity=1、acceleration≈0、fluctuation≈0、auc=3。
    """
    pd = _get_pd()
    return pd.DataFrame(
        {"subject_id": ["S0"] * 3, "time": [0.0, 1.0, 2.0], "value": [1.0, 2.0, 3.0]}
    )


def make_trajectory_quad():
    """R2 二次轨迹：X=[0,1,4], t=[0,1,2]（y=t²）。

    真值：acceleration=b2=1>0、auc=0.5·1·(0+1)+0.5·1·(1+4)=3.0。
    """
    pd = _get_pd()
    return pd.DataFrame(
        {"subject_id": ["S0"] * 3, "time": [0.0, 1.0, 2.0], "value": [0.0, 1.0, 4.0]}
    )


def make_trajectory_noisy(n_patients: int = 5, n_times: int = 5, seed: int = 42):
    """含噪轨迹（用于 cv/fluctuation 数值正确性断言）。

    每人 b0~N(5,1)、b1~N(0.5,0.1)，残差 σ=0.3，时点 0..n_times-1。
    """
    pd = _get_pd()
    rng = np.random.default_rng(seed)
    rows = []
    times = np.arange(n_times, dtype=float)
    for i in range(n_patients):
        b0 = rng.normal(5.0, 1.0)
        b1 = rng.normal(0.5, 0.1)
        for t in times:
            y = b0 + b1 * t + rng.normal(0.0, 0.3)
            rows.append({"subject_id": f"S{i:03d}", "time": t, "value": y})
    return pd.DataFrame(rows)


def make_longitudinal_cohort(n_patients: int = 100, n_times: int = 5, seed: int = 42):
    """LMM/GEE 共用参考案例。

    真值：case 斜率 1.13、control 斜率 0.09（斜率差 ≈1.04，p<0.001）；
    随机截距 σ0=0.5、随机斜率 σ1=0.2、残差 σ=0.3；100 患者 × 5 时点。
    """
    pd = _get_pd()
    rng = np.random.default_rng(seed)
    half = n_patients // 2
    group = np.array([0] * half + [1] * (n_patients - half), dtype=float)
    times = np.arange(n_times, dtype=float)
    rows = []
    for i in range(n_patients):
        g = group[i]
        b0 = rng.normal(0.0, 0.5)
        b1 = rng.normal(0.0, 0.2)
        base_slope = 1.13 if g == 1 else 0.09
        for t in times:
            y = 5.0 + b0 + (base_slope + b1) * t + rng.normal(0.0, 0.3)
            rows.append({"subject_id": f"S{i:03d}", "time": t, "value": y, "group": g})
    return pd.DataFrame(rows)


def make_tvc_data(n_patients: int = 800, seed: int = 42):
    """时变 Cox 计数过程数据（log HR = ln2）。

    分区间逐段指数风险生成；时变协变量 z 每区间独立 U(0,1)；
    风险 λ(t)=λ0·exp(β·z)，β=ln2。返回 start/stop/event/z。
    """
    pd = _get_pd()
    rng = np.random.default_rng(seed)
    beta = np.log(2.0)
    lambda0 = 0.2
    rows = []
    for i in range(n_patients):
        event = 0
        t = 0.0
        while t < 5.0 and event == 0:
            stop = min(t + 1.0, 5.0)
            z = rng.uniform(0.0, 1.0)
            haz = lambda0 * np.exp(beta * z)
            surv = np.exp(-haz * (stop - t))
            if rng.random() > surv:
                u = rng.random()
                event_time = t - np.log(1.0 - u * (1.0 - surv)) / haz
                rows.append(
                    {"subject_id": i, "start": t, "stop": event_time, "z": z, "event": 1}
                )
                event = 1
            else:
                rows.append(
                    {"subject_id": i, "start": t, "stop": stop, "z": z, "event": 0}
                )
                t = stop
    return pd.DataFrame(rows)


def make_fixed_tp_data(n_patients: int = 400, seed: int = 42):
    """固定时点二分类预测数据（特征与结局强关联，训练集 auc≥0.8）。

    三特征 x1/x2/x3，logit = -0.5 + 2·x1 + 1.5·x2 + 0.3·x3。
    """
    pd = _get_pd()
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_patients):
        x1 = rng.normal(0.0, 1.0)
        x2 = rng.normal(0.0, 1.0)
        x3 = rng.normal(0.0, 1.0)
        logit = -0.5 + 2.0 * x1 + 1.5 * x2 + 0.3 * x3
        p = 1.0 / (1.0 + np.exp(-logit))
        y = int(rng.binomial(1, p))
        rows.append(
            {"subject_id": f"S{i:03d}", "time": 6.0, "x1": x1, "x2": x2, "x3": x3,
             "event": y}
        )
    return pd.DataFrame(rows)


def make_joint_data(n_patients: int = 200, n_times: int = 5, seed: int = 42):
    """两阶段联合模型 DGP（斜率越大 → 生存越差 → effect(log HR)>0、HR>1）。

    纵向：y_ij = b0_i + b1_i·t + ε；b0~N(0,0.5)、b1~N(0,0.4)、ε~N(0,0.3)。
    生存：hazard = λ0·exp(γ·b1_i)，γ=0.8>0（斜率越大风险越高）。
    """
    pd = _get_pd()
    rng = np.random.default_rng(seed)
    gamma = 0.8
    lambda0 = 0.1
    times = np.arange(n_times, dtype=float)
    rows = []
    surv_rows = []
    for i in range(n_patients):
        b0 = rng.normal(0.0, 0.5)
        b1 = rng.normal(0.0, 0.4)
        for t in times:
            y = b0 + b1 * t + rng.normal(0.0, 0.3)
            rows.append({"subject_id": i, "time": t, "value": y})
        haz = lambda0 * np.exp(gamma * b1)
        duration = rng.exponential(1.0 / haz)
        censor = rng.exponential(20.0)
        event = 1 if duration <= censor else 0
        surv_rows.append(
            {"subject_id": i, "duration": float(min(duration, censor)), "event": event}
        )
    long_df = pd.DataFrame(rows)
    surv_df = pd.DataFrame(surv_rows)
    return long_df.merge(surv_df, on="subject_id")


def make_seq_data(batch: int = 4, seq_len: int = 8, dim: int = 10, seed: int = 42):
    """多期时序 DL 冒烟用随机序列 (B, T, D)。"""
    rng = np.random.default_rng(seed)
    return rng.normal(0.0, 1.0, size=(batch, seq_len, dim)).astype(np.float32)


__all__ = [
    "make_delta_data",
    "make_trajectory_linear",
    "make_trajectory_quad",
    "make_trajectory_noisy",
    "make_longitudinal_cohort",
    "make_tvc_data",
    "make_fixed_tp_data",
    "make_joint_data",
    "make_seq_data",
]
