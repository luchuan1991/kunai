"""
train.py — sol33 train 模式：文本特征提取 + Text/Clinic 双签名 ML 训练。

文本特征用 sklearn TfidfVectorizer（char n-gram 2-3，中文免分词）替代原 jieba
cut_words（zkey_algo.text 模块未开源），得到 features/text_features.csv；
临床特征直接读 clinic_file。两个签名各自走：
归一化 → t-test → Pearson 相关 → LASSO → 11 个 ML 模型 → results/{签名}_{算法}_{subset}.csv。
"""
import os
import warnings

import numpy as np
import pandas as pd
import joblib
import matplotlib.pyplot as plt

from config import get_param
from utils.comp1 import (
    normalize_df, select_feature, select_feature_mrmr, plot_feature_importance,
)

warnings.filterwarnings('ignore')
plt.rcParams['figure.dpi'] = 100


# --------------------------------------------------------------------------- #
# 模型字典：支持 11 个算法（含 zkey 未内置的 GradientBoosting/NaiveBayes/AdaBoost）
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
        else:  # LR 及默认
            from sklearn.linear_model import LogisticRegression
            models[name] = LogisticRegression(max_iter=1000, C=0.5, solver='lbfgs', random_state=0)
    return models


def _norm_id(series):
    """统一 ID 后缀（补 .nii.gz）。"""
    return series.astype(str).map(
        lambda x: x if x.endswith(('.nii.gz', '.nii')) else f"{x}.nii.gz")


# --------------------------------------------------------------------------- #
# 文本特征提取
# --------------------------------------------------------------------------- #
def extract_text_features():
    """TF-IDF 提取文本特征 → features/text_features.csv。"""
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
        print(f"[text] 列 '{col}' -> {len(names)} 维 TF-IDF 特征")

    features = frames[0]
    for f in frames[1:]:
        features = features.merge(f, on='ID', how='outer')
    features.to_csv('features/text_features.csv', index=False, encoding='utf-8-sig')
    print(f"[text] 文本特征已保存 features/text_features.csv，形状 {features.shape}")
    return features


# --------------------------------------------------------------------------- #
# 单签名训练
# --------------------------------------------------------------------------- #
def run_signature_pipeline(task_type):
    """训练单个签名（Text=文本 / Clinic=临床）。"""
    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', 'split_info/label-RND-0.csv')
    labels = [get_param('task_column', 'label')]

    # 1. 读特征
    if task_type == 'Text':
        feat_file = 'features/text_features.csv'
        if not os.path.exists(feat_file):
            extract_text_features()
        feat_data = pd.read_csv(feat_file, dtype={'ID': str})
    else:
        clinic_file = get_param('clinic_file', 'E:/kunai/data/clinical/clinical.csv')
        feat_data = pd.read_csv(clinic_file, dtype={'ID': str})
    feat_data['ID'] = _norm_id(feat_data['ID'])

    # 2. 读 label 并 merge（行序对齐）
    label_data = pd.read_csv(labelf, dtype={'ID': str})
    label_data['ID'] = _norm_id(label_data['ID'])
    label_data = label_data[['ID', group_info] + labels]

    combined = pd.merge(feat_data, label_data, on='ID', how='inner').reset_index(drop=True)
    id_series = combined['ID']
    combined = combined.drop(columns=['ID'])
    print(f"[{task_type}] merge 后样本数：{len(combined)}")

    # 3. 归一化 + 去常数特征
    data = normalize_df(combined, not_norm=labels, group=group_info)
    data = data.dropna(axis=1)
    train_part = data[data[group_info] == 'train'].drop(columns=labels + [group_info])
    const_cols = train_part.columns[train_part.nunique() <= 1]
    if len(const_cols):
        data = data.drop(columns=const_cols)
        print(f"[{task_type}] 去除常数特征 {len(const_cols)} 个")

    # 4. t-test 筛选（p<0.05）
    from utils.stats import clinic_stats
    feat_cols0 = [c for c in data.columns if c not in labels and c != group_info]
    stats = clinic_stats(data[data[group_info] == 'train'],
                         stats_columns=feat_cols0, label_column=labels[0],
                         continuous_columns=feat_cols0, verbose=False)
    sel_feature = list(stats[stats['pvalue'] < 0.05]['feature_name']) + labels + [group_info]
    if len(sel_feature) <= len(labels) + 1:
        print(f"[{task_type}] t-test 无显著特征，退化为全变量")
        sel_feature = list(data.columns)
    data = data[sel_feature]
    print(f"[{task_type}] t-test 后特征数：{len(sel_feature) - len(labels) - 1}")

    # 5. Pearson 相关筛选 + 可选 mRMR
    feat_cols = [c for c in data.columns if c not in labels and c != group_info]
    if len(feat_cols) > 1:
        pearson_corr = data[data[group_info] == 'train'][feat_cols].corr('pearson')
        sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    else:
        sel_feature = feat_cols
    mrmr_n = get_param('mrmr_sel_feature_num')
    if mrmr_n:
        sel_feature = select_feature_mrmr(
            data[data[group_info] == 'train'][list(sel_feature) + labels], num_features=int(mrmr_n))
    sel_feature = list(sel_feature) + labels + [group_info]
    data = data[sel_feature]
    print(f"[{task_type}] 相关筛选后特征数：{len(sel_feature) - len(labels) - 1}")

    # 6. 划分 train/test（boolean mask，保证 ID 对齐）
    train_mask = data[group_info] == 'train'
    train_ids = id_series[train_mask.values].values
    test_ids = id_series[~train_mask.values].values
    y_data = data.loc[train_mask, labels]
    X_data = data.loc[train_mask].drop(columns=labels + [group_info])
    y_test_data = data.loc[~train_mask, labels]
    X_test_data = data.loc[~train_mask].drop(columns=labels + [group_info])
    column_names = list(X_data.columns)

    # 7. LASSO 选特征（防 0 特征崩溃）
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
    print(f"[{task_type}] LASSO 后特征数：{len(selected_features[0])}")

    # 8. 训练所有 ML 模型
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

    # 9. 输出预测结果 CSV（train + test）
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


def run(config_path="config.yaml"):
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    extract_text_features()
    run_signature_pipeline('Text')
    run_signature_pipeline('Clinic')


if __name__ == '__main__':
    run()
