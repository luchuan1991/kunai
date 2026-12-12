#!/usr/bin/env python3
"""临床预测模型 — ROC/AUC、校准曲线、决策曲线分析（DCA）。

使用真实临床数据 clinical.csv：
  结局 outcome = chemotherapy，特征 features = [age, BMI, gender, smoke, drink]
  依赖 statsmodels Logit + 手写 ROC（禁 sklearn）。

输出：
  - output/tables/coef_table.csv          logistic 系数（OR/CI/p）
  - output/tables/calibration_table.csv   校准曲线分箱表
  - output/tables/dca_table.csv           决策曲线分析表
  - output/figures/roc_curve.png          ROC 曲线
  - output/figures/calibration_curve.png  校准曲线
  - output/figures/dca_curve.png          决策曲线
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from clinical_prediction_model import (
    auc,
    calibration_curve,
    dca,
    fmt_or,
    fmt_pvalue,
    load_data,
    roc_curve,
    run_pipeline,
)
from clinical_prediction_model.utils import save_figure, save_table


def main():
    print("=" * 64)
    print("临床预测模型 (Clinical Prediction Model)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    outcome = "chemotherapy"
    features = ["age", "BMI", "gender", "smoke", "drink"]
    out_dir = Path(__file__).parent / "output"

    res = run_pipeline(df, outcome=outcome, features=features)

    # --- 系数表 ---
    print("\n" + "-" * 64)
    print("1) Logistic 回归系数 (OR / 95%CI / p)")
    print("-" * 64)
    coef = res["coef_table"].copy()
    coef["or_fmt"] = [fmt_or(o, lo, hi) for o, lo, hi in
                      zip(coef["or"], coef["ci_low"], coef["ci_high"])]
    coef["p_fmt"] = [fmt_pvalue(p) for p in coef["p_value"]]
    print(coef[["term", "coef", "or_fmt", "p_fmt"]].to_string(index=False))
    save_table(coef, out_dir / "tables" / "coef_table.csv")

    # --- ROC / AUC ---
    fpr, tpr, thresholds = res["roc"]["fpr"], res["roc"]["tpr"], res["roc"]["thresholds"]
    auc_val = res["auc"]
    print("\n" + "-" * 64)
    print("2) ROC / AUC")
    print("-" * 64)
    print(f"AUC = {auc_val:.4f}")
    print(f"ROC 曲线点数 = {len(fpr)}")

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot(fpr, tpr, color="#4C72B0", lw=2, label=f"AUC = {auc_val:.4f}")
    ax.plot([0, 1], [0, 1], color="gray", ls="--", lw=1, label="chance")
    ax.set_xlabel("1 - Specificity (FPR)")
    ax.set_ylabel("Sensitivity (TPR)")
    ax.set_title("ROC Curve")
    ax.legend(loc="lower right")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    save_figure(fig, out_dir / "figures" / "roc_curve.png")
    plt.close(fig)

    # --- 校准曲线 ---
    print("\n" + "-" * 64)
    print("3) 校准曲线 (Calibration Curve)")
    print("-" * 64)
    calib = res["calibration"]
    print(calib.to_string(index=False))
    save_table(calib, out_dir / "tables" / "calibration_table.csv")

    frac_pos, mean_pred, counts = calibration_curve(
        df[outcome].values, res["y_score"].values, n_bins=10
    )
    valid = ~np.isnan(frac_pos) & ~np.isnan(mean_pred)
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.plot(mean_pred[valid], frac_pos[valid], "o-", color="#4C72B0",
            label="calibration")
    ax.plot([0, 1], [0, 1], color="gray", ls="--", lw=1, label="perfect")
    ax.set_xlabel("Predicted probability")
    ax.set_ylabel("Observed proportion")
    ax.set_title("Calibration Curve")
    ax.legend(loc="upper left")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    save_figure(fig, out_dir / "figures" / "calibration_curve.png")
    plt.close(fig)

    # --- DCA ---
    print("\n" + "-" * 64)
    print("4) 决策曲线分析 (DCA)")
    print("-" * 64)
    dca_df = res["dca"]
    print(dca_df.head(8).to_string(index=False))
    print(f"... 共 {len(dca_df)} 个阈值点")
    save_table(dca_df, out_dir / "tables" / "dca_table.csv")

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot(dca_df["threshold"], dca_df["net_benefit"], color="#4C72B0", lw=2,
            label="model")
    ax.plot(dca_df["threshold"], dca_df["treat_all"], color="#DD8452", lw=1.5,
            ls="--", label="treat all")
    ax.plot(dca_df["threshold"], dca_df["treat_none"], color="gray", lw=1.5,
            ls=":", label="treat none")
    ax.set_xlabel("Threshold probability")
    ax.set_ylabel("Net benefit")
    ax.set_title("Decision Curve Analysis")
    ax.legend(loc="upper right")
    ax.set_xlim(0, 1)
    save_figure(fig, out_dir / "figures" / "dca_curve.png")
    plt.close(fig)

    print("\n" + "=" * 64)
    print("分析完成。")
    print(f"  AUC = {auc_val:.4f}")
    print(f"  表: {out_dir}/tables/coef_table.csv, calibration_table.csv, dca_table.csv")
    print(f"  图: {out_dir}/figures/roc_curve.png, calibration_curve.png, dca_curve.png")
    print("=" * 64)


if __name__ == "__main__":
    main()
