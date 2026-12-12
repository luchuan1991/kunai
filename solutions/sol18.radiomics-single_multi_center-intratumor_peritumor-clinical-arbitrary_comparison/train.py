"""
Training pipeline for sol18: Traditional radiomics with intra/peri-tumoral regions, any comparison.
Supports IntraPeri (combined), INTRA only, PERI only, ImageFusion modes.
"""

import os
import warnings
import numpy as np
import pandas as pd
import joblib
import matplotlib.pyplot as plt
from config import get_param  # unified config loader
from utils.comp1 import (
    normalize_df, select_feature, select_feature_mrmr,
    plot_feature_importance, draw_roc, plot_DCA
)
from utils.Radiology import (
    ConventionalRadiomics, get_image_mask_from_dir, diagnose_3d_image_mask_settings
)
from utils.stats import clinic_stats
from utils.metrics import analysis_pred_binary
import utils as okcomp
warnings.filterwarnings('ignore')

# ===== Step 1: Radiomics pipeline for one or more mask regions =====

def run_radiomics_pipeline(task_type='IntraPeri', mask_configs=None):
    """
    Extract radiomics features from specified mask regions and run full ML pipeline.

    task_type: string prefix for output files (e.g. 'IntraPeri', 'INTRA', 'PERI', 'ImageFusion')
    mask_configs: list of (prefix, mask_id) pairs; defaults based on task_type:
      - IntraPeri: [('intra', intra_mask_id), ('peri', peri_mask_id)]
      - INTRA:     [('intra', intra_mask_id)]
      - PERI:      [('peri', peri_mask_id)]
    """
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    mydir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', os.path.join(mydir, 'label.csv'))
    labels = [get_param('task_column', 'label')]
    intra_mask_id = get_param('intra_mask_id', 1)
    peri_mask_id = get_param('peri_mask_id', 2)

    if mask_configs is None:
        if 'Peri' in task_type or task_type == 'IntraPeri':
            mask_configs = [('intra', intra_mask_id), ('peri', peri_mask_id)]
        elif task_type == 'INTRA':
            mask_configs = [('intra', intra_mask_id)]
        elif task_type == 'PERI':
            mask_configs = [('peri', peri_mask_id)]
        else:
            mask_configs = [('intra', intra_mask_id)]

    mask_dir = get_param('mask_dir', 'masks_multi')
    images, masks = get_image_mask_from_dir(mydir, images='images', masks=mask_dir)
    diagnose_3d_image_mask_settings(images, masks)

    param_file = get_param('extractor_settings', None)
    radiomics = ConventionalRadiomics(param_file, correctMask=True)
    rad_list = []
    for prefix, mask_id in mask_configs:
        feat_file = f'features/rad_features_{mask_id}.csv'
        if os.path.exists(feat_file):
            feat_ = pd.read_csv(feat_file)
        else:
            radiomics.extract(images, masks, labels=mask_id)
            feat_ = radiomics.get_label_data_frame(label=mask_id)
            feat_.columns = [f"{prefix}_{c.replace('-', '_')}" if c != 'ID' else c
                             for c in feat_.columns]
            feat_.to_csv(feat_file, index=False)
        rad_list.append(feat_)

    if len(rad_list) > 1:
        rad_data = pd.merge(rad_list[0], rad_list[1], on='ID', how='inner',
                            suffixes=['_intra', '_peri'])
    else:
        rad_data = rad_list[0]

    label_data = pd.read_csv(labelf)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
    label_data = label_data[['ID', group_info] + labels]

    combined_data = pd.merge(rad_data, label_data, on='ID', how='inner')
    ids = combined_data['ID']
    combined_data = combined_data.drop(['ID'], axis=1)

    data = normalize_df(combined_data, not_norm=labels, group=group_info)
    data = data.dropna(axis=1)

    # t-test feature selection
    stats = clinic_stats(data[data[group_info] == 'train'],
                         stats_columns=list(data.columns[:-2]),
                         label_column=labels[0],
                         continuous_columns=list(data.columns[:-2]))
    def map2float(x):
        try:
            return float(str(x)[1:])
        except Exception:
            return 1.0
# [open-fix] pvalue 已是 float，跳过 map2float
    sel_feature = list(stats[stats['pvalue'] < 0.05]['feature_name']) + labels + [group_info]
    data = data[sel_feature]

    # Pearson + optional mRMR
    pearson_corr = data[data[group_info] == 'train'][
        [c for c in data.columns if c not in labels and c != group_info]].corr('pearson')
    sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    mrmr_n = get_param('mrmr_sel_feature_num', None)
    if mrmr_n is not None:
        sel_feature = select_feature_mrmr(
            data[data[group_info] == 'train'][sel_feature + labels], num_features=mrmr_n)
    sel_feature = sel_feature + labels + [group_info]
    sel_data = data[sel_feature]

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
    from sklearn import linear_model
    alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None)
    plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches='tight')
    plt.close()

    selected_features = []
    for label in labels:
        clf = linear_model.Lasso(alpha=alpha)
        clf.fit(X_data, y_data[label])
        feat_coef = [(fn, c) for fn, c in zip(column_names, clf.coef_) if abs(c) > 1e-6]
        selected_features.append([f for f, _ in feat_coef])

    if not selected_features[0]:
        print(f"Warning: no features selected after LASSO for {task_type}. Using all.")
        selected_features = [list(column_names)]

    X_data = X_data[selected_features[0]]
    X_test_data = X_test_data[selected_features[0]]

    model_names = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])
    targets = []
    for l in labels:
        new_models = list(okcomp.comp1.create_clf_model_none_overfit(model_names).values())
        for mn, m in zip(model_names, new_models):
            m.fit(X_data, y_data[l])
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
            plot_feature_importance(m, selected_features[0], save_dir='img')
            plt.close()
        targets.append(new_models)

    pred_scores = [[(m.predict_proba(X_data), m.predict_proba(X_test_data)) for m in t]
                   for t in targets]
    for idx, label in enumerate(labels):
        for sm, (train_score, test_score) in zip(model_names, pred_scores[idx]):
            columns = ['ID'] + [f"{label}-{i}" for i in range(test_score.shape[1])]
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            pd.DataFrame(np.concatenate([train_indexes, train_score], axis=1), columns=columns).to_csv(
                f'results/{task_type}_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, test_score], axis=1), columns=columns).to_csv(
                f'results/{task_type}_{sm}_test.csv', index=False)

    print(f"Radiomics pipeline ({task_type}) complete.")
    return selected_features

if __name__ == '__main__':
    run_radiomics_pipeline(task_type='IntraPeri')
    run_radiomics_pipeline(task_type='INTRA')
    run_radiomics_pipeline(task_type='PERI')
