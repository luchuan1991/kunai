"""医学模型不确定性验收报告（高层汇总 + 可选 PDF）。

将保形覆盖、概率校准、OOD 检测三类指标汇总成一份可解释报告，并可用
matplotlib 生成多页 PDF（指标表 + 可靠性图 + OOD 分布/ROC），直接交付
临床或监管评审。纯 matplotlib，无需额外依赖。

用法：
    from meduncertainty import acceptance_report, save_report_pdf
    rep = acceptance_report(probs, labels, probs_cal=cal, pred_sets=sets,
                             test_labels=test_y, alpha_cp=0.1,
                             id_scores=id_u, ood_scores=test_u, ood_labels=ood_y)
    save_report_pdf("acceptance.pdf", probs, labels, probs_cal=cal, ...)
"""

from typing import Dict, Optional

import numpy as np

try:
    import matplotlib

    _HAS_MPL = True
except Exception:  # pragma: no cover
    _HAS_MPL = False


def _require_mpl():
    if not _HAS_MPL:
        raise ImportError("生成 PDF 报告需要 matplotlib。请安装：pip install meduncertainty[plot]")


def _cjk_font() -> Optional[str]:
    """返回系统首个可用中文字体名，无则 None（用于含中文的标题渲染）。

    matplotlib 对显式 ``family="monospace"`` 不做逐字形 fallback，含中文的
    文本需显式指定一个 CJK 字体，否则缺失字形会渲染为豆腐块并告警。
    """
    if not _HAS_MPL:
        return None
    try:
        from matplotlib import font_manager

        available = {f.name for f in font_manager.fontManager.ttflist}
        for candidate in (
            "Microsoft YaHei",
            "SimHei",
            "Noto Sans CJK SC",
            "PingFang SC",
            "SimSun",
            "KaiTi",
        ):
            if candidate in available:
                return candidate
    except Exception:  # pragma: no cover
        pass
    return None


def acceptance_report(
    probs,
    labels,
    probs_cal=None,
    pred_sets=None,
    test_labels=None,
    alpha_cp: float = 0.1,
    id_scores=None,
    ood_scores=None,
    ood_labels=None,
    target_fpr: float = 0.05,
    uncertainty=None,
    referral_max_risk: float = 0.05,
) -> Dict:
    """汇总不确定性验收核心指标（dict）。

    覆盖：校准（ECE / MCE / Brier，原 vs 校准后）、保形（覆盖率 / 集大小，
    若有）、OOD（AUROC / AUPRC / 建议阈值 / TPR@FPR，若有）、转诊决策
    （自动判读比例 / 转人工率 / 自判读准确率 / 自信但错误率，若有
    uncertainty）。
    """
    from meduncertainty.calibration import (
        brier_score,
        expected_calibration_error,
        maximum_calibration_error,
    )
    from meduncertainty.clinical import evaluate_referral, recommend_referral
    from meduncertainty.metrics import evaluate_classification_cp, evaluate_ood

    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int)
    rep: Dict = {}

    # 校准
    rep["ece"] = expected_calibration_error(probs, labels)
    rep["mce"] = maximum_calibration_error(probs, labels)
    rep["brier"] = brier_score(probs, labels)
    if probs_cal is not None:
        probs_cal = np.asarray(probs_cal, dtype=float)
        rep["ece_calibrated"] = expected_calibration_error(probs_cal, labels)
        rep["mce_calibrated"] = maximum_calibration_error(probs_cal, labels)
        rep["brier_calibrated"] = brier_score(probs_cal, labels)

    # 保形预测
    if pred_sets is not None and test_labels is not None:
        cp = evaluate_classification_cp(pred_sets, test_labels, alpha=alpha_cp)
        rep["cp_coverage"] = cp["coverage"]
        rep["cp_target"] = cp["target_coverage"]
        rep["cp_avg_set_size"] = cp["average_set_size"]
        rep["cp_marginal_guarantee"] = cp["marginal_guarantee"]

    # OOD 检测
    if ood_scores is not None and ood_labels is not None:
        ood = evaluate_ood(
            ood_scores, ood_labels, id_scores=id_scores, target_fpr=target_fpr
        )
        rep["ood_auroc"] = ood["auroc"]
        rep["ood_auprc"] = ood["auprc"]
        rep["ood_threshold"] = ood["threshold"]
        rep["ood_tpr_at_fpr"] = ood["tpr_at_fpr"]

    # 转诊决策（不确定性驱动的"转人工"闭环）
    if uncertainty is not None:
        rec = recommend_referral(probs, labels, uncertainty, max_risk=referral_max_risk)
        ev = evaluate_referral(probs, labels, uncertainty, rec["threshold"])
        rep["referral_coverage"] = ev["coverage"]
        rep["referral_refer_rate"] = ev["refer_rate"]
        rep["referral_full_accuracy"] = ev["full_accuracy"]
        rep["referral_selective_accuracy"] = ev["selective_accuracy"]
        rep["referral_unsafe_auto_rate"] = ev["unsafe_auto_rate"]
        rep["referral_threshold"] = rec["threshold"]
        rep["referral_max_risk"] = referral_max_risk
        rep["_referral_recommend"] = rec  # 供 PDF 绘图使用（不入表）

    return rep


def save_report_pdf(
    path: str,
    probs,
    labels,
    probs_cal=None,
    pred_sets=None,
    test_labels=None,
    alpha_cp: float = 0.1,
    id_scores=None,
    ood_scores=None,
    ood_labels=None,
    target_fpr: float = 0.05,
    uncertainty=None,
    referral_max_risk: float = 0.05,
) -> Dict:
    """生成多页验收 PDF（指标表 + 可靠性图 + OOD 分布/ROC + 风险-覆盖曲线）。

    返回 acceptance_report(...) 的指标 dict，便于程序化读取。
    """
    _require_mpl()
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    from meduncertainty import plot
    from meduncertainty.clinical import selective_risk_coverage
    from meduncertainty.ood import ood_roc

    rep = acceptance_report(
        probs,
        labels,
        probs_cal=probs_cal,
        pred_sets=pred_sets,
        test_labels=test_labels,
        alpha_cp=alpha_cp,
        id_scores=id_scores,
        ood_scores=ood_scores,
        ood_labels=ood_labels,
        target_fpr=target_fpr,
        uncertainty=uncertainty,
        referral_max_risk=referral_max_risk,
    )

    with PdfPages(path) as pdf:
        # 第 1 页：指标汇总表（排除内部绘图辅助键）
        fig, ax = plt.subplots(figsize=(8.5, 11))
        ax.axis("off")
        cjk = _cjk_font()
        title = "meduncertainty — 不确定性验收报告"
        body_lines = ["=" * 50, ""]
        for k, v in rep.items():
            if k.startswith("_"):
                continue
            body_lines.append(f"{k:28s}: {v}")
        # 标题含中文，用 CJK 字体渲染（缺失时回退 monospace，中文会变豆腐块）
        ax.text(
            0.05,
            0.95,
            title,
            fontsize=13,
            va="top",
            family=cjk or "monospace",
        )
        # 指标行纯英文/数字，保持等宽对齐
        ax.text(
            0.05,
            0.88,
            "\n".join(body_lines),
            fontsize=11,
            va="top",
            family="monospace",
        )
        pdf.savefig(fig)
        plt.close(fig)

        # 第 2 页：可靠性图（原始 vs 校准后）
        if probs_cal is not None:
            fig = plot.plot_reliability_diagram(
                probs, labels, probs_cal=probs_cal, n_bins=10
            )
        else:
            fig = plot.plot_reliability_diagram(probs, labels, n_bins=10)
        pdf.savefig(fig)
        plt.close(fig)

        # 第 3-4 页：OOD 分布与 ROC
        if ood_scores is not None and ood_labels is not None:
            ood_labels = np.asarray(ood_labels, dtype=int).ravel()
            id_s = (
                np.asarray(id_scores, dtype=float).ravel()
                if id_scores is not None
                else ood_scores[ood_labels == 0]
            )
            ood_s = np.asarray(ood_scores, dtype=float).ravel()[ood_labels == 1]
            thr = rep.get("ood_threshold")
            fig = plot.plot_uncertainty_distribution(
                id_s, ood_s, "OOD score", threshold=thr
            )
            pdf.savefig(fig)
            plt.close(fig)

            roc = ood_roc(ood_scores, ood_labels)
            fig = plot.plot_ood_roc(roc["fpr"], roc["tpr"], roc["auroc"])
            pdf.savefig(fig)
            plt.close(fig)

        # 第 5 页：风险-覆盖曲线（转诊决策，若有 uncertainty）
        if uncertainty is not None:
            rc = selective_risk_coverage(probs, labels, uncertainty)
            rec = rep.get("_referral_recommend")
            if rec is not None:
                rec_plot = dict(rec)
                rec_plot["full_risk"] = 1.0 - float(rep["referral_full_accuracy"])
            else:
                rec_plot = None
            fig = plot.plot_risk_coverage(
                rc["coverage"], rc["risk"], recommended=rec_plot
            )
            pdf.savefig(fig)
            plt.close(fig)

    return rep
