import numpy as np
import pandas as pd
from zkey_algo import get_param_in_cwd
from zkey_algo.custom.components.comp1 import normalize_df
from zkey_algo.custom.components.metrics import get_time_dependent_gt

event_col = get_param_in_cwd('event_col')
duration_col = get_param_in_cwd('duration_col')
model_names = [mn for mn in get_param_in_cwd('summary_models')]
joinit_info = pd.read_csv('results/joinit_info.csv', dtype={'ID':str})

joinit_info = normalize_df(joinit_info, not_norm=['ID', event_col, duration_col,'group'], method='minmax')
joinit_info

import matplotlib.pyplot as plt
from zkey_algo.custom.components.comp1 import draw_calibration, draw_roc, merge_results, plot_DCA
from zkey_algo.custom.components.metrics import analysis_pred_binary

metric = []
youden = {}
mall = []

for tname, time in get_param_in_cwd('time_settings').items():
    gts = []
    preds = []
    for subset in get_param_in_cwd('subsets'):
        data = joinit_info[joinit_info['group'] == subset]
        time_label_data = get_time_dependent_gt(data, time=time, event_col=event_col, duration_col=duration_col)
        if len(np.unique(time_label_data['label'])) == 1:
            continue
        time_label_data['ID'] = time_label_data['ID'].astype(str)
        ALL_results = merge_results(data, time_label_data)
        ALL_results = ALL_results.drop_duplicates('ID')
        print(tname, subset, ALL_results.shape)
        ALL_results.to_csv(f'results/time_roc_{tname}_{subset}.csv', index=False)
        gt = [1-np.array(ALL_results['label']) for _ in model_names]
        pred_train = [np.array(ALL_results[d]) for d in model_names]
        gts.extend(gt)
        preds.extend(pred_train)
        draw_roc(gt, pred_train, labels=model_names, title=f'Cohort {subset} {tname} ROC')
        plt.savefig(f'img/{tname}_{subset}_auc.svg')
        plt.show()

        plot_DCA(pred_train, gt[0], title=f'Cohort {subset} {tname} DCA', labels=model_names, y_min=-0.15, remap=True)
        plt.savefig(f'img/{tname}_{subset}_dca.svg')
        plt.show()

        draw_calibration(pred_scores=pred_train, n_bins=5, remap=True, y_test=gt, model_names=model_names)
        plt.title(f"Cohort {subset} {tname} Calibration")
        plt.savefig(f'img/{tname}_{subset}_cali.svg')
        plt.show()
        for mname, y, score in zip(model_names, gt, pred_train):
            # 计算验证集指标
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, tname, f"{subset[0].upper() + subset[1:]}"))
            youden[mname] = thres


time_metrics = pd.DataFrame(metric, index=None, columns=['Signature', 'Accuracy', 'AUC', '95% CI', 'Sensitivity', 'Specificity',
                                                         'PPV', 'NPV', 'Survival', 'Cohort'])
time_metrics.to_csv('results/time_dependent_metrics.csv', index=False)
time_metrics


