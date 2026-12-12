"""
dataset.py — sol33 data 模式：数据准备与划分。

从原始单中心 label（raw_label_file，ID + label 两列）做分层 train/val/test 划分，
生成 split_info/label-RND-0.csv（ID/group/label 三列，group∈{train,val,test}），
即 sol33 的【伪】多中心数据，供 train/eval 模式消费。
"""
import os

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from config import get_param


def generate_label_split(test_size=0.3, val_ratio=0.25, random_state=0):
    """生成 split_info/label-RND-0.csv（train/val/test 三组，分层）。"""
    label_file = get_param('raw_label_file', 'E:/kunai/data/clinical/label.csv')
    save_dir = 'split_info'
    os.makedirs(save_dir, exist_ok=True)

    if not os.path.exists(label_file):
        raise FileNotFoundError(f"未找到原始 label 文件: {label_file}")
    data = pd.read_csv(label_file, dtype={'ID': str})

    id_col = 'ID' if 'ID' in data.columns else data.columns[0]
    if 'label' not in data.columns:
        raise ValueError(f"标签文件缺少 label 列: {label_file}")

    y = data['label'].astype(int)
    idx = np.arange(len(data))
    # 先分 test（30%，分层）
    try:
        tr_idx, te_idx = train_test_split(idx, test_size=test_size,
                                          random_state=random_state, stratify=y)
    except Exception:
        tr_idx, te_idx = train_test_split(idx, test_size=test_size,
                                          random_state=random_state)
    # train 中再分 val（占 train 的 val_ratio，分层）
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
    print(out['group'].value_counts().to_dict())
    return out_path


def run(config_path="config.yaml"):
    generate_label_split()


if __name__ == '__main__':
    generate_label_split()
