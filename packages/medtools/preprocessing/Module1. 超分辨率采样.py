## 获得视频教程

import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
from zkey_algo import get_param_in_cwd

# 目录模式
scale = get_param_in_cwd('scale', 4)
mydir = get_param_in_cwd('rad_dir', os.path.join(r'/mnt/data/zkey/ZkeyDS/CT', 'images'))
samples = []
for r, ds, fs in os.walk(mydir):
    samples.extend([os.path.join(r, p) for p in fs if p.endswith('.nii.gz')])

# 文件模式
# test_file = ''
# with open(test_file) as f:
#     test_samples = [l.strip() for l in f.readlines()]

# 自定义模式
# test_sampleses = ['path2nii.gz']
samples

from zkey_algo.mietb.super_resolution.eval_super_res_reconstruction import (
    inference as inference_super,
)
from zkey_algo.mietb.super_resolution.eval_super_res_reconstruction import init as init_super

save_dir = get_param_in_cwd('save_dir', None)
print(save_dir)
model, device = init_super(scale)
inference_super(samples, model, device, scale, save_dir=save_dir)

