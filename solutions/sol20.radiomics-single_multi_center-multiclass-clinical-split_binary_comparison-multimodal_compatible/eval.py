"""
Evaluation pipeline for sol20: Multi-class radiomics + clinical baseline + one-vs-others binary comparison.
"""

import os
import re
import warnings

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import utils as okcomp
from config import get_param  # unified config loader
from utils.comp1 import (
    draw_calibration,
    draw_matrix,
    draw_roc,
    fillna,
    get_binary_gt,
    get_binary_prediction,
    plot_DCA,
    plot_feature_importance,
    smote_resample,
)
from utils.delong import delong_roc_test
from utils.metrics import IDI, NRI, analysis_pred_binary
from utils.stats import clinic_stats

plt.rcParams['figure.dpi'] = 300
warnings.filterwarnings('ignore')

# ===== Step 2.1: Clinical baseline statistics =====

def run_clinical_baseline():
    """Load clinical data, run descriptive stats and group comparison; save data/clinical.csv."""
    from zkey_algo.custom.utils import map2numerical, print_join_info

    os.makedirs('data', exist_ok=True)
    os.makedirs('img', exist_ok=True)

    task = get_param('task_column', 'label')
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

    stats_columns = [c for c in (stats_columns_settings or list(test_data.columns[1:-2])) if c != 'Subgroup']
    test_data = test_data.copy()[['ID'] + stats_columns + [group_info, task]]

    mapping_columns = [c for c in test_data.columns[1:-2] if test_data[c].dtype == object]
    data, mapping = map2numerical(test_data, mapping_columns=mapping_columns)

    test_data = fillna(test_data, fill_mod='50%')
    continuous_columns = []
    for col in test_data.columns:
        if test_data[col].apply(lambda x: x.is_integer() if isinstance(x, float) else False).all():
            test_data[col] = test_data[col].astype(int)
    for c in stats_columns:
        if len(np.unique(test_data[c])) > 5 or not (np.int8 <= test_data[c].dtype <= np.int64):
            continuous_columns.append(c)
    continuous_columns = continuous_columns_settings or continuous_columns

    data = test_data
    data.to_csv('data/clinical.csv', index=False)

    pd.set_option('display.max_rows', None)
    stats_all = clinic_stats(data, stats_columns=stats_columns, label_column=task,
                             group_column=group_info, continuous_columns=continuous_columns,
                             pretty=True, verbose=True)
    stats_all.to_csv('data/statics_all.csv', index=False, encoding='utf_8_sig')

    stats_grp = clinic_stats(data, stats_columns=stats_columns, label_column=group_info,
                             group_column=None, continuous_columns=continuous_columns,
                             pretty=True, verbose=True)
    stats_grp.to_csv('data/statics.csv', index=False, encoding='utf_8_sig')

    print("Clinical baseline statistics complete.")
    return data


# ===== Step 2.2: Clinical ML model training and multi-class evaluation =====

def run_clinical_model():
    """Train ML classifiers on clinical features; save per-class ROC and confusion matrix."""
    from lightgbm import LGBMClassifier
    from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
    from sklearn.metrics import accuracy_score
    from xgboost import XGBClassifier

    os.makedirs('img', exist_ok=True)
    os.makedirs('models', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    task_type = 'Clinical'
    labels = [task]
    data_file = 'data/clinical.csv'

    structured_data = pd.read_csv(data_file, header=0)
    ids = structured_data['ID']
    structured_data = structured_data.drop(['ID'], axis=1)
    sel_data = structured_data

    spearman_corr = sel_data[sel_data[group_info] == 'train'][[c for c in sel_data.columns if c not in labels + [group_info]]].corr('spearman')
    plt.figure(figsize=(10.0, 10.0))
    draw_matrix(spearman_corr, annot=True, cmap='YlGnBu', cbar=False,
                col_map={'label': 'label'})
    plt.savefig(f'img/{task_type}_feature_corr.svg', bbox_inches='tight')
    plt.close()

    train_data = sel_data[sel_data[group_info] == 'train']
    train_ids = ids[train_data.index]
    train_data = train_data.reset_index(drop=True)
    y_data = train_data[labels]
    X_data = train_data.drop(labels + [group_info], axis=1)

    test_data = sel_data[sel_data[group_info] != 'train']
    test_ids = ids[test_data.index]
    test_data = test_data.reset_index(drop=True)
    y_test_data = test_data[labels]
    X_test_data = test_data.drop(labels + [group_info], axis=1)

    y_all_data = sel_data[labels]

    model_names = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])
    models = okcomp.comp1.create_clf_model(model_names)
    model_names = list(models.keys())

    results_cv = okcomp.comp1.get_bst_split(X_data, y_data, models, test_size=0.2,
                                             metric_fn=accuracy_score, n_trails=5,
                                             cv=True, random_state=0)
    trails, _ = zip(*results_cv['results'])
    cv_results = pd.DataFrame(trails, columns=model_names)
    sns.boxplot(data=cv_results)
    plt.ylabel('Accuracy')
    plt.xlabel('Model Name')
    plt.savefig(f'img/{task_type}_model_cv.svg', bbox_inches='tight')
    plt.close()

    targets = []
    for l in labels:
        new_models = okcomp.comp1.create_clf_model(model_names)
        new_models['RandomForest'] = RandomForestClassifier(n_estimators=100, min_samples_split=3, random_state=0)
        new_models['XGBoost'] = XGBClassifier(n_estimators=100, objective='binary:logistic',
                                               use_label_encoder=False, eval_metric='error')
        new_models['LightGBM'] = LGBMClassifier(n_estimators=100)
        new_models['ExtraTrees'] = ExtraTreesClassifier(n_estimators=100, min_samples_split=3, random_state=0)
        model_names = list(new_models.keys())
        new_models = list(new_models.values())
        for mn, m in zip(model_names, new_models):
            X_tr, y_tr = X_data, y_data[l]
            if get_param('use_smote', False):
                X_tr, y_tr = smote_resample(X_data, y_data[l])
            m.fit(X_tr, y_tr)
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
            plot_feature_importance(m, X_data.columns, save_dir='img', prefix=f'{task_type}_')
        targets.append(new_models)

    n_classes = len(np.unique(y_all_data))
    class_mapping = get_param('label_mapping', {i: f'label-{i}' for i in range(n_classes)})

    predictions = [[(m.predict(X_data), m.predict(X_test_data)) for m in t] for t in targets]
    pred_scores = [[(m.predict_proba(X_data), m.predict_proba(X_test_data)) for m in t] for t in targets]

    metric = []
    for label, prediction, scores in zip(labels, predictions, pred_scores):
        for mname, (train_pred, test_pred), _ in zip(model_names, prediction, scores):
            metric.append((mname, accuracy_score(y_data[label], train_pred), f'{label}-train'))
            metric.append((mname, accuracy_score(y_test_data[label], test_pred), f'{label}-test'))
    metric_df = pd.DataFrame(metric, columns=['model_name', 'Accuracy', 'Task'])
    plt.subplot(211)
    sns.barplot(x='model_name', y='Accuracy', data=metric_df, hue='Task')
    plt.subplot(212)
    sns.lineplot(x='model_name', y='Accuracy', data=metric_df, hue='Task')
    plt.savefig(f'img/{task_type}_model_acc.svg', bbox_inches='tight')
    plt.close()

    metric_results = []
    for subset_name, X_sel, y_sel in [('Train', X_data, y_data), ('Test', X_test_data, y_test_data)]:
        for sm in model_names:
            sel_idx = model_names.index(sm)
            plt.figure(figsize=(8, 8))
            for ps, label in zip(pred_scores, labels):
                r = okcomp.comp1.draw_roc_per_class(
                    np.array(y_sel[label]), ps[sel_idx][0 if subset_name == 'Train' else 1],
                    n_classes=n_classes, subset=subset_name, include_spec_class=True,
                    title=f'Cohort {subset_name} Model: {sm}', mapping=class_mapping)
                r['Model'] = sm
                metric_results.append(r)
            plt.savefig(f'img/{task_type}_model_{sm}_{subset_name.lower()}_roc.svg', bbox_inches='tight')
            plt.close()

            for idx, label in enumerate(labels):
                p_ = predictions[idx][sel_idx][0 if subset_name == 'Train' else 1]
                y_true = y_data[label] if subset_name == 'Train' else y_test_data[label]
                cm = okcomp.comp1.calc_confusion_matrix(p_, y_true, class_mapping=class_mapping, num_classes=n_classes)
                plt.figure(figsize=(5, 4))
                plt.title(f'Cohort {subset_name} Model: {sm}')
                okcomp.comp1.draw_matrix(cm, norm=False, annot=True, cmap='Blues', fmt='.0f')
                plt.savefig(f'img/{task_type}_model_{sm}_{subset_name.lower()}_cm.svg', bbox_inches='tight')
                plt.close()

    metrics_df = pd.concat(metric_results, axis=0)
    metrics_df.to_csv(f'results/{task_type}_metrics.csv', index=False)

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
                f'results/{task_type}_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, y_test_scores], axis=1), columns=columns).to_csv(
                f'results/{task_type}_{sm}_test.csv', index=False)

    print("Clinical model training and evaluation complete.")
    return metrics_df


# ===== Step 3.1: Radiomics + Clinical combined model =====

def run_combined_model():
    """Merge Radiomics and Clinical prediction scores; train combined ML model and evaluate."""
    os.makedirs('img', exist_ok=True)
    os.makedirs('models', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    task_type = 'Combined'
    labels = [task]
    sel_model = get_param('sel_model', {})
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    def get_results(mn):
        sm = sel_model.get(mn, 'LR')
        results = pd.concat([
            pd.read_csv(f'results/{mn}_{sm}_train.csv'),
            pd.read_csv(f'results/{mn}_{sm}_test.csv')], axis=0)
        results.columns = ['ID'] + [f'{mn}_Pred{i}' for i in range(results.shape[1] - 1)]
        return results

    rad = get_results('Radiomics')
    clinical = get_results('Clinical')
    label_data = pd.read_csv(label_file)
    structured_data = rad.merge(clinical, on='ID', how='inner').merge(label_data, on='ID', how='inner')

    ids = structured_data['ID']
    structured_data = structured_data.drop(['ID'], axis=1)

    spearman_corr = structured_data[structured_data[group_info] == 'train'][[c for c in structured_data.columns if c not in labels + [group_info]]].corr('spearman')
    plt.figure(figsize=(10.0, 10.0))
    draw_matrix(spearman_corr, annot=True, cmap='YlGnBu', cbar=False)
    plt.savefig(f'img/{task_type}_feature_corr.svg', bbox_inches='tight')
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

    y_all_data = structured_data[labels]

    from lightgbm import LGBMClassifier
    from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
    from xgboost import XGBClassifier

    model_names = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])

    targets = []
    for l in labels:
        new_models = okcomp.comp1.create_clf_model(model_names)
        new_models['RandomForest'] = RandomForestClassifier(n_estimators=100, min_samples_split=3, random_state=0)
        new_models['XGBoost'] = XGBClassifier(n_estimators=100, use_label_encoder=False, eval_metric='error')
        new_models['LightGBM'] = LGBMClassifier(n_estimators=100)
        new_models['ExtraTrees'] = ExtraTreesClassifier(n_estimators=100, min_samples_split=3, random_state=0)
        model_names = list(new_models.keys())
        new_models = list(new_models.values())
        for mn, m in zip(model_names, new_models):
            m.fit(X_data, y_data[l])
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
            plot_feature_importance(m, X_data.columns, save_dir='img', prefix=f'{task_type}_')
        targets.append(new_models)

    n_classes = len(np.unique(y_all_data))
    class_mapping = get_param('label_mapping', {i: f'label-{i}' for i in range(n_classes)})

    predictions = [[(m.predict(X_data), m.predict(X_test_data)) for m in t] for t in targets]
    pred_scores = [[(m.predict_proba(X_data), m.predict_proba(X_test_data)) for m in t] for t in targets]

    metric_results = []
    for subset_name, X_sel, y_sel in [('Train', X_data, y_data), ('Test', X_test_data, y_test_data)]:
        for sm in model_names:
            sel_idx = model_names.index(sm)
            plt.figure(figsize=(8, 8))
            for ps, label in zip(pred_scores, labels):
                r = okcomp.comp1.draw_roc_per_class(
                    np.array(y_sel[label]), ps[sel_idx][0 if subset_name == 'Train' else 1],
                    n_classes=n_classes, subset=subset_name, include_spec_class=True,
                    title=f'Cohort {subset_name} Model: {sm}', mapping=class_mapping)
                r['Model'] = sm
                metric_results.append(r)
            plt.savefig(f'img/{task_type}_model_{sm}_{subset_name.lower()}_roc.svg', bbox_inches='tight')
            plt.close()

    metrics_df = pd.concat(metric_results, axis=0)
    metrics_df.to_csv(f'results/{task_type}_metrics.csv', index=False)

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
                f'results/{task_type}_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, y_test_scores], axis=1), columns=columns).to_csv(
                f'results/{task_type}_{sm}_test.csv', index=False)

    print("Combined model complete.")
    return metrics_df


# ===== Step 4.1: Multi-class metric summary =====

def run_multiclass_summary():
    """Aggregate per-class ROC and confusion matrix for all compare_models x ml_models x subsets."""
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    compare_models = get_param('compare_models', ['Radiomics', 'Clinical', 'Combined'])
    ml_models = get_param('ml_models', ['LR'])
    sel_model_map = get_param('sel_model', {})
    subsets = get_param('subsets', ['train', 'test'])
    class_mapping = get_param('label_mapping', None)
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    label_data = pd.read_csv(label_file)
    assert all(s in set(label_data[group_info]) for s in subsets), "Check subsets config."

    for mn in compare_models:
        sm = sel_model_map.get(mn, ml_models[0]) if isinstance(sel_model_map, dict) else sel_model_map
        all_results = pd.concat([
            pd.read_csv(f'results/{mn}_{sm}_train.csv'),
            pd.read_csv(f'results/{mn}_{sm}_test.csv')], axis=0)
        all_results.columns = ['ID'] + [f'{mn}_Pred{i}' for i in range(all_results.shape[1] - 1)]

        metric_results = []
        for subset in subsets:
            subdata = pd.merge(all_results, label_data[label_data[group_info] == subset], on='ID', how='inner')
            score_cols = [c for c in subdata.columns if c not in ['ID', task, group_info]]
            r = okcomp.comp1.draw_roc_per_class(
                np.array(subdata[task]),
                np.array(subdata[score_cols]),
                n_classes=len(class_mapping) if class_mapping else len(score_cols),
                subset=subset, include_spec_class=True,
                title=f'Cohort {subset} Model: {sm}',
                mapping=class_mapping)
            r['Model'] = sm
            metric_results.append(r)
            plt.savefig(f'img/{mn}_{sm}_{subset}_roc.svg', bbox_inches='tight')
            plt.close()

            pred = np.argmax(np.array(subdata[score_cols]), axis=1)
            n_cls = len(class_mapping) if class_mapping else len(score_cols)
            cm = okcomp.comp1.calc_confusion_matrix(pred, subdata[task], class_mapping=class_mapping, num_classes=n_cls)
            plt.figure(figsize=(5, 5))
            plt.title(f'Cohort {subset} Model: {sm}')
            okcomp.comp1.draw_matrix(cm, norm=False, annot=True, cmap='Blues', fmt='.0f', cbar=False)
            plt.savefig(f'img/{mn}_{sm}_{subset}_cm.svg', bbox_inches='tight')
            plt.close()

        metric = pd.concat(metric_results, axis=0)
        metric.to_csv(f'results/{mn}_metrics.csv', index=False)

    # Summary table for selected model
    sel_columns = ['Signature', 'Acc', 'AUC', '95% CI', 'Sensitivity', 'Specificity', 'PPV', 'NPV', 'Model', 'Cohort']
    metrics_all = []
    for mn in compare_models:
        results = pd.read_csv(f'results/{mn}_metrics.csv')
        results['Signature'] = mn
        sm = sel_model_map.get(mn, ml_models[0]) if isinstance(sel_model_map, dict) else sel_model_map
        results = results[results['Model'] == sm]
        metrics_all.append(results)
    metrics_all = pd.concat(metrics_all, axis=0)
    metrics_all = metrics_all[metrics_all['Label'] == 'Micro-AUC']
    avail_cols = [c for c in sel_columns if c in metrics_all.columns]
    metrics_all[avail_cols].to_csv('results/multiclass_metrics_summary.csv', index=False)
    print("Multi-class metric summary complete.")
    return metrics_all


# ===== Step 4.2: One-vs-Others binary comparison =====

def run_binary_comparison(task_spec=0):
    """
    Convert multi-class results to One-vs-Others binary comparison.
    Computes ROC, DeLong, NRI, IDI, DCA, calibration, and Hosmer-Lemeshow test.
    task_spec: the class index to treat as positive (default 0).
    """
    from utils.stats import hosmer_lemeshow_test

    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    compare_models = get_param('compare_models', ['Radiomics', 'Clinical', 'Combined'])
    sel_model_map = get_param('sel_model', {})
    subsets = get_param('subsets', ['train', 'test'])
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    label_data_ = pd.read_csv(label_file)
    label_data_['ID'] = label_data_['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
    label_data_ = label_data_[['ID', group_info, task]].dropna()
    label_data_binary = get_binary_gt(label_data_, binary_label=task_spec, binary_col=task, keep_col=['ID'])

    metric = []
    youden = {}
    hosmer = []

    for subset in subsets:
        ALL_results = None
        for mn in compare_models:
            sm = sel_model_map.get(mn, 'LR') if isinstance(sel_model_map, dict) else sel_model_map
            subset_key = 'train' if subset == 'train' else 'test'
            r = get_binary_prediction(f'results/{mn}_{sm}_{subset_key}.csv',
                                      binary_col=f'label-{task_spec}', keep_col=['ID'])
            r.columns = ['ID', mn]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        ALL_results = pd.merge(ALL_results, label_data_binary, on='ID', how='inner').dropna(axis=1)
        avail_models = [mn for mn in compare_models if mn in ALL_results.columns]

        gt = [np.array(ALL_results[task]) for _ in avail_models]
        pred_scores = [np.array(ALL_results[mn]) for mn in avail_models]

        # ROC
        draw_roc(gt, pred_scores, labels=avail_models, title=f'Cohort {subset} ROC')
        plt.savefig(f'img/{task_spec}_{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(avail_models, gt, pred_scores):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))
            if subset == 'train':
                youden[mname] = thres

        # DeLong matrix
        plt.figure(figsize=(5, 4))
        cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=avail_models[1:], columns=avail_models[:-1])
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} DeLong')
        plt.savefig(f'img/{task_spec}_delong_{subset}.svg', bbox_inches='tight')
        plt.close()

        # NRI matrix
        plt.figure(figsize=(8, 6))
        nri_cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                nri_cm[i][j] = NRI(ALL_results[mni] > youden.get(mni, 0.5),
                                    ALL_results[mnj] > youden.get(mnj, 0.5),
                                    ALL_results[task])
        nri_df = pd.DataFrame(nri_cm, index=avail_models, columns=avail_models)
        draw_matrix(nri_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} NRI')
        plt.savefig(f'img/{task_spec}_NRI_{subset}.svg', bbox_inches='tight')
        plt.close()

        # IDI matrix
        idi_cm = np.zeros((len(avail_models), len(avail_models)))
        idi_p = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                idi_cm[i][j], idi_p[i][j] = IDI(ALL_results[mni], ALL_results[mnj], ALL_results[task], with_p=True)
        for d, name in [(idi_cm, 'IDI'), (idi_p, 'IDI_pvalue')]:
            plt.figure(figsize=(8, 6))
            df = pd.DataFrame(d, index=avail_models, columns=avail_models)
            draw_matrix(df, annot=True, cmap='jet_r', cbar=True)
            plt.title(f'Cohort {subset} {name}')
            plt.savefig(f'img/{task_spec}_{name}_{subset}.svg', bbox_inches='tight')
            plt.close()

        # DCA
        plot_DCA([ALL_results[mn] for mn in avail_models], ALL_results[task],
                 title=f'Cohort {subset} DCA', labels=avail_models, y_min=-0.15)
        plt.savefig(f'img/{task_spec}_{subset}_dca.svg')
        plt.close()

        # Calibration
        draw_calibration(pred_scores=pred_scores, n_bins=5, y_test=gt, model_names=avail_models)
        plt.title(f'Cohort {subset} Calibration')
        plt.savefig(f'img/{task_spec}_{subset}_cali.svg')
        plt.close()

        # Hosmer-Lemeshow
        hl_row = [hosmer_lemeshow_test(y_true, y_pred, bins=5)
                  for _, y_true, y_pred in zip(avail_models, gt, pred_scores)]
        hosmer.append(hl_row)

    metric_df = pd.DataFrame(metric, columns=[
        'Signature', 'Accuracy', 'AUC', '95% CI',
        'Sensitivity', 'Specificity', 'PPV', 'NPV',
        'Precision', 'Recall', 'F1', 'Threshold', 'Cohort'])
    metric_df.to_csv(f'results/binary_{task_spec}_metrics.csv', index=False)

    hosmer_df = pd.DataFrame(hosmer, columns=avail_models)
    hosmer_df['Cohort'] = subsets
    hosmer_df.to_csv(f'results/hosmer_lemeshow_{task_spec}.csv', index=False)

    print(f"One-vs-Others binary comparison (class={task_spec}) complete.")
    return metric_df


if __name__ == '__main__':
    run_clinical_baseline()
    run_clinical_model()
    run_combined_model()
    run_multiclass_summary()
    run_binary_comparison()
