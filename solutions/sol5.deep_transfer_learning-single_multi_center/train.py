"""
train.py - Model training pipeline for sol5: 深度（迁移）学习-单（多）中心
Section:
  Step1: 深度学习模型训练 (Deep Learning Model Training)
"""

# ===== Step1: 深度学习模型训练 (Deep Learning Model Training) =====

import os

from config import get_param  # unified config loader

# model_root，模型存放位置
model_root = get_param('model_root', 'models')
# 设置为使用OKT-crop_max_roi裁剪出来的图片路径，或者你自己训练数据的路径。
data_pattern = get_param('data_pattern', os.path.join('E:/kunai/data/imaging/CT', 'crop'))
# model_name设置为自己训练的模型。
model_name = get_param('model_name', 'resnet50')
epoch = get_param('epoch', 50)

from collections import namedtuple

from zkey_algo.classification.run_classification import main as clf_main

train_f = r'split_info/train-RND-0.txt'
val_f = r'split_info/val-RND-0.txt'
labels_f = r'split_info/labels.txt'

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
              vit_settings = {'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 2048},
              gpus=[0],
              batch_size=32,
              epochs=epoch,
              init_lr=0.01,
              optimizer='sgd',
              retrain=None,
              model_root=model_root,
              add_date=False,
              iters_start=0,
              iters_verbose=1,
              save_per_epoch=False,
              pretrained=True)
# 训练模型
Args = namedtuple("Args", params)
clf_main(Args(**params))

