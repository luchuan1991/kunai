# Auto-merged from Step files

# ============================================================
# Step1.3.2 生境特征可视化.py
# ============================================================
# [open-fix] 原始路径 habitat/cluster_3/clusters.npy 不存在；
# 改为从 habitat/cluster_3/ 下取第一个样本的生境聚类 nifti，转成 clusters.npy 后可视化。
import os

import nibabel as nib
import numpy as np

from config import get_param
from utils.habitat import habitat_viz

mydir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
cluster_dir = os.path.join(mydir, 'habitat', 'cluster_3')

samples = sorted(f for f in os.listdir(cluster_dir) if f.endswith(('.nii.gz', '.nii')))
if not samples:
    print('[infer] 未找到生境聚类图，跳过可视化')
else:
    nii_path = os.path.join(cluster_dir, samples[0])
    arr = np.asarray(nib.load(nii_path).get_fdata()).astype(np.int16)
    npy_path = os.path.join(cluster_dir, 'clusters.npy')
    np.save(npy_path, arr)
    print(f'[infer] 可视化样本 {samples[0]}，shape={arr.shape}，生境标签={np.unique(arr).tolist()}')
    habitat_viz(npy_path, with_voxels=True, sample_ratio=0.01)
