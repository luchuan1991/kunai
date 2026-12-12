"""medlongitudinal 端到端演示（确定性，seed=42，两次运行逐位一致）。

运行：``python -m medlongitudinal.demo``（需安装 extras：pandas/statsmodels/lifelines/
torch/matplotlib，见 README）。

串联全部公开方法：delta、轨迹特征、LMM、GEE、时变 Cox、固定时点预测、
两阶段联合模型、非线性混合效应、深度学习冒烟、可视化。
"""

from __future__ import annotations

import numpy as np

import medlongitudinal as ml


def _make_cohort(n_patients: int = 100, n_times: int = 5, seed: int = 42):
    """合成纵向队列：case 斜率 1.13、control 斜率 0.09，含随机截距/斜率 + 生存结局。"""
    import pandas as pd

    rng = np.random.default_rng(seed)
    half = n_patients // 2
    group = np.array([0] * half + [1] * (n_patients - half), dtype=float)
    times = np.arange(n_times, dtype=float)
    rows = []
    surv = []
    for i in range(n_patients):
        g = group[i]
        b0 = rng.normal(0.0, 0.5)
        b1 = rng.normal(0.0, 0.2)
        base_slope = 1.13 if g == 1 else 0.09
        for t in times:
            y = 5.0 + b0 + (base_slope + b1) * t + rng.normal(0.0, 0.3)
            rows.append({"subject_id": f"S{i:03d}", "time": t, "value": y, "group": g})
        # 生存结局：斜率越大生存越差
        haz = 0.1 * np.exp(0.8 * b1)
        duration = rng.exponential(1.0 / haz)
        censor = rng.exponential(20.0)
        surv.append(
            {
                "subject_id": f"S{i:03d}",
                "duration": float(min(duration, censor)),
                "event": 1 if duration <= censor else 0,
            }
        )
    df = pd.DataFrame(rows)
    return df.merge(pd.DataFrame(surv), on="subject_id")


def _fmt(title: str, res: dict, extra_keys=()):
    lines = [f"== {title} =="]
    for k in ("effect", "se", "ci_low", "ci_high", "p_value"):
        if k in res:
            lines.append(f"  {k:<10}= {res[k]:.6f}")
    for k in extra_keys:
        if k in res:
            lines.append(f"  {k:<10}= {res[k]:.6f}")
    return "\n".join(lines)


def main() -> None:
    """端到端演示入口。"""
    print("medlongitudinal 端到端演示（seed=42，确定性）")
    print("=" * 60)

    cohort = _make_cohort()

    # R1 delta
    d = ml.delta(cohort, kind="both")
    print(_fmt("R1 delta（前 3 名）", {"effect": np.nan}))
    print(d.head(3).to_string(index=False))
    print()

    # R2 trajectory
    traj = ml.extract_trajectory_features(cohort)
    print("== R2 轨迹特征（前 3 名）==")
    print(traj.head(3).to_string(index=False))
    print()

    # R3 LMM
    lmm = ml.linear_mixed_model(cohort, group="group")
    print(_fmt("R3 线性混合效应模型（time×group 交互）", lmm))

    # R4 GEE
    g = ml.gee(cohort, group="group", corr_struct="exchangeable")
    print(_fmt("R4 GEE（time×group 交互）", g))

    # R5 时变 Cox
    tvc = _make_tvc()
    tvc_res = ml.time_varying_cox(tvc, covariates=["z"])
    print(_fmt("R5 时变 Cox（log HR）", tvc_res, extra_keys=("hazard_ratio",)))

    # R6 固定时点预测
    ftp = ml.fixed_timepoint_predict(
        _make_fixed_tp(), timepoint=6.0, feature_columns=["x1", "x2", "x3"]
    )
    print("== R6 固定时点预测（logistic）==")
    print(f"  auc        = {ftp['performance']['auc']:.6f}")
    print(f"  accuracy   = {ftp['performance']['accuracy']:.6f}")
    print()

    # R7 两阶段联合模型
    joint_data = _make_joint()
    joint = ml.two_stage_joint_model(joint_data)
    print(_fmt("R7 两阶段联合模型（随机斜率 log HR）", joint, extra_keys=("hazard_ratio",)))

    # R8 非线性混合效应
    quad = _make_quad()
    nl = ml.nonlinear_mixed_model(quad, poly_degree=2)
    print(_fmt("R8 非线性混合效应（time² 项系数）", nl))

    # R9 深度学习冒烟（CPU）
    model = ml.build_temporal_model(arch="lstm", input_dim=10, task="regression")
    x = np.random.default_rng(42).normal(0, 1, size=(4, 8, 10)).astype(np.float32)
    pred = ml.predict_temporal(model, x)
    print("== R9 深度学习冒烟（LSTM 前向）==")
    print(f"  输出 shape = {pred.shape}")
    print()

    # R11 共享参数联合（P2）
    shared = ml.joint_model_shared(joint_data)
    print(_fmt("R11 共享参数联合（alpha 关联参数）", shared, extra_keys=("hazard_ratio",)))

    # R12 多任务头
    mt = ml.build_multitask_model(arch="lstm", input_dim=10, num_classes=2)
    print("== R12 多任务头模型 ==")
    print(f"  模块类型 = {type(mt).__name__}")
    print()

    # R10 可视化（返回 Axes，不 show）
    ax1 = ml.plot_trajectories(cohort.head(100), group="group")
    ax2 = ml.plot_mean_trend(cohort, group="group", ci=True)
    ax3 = ml.plot_delta_distribution(cohort)
    print("== R10 可视化 ==")
    print(f"  plot_trajectories -> {type(ax1).__name__}")
    print(f"  plot_mean_trend    -> {type(ax2).__name__}")
    print(f"  plot_delta_dist    -> {type(ax3).__name__}")
    print()
    print("演示完成。")


def _make_tvc(n_patients: int = 400, seed: int = 42):
    """时变 Cox 合成数据（log HR=ln2）。"""
    import pandas as pd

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
                et = t - np.log(1.0 - u * (1.0 - surv)) / haz
                rows.append({"subject_id": i, "start": t, "stop": et, "z": z, "event": 1})
                event = 1
            else:
                rows.append({"subject_id": i, "start": t, "stop": stop, "z": z, "event": 0})
                t = stop
    return pd.DataFrame(rows)


def _make_fixed_tp(n_patients: int = 400, seed: int = 42):
    """固定时点二分类合成数据（强关联）。"""
    import pandas as pd

    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_patients):
        x1 = rng.normal(0.0, 1.0)
        x2 = rng.normal(0.0, 1.0)
        x3 = rng.normal(0.0, 1.0)
        logit = -0.5 + 2.0 * x1 + 1.5 * x2 + 0.3 * x3
        p = 1.0 / (1.0 + np.exp(-logit))
        rows.append(
            {"subject_id": f"S{i:03d}", "time": 6.0, "x1": x1, "x2": x2, "x3": x3,
             "event": int(rng.binomial(1, p))}
        )
    return pd.DataFrame(rows)


def _make_quad(n_patients: int = 60, seed: int = 42):
    """二次轨迹合成数据 y = t² + 随机截距/斜率 + 噪声。"""
    import pandas as pd

    rng = np.random.default_rng(seed)
    times = np.arange(5, dtype=float)
    rows = []
    for i in range(n_patients):
        b0 = rng.normal(0.0, 0.1)
        b1 = rng.normal(0.0, 0.1)
        for t in times:
            rows.append(
                {"subject_id": f"S{i:03d}", "time": t, "value": t ** 2 + b0 + b1 * t
                 + rng.normal(0.0, 0.05)}
            )
    return pd.DataFrame(rows)


def _make_joint(n_patients: int = 200, n_times: int = 5, seed: int = 42):
    """两阶段联合模型合成数据（无分组）：纵向 y=b0+b1·t+ε，生存 h=λ0·exp(γ·b1)，γ=0.8>0。"""
    import pandas as pd

    rng = np.random.default_rng(seed)
    gamma = 0.8
    lambda0 = 0.1
    times = np.arange(n_times, dtype=float)
    rows = []
    surv = []
    for i in range(n_patients):
        b0 = rng.normal(0.0, 0.5)
        b1 = rng.normal(0.0, 0.4)
        for t in times:
            rows.append({"subject_id": i, "time": t, "value": b0 + b1 * t + rng.normal(0.0, 0.3)})
        haz = lambda0 * np.exp(gamma * b1)
        duration = rng.exponential(1.0 / haz)
        censor = rng.exponential(20.0)
        surv.append(
            {"subject_id": i, "duration": float(min(duration, censor)),
             "event": 1 if duration <= censor else 0}
        )
    return pd.DataFrame(rows).merge(pd.DataFrame(surv), on="subject_id")


if __name__ == "__main__":
    main()
