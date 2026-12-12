# -*- coding: utf-8 -*-
"""
train.py —— sol36 3D 自动勾画 + 3D 深度学习 + 组学 + 临床融合（训练侧）。

按依赖顺序编排：
  Step0 3D 自动勾画（UNet 分割训练 + 推理）
  Step1 3D DL 训练（resnet101/DenseNet121/ShuffleNet/SimpleViT，迁移学习）
       训练后自动对 train/test 预测，生成 results/DTL_{model}_*.csv
  Step3 3D 深度特征提取（全局池化向量 → PCA → features/dl_features.csv）
  Step4 传统影像组学建模（radiomics → results/Rad_*.csv + features/Rad_rad_features.csv）
  Step5 DL + Rad 融合建模（→ results/DLR_*.csv）

3D 深度学习训练/特征提取调用开源模块 zkey_algo.classification3d（无加密依赖）。
3D 自动勾画调用开源模块 zkey_algo.segmentation3D（无加密依赖）。
"""
import glob
import os
import warnings
from collections import namedtuple

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import get_param
from utils.Radiology import (
    ConventionalRadiomics, diagnose_3d_image_mask_settings, get_image_mask_from_dir
)
from utils.comp1 import (
    normalize_df, select_feature, select_feature_mrmr,
    plot_feature_importance, create_clf_model_none_overfit
)
from utils.stats import clinic_stats
from zkey_algo.custom.utils import print_join_info
import utils as okcomp
from sklearn import linear_model
from sklearn.decomposition import PCA

warnings.filterwarnings("ignore")

ROI_SIZE = [64, 64, 48]
VIT_SETTINGS = {
    'image_size': ROI_SIZE[0],
    'frames': ROI_SIZE[-1],
    'image_patch_size': 16,
    'frame_patch_size': 2,
    'dim': 1024,
    'depth': 6,
    'heads': 8,
    'mlp_dim': 2048,
    'dropout': 0.1,
    'emb_dropout': 0.1,
}


# ===== Step1: 3D DL 训练 =====
def step1_dl_train():
    from zkey_algo.classification3d.run_classification3d import main as clf_main3d

    model_names = get_param('model_names', ['resnet101', 'DenseNet121', 'ShuffleNet', 'SimpleViT'])
    for model_name in model_names:
        params = dict(
            train=get_param('train_file', None),
            val=get_param('val_file', None),
            labels_file='labels.txt',
            data_pattern=get_param('data_pattern', None),
            model_name=model_name,
            roi_size=get_param('roi_size', ROI_SIZE),
            batch_size=get_param('batch_size', 4),
            epochs=get_param('epoch', 3),
            init_lr=0.001,
            optimizer='adam',
            model_root=get_param('model_root', 'dl_models'),
            n_classes=get_param('n_classes', 2),
            in_channels=1,
            vit_settings=VIT_SETTINGS,
            normalize_method='zscore',
            workers=0,
        )
        Args = namedtuple("Args", params)
        clf_main3d(Args(**params))


# ===== Step3: 3D DL 深度特征提取 =====
def step3_feature_extract():
    from zkey_algo.classification3d.eval_classification3d import init_from_zkey3d, extract_features

    model_name = get_param('sel_dl_model_name', 'DenseNet121')
    model_root = get_param('model_root', 'dl_models')
    data_pattern = get_param('data_pattern')
    os.makedirs('features', exist_ok=True)

    viz_dir = os.path.join(model_root, model_name, 'viz')
    model, class_names, device = init_from_zkey3d(viz_dir)

    # 样本 = label 文件中的 ID（保证与下游一致）
    label_data = pd.read_csv(get_param('label_file', 'split_info/label-RND-0.csv'))
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    ids = label_data['ID'].tolist()
    sample_paths = [os.path.join(data_pattern, i) for i in ids]

    n_comp = int(get_param('pca_components', 32))
    _, features = extract_features(model, sample_paths, device, pca_components=None)
    if features.size == 0:
        raise RuntimeError("[train] 3D 特征提取为空，请检查模型与数据")

    n_comp = max(1, min(n_comp, features.shape[0], features.shape[1]))
    # 用 numpy SVD 做 PCA（避免 sklearn PCA 在多线程 BLAS 下偶发卡死）
    X = features.astype(np.float64)
    Xc = X - X.mean(axis=0)
    _, _, Vt = np.linalg.svd(Xc, full_matrices=False)
    compressed = (Xc @ Vt[:n_comp].T).astype(np.float32)
    cm = pd.DataFrame(compressed, columns=[f'DL_{i}' for i in range(n_comp)])
    cm['ID'] = ids
    cm = cm[['ID'] + [f'DL_{i}' for i in range(n_comp)]]
    cm.to_csv('features/dl_features.csv', index=False)
    cm.to_csv(f'features/{model_name}_compress_features.csv', index=False)
    print(f"[train] dl_features.csv: {cm.shape}")


# ===== 通用：特征建模（Step4/Step5 共用） =====
def _radiomics_modeling(feature_data, task_type, labels, group_info, labelf):
    label_data = pd.read_csv(labelf)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data = label_data[['ID', group_info] + labels]

    combined_data = pd.merge(feature_data, label_data, on=['ID'], how='inner')
    ids = combined_data['ID']
    combined_data = combined_data.drop(['ID'], axis=1)

    data = normalize_df(combined_data, not_norm=labels, group=group_info)
    data = data.dropna(axis=1)

    stats_result = clinic_stats(data[data['group'] == 'train'],
                                stats_columns=list(data.columns[:-2]),
                                label_column=labels[0],
                                continuous_columns=list(data.columns[:-2]))
    sel_feature = list(stats_result[stats_result['pvalue'] < 0.05]['feature_name']) + labels + [group_info]
    if len(sel_feature) <= len(labels) + 1:
        sel_feature = list(data.columns)
    data = data[sel_feature]

    pearson_corr = data[data['group'] == 'train'][
        [c for c in data.columns if c not in labels + [group_info]]].corr('pearson')
    sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    mrmr_num = get_param('mrmr_sel_feature_num', None)
    if mrmr_num is not None:
        sel_feature = select_feature_mrmr(
            data[data['group'] == 'train'][sel_feature + labels], num_features=mrmr_num)
    sel_feature += labels + [group_info]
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
    print(f"[train] {task_type} 训练集 {X_data.shape}，测试集 {X_test_data.shape}")

    # 用 sklearn LassoCV 选 alpha（比手写 100×5 网格快，且避免多线程 BLAS 卡顿）
    from sklearn.linear_model import LassoCV
    alpha = 0.01
    for label in labels:
        lcv = LassoCV(cv=5, max_iter=3000, n_alphas=50, random_state=0)
        lcv.fit(X_data, y_data[label])
        alpha = float(lcv.alpha_)
        break
    plt.figure()
    plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches='tight')
    plt.close()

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
    if not selected_features[0]:
        selected_features = [list(column_names)]
        print(f"[train] {task_type} LASSO 无选中特征，退化为全部特征")

    X_data = X_data[selected_features[0]]
    X_test_data = X_test_data[selected_features[0]]

    model_names = get_param('ml_models',
                            ['SVM', 'KNN', 'RandomForest', 'ExtraTrees',
                             'XGBoost', 'LightGBM', 'MLP', 'LR'])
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
    print(f"[train] {task_type} 建模完成，模型数={len(model_names)}")


# ===== Step4: 传统影像组学建模 =====
def step4_radiomics():
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    mydir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', os.path.join(mydir, 'label.csv'))
    labels = [get_param('task_column', 'label')]

    param_file = get_param('extractor_settings', None)
    images, masks = get_image_mask_from_dir(mydir, images='images', masks='masks')
    diagnose_3d_image_mask_settings(images, masks)

    feat_file = 'features/Rad_rad_features.csv'
    if os.path.exists(feat_file):
        rad_data = pd.read_csv(feat_file, header=0)
    else:
        radiomics = ConventionalRadiomics(param_file, correctMask=True)
        radiomics.extract(images, masks, workers=1, labels=1)
        rad_data = radiomics.get_label_data_frame(label=1)
        rad_data.columns = [f"{c.replace('-', '_')}" if c != 'ID' else c for c in rad_data.columns]
        rad_data.to_csv(feat_file, header=True, index=False)

    _radiomics_modeling(rad_data, 'Rad', labels, group_info, labelf)


# ===== Step5: DL + Rad 融合建模 =====
def step5_dlr():
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    labels = [get_param('task_column', 'label')]

    combined_feature_file = get_param('combined_feature_file', None)
    if combined_feature_file and os.path.exists(combined_feature_file):
        combined_features = pd.read_csv(combined_feature_file)
    else:
        dl_features = pd.read_csv('features/dl_features.csv')
        rad_features = pd.read_csv('features/Rad_rad_features.csv')
        print_join_info(dl_features, rad_features)
        combined_features = pd.merge(dl_features, rad_features, on='ID', how='inner')

    _radiomics_modeling(combined_features, 'DLR', labels, group_info, labelf)


# ===== Step0: 3D 自动勾画（分割训练 + 推理） =====
def step0_segmentation():
    from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import inference as inference3d
    from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import init as init3d
    from zkey_algo.segmentation3D.modelzoo.run_3dsegmentation import main as seg_main

    my_dir = get_param('seg_data_root', 'E:/kunai/data/imaging/CT')
    roi_size = get_param('seg_roi_size', [48, 48, 16])
    num_classes = int(get_param('seg_num_classes', 2))
    model_name = get_param('seg_model_name', 'UNet')
    save_dir = get_param('seg_save_dir', 'seg_models')

    class Params:
        train = get_param('seg_data_root', 'E:/kunai/data/imaging/CT')
        valid = None
        val_size = 0.1
        roi_size = get_param('seg_roi_size', [48, 48, 16])
        num_classes = int(get_param('seg_num_classes', 2))
        j = 0
        model_name = get_param('seg_model_name', 'UNet')
        init_lr = 0.001
        batch_size = 4
        iters_verbose = 10
        epochs = int(get_param('seg_epochs', 3))
        optimizer = 'Adamax'
        val_interval = 4
        cached_ratio = 0
        gpu = '0'
        save_dir = get_param('seg_save_dir', 'seg_models')
        max2use = get_param('seg_max2use', None)

    seg_main(Params)

    data = glob.glob(os.path.join(my_dir, 'images', '*.nii.gz'))
    m, t, d = init3d(model_name,
                     model_path=os.path.join(save_dir, model_name, f'{model_name}.pth'),
                     num_classes=num_classes)
    infer_dir = os.path.join(save_dir, model_name, 'infer')
    inference3d(data, m, t, d, roi_size=roi_size, save_dir=infer_dir)
    print(f"[train] 3D 自动勾画推理完成：{len(data)} 样本 -> {infer_dir}")


def run_all():
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    print("=" * 60)
    print("[train] Step0: 3D 自动勾画")
    step0_segmentation()

    print("[train] Step1: 3D DL 训练")
    step1_dl_train()

    print("[train] Step3: 3D DL 深度特征提取")
    step3_feature_extract()

    print("[train] Step4: 传统组学建模")
    step4_radiomics()

    print("[train] Step5: DL+Rad 融合建模")
    step5_dlr()
    print("=" * 60)
    print("[train] 全部完成")


if __name__ == '__main__':
    run_all()
