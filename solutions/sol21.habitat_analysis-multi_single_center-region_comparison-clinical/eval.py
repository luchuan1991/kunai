"""
Evaluation pipeline for sol21: Habitat analysis — clinical baseline, clinical model,
signature comparison (ROC/DeLong/NRI/IDI/DCA/calibration), algorithm comparison, nomogram.
"""

import os
import re
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import utils as okcomp
from config import get_param  # unified config loader
from utils.comp1 import (
    draw_calibration,
    draw_matrix,
    fillna,
    merge_results,
    plot_DCA,
    uni_multi_variable_analysis,
)
from utils.delong import delong_roc_test
from utils.metrics import IDI, NRI, analysis_pred_binary
from utils.stats import clinic_stats

plt.rcParams['figure.dpi'] = 300
warnings.filterwarnings('ignore')

# ===== Step 4: Clinical baseline statistics and univariable/multivariable analysis =====

def run_clinical_baseline():
    """
    Load clinical data, compute descriptive statistics and uni/multi-variable analysis.
    Saves data/clinical.csv, data/stats_{task}.csv, data/statics.csv,
    img/univariable_reg.csv, img/multivariable_reg.csv, data/clinic_sel.csv,
    results/unimulti.csv.
    """
    from zkey_algo.custom.utils import map2numerical, print_join_info

    os.makedirs('data', exist_ok=True)
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    p_value = get_param('p_value', 0.05)
    group_info = get_param('dataset_column', 'group')
    clinic_file = get_param('clinic_file', 'E:/kunai/data/clinical/clinical.csv')
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    stats_columns_settings = get_param('stats_columns', None)
    continuous_columns_settings = get_param('continuous_columns', None)

    test_data = pd.read_csv(clinic_file)
    test_data = test_data[[c for c in test_data.columns if c != task]]
    test_data['ID'] = test_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)

    group_data = pd.read_csv(label_file)
    print_join_info(test_data, group_data)
    test_data = pd.merge(test_data, group_data, on='ID', how='inner')

    def map_cnames(x):
        x = re.split('[（|(]', x)[0]
        x = x.replace('-', '_').replace(' ', '_').replace('>', '').replace('/', '_')
        return x.strip()

    test_data.columns = list(map(map_cnames, test_data.columns))

    stats_columns = stats_columns_settings or list(test_data.columns[1:-2])
    test_data = test_data.copy()[['ID'] + stats_columns + [group_info, task]]

    mapping_columns = [c for c in test_data.columns[1:-2] if test_data[c].dtype == object]
    data, mapping = map2numerical(test_data, mapping_columns=mapping_columns)

    data = fillna(data, fill_mod='50%')
    continuous_columns = []
    for col in stats_columns:
        if len(np.unique(data[col])) > 5 or not (np.int8 <= data[col].dtype <= np.int64):
            continuous_columns.append(col)
    continuous_columns = continuous_columns_settings or continuous_columns

    data.to_csv('data/clinical.csv', index=False)

    pd.set_option('display.max_rows', None)
    stats_task = clinic_stats(data, stats_columns=stats_columns, label_column=task,
                               group_column=group_info, continuous_columns=continuous_columns,
                               pretty=True, verbose=False)
    stats_task.to_csv(f'data/stats_{task}.csv', index=False, encoding='utf_8_sig')

    stats_grp = clinic_stats(data, stats_columns=stats_columns, label_column=group_info,
                              group_column=None, continuous_columns=continuous_columns,
                              pretty=True, verbose=False)
    stats_grp.to_csv('data/statics.csv', index=False, encoding='utf_8_sig')

    uni_multi_variable_analysis(data[data[group_info] == 'train'], stats_columns,
                                 save_dir='img', p_value4multi=p_value, algo='logit')

    uni_v = pd.read_csv('img/multivariable_reg.csv')
    uni_v = uni_v[uni_v['p_value'] <= p_value]
    sel_data = data[['ID'] + list(uni_v['feature_name']) + [group_info, task]]
    sel_data.to_csv('data/clinic_sel.csv', index=False)

    uni = pd.read_csv('img/univariable_reg.csv')
    uni = uni[[c for c in uni.columns if ('OR' in c and 'Log' not in c) or c in ['feature_name', 'p_value']]]
    multi = pd.read_csv('img/multivariable_reg.csv')
    multi = multi[[c for c in uni.columns if ('OR' in c and 'Log' not in c) or c in ['feature_name', 'p_value']]]
    info = pd.merge(uni, multi, on='feature_name', how='left', suffixes=['_UNI', '_MULTI']).applymap(
        lambda x: '' if pd.isna(x) else x)
    info.to_csv('results/unimulti.csv', index=False)

    print("Clinical baseline statistics complete.")
    return sel_data


# ===== Step 5: Clinical ML model training =====

def run_clinical_model():
    """
    Train ML classifiers on selected clinical features from data/clinic_sel.csv.
    Saves results/Clinic_{model}_{train/test}.csv and img/Clinic_model_*.svg.
    """
    from sklearn.metrics import roc_auc_score

    os.makedirs('img', exist_ok=True)
    os.makedirs('models', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    labels = [task]

    structured_data = pd.read_csv('data/clinic_sel.csv', header=0)
    ids = structured_data['ID']
    structured_data = structured_data.drop(['ID'], axis=1)

    spearman_corr = structured_data[[c for c in structured_data.columns if c not in labels + [group_info]]].corr('spearman')
    plt.figure(figsize=(10.0, 8.0))
    draw_matrix(spearman_corr, annot=True, cmap='YlGnBu', cbar=False)
    plt.savefig('img/Clinic_feature_corr.svg', bbox_inches='tight')
    plt.close()

    train_data = structured_data[structured_data[group_info] == 'train']
    train_ids = ids[train_data.index]
    train_data = train_data.reset_index(drop=True)
    y_data = train_data[labels]
    X_data = train_data.drop(labels + [group_info], axis=1)

    test_data = structured_data[structured_data[group_info] != 'train']
    test_ids = ids[test_data.index]
    test_data = test_data.reset_index(drop=True)
    y_test_data = test_data[labels]
    X_test_data = test_data.drop(labels + [group_info], axis=1)

    model_names = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])
    models = okcomp.comp1.create_clf_model(model_names)
    model_names = list(models.keys())

    results_cv = okcomp.comp1.get_bst_split(X_data, y_data, models, test_size=0.2,
                                              metric_fn=roc_auc_score, n_trails=5,
                                              cv=True, random_state=0)
    trails, _ = zip(*results_cv['results'])
    cv_results = pd.DataFrame(trails, columns=model_names)
    sns.boxplot(data=cv_results)
    plt.ylabel('AUC %')
    plt.xlabel('Model Name')
    plt.savefig('img/Clinic_model_cv.svg', bbox_inches='tight')
    plt.close()

    targets = []
    for l in labels:
        new_models = list(okcomp.comp1.create_clf_model(model_names).values())
        for m in new_models:
            m.fit(X_data, y_data[l])
        targets.append(new_models)

    predictions = [[(m.predict(X_data), m.predict(X_test_data)) for m in t] for t in targets]
    pred_scores = [[(m.predict_proba(X_data), m.predict_proba(X_test_data)) for m in t] for t in targets]

    metric = []
    for label, prediction, scores in zip(labels, predictions, pred_scores):
        for mname, (train_pred, test_pred), (train_score, test_score) in zip(model_names, prediction, scores):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(
                y_data[label], train_score[:, 1])
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, f'{label}-train'))
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(
                y_test_data[label], test_score[:, 1])
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, f'{label}-test'))

    metric_df = pd.DataFrame(metric, columns=['model_name', 'Accuracy', 'AUC', '95% CI',
                                               'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                               'Precision', 'Recall', 'F1', 'Threshold', 'Task'])
    plt.subplot(211)
    sns.barplot(x='model_name', y='Accuracy', data=metric_df, hue='Task')
    plt.subplot(212)
    sns.lineplot(x='model_name', y='Accuracy', data=metric_df, hue='Task')
    plt.savefig('img/Clinic_model_acc.svg', bbox_inches='tight')
    plt.close()

    for sm in model_names:
        sel_idx = model_names.index(sm)
        plt.figure(figsize=(8, 8))
        for ps, label in zip(pred_scores, labels):
            okcomp.comp1.draw_roc(
                [np.array(y_data[label]), np.array(y_test_data[label])],
                ps[sel_idx], labels=['Train', 'Test'], title=f'Model: {sm}')
        plt.savefig(f'img/Clinic_model_{sm}_roc_label.svg', bbox_inches='tight')
        plt.close()

        for idx, label in enumerate(labels):
            cm = okcomp.comp1.calc_confusion_matrix(
                predictions[idx][sel_idx][1], y_test_data[label],
                class_mapping={1: '1', 0: '0'}, num_classes=2)
            plt.figure(figsize=(5, 4))
            plt.title(f'Clinic Model: {sm}')
            okcomp.comp1.draw_matrix(cm, norm=False, annot=True, cmap='Blues', fmt='.3g')
            plt.savefig(f'img/Clinic_model_{sm}_cm.svg', bbox_inches='tight')
            plt.close()

    for idx, label in enumerate(labels):
        for sm in model_names:
            sel_idx = model_names.index(sm)
            target = targets[idx][sel_idx]
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            y_train_scores = target.predict_proba(X_data)
            y_test_scores = target.predict_proba(X_test_data)
            columns = ['ID'] + [f'{label}-{i}' for i in range(y_test_scores.shape[1])]
            pd.DataFrame(np.concatenate([train_indexes, y_train_scores], axis=1), columns=columns).to_csv(
                f'results/Clinic_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, y_test_scores], axis=1), columns=columns).to_csv(
                f'results/Clinic_{sm}_test.csv', index=False)

    print("Clinical model training complete.")
    return metric_df


# ===== Step 6.1: Signature comparison (ROC, DeLong, NRI, IDI, DCA, Calibration) =====

def run_signature_comparison(model_names=None, bst_model=None):
    """
    Compare multiple radiomics/clinical signatures for all subsets.
    Reads results/{mn}_{sel_model[mn]}_{subset}.csv and merges with clinical data.
    Generates ROC, DeLong, NRI, IDI, DCA, Calibration, Hosmer-Lemeshow plots.
    Saves results/metrics.csv.
    """
    from utils.stats import hosmer_lemeshow_test

    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    subsets = get_param('subsets', ['train', 'test'])
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    model_names = model_names or get_param('compare_models', ['Intra'])
    sel_m = bst_model or get_param('sel_model', {})

    label_data_ = pd.read_csv(label_file)
    label_data_['ID'] = label_data_['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
    label_data_ = label_data_[['ID', group_info, task]].dropna()

    hosmer = []
    youden = {}
    metric = []
    fig_size = (5, 4)

    for subset in subsets:
        ALL_results = None
        for mn in model_names:
            sm = sel_m.get(mn, 'LR') if isinstance(sel_m, dict) else sel_m
            subset_key = 'train' if subset == 'train' else 'test'
            r = pd.read_csv(f'results/{mn}_{sm}_{subset_key}.csv')
            r = r.iloc[:, [0, -1]]  # 只保留 ID 与正类概率列
            r.columns = ['ID', mn]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        clinic = pd.read_csv('data/clinic_sel.csv')
        cnames = [c for c in clinic.columns if c not in ['ID', group_info, task]]
        ALL_results = merge_results(ALL_results, clinic[['ID'] + cnames],
                                    label_data_[label_data_[group_info] == subset], label_col='ID')
        ALL_results = ALL_results.dropna(axis=1)

        gt = [np.array(ALL_results[task]) for _ in model_names]
        preds = [np.array(ALL_results[mn]) for mn in model_names if mn in ALL_results.columns]
        avail_models = [mn for mn in model_names if mn in ALL_results.columns]

        # ROC
        okcomp.comp1.draw_roc(gt[:len(avail_models)], preds, labels=avail_models,
                               title=f'Cohort {subset} ROC', auto_point=False)
        plt.savefig(f'img/mc_{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(avail_models, gt, preds):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            youden[mname] = thres
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))

        # DeLong
        plt.figure(figsize=fig_size)
        cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=avail_models[1:], columns=avail_models[:-1])
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} DeLong')
        plt.savefig(f'img/mc_delong_each_cohort_{subset}.svg', bbox_inches='tight')
        plt.close()

        # NRI
        plt.figure(figsize=fig_size)
        nri_cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                nri_cm[i][j] = NRI(ALL_results[mni] > youden.get(mni, 0.5),
                                    ALL_results[mnj] > youden.get(mnj, 0.5),
                                    ALL_results[task])
        nri_df = pd.DataFrame(nri_cm, index=avail_models, columns=avail_models)
        draw_matrix(nri_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} NRI')
        plt.savefig(f'img/mc_NRI_each_cohort_{subset}.svg', bbox_inches='tight')
        plt.close()

        # IDI
        idi_cm = np.zeros((len(avail_models), len(avail_models)))
        idi_p = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                idi_cm[i][j], idi_p[i][j] = IDI(ALL_results[mni], ALL_results[mnj], ALL_results[task], with_p=True)
        for d, n in zip([idi_cm, idi_p], ['IDI', 'IDI pvalue']):
            plt.figure(figsize=fig_size)
            df = pd.DataFrame(d, index=avail_models, columns=avail_models)
            draw_matrix(df, annot=True, cmap='jet_r', cbar=True)
            plt.title(f'Cohort {subset} {n}')
            plt.savefig(f'img/mc_{n}_each_cohort_{subset}.svg', bbox_inches='tight')
            plt.close()

        # DCA
        plot_DCA([ALL_results[mn] for mn in avail_models], ALL_results[task],
                 title=f'Cohort {subset} DCA', labels=avail_models, y_min=-0.15)
        plt.savefig(f'img/mc_{subset}_dca.svg')
        plt.close()

        # Calibration
        draw_calibration(pred_scores=preds, n_bins=5, y_test=gt[:len(avail_models)],
                         model_names=avail_models)
        plt.title(f'Cohort {subset} Calibration')
        plt.savefig(f'img/mc_{subset}_cali.svg')
        plt.close()

        # Hosmer-Lemeshow
        hosmer.append([hosmer_lemeshow_test(y, score, bins=10)
                       for _, y, score in zip(avail_models, gt[:len(avail_models)], preds)])

    metric_df = pd.DataFrame(metric, columns=['Signature', 'Accuracy', 'AUC', '95% CI',
                                               'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                               'Precision', 'Recall', 'F1', 'Threshold', 'Cohort'])
    metric_df[['Signature', 'Accuracy', 'AUC', '95% CI', 'Sensitivity',
               'Specificity', 'PPV', 'NPV', 'Cohort']].to_csv('results/metrics.csv', index=False)
    print("Signature comparison complete.")
    return metric_df


# ===== Step 6.2: Algorithm model comparison =====

def run_algorithm_comparison(model_names=None):
    """
    Compare different algorithm results (e.g. compare_algos models) across subsets.
    Reads results/{mn}_{subset}.csv directly (no sel_model suffix).
    """
    from utils.stats import hosmer_lemeshow_test

    os.makedirs('img', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    subsets = get_param('subsets', ['train', 'test'])
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    model_names = model_names or get_param('compare_algos', [])

    label_data_ = pd.read_csv(label_file)
    label_data_['ID'] = label_data_['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
    label_data_ = label_data_[['ID', group_info, task]].dropna()

    hosmer = []
    youden = {}
    metric = []
    fig_size = (5, 4)

    for subset in subsets:
        ALL_results = None
        for mn in model_names:
            subset_key = 'train' if subset == 'train' else 'test'
            r = pd.read_csv(f'results/{mn}_{subset_key}.csv')
            r = r.iloc[:, [0, -1]]  # 只保留 ID 与正类概率列
            r.columns = ['ID', mn]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        clinic = pd.read_csv('data/clinic_sel.csv')
        cnames = [c for c in clinic.columns if c not in ['ID', group_info, task]]
        ALL_results = merge_results(ALL_results, clinic[['ID'] + cnames],
                                    label_data_[label_data_[group_info] == subset], label_col='ID')
        ALL_results = ALL_results.dropna(axis=1)
        avail_models = [mn for mn in model_names if mn in ALL_results.columns]

        gt = [np.array(ALL_results[task]) for _ in avail_models]
        preds = [np.array(ALL_results[mn]) for mn in avail_models]

        okcomp.comp1.draw_roc(gt, preds, labels=avail_models, title=f'Cohort {subset} ROC', auto_point=False)
        plt.savefig(f'img/mc_{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(avail_models, gt, preds):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            youden[mname] = thres
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))

        # DeLong, NRI, IDI, DCA, Calibration (same pattern as signature comparison)
        plt.figure(figsize=fig_size)
        cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=avail_models[1:], columns=avail_models[:-1])
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} DeLong')
        plt.savefig(f'img/mc_delong_each_cohort_{subset}.svg', bbox_inches='tight')
        plt.close()

        hosmer.append([hosmer_lemeshow_test(y, score, bins=10)
                       for _, y, score in zip(avail_models, gt, preds)])

    print("Algorithm comparison complete.")


# ===== Step 6.3: Nomogram with clinical + radiomics fusion =====

def run_nomogram_summary(model_names=None, bst_model=None):
    """
    Build nomogram combining radiomics and clinical signatures.
    Trains LogisticRegression on combined features and generates nomogram.
    Saves results/Nomo_{subset}.csv, results/metrics.csv, img/nomogram.png.
    """
    from sklearn.linear_model import LogisticRegression
    from utils import nomogram
    from utils.stats import hosmer_lemeshow_test

    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    subsets = get_param('subsets', ['train', 'test'])
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    summary_models = model_names or get_param('summary_models', [])
    all_model_names = summary_models + ['Combined']
    sel_m = bst_model or get_param('sel_model', {})
    fusion_models = get_param('fusion_models', [])

    label_data_ = pd.read_csv(label_file)
    label_data_['ID'] = label_data_['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
    label_data_ = label_data_[['ID', group_info, task]].dropna()

    hosmer = []
    youden = {}
    metric = []
    fig_size = (5, 4)
    model = None

    for subset in subsets:
        ALL_results = None
        for mn in summary_models:
            sm = sel_m.get(mn, 'LR') if isinstance(sel_m, dict) else sel_m
            subset_key = 'train' if subset == 'train' else 'test'
            r = pd.read_csv(f'results/{mn}_{sm}_{subset_key}.csv')
            r = r.iloc[:, [0, -1]]  # 只保留 ID 与正类概率列
            r.columns = ['ID', mn]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        clinic = pd.read_csv('data/clinic_sel.csv')
        cnames = [c for c in clinic.columns if c not in ['ID', group_info, task]]
        ALL_results = merge_results(ALL_results, clinic[['ID'] + cnames],
                                    label_data_[label_data_[group_info] == subset], label_col='ID')
        ALL_results = ALL_results.dropna(axis=1)

        # Train/apply nomogram LR model
        data_x = ALL_results[[c for c in cnames + fusion_models if c in ALL_results.columns]]
        data_y = ALL_results[task]
        if subset == 'train':
            model = LogisticRegression(random_state=0, penalty=None)
            model.fit(data_x, data_y)

        if model is not None:
            results = model.predict_proba(data_x)
            results_df = pd.DataFrame(results, index=ALL_results['ID'].values,
                                      columns=[f'{task}-0', f'{task}-1']).reset_index()
            results_df.columns = ['ID', f'{task}-0', f'{task}-1']
            results_df.to_csv(f'results/Nomo_{subset}.csv', index=False)

            Nomo_results = pd.read_csv(f'results/Nomo_{subset}.csv')
            Nomo_results.columns = ['ID', 'label-9', all_model_names[-1]]
            ALL_results = pd.merge(ALL_results, Nomo_results, on='ID', how='inner')

        avail_models = [mn for mn in all_model_names if mn in ALL_results.columns]
        gt = [np.array(ALL_results[task]) for _ in avail_models]
        preds = [np.array(ALL_results[mn]) for mn in avail_models]

        okcomp.comp1.draw_roc(gt, preds, labels=avail_models, title=f'Cohort {subset} ROC', auto_point=False)
        plt.savefig(f'img/{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(avail_models, gt, preds):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            youden[mname] = thres
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))

        # DeLong
        plt.figure(figsize=fig_size)
        cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=avail_models[1:], columns=avail_models[:-1])
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} DeLong')
        plt.savefig(f'img/{subset}_delong.svg', bbox_inches='tight')
        plt.close()

        # NRI
        plt.figure(figsize=fig_size)
        nri_cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                nri_cm[i][j] = NRI(ALL_results[mni] > youden.get(mni, 0.5),
                                    ALL_results[mnj] > youden.get(mnj, 0.5),
                                    ALL_results[task])
        nri_df = pd.DataFrame(nri_cm, index=avail_models, columns=avail_models)
        draw_matrix(nri_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} NRI')
        plt.savefig(f'img/NRI_each_cohort_{subset}.svg', bbox_inches='tight')
        plt.close()

        # IDI
        idi_cm = np.zeros((len(avail_models), len(avail_models)))
        idi_p = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                idi_cm[i][j], idi_p[i][j] = IDI(ALL_results[mni], ALL_results[mnj], ALL_results[task], with_p=True)
        for d, n in zip([idi_cm, idi_p], ['IDI', 'IDI pvalue']):
            plt.figure(figsize=fig_size)
            df = pd.DataFrame(d, index=avail_models, columns=avail_models)
            draw_matrix(df, annot=True, cmap='jet_r', cbar=True)
            plt.title(f'Cohort {subset} {n}')
            plt.savefig(f'img/{n}_each_cohort_{subset}.svg', bbox_inches='tight')
            plt.close()

        # DCA
        plot_DCA([ALL_results[mn] for mn in avail_models], ALL_results[task],
                 title=f'Cohort {subset} DCA', labels=avail_models, y_min=-0.15, remap=False)
        plt.savefig(f'img/{subset}_dca.svg')
        plt.close()

        # Calibration
        draw_calibration(pred_scores=preds, n_bins=5, remap=False,
                         y_test=gt, model_names=avail_models)
        plt.title(f'Cohort {subset} Calibration')
        plt.savefig(f'img/{subset}_cali.svg')
        plt.close()

        # Hosmer-Lemeshow + Nomogram on train set
        hosmer.append([hosmer_lemeshow_test(y, score, bins=10, remap=True)
                       for _, y, score in zip(avail_models, gt, preds)])

        if subset == 'train' and model is not None:
            ALL_results_rounded = ALL_results.round(decimals=2)
            nomogram.risk_nomogram(ALL_results_rounded, result=task, save_name='img/nomogram.png',
                                   columns=list(data_x.columns), width=8000, height=5000,
                                   x_range='0.05,0.15,0.25,0.35,0.5,0.65,0.75,0.85,0.95')

    metric_df = pd.DataFrame(metric, columns=['Signature', 'Accuracy', 'AUC', '95% CI',
                                               'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                               'Precision', 'Recall', 'F1', 'Threshold', 'Cohort'])
    metric_df[['Signature', 'Accuracy', 'AUC', '95% CI',
               'Sensitivity', 'Specificity', 'PPV', 'NPV', 'Cohort']].to_csv('results/metrics.csv', index=False)
    print("Nomogram summary complete.")
    return metric_df


if __name__ == '__main__':
    run_clinical_baseline()
    run_clinical_model()
    run_signature_comparison()
    run_algorithm_comparison()
    run_nomogram_summary()
