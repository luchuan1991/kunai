# # Step6.1 深度学习模型效能评估（开源适配版）
# 原版依赖 dl_models/{model}/train/Epoch-*.txt 等日志文件，开源 run_classification3d
# 不产出这些日志，而是直接产出 results/DTL_{model}_{train,test}.csv。
# 此处读取 DTL 预测，按 cohort 拆分，生成 results/DeepLearning_{model}_{subset}.csv 供 Step6.4 汇总。

import os

import numpy as np
import pandas as pd
from zkey_algo import get_param_in_cwd
from zkey_algo.custom.components import metrics

task_type = 'DeepLearning'
os.makedirs('img', exist_ok=True)
os.makedirs('results', exist_ok=True)

model_name = get_param_in_cwd('model_name')
label_file = get_param_in_cwd('label_file')
group_info = pd.read_csv(label_file)
group_info['ID'] = group_info['ID'].map(
    lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)

metric_rows = []
for tag in ['train', 'test']:
    src = f'results/DTL_{model_name}_{tag}.csv'
    if not os.path.exists(src):
        print(f'[Step6.1] 警告：{src} 不存在，跳过')
        continue
    dtl = pd.read_csv(src)
    dtl.columns = ['ID', 'label-0', 'label-1']
    dtl = pd.merge(dtl, group_info[['ID', 'group', 'label']], on='ID', how='inner')

    for g, sub in dtl.groupby('group'):
        dst = f'results/{task_type}_{model_name}_{g}.csv'
        sub[['ID', 'label-0', 'label-1']].to_csv(dst, index=False)
        gt = (sub['label'] == 1).astype(int).values
        pred = sub['label-1'].values
        acc, auc, ci, tpr, tnr, ppv, npv, p, r, f1, thres = metrics.analysis_pred_binary(gt, pred, use_youden=True)
        ci_s = f"{ci[0]:.4f}-{ci[1]:.4f}"
        metric_rows.append([model_name, acc, auc, ci_s, tpr, tnr, ppv, npv, p, r, f1, thres, g])
        print(f'[Step6.1] {dst} AUC={auc:.4f} ({len(sub)} 例)')

m = pd.DataFrame(metric_rows, columns=['ModelName', 'Acc', 'AUC', '95% CI', 'Sensitivity',
                                       'Specificity', 'PPV', 'NPV', 'Precision', 'Recall',
                                       'F1', 'Youden', 'Cohort'])
print(m.to_string())
