"""
Dataset splitting for sol20: Traditional radiomics — multi-class — multi-modal — split binary comparison.

data 模式：
    1) 从原始多分类 label（radio_dir/label_multiclass.csv，含 ID/label 两列）做分层 train/test 划分，
       生成 split_info/label-RND-0.csv（ID/group/label 三列，group ∈ {train,test}）；
    2) 在 train 内部再分层划分出 val，生成 split_info/label-RND-0..N-1.csv
       （group ∈ {train,val,test}），供多 trail 交叉验证参考。

train/eval 模式实际只消费 label-RND-0.csv（group 区分 train/val/test）。
"""

import os

import pandas as pd
from sklearn.model_selection import train_test_split

from config import get_param  # unified config loader


def _load_raw_label():
    """读取原始多分类 label 文件（ID + label 两列，无 group）。"""
    radio_dir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    raw = os.path.join(radio_dir, 'label_multiclass.csv')
    if not os.path.exists(raw):
        raise FileNotFoundError(f"未找到原始多分类 label 文件: {raw}")
    return pd.read_csv(raw)


def make_base_split(test_size=0.3, random_state=0):
    """生成 split_info/label-RND-0.csv（分层 train/test + group 列）。"""
    data = _load_raw_label()
    data = data.copy()
    if 'group' not in data.columns:
        y = data['label'].astype(int)
        tr_idx, te_idx = train_test_split(
            data.index, test_size=test_size, random_state=random_state, stratify=y)
        data['group'] = 'train'
        data.loc[te_idx, 'group'] = 'test'
    os.makedirs('split_info', exist_ok=True)
    data.to_csv('split_info/label-RND-0.csv', index=False)
    print("[data] base split -> split_info/label-RND-0.csv")
    print(data['group'].value_counts())
    return data


def generate_val_splits(n_trails=10, test_size=0.3):
    """在 train 内部再划分 val，生成 label-RND-0..N-1.csv（train/val/test）。"""
    if not os.path.exists('split_info/label-RND-0.csv'):
        make_base_split()

    data = pd.read_csv('split_info/label-RND-0.csv')
    train_data = data[data['group'] == 'train'].reset_index(drop=True)
    test_data = data[data['group'] != 'train'].reset_index(drop=True)

    for idx in range(n_trails):
        y = train_data['label'].astype(int)
        tr_idx, va_idx = train_test_split(
            train_data.index, test_size=test_size, random_state=idx, stratify=y)
        rnd = train_data.copy()
        rnd['group'] = 'train'
        rnd.loc[va_idx, 'group'] = 'val'
        rnd = pd.concat([rnd, test_data], axis=0).reset_index(drop=True)
        rnd.to_csv(f'split_info/label-RND-{idx}.csv', index=False)

    print(f"[data] Generated {n_trails} val splits in split_info/")
    print(pd.read_csv('split_info/label-RND-0.csv')['group'].value_counts())


if __name__ == '__main__':
    generate_val_splits()
