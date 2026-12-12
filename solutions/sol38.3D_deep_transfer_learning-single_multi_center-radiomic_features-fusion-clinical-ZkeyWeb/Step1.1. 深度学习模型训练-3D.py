# # Step1.1 深度学习模型训练-3D（List 模式）
# 开源适配版：调用 zkey_algo.classification3d.run_classification3d.main 训练 3D 分类模型。
# 训练后自动对 train/test 预测，生成 results/DTL_{model}_train.csv / _test.csv。

import os
from collections import namedtuple

from zkey_algo import get_param_in_cwd
from zkey_algo.classification3d.run_classification3d import main as clf_main3d

rand_idx = get_param_in_cwd('rand_index', None)
if rand_idx is None:
    train = get_param_in_cwd('train_file') or 'split_info/train-RND-0.txt'
    val = get_param_in_cwd('val_file') or 'split_info/val-RND-0.txt'
else:
    train = f'split_info/train-RND-{rand_idx}.txt'
    val = f'split_info/val-RND-{rand_idx}.txt'

data_pattern = get_param_in_cwd('data_pattern')
roi_size = list(get_param_in_cwd('roi_size', [64, 64, 48]))

vit_settings = {
    'image_size': roi_size[0],
    'frames': roi_size[-1],
    'image_patch_size': 16,
    'frame_patch_size': 2,
    'dim': 1024,
    'depth': 6,
    'heads': 8,
    'mlp_dim': 2048,
    'dropout': 0.1,
    'emb_dropout': 0.1,
}

params = dict(
    train=train,
    val=val,
    labels_file='labels.txt',
    data_pattern=data_pattern,
    j=0,
    max2use=None,
    normalize_method='imagenet',
    model_name=get_param_in_cwd('model_name', 'resnet50'),
    roi_size=roi_size,
    batch_size=get_param_in_cwd('batch_size', 4),
    epochs=get_param_in_cwd('epoch', 50),
    init_lr=get_param_in_cwd('init_lr', 0.001),
    optimizer=get_param_in_cwd('optimizer', 'sgd'),
    retrain=None,
    model_root=get_param_in_cwd('model_root', 'dl_models'),
    n_classes=2,
    in_channels=1,
    val_interval=1,
    save_per_epoch=False,
    iters_verbose=10,
    workers=0,
    vit_settings=vit_settings,
)

Args = namedtuple("Args", params)
clf_main3d(Args(**params))
