def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value

# ===== Step 1.2: 模型可视化-Grad-CAM (2.5D) =====
import os
import random
from glob import glob

import matplotlib
import matplotlib.pyplot as plt
import monai
import pandas as pd

matplotlib.use('Agg')
os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

from config import get_param  # unified config loader
from utils.comp2 import (
    extract,
    init_from_zkey,
    show_cam_on_image,
    target_layer_mapping,
)
from zkey_algo.datasets.image_loader import default_loader


def viz_sample_25d(samples, thread_id):
    model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
    gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
    viz_dir = os.path.join(model_root, 'Grad-CAM')
    os.makedirs(viz_dir, exist_ok=True)
    for sample in samples:
        if os.path.exists(os.path.join(viz_dir, os.path.basename(sample))):
            continue
        img = default_loader(sample)
        num_channels = img.shape[-1]
        sample_ = transformer(img)
        sample_ = sample_.view(1, *sample_.size()).to(device)
        res_cam = gradcam(x=sample_, class_idx=None)
        fig, axes = plt.subplots(1, num_channels + 1, figsize=(4 * (num_channels + 1), 4), facecolor='white')
        for i in range(num_channels):
            axes[i].imshow(img[..., i], cmap='gray')
            axes[i].axis('off')
        imshow = axes[num_channels].imshow(-res_cam[0][0].cpu(), cmap='jet')
        axes[num_channels].axis('off')
        cax = fig.add_axes([0.92, 0.17, 0.02, axes[num_channels].get_position().height])
        plt.colorbar(imshow, cax=cax)
        plt.savefig(f'{viz_dir}/{os.path.basename(sample).replace(".npy", ".png")}', bbox_inches='tight')
        plt.show()
        plt.close(fig)

for model_name in get_param('model_names', None):
    sample_dir = get_param('data_pattern25d', None)
    model_root = os.path.join(get_param('model_root', None), '25D', model_name)
    target_layer = target_layer_mapping[model_name + '_2D']
    samples = glob(os.path.join(sample_dir, '*'))
    random.shuffle(samples)
    viz_sample_25d(samples, thread_id=1)

# ===== Step 2.2: 模型可视化-Grad-CAM (2D) =====
def viz_sample_2d(samples, thread_id):
    model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
    gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
    viz_dir = os.path.join(model_root, 'Grad-CAM')
    os.makedirs(viz_dir, exist_ok=True)
    for sample in samples:
        if os.path.exists(os.path.join(viz_dir, os.path.basename(sample))):
            continue
        img = default_loader(sample)
        sample_ = transformer(img)
        sample_ = sample_.view(1, *sample_.size()).to(device)
        res_cam = gradcam(x=sample_, class_idx=None)
        fig, axes = plt.subplots(1, 3, figsize=(12, 4), facecolor='white')
        axes[0].imshow(img.resize(sample_.size()[2:]))
        axes[0].axis('off')
        imshow = axes[1].imshow(-res_cam[0][0].cpu(), cmap='jet')
        axes[1].axis('off')
        imshow = axes[2].imshow(show_cam_on_image(img.resize(sample_.size()[2:]), -res_cam[0][0].cpu(), use_rgb=True, reverse=False),
                                cmap='jet')
        axes[2].axis('off')
        cax = fig.add_axes([0.92, 0.17, 0.02, axes[2].get_position().height])
        plt.colorbar(imshow, cax=cax)
        plt.savefig(f'{viz_dir}/{os.path.basename(sample).replace(".npy", ".png")}', bbox_inches='tight')
        plt.show()
        plt.close(fig)

for model_name in get_param('model_names', None):
    sample_dir = get_param('data_pattern2d', None)
    model_root = os.path.join(get_param('model_root', None), '2D', model_name)
    target_layer = target_layer_mapping[model_name + '_2D']
    samples = glob(os.path.join(sample_dir, '*'))
    random.shuffle(samples)
    viz_sample_2d(samples, thread_id=1)

# ===== Step 1.3: 特征深度学习提取（2.5D，非必运行）=====
os.makedirs('features', exist_ok=True)
mydir = _KP('E:/kunai/data/imaging/CT/images')
samples = [os.path.join(mydir, f) for f in os.listdir(mydir) if f.endswith('.npy')]

from utils.comp2 import print_feature_hook, reg_hook_on_module

model_root = r'dl_models/MC2/resnet101/viz'
model, transformer, device = init_from_zkey(model_root)
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

from functools import partial

from utils.comp2 import feature_layer_mapping

model_name = os.path.basename(os.path.dirname(model_root))
feature_name = feature_layer_mapping.get(f"{model_name}_2D", 'avgpool')
with open(f'features/{model_name}_features.csv', 'w') as outfile:
    hook = partial(print_feature_hook, fp=outfile)
    find_num = reg_hook_on_module(feature_name, model, hook)
    results = extract(samples, model, transformer, device, fp=outfile)

features = pd.read_csv(f'features/{model_name}_features.csv', header=None)
features.columns = ['ID'] + [f"DL_{i}" for i in range(features.shape[1] - 1)]
features.to_csv(f'features/{model_name}_features.csv', index=False)
features

from utils.comp1 import compress_df_feature

cm_features = compress_df_feature(features=features, dim=8, prefix='DL_', not_compress='ID')
cm_features.to_csv(f'features/{model_name}_compress_features.csv', header=True, index=False)

# ===== Step 2.3: 特征深度学习提取（2D，非必须）=====
mydir = get_param('data_pattern', None)
samples = [os.path.join(mydir, f) for f in os.listdir(mydir) if f.endswith('.jpg') or f.endswith('.png')]

model_name = get_param('model_name', None)
model, transformer, device = init_from_zkey(os.path.join(get_param('model_root', None), model_name, 'viz'))
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

feature_name = 'avgpool'
with open(f'features/{model_name}_features.csv', 'w') as outfile:
    hook = partial(print_feature_hook, fp=outfile)
    find_num = reg_hook_on_module(feature_name, model, hook)
    results = extract(samples, model, transformer, device, fp=outfile)

features = pd.read_csv(f'features/{model_name}_features.csv', header=None)
features.columns = ['ID'] + [f"DL_{i}" for i in range(features.shape[1] - 1)]
features.to_csv(f'features/{model_name}_features.csv', index=False)

cm_features = compress_df_feature(features=features, dim=8, prefix='DL_', not_compress='ID')
cm_features.to_csv(f'features/{model_name}_compress_features.csv', header=True, index=False)

# ============================================================
# Step1.2. 模型可视化-Grad-CAM.py
# ============================================================
import os
import random
from glob import glob

import matplotlib
import pandas as pd

matplotlib.use('Agg')
os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

from config import get_param  # unified config loader
from utils.comp2 import extract, init_from_zkey, target_layer_mapping


def viz_sample(samples, thread_id):
    model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
#     for n, m in model.named_modules():
#         print('Feature name:', n, "|| Module:", m)
    gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
    viz_dir = os.path.join(model_root, 'Grad-CAM')
    os.makedirs(viz_dir, exist_ok=True)
    for sample in samples:
        if os.path.exists(os.path.join(viz_dir, os.path.basename(sample))):
            continue
        img = default_loader(sample)
        num_channels = img.shape[-1]
        sample_ = transformer(img)
        sample_  = sample_.view(1, *sample_.size()).to(device)
        res_cam = gradcam(x=sample_, class_idx=None)
        fig, axes = plt.subplots(1, num_channels + 1, figsize=(4 * (num_channels + 1), 4), facecolor='white')
        for i in range(num_channels):
            axes[i].imshow(img[..., i], cmap='gray')
            axes[i].axis('off')
        imshow = axes[num_channels].imshow(-res_cam[0][0].cpu(),cmap='jet')
        axes[num_channels].axis('off')
        cax = fig.add_axes([0.92, 0.17, 0.02, axes[num_channels].get_position().height])
        plt.colorbar(imshow, cax=cax)
        plt.savefig(f'{viz_dir}/{os.path.basename(sample).replace(".npy", ".png")}', bbox_inches = 'tight')
        plt.show()
        plt.close(fig)

for model_name in get_param('model_names', None):
    sample_dir = get_param('data_pattern25d', None)
    model_root = os.path.join(get_param('model_root', None), '25D', model_name)
    target_layer = target_layer_mapping[model_name + '_2D']
    samples = glob(os.path.join(sample_dir, '*'))
    random.shuffle(samples)
    viz_sample(samples, thread_id=1)

# ============================================================
# Step2.2 模型可视化-Grad-CAM.py
# ============================================================
import os

from config import get_param  # unified config loader
from utils.comp2 import target_layer_mapping

sample_dir = get_param('data_pattern', None)
model_root = os.path.join(get_param('model_root', None), get_param('model_name', None))
target_layer = target_layer_mapping[get_param('model_name', None) + '_2D']

import os
import random

from config import get_param  # unified config loader
from utils.comp2 import extract, init_from_zkey

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

from glob import glob

import matplotlib
import pandas as pd

matplotlib.use('Agg')
from config import get_param  # unified config loader
from utils.comp2 import extract, init_from_zkey, target_layer_mapping


def viz_sample(samples, thread_id):
    model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
#     for n, m in model.named_modules():
#         print('Feature name:', n, "|| Module:", m)
    gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
    viz_dir = os.path.join(model_root, 'Grad-CAM')
    os.makedirs(viz_dir, exist_ok=True)
    for sample in samples:
        if os.path.exists(os.path.join(viz_dir, os.path.basename(sample))):
            continue
        img = default_loader(sample)
        sample_ = transformer(img)
        sample_  = sample_.view(1, *sample_.size()).to(device)
        res_cam = gradcam(x=sample_, class_idx=None)
        fig, axes = plt.subplots(1, 3, figsize=(12, 4), facecolor='white')
    #     axes[0].imshow(-res_cam[0][0].cpu(), cmap='jet')
        axes[0].imshow(img.resize(sample_.size()[2:]))
        axes[0].axis('off')
    #     plt.savefig(f"viz/{os.path.basename(sample).replace('.png', '_se.png')}", bbox_inches = 'tight')
    #     plt.show()
    #     plt.figure(figsize=(10, 10))
    #     plt.axis('off')
        imshow = axes[1].imshow(-res_cam[0][0].cpu(),cmap='jet')
        axes[1].axis('off')
        imshow = axes[2].imshow(show_cam_on_image(img.resize(sample_.size()[2:]), -res_cam[0][0].cpu(), use_rgb=True, reverse=False),
                                cmap='jet')
        axes[2].axis('off')
        cax = fig.add_axes([0.92, 0.17, 0.02, axes[2].get_position().height])
        plt.colorbar(imshow, cax=cax)
        plt.savefig(f'{viz_dir}/{os.path.basename(sample).replace(".npy", ".png")}', bbox_inches = 'tight')
        plt.show()
        plt.close(fig)

for model_name in get_param('model_names', None):
    sample_dir = get_param('data_pattern2d', None)
    model_root = os.path.join(get_param('model_root', None), '2D', model_name)
    target_layer = target_layer_mapping[model_name + '_2D']
    samples = glob(os.path.join(sample_dir, '*'))
    random.shuffle(samples)
    viz_sample(samples, thread_id=1)

