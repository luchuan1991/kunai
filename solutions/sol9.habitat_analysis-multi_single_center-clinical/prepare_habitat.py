"""
prepare_habitat.py — 为 sol9 生境分析生成 habitat masks（数据准备）。

背景：
    sol9 的 train.py Step2 期望 data/imaging/CT/habitat/ 目录下已有每个样本的
    多标签生境 mask（标签 1..K），inference.py 期望 habitat_sep/clusters_*.npy
    用于可视化。这些是生境分析的标准前置产物，data 文件夹中未提供。

实现：
    从 data/imaging/CT/images + data/imaging/CT/masks（瘤内 mask）出发，
    对每个样本肿瘤区域（mask>0）的体素强度做 KMeans 聚类（K=5，与 config.yaml
    的 habitats: [1,2,3,4,5] 一致），生成多标签生境 mask：
        - data/imaging/CT/habitat/{ID}.nii.gz        （供 train.py 提取生境特征）
        - data/imaging/CT/habitat_sep/clusters_{ID}.npy（供 inference.py 可视化）

用法：
    python prepare_habitat.py
"""

def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value
import glob
import os

import nibabel as nib
import numpy as np
from sklearn.cluster import KMeans

RADIO_DIR = _KP('E:/kunai/data/imaging/CT')
N_CLUSTERS = 5  # 与 config.yaml 的 habitats 数量一致


def get_pairs(radio_dir):
    img_dir = os.path.join(radio_dir, 'images')
    mask_dir = os.path.join(radio_dir, 'masks')
    exts = ('*.nii.gz', '*.nii')
    imgs = []
    for e in exts:
        imgs.extend(glob.glob(os.path.join(img_dir, e)))
    msks = []
    for e in exts:
        msks.extend(glob.glob(os.path.join(mask_dir, e)))
    msk_map = {}
    for m in sorted(set(msks)):
        base = os.path.basename(m)
        for ext in ('.nii.gz', '.nii'):
            if base.endswith(ext):
                msk_map[base[:-len(ext)]] = m
                break
    pairs = []
    for i in sorted(set(imgs)):
        base = os.path.basename(i)
        key = base
        for ext in ('.nii.gz', '.nii'):
            if key.endswith(ext):
                key = key[:-len(ext)]
                break
        if key in msk_map:
            pairs.append((i, msk_map[key], key))
    return pairs


def main():
    out_dir = os.path.join(RADIO_DIR, 'habitat')
    sep_dir = os.path.join(RADIO_DIR, 'habitat_sep')
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(sep_dir, exist_ok=True)

    pairs = get_pairs(RADIO_DIR)
    print(f'共 {len(pairs)} 个样本，聚类数 K={N_CLUSTERS}')

    for img_path, msk_path, key in pairs:
        img = nib.load(img_path)
        data = np.asarray(img.get_fdata(), dtype=np.float32)
        mask = np.asarray(nib.load(msk_path).get_fdata())
        roi = mask > 0
        vals = data[roi]
        vals = np.nan_to_num(vals)  # 处理可能的 NaN

        habitat = np.zeros_like(mask, dtype=np.int16)
        n_vox = int(roi.sum())
        if n_vox == 0:
            print(f'[warn] {key}: mask 为空，跳过')
            continue

        n_clu = min(N_CLUSTERS, n_vox)
        if n_vox == 1:
            labels = np.array([1], dtype=np.int64)
        else:
            km = KMeans(n_clusters=n_clu, random_state=0, n_init=10)
            labels = km.fit_predict(vals.reshape(-1, 1)) + 1  # 标签 1..K
        habitat[roi] = labels

        # 生境 mask（供 train.py 提取特征）
        out_img = nib.Nifti1Image(habitat, img.affine, img.header)
        nib.save(out_img, os.path.join(out_dir, f'{key}.nii.gz'))
        # 聚类标签图（供 inference.py 可视化，命名匹配 clusters_<ID>.npy）
        np.save(os.path.join(sep_dir, f'clusters_{os.path.basename(img_path)}.npy'), habitat)

    print(f'完成：habitat masks -> {out_dir}')
    print(f'完成：cluster npy   -> {sep_dir}')


if __name__ == '__main__':
    main()
