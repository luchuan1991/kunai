import numpy as np
from zkey_algo.custom.components.metrics import calc_dice, calc_iou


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

import pandas as pd
import SimpleITK as sitk
from zkey_algo import get_param_in_cwd

models = os.listdir(get_param_in_cwd('seg_model_root'))
cohort_metric = []
metric_spec = []
tn = None
for model in models:
    root = os.path.join(get_param_in_cwd('seg_model_root'), model, 'infer')
    metric_names = ['Dice', 'mIOU']
    all_metrics = []
    samples = []
    for fs in glob(os.path.join(get_param_in_cwd('radio_dir'), 'masks', '*.nii.gz')):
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

metrics = info.merge(pd.read_csv(get_param_in_cwd('label_file')), on='ID', how='inner').groupby(['model', 'group']).agg('mean').reset_index()
metrics = metrics[['model', 'Dice', 'mIOU', 'group']]
metrics.to_csv('results/seg_metrics.csv', index=False)
metrics


