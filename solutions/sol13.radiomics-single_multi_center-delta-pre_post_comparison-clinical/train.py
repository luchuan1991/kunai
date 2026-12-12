"""
Training pipeline for sol13: Delta radiomics (Pre/Post/Delta comparison) with clinical.
Supports Pre-treatment, Post-treatment, and Delta radiomics (difference/ratio) modeling.
"""

import os
import warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import joblib

from config import get_param  # unified config loader
from utils.Radiology import (
    ConventionalRadiomics, diagnose_3d_image_mask_settings, get_image_mask_from_dir
)
from utils.comp1 import (
    normalize_df, select_feature, select_feature_mrmr, analysis_features,
    plot_feature_importance, create_clf_model_none_overfit
)
from utils.stats import clinic_stats
from zkey_algo.custom.utils import print_join_info
import utils as okcomp
from sklearn import linear_model
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")

def run_radiomics_pipeline(task_type, modals=None, delta_mode=None):
    """
    Run the radiomics pipeline for a given task type.
    task_type: 'PreRad', 'PostRad', or 'DeltaRad'
    modals: list of modal folder names, e.g. ['Pre'], ['Post']
    delta_mode: for DeltaRad only: 'sub' (subtraction), 'div' (division), 'relative', or 'early'
    """
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    mydir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', os.path.join(mydir, 'label.csv'))
    labels = [get_param('task_column', 'label')]
    param_file = get_param('extractor_settings', None)

    if modals is None:
        modals = ['Pre'] if 'Pre' in task_type else ['Post']

    # Extract features for each modal
    rad_per_modal = {}
    for modal in modals:
        feat_file = f'features/{task_type}_{modal}_rad_features.csv'
        modal_dir = os.path.join(mydir, modal)
        if not os.path.isdir(modal_dir):
            modal_dir = mydir
        images, masks = get_image_mask_from_dir(modal_dir, images='images', masks='masks')
        if os.path.exists(feat_file):
            rad_data = pd.read_csv(feat_file, header=0)
        else:
            radiomics = ConventionalRadiomics(param_file, correctMask=True)
            radiomics.extract(images, masks, workers=1, labels=1)
            rad_data = radiomics.get_label_data_frame(label=1)
            rad_data.columns = [f"{c.replace('-', '_')}_{modal}" if c != 'ID' else c for c in rad_data.columns]
            rad_data.to_csv(feat_file, header=True, index=False)
        rad_per_modal[modal] = rad_data

    # Build combined/delta features
    if task_type == 'DeltaRad' and len(modals) >= 2:
        pre_data = rad_per_modal[modals[0]]
        post_data = rad_per_modal[modals[1]]
        merged = pd.merge(pre_data, post_data, on='ID', how='inner', suffixes=['_Pre', '_Post'])

        delta_mode = delta_mode or get_param('delta_mode', 'sub')
        pre_cols = [c for c in merged.columns if c.endswith('_Pre')]
        post_cols = [c for c in merged.columns if c.endswith('_Post')]

        delta_features = pd.DataFrame({'ID': merged['ID']})
        for pre_c, post_c in zip(pre_cols, post_cols):
            base = pre_c.replace('_Pre', '')
            if delta_mode == 'sub':
                delta_features[f'Delta_{base}'] = merged[post_c] - merged[pre_c]
            elif delta_mode == 'div':
                delta_features[f'Delta_{base}'] = merged[post_c] / (merged[pre_c] + 1e-8)
            elif delta_mode == 'relative':
                delta_features[f'Delta_{base}'] = (merged[post_c] - merged[pre_c]) / (merged[pre_c].abs() + 1e-8)
            else:  # early (pre only)
                delta_features[f'Delta_{base}'] = merged[pre_c]
        rad_data = delta_features
    elif len(modals) == 1:
        rad_data = rad_per_modal[modals[0]]
    else:
        rad_data = list(rad_per_modal.values())[0]
        for other in list(rad_per_modal.values())[1:]:
            rad_data = pd.merge(rad_data, other, on='ID', how='inner')

    # Merge with labels
    label_data = pd.read_csv(labelf)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data = label_data[['ID', group_info] + labels]

    combined_data = pd.merge(rad_data, label_data, on=['ID'], how='inner')
    ids = combined_data['ID']
    combined_data = combined_data.drop(['ID'], axis=1)

    data = normalize_df(combined_data, not_norm=labels, group=group_info)
    data = data.dropna(axis=1)

    # Feature selection by t-test
    stats_result = clinic_stats(data[data['group'] == 'train'], stats_columns=list(data.columns[:-2]),
                                label_column=labels[0], continuous_columns=list(data.columns[:-2]))

    def map2float(x):
        try:
            return float(str(x)[1:])
        except:
            return 1
# [open-fix] pvalue 已是 float，跳过 map2float
    sel_feature = list(stats_result[stats_result['pvalue'] < 0.05]['feature_name']) + labels + [group_info]
    data = data[sel_feature]

    pearson_corr = data[data['group'] == 'train'][[c for c in data.columns if c not in labels + [group_info]]].corr('pearson')
    sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    if get_param('mrmr_sel_feature_num', None) is not None:
        sel_feature = select_feature_mrmr(data[data['group'] == 'train'][sel_feature + labels],
                                          num_features=get_param('mrmr_sel_feature_num', None))
    sel_feature += labels + [group_info]
    sel_data = data[sel_feature]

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

    # LASSO
    alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None)
    plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches='tight')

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
    models_dict = create_clf_model_none_overfit(model_names)
    model_names = list(models_dict.keys())

    targets = []
    for l in labels:
        new_models = list(create_clf_model_none_overfit(model_names).values())
        for mn, m in zip(model_names, new_models):
            m.fit(X_data, y_data[l])
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
            plot_feature_importance(m, selected_features[0], save_dir='img')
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
                         columns=columns).to_csv(f'results/{task_type}_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, y_test_pred], axis=1),
                         columns=columns).to_csv(f'results/{task_type}_{sm}_test.csv', index=False)

if __name__ == '__main__':
    # Step 1.1: Pre-treatment radiomics
    run_radiomics_pipeline(task_type='PreRad', modals=['Pre'])

    # Step 1.2: Post-treatment radiomics
    run_radiomics_pipeline(task_type='PostRad', modals=['Post'])

    # Step 1.3: Delta radiomics (Pre vs Post)
    delta_mode = get_param('delta_mode', 'sub')
    run_radiomics_pipeline(task_type='DeltaRad', modals=['Pre', 'Post'], delta_mode=delta_mode)
