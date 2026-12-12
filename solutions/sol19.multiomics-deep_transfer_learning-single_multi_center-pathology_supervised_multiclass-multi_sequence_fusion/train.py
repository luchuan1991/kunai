"""
Training pipeline for sol19: Multi-omics DL (pathology patch, multi-class) + multi-modal radiomics fusion.
"""

import os
import warnings

import numpy as np
import pandas as pd
import joblib
import matplotlib.pyplot as plt

from config import get_param
from utils.comp1 import normalize_df, select_feature, select_feature_mrmr
from utils.Radiology import (
    ConventionalRadiomics, get_image_mask_from_dir, diagnose_3d_image_mask_settings,
)
from utils.stats import clinic_stats
import utils as okcomp

warnings.filterwarnings('ignore')


# ===== Step 2.2: Pathology DL patch training (multi-class) =====
def run_patch_dl_training():
    """Train 2D multi-class classification model on pathology patch images."""
    from zkey_algo.classification.run_classification import main as clf_main

    model_root = get_param('model_root', 'models')
    model_name = get_param('model_name', 'resnet50')
    epoch = get_param('epoch', 50)

    params = dict(
        train='split_info/train.txt', valid='split_info/val.txt',
        labels_file='split_info/labels.txt',
        data_pattern=get_param('data_pattern', ''),
        j=0, max2use=None, val_max2use=None, batch_balance=False,
        normalize_method='imagenet', model_name=model_name,
        gpus=[0], batch_size=32, epochs=epoch,
        init_lr=get_param('init_lr', 0.001), optimizer='sgd',
        retrain=None, model_root=model_root, add_date=False,
        iters_start=0, iters_verbose=128, save_per_epoch=False, pretrained=True,
    )
    Args = type('Args', (), params)
    clf_main(Args)
    print(f"Patch DL training complete: {model_root}/{model_name}")


# ===== Step 1.1: Multi-modal radiology radiomics =====
def _extract_features(modal, task_type):
    """提取单个模态的影像组学特征（缓存到 features/{task_type}_rad_features.csv）。"""
    radio_root = get_param('radio_dir', 'E:/kunai/data/imaging/multi_modal_omics')
    mydir = os.path.join(radio_root, modal)
    mask_id = get_param('mask_id', 1)

    feat_file = f'features/{task_type}_rad_features.csv'
    if os.path.exists(feat_file):
        rad_data = pd.read_csv(feat_file)
        print(f"[{task_type}] 复用缓存特征 {feat_file}: {rad_data.shape}")
        return rad_data

    images, masks = get_image_mask_from_dir(mydir, images='images', masks='masks')
    diagnose_3d_image_mask_settings(images, masks)

    param_file = get_param('extractor_settings', None)
    radiomics = ConventionalRadiomics(param_file, correctMask=True)
    radiomics.extract(images, masks, labels=mask_id)
    rad_data = radiomics.get_label_data_frame(label=mask_id)
    rad_data.columns = [c.replace('-', '_') for c in rad_data.columns]
    rad_data.to_csv(feat_file, index=False)
    print(f"[{task_type}] 特征提取完成: {rad_data.shape}")
    return rad_data


def _radiomics_ml(rad_data, task_type):
    """对给定特征表跑完整 ML 流程（标准化→筛选→LASSO→多分类器→签名）。"""
    group_info = get_param('dataset_column', 'group')
    labels = [get_param('task_column', 'label')]

    label_data = pd.read_csv('split_info/label_with_group.csv')
    label_data = label_data[['ID', group_info] + labels]

    combined_data = pd.merge(rad_data, label_data, on='ID', how='inner')
    ids = combined_data['ID']
    combined_data = combined_data.drop(['ID'], axis=1)

    data = normalize_df(combined_data, not_norm=labels, group=group_info)
    data = data.dropna(axis=1)

    # 单变量筛选（训练集）
    stats = clinic_stats(
        data[data[group_info] == 'train'],
        stats_columns=list(data.columns[:-2]),
        label_column=labels[0],
        continuous_columns=list(data.columns[:-2]),
    )
    sig_features = list(stats[stats['pvalue'] < 0.05]['feature_name'])
    if len(sig_features) < 2:
        sig_features = [c for c in data.columns if c not in labels and c != group_info]
    sel_feature = sig_features + labels + [group_info]
    data = data[sel_feature]

    # Pearson 去相关（排除 label/group 字符串列）
    feat_cols = [c for c in data.columns if c not in labels and c != group_info]
    pearson_corr = data[data[group_info] == 'train'][feat_cols].corr('pearson')
    sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)

    # mRMR（可选）
    mrmr_n = get_param('mrmr_sel_feature_num', None)
    if mrmr_n is not None:
        X_mrmr = data[data[group_info] == 'train'][sel_feature]
        y_mrmr = data[data[group_info] == 'train'][labels[0]]
        sel_feature = select_feature_mrmr(X_mrmr, y_mrmr, topn=int(mrmr_n))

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
    X_test_data = test_data.drop(labels + [group_info], axis=1)
    column_names = X_data.columns

    from sklearn import linear_model
    alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None)
    plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches='tight')
    plt.close()

    selected_features = []
    for label in labels:
        clf = linear_model.Lasso(alpha=alpha)
        clf.fit(X_data, y_data[label])
        feat_coef = [(fn, c) for fn, c in zip(column_names, clf.coef_) if abs(c) > 1e-6]
        selected_features.append([f for f, _ in feat_coef] or list(column_names))

    X_data = X_data[selected_features[0]]
    X_test_data = X_test_data[selected_features[0]]

    model_names = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees',
                                          'XGBoost', 'LightGBM', 'MLP', 'LR'])
    targets = []
    for l in labels:
        new_models = list(okcomp.comp1.create_clf_model_none_overfit(model_names).values())
        for mn, m in zip(model_names, new_models):
            m.fit(X_data, y_data[l])
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
        targets.append(new_models)

    pred_scores = [[(m.predict_proba(X_data), m.predict_proba(X_test_data)) for m in t]
                   for t in targets]
    for idx, label in enumerate(labels):
        for sm, (train_score, test_score) in zip(model_names, pred_scores[idx]):
            columns = ['ID'] + [f"{label}-{i}" for i in range(test_score.shape[1])]
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            pd.DataFrame(np.concatenate([train_indexes, train_score], axis=1),
                         columns=columns).to_csv(f'results/{task_type}_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, test_score], axis=1),
                         columns=columns).to_csv(f'results/{task_type}_{sm}_test.csv', index=False)

    print(f"Radiomics pipeline ({task_type}) complete.")


def run_radiomics_pipeline(task_type='CT', modal='CT'):
    """单模态影像组学：特征提取 + ML 签名。"""
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)
    rad_data = _extract_features(modal, task_type)
    _radiomics_ml(rad_data, task_type)


def run_fusion(modals=None):
    """多序列特征级融合（CT+DWI 拼接），跑 ML 流程产出融合签名。"""
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)
    modals = modals or get_param('multi_modal', ['CT', 'DWI'])
    task_type = '_'.join(modals)

    frames = []
    for m in modals:
        f = pd.read_csv(f'features/{m}_rad_features.csv')
        f.columns = ['ID'] + [f'{m}_{c}' for c in f.columns if c != 'ID']
        frames.append(f)
    fused = frames[0]
    for f in frames[1:]:
        fused = pd.merge(fused, f, on='ID', how='inner')
    print(f"[{task_type}] 融合特征: {fused.shape}")
    _radiomics_ml(fused, task_type)


if __name__ == '__main__':
    run_patch_dl_training()
    run_radiomics_pipeline(task_type='CT', modal='CT')
    run_fusion()
