"""
Evaluation pipeline for sol18: Clinical baseline + ML model + signature comparison + nomogram.
"""

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import utils as okcomp
from config import get_param  # unified config loader
from utils.metrics import analysis_pred_binary
from utils.delong import delong_roc_test
from utils.comp1 import (
    draw_roc, plot_DCA, draw_calibration, draw_matrix, fillna,
    uni_multi_variable_analysis
)

plt.rcParams['figure.dpi'] = 300

# ===== Step 4: Clinical baseline statistics and logistic regression =====

def run_clinical_baseline():
    """Load clinical data, run descriptive stats and uni/multivariable analysis."""
    from zkey_algo.custom.utils import print_join_info, map2numerical
    from utils.stats import clinic_stats
    import re

    os.makedirs('data', exist_ok=True)
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    p_value = get_param('p_value', 0.05)
    clinical_file = get_param('clinic_file', 'E:/kunai/data/clinical/clinical.csv')
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    def map_cnames(x):
        x = re.split(r'[（|(]', x)[0]
        return x.replace('-', '_').replace(' ', '_').replace('>', '').replace('/', '_').strip()

    test_data = pd.read_csv(clinical_file)
    test_data = test_data[[c for c in test_data.columns if c != task]]
    test_data['ID'] = test_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)

    group_info = pd.read_csv(label_file)
    print_join_info(test_data, group_info)
    test_data = pd.merge(test_data, group_info, on='ID', how='inner')
    test_data.columns = list(map(map_cnames, test_data.columns))

    stats_columns = get_param('stats_columns', list(test_data.columns[1:-2]))
    test_data = test_data[['ID'] + stats_columns + ['group', task]]

    mapping_columns = get_param('mapping_columns', [c for c in test_data.columns[1:-2] if test_data[c].dtype == object])
    data, mapping = map2numerical(test_data, mapping_columns=mapping_columns)
    data = fillna(data, fill_mod='50%')
    data.to_csv('data/clinical.csv', index=False)

    continuous_columns = get_param('continuous_columns', [c for c in stats_columns if len(np.unique(test_data[c].dropna())) > 5 or test_data[c].dtype == float])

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
    print("Clinical baseline analysis complete.")

# ===== Step 5: Clinical ML model training =====

def run_clinical_model():
    """Train ML models on selected clinical features, save predictions."""
    import joblib

    os.makedirs('results', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    task = get_param('task_column', 'label')
    labels = [task]
    data = pd.read_csv('data/clinic_sel.csv')
    ids = data['ID']
    data = data.drop(['ID'], axis=1)

    train_data = data[data['group'] == 'train']
    train_ids = ids.loc[list(train_data.index)]
    train_data = train_data.reset_index(drop=True)
    y_data = train_data[labels]
    X_data = train_data.drop(labels + ['group'], axis=1)

    test_data = data[data['group'] != 'train']
    test_ids = ids.loc[list(test_data.index)]
    test_data = test_data.reset_index(drop=True)
    y_test_data = test_data[labels]
    X_test_data = test_data.drop(labels + ['group'], axis=1)

    model_names = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])
    targets = []
    for l in labels:
        new_models = list(okcomp.comp1.create_clf_model_none_overfit(model_names).values())
        for mn, m in zip(model_names, new_models):
            m.fit(X_data, y_data[l])
            joblib.dump(m, f'models/Clinic_{mn}_{l}.pkl')
        targets.append(new_models)

    pred_scores = [[(m.predict_proba(X_data), m.predict_proba(X_test_data)) for m in t] for t in targets]
    for idx, label in enumerate(labels):
        for sm, (train_score, test_score) in zip(model_names, pred_scores[idx]):
            columns = ['ID'] + [f"{label}-{i}" for i in range(test_score.shape[1])]
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            pd.DataFrame(np.concatenate([train_indexes, train_score], axis=1), columns=columns).to_csv(
                f'results/Clinic_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, test_score], axis=1), columns=columns).to_csv(
                f'results/Clinic_{sm}_test.csv', index=False)
    print("Clinical model complete.")

# ===== Step 6.1: Signature comparison (ROC, DeLong, DCA, Calibration) =====

def run_signature_comparison(model_names=None, bst_model=None):
    """Compare radiomics signatures with ROC, DeLong, DCA, calibration plots."""
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    bst_model = bst_model or get_param('sel_model', 'LR')
    model_names = model_names or get_param('compare_models', ['IntraPeri', 'INTRA', 'PERI', 'Clinic'])
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    label_data = pd.read_csv(label_file)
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
            r = r[['ID', mn]]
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

        cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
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

# ===== Step 6.2: Algorithm comparison =====

def run_algorithm_comparison(task_type=None):
    """Compare ML algorithms for a given task type with ROC/DeLong/DCA."""
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    task_type = task_type or get_param('compare_task_type', 'IntraPeri')
    model_names = get_param('compare_algos', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    label_data = pd.read_csv(label_file)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
    label_data = label_data[['ID', task]].dropna()

    metrics_all = []
    for subset in ['train', 'test']:
        ALL_results = None
        for mn in model_names:
            r_path = f'results/{task_type}_{mn}_{subset}.csv'
            if not os.path.exists(r_path):
                continue
            r = pd.read_csv(r_path)
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')
        if ALL_results is None:
            continue
        ALL_results = pd.merge(ALL_results, label_data, on='ID', how='inner').dropna(axis=1)
        avail_models = [mn for mn in model_names if mn in ALL_results.columns]

        gt = [np.array(ALL_results[task]) for _ in avail_models]
        preds = [np.array(ALL_results[mn]) for mn in avail_models]

        draw_roc(gt, preds, labels=avail_models, title=f"{task_type} Algorithm AUC ({subset})")
        plt.savefig(f'img/algo_{task_type}_{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(avail_models, gt, preds):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metrics_all.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, f1, subset.title()))

    if metrics_all:
        pd.DataFrame(metrics_all, columns=['Algorithm', 'Accuracy', 'AUC', '95% CI',
                                           'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                           'F1', 'Cohort']).to_csv(
            f'results/algo_metrics_{task_type}.csv', index=False)
    print(f"Algorithm comparison ({task_type}) complete.")

# ===== Step 6.3: Nomogram =====

def run_nomogram_summary(bst_model=None):
    """Build and evaluate nomogram combining radiomics + clinical signatures."""
    from utils import nomogram
    from sklearn.linear_model import LogisticRegression

    os.makedirs('results', exist_ok=True)
    task = get_param('task_column', 'label')
    bst_model = bst_model or get_param('sel_model', 'LR')
    sig_names = get_param('fusion_models', ['IntraPeri', 'INTRA', 'PERI', 'Clinic'])
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    label_data = pd.read_csv(label_file)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
    label_data = label_data[['ID', task]].dropna()

    clinic_df = pd.read_csv('data/clinic_sel.csv')
    clinic_cols = [c for c in clinic_df.columns if c not in [task, 'group']]
    clinic_df = clinic_df[clinic_cols]

    nomo_model = None
    for subset in ['train', 'test']:
        ALL_results = None
        for mn in sig_names[:-1]:
            r_path = f'results/{mn}_{bst_model}_{subset}.csv'
            if not os.path.exists(r_path):
                continue
            r = pd.read_csv(r_path)
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')
        if ALL_results is None:
            continue
        ALL_results = pd.merge(ALL_results, label_data, on='ID', how='inner')
        ALL_results = pd.merge(ALL_results, clinic_df, on='ID', how='inner').dropna(axis=1)

        feature_cols = [mn for mn in sig_names[:-1] if mn in ALL_results.columns] + list(clinic_df.columns[1:])
        data_x = ALL_results[feature_cols]
        data_y = ALL_results[task]

        if subset == 'train':
            nomo_model = LogisticRegression(random_state=0)
            nomo_model.fit(data_x, data_y)
            nomogram.risk_nomogram(ALL_results, result=task, columns=feature_cols,
                                   width=8000, height=5000, x_range='0.01,0.25,0.5,0.75,0.99')

        if nomo_model:
            proba = nomo_model.predict_proba(data_x)
            pd.DataFrame(proba, index=ALL_results['ID'],
                         columns=[f'{task}-0', f'{task}-1']).reset_index().to_csv(
                f'results/Nomo_{subset}.csv', index=False)
    print("Nomogram summary complete.")

if __name__ == '__main__':
    run_clinical_baseline()
    run_clinical_model()
    run_signature_comparison()
    run_algorithm_comparison()
    run_nomogram_summary()
