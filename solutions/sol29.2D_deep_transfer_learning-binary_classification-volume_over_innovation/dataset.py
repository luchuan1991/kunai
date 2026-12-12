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

# Auto-merged from Step files

# ============================================================
# Step0. 生成数据划分.py
# ============================================================
import pandas as pd
from config import get_param  # unified config loader
from utils.comp2 import split_dataset4sol

label_file = _KP('E:/kunai/data/structured/label.csv')

# label_path指定你单中心的label文件路径
data = pd.read_csv(label_file)
rt = split_dataset4sol(data, data['label'], cv=False, save_dir='.',  n_trails=5, test_size=0.3)
x1, x2 = rt[0]

import pandas as pd
from utils.comp2 import split_dataset4sol

label_file = r'split_info/label-RND-0.csv'
data = pd.read_csv(label_file)
train_data = data[data['group'] == 'train']
test_data = data[data['group'] != 'train']

rt = split_dataset4sol(train_data, train_data['label'], cv=False, n_trails=10, test_size=0.3, save_dir='.', shuffle=True)
for idx, (train, val) in enumerate(rt):
    val['group'] = 'val'
    rnd = pd.concat([train, val, test_data], axis=0)
    display(rnd['group'].value_counts())
    rnd.to_csv(f'split_info/label-RND-{idx}.csv', index=False)
    rnd['ID'] = rnd['ID'].map(lambda x: x.replace('.gz', '.png'))
    tr = rnd[rnd['group'] == 'train']
    ts = rnd[rnd['group'] != 'train']
    tr[['ID', get_param('event_col', None), get_param('duration_col', None)]].to_csv('split_info/train-RND-0.txt', sep='\t',
                                                                                       index=False, header=False)
    ts[['ID', get_param('event_col', None), get_param('duration_col', None)]].to_csv('split_info/val-RND-0.txt', sep='\t',
                                                                                       index=False, header=False)

rnd

