# # Cox生存分析## * `mydir`：自己的数据# * `ostime_column`: 数据对应的生存时间，不一定非的是OST，也可以是DST、FST等。# * `os`：生存状态，不一定非的是OS，也可以是DS、FS等。

import os

import pandas as pd
from lifelines import CoxPHFitter
from lifelines.utils import concordance_index
from zkey_algo import get_param_in_cwd

event_col = get_param_in_cwd('event_col')
group_info = 'group'
task_type = 'Combined_'
duration_col= get_param_in_cwd('duration_col')
data = pd.read_csv('features/Clinical_features_mulsel.csv')
# data = normalize_df(data, not_norm='ID')
label_data = pd.read_csv(get_param_in_cwd('label_file'))
label_data['ID'] = label_data['ID'].map(lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or  f"{x}".endswith('.nii')) else x)

data = pd.merge(data, label_data[['ID', event_col, duration_col, 'group']], on='ID', how='inner')
data

def get_sig(prefix):
    results = [pd.read_csv(f'results/{prefix}_cox_predictions_{subset}.csv')for subset in get_param_in_cwd('subsets')]
    results = pd.concat(results, axis=0)
    return results

mn = {'Radiomics': 'Radiomics'}
for sig in mn:
    signature = get_sig(mn[sig])
    signature.columns = ['ID', sig, '-']
    data = pd.merge(data, signature, on='ID', how='inner')
data

def get_dl():
    sel_model = get_param_in_cwd('dl_sel_model')
    model_root = os.path.join(get_param_in_cwd('model_root'), sel_model)
    if not os.path.exists(model_root):
        raise ValueError(f'配置有问题: dl_sel_model, 选择的模型{sel_model}不存在！')
    sel_epoch = get_param_in_cwd('dl_sel_epoch')
    if sel_epoch is None:
        results = [pd.read_csv(os.path.join(model_root, 'viz', f'BST_{subset}_RESULTS.txt'), sep='\t', header=None,
                               names=['ID', 'DL', 'event_', 'duration_']) for subset in ['TRAIN', 'VAL']]
    else:
        results = [pd.read_csv(os.path.join(model_root, 'subset', f'Epoch-{sel_epoch}.txt'), sep='\t', header=None,
                               names=['ID', 'DL', 'event_', 'duration_']) for subset in ['train', 'valid']]
    results = pd.concat(results, axis=0)
    results['ID'] = results['ID'].map(lambda x: os.path.basename(x).replace('.png', '.gz'))
    # 统一方向：risk 越大风险越高 -> 取负得「越大=生存越久」，与 Clinical/Radiomics/Combined 的 expectation 对齐
    results['DL'] = -results['DL']
    return results

data = pd.merge(data, get_dl()[['ID', 'DL']], on='ID', how='inner')
for subset in get_param_in_cwd('subsets'):
    sdata = data[data[group_info] == subset]
    sdata[['ID', '-', 'DL']].to_csv(f'results/DL_cox_predictions_{subset}.csv', index=False)
data

from collections import OrderedDict

group_info = 'group'
train_data = data[(data[group_info] == 'train')]

subsets = get_param_in_cwd('subsets')
val_datasets = OrderedDict()
for subset in subsets:
    val_data = data[data[group_info] == subset]
    val_datasets[subset] = val_data
    val_data.to_csv(f'features/{task_type}{subset}_cox.csv', index=False)

print('，'.join([f"{subset}样本数：{d_.shape}" for subset, d_ in val_datasets.items()]))

import matplotlib.pyplot as plt
from lifelines import KaplanMeierFitter
from lifelines.plotting import add_at_risk_counts
from lifelines.statistics import logrank_test

c_index_list = []
thres = 1e-4
bst_split = {'train': 1.0, 'val':1, 'test': 1}
loc = {'train': 0.5, 'val':0.5, 'test': 0.5}
for subset, test_data in val_datasets.items():
    c_index = concordance_index(test_data[get_param_in_cwd('duration_col')], test_data['DL'],
                                test_data[get_param_in_cwd('event_col')])
    cox_data = test_data.copy()
    mean = float(cox_data[['DL']].describe().loc['50%'])
    cox_data['HR'] = test_data['DL'] <= mean


    # 根据你自己设置的阈值
#     cox_data['HR'] = cox_data['DL'] > bst_split[subset]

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
    plt.legend(loc=3)
    y_min, y_max = plt.ylim()
    plt.text(0.5, y_min + (y_max-y_min) / 4, f"P{p_value}")
    plt.xlabel('Time(months)')
    add_at_risk_counts(kmf_high, kmf_low, rows_to_show=['At risk'])
    plt.savefig(f'img/DL_KM_{subset}.svg', bbox_inches='tight')
    plt.show()

# ## Cox概览## 所有Cox回归的必要数据，主要关注的数据有3个# 1. `Concordance`: c-index# 2. `exp(coef)`: 每个特征对应的HR，同时也有期对应的95%分位数。# 3. `p`: 表示特征是否显著。


cph = CoxPHFitter(penalizer=0.3)
cph.fit(train_data[[c for c in train_data.columns if c not in ['ID', 'group'] and not c.startswith('-')]],
        duration_col=duration_col, event_col=event_col)
cph.print_summary()

# #### 输出每个特征的HR

cph.concordance_index_

import matplotlib.pyplot as plt

plt.figure(figsize=(10, train_data.shape[1]-4))
cph.plot(hazard_ratios=True)
plt.savefig(f'img/{task_type}_feature_pvalue.svg')
plt.show()

from zkey_algo import get_param_in_cwd
from zkey_algo.custom.components import nomogram

cox_data = train_data.round(decimals=2)
sur_name = get_param_in_cwd('time_settings')
nomogram.nomogram(train_data, duration=duration_col, result=event_col,
                  columns=[c for c in train_data.columns if c not in ['ID', 'group', duration_col, event_col] and not c.startswith('-')],
                  survs=list(sur_name.values()), surv_names=list(sur_name.keys()), with_r=False,
                  width=7000, height=5000, save_name='img/nomogram.png',
                  x_range='0.01,0.25,0.5,0.75,0.95')

# # KM 曲线## 根据HR进行分组，计算KM以及log ranktest

from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.plotting import add_at_risk_counts
from lifelines.statistics import logrank_test

thres = 1e-4
bst_split = {'train': 1.0, 'val':1, 'test': 1}
for subset, test_data in val_datasets.items():
    c_index = cph.score(test_data[[c for c in test_data.columns if c != 'ID']], scoring_method="concordance_index")
    # 根据模型预测的生存时间与人群中位数进行分组
    # y_pred = cph.predict_median(test_data[[c for c in test_data.columns if c != 'ID']])
    # cox_data = pd.concat([test_data, y_pred], axis=1)
    # mean = cox_data.describe()[0.5]['mean']
    # cox_data['HR'] = cox_data[0.5] < mean

    # 根据模型预测HR的分位数进行分组
    y_pred = cph.predict_partial_hazard(test_data[[c for c in test_data.columns if c != 'ID']])
    cox_data = pd.concat([test_data, y_pred], axis=1)
    mean = cox_data.describe()[0]['50%']
    cox_data['HR'] = cox_data[0] > mean

    # 根据模型预测HR进行分组
#     cox_data['HR'] = cox_data[0] > 1
    # 根据你自己设置的阈值
#     cox_data['HR'] = cox_data[0] > bst_split[subset]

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
    plt.legend(loc=3)
    y_min, y_max = plt.ylim()
    plt.text(0.5, y_min + (y_max-y_min) / 4, f"P{p_value}")
    plt.xlabel('Time(months)')
    add_at_risk_counts(kmf_high, kmf_low, rows_to_show=['At risk'])
    plt.savefig(f'img/{task_type}KM_{subset}.svg', bbox_inches='tight')
    plt.show()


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


