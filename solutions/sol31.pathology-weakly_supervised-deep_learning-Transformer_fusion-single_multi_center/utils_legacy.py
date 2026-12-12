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

import numpy as np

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

# ============================================================
# Step3.4 Transformer融合.py
# ============================================================
import os

import pandas as pd
from config import get_param  # unified config loader

bagsize = get_param('bagsize', None)
model_root = os.path.join(get_param('model_root', None), 'semi_models', get_param('sel_model', None)['semi'])
features = pd.read_csv(os.path.join(model_root, 'viz', 'dlfeatures.csv'), header=None)
features.columns = ['ID'] + [f'DL_{i}' for i in range(features.shape[-1] - 1)]
all_features = features
all_features

def get_ID(x):
    items = x.split('_')
    return '_'.join(items[:-6])
all_features['ID'] = all_features['ID'].map(lambda x: get_ID(x))
all_features

all_2048_features = []
for sid in set(all_features['ID']):
    sample_features = all_features[all_features['ID'] == sid]
    if sample_features.shape[0] > bagsize:
        sample_features = sample_features.sample(n=bagsize)
    all_2048_features.append(sample_features)
all_2048_features = pd.concat(all_2048_features, axis=0)
all_2048_features.to_csv(os.path.join(model_root, f'dl{bagsize}.csv'), index=False)
all_2048_features

import os

import pandas as pd
from config import get_param  # unified config loader

label_data = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'), dtype={'ID': str})
for ug in get_param('subsets', None):
    sub_group = label_data[label_data['group'] == ug]
    display(sub_group)
    sub_features = pd.merge(all_2048_features, sub_group[['ID']], on='ID', how='inner')
    print(ug, len(np.unique(sub_group['ID'])), len(np.unique(sub_features['ID'])))
    sub_features.to_csv(f'{model_root}/{ug}.csv', index=False)

import os
from collections import namedtuple

from config import get_param  # unified config loader
from zkey_algo.fusion.MultiTransformer.run_model import train_categorical_model as clf_main

data_root = os.path.join(get_param('model_root', None), 'semi_models', get_param('sel_model', None)['semi'])
# 单中心设置参数
train = os.path.join(data_root, 'train.csv')
val = os.path.join(data_root, 'test.csv')
tests = []

# 多中心设置参数
# train = os.path.join(data_root, 'train.csv')
# val = os.path.join(data_root, 'val.csv')
# tests = [os.path.join(data_root, subset + '.csv') for subset in get_param('subsets', None)
#          if subset not in ['train', 'val'] and os.path.exists(os.path.join(data_root, subset + '.csv'))]
print(tests)
# tests = [os.path.join(data_root, 'NHH-GC.csv')]
target_file = get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv')
input_dim = features.shape[1] - 1
normalize = False
header = 0

bags_size = 32
for bags_size in [bags_size]:
    params = dict(train=train,
                  val=val,
                  tests=tests,
                  target_file=target_file,
                  j=6,
                  input_dim=input_dim,
                  bags_size=bags_size,
                  normalize=normalize,
                  header=header,
                  gpus=[0],
                  batch_size=16,
                  model_name='Transformer',
                  epochs=get_param('transformer_epoch', 100),
                  init_lr=0.001,
                  optimizer='sgd',
                  model_root=os.path.join(get_param('model_root', None), 'Transformer'),
                  add_date=False,
                  retrain='',
                  iters_start=0,
                  iters_verbose=4,
                  save_per_epoch=False,
                  pretrained=True)
    # 训练模型
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from config import get_param  # unified config loader
from utils import metrics
from utils.comp1 import draw_roc


def get_log(epoch):
    log_ = pd.concat([pd.read_csv(os.path.join(root, f'../train/Epoch-{epoch}_spec.csv'), dtype={'ID': str}),
                      pd.read_csv(os.path.join(root, f'../valid/Epoch-{epoch}_spec.csv'), dtype={'ID': str})], axis=0)
    log_.columns = ['ID', 'label-0', 'label-1']
    log_['ID'] = log_['ID'].astype(str)
    return log_

os.makedirs('img', exist_ok=True)
label_data = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'), dtype={'ID': str})
ep_map = { bagsize: get_param('sel_epoch', None)['transformer']}
metrics_df = []
dim = 1024
for dim in ep_map.keys():
    model_root = os.path.join(get_param('model_root', None), 'Transformer')
    root = os.path.join(model_root, 'Transformer', 'viz')
    all_gt = []
    all_pred = []
    metric_df = []
    for idx, subset in enumerate(get_param('subsets', None)):
        sub_group = get_log(ep_map[dim])
        sub_group.columns = ['ID', 'label-0', 'label-1']
        sub_group = pd.merge(sub_group, label_data[label_data['group'] == subset], on='ID', how='inner')
        sub_group[['ID', 'label-0', 'label-1']].to_csv(f'results/Transformer_Transformer_{subset}.csv', index=False)
        all_gt.append(np.array(sub_group['label']))
        all_pred.append(np.array(sub_group['label-1']))
        acc, auc, ci, tpr, tnr, ppv, npv, _, _, _, thres = metrics.analysis_pred_binary(np.array(sub_group['label']),
                                                                                        np.array(sub_group['label-1']))
        ci = f"{ci[0]:.4f}-{ci[1]:.4f}"
        metric_df.append([acc, auc, ci, tpr, tnr, ppv, npv, thres, subset])
    metric_df = pd.DataFrame(metric_df, columns=['Acc', 'AUC', '95% CI', 'Sensitivity', 'Specificity', 'PPV', 'NPV', 'Youden', 'Cohort'])
    metric_df['Dim'] = dim
    metrics_df.append(metric_df)
    draw_roc(all_gt, all_pred, labels=get_param('subsets', None), title=f"Transformer {dim} Dimension CNN Features")
    plt.savefig('img/Transformer_Transformer_roc.svg', bbox_inches='tight')
    plt.show()
metrics_df = pd.concat(metrics_df, axis=0)
metric_df.to_csv('results/Transformer_cmp.csv', index=False)
metrics_df

