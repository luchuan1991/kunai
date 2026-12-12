"""
Evaluation pipeline for sol36: 3D 自动勾画 + 3D DL + radiomics + clinical.
Reuses the same clinical/eval patterns as sol11/sol12, plus 3D segmentation eval (sol22).
"""

import glob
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
from utils.metrics import analysis_pred_binary, calc_dice, calc_iou
from utils.stats import clinic_stats
from utils import stats
from sklearn.linear_model import LogisticRegression

plt.rcParams['figure.dpi'] = 300

# ===== Step 6: Clinical baseline statistical analysis =====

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
    group_info_df = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'))
    print_join_info(test_data, group_info_df)
    test_data = pd.merge(test_data, group_info_df, on='ID', how='inner')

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
    uni_v = uni_v[uni_v['p_value'] <= 0.05]
    if uni_v.empty:
        sel_feats = [c for c in stats_columns if c in data.columns]
        print('[eval] 多因素无显著变量，退化为全部临床特征')
    else:
        sel_feats = list(uni_v['feature_name'])
    sel_data = data[['ID'] + sel_feats + ['group', 'label']]
    sel_data.to_csv('data/clinic_sel.csv', index=False)
    return sel_data

# ===== Step 7: Clinical model =====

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

# ===== Step 8: Metric summary with Nomogram =====

def run_nomogram_summary():
    summary_models = get_param('summary_models', ['Clinic', 'Rad', 'DTL', 'DLR'])
    fusion_models = get_param('fusion_models', ['DLR'])
    model_names = list(summary_models) + ['Combined']
    task = get_param('task_column', None)
    sel_m = get_param('sel_model', None)
    labelf = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    group_info = get_param('dataset_column', 'group')

    label_data_ = pd.read_csv(labelf)
    label_data_['ID'] = label_data_['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data_ = label_data_[['ID', group_info, task]].dropna(axis=0)
    label_data = label_data_

    metric = []
    nomo_model = None

    for subset in get_param('subsets', ['val', 'test']):
        ALL_results = None
        for mn in model_names[:-1]:
            r = pd.read_csv(f"./results/{mn}_{sel_m[mn]}_{'train' if subset == 'train' else 'test'}.csv")
            r.columns = ['ID', '-0', mn]
            r = r[['ID', mn]]  # 只保留 ID 与模型预测概率，避免 '-0' 列 merge 冲突
            ALL_results = r if ALL_results is None else pd.merge(ALL_results, r, on='ID', how='inner')

        Clinic = pd.read_csv('data/clinic_sel.csv')
        cnames = [c for c in Clinic.columns if c not in ['ID', 'group', 'label']]
        ALL_results = merge_results(ALL_results, Clinic[['ID'] + cnames],
                                    label_data[label_data['group'] == subset], label_col='ID')
        ALL_results = ALL_results.dropna(axis=1)

        data_x = ALL_results[cnames + fusion_models]
        data_y = ALL_results[task]
        if subset == 'train':
            nomo_model = LogisticRegression(random_state=0, penalty=None)
            nomo_model.fit(data_x, data_y)
        results_nomo = nomo_model.predict_proba(data_x)
        results_nomo_df = pd.DataFrame(results_nomo, index=ALL_results['ID'],
                                        columns=[f'{task}-0', f'{task}-1']).reset_index()
        results_nomo_df.to_csv(f'./results/Nomo_{subset}.csv', index=False)

        Nomo_results = pd.read_csv(f'./results/Nomo_{subset}.csv')
        Nomo_results.columns = ['ID', 'label-9', model_names[-1]]
        ALL_results = pd.merge(ALL_results, Nomo_results, on='ID', how='inner')

        gt = [np.array(ALL_results[task]) for _ in model_names]
        pred_scores_list = [np.array(ALL_results[d]) for d in model_names]
        okcomp.comp1.draw_roc(gt, pred_scores_list, labels=model_names,
                               title=f'Cohort {subset} ROC', auto_point=False)
        plt.savefig(f'img/{subset}_auc.svg')
        plt.close()

        for mname, y, score in zip(model_names, gt, pred_scores_list):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y, score)
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, subset))

    m = pd.DataFrame(metric, index=None, columns=['Signature', 'Accuracy', 'AUC', '95% CI',
                                                   'Sensitivity', 'Specificity',
                                                   'PPV', 'NPV', 'Precision', 'Recall', 'F1',
                                                   'Threshold', 'Cohort'])
    m[['Signature', 'Accuracy', 'AUC', '95% CI', 'Sensitivity', 'Specificity',
       'PPV', 'NPV', 'Cohort']].to_csv('results/metrics.csv', index=False)
    return m


# ===== Step0.2: 3D 自动勾画分割评估（Dice/mIoU） =====

def seg_eval_3d(pred, label, clss=None):
    """逐类计算 3D 预测与真值的 Dice 与 mIoU。"""
    if clss is None:
        clss = [0, 1]
    depth, height, width = pred.shape
    eval_metric = []
    for cls in clss:
        pred_cls = np.zeros([depth, height, width], dtype=np.uint8)
        pred_cls[pred == cls] = 1
        label_cls = np.zeros([depth, height, width], dtype=np.uint8)
        label_cls[label == cls] = 1
        eval_metric.append([calc_dice(pred_cls, label_cls), calc_iou(pred_cls, label_cls)])
    return eval_metric


def run_seg_eval():
    """评估 3D 自动勾画结果（Dice/mIoU），保存 results/seg_metrics.csv。"""
    import nibabel as nib

    os.makedirs('results', exist_ok=True)
    save_dir = get_param('seg_save_dir', 'seg_models')
    data_root = get_param('seg_data_root', 'E:/kunai/data/imaging/CT')
    model_name = get_param('seg_model_name', 'UNet')

    root = os.path.join(save_dir, model_name, 'infer')
    all_metrics = []
    samples = []
    for gt_path in glob.glob(os.path.join(data_root, 'masks', '*.nii.gz')):
        pred_path = os.path.join(root, os.path.basename(gt_path))
        if not os.path.exists(pred_path):
            continue
        samples.append(os.path.basename(gt_path))
        pred_arr = nib.load(pred_path).get_fdata()
        gt_arr = nib.load(gt_path).get_fdata()
        all_metrics.append(seg_eval_3d(pred_arr, gt_arr, clss=[0, 1]))

    if not all_metrics:
        print('[eval] 未找到 3D 勾画预测结果，跳过分割评估')
        return None

    metric_names = ['Dice', 'mIOU']
    metric = pd.DataFrame(np.mean(np.array(all_metrics), axis=1), columns=metric_names)
    metric['model'] = model_name
    info = pd.concat([pd.DataFrame(samples, columns=['ID']), metric], axis=1)
    info.to_csv('results/seg_metrics_details.csv', index=False)
    summary = metric[['Dice', 'mIOU']].mean().to_frame().T
    summary['model'] = model_name
    summary.to_csv('results/seg_metrics.csv', index=False)
    print(f'[eval] 3D 自动勾画评估完成：{len(samples)} 样本，mean Dice={metric["Dice"].mean():.4f}')
    return summary

if __name__ == '__main__':
    run_seg_eval()
    run_clinical_baseline()
    run_clinical_model()
    run_nomogram_summary()
