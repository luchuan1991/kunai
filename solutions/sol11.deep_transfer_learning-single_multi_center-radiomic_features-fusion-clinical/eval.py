# -*- coding: utf-8 -*-
"""
eval.py —— sol11 Step6-8：临床基线统计 + 临床模型 + 汇总/Nomogram。

  Step6  临床基线统计分析（→ data/clinic_sel.csv）
  Step7  临床 ML 模型（→ results/Clinic_*.csv）
  Step8  多签名汇总对比 + Nomogram（→ results/metrics.csv, img/nomogram.png）
"""
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import utils as okcomp
from config import get_param
from zkey_algo.custom.utils import print_join_info, map2numerical
from utils.comp1 import (
    normalize_df, merge_results, fillna, uni_multi_variable_analysis,
    draw_roc, draw_matrix, plot_DCA, draw_calibration, create_clf_model
)
from utils.delong import delong_roc_test
from utils.metrics import analysis_pred_binary
from utils.stats import clinic_stats
from utils import nomogram, stats
from sklearn.linear_model import LogisticRegression

plt.rcParams['figure.dpi'] = 300


# ===== Step 6: 临床基线统计分析 =====
def run_clinical_baseline():
    task = get_param('task_column', 'label')
    p_value = get_param('p_value', 0.05)
    test_data = pd.read_csv(get_param('clinic_file', 'E:/kunai/data/imaging/CT/clinical.csv'))
    stats_columns_settings = get_param('stats_columns', None)
    continuous_columns_settings = get_param('continuous_columns', None)
    mapping_columns_settings = get_param('mapping_columns', None)
    test_data = test_data[[c for c in test_data.columns if c != task]]
    test_data['ID'] = test_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    group_info = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'))
    print_join_info(test_data, group_info)
    test_data = pd.merge(test_data, group_info, on='ID', how='inner')

    def map_cnames(x):
        x = re.split('[（|(]', x)[0]
        x = x.replace('-', '_').replace(' ', '_').replace('>', '').replace('/', '_')
        return x.strip()

    test_data.columns = list(map(map_cnames, test_data.columns))
    stats_columns = stats_columns_settings or list(test_data.columns[1:-2])
    test_data = test_data.copy()[['ID'] + stats_columns + ['group', 'label']]
    mapping_columns = mapping_columns_settings or [c for c in test_data.columns[1:-2]
                                                    if test_data[c].dtype == object]
    data, mapping = map2numerical(test_data, mapping_columns=mapping_columns)
    data = fillna(data, fill_mod='50%')

    continuous_columns = []
    for c in stats_columns:
        if len(np.unique(test_data[c])) > 5 or not np.int8 <= test_data[c].dtype <= np.int64:
            continuous_columns.append(c)
    continuous_columns = continuous_columns_settings or continuous_columns

    os.makedirs('data', exist_ok=True)
    data.to_csv('data/clinical.csv', index=False)

    pd.set_option('display.max_rows', None)
    stats_result = clinic_stats(data, stats_columns=stats_columns, label_column=task,
                                group_column='group', continuous_columns=continuous_columns,
                                pretty=True, verbose=True)
    stats_result.to_csv(f'data/stats_{task}.csv', index=False, encoding='utf_8_sig')

    uni_multi_variable_analysis(data[data['group'] == 'train'], stats_columns,
                                save_dir='img', p_value4multi=p_value, algo='logit')
    uni_v = pd.read_csv('img/multivariable_reg.csv')
    sel_uni_v = uni_v[uni_v['p_value'] <= p_value]
    if len(sel_uni_v) == 0:
        # 多因素无显著变量，退化为单因素显著变量
        uni_uni = pd.read_csv('img/univariable_reg.csv')
        sel_uni_v = uni_uni[uni_uni['p_value'] <= p_value]
    if len(sel_uni_v) == 0:
        # 仍无，退化为全部变量
        sel_uni_v = uni_v
    sel_data = data[['ID'] + list(sel_uni_v['feature_name']) + ['group', 'label']]
    sel_data.to_csv('data/clinic_sel.csv', index=False)
    return sel_data


# ===== Step 7: 临床模型 =====
def run_clinical_model():
    labels = [get_param('task_column', 'label')]
    data_file = 'data/clinic_sel.csv'
    structured_data = pd.read_csv(data_file, header=0)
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
    y_test_data = test_data[labels]
    X_test_data = test_data.drop(labels + ['group'], axis=1)

    model_names_cfg = get_param('ml_models',
                                ['SVM', 'KNN', 'RandomForest', 'ExtraTrees',
                                 'XGBoost', 'LightGBM', 'MLP', 'LR'])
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
                         columns=columns).to_csv(f'results/Clinic_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, y_test_pred], axis=1),
                         columns=columns).to_csv(f'results/Clinic_{sm}_test.csv', index=False)
    print(f"[eval] Clinic 模型完成，模型数={len(model_names)}")


# ===== Step 8: 汇总对比 + Nomogram =====
def run_nomogram_summary():
    model_names = get_param('summary_models', ['Clinic', 'Rad', 'DTL', 'DLR'])
    task = get_param('task_column', 'label')
    sel_m = get_param('sel_model', None)
    labelf = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    group_info = get_param('dataset_column', 'group')
    fusion_models = get_param('fusion_models', ['DLR'])
    fusion = fusion_models[0]

    labels = [task]
    label_data_ = pd.read_csv(labelf)
    label_data_['ID'] = label_data_['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data_ = label_data_[['ID', group_info, task]].dropna(axis=0)
    label_data = label_data_

    hosmer = []
    metric = []
    fig_size = (5, 4)

    subsets = get_param('subsets', ['train', 'val', 'test'])
    for subset in subsets:
        ALL_results = None
        for mn in model_names:
            tag = 'train' if subset == 'train' else 'test'
            r = pd.read_csv(f"./results/{mn}_{sel_m[mn]}_{tag}.csv")
            # 只保留 ID 与正类概率（第 3 列 label-1），避免 '-0' 列 merge 冲突
            r = r[['ID', r.columns[2]]]
            r.columns = ['ID', mn]
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        Clinic = pd.read_csv('data/clinic_sel.csv')
        cnames = [c for c in Clinic.columns if c not in ['ID', 'group', 'label']]
        ALL_results = merge_results(ALL_results, Clinic[['ID'] + cnames],
                                    label_data[label_data[group_info] == subset], label_col='ID')
        ALL_results = ALL_results.dropna(axis=1)

        # Nomogram：临床特征 + fusion 签名
        data_x = ALL_results[cnames + [fusion]]
        data_y = ALL_results[task]
        if subset == 'train':
            nomo_model = LogisticRegression(random_state=0, penalty=None, max_iter=1000)
            nomo_model.fit(data_x, data_y)
        results_nomo = nomo_model.predict_proba(data_x)
        results_nomo_df = pd.DataFrame(results_nomo, index=ALL_results['ID'],
                                        columns=[f'{task}-0', f'{task}-1']).reset_index()
        results_nomo_df.to_csv(f'results/Nomo_{subset}.csv', index=False, header=True)

        Nomo_results = pd.read_csv(f'results/Nomo_{subset}.csv', header=0)
        Nomo_results.columns = ['ID', 'label-9', 'Nomo']
        ALL_results = pd.merge(ALL_results, Nomo_results, on='ID', how='inner')

        all_models = list(model_names) + ['Nomo']
        gt = [np.array(ALL_results[task]) for _ in all_models]
        pred = [np.array(ALL_results[d]) for d in all_models]
        okcomp.comp1.draw_roc(gt, pred, labels=all_models,
                               title=f'Cohort {subset} ROC', auto_point=False)
        plt.savefig(f'img/{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(all_models, gt, pred):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))

        cm = np.zeros((len(all_models), len(all_models)))
        for i, mni in enumerate(all_models):
            for j, mnj in enumerate(all_models):
                cm[i][j] = np.nan if i <= j else delong_roc_test(ALL_results[task], ALL_results[mni], ALL_results[mnj])[0][0]
        cm_df = pd.DataFrame(cm[1:, :-1], index=all_models[1:], columns=all_models[:-1])
        plt.figure(figsize=fig_size)
        draw_matrix(cm_df, annot=True, cmap='jet_r', cbar=True)
        plt.title(f'Cohort {subset} Delong')
        plt.savefig(f'img/{subset}_delong.svg', bbox_inches='tight')
        plt.close()

        plot_DCA([ALL_results[mn] for mn in all_models], ALL_results[task],
                 title=f'Cohort {subset} DCA', labels=all_models, y_min=-0.15, remap=False)
        plt.savefig(f'img/{subset}_dca.svg')
        plt.close()

        draw_calibration(pred_scores=pred, n_bins=5, remap=False,
                         y_test=gt, model_names=all_models)
        plt.title(f'Cohort {subset} Calibration')
        plt.savefig(f'img/{subset}_cali.svg')
        plt.close()

        hosmer.append([stats.hosmer_lemeshow_test(y_true, y_pred, bins=10, remap=True)
                       for y_true, y_pred in zip(gt, pred)])

        if subset == 'train':
            ALL_results_rounded = ALL_results.round(decimals=2)
            c = cnames + [fusion]
            nomogram.risk_nomogram(ALL_results_rounded, result=task, save_name='img/nomogram.png',
                                   columns=c, width=8000, height=5000,
                                   x_range='0.05,0.15,0.25,0.35,0.5,0.65,0.75,0.85,0.95')

    m = pd.DataFrame(metric, index=None, columns=['Signature', 'Accuracy', 'AUC', '95% CI',
                                                   'Sensitivity', 'Specificity',
                                                   'PPV', 'NPV', 'Precision', 'Recall', 'F1',
                                                   'Threshold', 'Cohort'])
    m[['Signature', 'Accuracy', 'AUC', '95% CI', 'Sensitivity', 'Specificity',
       'PPV', 'NPV', 'Cohort']].to_csv('results/metrics.csv', index=False)
    print("[eval] Nomogram 汇总完成，results/metrics.csv 已生成")
    return m


if __name__ == '__main__':
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('data', exist_ok=True)

    print("=" * 60)
    print("[eval] Step6: 临床基线统计")
    run_clinical_baseline()

    print("[eval] Step7: 临床模型")
    run_clinical_model()

    print("[eval] Step8: 汇总 + Nomogram")
    run_nomogram_summary()
    print("=" * 60)
    print("[eval] 全部完成")
