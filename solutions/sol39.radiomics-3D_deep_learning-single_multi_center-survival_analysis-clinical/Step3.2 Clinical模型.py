# # Cox生存分析## * `mydir`：自己的数据# * `ostime_column`: 数据对应的生存时间，不一定非的是OST，也可以是DST、FST等。# * `os`：生存状态，不一定非的是OS，也可以是DS、FS等。

import os

import pandas as pd
from lifelines import CoxPHFitter
from zkey_algo import get_param_in_cwd

event_col = get_param_in_cwd('event_col')
group_info = 'group'
task_type = 'Clinical_'
duration_col= get_param_in_cwd('duration_col')
data = pd.read_csv('data/clinical.csv', dtype={'ID': str})
data = data[data.columns[:-3]]
# data = normalize_df(data, not_norm='ID')
label_data = pd.read_csv(get_param_in_cwd('label_file'), dtype={'ID': str})
label_data['ID'] = label_data['ID'].map(lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or  f"{x}".endswith('.nii')) else x)
data = pd.merge(data, label_data[['ID', event_col, duration_col, 'group']], on='ID', how='inner')
data

from collections import OrderedDict

os.makedirs('features', exist_ok=True)
train_data = data[(data[group_info] == 'train')]
# subsets = [s for s in label_data['group'].value_counts().index if s != 'train']
subsets = get_param_in_cwd('subsets')
val_datasets = OrderedDict()
for subset in subsets:
    val_data = data[data[group_info] == subset]
    val_datasets[subset] = val_data
    val_data.to_csv(f'features/{task_type}{subset}_features_norm.csv', index=False)

print('，'.join([f"{subset}样本数：{d_.shape}" for subset, d_ in val_datasets.items()]))

import os

from zkey_algo.custom.components.survival import uni_cox

if os.path.exists(f'features/{task_type}features_unisel.csv') and False:
    train_data = pd.read_csv(f'features/{task_type}features_unisel.csv')
else:
    sel_features, uni_info = uni_cox(train_data, duration_col=duration_col, event_col=event_col,
                                     cols=[c for c in train_data.columns if c not in [event_col, duration_col, 'ID', 'group']],
                                     pvalue_thres=get_param_in_cwd('pvalue', 0.05), verbose=True, return_info=True)
    train_data = train_data[['ID'] + sel_features + [event_col, duration_col, 'group']]
    data[['ID'] + sel_features + [event_col, duration_col, 'group']].to_csv(f'features/{task_type}features_unisel.csv', header=True, index=False)
train_data

# ## Cox概览## 所有Cox回归的必要数据，主要关注的数据有3个# 1. `Concordance`: c-index# 2. `exp(coef)`: 每个特征对应的HR，同时也有期对应的95%分位数。# 3. `p`: 表示特征是否显著。


cph = CoxPHFitter(penalizer=0.5)
cph.fit(train_data[[c for c in train_data.columns if c not in ['ID', 'group']]], duration_col=duration_col, event_col=event_col)
cph.print_summary()

multi_info = cph.summary[['exp(coef)', 'exp(coef) lower 95%', 'exp(coef) upper 95%', 'p']].reset_index()
i = pd.merge(uni_info, multi_info, on='covariate', how='left', suffixes=['_Uni', '_Multi'])
multi_sig = list(multi_info[multi_info['p'] < 0.05]['covariate'])
if not multi_sig:
    # 多因素无显著变量时，退化为单因素显著变量（避免 Clinical 签名空导致 Combined 缺临床特征）
    multi_sig = list(uni_info[uni_info['p'] < 0.05]['covariate'])
multi_data = data[['ID'] + multi_sig]
multi_data.to_csv(f'features/{task_type}features_mulsel.csv', header=True, index=False)
i['p_Uni'] = i['p_Uni'].map(lambda x: '<0.05' if not pd.isna(x) and x < 0.05 else f"{x:.3f}")
i['p_Multi'] = i['p_Multi'].map(lambda x: '<0.05' if not pd.isna(x) and x < 0.05 else f"{x:.3f}")
i.columns = ['features_name', 'HR', 'lower 95%CI', 'upper 95%CI', 'pvalue', 'HR', 'lower 95%CI', 'upper 95%CI', 'pvalue']
i = i.applymap(lambda x: '' if pd.isna(x) or x == 'nan' else x)
i.to_csv('results/unimulti.csv', index=False)
i

# #### 输出每个特征的HR

import matplotlib.pyplot as plt

plt.figure(figsize=(10, train_data.shape[1]-4))
cph.plot(hazard_ratios=True)
plt.savefig('img/Clinic_feature_pvalue.svg')
plt.show()

# # KM 曲线## 根据HR进行分组，计算KM以及log ranktest

from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.plotting import add_at_risk_counts
from lifelines.statistics import logrank_test

thres = 1e-4
bst_split = {'train': 1.0, 'val':1, 'test': 1}
loc = {'train': 0.5, 'val':0.5, 'test': 0.5}

for subset, test_data in val_datasets.items():
    c_index = cph.score(test_data[[c for c in test_data.columns if c != 'ID']], scoring_method="concordance_index")
#     y_pred = cph.predict_median(test_data[[c for c in test_data.columns if c != 'ID']])
#     cox_data = pd.concat([test_data, y_pred], axis=1)
#     mean = cox_data.describe()[0.5]['mean']
#     cox_data['HR'] = cox_data[0.5] < mean
    y_pred = cph.predict_partial_hazard(test_data[[c for c in test_data.columns if c != 'ID']])
    cox_data = pd.concat([test_data, y_pred], axis=1)
    mean = cox_data.describe()[0]['50%']
    cox_data['HR'] = cox_data[0] > mean
#     cox_data['HR'] = cox_data[0] > 1

    dem = (cox_data["HR"] == True)
    results = logrank_test(cox_data[duration_col][dem], cox_data[duration_col][~dem],
                           event_observed_A=cox_data[event_col][dem], event_observed_B=cox_data[event_col][~dem])
    p_value = f"={results.p_value:.3f}" if results.p_value > thres else f'<{thres}'
    plt.title(f"Cohort {subset} C-index:{c_index:.3f}")
    plt.ylabel('Probability')
    if sum(dem):
        kmf_high = KaplanMeierFitter()
        kmf_high.fit(cox_data[duration_col][dem], event_observed=cox_data[event_col][dem], label="High Risk")
        kmf_high.plot_survival_function(color='r')
    if sum(~dem):
        kmf_low = KaplanMeierFitter()
        kmf_low.fit(cox_data[duration_col][~dem], event_observed=cox_data[event_col][~dem], label="Low Risk")
        kmf_low.plot_survival_function(color='g')
    plt.text(0.5, loc[subset] if subset in loc else 0.2, f"P{p_value}")
    plt.xlabel('Time(months)')
    add_at_risk_counts(kmf_high, kmf_low, rows_to_show=['At risk'])
    plt.savefig(f'img/{task_type}KM_{subset}.svg', bbox_inches='tight')
    plt.show()

import os


def get_prediction(model: CoxPHFitter, data, ID=None, **kwargs):
    hr = model.predict_partial_hazard(data)
    expectation = model.predict_expectation(data)

    predictions = pd.concat([hr, expectation], axis=1)
    predictions.columns = ['HR', 'expectation']
    if ID is not None:
        predictions = pd.concat([ID, hr, expectation], axis=1)
        predictions.columns = ['ID', 'HR', 'expectation']
    else:
        predictions = pd.concat([hr, expectation], axis=1)
        predictions.columns = ['HR', 'expectation']
    return predictions

os.makedirs('results', exist_ok=True)
info = []
for subset, test_data in val_datasets.items():
    if subset in get_param_in_cwd('subsets'):
        results = get_prediction(cph, test_data, ID=test_data['ID'])
        results.to_csv(f'results/{task_type}cox_predictions_{subset}.csv', index=False)
        results['group'] = subset
        info.append(results)
        pd.merge(results, label_data[['ID', event_col, duration_col]], on='ID', how='inner').to_csv(f'features/{task_type}4xtile_{subset}.txt',
                                                                                                    index=False, sep='\t')
info = pd.concat(info, axis=0)
info


