"""
eval.py - Evaluation pipeline for sol5: 深度（迁移）学习-单（多）中心
Section:
  Step2: 效能评估 (Performance Evaluation)
"""

# ===== Step2: 效能评估 (Performance Evaluation) =====
import os

from config import get_param  # unified config loader

os.makedirs('img', exist_ok=True)
os.makedirs('results', exist_ok=True)
# 模型日志位置，如果没有更改默认保存位置，并且模型是当天训练出来的，可以不动这个参数。
model_root = get_param('model_root', 'models')

import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from utils import metrics
from utils.comp1 import draw_roc

# log_path 修改为Zkey val目录中对应的log文件。
metric_results = []
all_predict_scores = []
all_gts = []
for model in os.listdir(model_root):
    all_pred = []
    all_gt = []
    for subset in ['Train', 'Test']:
        cohort = 'TRAIN' if subset == 'Train' else 'VAL'
        log_path = os.path.join(model_root, model, f"viz/BST_{cohort}_RESULTS.txt")
        val_log = pd.read_csv(log_path, names=['fname', 'pred_score', 'pred_label', 'gt'], sep='\t')
        ul_labels = np.unique(val_log['pred_label'])
        for ul in [1]:
            pred_score = list(map(lambda x: x[0] if x[1] == ul else 1-x[0], np.array(val_log[['pred_score', 'pred_label']])))
            gt = [1 if gt_ == ul else 0 for gt_ in np.array(val_log['gt'])]
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = metrics.analysis_pred_binary(gt, pred_score, use_youden=True)
            ci = f"{ci[0]:.4f}-{ci[1]:.4f}"
            metric_results.append([model, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset])
            all_pred.append(np.array(list(map(lambda x: (1-x[0], x[0]) if x[1] == 1 else (x[0], 1-x[0]),
                                          np.array(val_log[['pred_score', 'pred_label']])))))
            all_gt.append(gt)
    all_predict_scores.extend(all_pred)
    all_gts.extend(all_gt)
    draw_roc(all_gt, all_pred, labels=['Train', 'Val'], title=f"Model: {model}")
    plt.savefig(f'img/DTL_{model}_roc.svg', bbox_inches='tight')
    plt.show()
metrics = pd.DataFrame(metric_results,
             columns=['ModelName', 'Acc', 'AUC', '95% CI', 'Sensitivity', 'Specificity', 'PPV', 'NPV',
                      'Precision', 'Recall', 'F1', 'Threshold', 'Cohort'])
metrics

for model in os.listdir(model_root):
    log_path = os.path.join(model_root, model, "viz/BST_{subset}_RESULTS.txt")
    train_ = pd.read_csv(log_path.format(subset='TRAIN'), names=['fname', 'pred_score', 'pred_label', 'gt'], sep='\t')
    train_['group'] = 'train'
    val_ = pd.read_csv(log_path.format(subset='VAL'), names=['fname', 'pred_score', 'pred_label', 'gt'], sep='\t')
    val_['group'] = 'test'
    data = pd.concat([train_, val_], axis=0)

    predict = []
    for idx, row in data.iterrows():
        predict.append([row['fname'].replace('.png', '.gz'),
                        row['pred_score'] if row['pred_label'] == 0 else 1 - row['pred_score'],
                        row['pred_score'] if row['pred_label'] == 1 else 1 - row['pred_score'],
                        row['group']])
    predict = pd.DataFrame(predict, columns=['ID', 'label-0', 'label-1', 'group'])
    predict[predict['group'] == 'train'][['ID', 'label-0', 'label-1']].to_csv(f'results/DTL_{model}_train.csv', index=False)
    predict[predict['group'] == 'test'][['ID', 'label-0', 'label-1']].to_csv(f'results/DTL_{model}_test.csv', index=False)
    predict

