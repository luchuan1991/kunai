"""
Dataset splitting for sol10: Multi-modal traditional radiomics with clinical (modal comparison).

从原始 label 文件（ID,label）生成 split_info/label-RND-0.csv（含 ID/label/group 三列，
group ∈ {train, val, test}），并输出 DL list 文件（train-RND-*.txt / val-RND-*.txt）。

下游 train.py / eval.py 均依赖 label-RND-0.csv 的 group 列来划分 train / val / test。
"""
import os

import pandas as pd
from sklearn.model_selection import train_test_split

from config import get_param

# 原始 label 文件（无 group 列），独立于 config 的 label_file（后者指向生成的 split 文件）
RAW_LABEL = get_param('raw_label_file', 'E:/kunai/data/imaging/multi_modal_omics/label.csv')

# 比例：test 30%，剩余 70% 中 val 占 10%/70% -> 最终 train 60% / val 10% / test 30%
TEST_SIZE = 0.3
VAL_SIZE = 0.1 / (1.0 - TEST_SIZE)
RANDOM_STATE = 0


def _to_png_id(x):
    """把影像 ID 的扩展名替换为 .png（供 DL list 文件使用）。"""
    s = str(x)
    for ext in ('.nii.gz', '.nii'):
        if s.endswith(ext):
            return s[: -len(ext)] + '.png'
    return s


def main():
    data = pd.read_csv(RAW_LABEL)
    assert {'ID', 'label'} <= set(data.columns), f'label 文件缺少 ID/label 列: {list(data.columns)}'

    # 1) 分层分出 test（外部验证集）
    train_val, test = train_test_split(
        data, test_size=TEST_SIZE, random_state=RANDOM_STATE, stratify=data['label'])
    # 2) 从 train_val 分层分出 val
    train, val = train_test_split(
        train_val, test_size=VAL_SIZE, random_state=RANDOM_STATE, stratify=train_val['label'])

    train = train.copy()
    val = val.copy()
    test = test.copy()
    train['group'] = 'train'
    val['group'] = 'val'
    test['group'] = 'test'

    rnd0 = pd.concat([train, val, test], axis=0).reset_index(drop=True)
    rnd0 = rnd0[['ID', 'label', 'group']]

    os.makedirs('split_info', exist_ok=True)
    rnd0.to_csv('split_info/label-RND-0.csv', index=False)
    print('[dataset] split_info/label-RND-0.csv 已生成，group 分布：')
    print(rnd0['group'].value_counts().to_string())

    # 3) DL list 文件（ID -> .png）
    dl = rnd0.copy()
    dl['ID'] = dl['ID'].map(_to_png_id)
    dl[dl['group'] == 'train'][['ID', 'label']].to_csv(
        'split_info/train-RND-0.txt', sep='\t', index=False, header=False)
    dl[dl['group'] != 'train'][['ID', 'label']].to_csv(
        'split_info/val-RND-0.txt', sep='\t', index=False, header=False)
    print('[dataset] DL list 文件已生成：train-RND-0.txt / val-RND-0.txt')


if __name__ == '__main__':
    main()
