"""
结构化数据多中心分类 - 标准化二分类建模脚本。

数据路径解析优先级：
1. 显式传入参数（``main(feature_file=..., label_file=...)`` 或命令行 ``--features`` / ``--label``）
2. 环境变量 ``MEDML_RAD_FEATURES`` / ``MEDML_LABEL``
3. 仓库本地结构化数据 ``<repo>/data/structured/{rad_features,label}.csv``（存在即用）
4. 生产环境 Linux 路径 ``/mnt/data/vscode/zcode/data/structured/...``

作为模块导入时**不触发任何数据读写**，仅在 ``python -m ...standard_classification`` 或
``if __name__ == "__main__"`` 时执行完整流程。
"""
from __future__ import annotations

import argparse
import os
import warnings
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")  # 无头环境友好，避免 GUI 后端报错
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.stats import pearsonr
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore")

# 仓库本地结构化数据目录（相对本文件定位到 <repo>/data/structured）
_REPO_DATA_DIR = Path(__file__).resolve().parents[6] / "data" / "structured"

# 生产环境（Linux）数据路径，作为最终兜底
_LINUX_FEATURES = "/mnt/data/vscode/zcode/data/structured/rad_features.csv"
_LINUX_LABEL = "/mnt/data/vscode/zcode/data/structured/label.csv"


def _resolve_features(feature_file: str | None = None) -> str:
    if feature_file:
        return feature_file
    if os.environ.get("MEDML_RAD_FEATURES"):
        return os.environ["MEDML_RAD_FEATURES"]
    local = _REPO_DATA_DIR / "rad_features.csv"
    if local.exists():
        return str(local)
    return _LINUX_FEATURES


def _resolve_label(label_file: str | None = None) -> str:
    if label_file:
        return label_file
    if os.environ.get("MEDML_LABEL"):
        return os.environ["MEDML_LABEL"]
    local = _REPO_DATA_DIR / "label.csv"
    if local.exists():
        return str(local)
    return _LINUX_LABEL


def main(
    feature_file: str | None = None,
    label_file: str | None = None,
    out_dir: str | None = None,
) -> dict:
    """运行标准化二分类建模全流程。

    Parameters
    ----------
    feature_file:
        影像组学特征 CSV 路径；缺省时按上述优先级自动解析。
    label_file:
        标签 CSV 路径（含 ``ID``、``label`` 两列）；缺省时自动解析。
    out_dir:
        输出根目录（生成 img/ results/ models/ 子目录）；缺省为当前工作目录。

    Returns
    -------
    dict:
        包含 ``best_model_name``、``auc``、``accuracy``、``models`` 及输出路径。
    """
    feature_file = _resolve_features(feature_file)
    label_file = _resolve_label(label_file)
    base = Path(out_dir) if out_dir else Path.cwd()
    img_dir = base / "img"
    results_dir = base / "results"
    models_dir = base / "models"
    img_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    # 加载数据
    print("正在加载数据...")
    print(f"  特征文件: {feature_file}")
    print(f"  标签文件: {label_file}")

    feature_data = pd.read_csv(feature_file)
    label_data = pd.read_csv(label_file)

    print(f"特征数据形状: {feature_data.shape}")
    print(f"标签数据形状: {label_data.shape}")

    # 合并数据
    combined_data = pd.merge(feature_data, label_data, on=["ID"], how="inner")
    print(f"合并后数据形状: {combined_data.shape}")

    # 分离特征和标签
    X = combined_data.drop(["ID", "label"], axis=1)
    y = combined_data["label"]

    print(f"特征维度: {X.shape}")
    print(f"标签分布:\n{y.value_counts()}")

    # 数据标准化
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    X_scaled = pd.DataFrame(X_scaled, columns=X.columns)

    # 相关性分析和特征筛选
    print("进行相关性分析...")
    correlation_with_target = []
    for col in X_scaled.columns:
        corr, _ = pearsonr(X_scaled[col], y)
        correlation_with_target.append(abs(corr))

    # 选择与目标变量相关性较高的前20个特征
    top_features_idx = np.argsort(correlation_with_target)[-20:]
    selected_features = X_scaled.columns[top_features_idx]
    X_selected = X_scaled[selected_features]

    print(f"选择的特征数量: {len(selected_features)}")

    # 数据划分
    X_train, X_test, y_train, y_test = train_test_split(
        X_selected, y, test_size=0.3, random_state=42, stratify=y
    )

    print(f"训练集大小: {X_train.shape}")
    print(f"测试集大小: {X_test.shape}")

    # 定义多个模型
    models = {
        "Logistic Regression": LogisticRegression(random_state=42, max_iter=1000),
        "Random Forest": RandomForestClassifier(n_estimators=100, random_state=42),
        "SVM": SVC(probability=True, random_state=42),
    }

    # 训练和评估模型
    results = {}

    for name, model in models.items():
        print(f"\n训练 {name}...")

        model.fit(X_train, y_train)

        y_pred = model.predict(X_test)
        y_pred_proba = model.predict_proba(X_test)[:, 1]

        accuracy = accuracy_score(y_test, y_pred)
        auc = roc_auc_score(y_test, y_pred_proba)

        results[name] = {
            "model": model,
            "accuracy": accuracy,
            "auc": auc,
            "y_pred": y_pred,
            "y_pred_proba": y_pred_proba,
        }

        print(f"{name} - Accuracy: {accuracy:.4f}, AUC: {auc:.4f}")

    # 找到最佳模型
    best_model_name = max(results, key=lambda x: results[x]["auc"])
    best_model = results[best_model_name]["model"]

    print(f"\n最佳模型: {best_model_name} (AUC: {results[best_model_name]['auc']:.4f})")

    # 保存最佳模型
    best_pkl = models_dir / f"best_model_{best_model_name.replace(' ', '_')}.pkl"
    joblib.dump(best_model, best_pkl)
    print(f"模型已保存到 {best_pkl}")

    # 可视化结果
    fig, axes = plt.subplots(2, 2, figsize=(15, 12))

    model_names = list(results.keys())
    accuracies = [results[name]["accuracy"] for name in model_names]
    aucs = [results[name]["auc"] for name in model_names]

    # 1. 模型性能比较
    ax = axes[0, 0]
    x = np.arange(len(model_names))
    width = 0.35
    ax.bar(x - width / 2, accuracies, width, label="Accuracy", alpha=0.8)
    ax.bar(x + width / 2, aucs, width, label="AUC", alpha=0.8)
    ax.set_xlabel("Models")
    ax.set_ylabel("Score")
    ax.set_title("Model Performance Comparison")
    ax.set_xticks(x)
    ax.set_xticklabels(model_names, rotation=45)
    ax.legend()
    ax.grid(True, alpha=0.3)

    # 2. ROC曲线
    ax = axes[0, 1]
    for name in model_names:
        fpr, tpr, _ = roc_curve(y_test, results[name]["y_pred_proba"])
        auc = results[name]["auc"]
        ax.plot(fpr, tpr, label=f"{name} (AUC = {auc:.3f})")
    ax.plot([0, 1], [0, 1], "k--", label="Random")
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("ROC Curves")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # 3. 混淆矩阵 (最佳模型)
    ax = axes[1, 0]
    best_pred = results[best_model_name]["y_pred"]
    cm = confusion_matrix(y_test, best_pred)
    sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", ax=ax)
    ax.set_title(f"Confusion Matrix - {best_model_name}")
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")

    # 4. 特征重要性 / 系数
    ax = axes[1, 1]
    if best_model_name == "Random Forest":
        importances = best_model.feature_importances_
        indices = np.argsort(importances)[::-1][:10]
        ax.bar(range(len(indices)), importances[indices])
        ax.set_title(f"Top Feature Importances - {best_model_name}")
        ax.set_xticks(range(len(indices)))
        ax.set_xticklabels([selected_features[i] for i in indices], rotation=45, ha="right")
    elif best_model_name == "Logistic Regression":
        coef_abs = np.abs(best_model.coef_[0])
        indices = np.argsort(coef_abs)[::-1][:10]
        ax.bar(range(len(indices)), coef_abs[indices])
        ax.set_title(f"Top Feature Coefficients - {best_model_name}")
        ax.set_xticks(range(len(indices)))
        ax.set_xticklabels([selected_features[i] for i in indices], rotation=45, ha="right")
    else:
        ax.text(
            0.5,
            0.5,
            "Feature importance\nnot available",
            horizontalalignment="center",
            verticalalignment="center",
            transform=ax.transAxes,
            fontsize=14,
        )
        ax.set_title(f"Feature Importance - {best_model_name}")

    plt.tight_layout()
    plt.savefig(img_dir / "model_comparison_results.svg", bbox_inches="tight", dpi=300)
    plt.savefig(img_dir / "model_comparison_results.png", bbox_inches="tight", dpi=300)
    print(f"结果图表已保存到 {img_dir}")

    # 保存结果到CSV
    results_df = pd.DataFrame(
        {"Model": model_names, "Accuracy": accuracies, "AUC": aucs}
    )
    results_df.to_csv(results_dir / "model_performance.csv", index=False)

    # 保存预测结果
    predictions_df = pd.DataFrame(
        {
            "ID": y_test.index,
            "True_Label": y_test.values,
            "Predicted_Label": results[best_model_name]["y_pred"],
            "Prediction_Probability": results[best_model_name]["y_pred_proba"],
        }
    )
    predictions_df.to_csv(results_dir / "predictions.csv", index=False)

    print("\n分析完成!")
    print(f"结果已保存到 {results_dir}:")
    print("  - model_performance.csv: 模型性能对比")
    print("  - predictions.csv: 预测结果")
    print(f"  - {best_pkl.name}: 最佳模型文件")
    print(f"  - {img_dir}: 可视化图表")

    return {
        "best_model_name": best_model_name,
        "auc": float(results[best_model_name]["auc"]),
        "accuracy": float(results[best_model_name]["accuracy"]),
        "models": {k: v["auc"] for k, v in results.items()},
        "out_dir": str(base),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="标准化二分类建模全流程")
    parser.add_argument("--features", default=None, help="影像组学特征 CSV 路径")
    parser.add_argument("--label", default=None, help="标签 CSV 路径")
    parser.add_argument("--out-dir", default=None, help="输出根目录（缺省为当前目录）")
    args = parser.parse_args()
    main(feature_file=args.features, label_file=args.label, out_dir=args.out_dir)
