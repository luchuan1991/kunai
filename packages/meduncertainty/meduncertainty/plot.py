"""可视化（可选依赖 matplotlib）。

提供可靠性图、ID/OOD 不确定性分布对比、OOD ROC 曲线绘制，返回
matplotlib Figure 对象，便于在验收报告 / 论文中直接插入。需安装
matplotlib：

    pip install meduncertainty[plot]

为兼容无显示服务器，matplotlib 在实际绘制函数内延迟导入，调用方
可在导入本模块前设置后端（如 `import matplotlib; matplotlib.use("Agg")`）。

用法：
    from meduncertainty import plot_reliability_diagram, plot_ood_roc
    fig = plot_reliability_diagram(probs, labels, probs_cal=cal_probs)
    fig.savefig("reliability.png", dpi=150)
"""

from typing import Dict, Optional

import numpy as np

try:
    import matplotlib  # noqa: F401

    _HAS_MPL = True
except Exception:  # pragma: no cover
    _HAS_MPL = False


def _require_mpl():
    if not _HAS_MPL:
        raise ImportError(
            "可视化需要 matplotlib。请安装：pip install meduncertainty[plot]"
        )


def plot_reliability_diagram(
    probs,
    labels,
    probs_cal=None,
    n_bins: int = 10,
    title: Optional[str] = None,
    figsize=(6, 6),
):
    """绘制可靠性图（预测置信度 vs 真实准确率，理想 y=x）。

    probs: (n, K) 原始概率；labels: (n,) 真类标；
    probs_cal: 可选校准后概率（叠加对比）。返回 matplotlib Figure。
    """
    _require_mpl()
    import matplotlib.pyplot as plt
    from meduncertainty.calibration import (
        expected_calibration_error,
        reliability_diagram,
    )

    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int)

    fig, ax = plt.subplots(figsize=figsize)
    ax.plot([0, 1], [0, 1], "k--", lw=1, label="perfect calibration")

    centers, accs, _ = reliability_diagram(probs, labels, n_bins=n_bins)
    ece_raw = expected_calibration_error(probs, labels, n_bins=n_bins)
    ax.plot(centers, accs, "o-", color="#d62728", label=f"raw (ECE={ece_raw:.3f})")

    if probs_cal is not None:
        probs_cal = np.asarray(probs_cal, dtype=float)
        c2, a2, _ = reliability_diagram(probs_cal, labels, n_bins=n_bins)
        ece_cal = expected_calibration_error(probs_cal, labels, n_bins=n_bins)
        ax.plot(c2, a2, "s-", color="#1f77b4", label=f"calibrated (ECE={ece_cal:.3f})")

    ax.set_xlabel("Confidence (max predicted probability)")
    ax.set_ylabel("Accuracy")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_title(title or "Reliability Diagram")
    ax.legend(loc="upper left")
    fig.tight_layout()
    return fig


def plot_uncertainty_distribution(
    id_scores,
    ood_scores,
    score_name: str = "uncertainty",
    threshold: Optional[float] = None,
    title: Optional[str] = None,
    figsize=(7, 5),
):
    """绘制 ID 与 OOD 不确定性分布对比直方图（越高越 OOD）。返回 Figure。"""
    _require_mpl()
    import matplotlib.pyplot as plt

    id_scores = np.asarray(id_scores, dtype=float).ravel()
    ood_scores = np.asarray(ood_scores, dtype=float).ravel()
    fig, ax = plt.subplots(figsize=figsize)
    lo = min(id_scores.min(), ood_scores.min())
    hi = max(id_scores.max(), ood_scores.max())
    bins = np.linspace(lo, hi, 30)
    ax.hist(
        id_scores,
        bins=bins,
        alpha=0.6,
        density=True,
        color="#1f77b4",
        label="In-distribution (ID)",
    )
    ax.hist(
        ood_scores,
        bins=bins,
        alpha=0.6,
        density=True,
        color="#d62728",
        label="Out-of-distribution (OOD)",
    )
    if threshold is not None:
        ax.axvline(
            threshold, color="k", ls="--", lw=1.5, label=f"threshold={threshold:.3f}"
        )
    ax.set_xlabel(score_name)
    ax.set_ylabel("density")
    ax.set_title(title or f"OOD detection — {score_name}")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_risk_coverage(
    coverage,
    risk,
    recommended: Optional[Dict] = None,
    title: Optional[str] = None,
    figsize=(6, 6),
):
    """绘制风险-覆盖（selective prediction）曲线。

    coverage, risk 来自 selective_risk_coverage()，横轴为自动判读比例，
    纵轴为自动判读子集错误率（越低越好）。recommended 可选，来自
    recommend_referral()，用于标出推荐工作点。返回 matplotlib Figure。
    """
    _require_mpl()
    import matplotlib.pyplot as plt

    coverage = np.asarray(coverage, dtype=float)
    risk = np.asarray(risk, dtype=float)
    fig, ax = plt.subplots(figsize=figsize)
    ax.plot(coverage, risk, color="#2ca02c", lw=2, label="selective risk")
    ax.fill_between(coverage, risk, color="#2ca02c", alpha=0.15)
    # 参考：不做筛选时的整体错误率
    if recommended is not None and "full_risk" in recommended:
        fr = float(recommended["full_risk"])
        ax.axhline(fr, color="k", ls=":", lw=1, label=f"baseline risk={fr:.3f}")
    if recommended is not None:
        cov = float(recommended.get("coverage", 0.0))
        sel = 1.0 - float(recommended.get("selective_accuracy", 1.0))
        ax.scatter(
            [cov],
            [sel],
            color="#d62728",
            zorder=5,
            s=60,
            label=f"recommended (cov={cov:.2f})",
        )
    ax.set_xlabel("Coverage (fraction auto-handled)")
    ax.set_ylabel("Selective risk (error in auto-handled subset)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, max(risk.max(), 0.05) * 1.1)
    ax.set_title(title or "Risk-Coverage (Selective Prediction)")
    ax.legend(loc="upper left")
    fig.tight_layout()
    return fig


def plot_ood_roc(fpr, tpr, auroc, title: Optional[str] = None, figsize=(6, 6)):
    """绘制 OOD ROC 曲线。fpr, tpr 来自 ood_roc()。返回 Figure。"""
    _require_mpl()
    import matplotlib.pyplot as plt

    fpr = np.asarray(fpr, dtype=float)
    tpr = np.asarray(tpr, dtype=float)
    fig, ax = plt.subplots(figsize=figsize)
    ax.plot(fpr, tpr, color="#2ca02c", lw=2, label=f"ROC (AUROC={auroc:.3f})")
    ax.plot([0, 1], [0, 1], "k--", lw=1, label="random")
    ax.set_xlabel("False Positive Rate (ID misjudged OOD)")
    ax.set_ylabel("True Positive Rate (OOD detected)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_title(title or "OOD Detection ROC")
    ax.legend(loc="lower right")
    fig.tight_layout()
    return fig
