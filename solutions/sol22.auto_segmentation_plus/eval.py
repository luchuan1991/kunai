"""
Evaluation pipeline for sol22: Automatic segmentation — Dice/mIoU for 2D and 3D models.
"""

import os
from glob import glob

import numpy as np
import pandas as pd
from config import get_param  # unified config loader
from utils.metrics import calc_dice, calc_iou

# ===== Step 0.4: 2D segmentation evaluation =====

def run_2d_eval():
    """
    Evaluate 2D segmentation results by computing Dice and mIoU against ground-truth masks.
    Reads masks from {data_root}/*/masks/ and predictions from {save_dir}/{model_name}/test_results/masks/.
    Saves results/metrics_details.csv and results/metrics.csv.
    """
    from PIL import Image

    os.makedirs('data', exist_ok=True)
    os.makedirs('results', exist_ok=True)

    save_dir = get_param('save_dir', '.')
    data_root = get_param('data_root', None)

    details = []
    for model_name in os.listdir(save_dir):
        samples = glob(os.path.join(data_root, '*', 'masks', '*'))
        samples = [s for s in samples if s.lower().endswith(('.jpg', '.png', '.bmp'))]
        print(f"Model {model_name}: {len(samples)} samples")
        for sample in samples:
            cohort = os.path.basename(os.path.dirname(os.path.dirname(sample)))
            simg = Image.open(sample)
            infer_path = os.path.join(save_dir, model_name, 'test_results', 'masks',
                                      os.path.basename(sample))
            if not os.path.exists(infer_path):
                continue
            iimg = Image.open(infer_path)
            dice = calc_dice(np.array(iimg), np.array(simg))
            iou = calc_iou(np.array(iimg), np.array(simg))
            details.append([os.path.basename(sample), dice, iou, model_name, cohort])

    details_df = pd.DataFrame(details, columns=['sample', 'Dice', 'mIoU', 'Model', 'Cohort'])
    details_df.to_csv('results/metrics_details.csv', index=False)

    metrics = details_df.groupby(['Model', 'Cohort']).aggregate('mean').reset_index()
    metrics.to_csv('results/metrics.csv', index=False)
    print("2D segmentation evaluation complete.")
    return metrics


# ===== Step 0.5: 3D segmentation evaluation =====

def seg_eval_3d(pred, label, clss=None):
    """
    Compute per-class Dice and mIoU between 3D prediction and ground-truth label arrays.
    pred, label: 3D numpy arrays.
    clss: list of class indices (default [0, 1]).
    Returns list of [Dice, mIoU] per class.
    """
    if clss is None:
        clss = [0, 1]
    depth, height, width = pred.shape
    eval_metric = []
    for cls in clss:
        pred_cls = np.zeros([depth, height, width], dtype=np.uint8)
        pred_cls[pred == cls] = 1
        label_cls = np.zeros([depth, height, width], dtype=np.uint8)
        label_cls[label == cls] = 1
        eval_metric.append([calc_dice(pred_cls, label_cls), calc_iou(pred_cls, label_cls)])
    return eval_metric


def run_3d_eval():
    """
    Evaluate 3D segmentation results using SimpleITK, computing Dice and mIoU per model.
    Reads GT masks from {data_root}/masks/*.nii.gz and predictions from {save_dir}/{model}/infer/.
    Saves results/metrics_details.csv and results/metrics.csv.
    """
    import nibabel as nib

    os.makedirs('results', exist_ok=True)

    save_dir = get_param('save_dir', '.')
    data_root = get_param('data_root', None)

    models = os.listdir(save_dir)
    metric_names = ['Dice', 'mIOU']
    cohort_metric = []
    metric_spec = []

    for model in models:
        root = os.path.join(save_dir, model, 'infer')
        all_metrics = []
        samples = []
        for gt_path in glob(os.path.join(data_root, 'masks', '*.nii.gz')):
            pred_path = os.path.join(root, os.path.basename(gt_path))
            if not os.path.exists(pred_path):
                continue
            samples.append(os.path.basename(gt_path))
            pred_arr = nib.load(pred_path).get_fdata()
            gt_arr = nib.load(gt_path).get_fdata()
            all_metrics.append(seg_eval_3d(pred_arr, gt_arr, clss=[0, 1]))

        if not all_metrics:
            continue
        metric = pd.DataFrame(np.mean(np.array(all_metrics), axis=1), columns=metric_names)
        cohort_metric.append(pd.DataFrame(metric.mean(axis=0)).T)
        metric['model'] = model
        info = pd.concat([pd.DataFrame(samples, columns=['ID']), metric], axis=1)
        metric_spec.append(info)

    if metric_spec:
        info = pd.concat(metric_spec, axis=0)
        info.to_csv('results/metrics_details.csv', index=False)
        metrics = info.groupby(['model'])[['Dice', 'mIOU']].mean().reset_index()
        metrics.to_csv('results/metrics.csv', index=False)
        print("3D segmentation evaluation complete.")
        return metrics
    else:
        print("No predictions found for evaluation.")
        return None


if __name__ == '__main__':
    run_2d_eval()
    run_3d_eval()
