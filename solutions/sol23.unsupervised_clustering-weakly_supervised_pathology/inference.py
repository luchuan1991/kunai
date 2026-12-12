"""
Sol23 推理/可视化：对压缩特征做 t-SNE 降维，按聚类着色可视化。
"""
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from config import get_param  # unified config loader


def run_tsne_viz():
    from sklearn.manifold import TSNE

    n_clusters = int(get_param('n_clusters', 8))
    os.makedirs('img', exist_ok=True)

    feat = pd.read_csv('features/compress_features.csv')
    label_path = f'features/cluster/cluster_{n_clusters}/clusters_compress_features.csv'
    labels = pd.read_csv(label_path)
    if 'label' not in labels.columns:
        labels['label'] = labels['ClusterID']

    data = pd.merge(feat, labels, on='ID', how='inner')
    feat_cols = [c for c in data.columns if c not in ['ID', 'ClusterID', 'label']]
    X = data[feat_cols].values
    y = data['label'].values

    unique_label = sorted(set(y))
    perp = min(30, max(2, X.shape[0] - 1))
    emb = TSNE(n_components=2, random_state=0, perplexity=perp).fit_transform(X)

    plt.figure(figsize=(10, 8))
    for c in unique_label:
        mask = y == c
        plt.scatter(emb[mask, 0], emb[mask, 1], label=f'Cluster-{c}', s=24, alpha=0.8)
    plt.legend()
    plt.title(f't-SNE ({n_clusters} clusters, n={len(data)})')
    plt.xlabel('t-SNE-1')
    plt.ylabel('t-SNE-2')
    plt.tight_layout()
    plt.savefig('img/tsne.svg', bbox_inches='tight')
    plt.close()
    print(f"[sol23] t-SNE 可视化完成 -> img/tsne.svg（{n_clusters} 类，{len(data)} 样本）")
    return emb


def run(config_path='config.yaml'):
    run_tsne_viz()


if __name__ == '__main__':
    run()
