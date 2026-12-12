"""
eval.py — sol34 eval 模式：临床基线 + 签名对比 + 算法对比 + Nomogram 融合。

- run_clinical_baseline()      临床描述统计 + 单/多因素回归
- run_signature_comparison()   compare_models（Text/Habitat/DL2D/ZkeyNet，各用 sel_model 指定算法）
- run_algorithm_comparison()   compare_algos（签名_算法 组合）
- run_nomogram_summary()       summary_models（多签名 + 临床 → Combined，LR 融合）
"""
import os

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from config import get_param
from utils.metrics import analysis_pred_binary
from utils.delong import delong_roc_test
from utils.comp1 import (
    draw_roc, plot_DCA, draw_calibration, draw_matrix, fillna,
    uni_multi_variable_analysis,
)

plt.rcParams['figure.dpi'] = 120
SUBSETS = ['train', 'test']


def _load_label():
    task = get_param('task_column', 'label')
    labelf = get_param('label_file', 'split_info/label-RND-0.csv')
    label_data = pd.read_csv(labelf, dtype={'ID': str})
    label_data['ID'] = label_data['ID'].astype(str).map(
        lambda x: x if x.endswith(('.nii.gz', '.nii')) else f"{x}.nii.gz")
    return label_data[['ID', task]].dropna()


# --------------------------------------------------------------------------- #
# 1. 临床基线
# --------------------------------------------------------------------------- #
def run_clinical_baseline():
    from zkey_algo.custom.utils import print_join_info, map2numerical
    from utils.stats import clinic_stats
    import re

    os.makedirs('data', exist_ok=True)
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    p_value = float(get_param('p_value', 0.05))
    clinical_file = get_param('clinic_file', 'E:/kunai/data/imaging/CT/clinical.csv')
    label_file = get_param('label_file', 'split_info/label-RND-0.csv')

    def map_cnames(x):
        x = re.split(r'[（|(]', x)[0]
        return x.replace('-', '_').replace(' ', '_').replace('>', '').replace('/', '_').strip()

    test_data = pd.read_csv(clinical_file, dtype={'ID': str})
    test_data = test_data[[c for c in test_data.columns if c != task]]
    test_data['ID'] = test_data['ID'].astype(str).map(
        lambda x: x if x.endswith(('.nii.gz', '.nii')) else f"{x}.nii.gz")

    group_info = pd.read_csv(label_file, dtype={'ID': str})
    print_join_info(test_data, group_info)
    test_data = pd.merge(test_data, group_info, on='ID', how='inner')
    test_data.columns = list(map(map_cnames, test_data.columns))

    stats_columns = get_param('stats_columns', list(test_data.columns[1:-2]))
    test_data = test_data[['ID'] + stats_columns + ['group', task]]

    mapping_columns = [c for c in test_data.columns[1:-2] if test_data[c].dtype == object]
    data, mapping = map2numerical(test_data, mapping_columns=mapping_columns)
    data = fillna(data, fill_mod='50%')
    data.to_csv('data/clinical.csv', index=False)

    continuous_columns = [c for c in stats_columns
                          if len(np.unique(test_data[c].dropna())) > 5 or test_data[c].dtype == float]

    pd.set_option('display.max_rows', None)
    stats = clinic_stats(data, stats_columns=stats_columns, label_column=task,
                         group_column='group', continuous_columns=continuous_columns,
                         pretty=True, verbose=True)
    stats.to_csv(f'data/stats_{task}.csv', index=False, encoding='utf_8_sig')

    stats2 = clinic_stats(data, stats_columns=stats_columns, label_column='group',
                          group_column=None, continuous_columns=continuous_columns,
                          pretty=True, verbose=False)
    stats2.to_csv('data/statics.csv', index=False, encoding='utf_8_sig')

    uni_multi_variable_analysis(data[data['group'] == 'train'], stats_columns,
                                save_dir='img', p_value4multi=p_value, algo='logit')
    uni_v = pd.read_csv('img/multivariable_reg.csv')
    uni_v = uni_v[uni_v['p_value'] <= 0.05]
    sel_data = data[['ID'] + list(uni_v['feature_name']) + ['group', task]]
    sel_data.to_csv('data/clinic_sel.csv', index=False)

    uni = pd.read_csv('img/univariable_reg.csv')
    uni_cols = [c for c in uni.columns if ('OR' in c and 'Log' not in c) or c in ['feature_name', 'p_value']]
    uni = uni[uni_cols]
    multi = pd.read_csv('img/multivariable_reg.csv')[uni_cols]
    info = pd.merge(uni, multi, on='feature_name', how='left', suffixes=['_UNI', '_MULTI'])
    info = info.applymap(lambda x: '' if pd.isna(x) else x)
    info.to_csv('results/unimulti.csv', index=False)
    print("临床基线分析完成。")


# --------------------------------------------------------------------------- #
# 2. 签名对比
# --------------------------------------------------------------------------- #
def run_signature_comparison():
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    model_names = list(get_param('compare_models', ['Text', 'Habitat', 'DL2D', 'ZkeyNet']))
    sel_model = get_param('sel_model', {})
    label_data = _load_label()

    metrics_all = []
    for subset in SUBSETS:
        ALL_results = None
        for mn in model_names:
            algo = sel_model.get(mn, 'LR')
            r_path = f'results/{mn}_{algo}_{subset}.csv'
            if not os.path.exists(r_path):
                continue
            r = pd.read_csv(r_path)
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')
        if ALL_results is None:
            continue
        ALL_results = pd.merge(ALL_results, label_data, on='ID', how='inner').dropna(axis=1)
        avail = [mn for mn in model_names if mn in ALL_results.columns]

        gt = [np.array(ALL_results[task]) for _ in avail]
        preds = [np.array(ALL_results[mn]) for mn in avail]

        draw_roc(gt, preds, labels=avail, title=f"Signature AUC ({subset})")
        plt.savefig(f'img/signature_{subset}_auc.svg')
        plt.close()

        cm = np.zeros((len(avail), len(avail)))
        for i, mni in enumerate(avail):
            for j, mnj in enumerate(avail):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=avail[1:], columns=avail[:-1])
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'DeLong p-values ({subset})')
        plt.savefig(f'img/signature_delong_{subset}.svg', bbox_inches='tight')
        plt.close()

        plot_DCA([ALL_results[mn] for mn in avail], ALL_results[task],
                 title=f'DCA ({subset})', labels=avail, y_min=-0.15)
        plt.savefig(f'img/signature_{subset}_dca.svg')
        plt.close()

        draw_calibration(pred_scores=preds, n_bins=5, y_test=gt, model_names=avail)
        plt.title(f'Calibration ({subset})')
        plt.savefig(f'img/signature_{subset}_cali.svg')
        plt.close()

        for mname, y, score in zip(avail, gt, preds):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metrics_all.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, f1, subset.title()))

    if metrics_all:
        pd.DataFrame(metrics_all, columns=['Signature', 'Accuracy', 'AUC', '95% CI',
                                           'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                           'F1', 'Cohort']).to_csv('results/signature_metrics.csv', index=False)
    print("签名对比完成。")


# --------------------------------------------------------------------------- #
# 3. 算法对比
# --------------------------------------------------------------------------- #
def run_algorithm_comparison():
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    model_names = list(get_param('compare_algos', ['Text_ExtraTrees', 'Habitat_RandomForest',
                                                   'DL2D_LR', 'Clinic_GradientBoosting']))
    label_data = _load_label()

    metrics_all = []
    for subset in SUBSETS:
        ALL_results = None
        for mn in model_names:
            r_path = f'results/{mn}_{subset}.csv'
            if not os.path.exists(r_path):
                continue
            r = pd.read_csv(r_path)
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')
        if ALL_results is None:
            continue
        ALL_results = pd.merge(ALL_results, label_data, on='ID', how='inner').dropna(axis=1)
        avail = [mn for mn in model_names if mn in ALL_results.columns]

        gt = [np.array(ALL_results[task]) for _ in avail]
        preds = [np.array(ALL_results[mn]) for mn in avail]

        draw_roc(gt, preds, labels=avail, title=f"Algorithm AUC ({subset})")
        plt.savefig(f'img/algo_{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(avail, gt, preds):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metrics_all.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, f1, subset.title()))

    if metrics_all:
        pd.DataFrame(metrics_all, columns=['Algorithm', 'Accuracy', 'AUC', '95% CI',
                                           'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                           'F1', 'Cohort']).to_csv('results/algo_metrics.csv', index=False)
    print("算法对比完成。")


# --------------------------------------------------------------------------- #
# 4. Nomogram 融合
# --------------------------------------------------------------------------- #
def run_nomogram_summary():
    from utils import nomogram
    from sklearn.linear_model import LogisticRegression

    os.makedirs('results', exist_ok=True)
    task = get_param('task_column', 'label')
    summary = list(get_param('summary_models', ['Clinic', 'Text', 'Habitat', 'DL2D', 'ZkeyNet', 'Combined']))
    sel_model = get_param('sel_model', {})
    sig_names = [mn for mn in summary if mn not in ('Clinic', 'Combined')]
    label_data = _load_label()

    nomo_model = None
    for subset in SUBSETS:
        ALL_results = None
        for mn in sig_names:
            algo = sel_model.get(mn, 'LR')
            r_path = f'results/{mn}_{algo}_{subset}.csv'
            if not os.path.exists(r_path):
                continue
            r = pd.read_csv(r_path)
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')
        if ALL_results is None:
            continue
        ALL_results = pd.merge(ALL_results, label_data, on='ID', how='inner').dropna(axis=1)

        feature_cols = [mn for mn in sig_names if mn in ALL_results.columns]
        data_x = ALL_results[feature_cols]
        data_y = ALL_results[task]

        if subset == 'train':
            nomo_model = LogisticRegression(penalty=None, random_state=0, max_iter=1000)
            nomo_model.fit(data_x, data_y)
            nomogram.risk_nomogram(ALL_results, result=task, columns=feature_cols,
                                   width=8000, height=3000, x_range='0.01,0.25,0.5,0.75,0.99',
                                   save_name='img/nomogram.png')

        if nomo_model is not None:
            proba = nomo_model.predict_proba(data_x)
            pd.DataFrame(proba, index=ALL_results['ID'],
                         columns=[f'{task}-0', f'{task}-1']).reset_index().to_csv(
                f'results/Nomo_{subset}.csv', index=False)
    print("Nomogram 融合完成。")


def run(config_path="config.yaml"):
    run_clinical_baseline()
    run_signature_comparison()
    run_algorithm_comparison()
    run_nomogram_summary()


if __name__ == '__main__':
    run()
