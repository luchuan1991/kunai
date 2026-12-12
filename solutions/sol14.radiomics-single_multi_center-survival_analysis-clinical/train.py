"""
Training pipeline for sol14: Survival analysis with Cox regression.
Extracts radiomics features, performs uni-Cox feature selection, LASSO-Cox,
and trains CoxPHFitter models with Kaplan-Meier visualization.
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
    normalize_df, select_feature, plot_feature_importance
)
from zkey_algo.custom.utils import print_join_info
import utils as okcomp
from sklearn import linear_model

warnings.filterwarnings("ignore")

# ===== Step 1: Radiomics feature extraction and Cox survival modeling =====

def run_survival_pipeline(task_type='Rad'):
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('models', exist_ok=True)

    mydir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    group_info = get_param('dataset_column', 'group')
    labelf = get_param('label_file', os.path.join(mydir, 'label.csv'))
    time_col = get_param('duration_col', 'duration')
    event_col = get_param('event_col', 'event')
    labels = [event_col]

    param_file = get_param('extractor_settings', None)
    images, masks = get_image_mask_from_dir(mydir, images='images', masks='masks')
    diagnose_3d_image_mask_settings(images, masks)

    feat_file = f'features/{task_type}_rad_features.csv'
    if os.path.exists(feat_file):
        rad_data = pd.read_csv(feat_file, header=0)
    else:
        radiomics = ConventionalRadiomics(param_file, correctMask=True)
        radiomics.extract(images, masks, workers=1, labels=1)
        rad_data = radiomics.get_label_data_frame(label=1)
        rad_data.columns = [f"{c.replace('-', '_')}" if c != 'ID' else c for c in rad_data.columns]
        rad_data.to_csv(feat_file, header=True, index=False)

    # Load label with time and event
    label_data = pd.read_csv(labelf)
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    label_data = label_data[['ID', group_info, time_col, event_col]]

    combined_data = pd.merge(rad_data, label_data, on=['ID'], how='inner')
    ids = combined_data['ID']
    combined_data = combined_data.drop(['ID'], axis=1)

    data = normalize_df(combined_data, not_norm=[time_col, event_col], group=group_info)
    data = data.dropna(axis=1)

    # Univariate Cox feature selection
    from lifelines import CoxPHFitter

    train_data = data[data['group'] == 'train'].copy()
    feature_cols = [c for c in train_data.columns if c not in [time_col, event_col, group_info]]

    uni_cox_results = []
    for feat in feature_cols:
        try:
            cph = CoxPHFitter()
            cph.fit(train_data[[feat, time_col, event_col]], duration_col=time_col, event_col=event_col)
            p_val = cph.summary['p'].iloc[0]
            hr = cph.summary['exp(coef)'].iloc[0]
            uni_cox_results.append({'feature': feat, 'HR': hr, 'p_value': p_val})
        except Exception:
            pass

    uni_cox_df = pd.DataFrame(uni_cox_results)
    uni_cox_df.to_csv('img/uni_cox_results.csv', index=False)
    selected_uni = list(uni_cox_df[uni_cox_df['p_value'] < 0.05]['feature'])
    print(f"Uni-Cox selected {len(selected_uni)} features")

    # Pearson correlation filter
    if len(selected_uni) > 0:
        pearson_corr = train_data[selected_uni].corr('pearson')
        sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
    else:
        sel_feature = feature_cols[:20]  # fallback

    # LASSO-Cox (using Lasso as proxy for feature selection)
    X_train = train_data[sel_feature].fillna(0)
    y_train_event = train_data[event_col]

    alpha = okcomp.comp1.lasso_cv_coefs(X_train, y_train_event, column_names=None)
    plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches='tight')

    clf_lasso = linear_model.Lasso(alpha=alpha)
    clf_lasso.fit(X_train, y_train_event)
    COEF_THRESHOLD = 1e-6
    lasso_selected = [feat for feat, coef in zip(sel_feature, clf_lasso.coef_)
                      if abs(coef) > COEF_THRESHOLD]
    print(f"LASSO selected {len(lasso_selected)} features")

    if len(lasso_selected) == 0:
        lasso_selected = sel_feature[:5]

    # Fit CoxPH on selected features
    cox_features = lasso_selected + [time_col, event_col]
    cox_train = train_data[cox_features].dropna()
    cph_final = CoxPHFitter()
    cph_final.fit(cox_train, duration_col=time_col, event_col=event_col)
    joblib.dump(cph_final, f'models/{task_type}_coxph.pkl')

    # Compute risk scores
    for split_name, split_cond in [('train', data['group'] == 'train'), ('test', data['group'] != 'train')]:
        split_data = data[split_cond]
        split_ids = ids[split_data.index]
        split_x = split_data[lasso_selected].fillna(0)
        risk_scores = cph_final.predict_partial_hazard(split_data[cox_features[:-2]].fillna(0))
        result_df = pd.DataFrame({'ID': split_ids.values, 'risk_score': risk_scores.values,
                                  time_col: split_data[time_col].values,
                                  event_col: split_data[event_col].values})
        result_df.to_csv(f'results/{task_type}_cox_{split_name}.csv', index=False)

    # Kaplan-Meier visualization
    from lifelines import KaplanMeierFitter

    cox_train = data[data['group'] == 'train']
    risk_train = cph_final.predict_partial_hazard(cox_train[lasso_selected].fillna(0))
    median_risk = risk_train.median()

    kmf = KaplanMeierFitter()
    plt.figure(figsize=(8, 6))
    for group_label, mask in [('High Risk', risk_train >= median_risk), ('Low Risk', risk_train < median_risk)]:
        kmf.fit(cox_train[mask][time_col], event_observed=cox_train[mask][event_col], label=group_label)
        kmf.plot_survival_function()
    plt.title(f'{task_type} Kaplan-Meier')
    plt.savefig(f'img/{task_type}_km_train.svg', bbox_inches='tight')
    plt.close()

    return cph_final, lasso_selected

if __name__ == '__main__':
    run_survival_pipeline(task_type='Rad')
