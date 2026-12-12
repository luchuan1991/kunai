# # Grad-CAM## ### 参数说明## 1. sample_dir： 你自己的样本目录# 2. model_root：你自己的模型目录，注意这里不需要精确到viz目录，所有的Grad-CAM图会生成的此目录的Grad-CAM文件夹# 3. target_layer：你自己喜欢的层的名称，如果不知道具体的参数名字，可以先运行一次，在输入修改。

import os
import random
from glob import glob

import matplotlib
import matplotlib.pyplot as plt
import monai

matplotlib.use('Agg')
os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

from zkey_algo import get_param_in_cwd
from zkey_algo.custom.components.comp2 import (
    init_from_zkey,
    target_layer_mapping,
)
from zkey_algo.datasets.image_loader import default_loader


def viz_sample(samples, thread_id):
    global target_layer
    model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
#     for n, m in model.named_modules():
#         print('Feature name:', n, "|| Module:", m)

    if target_layer is None:
        for n in flist[::-1]:
            if 'conv' in n:
                target_layer = n
                break
    print(f"使用:{target_layer}")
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

model_name = get_param_in_cwd('sel_model_name') or get_param_in_cwd('model_names')[0]
sample_dir = get_param_in_cwd('data_pattern')
model_root = os.path.join(get_param_in_cwd('model_root'), model_name)
target_layer = target_layer_mapping[model_name + '_2D']
samples = glob(os.path.join(sample_dir, '*'))
random.shuffle(samples)
viz_sample(samples, thread_id=1)


