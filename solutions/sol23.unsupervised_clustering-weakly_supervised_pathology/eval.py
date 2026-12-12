"""
Sol23 聚类质量评估：Silhouette Score 与 Davies-Bouldin Index。
"""
import os

import pandas as pd
from config import get_param  # unified config loader


def run(config_path='config.yaml'):
    from sklearn.metrics import davies_bouldin_score, silhouette_score

    n_clusters = int(get_param('n_clusters', 8))
    os.makedirs('results', exist_ok=True)

    feat = pd.read_csv('features/compress_features.csv')
    label_path = f'features/cluster/cluster_{n_clusters}/clusters_compress_features.csv'
    labels = pd.read_csv(label_path)

    data = pd.merge(feat, labels, on='ID', how='inner')
    feat_cols = [c for c in data.columns if c not in ['ID', 'ClusterID', 'label']]
    X = data[feat_cols].values
    y = data['ClusterID'].values

    sil = silhouette_score(X, y) if len(set(y)) > 1 else float('nan')
    db = davies_bouldin_score(X, y) if len(set(y)) > 1 else float('nan')

    metrics = pd.DataFrame([{'n_clusters': n_clusters,
                             'Silhouette': round(sil, 4),
                             'Davies-Bouldin': round(db, 4),
                             'n_samples': len(data)}])
    metrics.to_csv('results/metrics.csv', index=False)
    print(f"[sol23] Silhouette={sil:.4f}, Davies-Bouldin={db:.4f} "
          f"(n_clusters={n_clusters}, n={len(data)})")
    return metrics


if __name__ == '__main__':
    run()
