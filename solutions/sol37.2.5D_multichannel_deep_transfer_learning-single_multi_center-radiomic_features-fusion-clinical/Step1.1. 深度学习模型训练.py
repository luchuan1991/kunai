# # What# 分类任务，支持两种模式# 1. Folder模式，需要输入`train`, `valid`两个测试集对应的目录。`labels.txt`，需要训练的label，里面每个类别一行。# 2. List模式，需要输入`train`, `valid`两个测试集对应的训练文件，每行一个样本。`labels.txt`是可选参数，里面每个类别一行。`data_pattern`一个通用的目录，与train、val中的第一列进行拼接。

# ### 支持的模型名称## 模型名称替换代码中的 `model_name`变量的值。## | **模型系列** | **模型名称**                                                 |# | ------------ | ------------------------------------------------------------ |# | AlexNet      | alexnet                                                      |# | VGG          | vgg11, vgg11_bn, vgg13, vgg13_bn, vgg16, vgg16_bn, vgg19_bn, vgg19 |# | ResNet       | resnet18, resnet34, resnet50, resnet101, resnet152, resnext50_32x4d, resnext101_32x8d, wide_resnet50_2, wide_resnet101_2 |# | DenseNet     | densenet121, densenet169, densenet201, densenet161           |# | Inception    | googlenet, inception_v3                                      |# | SqueezeNet   | squeezenet1_0, squeezenet1_1                                 |# | ShuffleNetV2 | shufflenet_v2_x2_0, shufflenet_v2_x0_5, shufflenet_v2_x1_0, shufflenet_v2_x1_5 |# | MobileNet    | mobilenet_v2, mobilenet_v3_large, mobilenet_v3_small         |# | MNASNet      | mnasnet0_5, mnasnet0_75, mnasnet1_0, mnasnet1_3              |# | ViT       | ViT, SimpleViT, Crossformer, TwinsSVT|## 

# ### List模式## 在Zkey中List模式一般是采用labelme标注出来的结果，如果要使用自己的数据应用List模式，需要根据自己的实际情况对数据进行处理。## * `train.txt`，训练数据列表，中间用\t（Tab水平制表符）进行分割。# * `val.txt`，验证数据列表，中间用\t（Tab水平制表符）进行分割。# * `labels.txt`，label的集合，表明训练数据多少标签。# * `data_pattern`参数，所有数据存在的目录的公共前缀，如果`train.txt`,`val.txt`文件里面存放的是绝对路径，`data_pattern`设置为None即可。

import os
from collections import namedtuple

from zkey_algo import get_param_in_cwd
from zkey_algo.classification.run_classification import main as clf_main

# 设置参数
compare_settings = get_param_in_cwd('compare_settings')
rand_idx = get_param_in_cwd('rand_index', None)
if rand_idx is None:
    train_f = get_param_in_cwd('train_file') or 'split_info/train-RND-0.txt'
    val_f = get_param_in_cwd('val_file') or 'split_info/val-RND-0.txt'
else:
    train_f = f'split_info/train-RND-{rand_idx}.txt'
    val_f = f'split_info/val-RND-{rand_idx}.txt'
labels_f = 'split_info/labels.txt'
data_pattern =  get_param_in_cwd('data_pattern')
in_channels = get_param_in_cwd('in_channels')

for model_name in get_param_in_cwd('model_names', ['resnet50']):
    params = dict(train=train_f,
                  valid=val_f,
                  labels_file=labels_f,
                  data_pattern=data_pattern,
                  j=0,
                  max2use=None,
                  val_max2use=None,
                  batch_balance=False,
                  normalize_method='imagenet',
                  model_name=model_name,
                  vit_settings = {'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 768},
                  gpus=[0],
                  batch_size=get_param_in_cwd('batch_size', 32),
                  epochs=get_param_in_cwd('epoch', 50),
                  init_lr=get_param_in_cwd('init_lr', 0.01),
                  optimizer=get_param_in_cwd('optimizer', 'sgd'),
                  retrain=None,
                  model_root=os.path.join(get_param_in_cwd('model_root', 'dl_models')),
                  add_date=False,
                  iters_start=0,
                  iters_verbose=1,
                  save_per_epoch=False,
                  in_channels=in_channels,
                  pretrained=False)
    # 训练模型
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

import os

import pandas as pd
from zkey_algo import get_param_in_cwd

os.makedirs('img', exist_ok=True)
os.makedirs('results', exist_ok=True)
subsets = get_param_in_cwd('subsets')
label_file = get_param_in_cwd('label_file')
model_root = get_param_in_cwd('model_root')
sel_models = [get_param_in_cwd('sel_model_name') or get_param_in_cwd('model_names')[0]]
group_info = pd.read_csv(label_file)
group_info


import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from zkey_algo.custom.components import metrics
from zkey_algo.custom.components.comp1 import draw_roc

pd.set_option('display.max_rows', None)
def get_log(log_path, map2gz:bool = True):
    log_ = pd.read_csv(log_path, names=['fname', 'pred_score', 'pred_label', 'gt'], sep='\t')
    if map2gz:
        log_['ID'] = log_['fname'].map(lambda x: os.path.splitext(os.path.basename(x))[0] + '.nii.gz')
    else:
        log_['ID'] = log_['fname'].map(lambda x: os.path.basename(x))
    return log_

def map_mn(x):
    return x.replace('densen', 'DenseN').replace('resnet', 'ResNet').replace('vgg', 'VGG').replace('inception_v3', 'InceptionV3')

all_log_ = []
metrics_dfs = []
for data_pattern in [get_param_in_cwd('data_pattern')]:
    for epoch_ in range(0, get_param_in_cwd('epoch')):
        metric_results = []
        all_preds = []
        all_gts = []
        all_model_names = []
        for model in sel_models:
            all_pred = []
            all_gt = []
            all_groups = []
            # 评估的事viz的最佳非训练集表现的模型
    #         val_log = pd.concat([get_log(os.path.join(model_root, model, f"viz/BST_TRAIN_RESULTS.txt")),
    #                             get_log(os.path.join(model_root, model, f"viz/BST_VAL_RESULTS.txt"))], axis=0)
            # 指定epoch评估的模型
            val_log = pd.concat([get_log(os.path.join(model_root, model, f"train/Epoch-{epoch_}.txt")),
                                 get_log(os.path.join(model_root, model, f"valid/Epoch-{epoch_}.txt"))], axis=0)
            val_log = pd.merge(val_log.drop_duplicates('ID'), group_info, on='ID', how='inner')
            val_log['gt'] = val_log['label']
            val_log['model'] = f"{model}"
            ug_groups = subsets
            ul_labels = np.unique(val_log['pred_label'])
            for g in ug_groups:
                sub_group = val_log[val_log['group'] == g]
                sub_group['label-1'] = list(map(lambda x: x[0] if x[1] == 1 else 1-x[0],
                                                np.array(sub_group[['pred_score', 'pred_label']])))
                sub_group['label-0'] = 1 - sub_group['label-1']
#                 sub_group[['ID', 'label-0', 'label-1']].to_csv(os.path.join('results', f'DL_{model}_{g}_{epoch_}.csv'), index=False)
                all_groups.append(g)
                all_log_.append(sub_group)
                for ul in [1]:
                    pred_score = np.array(sub_group['label-1'])
                    gt = [1 if gt_ == ul else 0 for gt_ in np.array(sub_group['gt'])]
                    acc, auc, ci, tpr, tnr, ppv, npv, p, r, f1, thres = metrics.analysis_pred_binary(gt, pred_score, use_youden=True)
                    ci = f"{ci[0]:.4f}-{ci[1]:.4f}"
                    metric_results.append([model, acc, auc, ci, tpr, tnr, ppv, npv, p, r, f1, thres, g])
                    all_pred.append(pred_score)
                    all_gt.append(gt)
            # 绘制每个模型的ROC
            draw_roc(all_gt, all_pred, labels=all_groups, title=f"Model: {map_mn(model)}, Epoch: {epoch_}, Data: {os.path.basename(data_pattern)}")
            plt.savefig(f'img/DL_{model}_{epoch_}roc.svg', bbox_inches='tight')
            plt.show()
            # 整合到所有模型汇总。
            all_preds.extend(all_pred)
            all_gts.extend(all_gt)
            all_model_names.append(model)
        # for gi, g in enumerate(all_groups):
        #     draw_roc(all_gts[gi::len(all_groups)], all_preds[gi::len(all_groups)],
        #              labels=[map_mn(m) for m in all_model_names],
        #              title=f"Cohort {g}")
        #     plt.savefig(f'img/DL_{g}_{epoch_}roc.svg', bbox_inches='tight')
        #     plt.show()
        metrics_df = pd.DataFrame(metric_results,
                                  columns=['ModelName', 'Acc', 'AUC', '95% CI', 'Sensitivity', 'Specificity', 'PPV', 'NPV',
                                           'Precision', 'Recall', 'F1',
                                           'Youden', 'Cohort'])
        metrics_df['Epoch'] = epoch_
        display(metrics_df)
        metrics_dfs.append(metrics_df)
pd.concat(metrics_dfs, axis=0)


