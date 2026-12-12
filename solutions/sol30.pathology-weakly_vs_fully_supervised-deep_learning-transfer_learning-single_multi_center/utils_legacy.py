# Auto-merged from Step files

# ============================================================
# Step1.1 数据预处理-CNN-patch2predict.py
# ============================================================

from config import get_param  # unified config loader
from zkey_algo.mietb.patch_preprocess import patch2predict

sample_dir = get_param('data_pattern', None)
patch2predict(sample_dir)

# ============================================================
# Step1.2. 数据预处理-生成Patch训练数据.py
# ============================================================
import os

import pandas as pd
from config import get_param  # unified config loader

data_pattern = get_param('data_pattern', None)
patch_info = []
for r, ds, fs in os.walk(data_pattern):
    patch_info.extend([pd.read_csv(os.path.join(r, p)) for p in fs if p.endswith('.csv')])

patches = pd.concat(patch_info, axis=0)
patches['ID'] = patches['filename'].map(lambda x: os.path.dirname(x))

# def map2id(x):
#     x = os.path.basename(os.path.dirname(x))
# #     *fname_items, w, h, ltx, lty, rbx, rby = x.split('_')
# #     return '_'.join(fname_items)
#     return x
# patches['ID'] = patches['fpath'].map(map2id)
patches

label_f = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'), dtype={'ID': str})
# label_f['ID'] = label_f['ID'].map(lambda x: str(x).replace('.nii.gz', ''))
patches = pd.merge(patches, label_f, on='ID', how='inner')
patches


train_patches = patches[patches['group'] == 'train']
train_patches[['filename', 'label_y']].to_csv(os.path.join('split_info', 'semi_train.txt'), index=False, header=False, sep='\t')
test_patches = patches[patches['group'] != 'train']
test_patches[['filename', 'label_y']].to_csv(os.path.join('split_info', 'semi_val.txt'), index=False, header=False, sep='\t')


roi = get_param('supervise_label', None)
if roi is None:
    patches = patches[patches['label_x'] != '__background__']
else:
    patches = patches[patches['label_x'] == roi]

train_patches = patches[patches['group'] == 'train']
train_patches[['filename', 'label_y']].to_csv(os.path.join('split_info', 'full_train.txt'), index=False, header=False, sep='\t')
test_patches = patches[patches['group'] != 'train']
test_patches[['filename', 'label_y']].to_csv(os.path.join('split_info', 'full_val.txt'), index=False, header=False, sep='\t')

