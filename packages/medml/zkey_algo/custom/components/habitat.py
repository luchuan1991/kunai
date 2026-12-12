# -*- coding: utf-8 -*-
"""
habitat —— 栖息地 / 肿瘤内异质性（开源实现）。

合并自两条去 onekey 化产线：
  - habitat_feature_fusion / habitat_viz：多区域（栖息地）特征融合与可视化（solutions 版）。
  - cal_unsupervised_ITHscore：无监督肿瘤内异质性（ITH）香农熵评分（开源版）。
"""
import numpy as np
import pandas as pd


def habitat_feature_fusion(*frames, mode='fill', method='concat', **kwargs):
    """多生境区域特征融合，返回按 ID 合并后的 DataFrame。

    兼容两种调用方式：
      1. 新式：habitat_feature_fusion(df1, df2, ..., mode='fill')   # 位置参数展开
      2. 旧式：habitat_feature_fusion({'region': df, ...}, method='concat')

    mode 语义：fill/remap/concat 按 ID 横向合并并补 0；min/max/mean 同名特征
    （已带 _hN 后缀）合并等价处理。
    """
    if len(frames) == 1 and isinstance(frames[0], dict):
        frames = list(frames[0].values())
    if mode is None:
        mode = method

    frames = [pd.DataFrame(f) for f in frames if f is not None and len(f) > 0]
    if not frames:
        return pd.DataFrame()

    out = frames[0]
    for f in frames[1:]:
        out = pd.merge(out, f, on='ID', how='outer')

    num_cols = [c for c in out.columns if c != 'ID']
    if num_cols:
        out[num_cols] = out[num_cols].fillna(0)
    return out


def habitat_viz(path2npy, with_voxels=True, save_dir='img', **kwargs):
    """生境可视化：读取聚类标签图 .npy，统计各生境占比并保存示意图。

    path2npy：habitat_sep/clusters_<ID>.npy 路径。返回保存的图片路径；
    文件不存在时打印提示并返回 None。
    """
    import os

    if path2npy is None or not os.path.exists(path2npy):
        print(f'[habitat_viz] 未找到 {path2npy}，跳过可视化')
        return None

    import matplotlib
    matplotlib.use('Agg', force=True)
    import matplotlib.pyplot as plt

    arr = np.load(path2npy)
    labels = np.unique(arr)
    counts = {int(l): int((arr == l).sum()) for l in labels if l != 0}
    total = sum(counts.values()) or 1

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].pie(
        list(counts.values()),
        labels=[f'H{k}' for k in counts],
        autopct=lambda p: f'{p:.1f}%',
        startangle=90,
    )
    axes[0].set_title('Habitat proportion')

    mid = arr.shape[0] // 2
    axes[1].imshow(arr[mid], cmap='jet', interpolation='nearest')
    axes[1].set_title(f'Habitat map (axial slice {mid})')
    axes[1].axis('off')

    os.makedirs(save_dir, exist_ok=True)
    out = os.path.join(save_dir, 'habitat_viz.png')
    plt.savefig(out, bbox_inches='tight', dpi=150)
    plt.close(fig)
    print(f'[habitat_viz] 已保存 {out}（生境数={len(counts)}，总 ROI 体素={total}）')
    return out


def cal_unsupervised_ITHscore(arr, exclude_labels=(0,), normalize=True):
    """基于生境聚类结果的无监督肿瘤内异质性（ITH）评分。

    Parameters
    ----------
    arr : array_like
        3D 生境聚类结果（每个体素为一个簇标签），背景体素为 ``exclude_labels``。
    exclude_labels : 排除的背景标签（默认 0）。
    normalize : 是否将香农熵归一化到 [0, 1]（除以 log(簇数)）。

    Returns
    -------
    float：ITH 评分。簇分布越均匀（异质性越高）得分越接近 1。
    """
    arr = np.asarray(arr).ravel()
    arr = arr[np.isfinite(arr)]
    for lab in exclude_labels:
        arr = arr[arr != lab]
    if arr.size == 0:
        return 0.0
    vals, counts = np.unique(arr, return_counts=True)
    probs = counts / counts.sum()
    entropy = float(-np.sum(probs * np.log(probs + 1e-12)))
    if normalize and len(probs) > 1:
        entropy = entropy / float(np.log(len(probs)))
    return entropy
