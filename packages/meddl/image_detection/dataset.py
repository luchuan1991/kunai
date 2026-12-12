# Auto-merged from Step files

# ============================================================
# Step0. 生成数据划分.py
# ============================================================
import pandas as pd
from config import get_param  # unified config loader
from utils.comp2 import split_dataset4sol

label_file = '/mnt/data/vscode/zcode/data/structured/label.csv'

# label_path指定你单中心的label文件路径
data = pd.read_csv(label_file)
rt = split_dataset4sol(data, data['label'], cv=False, save_dir='.',  n_trails=5, test_size=0.3)
x1, x2 = rt[0]

import pandas as pd
from utils.comp2 import split_dataset4sol

label_file = r'split_info/label-RND-0.csv'
data = pd.read_csv(label_file)
train_data = data[data['group'] == 'train']
test_data = data[data['group'] != 'train']

rt = split_dataset4sol(train_data, train_data['label'], cv=False, n_trails=10, test_size=0.3, save_dir='.', shuffle=True)
for idx, (train, val) in enumerate(rt):
    val['group'] = 'val'
    rnd = pd.concat([train, val, test_data], axis=0)
    display(rnd['group'].value_counts())
    rnd.to_csv(f'split_info/label-RND-{idx}.csv', index=False)
    rnd['ID'] = rnd['ID'].map(lambda x: x.replace('.gz', '.png'))
    tr = rnd[rnd['group'] == 'train']
    ts = rnd[rnd['group'] != 'train']
    tr[['ID', get_param('event_col', None), get_param('duration_col', None)]].to_csv('split_info/train-RND-0.txt', sep='\t',
                                                                                       index=False, header=False)
    ts[['ID', get_param('event_col', None), get_param('duration_col', None)]].to_csv('split_info/val-RND-0.txt', sep='\t',
                                                                                       index=False, header=False)

rnd

