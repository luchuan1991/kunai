"""
Evaluation pipeline for sol16: Signature comparison and ROC/DeLong/DCA/calibration.
"""

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import utils as okcomp
from config import get_param  # unified config loader
from utils.metrics import analysis_pred_binary
from utils.delong import delong_roc_test
from utils.comp1 import draw_roc, plot_DCA, draw_calibration, draw_matrix

plt.rcParams['figure.dpi'] = 300

# ===== Step 1.4: Signature comparison (ROC, DeLong, DCA, Calibration) =====

def run_signature_comparison(model_names=None, bst_model=None):
    """Compare multiple signatures (ALL/INTRA/PERI/Pathology) across train/test subsets."""
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    bst_model = bst_model or get_param('sel_model', 'LR')
    model_names = model_names or get_param('compare_model', ['ALL', 'INTRA', 'PERI'])
    labelf = get_param('label_file', 'E:/kunai/data/imaging/multi_modal_omics/label.csv')
    group_info = get_param('dataset_column', 'group')

    label_data = pd.read_csv(labelf)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
    label_data = label_data[['ID', task]].dropna()

    metrics_all = []
    for subset in ['train', 'test']:
        ALL_results = None
        for mn in model_names:
            r_path = f'results/{mn}_{bst_model}_{subset}.csv'
            if not os.path.exists(r_path):
                continue
            r = pd.read_csv(r_path)
            r.columns = ['ID', '-0', mn]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        if ALL_results is None:
            continue
        ALL_results = pd.merge(ALL_results, label_data, on='ID', how='inner').dropna(axis=1)
        avail_models = [mn for mn in model_names if mn in ALL_results.columns]

        gt = [np.array(ALL_results[task]) for _ in avail_models]
        preds = [np.array(ALL_results[mn]) for mn in avail_models]

        draw_roc(gt, preds, labels=avail_models, title=f"Signature AUC ({subset})")
        plt.savefig(f'img/signature_{subset}_auc.svg')
        plt.close()

        # DeLong matrix
        cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                if i <= j:
                    cm[i][j] = np.nan
                else:
                    cm[i][j] = delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=avail_models[1:], columns=avail_models[:-1])
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'DeLong p-values ({subset})')
        plt.savefig(f'img/signature_delong_{subset}.svg', bbox_inches='tight')
        plt.close()

        plot_DCA([ALL_results[mn] for mn in avail_models], ALL_results[task],
                 title=f'DCA ({subset})', labels=avail_models, y_min=-0.15)
        plt.savefig(f'img/signature_{subset}_dca.svg')
        plt.close()

        draw_calibration(pred_scores=preds, n_bins=5, y_test=gt, model_names=avail_models)
        plt.title(f'Calibration ({subset})')
        plt.savefig(f'img/signature_{subset}_cali.svg')
        plt.close()

        for mname, y, score in zip(avail_models, gt, preds):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metrics_all.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, f1, subset.title()))

    if metrics_all:
        metric_df = pd.DataFrame(metrics_all, columns=['Signature', 'Accuracy', 'AUC', '95% CI',
                                                        'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                                        'F1', 'Cohort'])
        metric_df.to_csv('results/signature_metrics.csv', index=False)
        print("Signature comparison complete.")
    return metrics_all

if __name__ == '__main__':
    run_signature_comparison()
