"""
dataset.py - Data split generation for sol5: 深度（迁移）学习-单（多）中心
Section:
  Step0: 生成CV数据-List模式 (Generate CV Data - List Mode)
"""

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

# ===== Step0: 生成CV数据-List模式 (Generate CV Data - List Mode) =====
import os

import pandas as pd
from utils.comp2 import split_dataset4sol

# label_path 指向 crop 预处理产出的 label（ID 为 {id}.png）
label_path = _KP('E:/kunai/data/imaging/CT/crop2d_label.csv')
if not os.path.exists(label_path):
    label_path = _KP('E:/kunai/data/imaging/CT/label.csv')

data = pd.read_csv(label_path)
print(f"[dataset] label 文件: {label_path}，样本数 {len(data)}，"
      f"分布 {data['label'].value_counts().to_dict()}")

rt = split_dataset4sol(data, data['label'], cv=False, save_dir='.',
                       test_size=0.2, n_trails=1, map_ext='.png')
x1, x2 = rt[0]
print(f"[dataset] 划分完成：train={len(x1)} val={len(x2)}")
print("[dataset] 产出 split_info/train-RND-0.txt, val-RND-0.txt, labels.txt")
