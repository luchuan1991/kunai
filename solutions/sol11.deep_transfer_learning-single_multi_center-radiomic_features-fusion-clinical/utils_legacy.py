# Auto-merged from Step files

# ============================================================
# Step3. 特征深度学习提取.py
# ============================================================

#### 获取数据

import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

from config import get_param  # unified config loader

os.makedirs('features', exist_ok=True)
mydir = get_param('data_pattern', None)
samples = [os.path.join(mydir, f) for f in os.listdir(mydir) if f.endswith('.jpg') or f.endswith('.png')]
samples

#### 获取数据

from utils.comp2 import extract, init_from_zkey, print_feature_hook, reg_hook_on_module

model_name = get_param('model_name', None)
model, transformer, device = init_from_zkey(os.path.join(get_param('model_root', None), model_name, 'viz'))
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

#### 提取特征

from functools import partial

feature_name = 'avgpool'
with open(f'features/{model_name}_features.csv', 'w') as outfile:
    hook = partial(print_feature_hook, fp=outfile)
    find_num = reg_hook_on_module(feature_name, model, hook)
    results = extract(samples, model, transformer, device, fp=outfile)

#### 特征读取

import pandas as pd

features = pd.read_csv(f'features/{model_name}_features.csv', header=None)
features.columns=['ID'] + [f"DL_{i}" for i in range(features.shape[1] - 1)]
features.to_csv(f'features/{model_name}_features.csv', index=False)
features

from utils.comp1 import compress_df_feature

cm_features = compress_df_feature(features=features, dim=8, prefix='DL_', not_compress='ID')
cm_features.to_csv(f'features/{model_name}_compress_features.csv', header=True, index=False)

#### 特征读取

