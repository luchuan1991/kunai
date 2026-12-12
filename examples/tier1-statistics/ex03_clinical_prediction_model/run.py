"""ex03 · 临床预测模型：区分度 / 校准 / 决策曲线（DCA）

演示内容
--------
- 逻辑回归构建二分类预测模型（训练/测试拆分，避免数据泄露）
- 区分度：ROC-AUC + ROC 曲线
- 校准度：校准曲线（预测概率 vs 观察频率）
- 临床效用：决策曲线分析（DCA, net benefit）
- 保存三张图，打印关键指标

映射平台资产
------------
- 包 `medstat` 模块 `08_logistic_regression` / `13_clinical_prediction_model`
- 课程 M1 章节 1.3–1.4；TRIPOD-AI 报告规范
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.calibration import calibration_curve

from toy_data import make_clinical_cohort
from run_utils import setup_output, banner, hr, savefig

OUT = setup_output(__file__)


def decision_curve(y_true: np.ndarray, y_prob: np.ndarray, thresholds=np.linspace(0.05, 0.95, 19)):
    """简化的决策曲线：计算每个阈值下的 net benefit。"""
    n = len(y_true)
    nb_model, nb_all, nb_none = [], [], []
    for pt in thresholds:
        pred = (y_prob >= pt).astype(int)
        tp = int(((pred == 1) & (y_true == 1)).sum())
        fp = int(((pred == 1) & (y_true == 0)).sum())
        nb = (tp - fp * pt / (1 - pt)) / n
        nb_model.append(nb)
        nb_all.append((y_true == 1).sum() / n - pt / (1 - pt) * (y_true == 0).sum() / n)
        nb_none.append(0.0)
    return thresholds, np.array(nb_model), np.array(nb_all), np.array(nb_none)


def main():
    banner("ex03 临床预测模型 ROC/校准/DCA")
    df = make_clinical_cohort(n=600, seed=42)
    feat = ["age", "bmi", "egfr", "proteinuria", "gender", "sbp"]
    X, y = df[feat].values, df["stage"].values

    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.3, random_state=0, stratify=y)
    clf = LogisticRegression(max_iter=1000).fit(X_tr, y_tr)
    proba = clf.predict_proba(X_te)[:, 1]

    auc = roc_auc_score(y_te, proba)
    hr(f"测试集 ROC-AUC = {auc:.3f}（区分度）")

    # ROC 曲线
    fpr, tpr, _ = roc_curve(y_te, proba)
    fig, ax = plt.subplots(1, 3, figsize=(14, 4))
    ax[0].plot(fpr, tpr, color="tab:red", label=f"AUC={auc:.3f}")
    ax[0].plot([0, 1], [0, 1], "--", color="gray")
    ax[0].set_xlabel("1-特异度"); ax[0].set_ylabel("敏感度")
    ax[0].set_title("ROC 曲线"); ax[0].legend()

    # 校准曲线
    frac_pos, mean_pred = calibration_curve(y_te, proba, n_bins=10, strategy="quantile")
    ax[1].plot(mean_pred, frac_pos, "o-", color="tab:green")
    ax[1].plot([0, 1], [0, 1], "--", color="gray")
    ax[1].set_xlabel("预测概率"); ax[1].set_ylabel("观察频率")
    ax[1].set_title("校准曲线")

    # DCA
    th, nb_m, nb_a, nb_n = decision_curve(y_te, proba)
    ax[2].plot(th, nb_m, color="tab:blue", label="模型")
    ax[2].plot(th, nb_a, color="tab:orange", label="全部干预")
    ax[2].plot(th, nb_n, color="gray", label="不干预")
    ax[2].set_xlabel("阈值概率"); ax[2].set_ylabel("Net Benefit")
    ax[2].set_title("决策曲线 DCA"); ax[2].legend()

    savefig(fig, OUT / "prediction_eval.png")
    plt.close(fig)
    hr("三张评估图已保存到 output/prediction_eval.png")
    banner("完成")


if __name__ == "__main__":
    main()
