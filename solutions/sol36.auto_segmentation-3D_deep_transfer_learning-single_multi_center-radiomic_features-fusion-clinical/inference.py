"""
Inference pipeline for sol12: 3D Grad-CAM visualization and 3D feature extraction.
调用开源模块 zkey_algo.classification3d（无加密依赖）。
"""

import glob
import os

import numpy as np
import pandas as pd
from config import get_param  # unified config loader
from sklearn.decomposition import PCA

# ===== Step 2: 3D model Grad-CAM visualization =====

def run_3d_gradcam():
    from zkey_algo.classification3d.eval_classification3d import init_from_zkey3d, gradcam3d

    model_name = get_param('sel_dl_model_name', 'DenseNet121')
    model_root = get_param('model_root', 'dl_models')
    data_pattern = get_param('data_pattern')
    viz_dir = os.path.join(model_root, model_name, 'viz')
    save_dir = os.path.join(model_root, model_name, 'gradcam')
    os.makedirs(save_dir, exist_ok=True)

    model, class_names, device = init_from_zkey3d(viz_dir)
    test_samples = [os.path.join(data_pattern, f) for f in os.listdir(data_pattern)
                    if f.endswith('.nii.gz') or f.endswith('.nii')]
    test_samples.sort()

    # 3D Grad-CAM 目标层：DenseNet 用 features.denseblock4，ResNet 用 layer4
    target_layer = 'features.denseblock4' if model_name.lower().startswith('densenet') else 'layer4'
    gradcam3d(model, test_samples, device, target_layer=target_layer,
              save_dir=save_dir, roi_size=get_param('roi_size', [64, 64, 48]))


# ===== Step 2 (alt): 3D feature extraction =====

def run_3d_feature_extraction():
    from zkey_algo.classification3d.eval_classification3d import init_from_zkey3d, extract_features

    model_name = get_param('sel_dl_model_name', 'DenseNet121')
    model_root = get_param('model_root', 'dl_models')
    data_pattern = get_param('data_pattern')
    viz_dir = os.path.join(model_root, model_name, 'viz')

    model, class_names, device = init_from_zkey3d(viz_dir)

    label_data = pd.read_csv(get_param('label_file', 'split_info/label-RND-0.csv'))
    label_data['ID'] = label_data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
    ids = label_data['ID'].tolist()
    sample_paths = [os.path.join(data_pattern, i) for i in ids]

    n_comp = int(get_param('pca_components', 64))
    _, features = extract_features(model, sample_paths, device, pca_components=None)
    if features.size == 0:
        raise RuntimeError("[infer] 3D 特征提取为空")

    if features.shape[1] > n_comp:
        X = features.astype(np.float64)
        Xc = X - X.mean(axis=0)
        _, _, Vt = np.linalg.svd(Xc, full_matrices=False)
        features = (Xc @ Vt[:n_comp].T).astype(np.float32)

    columns = ['ID'] + [f'dl3d_feat_{i}' for i in range(features.shape[1])]
    df = pd.DataFrame(np.concatenate([np.array(ids).reshape(-1, 1), features.astype(str)], axis=1),
                      columns=columns)
    os.makedirs('features', exist_ok=True)
    df.to_csv('features/dl3d_features.csv', index=False)
    print(f"[infer] 3D 深度特征已保存 features/dl3d_features.csv {df.shape}")
    return df

if __name__ == '__main__':
    run_3d_gradcam()
    run_3d_feature_extraction()
