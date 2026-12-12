"""
Evaluation pipeline for sol13: Delta radiomics with clinical baseline, signature comparison,
algorithm comparison, and Nomogram.
"""

import os
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import utils as okcomp
from config import get_param  # unified config loader
from zkey_algo.custom.utils import print_join_info, map2numerical
from utils.comp1 import (
    normalize_df, merge_results, fillna, uni_multi_variable_analysis,
    draw_roc, draw_matrix, plot_DCA, draw_calibration, create_clf_model
)
from utils.delong import delong_roc_test
from utils.metrics import analysis_pred_binary, NRI, IDI
from utils.stats import clinic_stats
from utils import nomogram, stats
from sklearn.linear_model import LogisticRegression

plt.rcParams['figure.dpi'] = 300

# ===== Step 2: Clinical baseline statistical analysis =====

def run_clinical_baseline():
    task = get_param('task_column', 'label')
    p_value = get_param('p_value', 0.05)
    test_data = pd.read_csv(get_param('clinic_file', 'E:/kunai/data/clinical/clinical.csv'))
    test_data = test_data[[c for c in test_data.columns if c != task]]
    test_data['ID'] = test_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    group_info_df = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'))
    print_join_info(test_data, group_info_df)
    test_data = pd.merge(test_data, group_info_df, on='ID', how='inner')

    def map_cnames(x):
        x = re.split('[（|(]', x)[0]
        x = x.replace('-', '_').replace(' ', '_').replace('>', '').replace('/', '_')
        return x.strip()

    test_data.columns = list(map(map_cnames, test_data.columns))
    stats_columns = get_param('stats_columns', list(test_data.columns[1:-2]))
    test_data = test_data.copy()[['ID'] + stats_columns + ['group', 'label']]
    mapping_columns = get_param('mapping_columns', [c for c in test_data.columns[1:-2] if test_data[c].dtype == object])
    data, mapping = map2numerical(test_data, mapping_columns=mapping_columns)
    data = fillna(data, fill_mod='50%')

    continuous_columns = []
    for c in stats_columns:
        if len(np.unique(test_data[c])) > 5 or not np.int8 <= test_data[c].dtype <= np.int64:
            continuous_columns.append(c)
    continuous_columns = get_param('continuous_columns', continuous_columns)

    os.makedirs('data', exist_ok=True)
    data.to_csv('data/clinical.csv', index=False)

    stats_result = clinic_stats(data, stats_columns=stats_columns, label_column=task,
                                group_column='group', continuous_columns=continuous_columns,
                                pretty=True, verbose=True)
    stats_result.to_csv(f'data/stats_{task}.csv', index=False, encoding='utf_8_sig')

    uni_multi_variable_analysis(data[data['group'] == 'train'], stats_columns,
                                save_dir='img', p_value4multi=p_value, algo='logit')
    uni_v = pd.read_csv('img/multivariable_reg.csv')
    uni_v = uni_v[uni_v['p_value'] <= 0.05]
    sel_data = data[['ID'] + list(uni_v['feature_name']) + ['group', 'label']]
    sel_data.to_csv('data/clinic_sel.csv', index=False)
    return sel_data

# ===== Step 3: Clinical model =====

def run_clinical_model():
    labels = [get_param('task_column', None)]
    structured_data = pd.read_csv('data/clinic_sel.csv', header=0)
    ids = structured_data['ID']
    structured_data = structured_data.drop(['ID'], axis=1)

    train_data = structured_data[structured_data['group'] == 'train']
    train_ids = ids.loc[list(train_data.index)]
    train_data = train_data.reset_index(drop=True)
    y_data = train_data[labels]
    X_data = train_data.drop(labels + ['group'], axis=1)

    test_data = structured_data[structured_data['group'] != 'train']
    test_ids = ids.loc[list(test_data.index)]
    test_data = test_data.reset_index(drop=True)
    X_test_data = test_data.drop(labels + ['group'], axis=1)

    model_names_cfg = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])
    models_dict = create_clf_model(model_names_cfg)
    model_names = list(models_dict.keys())

    targets = []
    for l in labels:
        new_models = list(create_clf_model(model_names).values())
        for m in new_models:
            m.fit(X_data, y_data[l])
        targets.append(new_models)

    os.makedirs('results', exist_ok=True)
    for idx, label in enumerate(labels):
        for sm in model_names:
            sel_model_idx = model_names.index(sm)
            target = targets[idx][sel_model_idx]
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            y_train_pred = target.predict_proba(X_data)
            y_test_pred = target.predict_proba(X_test_data)
            columns = ['ID'] + [f"{label}-{i}" for i in range(y_test_pred.shape[1])]
            pd.DataFrame(np.concatenate([train_indexes, y_train_pred], axis=1),
                         columns=columns).to_csv(f'./results/Clinic_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, y_test_pred], axis=1),
                         columns=columns).to_csv(f'./results/Clinic_{sm}_test.csv', index=False)

# ===== Step 4.1: Signature comparison (Pre/Post/Delta) =====

def run_signature_comparison():
    model_names = get_param('compare_models', None)
    task = get_param('task_column', None)
    sel_m = get_param('sel_model', None)
    labelf = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    group_info = get_param('dataset_column', 'group')

    label_data_ = pd.read_csv(labelf)
    label_data_['ID'] = label_data_['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data_ = label_data_[['ID', group_info, task]].dropna(axis=0)
    label_data = label_data_

    hosmer = []
    youden = {}
    metric = []
    fig_size = (5, 4)

    for subset in get_param('subsets', ['train', 'test']):
        ALL_results = None
        for mn in model_names:
            r = pd.read_csv(f"./results/{mn}_{sel_m[mn]}_{'train' if subset == 'train' else 'test'}.csv")
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        Clinic = pd.read_csv('data/clinic_sel.csv')
        cnames = [c for c in Clinic.columns if c not in ['ID', 'group', 'label']]
        ALL_results = merge_results(ALL_results, Clinic[['ID'] + cnames],
                                    label_data[label_data['group'] == subset], label_col='ID')
        ALL_results = ALL_results.dropna(axis=1)

        gt = [np.array(ALL_results[task]) for _ in model_names]
        pred_scores_list = [np.array(ALL_results[d]) for d in model_names]
        okcomp.comp1.draw_roc(gt, pred_scores_list, labels=model_names,
                               title=f'Cohort {subset} ROC', auto_point=False)
        plt.savefig(f'img/sig_compare_{subset}_auc.svg')
        plt.show()

        for mname, y, score in zip(model_names, gt, pred_scores_list):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            youden[mname] = thres
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))

        # DeLong matrix
        cm = np.zeros((len(model_names), len(model_names)))
        for i, mni in enumerate(model_names):
            for j, mnj in enumerate(model_names):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=model_names[1:], columns=model_names[:-1])
        plt.figure(figsize=fig_size)
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} Delong')
        plt.savefig(f'img/sig_compare_delong_{subset}.svg', bbox_inches='tight')
        plt.show()

        # NRI
        cm_nri = np.zeros((len(model_names), len(model_names)))
        for i, mni in enumerate(model_names):
            for j, mnj in enumerate(model_names):
                cm_nri[i][j] = NRI(ALL_results[mni] > youden[mni], ALL_results[mnj] > youden[mnj], ALL_results[task])
        draw_matrix(pd.DataFrame(cm_nri, index=model_names, columns=model_names), annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} NRI')
        plt.savefig(f'img/sig_compare_NRI_{subset}.svg', bbox_inches='tight')
        plt.show()

        # DCA, Calibration
        plot_DCA([ALL_results[mn] for mn in model_names], ALL_results[task],
                 title=f'Cohort {subset} DCA', labels=model_names, y_min=-0.15)
        plt.savefig(f'img/sig_compare_{subset}_dca.svg')
        plt.show()

        draw_calibration(pred_scores=pred_scores_list, n_bins=5, y_test=gt, model_names=model_names)
        plt.title(f'Cohort {subset} Calibration')
        plt.savefig(f'img/sig_compare_{subset}_cali.svg')
        plt.show()

        hosmer.append([stats.hosmer_lemeshow_test(y_true, y_pred, bins=10)
                       for fn, y_true, y_pred in zip(model_names, gt, pred_scores_list)])

    m = pd.DataFrame(metric, index=None, columns=['Signature', 'Accuracy', 'AUC', '95% CI',
                                                   'Sensitivity', 'Specificity',
                                                   'PPV', 'NPV', 'Precision', 'Recall', 'F1',
                                                   'Threshold', 'Cohort'])
    m[['Signature', 'Accuracy', 'AUC', '95% CI', 'Sensitivity', 'Specificity',
       'PPV', 'NPV', 'Cohort']].to_csv('results/metrics.csv', index=False)
    return m

# ===== Step 4.2: Algorithm model comparison =====

def run_algorithm_comparison():
    model_names = get_param('compare_algos', None)
    task = get_param('task_column', None)
    labelf = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    group_info = get_param('dataset_column', 'group')

    label_data_ = pd.read_csv(labelf)
    assert sorted(get_param('subsets', None)) == sorted(list(set(label_data_['group']))), \
        "检查config.yaml的subsets设置"
    label_data_['ID'] = label_data_['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data = label_data_[['ID', group_info, task]].dropna(axis=0)

    hosmer = []
    youden = {}
    metric = []
    fig_size = (5, 4)

    for subset in get_param('subsets', ['train', 'test']):
        ALL_results = None
        for mn in model_names:
            r = pd.read_csv(f"./results/{mn}_{'train' if subset == 'train' else 'test'}.csv")
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        Clinic = pd.read_csv('data/clinic_sel.csv')
        cnames = [c for c in Clinic.columns if c not in ['ID', 'group', 'label']]
        ALL_results = merge_results(ALL_results, Clinic[['ID'] + cnames],
                                    label_data[label_data['group'] == subset], label_col='ID')
        ALL_results = ALL_results.dropna(axis=1)

        gt = [np.array(ALL_results[task]) for _ in model_names]
        pred_scores_list = [np.array(ALL_results[d]) for d in model_names]
        okcomp.comp1.draw_roc(gt, pred_scores_list, labels=model_names,
                               title=f'Cohort {subset} ROC', auto_point=False)
        plt.savefig(f'img/algo_compare_{subset}_auc.svg')
        plt.show()

        for mname, y, score in zip(model_names, gt, pred_scores_list):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            youden[mname] = thres
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))

        plot_DCA([ALL_results[mn] for mn in model_names], ALL_results[task],
                 title=f'Cohort {subset} DCA', labels=model_names, y_min=-0.15)
        plt.savefig(f'img/algo_compare_{subset}_dca.svg')
        plt.show()

        draw_calibration(pred_scores=pred_scores_list, n_bins=5, y_test=gt, model_names=model_names)
        plt.savefig(f'img/algo_compare_{subset}_cali.svg')
        plt.show()

        hosmer.append([stats.hosmer_lemeshow_test(y_true, y_pred, bins=10)
                       for fn, y_true, y_pred in zip(model_names, gt, pred_scores_list)])

# ===== Step 4.3: Summary + Clinic + Combined Nomogram =====

def run_summary_nomogram():
    """汇总 Clinic/PreRad/PostRad/DeltaRad + Combined(融合列线图) 的指标与图。

    产出：results/Nomo_{subset}.csv、img/nomogram.png、results/metrics.csv（含 Combined）。
    """
    task = get_param('task_column', 'label')
    sel_m = get_param('sel_model', {})
    labelf = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    group_info = get_param('dataset_column', 'group')
    summary_models = get_param('summary_models', ['Clinic', 'PreRad', 'PostRad', 'DeltaRad'])
    model_names = summary_models + ['Combined']

    label_data = pd.read_csv(labelf)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data = label_data[['ID', group_info, task]].dropna(axis=0)

    Clinic = pd.read_csv('data/clinic_sel.csv')
    cnames = [c for c in Clinic.columns if c not in ['ID', 'group', 'label']]

    metric = []
    youden = {}
    model = None

    for subset in get_param('subsets', ['train', 'val', 'test']):
        ALL_results = None
        for mn in summary_models:
            r = pd.read_csv(f"./results/{mn}_{sel_m[mn]}_{'train' if subset == 'train' else 'test'}.csv")
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        ALL_results = merge_results(ALL_results, Clinic[['ID'] + cnames],
                                    label_data[label_data[group_info] == subset], label_col='ID')
        ALL_results = ALL_results.dropna(axis=1)

        # Combined = LR(临床特征 + fusion_models 影像签名)
        data_x = ALL_results[cnames + get_param('fusion_models', ['PreRad', 'DeltaRad'])]
        data_y = ALL_results[task]
        if subset == 'train':
            model = LogisticRegression(random_state=0, max_iter=1000)
            model.fit(data_x, data_y)
        results = model.predict_proba(data_x)
        results = pd.DataFrame(results, index=ALL_results['ID'],
                               columns=[f'{task}-0', f'{task}-1']).reset_index()
        results.to_csv(f'./results/Nomo_{subset}.csv', index=False, header=True)

        Nomo = results[['ID', f'{task}-1']].rename(columns={f'{task}-1': 'Combined'})
        ALL_results = pd.merge(ALL_results, Nomo, on='ID', how='inner')

        gt = [np.array(ALL_results[task]) for _ in model_names]
        pred = [np.array(ALL_results[d]) for d in model_names]

        okcomp.comp1.draw_roc(gt, pred, labels=model_names, title=f'Cohort {subset} ROC', auto_point=False)
        plt.savefig(f'img/summary_{subset}_auc.svg')
        plt.show()

        for mname, y, score in zip(model_names, gt, pred):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            youden[mname] = thres
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))

        # DeLong
        cm = np.zeros((len(model_names), len(model_names)))
        for i, mni in enumerate(model_names):
            for j, mnj in enumerate(model_names):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=model_names[1:], columns=model_names[:-1])
        plt.figure(figsize=(5, 4))
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} Delong')
        plt.savefig(f'img/summary_{subset}_delong.svg', bbox_inches='tight')
        plt.show()

        # NRI
        cm_nri = np.zeros((len(model_names), len(model_names)))
        for i, mni in enumerate(model_names):
            for j, mnj in enumerate(model_names):
                cm_nri[i][j] = NRI(ALL_results[mni] > youden[mni], ALL_results[mnj] > youden[mnj], ALL_results[task])
        draw_matrix(pd.DataFrame(cm_nri, index=model_names, columns=model_names), annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} NRI')
        plt.savefig(f'img/summary_NRI_{subset}.svg', bbox_inches='tight')
        plt.show()

        # IDI
        cm_idi = np.zeros((len(model_names), len(model_names)))
        p_idi = np.zeros((len(model_names), len(model_names)))
        for i, mni in enumerate(model_names):
            for j, mnj in enumerate(model_names):
                cm_idi[i][j], p_idi[i][j] = IDI(ALL_results[mni], ALL_results[mnj], ALL_results[task], with_p=True)
        for d, n in zip([cm_idi, p_idi], ['IDI', 'IDI_pvalue']):
            draw_matrix(pd.DataFrame(d, index=model_names, columns=model_names), annot=True, cmap='jet_r', cbar=True)
            plt.title(f'Cohort {subset} {n}')
            plt.savefig(f'img/summary_{n}_{subset}.svg', bbox_inches='tight')
            plt.show()

        # DCA
        plot_DCA([ALL_results[mn] for mn in model_names], ALL_results[task],
                 title=f'Cohort {subset} DCA', labels=model_names, y_min=-0.15)
        plt.savefig(f'img/summary_{subset}_dca.svg')
        plt.show()

        # Calibration
        draw_calibration(pred_scores=pred, n_bins=5, y_test=gt, model_names=model_names)
        plt.title(f'Cohort {subset} Calibration')
        plt.savefig(f'img/summary_{subset}_cali.svg')
        plt.show()

        # Nomogram（仅 train）
        if subset == 'train':
            ALL_results = ALL_results.round(decimals=2)
            nomogram.risk_nomogram(ALL_results, result=task, save_name='img/nomogram.png',
                                   columns=list(data_x.columns), width=8000, height=5000)

    m = pd.DataFrame(metric, columns=['Signature', 'Accuracy', 'AUC', '95% CI',
                                      'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                      'Precision', 'Recall', 'F1', 'Threshold', 'Cohort'])
    m[['Signature', 'Accuracy', 'AUC', '95% CI', 'Sensitivity', 'Specificity',
       'PPV', 'NPV', 'Cohort']].to_csv('results/metrics.csv', index=False)
    return m

if __name__ == '__main__':
    run_clinical_baseline()
    run_clinical_model()
    run_signature_comparison()
    run_algorithm_comparison()
    run_summary_nomogram()
