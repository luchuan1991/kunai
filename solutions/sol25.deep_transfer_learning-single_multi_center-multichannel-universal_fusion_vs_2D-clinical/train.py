# ===== Step 1.1: 深度学习模型训练 - 通道融合2.5D =====
import os
from collections import namedtuple

from config import get_param  # unified config loader
from zkey_algo.classification.run_classification import main as clf_main

# 设置参数
compare_settings = get_param('compare_settings', None)
train_f = get_param('train25d_file', None)
val_f = get_param('val25d_file', None)
labels_f = get_param('label25d_file', None)
data_pattern = get_param('data_pattern25d', None)
in_channels = get_param('in_channels', None)

for model_name in get_param('model_names', None):
    params = dict(train=train_f,
                  valid=val_f,
                  labels_file=labels_f,
                  data_pattern=data_pattern,
                  j=0,
                  max2use=None,
                  val_max2use=None,
                  batch_balance=False,
                  normalize_method='imagenet',
                  model_name=model_name,
                  vit_settings={'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 768},
                  gpus=[0],
                  batch_size=32,
                  epochs=get_param('epoch', 50),
                  init_lr=0.01,
                  optimizer='sgd',
                  retrain=None,
                  model_root=os.path.join(get_param('model_root', 'dl_models'), '25D'),
                  add_date=False,
                  iters_start=0,
                  iters_verbose=1,
                  save_per_epoch=False,
                  in_channels=in_channels,
                  pretrained=False)
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

# ===== Step 2.1: 深度学习模型训练 - 2D =====
train_f = get_param('train2d_file', None)
val_f = get_param('val2d_file', None)
labels_f = get_param('label2d_file', None)
data_pattern = get_param('data_pattern2d', None)

for model_name in get_param('model_names', None):
    params = dict(train=train_f,
                  valid=val_f,
                  labels_file=labels_f,
                  data_pattern=data_pattern,
                  j=0,
                  max2use=None,
                  val_max2use=None,
                  batch_balance=False,
                  normalize_method='imagenet',
                  model_name=model_name,
                  vit_settings={'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 768},
                  gpus=[0],
                  batch_size=32,
                  epochs=get_param('epoch', 50),
                  init_lr=0.01,
                  optimizer='sgd',
                  retrain=None,
                  model_root=os.path.join(get_param('model_root', 'dl_models'), '2d'),
                  add_date=False,
                  iters_start=0,
                  iters_verbose=1,
                  save_per_epoch=False,
                  pretrained=True)
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

# ============================================================
# Step1.1 深度学习模型训练-通道融合2.5D.py
# ============================================================
import os
from collections import namedtuple

from config import get_param  # unified config loader
from zkey_algo.classification.run_classification import main as clf_main

# 设置参数
compare_settings = get_param('compare_settings', None)
train_f = get_param('train25d_file', None)
val_f = get_param('val25d_file', None)
labels_f = get_param('label25d_file', None)
data_pattern =  get_param('data_pattern25d', None)
in_channels = get_param('in_channels', None)

for model_name in get_param('model_names', None):
    params = dict(train=train_f,
                  valid=val_f,
                  labels_file=labels_f,
                  data_pattern=data_pattern,
                  j=0,
                  max2use=None,
                  val_max2use=None,
                  batch_balance=False,
                  normalize_method='imagenet',
                  model_name=model_name,
                  vit_settings = {'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 768},
                  gpus=[0],
                  batch_size=32,
                  epochs=get_param('epoch', 50),
                  init_lr=0.01,
                  optimizer='sgd',
                  retrain=None,
                  model_root=os.path.join(get_param('model_root', 'dl_models'), '25D'),
                  add_date=False,
                  iters_start=0,
                  iters_verbose=1,
                  save_per_epoch=False,
                  in_channels=in_channels,
                  pretrained=False)
    # 训练模型
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

# ============================================================
# Step2.1. 深度学习模型训练-2D.py
# ============================================================
import os
from collections import namedtuple

from config import get_param  # unified config loader
from zkey_algo.classification.run_classification import main as clf_main

# 设置参数
train_f = get_param('train2d_file', None)
val_f = get_param('val2d_file', None)
labels_f = get_param('label2d_file', None)
data_pattern =  get_param('data_pattern2d', None)

for model_name in get_param('model_names', None):
    params = dict(train=train_f,
                  valid=val_f,
                  labels_file=labels_f,
                  data_pattern=data_pattern,
                  j=0,
                  max2use=None,
                  val_max2use=None,
                  batch_balance=False,
                  normalize_method='imagenet',
                  model_name=model_name,
                  vit_settings = {'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 768},
                  gpus=[0],
                  batch_size=32,
                  epochs=get_param('epoch', 50),
                  init_lr=0.01,
                  optimizer='sgd',
                  retrain=None,
                  model_root=os.path.join(get_param('model_root', 'dl_models'), '2d'),
                  add_date=False,
                  iters_start=0,
                  iters_verbose=1,
                  save_per_epoch=False,
                  pretrained=True)
    # 训练模型
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

