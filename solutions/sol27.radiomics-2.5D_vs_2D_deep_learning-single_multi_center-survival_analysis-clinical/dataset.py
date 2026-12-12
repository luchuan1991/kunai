"""
Sol27 data 模式：生成生存分析的数据划分（2D + 2.5D）。

读 survival.csv（ID, event, duration, group）：
1. 把 group 的 val 统一为 test（对齐 config 的 subsets: [train, test]）；
2. 写 split_info/label-RND-0.csv（ID 统一为 .nii.gz，供 eval 使用）；
3. 把 train 集按 event 分层拆成 train/val，输出 DL 用的 3 列 TSV
   （fname\\tevent\\tduration），2D 映射为 crop2d 的 .png，2.5D 映射为
   crop25d 的 .npy（并过滤掉缺失 .npy 的样本）。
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


def _to_npy(s):
    s = str(s)
    return s.replace('.nii.gz', '.npy').replace('.nii', '.npy')


def run():
    survival_file = get_param('survival_file', 'E:/kunai/data/imaging/CT/survival.csv')
    event_col = get_param('event_col', 'event')
    duration_col = get_param('duration_col', 'duration')
    npy_dir = get_param('data25d_pattern', None)

    data = pd.read_csv(survival_file, dtype={'ID': str})
    data['group'] = data['group'].replace('val', 'test')
    data['ID'] = data['ID'].map(_to_nii)

    os.makedirs('split_info', exist_ok=True)
    data.to_csv('split_info/label-RND-0.csv', index=False)

    # train 内部再拆 train/val（分层，供 DL 选最优 epoch）
    train = data[data['group'] == 'train']
    test = data[data['group'] != 'train']
    tr, va = train_test_split(
        train, test_size=0.3, random_state=0,
        stratify=train[event_col].astype(int))

    def _write_tsv(df, tag, idmap):
        out = df.copy()
        out['ID'] = out['ID'].map(idmap)
        out[['ID', event_col, duration_col]].to_csv(
            f'split_info/{tag}-RND-0.txt', sep='\t', index=False, header=False)
        return out

    # 2D：全部样本（crop2d 完整）
    for df, tag in [(tr, 'train'), (va, 'val'), (test, 'test')]:
        _write_tsv(df, tag, _to_png)

    # 2.5D：仅保留实际存在且可读取的 .npy 样本（crop25d 缺 38 个 test 样本，且 165.npy 损坏）
    import numpy as np

    def _valid_npy(fn):
        p = os.path.join(npy_dir, fn) if npy_dir else fn
        if not os.path.exists(p):
            return False
        try:
            a = np.load(p, allow_pickle=True)
            return a.ndim == 3 and a.shape[-1] >= 2
        except Exception:
            return False

    for df, tag in [(tr, 'train'), (va, 'val'), (test, 'test')]:
        out = df.copy()
        out['ID'] = out['ID'].map(_to_npy)          # .nii.gz -> .npy
        out = out[out['ID'].map(_valid_npy)]        # 过滤缺失/损坏
        out[['ID', event_col, duration_col]].to_csv(
            f'split_info/{tag}25d-RND-0.txt', sep='\t', index=False, header=False)
        print(f'[2.5D] {tag} 实际可用样本：{len(out)}/{len(df)}')

    print('split_info/label-RND-0.csv 生成完成，group 分布：')
    print(data['group'].value_counts().to_dict())
    print(f'DL(2D) 划分：train={len(tr)} val={len(va)} test={len(test)}')
    print(f'DL(2.5D) test 可用样本：{len(out)}')


if __name__ == '__main__':
    run()
