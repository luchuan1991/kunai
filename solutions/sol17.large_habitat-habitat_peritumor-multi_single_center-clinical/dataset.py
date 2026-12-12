"""
dataset.py - sol17 数据准备：split 划分 + 瘤周 mask + 3 类生境 mask

供 main.py --mode data 调用：
    generate_label_split()      —— 生成 split_info/label-RND-0.csv（ID/group/label 三列，train/val/test）
    generate_peritumor_masks()  —— 从瘤内 mask 膨胀生成 masks_p1/p3/p5（瘤周环带 label=2）
    generate_habitat_clusters() —— 对瘤内体素 KMeans 聚 3 类，生成 habitat/cluster_3/{ID}.nii.gz
"""
import glob
import os

import numpy as np
import pandas as pd

from config import get_param


# --------------------------------------------------------------------------- #
# 工具：images 与 masks 配对
# --------------------------------------------------------------------------- #
def _get_pairs(radio_dir, mask_subdir='masks'):
    img_dir = os.path.join(radio_dir, 'images')
    mask_dir = os.path.join(radio_dir, mask_subdir)
    imgs = sorted(glob.glob(os.path.join(img_dir, '*.nii.gz')))
    msk_map = {}
    for m in sorted(glob.glob(os.path.join(mask_dir, '*.nii.gz'))):
        base = os.path.basename(m)
        for ext in ('.nii.gz', '.nii'):
            if base.endswith(ext):
                msk_map[base[:-len(ext)]] = m
                break
    pairs = []
    for i in imgs:
        key = os.path.basename(i)
        for ext in ('.nii.gz', '.nii'):
            if key.endswith(ext):
                key = key[:-len(ext)]
                break
        if key in msk_map:
            pairs.append((i, msk_map[key], key))
    return pairs


def _nii_stem(name):
    for ext in ('.nii.gz', '.nii'):
        if name.endswith(ext):
            return name[:-len(ext)]
    return name


# --------------------------------------------------------------------------- #
# 1. split 划分：train/val/test 三组
# --------------------------------------------------------------------------- #
def generate_label_split(label_file=None, save_dir='split_info', test_size=0.3,
                         val_ratio=0.2, random_state=0):
    """生成 split_info/label-RND-0.csv（ID/group/label，group∈{train,val,test}）。"""
    from sklearn.model_selection import train_test_split

    label_file = label_file or get_param('raw_label_file',
                                         'E:/kunai/data/imaging/CT/label.csv')
    os.makedirs(save_dir, exist_ok=True)
    data = pd.read_csv(label_file)
    id_col = 'ID' if 'ID' in data.columns else data.columns[0]
    if 'label' not in data.columns:
        raise ValueError(f"标签文件缺少 label 列: {label_file}")

    y = data['label'].astype(int)
    idx = np.arange(len(data))
    # 先分 test（30%）
    try:
        tr_idx, te_idx = train_test_split(idx, test_size=test_size,
                                          random_state=random_state, stratify=y)
    except Exception:
        tr_idx, te_idx = train_test_split(idx, test_size=test_size,
                                          random_state=random_state)
    # train 中再分 val（占 train 的 20%）
    y_tr = y.iloc[tr_idx].reset_index(drop=True)
    try:
        a_idx, b_idx = train_test_split(np.arange(len(tr_idx)), test_size=val_ratio,
                                        random_state=random_state, stratify=y_tr)
    except Exception:
        a_idx, b_idx = train_test_split(np.arange(len(tr_idx)), test_size=val_ratio,
                                        random_state=random_state)
    tr_final = tr_idx[a_idx]
    va_final = tr_idx[b_idx]

    out = data.copy()
    out['group'] = 'test'
    out.loc[list(tr_final), 'group'] = 'train'
    out.loc[list(va_final), 'group'] = 'val'

    out = out[[id_col, 'group', 'label']]
    out_path = os.path.join(save_dir, 'label-RND-0.csv')
    out.to_csv(out_path, index=False)
    n_tr = int((out['group'] == 'train').sum())
    n_va = int((out['group'] == 'val').sum())
    n_te = int((out['group'] == 'test').sum())
    print(f"[data] 生成 {out_path}：共 {len(out)} 样本（train={n_tr}, val={n_va}, test={n_te}）")
    return out_path


# --------------------------------------------------------------------------- #
# 2. 瘤周 mask：从瘤内 mask 膨胀生成环带（label=2）
# --------------------------------------------------------------------------- #
def generate_peritumor_masks(radio_dir=None, distances=None):
    """从 masks（瘤内 label=1）膨胀生成瘤周环带。

    distances: dict {子目录名: xy 平面膨胀体素数}。
    默认体素间距 1.5mm，故 1mm≈1 体素 / 3mm≈2 体素 / 5mm≈3 体素（z 方向 6.75mm 不膨胀）。
    """
    import nibabel as nib
    from scipy import ndimage

    radio_dir = radio_dir or get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    distances = distances or {'masks_p1': 1, 'masks_p3': 2, 'masks_p5': 3}

    pairs = _get_pairs(radio_dir, 'masks')
    print(f"[data] 共 {len(pairs)} 个样本，生成瘤周环带：{distances}")

    # 2D 十字结构元素（xy 平面膨胀，z 不膨胀）
    struct = ndimage.generate_binary_structure(2, 1)

    for sub, n_iter in distances.items():
        out_dir = os.path.join(radio_dir, sub)
        os.makedirs(out_dir, exist_ok=True)
        for img_path, msk_path, key in pairs:
            mask = np.asarray(nib.load(msk_path).get_fdata())
            intra = mask > 0
            dilated = intra.copy()
            for _ in range(n_iter):
                # 逐层（z）做 2D 膨胀，避免跨 z 层膨胀（6.75mm 间距过大）
                new = dilated.copy()
                for z in range(dilated.shape[2]):
                    new[:, :, z] = ndimage.binary_dilation(
                        dilated[:, :, z], structure=struct)
                dilated = new
            # 瘤周环带 = 膨胀 - 瘤内，label=2
            peri = (dilated & ~intra).astype(np.float64) * 2
            # 保留瘤内为 label=1，与 masks_multi 语义一致（多标签）
            out = np.where(intra, 1.0, peri)
            ref = nib.load(msk_path)
            nib.save(nib.Nifti1Image(out, ref.affine, ref.header),
                     os.path.join(out_dir, f'{key}.nii.gz'))
        print(f"[data] 完成瘤周 mask -> {out_dir}（{n_iter} 体素膨胀）")


# --------------------------------------------------------------------------- #
# 3. 生境 mask：瘤内体素 KMeans 聚 3 类 -> habitat/cluster_3/
# --------------------------------------------------------------------------- #
def generate_habitat_clusters(radio_dir=None, n_clusters=3):
    """对瘤内体素强度做 KMeans 聚 3 类，生成 habitat/cluster_3/{ID}.nii.gz。"""
    import nibabel as nib
    from sklearn.cluster import KMeans

    radio_dir = radio_dir or get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    n_clusters = n_clusters or len(get_param('habitats', [1, 2, 3]))

    out_dir = os.path.join(radio_dir, 'habitat', f'cluster_{n_clusters}')
    os.makedirs(out_dir, exist_ok=True)

    pairs = _get_pairs(radio_dir, 'masks')
    print(f"[data] 共 {len(pairs)} 个样本，生境聚类 K={n_clusters} -> {out_dir}")

    for img_path, msk_path, key in pairs:
        img = nib.load(img_path)
        data = np.asarray(img.get_fdata(), dtype=np.float32)
        mask = np.asarray(nib.load(msk_path).get_fdata())
        roi = mask > 0
        vals = np.nan_to_num(data[roi])
        habitat = np.zeros_like(mask, dtype=np.int16)
        n_vox = int(roi.sum())
        if n_vox == 0:
            print(f'[warn] {key}: mask 为空，跳过')
            continue
        n_clu = min(n_clusters, n_vox)
        if n_vox == 1:
            labels = np.array([1], dtype=np.int64)
        else:
            km = KMeans(n_clusters=n_clu, random_state=0, n_init=10)
            labels = km.fit_predict(vals.reshape(-1, 1)) + 1
        habitat[roi] = labels
        nib.save(nib.Nifti1Image(habitat, img.affine, img.header),
                 os.path.join(out_dir, f'{key}.nii.gz'))
    print(f"[data] 完成生境 mask -> {out_dir}")


if __name__ == '__main__':
    generate_label_split()
    generate_peritumor_masks()
    generate_habitat_clusters()
