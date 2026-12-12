"""
Sol26 data 模式：生成生存分析的数据划分。

读 survival.csv（ID, event, duration, group）：
1. 把 group 的 val 统一为 test（对齐 config 的 subsets: [train, test]）；
2. 写 split_info/label-RND-0.csv（ID 统一为 .nii.gz，供 eval 使用）；
3. 把 train 集按 event 分层拆成 train/val，输出 DL 用的 3 列 TSV
   （fname\\tevent\\tduration，fname 映射为 crop2d 的 .png）。
"""
import os

import pandas as pd
from sklearn.model_selection import train_test_split

from config import get_param


def _to_nii(s):
    s = str(s)
    return s if s.endswith(('.nii.gz', '.nii')) else f"{s}.nii.gz"


def _to_png(s):
    s = str(s)
    return s.replace('.nii.gz', '.png').replace('.nii', '.png')


def run():
    survival_file = get_param('survival_file', 'E:/kunai/data/imaging/CT/survival.csv')
    event_col = get_param('event_col', 'event')
    duration_col = get_param('duration_col', 'duration')

    data = pd.read_csv(survival_file, dtype={'ID': str})
    data['group'] = data['group'].replace('val', 'test')
    data['ID'] = data['ID'].map(_to_nii)

    os.makedirs('split_info', exist_ok=True)
    data.to_csv('split_info/label-RND-0.csv', index=False)

    # DL 用的 3 列 TSV（.png 文件名）
    dl = data.copy()
    dl['ID'] = dl['ID'].map(_to_png)
    train = dl[dl['group'] == 'train']
    test = dl[dl['group'] != 'train']

    # train 内部再拆 train/val（分层，供 DL 选最优 epoch）
    tr, va = train_test_split(
        train, test_size=0.3, random_state=0,
        stratify=train[event_col].astype(int))

    for df, tag in [(tr, 'train'), (va, 'val'), (test, 'test')]:
        df[['ID', event_col, duration_col]].to_csv(
            f'split_info/{tag}-RND-0.txt', sep='\t', index=False, header=False)

    print('split_info/label-RND-0.csv 生成完成，group 分布：')
    print(data['group'].value_counts().to_dict())
    print(f'DL 划分：train={len(tr)} val={len(va)} test={len(test)}')


if __name__ == '__main__':
    run()
