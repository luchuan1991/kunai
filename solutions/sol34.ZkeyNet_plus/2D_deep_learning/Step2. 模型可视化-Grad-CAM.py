import os

from config import get_param  # unified config loader
from utils.comp2 import target_layer_mapping

sample_dir = get_param('data_pattern', None)
model_root = os.path.join(get_param('model_root', None), get_param('model_name', None))
target_layer = target_layer_mapping[get_param('model_name', None) + '_2D']

import os
import random

from config import get_param  # unified config loader
from utils.comp2 import init_from_zkey, show_cam_on_image
from zkey_algo.datasets.image_loader import default_loader

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

from glob import glob

import matplotlib
import matplotlib.pyplot as plt
import monai

matplotlib.use('Agg')

samples = glob(os.path.join(sample_dir, '*'))
random.shuffle(samples)
def viz_sample(samples, thread_id):
    model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
    for n, m in model.named_modules():
        print('Feature name:', n, "|| Module:", m)
#     target_layer = "layer4.1.conv2"
#     target_layer = 'features.denseblock4.denselayer32.conv2'
#     target_layer = 'layers.3.1.layers.1.3.4'
#     target_layer = 'avgpool'
#     return
    gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
#     return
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
viz_sample(samples, thread_id=1)
# MultiProcess(func=viz_sample, samples=samples, num_process=1).run()

