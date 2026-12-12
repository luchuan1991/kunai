"""
sol35 infer 模式：Grad-CAM 可视化（resnet18 多分类模型）。

从 dl_models/{model_name}/viz 加载最优模型，对 crop2d 样本做 Grad-CAM 热力图。
"""
import os
import random
from glob import glob

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from config import get_param  # unified config loader
from utils.comp2 import init_from_zkey, show_cam_on_image
from zkey_algo.datasets.image_loader import default_loader


def run(config='config.yaml', max_samples=8):
    sample_dir = get_param('data_pattern', None)
    model_name = get_param('model_name', 'resnet18')
    model_root = os.path.join(get_param('model_root', 'dl_models'), model_name)
    target_layer = get_param('target_layer', 'layer4.1.conv1')

    import monai
    samples = sorted(glob(os.path.join(sample_dir, '*.png')))
    random.seed(0)
    random.shuffle(samples)
    samples = samples[:max_samples]

    model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
    gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
    viz_dir = os.path.join(model_root, 'Grad-CAM')
    os.makedirs(viz_dir, exist_ok=True)

    for sample in samples:
        out = os.path.join(viz_dir, os.path.basename(sample))
        if os.path.exists(out):
            continue
        try:
            img = default_loader(sample)
            sample_ = transformer(img)
            sample_ = sample_.view(1, *sample_.size()).to(device)
            res_cam = gradcam(x=sample_, class_idx=None)
            fig, axes = plt.subplots(1, 3, figsize=(12, 4), facecolor='white')
            axes[0].imshow(img.resize(sample_.size()[2:]))
            axes[0].axis('off')
            axes[1].imshow(-res_cam[0][0].cpu(), cmap='jet')
            axes[1].axis('off')
            axes[2].imshow(show_cam_on_image(img.resize(sample_.size()[2:]), -res_cam[0][0].cpu(),
                                             use_rgb=True, reverse=False), cmap='jet')
            axes[2].axis('off')
            plt.savefig(out, bbox_inches='tight')
            plt.close(fig)
        except Exception as e:
            print(f'跳过 {os.path.basename(sample)}: {e}')
            plt.close('all')

    print(f'Grad-CAM 完成，输出目录: {viz_dir}')


if __name__ == '__main__':
    run()
