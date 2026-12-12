# ## 统计分析## 通过指定统计分析字段，得到每个特征的p_value，所有的p_value计算都是基于Ttest计算。支持指定不同的分组`group`，例如train、val、test等分组统计。## 对于两大类不同的特征## 1. 离散特征，统计数量以及占比。# 2. 连续特征，统计均值、方差。

import numpy as np
import pandas as pd
from zkey_algo import get_param_in_cwd
from zkey_algo.custom.utils import print_join_info

task = get_param_in_cwd('task_column') or 'label'
# 修改成自己临床数据的文件。
test_data = pd.read_csv(get_param_in_cwd('clinic_file'))
stats_columns = get_param_in_cwd('stats_columns')
continuous_columns = get_param_in_cwd('continuous_columns')
test_data = test_data[[c for c in test_data.columns if c not in  [task]]]
test_data = test_data[['ID'] + [c for c in test_data.columns if c != 'ID']]
group_info = pd.read_csv(get_param_in_cwd('label_file'), dtype={'ID': str})
group_info['ID'] = group_info['ID'].map(lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or  f"{x}".endswith('.nii')) else x)
print_join_info(test_data, group_info)
test_data = pd.merge(test_data, group_info, on='ID', how='inner')
test_data

test_data['group'].value_counts()

def map_cnames(x):
    x = x.strip()
    x = x.replace('-', '_').replace(' ', '_').replace('>', '').replace('/', '_')
    x = x.split('(')[0].strip()
    return x

test_data.columns = list(map(map_cnames, test_data.columns))
test_data.columns

mapping_columns = [c for c in test_data.columns[1:-2] if test_data[c].dtype == object]
mapping_columns

# # 数据映射## 针对所有非数值形式的数据，可以进行类别映射。

from zkey_algo.custom.utils import map2numerical

data, mapping = map2numerical(test_data, mapping_columns=mapping_columns)
mapping

stats_columns = list(test_data.columns)[1:-2]
continuous_columns = []
for c in stats_columns:
    if len(np.unique(data[c])) > 6 or not np.int8 <= data[c].dtype <= np.int64 and sum(np.unique(data[c])) > 3:
#         print(c, np.unique(data[c]), np.int8 <= data[c].dtype <= np.int64)
        continuous_columns.append(c)

continuous_columns

# # 缺失值填充

import os

from zkey_algo.custom.components.comp1 import fillna

os.makedirs('data', exist_ok=True)
data = fillna(data, fill_mod='50%')
data.to_csv('data/clinical.csv', index=False)
data

# ### 输出格式# 支持两种格式数据，分别对应`pretty`参数的`True`和`False`, 当为`True`时，输出的是表格模式，反之则为dict数据。## ```python# def clinic_stats(data: DataFrame, stats_columns: Union[str, List[str]], label_column='label',#                  group_column: str = None, continuous_columns: Union[str, List[str]] = None,#                  pretty: bool = True) -> Union[dict, DataFrame]:#     """##     Args:#         data: 数据#         stats_columns: 需要统计的列名#         label_column: 二分类的标签列，默认`label`#         group_column: 分组统计依据，例如区分训练组、测试组、验证组。#         continuous_columns: 那些列是连续变量，连续变量统计均值方差。#         pretty: bool, 是否对结果进行格式美化。##     Returns:#         stats DataFrame or json##     """# ```

from zkey_algo.custom.components.stats import clinic_stats

pd.set_option('display.max_rows', None)
stats = clinic_stats(data,
                     stats_columns= stats_columns,
                     label_column='group',
                     group_column=None,
                     continuous_columns= continuous_columns,
                     pretty=True, verbose=False)
stats.to_csv('data/statics.csv', index=False, encoding='utf_8_sig')
stats


