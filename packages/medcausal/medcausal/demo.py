"""medcausal 端到端演示（0.2.0）。

跑通全部 P0/P1 模块：倾向得分 + IPTW、DML、因果中介、E-value、
孟德尔随机化七件套、纵向 MSM+序贯 IPTW、AIPW、交错 DiD、CATE。

用法：
    python -m medcausal.demo

所有随机性均固定 random_state=42，连续运行两次输出逐位一致（可复现）。
"""

from __future__ import annotations

import numpy as np

from medcausal import (
    aipw_estimate,
    cate_estimate,
    callaway_santanna,
    check_overlap,
    did_diagnostics,
    dml_estimate,
    evalue,
    evalue_smd,
    interpret,
    ipw_estimate,
    ipw_weights,
    mediation_analysis,
    mr_cochran_q,
    mr_egger,
    mr_fstat,
    mr_ivw,
    mr_leave_one_out,
    mr_presso,
    mr_steiger,
    mr_weighted_median,
    msm_iptw,
    propensity_score,
    psm_match,
    smd,
    sun_abraham,
    twfe_did,
)


def demo():
    rng = np.random.default_rng(42)
    n = 800

    # 1. 倾向得分 + IPTW + PSM + 重叠诊断
    X = rng.normal(0, 1, (n, 3))
    treatment = (rng.random(n) < 1 / (1 + np.exp(-X[:, 0]))).astype(int)
    y = 2.0 * treatment + 0.5 * X[:, 0] + rng.normal(0, 1, n)

    ps = propensity_score(X, treatment)
    ipw = ipw_estimate(y, treatment, ps)
    s = smd(X, treatment)
    wres = ipw_weights(treatment, ps, stabilized=True)
    match = psm_match(X, treatment, ps=ps)
    overlap = check_overlap(ps, treatment, bins=10, min_count=5)
    print("【倾向得分 + IPTW】")
    print(f"  ATE = {ipw['effect']:.3f}（95%CI: {ipw['ci_low']:.3f} ~ {ipw['ci_high']:.3f}），"
          f"真实值 2.0")
    print(f"  SE = {ipw['se']:.3f}，p = {ipw['p_value']:.4f}，ESS = {wres['ess']:.1f}")
    print(f"  SMD（<0.1 均衡）: {np.round(s, 3)}")
    print(f"  PSM 匹配对数 = {match['n_matched']}，重叠通过 = {overlap['overlap']}")

    # 2. DML 双重机器学习
    X_dml = rng.normal(0, 1, (n, 5))
    D = X_dml[:, 0] + rng.normal(0, 0.5, n)
    theta_true = 1.5
    Y_dml = (theta_true * D + X_dml[:, 0] ** 2
             + 0.5 * X_dml[:, 1] + rng.normal(0, 0.5, n))
    res = dml_estimate(Y_dml, D, X_dml)
    print("\n【DML 双重机器学习】")
    print(f"  ATE = {res['effect']:.3f}（95%CI: {res['ci_low']:.3f} ~ {res['ci_high']:.3f}），"
          f"真实值 {theta_true}")

    # 3. 因果中介
    T = treatment.astype(float)
    M = 1.5 * T + rng.normal(0, 0.5, n)
    Y = 1.0 * T + 0.8 * M + rng.normal(0, 1, n)
    med = mediation_analysis(T, M, Y, n_bootstrap=300, random_state=42)
    print("\n【因果中介 NDE/NIE】")
    print(f"  TE={med['total_effect']:.3f}  NDE={med['NDE']:.3f}（SE {med['se_nde']:.3f}）  "
          f"NIE={med['NIE']:.3f}（SE {med['se_nie']:.3f}）  中介比例={med['prop_mediated']:.1%}")

    # 4. E-value
    ev = evalue(1.5)
    ev_ci = evalue(1.5, ci_lower=1.2)
    ev_smd = evalue_smd(0.4)
    print("\n【E-value 敏感度】")
    print(f"  RR=1.5 → E-value={ev:.2f}（{interpret(ev)}）")
    print(f"  RR=1.5 且 CI 下界 1.2 → E-value(CI)={ev_ci['evalue_ci']:.2f}；SMD=0.4 → {ev_smd:.2f}")

    # 5. 孟德尔随机化七件套
    k = 10
    beta_gx = rng.uniform(0.1, 0.5, k)
    se_gx = rng.uniform(0.03, 0.07, k)
    se_gy = rng.uniform(0.03, 0.07, k)
    true_causal = 0.8
    beta_gy = true_causal * beta_gx
    beta_gy[rng.choice(k, 2, replace=False)] += 0.3  # 注入 2 个多效性离群

    ivw = mr_ivw(beta_gy, se_gy, beta_gx, se_gx)
    egger = mr_egger(beta_gy, se_gy, beta_gx, se_gx)
    wm = mr_weighted_median(beta_gy, se_gy, beta_gx, se_gx, n_bootstrap=300, random_state=42)
    q = mr_cochran_q(beta_gy, se_gy, beta_gx, se_gx)
    presso = mr_presso(beta_gy, se_gy, beta_gx, se_gx, n_dist=300, random_state=42)
    loo = mr_leave_one_out(beta_gy, se_gy, beta_gx, se_gx)
    steiger = mr_steiger(beta_gx, se_gx, beta_gy, se_gy, n=5000)
    fstat = mr_fstat(beta_gx, se_gx, n=5000)
    print("\n【孟德尔随机化】")
    print(f"  IVW = {ivw['beta']:.3f}（SE {ivw['se']:.3f}），真实值 {true_causal}")
    print(f"  Egger 斜率 = {egger['beta']:.3f}，截距 = {egger['intercept']:.3f}"
          f"（p={egger['intercept_p']:.3f}）")
    print(f"  加权中位数 = {wm['beta']:.3f}；Cochran Q = {q['Q']:.2f}（p={q['p_value']:.3f}）")
    print(f"  PRESSO 离群数 = {presso['n_outliers']}，校正后 = {presso['beta_corrected']:.3f}")
    print(f"  留一法范围 = {np.min(loo['beta']):.3f} ~ {np.max(loo['beta']):.3f}")
    print(f"  Steiger 方向正确 = {steiger['direction_correct']}；"
          f"F 均值 = {fstat['mean_f']:.1f}（强工具 = {fstat['strong_instruments']}）")

    # 6. 纵向 MSM + 序贯 IPTW（3 时点）
    n_msm = 1500
    L0 = rng.normal(0, 1, n_msm)
    A0 = (rng.random(n_msm) < 1 / (1 + np.exp(-(0.6 * L0 - 0.2)))).astype(float)
    L1 = 0.5 * L0 + rng.normal(0, 0.5, n_msm)
    A1 = (rng.random(n_msm) < 1 / (1 + np.exp(-(0.6 * L1 - 0.2 + 0.5 * A0)))).astype(float)
    L2 = 0.5 * L1 + rng.normal(0, 0.5, n_msm)
    A2 = (rng.random(n_msm) < 1 / (1 + np.exp(-(0.6 * L2 - 0.2 + 0.5 * A1)))).astype(float)
    A = np.column_stack([A0, A1, A2])
    L = np.stack([L0, L1, L2], axis=1).reshape(n_msm, 3, 1)
    y_msm = (1.0 * (A0 + A1 + A2) + 0.5 * L0 + 0.3 * L1 + 0.2 * L2
             + rng.normal(0, 0.5, n_msm))
    msm = msm_iptw(y_msm, A, L, exposure_coding="cumulative")
    print("\n【纵向 MSM + 序贯 IPTW】")
    print(f"  全程暴露 vs 全程不暴露 = {msm['effect']:.3f}"
          f"（95%CI: {msm['ci_low']:.3f} ~ {msm['ci_high']:.3f}），真实值 3.0")
    print(f"  ESS = {msm['ess']:.1f}，缩尾数 = {msm['n_trimmed']}，"
          f"正性通过 = {msm['positivity']['positivity_ok']}")

    # 7. AIPW
    X_aipw = rng.normal(0, 1, (n, 3))
    t_aipw = (rng.random(n) < 1 / (1 + np.exp(-0.8 * X_aipw[:, 0]))).astype(float)
    y_aipw = 1.5 * t_aipw + X_aipw[:, 0] + 0.3 * X_aipw[:, 1] + rng.normal(0, 1, n)
    aipw = aipw_estimate(y_aipw, t_aipw, X_aipw, random_state=42)
    print("\n【AIPW 双重稳健】")
    print(f"  ATE = {aipw['effect']:.3f}（95%CI: {aipw['ci_low']:.3f} ~ {aipw['ci_high']:.3f}），"
          f"真实值 1.5")

    # 8. 交错 DiD
    import pandas as pd

    T_periods = 5
    rows = []
    uid = 0
    for g in ["never", 2, 3]:
        for _ in range(200):
            alpha = rng.normal(0, 0.5)
            for t in range(T_periods):
                lam = 0.5 * t
                tau = 1.0 * (t - g + 1) if (g != "never" and t >= g) else 0.0
                yv = alpha + lam + tau + rng.normal(0, 0.5)
                rows.append({
                    "unit": uid, "time": t, "y": yv,
                    "treat": 0 if g == "never" else int(t >= g),
                    "treat_time": np.nan if g == "never" else float(g),
                })
            uid += 1
    did_df = pd.DataFrame(rows)
    twfe = twfe_did(did_df, "y", "unit", "time", "treat_time")
    cs = callaway_santanna(did_df, "y", "unit", "time", "treat_time", control_type="notyet")
    sa = sun_abraham(did_df, "y", "unit", "time", "treat_time")
    diag = did_diagnostics(did_df, "y", "unit", "time", "treat_time")
    print("\n【交错 DiD】")
    print(f"  TWFE ATT = {twfe['att']:.3f}；CS overall ATT = {cs['overall_att']['att']:.3f}；"
          f"Sun-Abraham ATT = {sa['att']:.3f}（真实 overall ≈ 1.75）")
    print(f"  平行趋势 p = {diag['parallel_trend_p']:.3f}，安慰剂 p = {diag['placebo_p']:.3f}")

    # 9. CATE
    X_cate = rng.normal(0, 1, (n, 3))
    subgroup = (X_cate[:, 0] > 0).astype(float)
    t_cate = (rng.random(n) < 0.5).astype(float)
    tau_cate = np.where(subgroup == 1, 3.0, 1.0)
    y_cate = tau_cate * t_cate + 0.5 * X_cate[:, 0] + 0.3 * X_cate[:, 1] + rng.normal(0, 1, n)
    cate = cate_estimate(y_cate, t_cate, X_cate, method="x_learner", random_state=42)
    corr = np.corrcoef(cate["cate"], tau_cate)[0, 1]
    print("\n【CATE 处理效应异质性】")
    print(f"  ATE = {cate['ate']:.3f}（真实值 2.0），CATE 与真值相关 = {corr:.3f}")


if __name__ == "__main__":
    demo()
