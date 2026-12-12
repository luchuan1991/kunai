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

# ===== Step0: 生成数据划分（多中心） =====
#
# 说明：
#   label_multicenter.csv 原始只有 train / val 两组（train=188, val=49）。
#   为保证与 config.yaml 的 subsets=[train, val, test] 对齐，这里：
#     - 将原始 'train' 组按 7:3 分层拆分为 train / val；
#     - 将原始 'val' 组（外部中心）重命名为 'test'；
#   最终生成 train / val / test 三组，写入 split_info/label-RND-<idx>.csv。

import os

import pandas as pd
from sklearn.model_selection import train_test_split

label_path = _KP('E:/kunai/data/imaging/CT/label_multicenter.csv')
data = pd.read_csv(label_path)

train_data = data[data['group'] == 'train']
test_data = data[data['group'] != 'train'].copy()
test_data['group'] = 'test'  # 外部验证中心 → test

os.makedirs('split_info', exist_ok=True)

n_trails = 10
for idx in range(n_trails):
    train, val = train_test_split(
        train_data, test_size=0.3,
        stratify=train_data['label'],
        random_state=idx, shuffle=True,
    )
    train = train.copy()
    val = val.copy()
    val['group'] = 'val'

    rnd = pd.concat([train, val, test_data], axis=0)
    rnd.to_csv(f'split_info/label-RND-{idx}.csv', index=False)

    # 2.5D 数据（ID 转 png）
    rnd2 = rnd.copy()
    rnd2['ID'] = rnd2['ID'].map(lambda x: x.replace('.gz', '.png'))
    rnd2[rnd2['group'] == 'train'][['ID', 'label']].to_csv(
        f'split_info/train-RND-{idx}.txt', sep='\t', index=False, header=False)
    rnd2[rnd2['group'] != 'train'][['ID', 'label']].to_csv(
        f'split_info/val-RND-{idx}.txt', sep='\t', index=False, header=False)

print('数据划分完成：', {k: int(v) for k, v in rnd['group'].value_counts().items()})
