# -*- coding: utf-8 -*-
"""
train.py —— sol28 Step1/3/4/5/5b：DL 训练 + 深度特征提取 + 传统组学 + DL+Rad 融合 + ZkeyNet 融合。

内部已按依赖顺序编排：
  Step1  DL 训练（resnet101，迁移学习）→ dl_models/resnet101/best_model.pth
  Step1b DTL 预测结果转换（BST_*_RESULTS.txt → results/DTL_resnet101_*.csv）
  Step3  DL 深度特征提取（avgpool → 2048 维 + PCA 8 维）
  Step4  传统影像组学建模（radiomics → results/Rad_*.csv）
  Step5  DL + Rad 融合建模（→ results/DLR_*.csv）
  Step5b 三模态（临床 + 组学 + DL）ZkeyNet 融合（→ dl_models/DLRZkeyNet/ + results/DLRZkey_*.csv）
"""
import os
import warnings

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import get_param
from utils.comp1 import (
    normalize_df, select_feature, select_feature_mrmr,
    plot_feature_importance, create_clf_model_none_overfit
)
from utils.stats import clinic_stats
from zkey_algo.custom.utils import print_join_info
import utils as okcomp
from sklearn import linear_model

warnings.filterwarnings("ignore")


# ===== Step1: DL 训练 =====
def step1_dl_train():
    from zkey_algo.classification.run_classification import main as clf_main
    from collections import namedtuple

    train_f = get_param('train_file', 'split_info/train-RND-0.txt')
    val_f = get_param('val_file', 'split_info/val-RND-0.txt')
    data_pattern = get_param('data_pattern')
    model_name = get_param('model_name', 'resnet101')

    params = dict(
        train=train_f,
        valid=val_f,
        labels_file='split_info/labels.txt',
        data_pattern=data_pattern,
        j=0,
        max2use=None,
        val_max2use=None,
        batch_balance=False,
        normalize_method='imagenet',
        model_name=model_name,
        vit_settings={'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 768},
        gpus=[0],
        batch_size=32,
        epochs=get_param('epoch', 3),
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
    Args = namedtuple("Args", params)
    clf_main(Args(**params))


# ===== Step1b: DTL 预测结果转换 =====
def step1b_dtl_convert():
    model_name = get_param('model_name', 'resnet101')
    model_root = get_param('model_root', 'dl_models')
    viz_dir = os.path.join(model_root, model_name, 'viz')
    os.makedirs('results', exist_ok=True)

    for src_name, dst_tag in [('BST_TRAIN_RESULTS.txt', 'train'),
                              ('BST_VAL_RESULTS.txt', 'test')]:
        src = os.path.join(viz_dir, src_name)
        if not os.path.exists(src):
            print(f"[train] 警告：{src} 不存在，跳过 DTL {dst_tag} 转换")
            continue
        rows = []
        with open(src, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split('\t')
                if len(parts) < 4:
                    continue
                fn, ps, pl = parts[0], float(parts[1]), int(parts[2])
                p1 = ps if pl == 1 else 1.0 - ps
                p0 = 1.0 - p1
                nid = fn.replace('.png', '.nii.gz')
                rows.append((nid, p0, p1))
        df = pd.DataFrame(rows, columns=['ID', 'label-0', 'label-1'])
        out = f'results/DTL_{model_name}_{dst_tag}.csv'
        df.to_csv(out, index=False)
        print(f"[train] {out}: {df.shape}")


# ===== Step3: DL 深度特征提取 =====
def step3_feature_extract():
    model_name = get_param('model_name', 'resnet101')
    model_root = get_param('model_root', 'dl_models')
    data_pattern = get_param('data_pattern')
    os.makedirs('features', exist_ok=True)

    from utils.comp2 import init_from_zkey, print_feature_hook, reg_hook_on_module, extract
    from functools import partial

    model, transformer, device = init_from_zkey(os.path.join(model_root, model_name, 'viz'))

    samples = [os.path.join(data_pattern, f) for f in os.listdir(data_pattern)
               if f.endswith('.png')]
    samples.sort()
    print(f"[train] 特征提取样本数：{len(samples)}")

    raw_csv = f'features/{model_name}_features_raw.csv'
    with open(raw_csv, 'w', encoding='utf-8') as outfile:
        hook = partial(print_feature_hook, fp=outfile)
        handle = reg_hook_on_module(model, 'avgpool', hook)
        extract(samples, model, transformer, device, fp=outfile)
        handle.remove()

    features = pd.read_csv(raw_csv, header=None)
    features.columns = ['ID'] + [f'DL_{i}' for i in range(features.shape[1] - 1)]
    n_full = features.shape[1] - 1
    print(f"[train] 原始特征维度：{n_full}")

    # 2048 维原始特征（ID 转 .nii.gz，供 ZkeyNet 融合）
    full = features.copy()
    full['ID'] = full['ID'].map(lambda x: str(x).replace('.png', '.nii.gz'))
    full.to_csv(f'features/{model_name}_features.csv', index=False)

    # PCA 压缩（numpy SVD，避免 sklearn PCA 在部分 Windows 环境 BLAS 死锁）
    n_comp = int(get_param('pca_components', 8))
    feats = features.drop(columns=['ID'])
    n_comp = max(1, min(n_comp, feats.shape[0], feats.shape[1]))
    X = feats.values.astype(np.float64)
    X_centered = X - X.mean(axis=0)
    U, S, _ = np.linalg.svd(X_centered, full_matrices=False)
    compressed = U[:, :n_comp] * S[:n_comp]
    cm = pd.DataFrame(compressed, columns=[f'DL_{i}' for i in range(n_comp)])
    cm['ID'] = features['ID'].map(lambda x: str(x).replace('.png', '.nii.gz'))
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

    # t-test 初筛
    stats_result = clinic_stats(data[data['group'] == 'train'],
                                stats_columns=list(data.columns[:-2]),
                                label_column=labels[0],
                                continuous_columns=list(data.columns[:-2]))
    sel_feature = list(stats_result[stats_result['pvalue'] < 0.05]['feature_name']) + labels + [group_info]
    if len(sel_feature) <= len(labels) + 1:
        sel_feature = list(data.columns)
    data = data[sel_feature]

    # 相关性去冗余（排除 group 字符串列）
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

    feat_file = 'features/rad_features.csv'
    if not os.path.exists(feat_file):
        # 优先复用预提取的组学特征（避免重新跑 pyradiomics，耗时 8-10 分钟）
        src = os.path.join(mydir, 'rad_features.csv')
        if os.path.exists(src):
            import shutil
            shutil.copy(src, feat_file)
            print(f"[train] 复用预提取组学特征：{src} -> {feat_file}")
        else:
            from utils.Radiology import (
                ConventionalRadiomics, diagnose_3d_image_mask_settings, get_image_mask_from_dir
            )
            param_file = get_param('extractor_settings', None)
            images, masks = get_image_mask_from_dir(mydir, images='images', masks='masks')
            diagnose_3d_image_mask_settings(images, masks)
            radiomics = ConventionalRadiomics(param_file, correctMask=True)
            radiomics.extract(images, masks, workers=1, labels=1)
            rad_data = radiomics.get_label_data_frame(label=1)
            rad_data.columns = [c.replace('-', '_') if c != 'ID' else c for c in rad_data.columns]
            rad_data.to_csv(feat_file, header=True, index=False)

    rad_data = pd.read_csv(feat_file, header=0)
    rad_data.columns = [c.replace('-', '_') if c != 'ID' else c for c in rad_data.columns]
    print(f"[train] 组学特征：{rad_data.shape}")
    _radiomics_modeling(rad_data, 'Rad', labels, group_info, labelf)


# ===== Step5: DL + Rad 融合建模 =====
def step5_dlr():
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', 'split_info/label-RND-0.csv')
    labels = [get_param('task_column', 'label')]

    combined_feature_file = get_param('combined_feature_file', None)
    if combined_feature_file and os.path.exists(combined_feature_file):
        combined_features = pd.read_csv(combined_feature_file)
    else:
        dl_features = pd.read_csv('features/dl_features.csv')
        rad_features = pd.read_csv('features/rad_features.csv')
        print_join_info(dl_features, rad_features)
        combined_features = pd.merge(dl_features, rad_features, on='ID', how='inner')

    _radiomics_modeling(combined_features, 'DLR', labels, group_info, labelf)


# ===== Step5b: 三模态（临床 + 组学 + DL）ZkeyNet 融合 =====
def step5b_zkeynet():
    from zkey_algo.structure_dnn.run_structure_ZkeyNet import main as zkey_main
    from collections import namedtuple

    os.makedirs('features', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    group_info = get_param('dataset_column', 'group')
    task = get_param('task_column', 'label')

    def _norm_id(x):
        x = str(x)
        if x.endswith('.nii.gz') or x.endswith('.nii'):
            return x
        return x.replace('.png', '.nii.gz')

    # 读 label（含 group）
    label_df = pd.read_csv(get_param('label_file', 'split_info/label-RND-0.csv'))
    label_df['ID'] = label_df['ID'].map(_norm_id)
    label_df = label_df[['ID', task, group_info]]

    # 三个分支特征
    clin = pd.read_csv(get_param('clinic_file', 'E:/kunai/data/imaging/CT/clinical.csv'))
    clin['ID'] = clin['ID'].map(_norm_id)

    rad = pd.read_csv('features/rad_features.csv')
    rad.columns = [c.replace('-', '_') for c in rad.columns]
    rad['ID'] = rad['ID'].map(_norm_id)

    dl_file = f'features/{get_param("model_name", "resnet101")}_features.csv'
    if not os.path.exists(dl_file):
        print(f"[train] Step5b 跳过：{dl_file} 不存在（需先跑 Step3）")
        return
    dl = pd.read_csv(dl_file)
    dl['ID'] = dl['ID'].map(_norm_id)

    # 按 ID 对齐三模态 + label
    merged = (clin.merge(rad, on='ID', how='inner')
              .merge(dl, on='ID', how='inner')
              .merge(label_df, on='ID', how='inner'))
    if merged.empty:
        print("[train] Step5b 跳过：三模态按 ID 对齐后为空")
        return
    clin_cols = [c for c in clin.columns if c != 'ID']
    rad_cols = [c for c in rad.columns if c != 'ID']
    dl_cols = [c for c in dl.columns if c != 'ID']
    print(f"[train] Step5b 对齐样本：{merged.shape[0]}，临床 {len(clin_cols)} / 组学 {len(rad_cols)} / DL {len(dl_cols)}")

    # 标准化（train fit；DL 特征原方案 norm=False，不标准化）
    from sklearn.preprocessing import StandardScaler
    train_mask = merged[group_info] == 'train'
    for cols in (clin_cols, rad_cols):
        sc = StandardScaler()
        sc.fit(merged.loc[train_mask, cols].values)
        merged[cols] = sc.transform(merged[cols].values)

    def _dump(cols, name):
        merged[['ID'] + cols + [task]].to_csv(f'features/zkey_{name}.csv', index=False)

    _dump(clin_cols, 'clinical')
    _dump(rad_cols, 'radiomics')
    _dump(dl_cols, 'deeplearning')

    input_settings = {
        'Clinical': {'feature_file': 'features/zkey_clinical.csv', 'input_dim': len(clin_cols),
                     'hidden_unit': [64, 32, 16, 8, 8], 'dropout': 0.2},
        'Radiomics': {'feature_file': 'features/zkey_radiomics.csv', 'input_dim': len(rad_cols),
                      'hidden_unit': [256, 512, 128, 32], 'dropout': 0.4},
        'DeepLearning': {'feature_file': 'features/zkey_deeplearning.csv', 'input_dim': len(dl_cols),
                         'hidden_unit': [2048, 128, 32], 'dropout': 0.5},
    }
    task_settings = {
        task: {'label_file': get_param('label_file', 'split_info/label-RND-0.csv'),
               'type': 'clf', 'num_classes': 2, 'weights': 1},
    }
    model_root = os.path.join(get_param('model_root', 'dl_models'), 'DLRZkeyNet')
    params = dict(input_settings=input_settings,
                  task_settings=task_settings,
                  fusion_settings={'hidden_unit': [16, 32, 16], 'dropout': 0.1},
                  trans_dim=32,
                  batch_size=32,
                  epochs=8,
                  init_lr=0.01,
                  optimizer='sgd',
                  retrain='',
                  model_root=model_root,
                  add_date=False,
                  iters_start=0,
                  iters_verbose=1,
                  save_per_epoch=True)
    Args = namedtuple("Args", params)
    net = zkey_main(Args(**params))
    print(f"[train] Step5b ZkeyNet 融合训练完成 -> {model_root}")

    # 用训练好的 ZkeyNet 对 train/test 预测，生成 DLRZkey 结果
    try:
        import torch
        net.train(False)  # eval 模式（关闭 dropout）
        with torch.no_grad():
            for tag, mask in [('train', merged[group_info] == 'train'),
                              ('test', merged[group_info] != 'train')]:
                inputs = {
                    'Clinical': torch.tensor(merged.loc[mask, clin_cols].values, dtype=torch.float32),
                    'Radiomics': torch.tensor(merged.loc[mask, rad_cols].values, dtype=torch.float32),
                    'DeepLearning': torch.tensor(merged.loc[mask, dl_cols].values, dtype=torch.float32),
                }
                logits = net.forward(inputs)
                proba = torch.softmax(logits, dim=1).cpu().numpy()
                out = pd.DataFrame({'ID': merged.loc[mask, 'ID'].values,
                                    f'{task}-0': proba[:, 0], f'{task}-1': proba[:, 1]})
                out.to_csv(f'results/DLRZkey_{tag}.csv', index=False)
        print("[train] Step5b 预测结果 -> results/DLRZkey_{train,test}.csv")
    except Exception as e:
        print(f"[train] Step5b 预测结果生成失败（不影响主流程）：{e}")


if __name__ == '__main__':
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    print("=" * 60)
    print("[train] Step1: DL 训练")
    step1_dl_train()

    print("[train] Step1b: DTL 结果转换")
    step1b_dtl_convert()

    print("[train] Step3: DL 特征提取")
    step3_feature_extract()

    print("[train] Step4: 传统组学建模")
    step4_radiomics()

    print("[train] Step5: DL+Rad 融合建模")
    step5_dlr()

    print("[train] Step5b: 三模态 ZkeyNet 融合")
    step5b_zkeynet()
    print("=" * 60)
    print("[train] 全部完成")
