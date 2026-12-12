"""
Sol27 infer 模式：
- Step 1.3 Grad-CAM 可视化（2D 与 2.5D 各采样若干张）；
- Step 1.4 深度学习特征提取（avgpool 前向 hook → features.csv → PCA 压缩到 32 维）。
"""
import os
import random
from functools import partial

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import get_param


def _load_npy(path):
    """加载多通道 .npy（(H,W,C)），返回 (1,C,224,224) 归一化张量（对齐训练归一化）。"""
    import torch
    import torch.nn.functional as F
    arr = np.load(path, allow_pickle=True)
    if arr.ndim == 2:
        arr = arr[..., None]
    if arr.ndim == 3 and 1 < arr.shape[-1] <= 64 and arr.shape[-1] < arr.shape[0]:
        arr = arr.transpose(2, 0, 1)
    C = arr.shape[0]
    x = torch.from_numpy(arr.astype(np.float32))
    if float(x.max()) > 1.5:
        x = x / 255.0
    if x.shape[-1] != 224 or x.shape[-2] != 224:
        x = F.interpolate(x.unsqueeze(0), size=(224, 224),
                          mode="bilinear", align_corners=False).squeeze(0)
    mean = [0.485, 0.456, 0.406][:C] + [0.5] * max(0, C - 3)
    std = [0.229, 0.224, 0.225][:C] + [0.5] * max(0, C - 3)
    mean = torch.tensor(mean, dtype=torch.float32).view(-1, 1, 1)
    std = torch.tensor(std, dtype=torch.float32).view(-1, 1, 1)
    x = (x - mean) / std
    return x.unsqueeze(0)


def _gradcam_2d(model, transformer, device, samples, model_root, sel_model):
    import torch.nn as nn
    import monai
    viz_dir = os.path.join(model_root, sel_model, 'Grad-CAM')
    os.makedirs(viz_dir, exist_ok=True)
    target_layer = None
    for name, m in model.named_modules():
        if isinstance(m, nn.Conv2d):
            target_layer = name
    gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
    from zkey_algo.datasets.image_loader import default_loader
    random.shuffle(samples)
    n_viz = min(8, len(samples))
    for sample in samples[:n_viz]:
        out_p = os.path.join(viz_dir, os.path.basename(sample))
        if os.path.exists(out_p):
            continue
        img = default_loader(sample)
        t = transformer(img)
        sample_ = t.view(1, *t.size()).to(device)
        res_cam = gradcam(x=sample_, class_idx=None)
        fig, axes = plt.subplots(1, 2, figsize=(10, 5), facecolor='white')
        axes[0].imshow(img.resize(sample_.size()[2:]))
        axes[0].axis('off')
        axes[0].set_title('original')
        cam = res_cam[0][0].cpu().detach().numpy()
        axes[1].imshow(img.resize(sample_.size()[2:]))
        axes[1].imshow(cam, cmap='jet', alpha=0.5)
        axes[1].axis('off')
        axes[1].set_title('Grad-CAM')
        plt.savefig(out_p, bbox_inches='tight')
        plt.close(fig)
    print(f'[infer 2D] Grad-CAM 已保存 {n_viz} 张到 {viz_dir}')


def _gradcam_25d(model, device, samples, model_root, sel_model):
    import torch
    import torch.nn as nn
    import monai
    viz_dir = os.path.join(model_root, sel_model, 'Grad-CAM')
    os.makedirs(viz_dir, exist_ok=True)
    target_layer = None
    for name, m in model.named_modules():
        if isinstance(m, nn.Conv2d):
            target_layer = name
    gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
    random.shuffle(samples)
    n_viz = min(8, len(samples))
    for sample in samples[:n_viz]:
        out_p = os.path.join(viz_dir, os.path.basename(sample).replace('.npy', '.png'))
        if os.path.exists(out_p):
            continue
        arr = np.load(sample, allow_pickle=True)
        x = _load_npy(sample).to(device)
        res_cam = gradcam(x=x, class_idx=None)
        num_channels = arr.shape[-1] if arr.ndim == 3 else 1
        fig, axes = plt.subplots(1, num_channels + 1,
                                 figsize=(4 * (num_channels + 1), 4),
                                 facecolor='white')
        for i in range(num_channels):
            ch = arr[..., i] if num_channels > 1 else arr
            axes[i].imshow(ch, cmap='gray')
            axes[i].axis('off')
            axes[i].set_title(f'ch{i}')
        cam = res_cam[0][0].cpu().detach().numpy()
        axes[num_channels].imshow(cam, cmap='jet')
        axes[num_channels].axis('off')
        axes[num_channels].set_title('Grad-CAM')
        plt.savefig(out_p, bbox_inches='tight')
        plt.close(fig)
    print(f'[infer 2.5D] Grad-CAM 已保存 {n_viz} 张到 {viz_dir}')


def _extract_features(model, transformer, device, samples, feat_file, cm_file, prefix):
    from utils.comp2 import extract, print_feature_hook, reg_hook_on_module
    # resnet50 的全局平均池化层，作为特征提取目标层
    feature_name = 'avgpool'
    with open(feat_file, 'w') as outfile:
        hook = partial(print_feature_hook, fp=outfile)
        reg_hook_on_module(model, feature_name, hook)
        extract(samples, model, transformer, device, fp=outfile)

    features = pd.read_csv(feat_file, header=None)
    features.columns = ['ID'] + [f'{prefix}_{c}' for c in list(features.columns[1:])]
    features.to_csv(feat_file, index=False)
    print(f'[infer] 特征提取完成 {feat_file}：{features.shape}')

    from utils.comp1 import compress_df_feature
    cm_features = compress_df_feature(features=features, dim=32, prefix=f'{prefix}_',
                                      not_compress='ID')
    cm_features.to_csv(cm_file, header=True, index=False)
    print(f'[infer] PCA 压缩完成 {cm_file}：{cm_features.shape}')


def run():
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    os.makedirs('features', exist_ok=True)

    from utils.comp2 import init_from_zkey

    # ================= 2D =================
    sel_model = get_param('dl_sel_model', 'resnet50')
    model_root = get_param('model_root', 'dl_models')
    data_pattern = get_param('data_pattern')
    directory = os.path.expanduser(data_pattern)
    samples = sorted(os.path.join(directory, p) for p in os.listdir(directory)
                     if p.endswith(('.png', '.jpg')))

    model, transformer, device = init_from_zkey(os.path.join(model_root, sel_model, 'viz'))
    print(f'[infer 2D] 模型已加载：{sel_model} device={device}，样本数={len(samples)}')

    try:
        _gradcam_2d(model, transformer, device, samples, model_root, sel_model)
    except Exception as e:
        print(f'[infer 2D] Grad-CAM 跳过：{str(e)[:120]}')

    try:
        _extract_features(model, transformer, device, samples,
                          'features/features.csv', 'features/compress_features.csv', 'DL')
    except Exception as e:
        print(f'[infer 2D] 特征提取跳过：{str(e)[:120]}')

    # ================= 2.5D =================
    sel_model_25d = get_param('dl25d_sel_model', 'resnet50')
    model_root_25d = get_param('model25d_root', 'dl25d_models')
    data_pattern_25d = get_param('data25d_pattern')
    directory_25d = os.path.expanduser(data_pattern_25d)
    samples_25d = sorted(os.path.join(directory_25d, p) for p in os.listdir(directory_25d)
                         if p.endswith('.npy'))

    model_25d, transformer_25d, device_25d = init_from_zkey(
        os.path.join(model_root_25d, sel_model_25d, 'viz'))
    print(f'[infer 2.5D] 模型已加载：{sel_model_25d} device={device_25d}，样本数={len(samples_25d)}')

    try:
        _gradcam_25d(model_25d, device_25d, samples_25d, model_root_25d, sel_model_25d)
    except Exception as e:
        print(f'[infer 2.5D] Grad-CAM 跳过：{str(e)[:120]}')

    try:
        _extract_features(model_25d, transformer_25d, device_25d, samples_25d,
                          'features/features25d.csv', 'features/compress_features25d.csv', 'DL25D')
    except Exception as e:
        print(f'[infer 2.5D] 特征提取跳过：{str(e)[:120]}')


if __name__ == '__main__':
    run()
