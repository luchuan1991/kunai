"""
Training pipeline for sol35: 2D 深度（迁移）学习 + 传统组学 - 多分类 - 临床 - 拆分二分类对比。

train 模式依次：
    1) 组学建模（Radiomics，多分类，复用预提取特征避免慢速重提取）；
    2) resnet18 多分类训练（DL）；
    3) DLR 后融合（Radiomics + DL 预测分数）。
（Clinical 建模与 Combined 融合放在 eval 模式，依赖 Clinical 结果。）
"""
import os
import warnings
from glob import glob

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import get_param  # unified config loader
from utils.comp1 import normalize_df, select_feature, plot_feature_importance
from utils.stats import clinic_stats
import utils as okcomp

warnings.filterwarnings('ignore')
plt.rcParams['figure.dpi'] = 300


# ===== Step 1: 组学建模（多分类） =====

def run_radiomics(task_type='Radiomics'):
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    mydir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    labels = [get_param('task_column', 'label')]

    # 特征：优先缓存 -> 预提取 -> 现场提取
    feat_file = f'features/{task_type}_features.csv'
    if os.path.exists(feat_file):
        rad_data = pd.read_csv(feat_file)
    else:
        pre_extracted = os.path.join(mydir, 'rad_features.csv')
        if os.path.exists(pre_extracted):
            rad_data = pd.read_csv(pre_extracted)
            rad_data.columns = [c.replace('-', '_') for c in rad_data.columns]
            rad_data.to_csv(feat_file, index=False)
        else:
            from utils.Radiology import (
                ConventionalRadiomics, get_image_mask_from_dir,
                diagnose_3d_image_mask_settings)
            images, masks = get_image_mask_from_dir(mydir, images='images', masks='masks')
            diagnose_3d_image_mask_settings(images, masks)
            radiomics = ConventionalRadiomics(get_param('extractor_settings', None), correctMask=True)
            radiomics.extract(images, masks, labels=get_param('mask_id', 1))
            rad_data = radiomics.get_label_data_frame(label=get_param('mask_id', 1))
            rad_data.columns = [c.replace('-', '_') for c in rad_data.columns]
            rad_data.to_csv(feat_file, index=False)

    label_data = pd.read_csv(labelf)
    label_data['ID'] = label_data['ID'].astype(str).map(
        lambda x: f"{x}.nii.gz" if not (x.endswith('.nii.gz') or x.endswith('.nii')) else x)
    label_data = label_data[['ID', group_info] + labels]

    combined_data = pd.merge(rad_data, label_data, on='ID', how='inner')
    ids = combined_data['ID']
    combined_data = combined_data.drop(['ID'], axis=1)

    data = normalize_df(combined_data, not_norm=labels, group=group_info)
    data = data.dropna(axis=1)

    # p 值筛选（无显著变量退化到全变量）
    stats = clinic_stats(data[data[group_info] == 'train'],
                         stats_columns=list(data.columns[:-2]),
                         label_column=labels[0],
                         continuous_columns=list(data.columns[:-2]))
    sig = list(stats[stats['pvalue'] < 0.05]['feature_name'])
    if not sig:
        sig = [c for c in data.columns if c not in labels + [group_info]]
    data = data[sig + labels + [group_info]]

    # 相关系数去冗余
    feats = [c for c in data.columns if c not in labels + [group_info]]
    pearson_corr = data[data[group_info] == 'train'][feats].corr('pearson')
    sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    if not sel_feature:
        sel_feature = feats
    sel_data = data[sel_feature + labels + [group_info]]

    train_data = sel_data[sel_data[group_info] == 'train'].reset_index(drop=True)
    train_ids = ids[train_data.index]
    y_data = train_data[labels]
    X_data = train_data.drop(labels + [group_info], axis=1)

    test_data = sel_data[sel_data[group_info] != 'train'].reset_index(drop=True)
    test_ids = ids[test_data.index]
    y_test_data = test_data[labels]
    X_test_data = test_data.drop(labels + [group_info], axis=1)

    column_names = list(X_data.columns)
    print(f"训练集样本数：{X_data.shape}, 测试集样本数：{X_test_data.shape}")

    # Lasso 特征选择
    from sklearn import linear_model
    alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None)
    selected_features = []
    for label in labels:
        clf = linear_model.Lasso(alpha=alpha)
        clf.fit(X_data, y_data[label])
        feat_coef = [(fn, c) for fn, c in zip(column_names, clf.coef_) if abs(c) > 1e-6]
        selected_features.append([f for f, _ in feat_coef] or column_names)

    X_data = X_data[selected_features[0]]
    X_test_data = X_test_data[selected_features[0]]

    model_names = list(get_param('ml_models', None))
    targets = []
    for l in labels:
        new_models = okcomp.comp1.create_clf_model_none_overfit(model_names)
        model_names = list(new_models.keys())
        for mn, m in new_models.items():
            m.fit(X_data, y_data[l])
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
            plot_feature_importance(m, selected_features[0], save_dir='img', prefix=f'{task_type}_')
            plt.close()
        targets.append(list(new_models.values()))

    # 保存每类概率结果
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

    print(f'Radiomics pipeline ({task_type}) complete.')
    return selected_features


# ===== Step 2.1: DL 多分类训练 =====

def run_dl():
    from zkey_algo.classification.run_classification import main as clf_main
    from collections import namedtuple

    params = dict(
        train=get_param('train_file', None),
        valid=get_param('val_file', None),
        labels_file='split_info/labels.txt',
        data_pattern=get_param('data_pattern', None),
        j=0,
        max2use=None,
        val_max2use=None,
        batch_balance=False,
        normalize_method='imagenet',
        model_name=get_param('model_name', 'resnet50'),
        vit_settings={'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 768},
        gpus=[0],
        batch_size=16,
        epochs=get_param('epoch', 50),
        init_lr=0.01,
        optimizer='sgd',
        retrain=None,
        model_root=get_param('model_root', 'dl_models'),
        add_date=False,
        iters_start=0,
        iters_verbose=1,
        save_per_epoch=False,
        pretrained=True,
    )
    Args = namedtuple('Args', params)
    clf_main(Args(**params))
    print('DL training complete.')


# ===== 融合工具 =====

def _load_dl_proba():
    """读取 DL 每类概率（BST_TRAIN + BST_VAL 拼接），ID 映射回 .nii.gz。"""
    model_root = get_param('model_root', 'dl_models')
    model_name = get_param('model_name', 'resnet18')
    n_cls = len(get_param('label_mapping', {}))
    prefix = os.path.join(model_root, model_name, 'viz', 'BST_*_RESULTS.csv')
    files = glob(prefix)
    if not files:
        raise FileNotFoundError(f'未找到 DL 概率结果: {prefix}')
    dl = pd.concat([pd.read_csv(f) for f in files], axis=0)
    dl = dl.rename(columns={'fpath': 'ID'})
    dl['ID'] = dl['ID'].map(lambda x: os.path.splitext(os.path.basename(x))[0] + '.nii.gz')
    rename = {f'label-{i}': f'DL2D_Pred{i}' for i in range(n_cls)}
    dl = dl.rename(columns=rename)
    return dl[['ID'] + [f'DL2D_Pred{i}' for i in range(n_cls)]]


def _load_model_pred(mn):
    """读取某来源模型的预测结果（train+test 拼接），列重命名为 {mn}_Pred{i}。"""
    sel_model = get_param('sel_model', {})
    if mn == 'DL2D':
        return _load_dl_proba()
    sm = sel_model.get(mn, 'LR')
    df = pd.concat([pd.read_csv(f'results/{mn}_{sm}_train.csv'),
                    pd.read_csv(f'results/{mn}_{sm}_test.csv')], axis=0)
    df.columns = ['ID'] + [f'{mn}_Pred{i}' for i in range(df.shape[1] - 1)]
    df['ID'] = df['ID'].astype(str)
    return df


def _train_fusion(task_type, source_models):
    """把若干来源的预测分数融合后重新建模（多分类），保存 results/{task_type}_*_{train,test}.csv。"""
    task = get_param('task_column', 'label')
    group_info = get_param('dataset_column', 'group')
    labels = [task]
    label_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')

    first = _load_model_pred(source_models[0])
    for mn in source_models[1:]:
        first = first.merge(_load_model_pred(mn), on='ID', how='inner')
    label_data = pd.read_csv(label_file)
    label_data['ID'] = label_data['ID'].astype(str)
    structured = first.merge(label_data, on='ID', how='inner')
    ids = structured['ID']
    structured = structured.drop(['ID'], axis=1)

    train_data = structured[structured[group_info] == 'train'].reset_index(drop=True)
    train_ids = ids[train_data.index]
    y_data = train_data[labels]
    X_data = train_data.drop(labels + [group_info], axis=1)

    test_data = structured[structured[group_info] != 'train'].reset_index(drop=True)
    test_ids = ids[test_data.index]
    y_test_data = test_data[labels]
    X_test_data = test_data.drop(labels + [group_info], axis=1)

    model_names = list(get_param('ml_models', None))
    targets = []
    for l in labels:
        new_models = okcomp.comp1.create_clf_model_none_overfit(model_names)
        model_names = list(new_models.keys())
        for mn, m in new_models.items():
            m.fit(X_data, y_data[l])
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

    print(f'{task_type} fusion complete.')


# ===== Step 4.1: DLR 后融合（Radiomics + DL） =====

def run_dlr():
    _train_fusion('DLR', ['Radiomics', 'DL2D'])


# ===== 编排 =====

def run(config='config.yaml'):
    print('===== [train] 1/3 组学建模 =====')
    run_radiomics('Radiomics')
    print('===== [train] 2/3 DL 训练 =====')
    run_dl()
    print('===== [train] 3/3 DLR 后融合 =====')
    run_dlr()
    print('===== [train] 全部完成 =====')


if __name__ == '__main__':
    run()
