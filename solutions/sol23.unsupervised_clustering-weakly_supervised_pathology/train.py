"""
Sol23 训练流程：无监督方案，无传统监督训练。
实际为：病理 patch 深度学习特征提取 + PCA 压缩 + KMeans 无监督聚类。
"""
import os

import pandas as pd
from config import get_param  # unified config loader
from utils.comp2 import extract, init_from_model, print_feature_hook, reg_hook_on_module


def _collect_samples():
    """遍历 data_root 收集 patch 图像路径。"""
    data_root = get_param('data_root', None)
    img_exts = tuple(get_param('img_exts', ['.jpg', '.png']))
    samples = []
    for r, _ds, fs in os.walk(data_root):
        for f in fs:
            if f.lower().endswith(img_exts):
                samples.append(os.path.join(r, f))
    return sorted(samples)


def run_feature_extraction():
    """Step1：resnet50 avgpool 提取深度特征 + PCA 压缩到 dim 维。"""
    from functools import partial

    os.makedirs('features', exist_ok=True)
    model_name = get_param('model_name', 'resnet50')
    feature_layer = get_param('feature_layer', 'avgpool')
    dim = get_param('dim', 32)

    samples = _collect_samples()
    print(f"[sol23] 待提取 patch 数：{len(samples)}")
    if not samples:
        raise FileNotFoundError(f"data_root 下无图像（{get_param('data_root')}）")

    model, transformer, device = init_from_model(model_name=model_name)
    print(f"[sol23] 模型 {model_name}，特征层 {feature_layer}，device={device}")

    feat_file = 'features/feature.csv'
    if os.path.exists(feat_file):
        features = pd.read_csv(feat_file, header=None)
    else:
        with open(feat_file, 'w') as outfile:
            hook = partial(print_feature_hook, fp=outfile)
            reg_hook_on_module(feature_layer, model, hook)
            extract(samples, model, transformer, device, fp=outfile)
        features = pd.read_csv(feat_file, header=None)

    # 第一列 ID，其余为特征
    features.columns = ['ID'] + [f'f{i}' for i in range(1, features.shape[1])]
    print(f"[sol23] 原始特征 shape={features.shape}")

    from utils.comp1 import compress_df_feature
    cm = compress_df_feature(features=features, dim=dim, prefix='DL_', not_compress='ID')
    cm.to_csv('features/compress_features.csv', index=False)
    print(f"[sol23] 压缩特征 shape={cm.shape} -> features/compress_features.csv")
    return cm


def run_clustering():
    """Step：KMeans 无监督聚类，输出 cluster 标签 CSV。"""
    from sklearn.cluster import KMeans

    n_clusters = int(get_param('n_clusters', 8))
    cm = pd.read_csv('features/compress_features.csv')
    feat_cols = [c for c in cm.columns if c != 'ID']
    km = KMeans(n_clusters=n_clusters, random_state=0, n_init=10)
    labels = km.fit_predict(cm[feat_cols].values)
    out = pd.DataFrame({'ID': cm['ID'], 'ClusterID': labels})
    out_dir = f'features/cluster/cluster_{n_clusters}'
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'clusters_compress_features.csv')
    out.to_csv(out_path, index=False)
    print(f"[sol23] KMeans 聚类 {n_clusters} 类完成 -> {out_path}")
    print(out['ClusterID'].value_counts().sort_index())
    return out


def run(config_path='config.yaml'):
    """合并执行：特征提取 + 压缩 + 聚类。"""
    run_feature_extraction()
    run_clustering()


if __name__ == '__main__':
    run()
