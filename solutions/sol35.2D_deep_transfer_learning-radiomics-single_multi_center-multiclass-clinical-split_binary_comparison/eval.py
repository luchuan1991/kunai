"""
Evaluation pipeline for sol35: DL 多分类指标 + 临床基线与建模 + Combined 融合 + 指标汇总 + One-vs-Others 二分类对比。

eval 模式依次：
    1) run_dl_metrics       —— 从 DL 概率结果生成 results/DL2D_{model}_{train,test}.csv；
    2) run_clinical_baseline—— 临床基线统计，写 data/clinical.csv；
    3) run_clinical_model   —— 临床建模，写 results/Clinical_*_{train,test}.csv；
    4) run_combined         —— 临床 + 组学 + DL 融合，写 results/Combined_*_{train,test}.csv；
    5) run_multiclass_summary—— 各 compare_models 的多分类指标汇总；
    6) run_binary_comparison —— One-vs-Others 二分类对比（ROC/DeLong/NRI/IDI/DCA/校准/HL）。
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


# ===== Step 2.2: DL 多分类指标（生成 DL2D 结果） =====

def run_dl_metrics():
    from train import _load_dl_proba
    os.makedirs('results', exist_ok=True)

    model_name = get_param('model_name', 'resnet18')
    n_cls = len(get_param('label_mapping', {}))
    group_info = get_param('dataset_column', 'group')

    dl = _load_dl_proba()
    dl = dl.rename(columns={f'DL2D_Pred{i}': f'label-{i}' for i in range(n_cls)})

    label_data = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'))
    label_data['ID'] = label_data['ID'].astype(str)

    dl.merge(label_data[label_data[group_info] == 'train'][['ID']], on='ID', how='inner').to_csv(
        f'results/DL2D_{model_name}_train.csv', index=False)
    dl.merge(label_data[label_data[group_info] != 'train'][['ID']], on='ID', how='inner').to_csv(
        f'results/DL2D_{model_name}_test.csv', index=False)
    print('DL2D multiclass results generated.')


# ===== Step 3.1: 临床基线统计 =====

def run_clinical_baseline():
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
    test_data['ID'] = test_data['ID'].astype(str).map(
        lambda x: f"{x}.nii.gz" if not (x.endswith('.nii.gz') or x.endswith('.nii')) else x)

    group_data = pd.read_csv(label_file)
    group_data['ID'] = group_data['ID'].astype(str)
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

    print('Clinical baseline statistics complete.')
    return data


# ===== Step 3.2: 临床建模 =====

def run_clinical_model():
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

    structured_data = pd.read_csv('data/clinical.csv', header=0)
    structured_data['ID'] = structured_data['ID'].astype(str)
    ids = structured_data['ID']
    structured_data = structured_data.drop(['ID'], axis=1)

    train_data = structured_data[structured_data[group_info] == 'train'].reset_index(drop=True)
    train_ids = ids[train_data.index]
    y_data = train_data[labels]
    X_data = train_data.drop(labels + [group_info], axis=1)

    test_data = structured_data[structured_data[group_info] != 'train'].reset_index(drop=True)
    test_ids = ids[test_data.index]
    y_test_data = test_data[labels]
    X_test_data = test_data.drop(labels + [group_info], axis=1)

    model_names = list(get_param('ml_models', None))
    targets = []
    for l in labels:
        new_models = okcomp.comp1.create_clf_model(model_names)
        new_models['RandomForest'] = RandomForestClassifier(n_estimators=100, min_samples_split=3, random_state=0)
        new_models['XGBoost'] = XGBClassifier(n_estimators=100, objective='binary:logistic',
                                              use_label_encoder=False, eval_metric='error')
        new_models['LightGBM'] = LGBMClassifier(n_estimators=100)
        new_models['ExtraTrees'] = ExtraTreesClassifier(n_estimators=100, min_samples_split=3, random_state=0)
        model_names = list(new_models.keys())
        for mn, m in new_models.items():
            X_tr, y_tr = X_data, y_data[l]
            if get_param('use_smote', False):
                X_tr, y_tr = smote_resample(X_data, y_data[l])
            m.fit(X_tr, y_tr)
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
            plot_feature_importance(m, list(X_data.columns), save_dir='img', prefix=f'{task_type}_')
            plt.close()
        targets.append(list(new_models.values()))

    for idx, label in enumerate(labels):
        for sm, m in zip(model_names, targets[idx]):
            train_score = m.predict_proba(X_data)
            test_score = m.predict_proba(X_test_data)
            columns = ['ID'] + [f'{label}-{i}' for i in range(test_score.shape[1])]
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            pd.DataFrame(np.concatenate([train_indexes, train_score], axis=1), columns=columns).to_csv(
                f'results/{task_type}_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, test_score], axis=1), columns=columns).to_csv(
                f'results/{task_type}_{sm}_test.csv', index=False)

    print('Clinical model training complete.')


# ===== Step 4.2: Combined 融合（Clinical + Radiomics + DL） =====

def run_combined():
    from train import _train_fusion
    _train_fusion('Combined', ['Clinical', 'Radiomics', 'DL2D'])


# ===== Step 5.1: 多分类指标汇总 =====

def run_multiclass_summary():
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    compare_models = get_param('compare_models', None)
    sel_model_map = get_param('sel_model', {})
    subsets = get_param('subsets', ['train', 'test'])
    class_mapping = get_param('label_mapping', None)
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    label_data = pd.read_csv(label_file)
    label_data['ID'] = label_data['ID'].astype(str)

    for mn in compare_models:
        sm = sel_model_map.get(mn, 'LR')
        all_results = pd.concat([
            pd.read_csv(f'results/{mn}_{sm}_train.csv'),
            pd.read_csv(f'results/{mn}_{sm}_test.csv')], axis=0)
        all_results.columns = ['ID'] + [f'{mn}_Pred{i}' for i in range(all_results.shape[1] - 1)]
        all_results['ID'] = all_results['ID'].astype(str)

        metric_results = []
        for subset in subsets:
            subdata = pd.merge(all_results, label_data[label_data[group_info] == subset], on='ID', how='inner')
            score_cols = [c for c in subdata.columns if c not in ['ID', task, group_info]]
            r = okcomp.comp1.draw_roc_per_class(
                np.array(subdata[task]), np.array(subdata[score_cols]),
                n_classes=len(class_mapping) if class_mapping else len(score_cols),
                subset=subset, include_spec_class=True,
                title=f'Cohort {subset} Model: {sm}', mapping=class_mapping)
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

    # 汇总选中模型的 Micro-AUC 对比表
    sel_columns = ['Signature', 'Acc', 'AUC', '95% CI', 'Sensitivity', 'Specificity', 'PPV', 'NPV', 'Model', 'Cohort']
    metrics_all = []
    for mn in compare_models:
        results = pd.read_csv(f'results/{mn}_metrics.csv')
        results['Signature'] = mn
        sm = sel_model_map.get(mn, 'LR')
        results = results[results['Model'] == sm]
        metrics_all.append(results)
    metrics_all = pd.concat(metrics_all, axis=0)
    metrics_all = metrics_all[metrics_all['Label'] == 'Micro-AUC']
    avail_cols = [c for c in sel_columns if c in metrics_all.columns]
    metrics_all[avail_cols].to_csv('results/metrics.csv', index=False)
    print('Multi-class metric summary complete.')
    return metrics_all


# ===== Step 5.2: One-vs-Others 二分类对比 =====

def run_binary_comparison(task_spec=0):
    from utils.stats import hosmer_lemeshow_test

    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    compare_models = get_param('compare_models', None)
    sel_model_map = get_param('sel_model', {})
    subsets = get_param('subsets', ['train', 'test'])
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    label_data_ = pd.read_csv(label_file)
    label_data_['ID'] = label_data_['ID'].astype(str).map(
        lambda x: f"{x}.nii.gz" if not (x.endswith('.nii.gz') or x.endswith('.nii')) else x)
    label_data_ = label_data_[['ID', group_info, task]].dropna()
    label_data_binary = get_binary_gt(label_data_, binary_label=task_spec, binary_col=task, keep_col=['ID', group_info])

    metric = []
    youden = {}
    hosmer = []

    for subset in subsets:
        ALL_results = None
        for mn in compare_models:
            sm = sel_model_map.get(mn, 'LR')
            full = pd.concat([pd.read_csv(f'results/{mn}_{sm}_train.csv'),
                              pd.read_csv(f'results/{mn}_{sm}_test.csv')], axis=0)
            r = full[['ID', f'label-{task_spec}']].copy()
            r.columns = ['ID', mn]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        # 按 group 过滤到当前 subset，保证 train/val/test 正确分离
        sub_label = label_data_binary[label_data_binary[group_info] == subset][['ID', task]]
        ALL_results = pd.merge(ALL_results, sub_label, on='ID', how='inner').dropna(axis=1)
        avail_models = [mn for mn in compare_models if mn in ALL_results.columns]

        gt = [np.array(ALL_results[task]) for _ in avail_models]
        pred_scores = [np.array(ALL_results[mn]) for mn in avail_models]

        draw_roc(gt, pred_scores, labels=avail_models, title=f'Cohort {subset} ROC')
        plt.savefig(f'img/{task_spec}_{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(avail_models, gt, pred_scores):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f'{ci[0]:.4f} - {ci[1]:.4f}'
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))
            if subset == 'train':
                youden[mname] = thres

        # DeLong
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

        # NRI
        plt.figure(figsize=(8, 6))
        nri_cm = np.zeros((len(avail_models), len(avail_models)))
        for i, mni in enumerate(avail_models):
            for j, mnj in enumerate(avail_models):
                nri_cm[i][j] = NRI(ALL_results[mni] > youden.get(mni, 0.5),
                                   ALL_results[mnj] > youden.get(mnj, 0.5), ALL_results[task])
        nri_df = pd.DataFrame(nri_cm, index=avail_models, columns=avail_models)
        draw_matrix(nri_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} NRI')
        plt.savefig(f'img/{task_spec}_NRI_{subset}.svg', bbox_inches='tight')
        plt.close()

        # IDI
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
        hosmer.append([hosmer_lemeshow_test(y_true, y_pred, bins=5)
                       for _, y_true, y_pred in zip(avail_models, gt, pred_scores)])

    metric_df = pd.DataFrame(metric, columns=[
        'Signature', 'Accuracy', 'AUC', '95% CI',
        'Sensitivity', 'Specificity', 'PPV', 'NPV',
        'Precision', 'Recall', 'F1', 'Threshold', 'Cohort'])
    metric_df.to_csv(f'results/binary_{task_spec}_metrics.csv', index=False)

    hosmer_df = pd.DataFrame(hosmer, columns=avail_models)
    hosmer_df['Cohort'] = subsets
    hosmer_df.to_csv(f'results/hosmer_lemeshow_{task_spec}.csv', index=False)

    print(f'One-vs-Others binary comparison (class={task_spec}) complete.')
    return metric_df


# ===== 编排 =====

def run(config='config.yaml'):
    print('===== [eval] 1/6 DL 多分类指标 =====')
    run_dl_metrics()
    print('===== [eval] 2/6 临床基线统计 =====')
    run_clinical_baseline()
    print('===== [eval] 3/6 临床建模 =====')
    run_clinical_model()
    print('===== [eval] 4/6 Combined 融合 =====')
    run_combined()
    print('===== [eval] 5/6 多分类指标汇总 =====')
    run_multiclass_summary()
    print('===== [eval] 6/6 One-vs-Others 二分类对比 =====')
    run_binary_comparison(task_spec=0)
    print('===== [eval] 全部完成 =====')


if __name__ == '__main__':
    run()
