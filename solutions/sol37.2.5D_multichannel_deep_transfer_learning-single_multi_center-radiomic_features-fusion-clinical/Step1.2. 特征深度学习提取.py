# ## 深度学习特征## 提取CT、MRI、内镜、Xray等影像数据的深度学习特征。## ### Zkey步骤## 1. 将待提取的数据转化成jpg，可以参考使用OKT-convert2jpg或者OKT-crop_max_roi两个Zkey工具。# 2. 获取到指定目录的所有图像数据。# 3. 选择要提取什么样的模型的深度学习特征，目前Zkey支持主流的深度学习模型。（可以考虑使用Zkey进行迁移学习）# 4. 提取特征，保存特征文件。

from zkey_algo.custom.Manager import zkey_algo

zkey_algo('深度学习特征提取')

# ## 获取待提取特征的文件## 提供两种批量处理的模式：# 1. 目录模式，提取指定目录下的所有jpg文件的特征。# 2. 文件模式，待提取的数据存储在文件中，每行一个样本。## 当然也可以在最后自己指定手动提取指定若干文件。

#### 获取数据
from zkey_algo.custom.Manager import zkey_algo

zkey_algo('深度学习特征提取|获取数据')

import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

from zkey_algo import get_param_in_cwd

os.makedirs('features', exist_ok=True)
mydir = get_param_in_cwd('data_pattern')
samples = [os.path.join(mydir, f) for f in os.listdir(mydir) if f.endswith('.npy')]
samples

# ## 确定提取特征## 通过关键词获取要提取那一层的特征。## ### 支持的模型名称## 模型名称替换代码中的 `model_name`变量的值。## | **模型系列** | **模型名称**                                                 |# | ------------ | ------------------------------------------------------------ |# | AlexNet      | alexnet                                                      |# | VGG          | vgg11, vgg11_bn, vgg13, vgg13_bn, vgg16, vgg16_bn, vgg19_bn, vgg19 |# | ResNet       | resnet18, resnet34, resnet50, resnet101, resnet152, resnext50_32x4d, resnext101_32x8d, wide_resnet50_2, wide_resnet101_2 |# | DenseNet     | densenet121, densenet169, densenet201, densenet161           |# | Inception    | googlenet, inception_v3                                      |# | SqueezeNet   | squeezenet1_0, squeezenet1_1                                 |# | ShuffleNetV2 | shufflenet_v2_x2_0, shufflenet_v2_x0_5, shufflenet_v2_x1_0, shufflenet_v2_x1_5 |# | MobileNet    | mobilenet_v2, mobilenet_v3_large, mobilenet_v3_small         |# | MNASNet      | mnasnet0_5, mnasnet0_75, mnasnet1_0, mnasnet1_3              |

#### 获取数据
from zkey_algo.custom.Manager import zkey_algo

zkey_algo('深度学习特征提取|确定模型和特征')

from zkey_algo.custom.components.comp2 import (
    extract,
    init_from_zkey,
    print_feature_hook,
    reg_hook_on_module,
)

model_name = get_param_in_cwd('sel_model_name') or get_param_in_cwd('model_names')[0]
model, transformer, device = init_from_zkey(os.path.join(get_param_in_cwd('model_root'), model_name, 'viz'))
flist = []
for n, m in model.named_modules():
    flist.append(n)
    print('Feature name:', n, "|| Module:", m)

# ## 提取特征## `Feature name:` 之后的名称为要提取的特征名，例如`layer3.0.conv2`, 一般深度学习特征提取最后一层，例如`avgpool`

#### 提取特征
from zkey_algo.custom.Manager import zkey_algo

zkey_algo('深度学习特征提取|提取特征')

from functools import partial

feature_name = flist[-2]
with open(f'features/{model_name}_features.csv', 'w') as outfile:
    hook = partial(print_feature_hook, fp=outfile)
    find_num = reg_hook_on_module(feature_name, model, hook)
    results = extract(samples, model, transformer, device, fp=outfile)

# ## 读取数据

#### 特征读取
from zkey_algo.custom.Manager import zkey_algo

zkey_algo('深度学习特征提取|特征读取')

import pandas as pd

features = pd.read_csv(f'features/{model_name}_features.csv', header=None)
features.columns=['ID'] + [f"DL_{i}" for i in range(features.shape[1] - 1)]
features.to_csv(f'features/{model_name}_features.csv', index=False)
features.to_csv('features/dl_features.csv', index=False)
features

# ### 深度特征压缩## 深度学习特征压缩，注意压缩到的维度需要小于样本数## ```python# def compress_df_feature(features: pd.DataFrame, dim: int, not_compress: Union[str, List[str]] = None,#                         prefix='') -> pd.DataFrame:#     """#     压缩深度学习特征#     Args:#         features: 特征DataFrame#         dim: 需要压缩到的维度，此值需要小于样本数#         not_compress: 不进行压缩的列。#         prefix: 所有特征的前缀。##     Returns:##     """# ```

from zkey_algo.custom.components.comp1 import compress_df_feature

cm_features = compress_df_feature(features=features, dim=64, prefix='DL_', not_compress='ID')
cm_features.to_csv(f'features/{model_name}_compress_features.csv', header=True, index=False)
cm_features.to_csv('features/compress_features.csv', header=True, index=False)

# ### 迁移学习## 使用Zkey，提取基于迁移学习的模型特征。

#### 特征读取
from zkey_algo.custom.Manager import zkey_algo

zkey_algo('深度学习特征提取|Zkey迁移学习')

