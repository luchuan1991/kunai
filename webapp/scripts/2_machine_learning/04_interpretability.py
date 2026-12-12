"""模型可解释性 — 概率校准（接入 meduncertainty）+ Nomogram。

用 meduncertainty 的 temperature_scaling / expected_calibration_error 完成概率校准，
保留 Nomogram 简易可视化。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

import numpy as np
import matplotlib.pyplot as plt
from meduncertainty.calibration import temperature_scaling, expected_calibration_error


def softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


# 1. 概率校准（Temperature Scaling + ECE）
rng = np.random.default_rng(0)
n, K = 1000, 3
logits = rng.normal(0, 2, (n, K))   # 未校准 logits（过度自信）
labels = logits.argmax(axis=1)

T = temperature_scaling(logits, labels)
probs_before = softmax(logits)
probs_after = softmax(logits / T)
ece_before = expected_calibration_error(probs_before, labels)
ece_after = expected_calibration_error(probs_after, labels)

print("【概率校准】")
print(f"  最优温度 T = {T:.3f}（>1 表示原模型过度自信）")
print(f"  ECE 校准前 = {ece_before:.3f} → 校准后 = {ece_after:.3f}")


# 2. Nomogram 简易可视化
def plot_nomogram(feature_weights, feature_names):
    """简易 Nomogram：水平条形图展示各特征系数贡献。"""
    fig, ax = plt.subplots(figsize=(10, 6))
    y_pos = range(len(feature_names))
    ax.barh(y_pos, feature_weights,
            color=['#ef4444' if w > 0 else '#3b82f6' for w in feature_weights])
    ax.set_yticks(list(y_pos))
    ax.set_yticklabels(feature_names)
    ax.axvline(0, color='black', linewidth=0.8)
    ax.set_xlabel('Coefficient Weight')
    ax.set_title('Nomogram Feature Contributions', fontweight='bold')
    plt.tight_layout()
    plt.show()


plot_nomogram(np.random.randn(8), [f'Feature_{i}' for i in range(8)])
print("\n提示：完整 SHAP 分析需安装 shap 包；DCA 决策曲线需额外实现。")
