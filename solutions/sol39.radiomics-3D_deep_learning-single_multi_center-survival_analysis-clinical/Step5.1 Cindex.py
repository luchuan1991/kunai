# # Cox生存分析## * `mydir`：自己的数据# * `ostime_column`: 数据对应的生存时间，不一定非的是OST，也可以是DST、FST等。# * `os`：生存状态，不一定非的是OS，也可以是DS、FS等。

import pandas as pd
from zkey_algo import get_param_in_cwd


def get_prediction(mn):
    subsets = get_param_in_cwd('subsets')
    prediction = pd.concat([pd.read_csv(f'results/{mn}_cox_predictions_{subset}.csv') for subset in subsets],
                           axis=0)
    prediction.columns = ['ID', f'{mn}_Exp', mn]
    return prediction[['ID', f'{mn}']]

data = None
for mn in get_param_in_cwd('summary_models'):
    pred = get_prediction(mn)
    pred['ID'] = pred['ID'].astype(str)
    if data is None:
        data = pred
    else:
        data = pd.merge(data, pred, on='ID', how='left')
label_data = pd.read_csv(get_param_in_cwd('label_file'))
label_data['ID'] = label_data['ID'].map(lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or  f"{x}".endswith('.nii')) else x)
data = pd.merge(data, label_data, on='ID', how='inner').drop_duplicates('ID').dropna(axis=0)

data.to_csv('results/joinit_info.csv', index=False)
data

import numpy as np
from lifelines.utils import concordance_index
from zkey_algo.custom.components.metrics import calc_value_95ci


def get_ci(a, sample_num):
    l, h = calc_value_95ci(a, sample_num=sample_num)
    return f"{a:.3f}({l:.3f}-{h:.3f})"

metrics = []
for mn in get_param_in_cwd('summary_models'):
    task = mn.split('-')[-1]
    metric = []
    for subset in get_param_in_cwd('subsets'):
        subdata = data[data['group'] == subset]#.dropna(axis=1)
#         display(subdata)
        cindex = concordance_index(subdata[get_param_in_cwd('duration_col')], subdata[mn], subdata[get_param_in_cwd('event_col')])
        metric.append(get_ci(cindex, sample_num=subdata.shape[0]))
    metrics.append(metric)
metrics = pd.DataFrame(np.array(metrics).T, columns=get_param_in_cwd('summary_models'))
metrics['Cohort'] = get_param_in_cwd('subsets')
metrics.to_csv('results/metrics.csv', index=False)
metrics


