"""
Dataset splitting for sol12: 3D deep learning + radiomics + clinical fusion.
从多中心 label 生成 split_info/label-RND-0.csv 与 DL train/val 列表文件。
"""

import os

import pandas as pd
from config import get_param  # unified config loader


def run_data_split():
    """Step0：生成数据划分。

    数据源为多中心 label（含 ID/label/group 列，group 通常为 train/val），
    统一映射为 train/test（与 config 的 subsets=[train, test] 对齐），
    产出：
      - split_info/label-RND-0.csv   （ID, label, group）
      - split_info/train-RND-0.txt   （train 样本，ID\\tlabel）
      - split_info/val-RND-0.txt     （test 样本，ID\\tlabel）
    """
    src = get_param('multi_center_label', 'E:/kunai/data/imaging/CT/label_multicenter.csv')
    if not os.path.exists(src):
        raise FileNotFoundError(f"多中心 label 不存在：{src}")

    data = pd.read_csv(src)
    if 'group' not in data.columns:
        raise ValueError(f"label 文件缺少 group 列：{src}")

    # 统一 group 命名：val -> test（多中心外部验证常用 val 表示外部/测试队列）
    data['group'] = data['group'].map(lambda g: 'test' if str(g).lower() == 'val' else g)

    # ID 统一为 .nii.gz 形式（3D 体数据）
    data['ID'] = data['ID'].map(
        lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)

    os.makedirs('split_info', exist_ok=True)
    data.to_csv('split_info/label-RND-0.csv', index=False)

    train = data[data['group'] == 'train'][['ID', 'label']]
    test = data[data['group'] != 'train'][['ID', 'label']]
    train.to_csv('split_info/train-RND-0.txt', sep='\t', index=False, header=False)
    test.to_csv('split_info/val-RND-0.txt', sep='\t', index=False, header=False)

    with open('split_info/labels.txt', 'w', encoding='utf-8') as f:
        f.write("\n".join(str(l) for l in sorted(data['label'].unique())) + "\n")

    print(f"[data] 划分完成：train={len(train)} test={len(test)}")
    print(f"[data] group 分布：{data['group'].value_counts().to_dict()}")


if __name__ == '__main__':
    run_data_split()
