"""
train.py - Model training pipeline for sol41: 病理-弱监督深度学习-迁移学习-单（多）中心
Section:
  Step2.1: 深度学习模型训练 (Deep Learning Model Training)
"""

# ===== Step2.1: 深度学习模型训练 (Deep Learning Model Training) =====
import os
from zkey_algo.classification.run_classification import main as clf_main
from collections import namedtuple
from config import get_param  # unified config loader

# 设置参数
train_f = 'split_info/train.txt'
val_f = 'split_info/val.txt'
labels_f = 'split_info/labels.txt'
data_pattern = ''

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
                  model_root=get_param('model_root', 'dl_models'),
                  add_date=False,
                  iters_start=0,
                  iters_verbose=128,
                  save_per_epoch=False,
                  pretrained=True)
    # 训练模型
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

for cv in range(10):
    train_f = rf'split_info/train-RND-{cv}.txt'
    val_f = rf'split_info/val-RND-{cv}.txt'
    for model_name in ['resnet50', 'resnet101']:
        for init_lr in [0.1, 0.05, 0.001]:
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
                          epochs=1,
                          init_lr=0.01,
                          optimizer='sgd',
                          retrain=None,
                          model_root='dl_models',
                          add_date=False,
                          iters_start=0,
                          iters_verbose=1,
                          save_per_epoch=False,
                          pretrained=True)
            # 训练模型
            Args = namedtuple("Args", params)
            clf_main(Args(**params))

