"""
sol35 data 模式：生成多分类（4 类）数据划分。

步骤：
1) 从原始多分类 label（radio_dir/label_multiclass.csv，ID/label 两列）做分层 train/test 划分，
   生成 split_info/label-RND-0.csv（ID/group/label，group ∈ {train, test}）；
2) 在 train 内部再分层拆出 val，生成 split_info/label-RND-0..N-1.csv（group ∈ {train,val,test}）；
3) 生成 DL 用的 TSV：train-RND-0.txt（train 组，.png 文件名）与 val-RND-0.txt（非 train 组，.png 文件名）；
4) 生成 split_info/labels.txt（类别列表，供 DL 推断 num_classes）。

train/eval 实际只消费 label-RND-0.csv（group 区分 train/val/test）。
"""
import os

import pandas as pd
from sklearn.model_selection import train_test_split

from config import get_param  # unified config loader


def _load_raw_label():
    radio_dir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
    raw = os.path.join(radio_dir, 'label_multiclass.csv')
    if not os.path.exists(raw):
        raise FileNotFoundError(f"未找到原始多分类 label 文件: {raw}")
    return pd.read_csv(raw)


def _to_png(s):
    s = str(s)
    return s.replace('.nii.gz', '.png').replace('.nii', '.png')


def generate_val_splits(test_size=0.3, n_trails=10, random_state=0):
    os.makedirs('split_info', exist_ok=True)

    # 1) base train/test 划分
    data = _load_raw_label().copy()
    data['ID'] = data['ID'].astype(str)
    y = data['label'].astype(int)
    tr_idx, te_idx = train_test_split(
        data.index, test_size=test_size, random_state=random_state, stratify=y)
    data['group'] = 'train'
    data.loc[te_idx, 'group'] = 'test'
    data.to_csv('split_info/label-RND-0.csv', index=False)

    # 2) train 内部再拆 val，生成多 trail
    train_data = data[data['group'] == 'train'].reset_index(drop=True)
    test_data = data[data['group'] != 'train'].reset_index(drop=True)
    for idx in range(n_trails):
        ytr = train_data['label'].astype(int)
        tr_idx2, va_idx = train_test_split(
            train_data.index, test_size=test_size,
            random_state=random_state + idx, stratify=ytr)
        rnd = train_data.copy()
        rnd['group'] = 'train'
        rnd.loc[va_idx, 'group'] = 'val'
        rnd = pd.concat([rnd, test_data], axis=0).reset_index(drop=True)
        rnd.to_csv(f'split_info/label-RND-{idx}.csv', index=False)

    # 3) DL 用 TSV（.png 文件名 + label）
    base = pd.read_csv('split_info/label-RND-0.csv')
    base['ID'] = base['ID'].astype(str)
    dl = base.copy()
    dl['ID'] = dl['ID'].map(_to_png)
    dl[dl['group'] == 'train'][['ID', 'label']].to_csv(
        'split_info/train-RND-0.txt', sep='\t', index=False, header=False)
    dl[dl['group'] != 'train'][['ID', 'label']].to_csv(
        'split_info/val-RND-0.txt', sep='\t', index=False, header=False)

    # 4) labels.txt
    labels = sorted(pd.unique(base['label'].astype(int)))
    with open('split_info/labels.txt', 'w', encoding='utf-8') as f:
        f.write('\n'.join(str(l) for l in labels) + '\n')

    print('[data] split_info 生成完成，group 分布：')
    print(base['group'].value_counts().to_dict())
    print(f'labels = {labels}')


def run(config='config.yaml'):
    generate_val_splits()


if __name__ == '__main__':
    run()
