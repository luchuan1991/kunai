"""
train.py — sol34 ZkeyNet+ 多模态融合：4 模态特征提取 + 传统签名 + ZkeyNet 融合。

四模态：
- Clinical：临床特征（8 维）
- Text：中医问诊文本 TF-IDF（char n-gram）→ PCA 64 维
- Habitat：影像组学特征（复用 rad_features.csv，107 维）
- DL2D：torchvision 预训练 resnet50（CPU 推理）avgpool 特征 → PCA 107 维

流程：提取 4 模态特征 → 传统签名（Text/Habitat/DL2D 各训 sklearn 模型）
→ ZkeyNet（Transformer 融合 4 模态）。
"""
import os
import warnings
from collections import namedtuple

import numpy as np
import pandas as pd
import joblib
import matplotlib.pyplot as plt

from config import get_param
from utils.comp1 import (
    compress_df_feature, normalize_df, select_feature, plot_feature_importance,
)

warnings.filterwarnings('ignore')
plt.rcParams['figure.dpi'] = 100


def _norm_id(series):
    return series.astype(str).map(
        lambda x: x if x.endswith(('.nii.gz', '.nii')) else f"{x}.nii.gz")


# --------------------------------------------------------------------------- #
# 传统 ML 算法字典（11 个）
# --------------------------------------------------------------------------- #
def _build_models(model_names):
    models = {}
    for name in model_names:
        name = str(name).strip()
        if name == 'SVM':
            from sklearn.svm import SVC
            models[name] = SVC(probability=True, C=0.5, random_state=0)
        elif name == 'KNN':
            from sklearn.neighbors import KNeighborsClassifier
            models[name] = KNeighborsClassifier(n_neighbors=7)
        elif name == 'RandomForest':
            from sklearn.ensemble import RandomForestClassifier
            models[name] = RandomForestClassifier(n_estimators=60, max_depth=6, random_state=0)
        elif name == 'ExtraTrees':
            from sklearn.ensemble import ExtraTreesClassifier
            models[name] = ExtraTreesClassifier(n_estimators=60, max_depth=6, random_state=0)
        elif name == 'XGBoost':
            from xgboost import XGBClassifier
            models[name] = XGBClassifier(eval_metric='logloss', max_depth=4, n_estimators=60, random_state=0)
        elif name == 'LightGBM':
            from lightgbm import LGBMClassifier
            models[name] = LGBMClassifier(verbose=-1, max_depth=4, n_estimators=60, random_state=0)
        elif name == 'MLP':
            from sklearn.neural_network import MLPClassifier
            models[name] = MLPClassifier(max_iter=500, hidden_layer_sizes=(16,), alpha=0.01, random_state=0)
        elif name == 'GradientBoosting':
            from sklearn.ensemble import GradientBoostingClassifier
            models[name] = GradientBoostingClassifier(n_estimators=60, max_depth=3, random_state=0)
        elif name == 'NaiveBayes':
            from sklearn.naive_bayes import GaussianNB
            models[name] = GaussianNB()
        elif name == 'AdaBoost':
            from sklearn.ensemble import AdaBoostClassifier
            models[name] = AdaBoostClassifier(n_estimators=60, random_state=0)
        else:
            from sklearn.linear_model import LogisticRegression
            models[name] = LogisticRegression(max_iter=1000, C=0.5, solver='lbfgs', random_state=0)
    return models


# --------------------------------------------------------------------------- #
# 1. 文本特征：TF-IDF → PCA
# --------------------------------------------------------------------------- #
def extract_text_features():
    from sklearn.feature_extraction.text import TfidfVectorizer

    os.makedirs('features', exist_ok=True)
    text_file = get_param('text_file', 'E:/kunai/data/structured/complaint.csv')
    text = pd.read_csv(text_file, dtype={'ID': str})
    text['ID'] = _norm_id(text['ID'])

    analysis_columns = get_param('analysis_columns')
    if not analysis_columns:
        analysis_columns = [c for c in text.columns if c != 'ID']

    max_feat = int(get_param('tfidf_max_features', 500) or 500)
    vec = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 3),
                          max_features=max_feat, min_df=2, sublinear_tf=True)
    frames = []
    for col in analysis_columns:
        X = vec.fit_transform(text[col].fillna('').astype(str))
        names = [f"{col}_{w}" for w in vec.get_feature_names_out()]
        df = pd.DataFrame(X.toarray(), columns=names)
        df.insert(0, 'ID', text['ID'].values)
        frames.append(df)

    features = frames[0]
    for f in frames[1:]:
        features = features.merge(f, on='ID', how='outer')

    dim = int(get_param('text_pca_dim', 64) or 64)
    cm = compress_df_feature(features=features, dim=dim, prefix='TEXT_', not_compress='ID')
    cm.to_csv('features/text_compress_features.csv', index=False, encoding='utf-8-sig')
    print(f"[Text] 文本特征 {features.shape} -> PCA {dim} 维 -> features/text_compress_features.csv")
    return cm


# --------------------------------------------------------------------------- #
# 2. DL2D 特征：预训练 resnet50（CPU 推理）avgpool → PCA
# --------------------------------------------------------------------------- #
def extract_dl2d_features():
    from zkey_algo.custom.components.comp2 import (
        init_from_model, extract, print_feature_hook, reg_hook_on_module,
    )

    os.makedirs('features', exist_ok=True)
    img_dir = get_param('dl_image_dir', 'E:/kunai/data/imaging/CT/crop2d')
    model_name = get_param('dl_model_name', 'resnet50')

    out_csv = 'features/dl_features.csv'
    if os.path.exists(out_csv):
        print(f"[DL2D] 特征已缓存，跳过提取 -> {out_csv}")
        return pd.read_csv(out_csv, dtype={'ID': str})

    samples = [os.path.join(img_dir, f) for f in os.listdir(img_dir)
               if f.endswith(('.png', '.jpg'))]
    print(f"[DL2D] 样本数 {len(samples)}，骨干 {model_name}（预训练，CPU 推理）")

    model, transformer, device = init_from_model(model_name=model_name, num_classes=2)
    raw_csv = f'features/{model_name}_raw_features.csv'
    from functools import partial
    with open(raw_csv, 'w') as fp:
        hook = partial(print_feature_hook, fp=fp)
        reg_hook_on_module(model, 'avgpool', hook)
        extract(samples, model, transformer, device)

    feats = pd.read_csv(raw_csv, header=None)
    feats.columns = ['ID'] + [f"DL_{i}" for i in range(feats.shape[1] - 1)]
    # ID：0.png -> 0.nii.gz
    feats['ID'] = feats['ID'].astype(str).map(
        lambda x: x.replace('.png', '.nii.gz').replace('.jpg', '.nii.gz'))
    os.remove(raw_csv)

    dim = int(get_param('dl_pca_dim', 107) or 107)
    cm = compress_df_feature(features=feats, dim=dim, prefix='DL_', not_compress='ID')
    cm.to_csv('features/dl_features.csv', index=False, encoding='utf-8-sig')
    print(f"[DL2D] 原始特征 {feats.shape} -> PCA {dim} 维 -> features/dl_features.csv")
    return cm


# --------------------------------------------------------------------------- #
# 3. Habitat 特征：复用影像组学特征缓存
# --------------------------------------------------------------------------- #
def prepare_habitat_features():
    os.makedirs('features', exist_ok=True)
    rad_file = get_param('rad_feature_file', 'E:/kunai/data/imaging/CT/rad_features.csv')
    rad = pd.read_csv(rad_file, dtype={'ID': str})
    rad['ID'] = _norm_id(rad['ID'])
    # 前缀 Habitat_ 与 Text/DL 区分
    rad.columns = ['ID'] + [f"H_{c}" for c in rad.columns if c != 'ID']
    rad.to_csv('features/habitat_features.csv', index=False, encoding='utf-8-sig')
    print(f"[Habitat] 影像组学特征 {rad.shape} -> features/habitat_features.csv")
    return rad


def prepare_clinical_features():
    os.makedirs('features', exist_ok=True)
    clinic_file = get_param('clinic_file', 'E:/kunai/data/imaging/CT/clinical.csv')
    clinical = pd.read_csv(clinic_file, dtype={'ID': str})
    clinical['ID'] = _norm_id(clinical['ID'])
    label_file = get_param('label_file', 'split_info/label-RND-0.csv')
    group_info = get_param('dataset_column', 'group')
    label = pd.read_csv(label_file, dtype={'ID': str})
    label['ID'] = _norm_id(label['ID'])
    clinical = clinical.merge(label[['ID', group_info, 'label']], on='ID', how='inner')
    clinical.to_csv('features/clinical_features.csv', index=False, encoding='utf-8-sig')
    print(f"[Clinical] 临床特征 {clinical.shape} -> features/clinical_features.csv")
    return clinical


# --------------------------------------------------------------------------- #
# 4. 传统 ML 签名训练（Text/Habitat/DL2D）
# --------------------------------------------------------------------------- #
def run_ml_signature(task_type, feat_file):
    group_info = get_param('dataset_column', 'group')
    labels = [get_param('task_column', 'label')]
    label_data = pd.read_csv(get_param('label_file', 'split_info/label-RND-0.csv'), dtype={'ID': str})
    label_data['ID'] = _norm_id(label_data['ID'])
    label_data = label_data[['ID', group_info] + labels]

    feat_data = pd.read_csv(feat_file, dtype={'ID': str})
    feat_data['ID'] = _norm_id(feat_data['ID'])

    combined = pd.merge(feat_data, label_data, on='ID', how='inner').reset_index(drop=True)
    id_series = combined['ID']
    combined = combined.drop(columns=['ID'])
    print(f"[{task_type}] merge 后样本数：{len(combined)}，特征数 {len(combined.columns) - len(labels) - 1}")

    data = normalize_df(combined, not_norm=labels, group=group_info)
    data = data.dropna(axis=1)
    train_part = data[data[group_info] == 'train'].drop(columns=labels + [group_info])
    const_cols = train_part.columns[train_part.nunique() <= 1]
    if len(const_cols):
        data = data.drop(columns=const_cols)

    from utils.stats import clinic_stats
    feat_cols0 = [c for c in data.columns if c not in labels and c != group_info]
    stats = clinic_stats(data[data[group_info] == 'train'], stats_columns=feat_cols0,
                         label_column=labels[0], continuous_columns=feat_cols0, verbose=False)
    sel_feature = list(stats[stats['pvalue'] < 0.05]['feature_name']) + labels + [group_info]
    if len(sel_feature) <= len(labels) + 1:
        sel_feature = list(data.columns)
    data = data[sel_feature]

    feat_cols = [c for c in data.columns if c not in labels and c != group_info]
    if len(feat_cols) > 1:
        pearson_corr = data[data[group_info] == 'train'][feat_cols].corr('pearson')
        sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    else:
        sel_feature = feat_cols
    sel_feature = list(sel_feature) + labels + [group_info]
    data = data[sel_feature]

    train_mask = data[group_info] == 'train'
    train_ids = id_series[train_mask.values].values
    test_ids = id_series[~train_mask.values].values
    y_data = data.loc[train_mask, labels]
    X_data = data.loc[train_mask].drop(columns=labels + [group_info])
    y_test_data = data.loc[~train_mask, labels]
    X_test_data = data.loc[~train_mask].drop(columns=labels + [group_info])
    column_names = list(X_data.columns)

    # LASSO 选特征（防 0 特征崩溃）
    from sklearn import linear_model
    import utils as okcomp
    try:
        alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None)
        plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches='tight')
        plt.close()
        selected_features = []
        for label in labels:
            clf = linear_model.Lasso(alpha=alpha, random_state=0)
            clf.fit(X_data, y_data[label].values.ravel())
            feat_coef = [(fn, c) for fn, c in zip(column_names, clf.coef_) if abs(c) > 1e-6]
            selected_features.append([f for f, _ in feat_coef])
        if not selected_features[0]:
            raise ValueError("LASSO 选 0 特征")
    except Exception as e:  # noqa: BLE001
        print(f"[{task_type}] LASSO 异常（{e}），退化为全变量")
        selected_features = [column_names]

    X_data = X_data[selected_features[0]]
    X_test_data = X_test_data[selected_features[0]]
    print(f"[{task_type}] 最终特征数：{len(selected_features[0])}")

    model_names = list(get_param('ml_models', ['LR', 'SVM', 'RandomForest', 'ExtraTrees',
                                               'XGBoost', 'LightGBM', 'MLP', 'KNN']))
    models = _build_models(model_names)
    os.makedirs('models', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    for mn in model_names:
        m = models[mn]
        m.fit(X_data, y_data[labels[0]].values.ravel())
        joblib.dump(m, f'models/{task_type}_{mn}_{labels[0]}.pkl')
        try:
            plot_feature_importance(m, selected_features[0], save_dir='img', prefix=f'{task_type}_')
            plt.close()
        except Exception:
            plt.close()

    columns = ['ID'] + [f"{labels[0]}-{i}" for i in range(2)]
    for mn in model_names:
        m = models[mn]
        train_score = m.predict_proba(X_data)
        test_score = m.predict_proba(X_test_data)
        pd.DataFrame(np.concatenate([np.reshape(train_ids, (-1, 1)).astype(str), train_score], axis=1),
                     columns=columns).to_csv(f'results/{task_type}_{mn}_train.csv', index=False)
        pd.DataFrame(np.concatenate([np.reshape(test_ids, (-1, 1)).astype(str), test_score], axis=1),
                     columns=columns).to_csv(f'results/{task_type}_{mn}_test.csv', index=False)

    print(f"[{task_type}] 签名训练完成，模型 {len(model_names)} 个")
    return selected_features[0]


# --------------------------------------------------------------------------- #
# 5. ZkeyNet 融合：Transformer 融合 4 模态
# --------------------------------------------------------------------------- #
def run_zkeynet():
    import torch
    from zkey_algo.structure_dnn.run_structure_ZkeyNet import StructuredNet

    group_info = get_param('dataset_column', 'group')
    labels = [get_param('task_column', 'label')]
    label_data = pd.read_csv(get_param('label_file', 'split_info/label-RND-0.csv'), dtype={'ID': str})
    label_data['ID'] = _norm_id(label_data['ID'])

    clinic_file = get_param('clinic_file', 'E:/kunai/data/imaging/CT/clinical.csv')
    branch_cfg = {
        'Clinical': (clinic_file, [32, 16, 8, 4]),
        'DL2D': ('features/dl_features.csv', [64, 128, 32]),
        'Habitat': ('features/habitat_features.csv', [64, 128, 32]),
        'Text': ('features/text_compress_features.csv', [128, 64, 128, 32]),
    }

    # 读各分支特征，按 ID merge（保证样本对齐）
    feat_dfs = {}
    base = label_data[['ID', group_info] + labels].copy()
    for name, (fp, _) in branch_cfg.items():
        f = pd.read_csv(fp, dtype={'ID': str})
        f['ID'] = _norm_id(f['ID'])
        feat_dfs[name] = f
        base = base.merge(f, on='ID', how='inner')
    base = base.reset_index(drop=True)
    print(f"[ZkeyNet] 融合样本数 {len(base)}（{len(base[base[group_info]=='train'])} train / "
          f"{len(base[base[group_info]!='train'])} test）")

    # 构建 input_settings（动态 input_dim）
    input_settings = {}
    for name, (fp, hidden) in branch_cfg.items():
        f = feat_dfs[name].set_index('ID').loc[base['ID']].reset_index()
        feat_cols = [c for c in f.columns if c != 'ID']
        input_settings[name] = {
            'feature_file': fp, 'input_dim': len(feat_cols),
            'hidden_unit': hidden, 'dropout': 0.0, 'norm': True,
        }

    Args = namedtuple('Args', ['input_settings', 'task_settings', 'fusion_settings',
                               'trans_dim', 'batch_size', 'epochs', 'init_lr', 'optimizer',
                               'retrain', 'model_root', 'add_date', 'iters_start',
                               'iters_verbose', 'save_per_epoch'])
    args = Args(
        input_settings=input_settings,
        task_settings={'label': {'label_file': get_param('label_file', 'split_info/label-RND-0.csv'),
                                 'type': 'clf', 'num_classes': 2, 'weights': 1}},
        fusion_settings={'hidden_unit': [16, 32, 16], 'dropout': 0.1},
        trans_dim=32, batch_size=32, epochs=10, init_lr=0.01, optimizer='sgd',
        retrain='', model_root='zkey_models', add_date=False, iters_start=0,
        iters_verbose=1, save_per_epoch=False,
    )

    net = StructuredNet(args)

    # 准备输入张量（按 base 行序）
    inputs = {}
    for name in branch_cfg:
        f = feat_dfs[name].set_index('ID').loc[base['ID']].reset_index()
        feat_cols = [c for c in f.columns if c != 'ID']
        inputs[name] = torch.tensor(f[feat_cols].values, dtype=torch.float32)
    targets = torch.tensor(base[labels[0]].values, dtype=torch.long)

    train_mask = (base[group_info] == 'train').values
    train_inputs = {k: v[train_mask] for k, v in inputs.items()}
    train_targets = targets[train_mask]
    net.fit(train_inputs, train_targets)

    # 预测
    net.train(False)
    with torch.no_grad():
        logits = net.forward(inputs)
    proba = torch.softmax(logits, dim=-1).numpy()

    os.makedirs('results', exist_ok=True)
    os.makedirs('zkey_models', exist_ok=True)
    try:
        torch.save(net, os.path.join('zkey_models', 'ZkeyNet_structured_dnn.pt'))
    except Exception as e:  # noqa: BLE001
        print(f"[ZkeyNet] 模型保存跳过（{type(e).__name__}），仅保留预测结果")
    columns = ['ID'] + [f"{labels[0]}-{i}" for i in range(proba.shape[1])]
    for subset, mask in [('train', train_mask), ('test', ~train_mask)]:
        ids = base.loc[mask, 'ID'].values
        pd.DataFrame(np.concatenate([np.reshape(ids, (-1, 1)).astype(str), proba[mask]], axis=1),
                     columns=columns).to_csv(f'results/ZkeyNet_Transformer_{subset}.csv', index=False)
    print("[ZkeyNet] 融合训练完成 -> results/ZkeyNet_Transformer_{train,test}.csv")
    return proba


def run(config_path="config.yaml"):
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    extract_text_features()
    extract_dl2d_features()
    prepare_habitat_features()
    prepare_clinical_features()
    clinic_file = get_param('clinic_file', 'E:/kunai/data/imaging/CT/clinical.csv')
    run_ml_signature('Clinic', clinic_file)
    run_ml_signature('Text', 'features/text_compress_features.csv')
    run_ml_signature('Habitat', 'features/habitat_features.csv')
    run_ml_signature('DL2D', 'features/dl_features.csv')
    run_zkeynet()


if __name__ == '__main__':
    run()
