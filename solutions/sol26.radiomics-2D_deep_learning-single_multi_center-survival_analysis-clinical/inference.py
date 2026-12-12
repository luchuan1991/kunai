"""
Sol26 infer 模式：
- Step 1.3 Grad-CAM 可视化（对 subset 采样，保存到 dl_models/{model}/Grad-CAM/）；
- Step 1.4 深度学习特征提取（avgpool 前向 hook → features.csv → PCA 压缩到 32 维）。
"""
import os
import random

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

from config import get_param


def run():
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    os.makedirs('features', exist_ok=True)

    sel_model = get_param('dl_sel_model', 'resnet50')
    model_root = get_param('model_root', 'dl_models')
    data_pattern = get_param('data_pattern', None)
    directory = os.path.expanduser(data_pattern)
    samples = sorted(
        os.path.join(directory, p) for p in os.listdir(directory)
        if p.endswith(('.png', '.jpg')))

    from utils.comp2 import init_from_zkey, extract, print_feature_hook, reg_hook_on_module

    model, transformer, device = init_from_zkey(os.path.join(model_root, sel_model, 'viz'))
    print(f'[infer] 模型已加载：{sel_model} device={device}，样本数={len(samples)}')

    # ---- Step 1.3: Grad-CAM（对前 N 个样本可视化）----
    try:
        import monai
        import torch.nn as nn
        viz_dir = os.path.join(model_root, sel_model, 'Grad-CAM')
        os.makedirs(viz_dir, exist_ok=True)
        # 取最后一个卷积层作为 CAM 目标层
        target_layer = None
        for name, m in model.named_modules():
            if isinstance(m, nn.Conv2d):
                target_layer = name
        gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
        random.shuffle(samples)
        n_viz = min(8, len(samples))
        from zkey_algo.datasets.image_loader import default_loader
        for sample in samples[:n_viz]:
            out_p = os.path.join(viz_dir, os.path.basename(sample))
            if os.path.exists(out_p):
                continue
            img = default_loader(sample)
            sample_ = transformer(img)
            sample_ = sample_.view(1, *sample_.size()).to(device)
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
        print(f'[infer] Grad-CAM 已保存 {n_viz} 张到 {viz_dir}')
    except Exception as e:
        print(f'[infer] Grad-CAM 跳过：{str(e)[:120]}')

    # ---- Step 1.4: 特征提取 + PCA ----
    try:
        from utils.comp2 import feature_layer_mapping
        if sel_model in feature_layer_mapping:
            feature_name = feature_layer_mapping[sel_model]
        else:
            feature_name = 'avgpool'
    except Exception:
        feature_name = 'avgpool'

    from functools import partial

    feat_file = 'features/features.csv'
    with open(feat_file, 'w') as outfile:
        hook = partial(print_feature_hook, fp=outfile)
        reg_hook_on_module(feature_name, model, hook)
        extract(samples, model, transformer, device, fp=outfile)

    features = pd.read_csv(feat_file, header=None)
    features.columns = ['ID'] + [f'DL_{c}' for c in list(features.columns[1:])]
    features.to_csv(feat_file, index=False)
    print(f'[infer] 特征提取完成：{features.shape}')

    from utils.comp1 import compress_df_feature
    cm_features = compress_df_feature(features=features, dim=32, prefix='DL_',
                                      not_compress='ID')
    cm_features.to_csv('features/compress_features.csv', header=True, index=False)
    print(f'[infer] PCA 压缩完成：{cm_features.shape}')


if __name__ == '__main__':
    run()
