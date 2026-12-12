"""
dataset.py - Data generation for sol9: 生境分析-(多)单中心-临床
Section:
  Step0: 生成伪数据 (Generate Pseudo Data)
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

# ===== Step0: 生成伪数据 (Generate Pseudo Data) =====
import pandas as pd
from utils.comp2 import split_dataset4sol

# model_root，模型存放位置
label_path = _KP('E:/kunai/data/imaging/CT/label_multicenter.csv')

# label_path指定你单中心的label文件路径
data = pd.read_csv(label_path)
rt = split_dataset4sol(data, data['label'], cv=False, save_dir='.',  n_trails=10, test_size=0.3)
x1, x2 = rt[0]

x1

x2

