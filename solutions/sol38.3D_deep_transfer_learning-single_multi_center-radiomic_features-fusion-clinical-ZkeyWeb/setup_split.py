"""sol38 数据准备：生成 split_info 划分 + 复用预提取组学特征。

从 label_multicenter.csv（train/val 两中心）生成 train/val/test 三组：
  - 原始 val  -> test（外部验证集）
  - 原始 train -> 分层拆为 train(70%) + val(30%)
产出 split_info/label-RND-0.csv、train-RND-0.txt、val-RND-0.txt、labels.txt，
并把预提取的 rad_features.csv 复制到 features/。
"""

# -*- coding: utf-8 -*-
def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value
import os
import shutil

import pandas as pd
from sklearn.model_selection import train_test_split

CT = _KP('E:/kunai/data/imaging/CT')
src = f'{CT}/label_multicenter.csv'
if not os.path.exists(src):
    raise FileNotFoundError(f'多中心 label 不存在：{src}')

data = pd.read_csv(src)
data['ID'] = data['ID'].map(
    lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
data['group'] = data['group'].map(lambda g: 'test' if str(g).lower() == 'val' else g)

train = data[data['group'] == 'train']
test = data[data['group'] == 'test']
tr, val = train_test_split(train, test_size=0.3, stratify=train['label'], random_state=0)
tr = tr.copy(); tr['group'] = 'train'
val = val.copy(); val['group'] = 'val'
rnd = pd.concat([tr, val, test], axis=0).reset_index(drop=True)
rnd = rnd[['ID', 'label', 'group']]

os.makedirs('split_info', exist_ok=True)
rnd.to_csv('split_info/label-RND-0.csv', index=False)
rnd[rnd['group'] == 'train'][['ID', 'label']].to_csv(
    'split_info/train-RND-0.txt', sep='\t', index=False, header=False)
rnd[rnd['group'] != 'train'][['ID', 'label']].to_csv(
    'split_info/val-RND-0.txt', sep='\t', index=False, header=False)
with open('split_info/labels.txt', 'w', encoding='utf-8') as f:
    f.write('0\n1\n')

os.makedirs('features', exist_ok=True)
shutil.copy(f'{CT}/rad_features.csv', 'features/rad_features.csv')

print('[setup] group 分布：')
print(rnd['group'].value_counts().to_string())
print(f'[setup] train={len(tr)} val={len(val)} test={len(test)}')
print('[setup] rad_features.csv 已复制')
