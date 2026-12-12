"""
Training pipeline for sol10: Multi-modal traditional radiomics with modal comparison and clinical.
Supports CT-only, MR-only, Combined modal, and clinical models.
"""

import os
import warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import joblib

from IPython.display import display
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'

from config import get_param  # unified config loader
from utils.Radiology import (
    ConventionalRadiomics, diagnose_3d_image_mask_settings, get_image_mask_from_dir
)
from utils.comp1 import (
    normalize_df, select_feature, select_feature_mrmr, analysis_features,
    plot_feature_importance, draw_matrix, lasso_cv_coefs, lasso_cv_efficiency,
    draw_roc, plot_DCA, draw_calibration, create_clf_model_none_overfit,
    get_bst_split, calc_confusion_matrix, draw_predict_score,
    smote_resample
)
from utils.stats import clinic_stats
from utils.metrics import analysis_pred_binary
from zkey_algo.custom.utils import print_join_info
import utils as okcomp
from sklearn import linear_model
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")

# ===== Step 1.1: Radiomics pipeline - CT modal =====

def run_radiomics_pipeline(sel_modals=None, task_type=None):
    """
    Run the full radiomics pipeline for given modals.
    sel_modals: list of modal names, e.g. ['CT'], ['MR'], ['CT', 'MR']
    task_type: prefix string for output files
    """
    if sel_modals is None:
        sel_modals = get_param('sel_modals', ['CT'])
    if task_type is None:
        task_type = '_'.join(sel_modals)

    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    mydir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', os.path.join(mydir, 'label.csv'))
    labels = [get_param('task_column', 'label')]

    # Feature extraction for each modal
    param_file = get_param('extractor_settings', None)
    rad_ = None
    for modal in sel_modals:
        images, masks = get_image_mask_from_dir(os.path.join(mydir, modal), images='images', masks='masks')
        diagnose_3d_image_mask_settings(images, masks)
        feat_file = f'features/rad_features_{modal}.csv'
        if os.path.exists(feat_file):
            rad_data = pd.read_csv(feat_file, header=0)
        else:
            radiomics = ConventionalRadiomics(param_file, correctMask=True)
            radiomics.extract(images, masks, workers=1, labels=1)
            rad_data = radiomics.get_label_data_frame(label=1)
            rad_data.columns = [f"{c.replace('-', '_')}_{modal}" if c != 'ID' else 'ID' for c in rad_data.columns]
            rad_data.to_csv(feat_file, header=True, index=False)
        if rad_ is None:
            rad_ = rad_data
        else:
            rad_ = pd.merge(rad_, rad_data, on='ID', how='inner')
    rad_data = rad_

    # Merge with labels
    label_data = pd.read_csv(labelf)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data = label_data[['ID', group_info] + labels]

    print_join_info(rad_data, label_data)
    combined_data = pd.merge(rad_data, label_data, on=['ID'], how='inner')
    ids = combined_data['ID']
    combined_data = combined_data.drop(['ID'], axis=1)

    # Normalize
    data = normalize_df(combined_data, not_norm=labels, group=group_info)
    data = data.dropna(axis=1)

    # t-test feature selection
    stats = clinic_stats(data[data['group'] == 'train'], stats_columns=list(data.columns[:-2]),
                         label_column=labels[0], continuous_columns=list(data.columns[:-2]))

    def map2float(x):
        try:
            return float(str(x)[1:])
        except:
            return 1
# [open-fix] pvalue 已是 float，跳过 map2float
    pvalue = 0.05
    sel_feature = list(stats[stats['pvalue'] < pvalue]['feature_name']) + labels + [group_info]
    data = data[sel_feature]

    # Pearson correlation（排除 label 与 group 非数值列，避免 corr 报 ValueError）
    pearson_corr = data[data['group'] == 'train'][
        [c for c in data.columns if c not in labels + [group_info]]].corr('pearson')

    # Feature selection
    sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    if get_param('mrmr_sel_feature_num', None) is not None:
        sel_feature = select_feature_mrmr(data[data['group'] == 'train'][sel_feature + labels],
                                          num_features=get_param('mrmr_sel_feature_num', None))
    sel_feature += labels + [group_info]
    sel_data = data[sel_feature]

    analysis_features(data[sel_feature[:-2]], data[labels[0]], methods='t-SNE', prefix=task_type)

    # Train/test split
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

    column_names = X_data.columns

    # LASSO feature selection
    alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None)
    plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches='tight')
    okcomp.comp1.lasso_cv_efficiency(X_data, y_data, points=50)
    plt.savefig(f'img/{task_type}_feature_mse.svg', bbox_inches='tight')

    models_lasso = []
    for label in labels:
        clf = linear_model.Lasso(alpha=alpha)
        clf.fit(X_data, y_data[label])
        models_lasso.append(clf)

    COEF_THRESHOLD = 1e-6
    selected_features = []
    for label, model in zip(labels, models_lasso):
        feat_coef = [(fn, coef) for fn, coef in zip(column_names, model.coef_)
                     if abs(coef) > COEF_THRESHOLD]
        selected_features.append([feat for feat, _ in feat_coef])

    X_data = X_data[selected_features[0]]
    X_test_data = X_test_data[selected_features[0]]

    # Train ML models
    model_names = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])
    models_dict = okcomp.comp1.create_clf_model_none_overfit(model_names)
    model_names = list(models_dict.keys())

    results_cv = okcomp.comp1.get_bst_split(X_data, y_data, models_dict, test_size=0.2,
                                             metric_fn=roc_auc_score, n_trails=5, cv=True, random_state=0)
    X_train_sel, X_test_sel = X_data, X_test_data
    y_train_sel, y_test_sel = y_data, y_test_data

    targets = []
    for l in labels:
        new_models = list(okcomp.comp1.create_clf_model_none_overfit(model_names).values())
        for mn, m in zip(model_names, new_models):
            m.fit(X_train_sel, y_train_sel[l])
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
            plot_feature_importance(m, selected_features[0], save_dir='img')
        targets.append(new_models)

    # Predictions and save results
    predictions = [[(model.predict(X_train_sel), model.predict(X_test_sel))
                    for model in target] for label, target in zip(labels, targets)]
    pred_scores = [[(model.predict_proba(X_train_sel), model.predict_proba(X_test_sel))
                    for model in target] for label, target in zip(labels, targets)]

    os.makedirs('results', exist_ok=True)
    for idx, label in enumerate(labels):
        for sm in model_names:
            sel_model_idx = model_names.index(sm)
            target = targets[idx][sel_model_idx]
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            y_train_pred_scores = target.predict_proba(X_train_sel)
            y_test_pred_scores = target.predict_proba(X_test_sel)
            columns = ['ID'] + [f"{label}-{i}" for i in range(y_test_pred_scores.shape[1])]
            pd.DataFrame(np.concatenate([train_indexes, y_train_pred_scores], axis=1),
                         columns=columns).to_csv(f'results/{task_type}_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, y_test_pred_scores], axis=1),
                         columns=columns).to_csv(f'results/{task_type}_{sm}_test.csv', index=False)

    return targets, model_names, selected_features, X_train_sel, X_test_sel, y_train_sel, y_test_sel, train_ids, test_ids

# ===== Step 1.1: CT modal =====
# run_radiomics_pipeline(sel_modals=['CT'], task_type='CT')

# ===== Step 1.2: MR modal =====
# run_radiomics_pipeline(sel_modals=['MR'], task_type='MR')

# ===== Step 1.3: Combined CT+MR =====
# run_radiomics_pipeline(sel_modals=['CT', 'MR'], task_type='CT_MR')

# 依次训练三个模态组合：CT 单模态、DWI 单模态、CT+DWI 融合，
# 为 eval.py 的模态对比（compare_models）与 Nomogram 汇总（summary_models）提供 results 文件。
if __name__ == '__main__':
    modals = get_param('modals', ['CT', 'DWI'])
    combos = [[m] for m in modals] + [modals]
    for _modals in combos:
        _task_type = '_'.join(_modals)
        print(f'[train] 开始训练模态组合: {_task_type}')
        run_radiomics_pipeline(sel_modals=_modals, task_type=_task_type)
