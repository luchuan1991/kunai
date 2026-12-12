"""meduncertainty 端到端演示 + 医学"不确定→转人工"决策场景。

运行：python -m meduncertainty.demo
"""

import os

import numpy as np

from meduncertainty.edl import (
    edl_predict,
    edl_uncertainty_decompose,
    edl_loss,
)
from meduncertainty.conformal import (
    conformal_prediction,
    conformal_prediction_class_conditional,
    conformal_regression,
)
from meduncertainty.metrics import (
    evaluate_classification_cp,
    evaluate_regression_cp,
)
from meduncertainty.calibration import (
    temperature_scaling,
    apply_temperature,
    expected_calibration_error,
    brier_score,
    reliability_diagram,
)
from meduncertainty.bayesian import mc_dropout_uncertainty
from meduncertainty.ood import (
    ood_score_edl,
    suggest_ood_threshold,
    ood_evaluate,
    ood_roc,
)
from meduncertainty.clinical import (
    recommend_referral,
    evaluate_referral,
    apply_referral,
    recommend_referral_regression,
    evaluate_referral_regression,
    apply_referral_regression,
)
from meduncertainty import plot


def _section(title: str) -> None:
    print("\n" + "=" * 64)
    print(title)
    print("=" * 64)


def demo() -> None:
    rng = np.random.default_rng(0)
    K = 3

    # ---- 1. EDL 证据深度学习 ----
    _section("1. EDL 证据深度学习（单次前向得概率 + 不确定性）")
    logits_high = np.array([5.0, 1.0, 1.0])  # 证据充分
    logits_low = np.array([1.0, 0.9, 0.8])   # 证据不足
    for name, lg in [("高置信样本", logits_high), ("低置信样本", logits_low)]:
        p, u = edl_predict(lg)
        tot, alea, epi = edl_uncertainty_decompose(lg)
        print(
            f"  {name}: 概率={np.round(p, 2)}  u={u:.3f}  "
            f"(aleatoric={alea:.3f}, epistemic={epi:.3f})"
        )
    logits = rng.normal(0, 2, (64, K))
    y = logits.argmax(1)
    print(
        f"  训练损失 正确标签={edl_loss(logits, y):.3f}  "
        f"错误标签={edl_loss(logits, (y + 1) % K):.3f}  → 错误更高"
    )

    # ---- 2. 分类保形预测（含类别不平衡）----
    _section("2. 分类保形预测（90% 覆盖率，统计保证）")
    n_cal, n_test = 5000, 2000
    cal_probs = rng.dirichlet([3, 2, 1], n_cal)
    cal_labels = cal_probs.argmax(1)
    test_probs = rng.dirichlet([3, 2, 1], n_test)
    test_labels = test_probs.argmax(1)
    pred_sets = conformal_prediction(
        cal_probs, cal_labels, test_probs, alpha=0.1, as_matrix=True
    )
    rep = evaluate_classification_cp(pred_sets, test_labels, alpha=0.1)
    print(
        f"  标准 split CP: 覆盖率={rep['coverage']:.3f} (目标≥{rep['target_coverage']}, "
        f"边际保证)  平均集大小={rep['average_set_size']:.2f}"
    )
    cc_sets = conformal_prediction_class_conditional(
        cal_probs, cal_labels, test_probs, alpha=0.1
    )
    rep_cc = evaluate_classification_cp(cc_sets, test_labels, alpha=0.1)
    print(
        f"  类别条件 CP:   覆盖率={rep_cc['coverage']:.3f}  "
        f"平均集大小={rep_cc['average_set_size']:.2f}"
    )

    # ---- 3. 回归保形预测 ----
    _section("3. 回归保形预测（预测区间，90% 覆盖）")
    cal_pred = rng.normal(0, 1, n_cal)
    cal_y = cal_pred + rng.normal(0, 0.5, n_cal)
    test_pred = rng.normal(0, 1, n_test)
    test_y = test_pred + rng.normal(0, 0.5, n_test)
    intervals = conformal_regression(cal_pred, cal_y, test_pred, alpha=0.1)
    rep_reg = evaluate_regression_cp(intervals, test_y, alpha=0.1)
    print(
        f"  区间覆盖率={rep_reg['coverage']:.3f} (目标 {rep_reg['target_coverage']})  "
        f"平均宽度={rep_reg['average_width']:.3f}"
    )

    # ---- 4. 概率校准（Temperature Scaling，二分类过度自信案例）----
    _section("4. 概率校准（Temperature Scaling）")
    n = 3000
    x = rng.normal(0, 1, n)
    logit = 1.2 * x
    y = (logit + rng.normal(0, 0.7, n) > 0).astype(int)   # 含噪声真值（≈85% 准确）
    over = logit * 3.0                                    # 人为过度自信（confidence 过高）
    logits2 = np.stack([-over, over], axis=1)             # (n, 2) 二分类 logits
    T = temperature_scaling(logits2, y)
    raw = apply_temperature(logits2, 1.0)
    cal = apply_temperature(logits2, T)
    print(f"  最优温度 T={T:.3f} (>1 表示原模型过度自信，需降温)")
    print(
        f"  ECE 校准前={expected_calibration_error(raw, y):.3f}  "
        f"校准后={expected_calibration_error(cal, y):.3f}"
    )
    print(
        f"  Brier 校准前={brier_score(raw, y):.3f}  "
        f"校准后={brier_score(cal, y):.3f}"
    )
    centers, accs, counts = reliability_diagram(cal, y, n_bins=5)
    print(
        "  可靠性图(置信/准确率/样本数): "
        + "; ".join(f"{c:.2f}/{a:.2f}/{int(n_)}" for c, a, n_ in zip(centers, accs, counts))
    )

    # ---- 5. 贝叶斯不确定性（MC Dropout）----
    _section("5. MC Dropout 不确定性分解（认知 vs 随机）")
    T_mc = 30
    samples = rng.dirichlet([4, 3, 2], (T_mc, n_test))
    out = mc_dropout_uncertainty(samples)
    print(f"  总不确定性(平均 predictive entropy)={out['predictive_entropy'].mean():.3f}")
    print(f"  认知不确定性(平均 mutual information)={out['mutual_information'].mean():.3f}")

    # ---- 6. 医学决策：不确定→转人工 ----
    _section("6. 医学决策：'不确定就转人工'（基于 EDL 总不确定性 u）")
    logits_test = rng.normal(0, 2, (n_test, K))
    u_total, _, _ = edl_uncertainty_decompose(logits_test)
    threshold = 0.6
    refer = u_total > threshold
    print(f"  测试集样本数={n_test}, 转人工阈值 u>{threshold}")
    print(
        f"  自动判读={int((~refer).sum())} 例, 转人工复核={int(refer.sum())} 例"
    )
    print("  → 模型仅在证据充分时自动决策，证据不足即转专家复核，规避漏诊。")

    # ---- 7. 分布外 (OOD) 检测：EDL 总不确定性作拒绝判据 ----
    _section("7. 分布外(OOD)检测：EDL 总不确定性 u 作拒绝判据")
    n_id, n_ood = 2000, 2000
    # ID：训练分布内——每样本有一类明显主导（证据充分，u 低）
    id_logits = rng.normal(0, 0.5, (n_id, K))
    id_idx = rng.integers(K, size=n_id)
    id_logits[np.arange(n_id), id_idx] += 4.0
    # OOD：与训练分布不同——证据稀薄（接近零 logits），u 接近上限
    ood_logits = rng.normal(0, 0.3, (n_ood, K))
    id_u = ood_score_edl(id_logits)
    ood_u = ood_score_edl(ood_logits)
    print(
        f"  ID  EDL 不确定性均值={id_u.mean():.3f}  "
        f"OOD 不确定性均值={ood_u.mean():.3f}  → OOD 显著更高"
    )
    # 用 ID 验证集建议阈值（目标 FPR=5%）
    thr_ood = suggest_ood_threshold(id_u, target_fpr=0.05)
    ood_labels = np.concatenate([np.zeros(n_id), np.ones(n_ood)])
    all_scores = np.concatenate([id_u, ood_u])
    rep_ood = ood_evaluate(all_scores, ood_labels, id_scores=id_u, target_fpr=0.05)
    print(
        f"  建议阈值={thr_ood:.3f}  AUROC={rep_ood['auroc']:.3f}  "
        f"AUPRC={rep_ood['auprc']:.3f}"
    )
    print(f"  在 5% 误警率下 OOD 召回率(tpr@fpr)={rep_ood['tpr_at_fpr']:.3f}")
    print("  → 部署时分数超阈值即拒绝自动判读/转人工，规避未知分布误诊。")

    # ---- 8. 可选可视化（需 matplotlib）----
    _section("8. 可选可视化（可靠性图 + OOD 分布/ROC，保存 PNG）")
    try:
        import matplotlib

        matplotlib.use("Agg")  # 无头环境保存图片
        here = os.path.dirname(os.path.abspath(__file__))
        fig_r = plot.plot_reliability_diagram(
            raw, y, probs_cal=cal, n_bins=10, title="Reliability (raw vs calibrated)"
        )
        fig_r.savefig(os.path.join(here, "demo_reliability.png"), dpi=150)
        fig_d = plot.plot_uncertainty_distribution(
            id_u, ood_u, "EDL total uncertainty u", threshold=thr_ood,
            title="OOD detection (EDL u)",
        )
        fig_d.savefig(os.path.join(here, "demo_ood.png"), dpi=150)
        roc = ood_roc(all_scores, ood_labels)
        fig_roc = plot.plot_ood_roc(roc["fpr"], roc["tpr"], roc["auroc"])
        fig_roc.savefig(os.path.join(here, "demo_ood_roc.png"), dpi=150)
        print("  已保存: demo_reliability.png / demo_ood.png / demo_ood_roc.png")
        from meduncertainty import acceptance_report, save_report_pdf

        rep = save_report_pdf(
            os.path.join(here, "acceptance_report.pdf"),
            probs=raw,
            labels=y,
            probs_cal=cal,
            pred_sets=pred_sets,
            test_labels=test_labels,
            alpha_cp=0.1,
            id_scores=id_u,
            ood_scores=all_scores,
            ood_labels=ood_labels,
            target_fpr=0.05,
        )
        print("  已保存: acceptance_report.pdf (指标表 + 图)")
        print(
            "  验收指标: "
            + ", ".join(
                f"{k}={float(v):.3f}"
                for k, v in rep.items()
                if isinstance(v, (int, float, np.floating))
            )
        )
    except ImportError:
        print("  (matplotlib 未安装，跳过绘图；pip install meduncertainty[plot] 可生成)")

    # ---- 9. 临床转诊闭环：风险-覆盖（selective prediction）----
    _section("9. 临床转诊闭环：风险-覆盖决策（不确定→转人工）")
    n_ref, K = 2000, 3
    y_ref = rng.integers(K, size=n_ref)
    base_conf = rng.beta(9, 3, n_ref)            # 高置信度居多
    is_correct = rng.random(n_ref) < base_conf
    pred_ref = np.where(
        is_correct, y_ref, (y_ref + rng.integers(1, K)) % K
    )
    probs_ref = np.full((n_ref, K), 0.05)
    for i in range(n_ref):
        if is_correct[i]:
            probs_ref[i, pred_ref[i]] = 0.6 + 0.35 * rng.random()
        else:
            probs_ref[i] = rng.dirichlet(np.ones(K))
    probs_ref = probs_ref / probs_ref.sum(1, keepdims=True)
    # 不确定性：错误样本与低置信样本显著更高（与"自信错"正相关）
    unc_ref = (1.0 - base_conf) + (~is_correct) * 1.5 + 0.2 * rng.random(n_ref)

    rec = recommend_referral(probs_ref, y_ref, unc_ref, max_risk=0.02)
    ev = evaluate_referral(probs_ref, y_ref, unc_ref, rec["threshold"])
    print(f"  模型整体准确率(上限参考)={ev['full_accuracy']:.3f}")
    print(
        f"  推荐自动判读比例(coverage)={rec['coverage']:.3f}  "
        f"转人工比例={rec['refer_rate']:.3f}"
    )
    print(
        f"  自动判读子集准确率={ev['selective_accuracy']:.3f}  "
        f"(≤{rec['max_risk']:.0%} 风险容忍)"
    )
    print(f"  自信但错误(漏诊)占全体比例={ev['unsafe_auto_rate']:.3f}")
    actions, preds = apply_referral(probs_ref, unc_ref, rec["threshold"])
    print(
        f"  逐样本动作: 自动判读={int((actions=='auto').sum())} 例, "
        f"转人工={int((actions=='refer').sum())} 例"
    )
    print("  → 风险-覆盖曲线把「不确定性」翻译成可审计的转诊比例与漏诊率，")
    print("    直接支撑监管评审与临床部署阈值选择。")

    # 可选：把转诊指标并入验收报告 PDF（第 5 页风险-覆盖曲线）
    try:
        import matplotlib

        matplotlib.use("Agg")
        here = os.path.dirname(os.path.abspath(__file__))
        # 用"最大概率负值"作为转诊不确定性信号，与报告数据长度对齐
        from meduncertainty.ood import ood_score_maxprob

        unc_raw = ood_score_maxprob(raw)
        rep_full = save_report_pdf(
            os.path.join(here, "acceptance_report.pdf"),
            probs=raw,
            labels=y,
            probs_cal=cal,
            pred_sets=pred_sets,
            test_labels=test_labels,
            alpha_cp=0.1,
            id_scores=id_u,
            ood_scores=all_scores,
            ood_labels=ood_labels,
            target_fpr=0.05,
            uncertainty=unc_raw,
            referral_max_risk=0.05,
        )
        print("  已更新: acceptance_report.pdf（含第 5 页风险-覆盖曲线）")
        for k in (
            "referral_coverage",
            "referral_refer_rate",
            "referral_selective_accuracy",
            "referral_unsafe_auto_rate",
        ):
            print(f"    {k}={float(rep_full[k]):.3f}")
    except ImportError:
        print("  (matplotlib 未安装，跳过转诊报告页)")

    # ---- 10. 回归转诊闭环：预测误差过大/区间过宽 → 转人工 ----
    _section("10. 回归转诊闭环：误差过大即转人工（异方差连续结局）")
    n_reg = 2000
    x_reg = rng.uniform(-3, 3, n_reg)
    true_reg = np.sin(x_reg) + 0.3 * x_reg
    noise_scale = 0.1 + 0.8 * ((x_reg + 3) / 6)   # 异方差：x 越大噪声越大
    y_reg = true_reg + noise_scale * rng.standard_normal(n_reg)
    pred_reg = true_reg + rng.normal(0, 0.15, n_reg)  # 预测略偏
    u_reg = noise_scale + 0.05 * rng.random(n_reg)    # 预测标准差（正比于真实噪声）
    rec_reg = recommend_referral_regression(
        pred_reg, y_reg, u_reg, max_error=0.20, metric="mae"
    )
    ev_reg = evaluate_referral_regression(pred_reg, y_reg, u_reg, rec_reg["threshold"], metric="mae")
    print(f"  全体预测 MAE(上限参考)={ev_reg['full_error']:.3f}")
    print(
        f"  推荐自动判读比例(coverage)={rec_reg['coverage']:.3f}  "
        f"转人工比例={rec_reg['refer_rate']:.3f}"
    )
    print(
        f"  自动判读子集 MAE={ev_reg['selective_error']:.3f}  "
        f"(≤{rec_reg['max_error']:.2f} 的 MAE 容忍)"
    )
    print(f"  自动判读且误差超阈占全体比例={ev_reg['unsafe_auto_rate']:.3f}")
    _, preds_reg = apply_referral_regression(pred_reg, u_reg, rec_reg["threshold"])
    print(f"  自动判读子集平均预测={preds_reg[u_reg <= rec_reg['threshold']].mean():.3f}")
    print("  → 保形区间宽度/集成方差均可作为回归不确定性信号，驱动「误差过大即转人工」。")

    # 自适应（局部）保形：区间宽度随异方差变化，再驱动回归转诊
    try:
        from meduncertainty import (
            conformal_regression_adaptive,
            residual_scale_knn,
            uncertainty_from_interval_width,
        )

        n_cal_reg = 1500
        x_cal, x_tst = x_reg[:n_cal_reg], x_reg[n_cal_reg:]
        pred_cal = pred_reg[:n_cal_reg]
        pred_tst = pred_reg[n_cal_reg:]
        y_cal_reg = y_reg[:n_cal_reg]
        y_tst = y_reg[n_cal_reg:]
        cal_resid = y_cal_reg - pred_cal
        cal_scale, test_scale = residual_scale_knn(x_cal, cal_resid, x_tst, n_neighbors=30)
        adapt = conformal_regression_adaptive(
            pred_cal, y_cal_reg, pred_tst, cal_scale, test_scale, alpha=0.1
        )
        w = uncertainty_from_interval_width(adapt)
        print(
            f"  自适应保形区间宽度 → 不确定性（均值={w.mean():.3f}，"
            f"std={w.std():.3f}，真正有区分度）"
        )
        rec_w = recommend_referral_regression(pred_tst, y_tst, w, max_error=0.20, metric="mae")
        ev_w = evaluate_referral_regression(pred_tst, y_tst, w, rec_w["threshold"], metric="mae")
        print(
            f"    区间宽度驱动转诊: 自动判读 {rec_w['coverage']:.2%}，"
            f"子集 MAE={ev_w['selective_error']:.3f}"
        )
    except Exception as exc:  # noqa: BLE001
        print(f"  (自适应保形演示跳过: {exc})")


if __name__ == "__main__":
    demo()
