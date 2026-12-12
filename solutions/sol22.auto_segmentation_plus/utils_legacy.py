# Auto-merged from Step files

# ============================================================
# Step0.1 2D自动勾画-COCO(labelme标注).py
# ============================================================

from config import get_param  # unified config loader
from zkey_algo.segmentation.run_segmentation import main as seg_main


# 设置参数
class params:
    dataset = r'xxx_coco_fmt'
    data_path = get_param('data_root', None)
    model = get_param('model_name', 'fcn_resnet50')
    lr = 0.001
    workers = 4
    batch_size = 4
    val_batch_size = 1
    print_freq = 1
    epochs = get_param('epochs', None)
    optimizer = 'sgd'
    momentum = 0.9
    weight_decay = 1e-4
    downsample_ratio = 1
    save_dir = get_param('save_dir', '.')
    resume = r''
    dist_url = 'en/mnt/data/'
    world_size = 1
    pretrained = True
    aux_loss = False
    test_only = False
    save_per_epoch = False
    base_size = 480
    crop_size = 480
    attr = {}

    def __setattr__(self, key, value):
        self.attr[key] = value

# 训练模型
seg_main(params)

import glob
import os

from zkey_algo.segmentation.eval_segmentation import inference, init

model_root = os.path.join(get_param('save_dir', '.'), get_param('model_name', None), 'viz')
test_samples = glob.glob(os.path.join(get_param('data_root', None), '*', 'JPEGImages', r'*[jpg|png|bmp]'))
save_dir = os.path.join(os.path.join(get_param('save_dir', '.'), get_param('model_name', None), 'test_results'))

model, class_names, device = init(model_root)
results = inference(test_samples, model, device=device, class_names=class_names, save_dir=save_dir)

test_samples

# ============================================================
# Step0.2 2D自动勾画-ImageMask模式.py
# ============================================================

from config import get_param  # unified config loader
from zkey_algo.segmentation.run_segmentation import main as seg_main


# 设置参数
class params:
    dataset = r'xxx_general_image_mask'
    data_path = get_param('data_root', None)
    model = get_param('model_name', 'fcn_resnet50')
    lr = 0.001
    workers = 4
    batch_size = 4
    val_batch_size = 1
    print_freq = 1
    epochs = 1
    optimizer = 'sgd'
    momentum = 0.9
    weight_decay = 1e-4
    downsample_ratio = 1
    save_dir = get_param('save_dir', '.')
    resume = r''
    dist_url = 'en/mnt/data/'
    world_size = 1
    pretrained = True
    aux_loss = False
    test_only = False
    save_per_epoch = False
    base_size = 480
    crop_size = 480
    attr = {}

    def __setattr__(self, key, value):
        self.attr[key] = value

# 训练模型
seg_main(params)

import glob
import os

from zkey_algo.segmentation.eval_segmentation import inference, init

model_root = os.path.join(get_param('save_dir', '.'), get_param('model_name', None), 'viz')
test_samples = glob.glob(os.path.join(get_param('data_root', None), '*', 'images', r'*[jpg|png|bmp]'))
save_dir = os.path.join(os.path.join(get_param('save_dir', '.'), get_param('model_name', None), 'test_results'))

model, class_names, device = init(model_root)
results = inference(test_samples, model, device=device, class_names=class_names, save_dir=save_dir)

# ============================================================
# Step0.3 3D自动勾画.py
# ============================================================

import os

from config import get_param  # unified config loader
from zkey_algo.segmentation3D.modelzoo.run_3dsegmentation import main as seg_main

# 如果自己有coco格式的数据，可以直接使用自己的目录。
my_dir = get_param('data_root', None)
roi_size = [48, 48, 16]
num_classes = get_param('num_classes', 2)
# 设置参数
class params:
    train = my_dir                                # 训练数据的目录
    valid = None                                  # 测试数据的目录，如果为None，则使用val_size自动划分，否则val_size参数不生效。
    val_size = 0.1                                # 训练集划分出来作为测试集的比例。
    roi_size = roi_size                           # ROI的预估大小。
    num_classes = num_classes                     # 识别的ROI的类别数。
    j = 0                                         # 并行载入数据的并发量，默认0，如果CPU足够强劲可以选择 > 1.
    model_name = get_param('model_name', None)   # 模型名称，目前支持Unet、Segres、Unetr
    init_lr = 0.001                               # 初始化的learning rate。
    batch_size = 4                                # 每次训练的batch_size大小
    iters_verbose = 10                            # 打印log的频率
    epochs = get_param('epochs', None)           # 训练的总次数。
    optimizer = 'Adamax'                          # 优化器的选择。SGD、Adam、Adamax
    val_interval = 4                              # 多少次训练进行一次evaluate
    cached_ratio=0                                # 缓存数据的比例
    gpu = '0'                                     # 如果有GPU，确定使用的GPU ID，一般大家填0
    save_dir = get_param('save_dir', None)       # 模型保存的位置。
    attr = {}

    def __setattr__(self, key, value):
        self.attr[key] = value

# 训练模型
seg_main(params)

import glob
import os

from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import inference as inference3d
from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import init as init3d

data = glob.glob(os.path.join(get_param('data_root', None), 'images', '*.nii.gz'))
model_name = get_param('model_name', None)
m, t, d = init3d(model_name, model_path=os.path.join(get_param('save_dir', None), model_name, f"{model_name}.pth"),
                 num_classes=get_param('num_classes', 2))
inference3d(data, m, t, d, roi_size=roi_size, save_dir=os.path.join(get_param('save_dir', None), model_name, 'infer'))

# ============================================================
# Step0.4 2D指标评估.py
# ============================================================
import os
from glob import glob

import numpy as np
import pandas as pd
from config import get_param  # unified config loader
from PIL import Image
from utils.metrics import calc_dice, calc_iou

details = []
os.makedirs('data', exist_ok=True)
os.makedirs('results', exist_ok=True)
for model_name in os.listdir(get_param('save_dir', None)):
    samples = glob(os.path.join(get_param('data_root', None), '*', 'masks', r'*[jpg|png|bmp]'))
    print(f"一共获取到{len(samples)}")
    for sample in samples:
        cohort = os.path.basename(os.path.dirname(os.path.dirname(sample)))
        simg = Image.open(sample)
        infer = os.path.join(os.path.join(get_param('save_dir', '.'), get_param('model_name', None), 'test_results', 'masks'),
                             os.path.basename(sample))
        iimg = Image.open(infer)
        dice = calc_dice(np.array(iimg), np.array(simg))
        iou = calc_iou(np.array(iimg), np.array(simg))
        details.append([os.path.basename(sample), dice, iou, model_name, cohort])
details = pd.DataFrame(details, columns=['sample', 'Dice', 'mIoU', 'Model', 'Cohort'])
details.to_csv('results/metrics_details.csv', index=False)
details

metrics = details.groupby(['Model', 'Cohort']).aggregate('mean').reset_index()
metrics.to_csv('results/metrics.csv', index=False)
metrics

# ============================================================
# Step0.5 3D自动分割模型评估.py
# ============================================================
import numpy as np
from utils.metrics import calc_dice, calc_iou


def seg_eval(pred, label, clss=[0, 1]):
    """
    calculate the dice between prediction and ground truth
    input:
        pred: predicted mask
        label: groud truth
        clss: eg. [0, 1] for binary class
    """
    Ncls = len(clss)
    eval_matric = [None] * Ncls
    [depth, height, width] = pred.shape
    for idx, cls in enumerate(clss):
        # binary map
        pred_cls = np.zeros([depth, height, width], dtype=np.uint8)
        pred_cls[np.where(pred == cls)] = 1
        label_cls = np.zeros([depth, height, width], dtype=np.uint8)
        label_cls[np.where(label == cls)] = 1

        metric = [calc_dice(pred_cls, label_cls), calc_iou(pred_cls, label_cls)]
        eval_matric[idx] = metric

    return eval_matric

import os
from glob import glob

import numpy as np
import pandas as pd
import SimpleITK as sitk
from config import get_param  # unified config loader

models = os.listdir(get_param('save_dir', None))
cohort_metric = []
metric_spec = []
tn = None
for model in models:
    root = os.path.join(get_param('save_dir', None), model, 'infer')
    metric_names = ['Dice', 'mIOU']
    all_metrics = []
    samples = []
    for fs in glob(os.path.join(get_param('data_root', None), 'masks', '*.nii.gz')):
        gt_mask = fs
        pred_mask = os.path.join(root, os.path.basename(gt_mask))
        if not os.path.exists(pred_mask):
#             print(f'{pred_mask}不存在！')
            continue
        samples.append(os.path.basename(gt_mask))
        all_metrics.append(seg_eval(sitk.GetArrayFromImage(sitk.ReadImage(pred_mask)),
                                    sitk.GetArrayFromImage(sitk.ReadImage(gt_mask)), clss=[0, 1]))
    metric = pd.DataFrame(np.mean(np.array(all_metrics), axis=1), columns=metric_names)
    cohort_metric.append(pd.DataFrame(metric.mean(axis=0)).T)
    metric['model'] = model
    info = pd.concat([pd.DataFrame(samples, columns=['ID']), metric], axis=1)
    metric_spec.append(info)
info = pd.concat(metric_spec, axis=0)
os.makedirs('results', exist_ok=True)
info.to_csv('results/metrics_details.csv', index=False)
info

metrics = info.groupby(['model']).agg('mean').reset_index()
metrics.to_csv('results/metrics.csv', index=False)
metrics

