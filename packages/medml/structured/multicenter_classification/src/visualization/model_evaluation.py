"""
模型评估和可视化脚本
"""
import os

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import cross_val_score

# 设置输出目录
os.makedirs('img', exist_ok=True)
os.makedirs('results', exist_ok=True)

def load_predictions_and_true_labels(predictions_path='results/predictions.csv'):
    """加载预测结果和真实标签"""
    try:
        print("正在加载预测结果...")
        data = pd.read_csv(predictions_path)
        print(f"预测数据形状: {data.shape}")

        y_true = data['True_Label']
        y_pred = data['Predicted_Label']
        y_prob = data['Prediction_Probability']

        return y_true, y_pred, y_prob
    except FileNotFoundError:
        print(f"错误: 找不到预测结果文件 {predictions_path}")
        print("请先运行模型训练脚本生成预测结果")
        return None, None, None

def calculate_metrics(y_true, y_pred, y_prob):
    """计算各种评估指标"""
    metrics = {
        'accuracy': accuracy_score(y_true, y_pred),
        'precision': precision_score(y_true, y_pred, average='binary'),
        'recall': recall_score(y_true, y_pred, average='binary'),
        'f1_score': f1_score(y_true, y_pred, average='binary'),
        'roc_auc': roc_auc_score(y_true, y_prob)
    }

    print("\n模型评估指标:")
    for metric, value in metrics.items():
        print(f"{metric}: {value:.4f}")

    return metrics

def plot_roc_curve(y_true, y_prob, model_name="Model"):
    """绘制ROC曲线"""
    fpr, tpr, thresholds = roc_curve(y_true, y_prob)
    auc_score = roc_auc_score(y_true, y_prob)

    plt.figure(figsize=(8, 6))
    plt.plot(fpr, tpr, color='darkorange', lw=2,
             label=f'{model_name} (AUC = {auc_score:.3f})')
    plt.plot([0, 1], [0, 1], color='navy', lw=2, linestyle='--',
             label='Random (AUC = 0.500)')
    plt.xlim([0.0, 1.0])
    plt.ylim([0.0, 1.05])
    plt.xlabel('False Positive Rate')
    plt.ylabel('True Positive Rate')
    plt.title(f'ROC Curve - {model_name}')
    plt.legend(loc="lower right")
    plt.grid(True, alpha=0.3)
    plt.savefig(f'img/roc_curve_{model_name.lower().replace(" ", "_")}.png',
                dpi=300, bbox_inches='tight')
    plt.savefig(f'img/roc_curve_{model_name.lower().replace(" ", "_")}.svg',
                dpi=300, bbox_inches='tight')
    plt.close()

def plot_confusion_matrix(y_true, y_pred, model_name="Model"):
    """绘制混淆矩阵"""
    cm = confusion_matrix(y_true, y_pred)

    plt.figure(figsize=(8, 6))
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues',
                xticklabels=['Class 0', 'Class 1'],
                yticklabels=['Class 0', 'Class 1'])
    plt.title(f'Confusion Matrix - {model_name}')
    plt.xlabel('Predicted Label')
    plt.ylabel('True Label')
    plt.savefig(f'img/confusion_matrix_{model_name.lower().replace(" ", "_")}.png',
                dpi=300, bbox_inches='tight')
    plt.savefig(f'img/confusion_matrix_{model_name.lower().replace(" ", "_")}.svg',
                dpi=300, bbox_inches='tight')
    plt.close()

def plot_prediction_distribution(y_true, y_prob, model_name="Model"):
    """绘制预测概率分布"""
    plt.figure(figsize=(10, 6))

    # 按真实标签分组
    pos_probs = y_prob[y_true == 1]
    neg_probs = y_prob[y_true == 0]

    plt.hist(pos_probs, bins=30, alpha=0.7, label='Positive Class (True=1)',
             color='red', density=True)
    plt.hist(neg_probs, bins=30, alpha=0.7, label='Negative Class (True=0)',
             color='blue', density=True)

    plt.xlabel('Prediction Probability')
    plt.ylabel('Density')
    plt.title(f'Distribution of Prediction Probabilities - {model_name}')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.savefig(f'img/prediction_dist_{model_name.lower().replace(" ", "_")}.png',
                dpi=300, bbox_inches='tight')
    plt.savefig(f'img/prediction_dist_{model_name.lower().replace(" ", "_")}.svg',
                dpi=300, bbox_inches='tight')
    plt.close()

def plot_calibration_curve(y_true, y_prob, n_bins=10):
    """绘制校准曲线"""
    # 分割预测概率到bins中
    bin_boundaries = np.linspace(0, 1, n_bins + 1)
    bin_lowers = bin_boundaries[:-1]
    bin_uppers = bin_boundaries[1:]

    confidences = []
    accuracies = []
    bin_sizes = []

    for bin_lower, bin_upper in zip(bin_lowers, bin_uppers):
        in_bin = (y_prob > bin_lower) & (y_prob <= bin_upper)
        prop_in_bin = in_bin.mean()

        if prop_in_bin > 0:
            accuracy_in_bin = y_true[in_bin].mean()
            avg_confidence = y_prob[in_bin].mean()

            confidences.append(avg_confidence)
            accuracies.append(accuracy_in_bin)
            bin_sizes.append(prop_in_bin)
        else:
            confidences.append((bin_lower + bin_upper) / 2)
            accuracies.append(0)
            bin_sizes.append(0)

    plt.figure(figsize=(8, 8))
    plt.plot([0, 1], [0, 1], "k:", label="Perfectly calibrated")
    plt.plot(confidences, accuracies, "s-", label="Model Calibration")

    # 显示bin大小
    bin_sizes = np.array(bin_sizes)
    if bin_sizes.max() > 0:
        bin_sizes = bin_sizes / bin_sizes.max() * 50 + 10
        plt.scatter(confidences, accuracies, s=bin_sizes, alpha=0.6,
                   label="Bin Size", edgecolors='black')

    plt.xlabel('Mean Predicted Probability')
    plt.ylabel('Fraction of Positives')
    plt.title('Calibration Plot')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.savefig('img/calibration_curve.png', dpi=300, bbox_inches='tight')
    plt.savefig('img/calibration_curve.svg', dpi=300, bbox_inches='tight')
    plt.close()

def cross_validation_evaluation(model_path, X, y, cv=5):
    """进行交叉验证评估"""
    try:
        model = joblib.load(model_path)
        print(f"\n正在对模型 {model_path} 进行 {cv} 折交叉验证...")

        scoring = ['accuracy', 'precision', 'recall', 'f1', 'roc_auc']
        cv_results = {}

        for score in scoring:
            scores = cross_val_score(model, X, y, cv=cv, scoring=score)
            cv_results[score] = {
                'mean': scores.mean(),
                'std': scores.std(),
                'scores': scores
            }
            print(f"{score}: {scores.mean():.4f} (+/- {scores.std() * 2:.4f})")

        return cv_results
    except FileNotFoundError:
        print(f"错误: 找不到模型文件 {model_path}")
        return None

def save_evaluation_report(metrics, output_path='results/evaluation_report.csv'):
    """保存评估报告"""
    report_df = pd.DataFrame([metrics])
    report_df.to_csv(output_path, index=False)
    print(f"\n评估报告已保存到: {output_path}")

def comprehensive_evaluation(y_true, y_pred, y_prob, model_name="Model"):
    """综合评估"""
    print(f"\n正在进行 {model_name} 的综合评估...")

    # 计算指标
    metrics = calculate_metrics(y_true, y_pred, y_prob)

    # 生成详细的分类报告
    print("\n详细分类报告:")
    print(classification_report(y_true, y_pred))

    # 绘制各种图表
    plot_roc_curve(y_true, y_prob, model_name)
    plot_confusion_matrix(y_true, y_pred, model_name)
    plot_prediction_distribution(y_true, y_prob, model_name)
    plot_calibration_curve(y_true, y_prob)

    # 保存评估报告
    save_evaluation_report(metrics, f'results/evaluation_report_{model_name.lower().replace(" ", "_")}.csv')

    return metrics

def main():
    # 加载预测结果
    y_true, y_pred, y_prob = load_predictions_and_true_labels()

    if y_true is not None and y_pred is not None and y_prob is not None:
        # 进行综合评估
        metrics = comprehensive_evaluation(y_true, y_pred, y_prob, "Best Model")

        print(f"\n{'='*60}")
        print("模型评估完成!")
        print(f"{'='*60}")
        print("生成的文件:")
        print("- img/: 各种可视化图表")
        print("- results/evaluation_report_best_model.csv: 评估报告")
        print("- 混淆矩阵、ROC曲线、预测分布图等均已生成")

        # 显示最重要的指标
        print("\n关键指标:")
        print(f"准确率 (Accuracy): {metrics['accuracy']:.4f}")
        print(f"精确率 (Precision): {metrics['precision']:.4f}")
        print(f"召回率 (Recall): {metrics['recall']:.4f}")
        print(f"F1分数: {metrics['f1_score']:.4f}")
        print(f"AUC分数: {metrics['roc_auc']:.4f}")
    else:
        print("无法进行评估，因为预测结果文件不存在或格式错误。")
        print("请确保运行了模型训练脚本，生成了 results/predictions.csv 文件。")

if __name__ == "__main__":
    main()