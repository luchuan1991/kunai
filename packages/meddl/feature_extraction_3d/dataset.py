"""
Dataset splitting for sol12: 3D deep learning + radiomics + clinical fusion.
Splits label CSV and generates DL train/val list files.
"""

# ===== Step 0: Split label CSV and generate DL list files =====

import pandas as pd
from config import get_param  # unified config loader
from utils.comp2 import split_dataset4sol

label_path = get_param('label_file', '/mnt/data/vscode/zcode/data/structured/label.csv')

data = pd.read_csv(label_path)
rt = split_dataset4sol(data, data['label'], cv=False, save_dir='.', n_trails=10, test_size=0.3)
x1, x2 = rt[0]

data = pd.read_csv(r'split_info/label-RND-0.csv')
train_data = data[data['group'] == 'train']
test_data = data[data['group'] != 'train']

rt = split_dataset4sol(train_data, train_data['label'], cv=False, n_trails=10, test_size=0.3, save_dir='.', shuffle=True)
for idx, (train, val) in enumerate(rt):
    val['group'] = 'val'
    rnd = pd.concat([train, val, test_data], axis=0)
    print(rnd['group'].value_counts())
    rnd.to_csv(f'split_info/label-RND-{idx}.csv', index=False)

    # DL list files
    rnd_dl = rnd.copy()
    rnd_dl['ID'] = rnd_dl['ID'].map(lambda x: x.replace('.gz', '.png'))
    rnd_dl[rnd_dl['group'] == 'train'][['ID', 'label']].to_csv(
        f'split_info/train-RND-{idx}.txt', sep='\t', index=False, header=False)
    rnd_dl[rnd_dl['group'] != 'train'][['ID', 'label']].to_csv(
        f'split_info/val-RND-{idx}.txt', sep='\t', index=False, header=False)

# ============================================================
# Step0.生成数据划分.py
# ============================================================
import pandas as pd
from config import get_param  # unified config loader
from utils.comp2 import split_dataset4sol

label_path = '/mnt/data/vscode/zcode/data/structured/label.csv'

# label_path指定你单中心的label文件路径
data = pd.read_csv(label_path)
rt = split_dataset4sol(data, data['label'], cv=False, save_dir='.',  n_trails=10, test_size=0.3, map_ext=False)
x1, x2 = rt[0]

import pandas as pd
from config import get_param  # unified config loader
from utils.comp2 import split_dataset4sol

data = pd.read_csv(r'split_info/label-RND-0.csv')
train_data = data[data['group'] == 'train']
test_data = data[data['group'] != 'train']

rt = split_dataset4sol(train_data, train_data['label'], cv=False, n_trails=10, test_size=0.3, save_dir='.', shuffle=True, map_ext=False)
for idx, (train, val) in enumerate(rt):
    val['group'] = 'val'
    rnd = pd.concat([train, val, test_data], axis=0)
    display(rnd['group'].value_counts())
    rnd.to_csv(f'split_info/label-RND-{idx}.csv', index=False)

    # 2.5D 数据
    rnd['ID'] = rnd['ID'].map(lambda x: x.replace('.gz', '.png'))
    rnd[rnd['group'] == 'train'][['ID', 'label']].to_csv(f'split_info/train-RND-{idx}.txt', sep='\t', index=False, header=False)
    rnd[rnd['group'] != 'train'][['ID', 'label']].to_csv(f'split_info/val-RND-{idx}.txt', sep='\t', index=False, header=False)

