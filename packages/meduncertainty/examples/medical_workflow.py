"""医学不确定性验收链路端到端示例（合成但结构化的真实临床场景）。

场景：血液透析（HD）患者 1 年内心血管事件（CVD）风险预测。

链路（Part A，分类）：EDL 证据不确定性 → 温度校准 → 保形预测 →
OOD 检测 + 多方法融合 → 融合信号驱动转诊 → 多页 PDF 验收报告。
链路（Part B，回归）：自适应（局部）保形 → 区间宽度作不确定性 →
回归转诊（误差过大即转人工）。

运行（在 packages/meduncertainty 下）：
    python examples/medical_workflow.py
输出：examples/output/medical_acceptance_report.pdf + 若干 PNG 附图，
    可直接插入标书 / 论文。

依赖：仅 numpy/scipy/sklearn/matplotlib（无 torch）。
注意：所有数据均为合成数据，不含任何真实患者身份信息（PHI）。
"""

import os
import sys

# 使 `import meduncertainty` 在任意 cwd 下可用
_PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PKG_DIR not in sys.path:
    sys.path.insert(0, _PKG_DIR)

import numpy as np

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from meduncertainty import (
    # EDL
    edl_uncertainty_decompose,
    # 校准
    temperature_scaling,
    apply_temperature,
    expected_calibration_error,
    brier_score,
    # 保形
    conformal_prediction,
    conformal_regression,
    conformal_regression_adaptive,
    residual_scale_knn,
    regression_coverage,
    average_interval_width,
    evaluate_classification_cp,
    # OOD
    ood_score_edl,
    ood_score_entropy,
    ood_score_maxprob,
    ood_evaluate,
    combine_ood_scores,
    # 转诊
    recommend_referral_from_scores,
    evaluate_referral,
    recommend_referral_regression,
    evaluate_referral_regression,
    uncertainty_from_interval_width,
    # 报告
    save_report_pdf,
    plot,
)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUT, exist_ok=True)


def _setup_cjk_font():
    """尝试启用中文字体（仅影响含中文的文本，缺失时静默回退）。"""
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC"):
        try:
            plt.rcParams["font.sans-serif"] = [name]
            return name
        except Exception:
            continue
    return None


def _section(title):
    print("\n" + "=" * 68)
    print(title)
    print("=" * 68)


# ---------------------------------------------------------------------------
# 数据：合成 HD 患者
# ---------------------------------------------------------------------------
def make_hd_data(n=4000, seed=0):
    """合成 HD 队列特征 + 真实对数几率 + 标签。"""
    rng = np.random.default_rng(seed)
    age = rng.normal(58, 12, n)
    hb = rng.normal(10.8, 1.5, n)
    alb = rng.normal(3.7, 0.5, n)
    phos = rng.normal(5.2, 1.4, n)
    ktv = rng.normal(1.4, 0.25, n)
    vintage = rng.uniform(6, 120, n)
    X = np.stack([age, hb, alb, phos, ktv, vintage], axis=1)
    # 临床先验：高龄、低白蛋白、高血磷、低 Kt/V、长透析龄 → 高风险
    logit = -6.0 + 0.05 * age - 0.6 * alb + 0.25 * phos - 1.0 * ktv + 0.02 * vintage
    p = 1.0 / (1.0 + np.exp(-logit))
    y = (rng.random(n) < p).astype(int)
    return X, logit, y


def make_ood_logits(n_ood=500, seed=1):
    """罕见/极端患者：证据整体偏低（与 ID 难样本部分重叠），EDL 不确定性偏高。"""
    rng = np.random.default_rng(seed)
    return rng.normal(1.2, 0.9, (n_ood, 2))


def main():
    _setup_cjk_font()
    rng = np.random.default_rng(42)
    K = 2
    n_cal, n_test, n_ood = 3000, 1500, 500
    n = n_cal + n_test

    # 合成 HD 队列 + 一个"自信但非全对"的模型（证据量随难度变化）
    X, true_logit, y_all = make_hd_data(n=n, seed=0)
    margin = np.abs(true_logit)
    # 易样本（高 margin）更可能判对；难样本更易错
    p_correct = 1.0 / (1.0 + np.exp(-(margin - 1.5)))
    pred_class = np.where(rng.random(n) < p_correct, y_all, 1 - y_all).astype(int)
    # 证据量：易样本高证据（→ 低 u、高置信），难样本低证据
    ev = 0.5 + 3.0 / (1.0 + np.exp(-(margin - 2.0)))
    z = np.zeros((n, 2))
    z[np.arange(n), pred_class] = ev + 0.3 * rng.normal(size=n)
    z[np.arange(n), 1 - pred_class] = 0.4 + 0.2 * rng.normal(size=n)

    X_cal, X_test = X[:n_cal], X[n_cal:]
    z_cal, z_test = z[:n_cal], z[n_cal:]
    y_cal, y_test = y_all[:n_cal], y_all[n_cal:]

    # -----------------------------------------------------------------------
    # Part A1：EDL 证据不确定性
    # -----------------------------------------------------------------------
    _section("A1. EDL 证据深度学习：单次前向得概率 + 不确定性")
    tot, alea, epi = edl_uncertainty_decompose(z_test)
    acc_model = float((pred_class[n_cal:] == y_test).mean())
    print(f"  模型预测准确率={acc_model:.3f}（自信但非全对 → 需校准与转诊）")
    print(f"  测试集 EDL 总不确定性 u 均值={tot.mean():.3f}，std={tot.std():.3f}")
    print(f"  aleatoric={alea.mean():.3f}；epistemic={epi.mean():.3f}（单次前向，无集成时≈0）")

    # -----------------------------------------------------------------------
    # Part A2：概率校准（Temperature Scaling）
    # -----------------------------------------------------------------------
    _section("A2. 概率校准（Temperature Scaling 修正过度自信）")
    T = temperature_scaling(z_cal, y_cal)
    probs_raw = apply_temperature(z_test, 1.0)
    probs_cal = apply_temperature(z_test, T)
    print(f"  最优温度 T={T:.3f}（>1 表明模型过度自信）")
    print(f"  ECE 校准前={expected_calibration_error(probs_raw, y_test):.4f}  "
          f"校准后={expected_calibration_error(probs_cal, y_test):.4f}")
    print(f"  Brier 校准前={brier_score(probs_raw, y_test):.4f}  "
          f"校准后={brier_score(probs_cal, y_test):.4f}")

    # -----------------------------------------------------------------------
    # Part A3：分类保形预测（90% 覆盖）
    # -----------------------------------------------------------------------
    _section("A3. 分类保形预测（90% 覆盖，有限样本保证）")
    cal_probs = apply_temperature(z_cal, T)
    pred_sets = conformal_prediction(cal_probs, y_cal, probs_cal, alpha=0.1, as_matrix=True)
    cp = evaluate_classification_cp(pred_sets, y_test, alpha=0.1)
    print(f"  覆盖率={cp['coverage']:.3f}（目标≥{cp['target_coverage']}）  "
          f"平均集大小={cp['average_set_size']:.2f}  边际保证={cp['marginal_guarantee']}")

    # -----------------------------------------------------------------------
    # Part A4：OOD 检测 + 多方法融合
    # -----------------------------------------------------------------------
    _section("A4. OOD 检测 + 多方法融合（EDL u / 熵 / 最大概率负值）")
    z_ood = make_ood_logits(n_ood)
    probs_ood = apply_temperature(z_ood, T)

    id_u = ood_score_edl(z_test)
    ood_u = ood_score_edl(z_ood)
    ent_id = ood_score_entropy(probs_cal)
    ent_ood = ood_score_entropy(probs_ood)
    mp_id = ood_score_maxprob(probs_cal)
    mp_ood = ood_score_maxprob(probs_ood)

    ood_labels = np.concatenate([np.zeros(n_test), np.ones(n_ood)])
    single = np.concatenate([id_u, ood_u])
    fused = combine_ood_scores(
        [np.concatenate([id_u, ood_u]),
         np.concatenate([ent_id, ent_ood]),
         np.concatenate([mp_id, mp_ood])],
        method="zscore",
    )
    rep_single = ood_evaluate(single, ood_labels, id_scores=id_u, target_fpr=0.05)
    rep_fused = ood_evaluate(fused, ood_labels, id_scores=fused[:n_test], target_fpr=0.05)
    print(f"  单信号(EDL u)  AUROC={rep_single['auroc']:.3f}")
    print(f"  融合信号       AUROC={rep_fused['auroc']:.3f}  AUPRC={rep_fused['auprc']:.3f}")
    print(f"  在 5% 误警率下 OOD 召回率 tpr@fpr={rep_fused['tpr_at_fpr']:.3f}")

    # -----------------------------------------------------------------------
    # Part A5：融合信号 → 转诊一体化
    # -----------------------------------------------------------------------
    _section("A5. 融合信号 → 转诊（多路不确定性直接驱动 recommend_referral）")
    rec = recommend_referral_from_scores(
        probs_cal, y_test, [id_u, ent_id, mp_id], method="zscore", max_risk=0.05
    )
    ev = evaluate_referral(probs_cal, y_test, rec["fused_scores"], rec["threshold"])
    print(f"  整体准确率(上限参考)={ev['full_accuracy']:.3f}")
    print(f"  推荐自动判读比例={rec['coverage']:.3f}  转人工比例={rec['refer_rate']:.3f}")
    print(f"  自动判读子集准确率={ev['selective_accuracy']:.3f}（≤{rec['max_risk']:.0%} 风险容忍）")
    print(f"  自信但错误(漏诊)占全体比例={ev['unsafe_auto_rate']:.3f}")

    # -----------------------------------------------------------------------
    # Part A6：多页 PDF 验收报告
    # -----------------------------------------------------------------------
    _section("A6. 多页 PDF 验收报告（指标表 + 可靠性 + OOD + 风险-覆盖）")
    pdf_path = os.path.join(OUT, "medical_acceptance_report.pdf")
    rep = save_report_pdf(
        pdf_path,
        probs=probs_raw,
        labels=y_test,
        probs_cal=probs_cal,
        pred_sets=pred_sets,
        test_labels=y_test,
        alpha_cp=0.1,
        id_scores=id_u,
        ood_scores=fused,
        ood_labels=ood_labels,
        target_fpr=0.05,
        uncertainty=rec["fused_scores"],
        referral_max_risk=0.05,
    )
    print(f"  已生成: {pdf_path}")
    for k in ("ece", "ece_calibrated", "cp_coverage", "ood_auroc",
              "referral_coverage", "referral_selective_accuracy"):
        if k in rep:
            print(f"    {k} = {float(rep[k]):.4f}")

    fig = plot.plot_reliability_diagram(probs_raw, y_test, probs_cal=probs_cal)
    fig.savefig(os.path.join(OUT, "medical_reliability.png"), dpi=150)
    plt.close(fig)

    # -----------------------------------------------------------------------
    # Part B：自适应（局部）保形回归 + 回归转诊
    # -----------------------------------------------------------------------
    _section("B. 自适应保形回归 + 回归转诊（血红蛋白 12 个月预测）")
    X_all = np.asarray(X, dtype=float)
    # 连续结局：12 个月血红蛋白（低白蛋白患者噪声更大 = 异方差）
    hb_12 = (X_all[:, 1] + 0.4 * (3.7 - X_all[:, 2])
             + 0.5 * (3.7 - X_all[:, 2]) * rng.standard_normal(n))
    mu, sd = X_all.mean(0), X_all.std(0)
    Xs = (X_all - mu) / (sd + 1e-8)
    A = np.column_stack([np.ones(n_cal), Xs[:n_cal]])
    w = np.linalg.lstsq(A, hb_12[:n_cal], rcond=None)[0]
    pred_cal = A @ w
    pred_test = np.column_stack([np.ones(n_test), Xs[n_cal:]]) @ w
    cal_resid = hb_12[:n_cal] - pred_cal

    cal_scale, test_scale = residual_scale_knn(Xs[:n_cal], cal_resid, Xs[n_cal:], n_neighbors=30)
    adapt = conformal_regression_adaptive(pred_cal, hb_12[:n_cal], pred_test,
                                          cal_scale, test_scale, alpha=0.1)
    fixed = conformal_regression(pred_cal, hb_12[:n_cal], pred_test, alpha=0.1)
    print(f"  自适应区间: 覆盖={regression_coverage(adapt, hb_12[n_cal:]):.3f}  "
          f"平均宽度={average_interval_width(adapt):.3f}")
    print(f"  固定区间:   覆盖={regression_coverage(fixed, hb_12[n_cal:]):.3f}  "
          f"平均宽度={average_interval_width(fixed):.3f}")

    u_width = uncertainty_from_interval_width(adapt)
    rec_reg = recommend_referral_regression(pred_test, hb_12[n_cal:], u_width,
                                            max_error=0.12, metric="mae")
    ev_reg = evaluate_referral_regression(pred_test, hb_12[n_cal:], u_width,
                                          rec_reg["threshold"], metric="mae")
    print(f"  回归转诊: 整体 MAE={ev_reg['full_error']:.3f} → 自动判读 {rec_reg['coverage']:.2%} "
          f"时子集 MAE={ev_reg['selective_error']:.3f}，漏诊(unsafe)={ev_reg['unsafe_auto_rate']:.3f}")

    order = np.argsort(Xs[n_cal:, 2])  # 按白蛋白排序展示异方差
    fig, ax = plt.subplots(figsize=(8, 5))
    xr = np.arange(n_test)
    lo = (pred_test - (adapt[:, 1] - adapt[:, 0]) / 2)[order]
    hi = (pred_test + (adapt[:, 1] - adapt[:, 0]) / 2)[order]
    ax.fill_between(xr, lo, hi, alpha=0.25, color="#1f77b4", label="adaptive interval")
    ax.plot(xr, hb_12[n_cal:][order], ".", ms=2, color="#d62728", label="true Hb")
    ax.set_xlabel("patient (sorted by albumin)")
    ax.set_ylabel("hemoglobin @12mo (g/dL)")
    ax.set_title("Adaptive conformal intervals widen with lower albumin")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "medical_adaptive_conformal.png"), dpi=150)
    plt.close(fig)
    print(f"  已生成: {os.path.join(OUT, 'medical_adaptive_conformal.png')}")

    print("\n" + "=" * 68)
    print(f"全部产物位于: {OUT}")
    print("说明：本示例数据为合成数据，无真实 PHI；部署真实模型须先做去标识化并取得 IRB 审批。")


if __name__ == "__main__":
    main()
