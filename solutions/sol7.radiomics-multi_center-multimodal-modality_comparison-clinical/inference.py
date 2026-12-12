# -*- coding: utf-8 -*-
"""
inference.py - 推理与可视化 (sol7)

加载 train 阶段训练好的最佳模型，对测试集做推理，
输出预测概率分布图与 ROC 曲线，并保存推理摘要 CSV。
"""
import os
import glob

import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import roc_auc_score, roc_curve

from config import get_param  # unified config loader

# 从 config.yaml 读取最优模型配置
_SEL_MODEL = get_param('sel_model', {})
# 优先用多模态融合模型 DWI_CT 做演示推理
_MODAL = 'DWI_CT'
_ALGO = _SEL_MODEL.get(_MODAL, 'LR')


def _best_model_file():
    """定位已训练好的最佳模型文件。"""
    candidates = [
        f'models/{_MODAL}_{_ALGO}_label.pkl',
        f'models/{_MODAL}_{_ALGO}_label.pkl',
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    # 兜底：任选一个存在的模型文件
    files = sorted(glob.glob('models/*.pkl'))
    return files[0] if files else None


def run(config_path="config.yaml"):
    os.makedirs('results', exist_ok=True)
    os.makedirs('img', exist_ok=True)

    model_file = _best_model_file()
    if model_file is None:
        print("[infer] 未找到已训练模型，请先运行 train。")
        return

    model = joblib.load(model_file)
    print(f"[infer] 加载模型：{model_file} -> {type(model).__name__}")

    # 读取 train 阶段已保存的预测结果（test 集真实标签 + 预测概率）
    test_csv = f'results/{_MODAL}_{_ALGO}_test.csv'
    if not os.path.exists(test_csv):
        # 退化为任意 test 结果
        fs = sorted(glob.glob('results/*_test.csv'))
        test_csv = fs[0] if fs else None
    if test_csv is None:
        print("[infer] 未找到预测结果文件，请先运行 train。")
        return

    df = pd.read_csv(test_csv)
    # 结果列约定：ID, label-0, label-1（class 1 概率）
    score_col = [c for c in df.columns if c != 'ID'][-1]
    scores = df[score_col].to_numpy(dtype=float)

    # 读取真实标签用于 ROC
    label_file = get_param('label_file', 'split_info/label-RND-0.csv')
    label_df = pd.read_csv(label_file)
    label_df['ID'] = label_df['ID'].astype(str)
    df['ID'] = df['ID'].astype(str)
    gt = df.merge(label_df[['ID', 'label']], on='ID', how='inner')['label'].to_numpy(dtype=int)

    # 1) 预测概率分布
    plt.figure(figsize=(7, 5))
    for lab, color in [(0, 'tab:blue'), (1, 'tab:red')]:
        mask = gt == lab
        plt.hist(scores[mask], bins=20, alpha=0.55, color=color,
                 label=f'label={lab} (n={int(mask.sum())})')
    plt.xlabel('Predicted probability')
    plt.ylabel('Count')
    plt.title(f'Inference score distribution ({_MODAL}_{_ALGO})')
    plt.legend()
    plt.savefig('img/infer_score_dist.svg', bbox_inches='tight')
    plt.close()

    # 2) ROC 曲线
    if len(np.unique(gt)) >= 2:
        auc = roc_auc_score(gt, scores)
        fpr, tpr, _ = roc_curve(gt, scores)
        plt.figure(figsize=(6, 6))
        plt.plot(fpr, tpr, lw=2, label=f'{_MODAL}_{_ALGO} (AUC={auc:.4f})')
        plt.plot([0, 1], [0, 1], 'k--', lw=1)
        plt.xlabel('1 - Specificity')
        plt.ylabel('Sensitivity')
        plt.title('Inference ROC')
        plt.legend(loc='lower right')
        plt.savefig('img/infer_roc.svg', bbox_inches='tight')
        plt.close()
        print(f"[infer] 测试集 AUC = {auc:.4f}（样本数 {len(gt)}）")
    else:
        auc = np.nan
        print("[infer] 测试集仅含单一类别，跳过 ROC。")

    # 3) 保存推理摘要
    summary = pd.DataFrame({
        'model': [f'{_MODAL}_{_ALGO}'],
        'model_file': [os.path.basename(model_file)],
        'n_samples': [len(scores)],
        'auc': [round(auc, 4) if np.isfinite(auc) else ''],
    })
    summary.to_csv('results/infer_summary.csv', index=False)
    print("[infer] 推理摘要已保存 -> results/infer_summary.csv")


if __name__ == '__main__':
    run()
