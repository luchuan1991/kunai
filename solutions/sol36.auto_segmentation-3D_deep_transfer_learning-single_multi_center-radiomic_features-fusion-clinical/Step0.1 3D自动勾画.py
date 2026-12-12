# ## Which3D## ROI区域自动分割，参数与comp1是类似的，数据的一般形式为：## * images文件夹，存放研究对象所有的CT、MRI等数据。# * masks文件夹, 存放手工（Manuelly）勾画的ROI区域。与images文件夹的文件意义对应。## **注意**：`my_dir`下必须是包括images和masks文件夹。

## 获得视频教程
from zkey_algo.custom.Manager import zkey_algo

zkey_algo('Which3D概览')

# ### 支持的模型名称## 模型名称替换代码中的 `model_name`变量的值。## | **模型系列** | **模型名称**                                                 |# | ------------ | ------------------------------------------------------------ |# | Transformer      | UNETR                                                   |# | Unet系列     | VNet, UNet           |# | 其他 | SegResNet |

import os

from zkey_algo import get_param_in_cwd
from zkey_algo.segmentation3D.modelzoo.run_3dsegmentation import main as seg_main

# 如果自己有coco格式的数据，可以直接使用自己的目录。
my_dir = get_param_in_cwd('radio_dir')
roi_size = [48, 48, 16]
num_classes = get_param_in_cwd('num_classes', 2)
# 设置参数
class params:
    train = my_dir                                # 训练数据的目录
    valid = get_param_in_cwd('label_file')                                  # 测试数据的目录，如果为None，则使用val_size自动划分，否则val_size参数不生效。
    val_size = 0.1                                # 训练集划分出来作为测试集的比例。
    roi_size = roi_size                           # ROI的预估大小。
    num_classes = num_classes                     # 识别的ROI的类别数。
    j = 0                                         # 并行载入数据的并发量，默认0，如果CPU足够强劲可以选择 > 1.
    model_name = get_param_in_cwd('seg_model_name')   # 模型名称，目前支持Unet、Segres、Unetr
    init_lr = 0.001                               # 初始化的learning rate。
    batch_size = 4                                # 每次训练的batch_size大小
    iters_verbose = 10                            # 打印log的频率
    epochs = get_param_in_cwd('seg_epochs')           # 训练的总次数。
    optimizer = 'Adamax'                          # 优化器的选择。SGD、Adam、Adamax
    val_interval = 4                              # 多少次训练进行一次evaluate
    cached_ratio=0                                # 缓存数据的比例
    gpu = '0'                                     # 如果有GPU，确定使用的GPU ID，一般大家填0
    save_dir = get_param_in_cwd('seg_model_root')       # 模型保存的位置。
    attr = {}

    def __setattr__(self, key, value):
        self.attr[key] = value


# 训练模型
seg_main(params)

# ### 预测模型## 需要确定自己的预测数据，修改my_test_dir参数。

import glob

from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import inference as inference3d
from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import init as init3d

data = glob.glob(os.path.join(get_param_in_cwd('radio_dir'), 'images', '*.nii.gz'))
model_name = get_param_in_cwd('seg_model_name')
m, t, d = init3d(model_name, model_path=os.path.join(get_param_in_cwd('sel_model_root'), model_name, f"{model_name}.pth"),
                 num_classes=get_param_in_cwd('num_classes', 2))
inference3d(data, m, t, d, roi_size=roi_size, save_dir=os.path.join(get_param_in_cwd('sel_model_root'), model_name, 'infer'))


