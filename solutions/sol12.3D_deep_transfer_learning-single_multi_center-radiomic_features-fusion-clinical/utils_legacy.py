# Auto-merged from Step files

# ============================================================
# Step2. 3D模型可视化.py
# ============================================================
import os

import matplotlib.pyplot as plt
import monai
from config import get_param  # unified config loader

mydir = get_param('data_pattern', None)
# mydir = '自己的目录'
samples = [os.path.join(mydir, f) for f in os.listdir(mydir) if f.endswith('.nii') or f.endswith('.nii.gz')]

# samples = [samples[-1]]
samples

from monai.data import ImageDataset
from torch.utils.data import DataLoader
from utils.comp2 import init_from_zkey3d

model_name = get_param('sel_dl_model_name', None)
model_root = os.path.join(get_param('model_root', None), model_name)
model, transformer, device = init_from_zkey3d(os.path.join(model_root, 'viz'))
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)


target_layer = "layer4.2.conv3"
gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)

val_ds = ImageDataset(image_files=samples, transform=transformer)
# create a validation data loader
val_loader = DataLoader(val_ds, batch_size=1, num_workers=0)
viz_dir = os.path.join(model_root, 'Grad-CAM')
os.makedirs(viz_dir, exist_ok=True)
for sidx, sample_ in enumerate(val_loader):
    res_cam = gradcam(x=sample_.to(device), class_idx=None)
    sample_np = sample_.cpu().detach().numpy()
    for idx in range(sample_.size()[-1]):
        fig, axes = plt.subplots(1, 2, figsize=(10, 5), facecolor='white')
        axes[0].imshow(res_cam[0][0][..., idx].cpu().detach().numpy(), cmap='jet')
        axes[0].axis('off')
        axes[1].imshow(sample_np[0][0][..., idx], cmap='gray')
        axes[1].axis('off')
#         cax = fig.add_axes([0.92, 0.17, 0.02, axes[0].get_position().height])
#         plt.colorbar(imshow, cax=cax)
        plt.savefig(f'{viz_dir}/{os.path.basename(samples[sidx]).replace(".gz", f"_{idx}.png")}', bbox_inches = 'tight')
        plt.show()
        plt.close(fig)

