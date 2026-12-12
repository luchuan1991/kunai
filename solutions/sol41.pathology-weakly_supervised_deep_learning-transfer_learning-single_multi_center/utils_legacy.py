"""
utils.py - Data preprocessing utilities for sol41: 病理-弱监督深度学习-迁移学习-单（多）中心
Section:
  Step1.1: 数据预处理-筛选病理Patch (Data Preprocessing - Filter Pathology Patches)
  Step1.2: 数据预处理-生成Patch训练数据 (Data Preprocessing - Generate Patch Training Data)
"""

# ===== Step1.1: 数据预处理-筛选病理Patch (Data Preprocessing - Filter Pathology Patches) =====

from config import get_param  # unified config loader
from zkey_algo.mietb.patch_preprocess import patch2predict

sample_dir = get_param('data_pattern', None)
patch2predict(sample_dir)

# ===== Step1.2: 数据预处理-生成Patch训练数据 (Data Preprocessing - Generate Patch Training Data) =====
import os

import pandas as pd
from config import get_param  # unified config loader

data_pattern = get_param('data_pattern', None)
patches = []
for r, ds, fs in os.walk(data_pattern):
    patches.extend([os.path.join(r, p) for p in fs if p.endswith('.jpg')])

patches = pd.DataFrame(patches, columns=['fpath'])
patches['fname'] = patches['fpath'].map(lambda x: os.path.basename(x))

def map2id(x):
    x = os.path.basename(x)
    *fname_items, w, h, ltx, lty, rbx, rby = x.split('_')
    return '_'.join(fname_items)
patches['ID'] = patches['fpath'].map(map2id)
patches

label_f = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'))
label_f['ID'] = label_f['ID'].map(lambda x: str(x).replace('.nii.gz', ''))
patches = pd.merge(patches, label_f, on='ID', how='inner')
patches


train_patches = patches[patches['group'] == 'train']
train_patches[['fpath', 'label']].to_csv(os.path.join('split_info', 'train.txt'), index=False, header=False, sep='\t')
test_patches = patches[patches['group'] != 'train']
test_patches[['fpath', 'label']].to_csv(os.path.join('split_info', 'val.txt'), index=False, header=False, sep='\t')

