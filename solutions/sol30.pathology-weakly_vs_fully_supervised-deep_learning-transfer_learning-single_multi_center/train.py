# Auto-merged from Step files

# ============================================================
# Step2.1 深度学习模型训练 - 弱监督.py
# ============================================================
import os
from collections import namedtuple

from config import get_param  # unified config loader
from zkey_algo.classification.run_classification import main as clf_main

# 设置参数
train_f = 'split_info/semi_train.txt'
val_f = 'split_info/semi_val.txt'
labels_f = 'split_info/labels.txt'
data_pattern = get_param('data_pattern', None)

for model_name in get_param('model_name', None):
    params = dict(train=train_f,
                  valid=val_f,
                  labels_file=labels_f,
                  data_pattern=data_pattern,
                  j=4,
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
                  optimizer='adam',
                  retrain=None,
                  model_root=os.path.join(get_param('model_root', None), 'semi_models'),
                  add_date=False,
                  iters_start=0,
                  iters_verbose=128,
                  save_per_epoch=False,
                  pretrained=True)
    # 训练模型
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

# ============================================================
# Step3.1 深度学习模型训练 - 有监督.py
# ============================================================
import os
from collections import namedtuple

from config import get_param  # unified config loader
from zkey_algo.classification.run_classification import main as clf_main

# 设置参数
train_f = 'split_info/full_train.txt'
val_f = 'split_info/full_val.txt'
labels_f = 'split_info/labels.txt'
data_pattern = get_param('data_pattern', None)

for model_name in get_param('model_name', None):
    params = dict(train=train_f,
                  valid=val_f,
                  labels_file=labels_f,
                  data_pattern=data_pattern,
                  j=4,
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
                  model_root=os.path.join(get_param('model_root', None), 'full_models'),
                  add_date=False,
                  iters_start=0,
                  iters_verbose=128,
                  save_per_epoch=False,
                  pretrained=True)
    # 训练模型
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

