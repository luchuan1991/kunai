"""
Dataset splitting for sol19: Multi-omics DL (pathology, multi-class) + multi-sequence radiomics.

提供两类划分：
1. generate_radiomics_splits()  —— 影像组学多序列（CT/DWI）的 train/val 划分 + 带 group 的 label
2. generate_patch_splits()      —— 病理 DL（2D 图像，多分类）的 train.txt/val.txt/labels.txt
"""
import os

import pandas as pd
from config import get_param
from utils.comp2 import split_dataset4sol


def generate_radiomics_splits(test_size=0.3, save_dir='split_info'):
    """基于顶层 label 生成影像组学的 train/val 划分，并产出带 group 列的 label 文件。

    产物：
        split_info/train-RND-0.txt / val-RND-0.txt / labels.txt   （split_dataset4sol 输出）
        split_info/label_with_group.csv                           （ID,label,group）
    """
    label_path = get_param('label_file', 'E:/kunai/data/imaging/multi_modal_omics/label.csv')
    data = pd.read_csv(label_path)
    # 统一 ID（去扩展名），split_dataset4sol 内部会按 map_ext 写文件
    data['ID'] = data['ID'].map(lambda x: str(x).split('.')[0])
    rt = split_dataset4sol(data, data['label'], cv=False, save_dir='.',
                           test_size=test_size, n_trails=1)
    train_df, val_df = rt[0]

    train_df = train_df.copy()
    train_df['group'] = 'train'
    val_df = val_df.copy()
    val_df['group'] = 'val'
    combined = pd.concat([train_df, val_df], axis=0).reset_index(drop=True)
    # 恢复 .nii.gz 扩展名，匹配影像组学特征表里的 ID
    combined['ID'] = combined['ID'].map(lambda x: f"{x}.nii.gz")
    os.makedirs(save_dir, exist_ok=True)
    combined.to_csv(os.path.join(save_dir, 'label_with_group.csv'), index=False)
    print(f"Radiomics splits generated: train={len(train_df)} val={len(val_df)}")
    return combined


def generate_patch_splits(patch_dir=None, label_file=None, save_dir='split_info',
                          test_size=0.3):
    """生成病理 DL 的 train.txt / val.txt / labels.txt（相对文件名 \\t label）。

    patch_dir 缺省取 config 的 data_pattern（2D 图像目录，替代病理 patch）。
    label_file 缺省取 config 的 patch_label_file（多分类 label）。
    """
    import numpy as np
    from sklearn.model_selection import train_test_split

    patch_dir = patch_dir or get_param('data_pattern', '')
    label_file = label_file or get_param('patch_label_file', '')

    label_data = pd.read_csv(label_file)
    label_data['stem'] = label_data['ID'].map(lambda x: str(x).split('.')[0])

    if not os.path.isdir(patch_dir):
        raise FileNotFoundError(f"patch_dir 不存在：{patch_dir}")

    patches = [f for f in os.listdir(patch_dir)
               if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
    if not patches:
        raise RuntimeError(f"patch_dir 下无图像文件：{patch_dir}")

    df = pd.DataFrame(patches, columns=['fname'])
    df['stem'] = df['fname'].map(lambda x: os.path.basename(x).split('.')[0])
    df = pd.merge(df, label_data[['stem', 'label']], on='stem', how='inner')
    if df.empty:
        raise RuntimeError("patch 文件名与 label 的 ID 无法匹配，请检查 data_pattern/patch_label_file")

    stratify = None
    try:
        stratify = df['label'].astype(int).values
    except Exception:
        stratify = None
    tr, va = train_test_split(df, test_size=test_size, stratify=stratify, random_state=0)

    os.makedirs(save_dir, exist_ok=True)
    for tag, sub in [('train', tr), ('val', va)]:
        sub[['fname', 'label']].to_csv(os.path.join(save_dir, f'{tag}.txt'),
                                       index=False, header=False, sep='\t')
    labels = sorted(df['label'].unique())
    with open(os.path.join(save_dir, 'labels.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(str(l) for l in labels))

    print(f"DL patch splits generated: train={len(tr)} val={len(va)} classes={labels}")
    return tr, va


if __name__ == '__main__':
    generate_radiomics_splits()
    generate_patch_splits()
