"""
inference.py - Inference and visualization for sol5: 深度（迁移）学习-单（多）中心
Sections:
  Step3: 模型Grad-CAM可视化 (Model Grad-CAM Visualization)
  Step4: DTL特征提取 (DTL Feature Extraction)
"""

# ===== Step3: 模型Grad-CAM可视化 (Model Grad-CAM Visualization) =====

import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'


import matplotlib.pyplot as plt
import monai
from config import get_param  # unified config loader

# 模型日志位置，如果没有更改默认保存位置，并且模型是当天训练出来的，可以不动这个参数。
model_root = get_param('model_root', 'models')
# 模型名称
model_name = get_param('model_name', 'resnet50')
# 设置为使用OKT-crop_max_roi裁剪出来的图片路径，或者你自己训练数据的路径。
mydir = get_param('data_pattern', os.path.join('E:/kunai/data/imaging/CT', 'crop'))
samples = [os.path.join(mydir, f) for f in os.listdir(mydir) if f.endswith('.jpg') or f.endswith('.png')]
samples

from utils.comp2 import extract, init_from_zkey

model, transformer, device = init_from_zkey(os.path.join(model_root, model_name, 'viz'))
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

# 这里的可视化的层需要设置。
target_layer = "layer4.2.conv3"
gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)

import os
import random

from utils.comp2 import show_cam_on_image
from zkey_algo.datasets.image_loader import default_loader

random.shuffle(samples)
viz_dir = r'viz'
os.makedirs(viz_dir, exist_ok=True)
for sample in samples:
    img = default_loader(sample)
    sample_ = transformer(img)
    sample_  = sample_.view(1, *sample_.size()).to(device)
    res_cam = gradcam(x=sample_, class_idx=None)
    fig, axes = plt.subplots(1, 2, figsize=(20, 10), facecolor='white')
    axes[0].imshow(img.resize(sample_.size()[2:]))
    axes[0].axis('off')
    axes[1].imshow(show_cam_on_image(img.resize(sample_.size()[2:]), -res_cam[0][0].cpu(), use_rgb=True, reverse=False))
    axes[1].axis('off')
    plt.savefig(f'{viz_dir}/{os.path.basename(sample)}', bbox_inches = 'tight')
    plt.show()

# ===== Step4: DTL特征提取 (DTL Feature Extraction) =====

#### OKT-convert2jpg

#### OKT-convert2jpg

# 获取数据

import os

from config import get_param  # unified config loader

os.makedirs('features', exist_ok=True)
# 模型日志位置，如果没有更改默认保存位置，并且模型是当天训练出来的，可以不动这个参数。
model_root = get_param('model_root', 'models')
model_name = get_param('model_name', 'resnet50')

# 目录模式
mydir = get_param('data_pattern', os.path.join('E:/kunai/data/imaging/CT', 'crop'))
directory = os.path.expanduser(mydir)
test_samples = [os.path.join(directory, p) for p in os.listdir(directory) if p.endswith('.png') or p.endswith('.jpg')]

# 文件模式
# test_file = ''
# with open(test_file) as f:
#     test_samples = [l.strip() for l in f.readlines()]

# 自定义模式
# test_sampleses = ['path2jpg']
test_samples

#### 获取数据

from utils.comp2 import init_from_zkey, print_feature_hook, reg_hook_on_module

model, transformer, device = init_from_zkey(os.path.join(model_root, model_name, 'viz'))
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

#### 提取特征

from functools import partial

feature_name = 'avgpool'
with open(f'features/DTL_{model_name}_feature.csv', 'w') as outfile:
    hook = partial(print_feature_hook, fp=outfile)
    find_num = reg_hook_on_module(feature_name, model, hook)
    results = extract(test_samples, model, transformer, device, fp=outfile)
outfile.close()

#### 特征读取

import pandas as pd

features = pd.read_csv(f'features/DTL_{model_name}_feature.csv', header=None)
features.columns=['ID'] + [f'DTL_{i}' for i in list(features.columns[1:])]
features.to_csv(f'features/DTL_{model_name}_feature.csv', index=False, encoding='utf-8-sig')
features

from utils.comp1 import compress_df_feature

cm_features = compress_df_feature(features=features, dim=32, prefix='DTL_', not_compress='ID')
cm_features.to_csv(f'features/DTL_{model_name}_compress_features.csv', header=True, index=False)
cm_features

#### 特征读取

