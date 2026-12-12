# -*- coding: utf-8 -*-
"""
inference.py —— sol11 Step2：Grad-CAM 可视化。

对验证集（val-RND-0.txt）样本做 Grad-CAM，叠加热力图到原图，
保存至 dl_models/{model_name}/gradcam/。
"""
import glob
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from config import get_param
from utils.comp2 import init_from_zkey, show_cam_on_image


def run_gradcam():
    model_name = get_param('model_name', 'resnet101')
    model_root = get_param('model_root', 'dl_models')
    data_pattern = get_param('data_pattern')

    model, transformer, device = init_from_zkey(os.path.join(model_root, model_name, 'viz'))

    try:
        from monai.visualize import GradCAM
    except Exception as e:
        print(f"[infer] monai 不可用，跳过 Grad-CAM：{e}")
        return

    target_layer = get_param('gradcam_layer', 'layer4')
    cam = GradCAM(nn_module=model, target_layers=target_layer)

    # 验证集样本
    samples = sorted(glob.glob(os.path.join(data_pattern, '*.png')))
    val_f = get_param('val_file', 'split_info/val-RND-0.txt')
    if os.path.exists(val_f):
        with open(val_f, encoding='utf-8') as f:
            val_names = [ln.split('\t')[0].strip() for ln in f if ln.strip()]
        samples = [os.path.join(data_pattern, n) for n in val_names if os.path.exists(os.path.join(data_pattern, n))]
    print(f"[infer] Grad-CAM 样本数：{len(samples)}")

    from PIL import Image

    save_dir = os.path.join(model_root, model_name, 'gradcam')
    os.makedirs(save_dir, exist_ok=True)

    for sample_path in samples:
        try:
            img = Image.open(sample_path).convert('RGB')
            tensor = transformer(img).unsqueeze(0).to(device)
            res = cam(x=tensor)
            cam_map = res[0].detach().cpu().numpy()
            overlay = show_cam_on_image(img, cam_map, use_rgb=True)
            name = os.path.splitext(os.path.basename(sample_path))[0]
            plt.imsave(os.path.join(save_dir, f'{name}_gradcam.png'), overlay)
        except Exception as e:
            print(f"[infer] Grad-CAM 失败 {sample_path}: {e}")

    n_done = len(glob.glob(os.path.join(save_dir, '*_gradcam.png')))
    print(f"[infer] Grad-CAM 完成，保存 {n_done} 张至 {save_dir}")


if __name__ == '__main__':
    run_gradcam()
