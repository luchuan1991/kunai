"""
inference.py — sol34 infer 模式：推理与最终可视化。

汇总各签名与 Combined（Nomogram）在各 cohort 的最终 ROC/DCA/校准图，
输出 results/metrics.csv 总表。
"""
import os

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from config import get_param
from utils.metrics import analysis_pred_binary
from utils.comp1 import draw_roc, plot_DCA, draw_calibration

plt.rcParams['figure.dpi'] = 120
SUBSETS = ['train', 'test']


def _load_label():
    task = get_param('task_column', 'label')
    labelf = get_param('label_file', 'split_info/label-RND-0.csv')
    label_data = pd.read_csv(labelf, dtype={'ID': str})
    label_data['ID'] = label_data['ID'].astype(str).map(
        lambda x: x if x.endswith(('.nii.gz', '.nii')) else f"{x}.nii.gz")
    return label_data[['ID', task]].dropna()


def run(config_path="config.yaml"):
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    summary = list(get_param('summary_models', ['Clinic', 'Text', 'Habitat', 'DL2D', 'ZkeyNet', 'Combined']))
    sel_model = get_param('sel_model', {})
    label_data = _load_label()

    metrics_all = []
    for subset in SUBSETS:
        ALL = None
        for mn in summary:
            if mn == 'Combined':
                r_path = f'results/Nomo_{subset}.csv'
                if not os.path.exists(r_path):
                    continue
                r = pd.read_csv(r_path)
                r.columns = ['ID', f'{task}-0', f'{task}-1']
                r = r[['ID', f'{task}-1']].rename(columns={f'{task}-1': mn})
            elif mn == 'Clinic':
                r_path = f'results/Clinic_LR_{subset}.csv'
                if not os.path.exists(r_path):
                    continue
                r = pd.read_csv(r_path)
                r.columns = ['ID', '-0', mn]
                r = r[['ID', mn]]
            else:
                algo = sel_model.get(mn, 'LR')
                r_path = f'results/{mn}_{algo}_{subset}.csv'
                if not os.path.exists(r_path):
                    continue
                r = pd.read_csv(r_path)
                r.columns = ['ID', '-0', mn]
                r = r[['ID', mn]]
            ALL = r if ALL is None else pd.merge(ALL, r, on='ID', how='inner')

        if ALL is None:
            continue
        ALL = pd.merge(ALL, label_data, on='ID', how='inner').dropna(axis=1)
        avail = [mn for mn in summary if mn in ALL.columns]

        gt = [np.array(ALL[task]) for _ in avail]
        preds = [np.array(ALL[mn]) for mn in avail]

        draw_roc(gt, preds, labels=avail, title=f"Final ROC ({subset})")
        plt.savefig(f'img/final_{subset}_roc.svg')
        plt.close()

        plot_DCA([ALL[mn] for mn in avail], ALL[task], title=f'Final DCA ({subset})',
                 labels=avail, y_min=-0.15)
        plt.savefig(f'img/final_{subset}_dca.svg')
        plt.close()

        draw_calibration(pred_scores=preds, n_bins=5, y_test=gt, model_names=avail)
        plt.title(f'Final Calibration ({subset})')
        plt.savefig(f'img/final_{subset}_cali.svg')
        plt.close()

        for mname, y, score in zip(avail, gt, preds):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metrics_all.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, f1, subset.title()))

    if metrics_all:
        pd.DataFrame(metrics_all, columns=['Model', 'Accuracy', 'AUC', '95% CI',
                                           'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                           'F1', 'Cohort']).to_csv('results/metrics.csv', index=False)
    print("推理与最终可视化完成。")
    print(pd.read_csv('results/metrics.csv').to_string(index=False))


if __name__ == '__main__':
    run()
