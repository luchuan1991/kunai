# ## 深度学习特征## 提取CT、MRI、内镜、Xray等影像数据的深度学习特征。## ### Zkey步骤## 1. 将待提取的数据转化成jpg，可以参考使用OKT-convert2jpg或者OKT-crop_max_roi两个Zkey工具。# 2. 获取到指定目录的所有图像数据。# 3. 选择要提取什么样的模型的深度学习特征，目前Zkey支持主流的深度学习模型。（可以考虑使用Zkey进行迁移学习）# 4. 提取特征，保存特征文件。

import os

from zkey_algo import get_param_in_cwd

# 目录模式
os.makedirs('features/', exist_ok=True)
mydir = get_param_in_cwd('data_pattern')
directory = os.path.expanduser(mydir)
test_samples = [os.path.join(directory, p) for p in os.listdir(directory) if p.endswith('.nii.gz')]
test_samples

# ## 确定提取特征## 通过关键词获取要提取那一层的特征。使用init_from_zkey，精确到viz目录

from monai.data import ImageDataset
from torch.utils.data import DataLoader
from zkey_algo.custom.components.comp2 import init_from_zkey3d

model_name = get_param_in_cwd('model_name')
model, transformer, device = init_from_zkey3d(os.path.join(get_param_in_cwd('model_root'), model_name, 'viz'))
flist = []
for n, m in model.named_modules():
    flist.append(n)
    print('Feature name:', n, "|| Module:", m)

# ## 提取特征## `Feature name:` 之后的名称为要提取的特征名，例如`layer3.0.conv2`, 一般深度学习特征提取最后一层，例如`avgpool`

from functools import partial

import torch
from zkey_algo.custom.components.comp2 import extract3d, print_feature_hook, reg_hook_on_module

feature_name = flist[-2]
os.makedirs('features', exist_ok=True)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
with open(f'features/{model_name}_features.csv', 'w') as outfile:
    hook = partial(print_feature_hook, fp=outfile)
    find_num = reg_hook_on_module(feature_name, model, hook)
    val_ds = ImageDataset(image_files=test_samples, transform=transformer)
    # create a validation data loader
    val_loader = DataLoader(val_ds, batch_size=1, num_workers=0)
    results = extract3d(val_loader, test_samples, model, device, fp=outfile)

# ## 读取数据

import pandas as pd

features = pd.read_csv(f'features/{model_name}_features.csv', header=None)
features.columns=['ID'] + [f"DL_{i}" for i in range(features.shape[1] - 1)]
features.to_csv(f'features/{model_name}_features.csv', index=False)
features.to_csv('features/dl_features.csv', index=False)
features

# ### 深度特征压缩## 深度学习特征压缩，注意压缩到的维度需要小于样本数## ```python# def compress_df_feature(features: pd.DataFrame, dim: int, not_compress: Union[str, List[str]] = None,#                         prefix='') -> pd.DataFrame:#     """#     压缩深度学习特征#     Args:#         features: 特征DataFrame#         dim: 需要压缩到的维度，此值需要小于样本数#         not_compress: 不进行压缩的列。#         prefix: 所有特征的前缀。##     Returns:##     """# ```

from zkey_algo.custom.components.comp1 import compress_df_feature

cm_features = compress_df_feature(features=features, dim=32, prefix='DL_', not_compress='ID')
cm_features.to_csv(f'features/{model_name}_compress_features.csv', header=True, index=False)
cm_features.to_csv('features/compress_features.csv', header=True, index=False)
cm_features


