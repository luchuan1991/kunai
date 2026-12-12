import numpy as np
import pandas as pd
from config import get_param  # unified config loader
from zkey_algo.custom.utils import print_join_info

task = get_param('task_column', 'label')
p_value = get_param('p_value', 0.05)
# 修改成自己临床数据的文件。
test_data = pd.read_csv(get_param('clinic_file', 'E:/kunai/data/clinical/clinical.csv'))
stats_columns_settings = get_param('stats_columns', None)
continuous_columns_settings = get_param('continuous_columns', None)
mapping_columns_settings = get_param('mapping_columns', None)
test_data = test_data[[c for c in test_data.columns if c != task]]
test_data['ID'] = test_data['ID'].map(lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or  f"{x}".endswith('.nii')) else x)
group_info = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'))
print_join_info(test_data, group_info)
test_data = pd.merge(test_data, group_info, on='ID', how='inner')
test_data

import re


def map_cnames(x):
    x = re.split('[（|(]', x)[0]
    x = x.replace('-', '_').replace(' ', '_').replace('>', '').replace('/', '_')
    return x.strip()

test_data.columns = list(map(map_cnames, test_data.columns))
test_data.columns

stats_columns = stats_columns_settings or list(test_data.columns[1:-2])
test_data = test_data.copy()[['ID'] + stats_columns + ['group', 'label']]
test_data

mapping_columns = mapping_columns_settings or [c for c in test_data.columns[1:-2] if test_data[c].dtype == object]
mapping_columns

from zkey_algo.custom.utils import map2numerical

data, mapping = map2numerical(test_data, mapping_columns=mapping_columns)
mapping

from utils.comp1 import fillna

data = fillna(data, fill_mod='50%')
continuous_columns = []
for col in test_data.columns:
    if test_data[col].apply(lambda x: x.is_integer() if isinstance(x, float) else False).all():
        test_data[col] = test_data[col].astype(int)

for c in stats_columns:
#     print(c, np.unique(test_data[c]), test_data[c].dtype)
    if len(np.unique(test_data[c])) > 5 or not np.int8 <= test_data[c].dtype <= np.int64:
        continuous_columns.append(c)

continuous_columns = continuous_columns_settings or continuous_columns
continuous_columns = [c for c in continuous_columns if c not in ('differentation')]
continuous_columns

import os

os.makedirs('data', exist_ok=True)
data.to_csv('data/clinical.csv', index=False)
data

from utils.stats import clinic_stats

pd.set_option('display.max_rows', None)
stats = clinic_stats(data,
                     stats_columns= stats_columns,
                     label_column=task,
                     group_column='group',
                     continuous_columns= continuous_columns,
                     pretty=True, verbose=True)
stats.to_csv(f'data/stats_{task}.csv', index=False, encoding='utf_8_sig')
stats

from utils.stats import clinic_stats

pd.set_option('display.max_rows', None)
stats = clinic_stats(data,
                     stats_columns= stats_columns,
                     label_column='group',
                     group_column=None,
                     continuous_columns= continuous_columns,
                     pretty=True, verbose=False)
stats.to_csv('data/statics.csv', index=False, encoding='utf_8_sig')
stats

from utils.comp1 import uni_multi_variable_analysis

uni_multi_variable_analysis(data[data['group'] == 'train'], stats_columns, save_dir='img', p_value4multi=p_value, algo='logit')

uni_v = pd.read_csv('img/multivariable_reg.csv')
uni_v = uni_v[uni_v['p_value'] <= 0.05]
sel_data = data[['ID'] + list(uni_v['feature_name']) + ['group', 'label']]
sel_data.to_csv('data/clinic_sel.csv', index=False)
sel_data

uni = pd.read_csv('img/univariable_reg.csv')
uni = uni[[c for c in uni if ('OR' in c and 'Log' not in c) or c in ['feature_name', 'p_value']]]
multi = pd.read_csv('img/multivariable_reg.csv')
multi = multi[[c for c in uni if ('OR' in c and 'Log' not in c) or c in ['feature_name', 'p_value']]]
info = pd.merge(uni, multi, on='feature_name', how='left', suffixes=['_UNI', '_MULTI']).applymap(lambda x: '' if pd.isna(x) else x)
info.to_csv('results/unimulti.csv', index=False)
info

