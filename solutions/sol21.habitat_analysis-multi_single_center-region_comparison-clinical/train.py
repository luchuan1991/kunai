"""
Training pipeline for sol21: Habitat analysis — radiomics feature extraction from
intra-tumoral and habitat regions, then multi-algorithm ML modeling.

Signatures (task_type):
    Intra      -> intra-tumoral region (CT/masks, label 1)
    Habitat    -> all habitat subregions fused (habitat_dir, labels 1/2/3)
    HabitatH1  -> habitat subregion 1 only
    HabitatH2  -> habitat subregion 2 only
"""

import os
import warnings

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import utils as okcomp
from config import get_param  # unified config loader
from utils.comp1 import (
    analysis_features,
    normalize_df,
    plot_feature_importance,
    select_feature,
    select_feature_mrmr,
    smote_resample,
)
from utils.habitat import habitat_feature_fusion
from utils.metrics import analysis_pred_binary
from utils.Radiology import (
    ConventionalRadiomics,
    diagnose_3d_image_mask_settings,
    get_image_mask_from_dir,
)
from utils.stats import clinic_stats

warnings.filterwarnings('ignore')


def _extract_habitat_features(mydir, habitat_dir, habitats, param_file):
    """提取各生境区域特征，返回融合后的 DataFrame（列名带 _h{habitat} 后缀）。

    特征缓存 features/rad_features_h{habitat}.csv，跨签名共享。
    """
    rad_ = []
    for habitat in habitats:
        feat_file = f'features/rad_features_h{habitat}.csv'
        if os.path.exists(feat_file):
            rad_data_ = pd.read_csv(feat_file)
        else:
            images, masks = get_image_mask_from_dir(mydir, images='images', masks=habitat_dir)
            radiomics = ConventionalRadiomics(param_file, correctMask=True)
            radiomics.extract(images, masks, labels=habitat,
                              with_fd=get_param('with_fd', None))
            rad_data_ = radiomics.get_label_data_frame(label=habitat)
            rad_data_.columns = [f"{c.replace('-', '_')}_h{habitat}" if c != 'ID' else 'ID'
                                 for c in rad_data_.columns]
            rad_data_.to_csv(feat_file, index=False)
        rad_.append(rad_data_)
    return habitat_feature_fusion(*rad_, mode=get_param('fusion_mode', 'fill'))


def _load_rad_features(task_type, mydir, param_file):
    """按 task_type 获取影像组学特征 DataFrame。"""
    habitat_dir = get_param('habitat_dir', 'habitat/cluster_3')
    habitats = get_param('habitats', [1, 2, 3])

    if task_type == 'Intra':
        feat_file = 'features/Intra_rad_features.csv'
        if os.path.exists(feat_file):
            return pd.read_csv(feat_file)
        images, masks = get_image_mask_from_dir(mydir, images='images', masks='masks')
        diagnose_3d_image_mask_settings(images, masks)
        radiomics = ConventionalRadiomics(param_file, correctMask=True)
        radiomics.extract(images, masks, labels=1, with_fd=get_param('with_fd', None))
        rad_data = radiomics.get_label_data_frame(label=1)
        rad_data.columns = [c.replace('-', '_') for c in rad_data.columns]
        rad_data.to_csv(feat_file, index=False)
        return rad_data

    # Habitat / HabitatH1 / HabitatH2
    rad_data = _extract_habitat_features(mydir, habitat_dir, habitats, param_file)
    if task_type == 'Habitat':
        return rad_data
    # 只保留指定生境子区域的特征
    subregion = int(task_type.replace('HabitatH', ''))
    keep = [c for c in rad_data.columns if c == 'ID' or f'_h{subregion}' in c]
    return rad_data[keep]


def run_radiomics_pipeline(task_type='Intra'):
    """
    Extract radiomics from the given signature region, run multi-algorithm ML pipeline.
    Saves models to models/{task_type}_{model}_label.pkl and
    results to results/{task_type}_{model}_{train/test}.csv.
    """
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    mydir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
    labels = [get_param('task_column', 'label')]
    param_file = get_param('extractor_settings', None)

    rad_data = _load_rad_features(task_type, mydir, param_file)

    # Feature type distribution plot
    sorted_counts = pd.DataFrame([c.split('_')[-2] for c in rad_data.columns if c != 'ID']).value_counts()
    sorted_counts = pd.DataFrame(sorted_counts, columns=['count']).reset_index().sort_values(0)
    plt.figure(figsize=(20, 10))
    ax = plt.subplot(121)
    plt.pie(sorted_counts['count'], labels=list(sorted_counts[0]), startangle=0,
            counterclock=False, autopct='%.1f%%')
    ax = plt.subplot(122)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    sns.barplot(data=sorted_counts, x=0, y='count')
    plt.savefig(f'img/{task_type}_feature_ratio.svg', bbox_inches='tight')
    plt.close()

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

    # [open-fix] pvalue 已是 float，跳过 map2float
    stats[['group']] = stats[['feature_name']].applymap(lambda x: x.split('_')[-2])
    g = sns.catplot(x='group', y='pvalue', data=stats[['feature_name', 'pvalue', 'group']], kind='violin')
    g.fig.set_size_inches(15, 10)
    sns.stripplot(x='group', y='pvalue', data=stats[['feature_name', 'pvalue', 'group']], ax=g.ax, color='black')
    plt.savefig(f'img/{task_type}_feature_stats.svg', bbox_inches='tight')
    plt.close()

    sel_feature = list(stats[stats['pvalue'] < 0.05]['feature_name']) + labels + [group_info]
    if len(sel_feature) <= len(labels) + 1:
        # 无显著特征时退化为全部特征，避免空数据
        sel_feature = [c for c in data.columns if c not in labels + [group_info]] + labels + [group_info]
    data = data[sel_feature]

    pearson_corr = data[data[group_info] == 'train'][[c for c in data.columns if c not in labels + [group_info]]].corr('pearson')
    sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    mrmr_n = get_param('mrmr_sel_feature_num', None)
    if mrmr_n is not None:
        sel_feature = select_feature_mrmr(
            data[data[group_info] == 'train'][sel_feature + labels], num_features=mrmr_n)
    sel_feature = sel_feature + labels + [group_info]
    sel_data = data[sel_feature]

    analysis_features(data[sel_feature[:-2]], data[labels[0]], methods='t-SNE', prefix=task_type)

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

    from sklearn import linear_model
    from sklearn.metrics import roc_auc_score

    alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None)
    plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches='tight')
    plt.close()

    okcomp.comp1.lasso_cv_efficiency(X_data, y_data, points=50)
    plt.savefig(f'img/{task_type}_feature_mse.svg', bbox_inches='tight')
    plt.close()

    selected_features = []
    for label in labels:
        clf = linear_model.Lasso(alpha=alpha)
        clf.fit(X_data, y_data[label])
        feat_coef = [(fn, c) for fn, c in zip(column_names, clf.coef_) if abs(c) > 1e-6]
        selected_features.append([f for f, _ in feat_coef] or list(column_names))
        feat_coef_sorted = sorted(feat_coef, key=lambda x: x[1])
        feat_coef_df = pd.DataFrame(feat_coef_sorted, columns=['feature_name', 'Coefficients'])
        feat_coef_df.plot(x='feature_name', y='Coefficients', kind='barh')
        plt.savefig(f'img/{task_type}_feature_weights.svg', bbox_inches='tight')
        plt.close()

    X_data = X_data[selected_features[0]]
    X_test_data = X_test_data[selected_features[0]]

    model_names = get_param('ml_models', ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR'])
    models = okcomp.comp1.create_clf_model_none_overfit(model_names)
    model_names = list(models.keys())

    results_cv = okcomp.comp1.get_bst_split(X_data, y_data, models, test_size=0.2,
                                             metric_fn=roc_auc_score, n_trails=5,
                                             cv=True, random_state=0)
    trails, _ = zip(*results_cv['results'])
    cv_results = pd.DataFrame(trails, columns=model_names)
    sns.boxplot(data=cv_results)
    plt.ylabel('AUC %')
    plt.xlabel('Model Name')
    plt.savefig(f'img/{task_type}_model_cv.svg', bbox_inches='tight')
    plt.close()

    targets = []
    for l in labels:
        new_models = list(okcomp.comp1.create_clf_model_none_overfit(model_names).values())
        for mn, m in zip(model_names, new_models):
            X_tr, y_tr = X_data, y_data[l]
            if get_param('use_smote', None):
                X_tr, y_tr = smote_resample(X_data, y_data[l])
            m.fit(X_tr, y_tr)
            joblib.dump(m, f'models/{task_type}_{mn}_{l}.pkl')
            plot_feature_importance(m, selected_features[0], save_dir='img')
            plt.close()
        targets.append(new_models)

    predictions = [[(m.predict(X_data), m.predict(X_test_data)) for m in t] for t in targets]
    pred_scores = [[(m.predict_proba(X_data), m.predict_proba(X_test_data)) for m in t] for t in targets]

    metric = []
    for label, prediction, scores in zip(labels, predictions, pred_scores):
        for mname, (train_pred, test_pred), (train_score, test_score) in zip(model_names, prediction, scores):
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(
                y_data[label], train_score[:, 1])
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, 'train'))
            acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(
                y_test_data[label], test_score[:, 1])
            ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
            metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, 'test'))

    metric_df = pd.DataFrame(metric, columns=['model_name', 'Accuracy', 'AUC', '95% CI',
                                               'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                               'Precision', 'Recall', 'F1', 'Threshold', 'Task'])
    plt.figure(figsize=(10, 10))
    plt.subplot(211)
    sns.barplot(x='model_name', y='Accuracy', data=metric_df, hue='Task')
    plt.subplot(212)
    sns.lineplot(x='model_name', y='Accuracy', data=metric_df, hue='Task')
    plt.savefig(f'img/{task_type}_model_acc.svg', bbox_inches='tight')
    plt.close()

    # ROC curves per model
    for sm in model_names:
        sel_idx = model_names.index(sm)
        plt.figure(figsize=(8, 8))
        for ps, label in zip(pred_scores, labels):
            okcomp.comp1.draw_roc(
                [np.array(y_data[label]), np.array(y_test_data[label])],
                ps[sel_idx], labels=['Train', 'Test'], title=f'Model: {sm}')
        plt.savefig(f'img/{task_type}_model_{sm}_roc.svg', bbox_inches='tight')
        plt.close()

    # Save prediction results
    for idx, label in enumerate(labels):
        for sm in model_names:
            sel_idx = model_names.index(sm)
            target = targets[idx][sel_idx]
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            y_train_scores = target.predict_proba(X_data)
            y_test_scores = target.predict_proba(X_test_data)
            columns = ['ID'] + [f'{label}-{i}' for i in range(y_test_scores.shape[1])]
            pd.DataFrame(np.concatenate([train_indexes, y_train_scores], axis=1), columns=columns).to_csv(
                f'results/{task_type}_{sm}_train.csv', index=False)
            pd.DataFrame(np.concatenate([test_indexes, y_test_scores], axis=1), columns=columns).to_csv(
                f'results/{task_type}_{sm}_test.csv', index=False)

    print(f"Radiomics pipeline ({task_type}) complete.")
    return selected_features


if __name__ == '__main__':
    for tt in ['Intra', 'Habitat', 'HabitatH1', 'HabitatH2']:
        run_radiomics_pipeline(task_type=tt)
