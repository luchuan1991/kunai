"""
dataset.py - Data split generation for sol7: 传统组学-多中心-多模态-模态对比-临床

Step0: 生成数据划分 (Generate Data Splits)
  从原始 label.csv（ID, label）划分 train/test，写入带 group 列的
  split_info/label-RND-0.csv，供 train.py / eval.py 读取。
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
import os
import pandas as pd
from sklearn.model_selection import train_test_split

from config import get_param  # unified config loader

# 原始 label 文件（无 group 列，ID 形如 "0.nii.gz"）
LABEL_PATH = _KP('E:/kunai/data/imaging/multi_modal_omics/label.csv')
TEST_SIZE = 0.3
RANDOM_STATE = 0


def run(config_path="config.yaml"):
    data = pd.read_csv(LABEL_PATH)
    print(f"[dataset] 读取 {LABEL_PATH}，共 {len(data)} 个样本，列={list(data.columns)}")

    # 划分 train/test（分层抽样，保证类别均衡）
    train, test = train_test_split(
        data, test_size=TEST_SIZE, stratify=data['label'], random_state=RANDOM_STATE
    )
    train = train.copy()
    test = test.copy()
    train['group'] = 'train'
    test['group'] = 'test'
    rnd = pd.concat([train, test], axis=0).reset_index(drop=True)

    # 统一列顺序为 ID, label, group
    rnd = rnd[['ID', 'label', 'group']]

    os.makedirs('split_info', exist_ok=True)
    out = 'split_info/label-RND-0.csv'
    rnd.to_csv(out, index=False)
    print(f"[dataset] 划分完成 -> {out}")
    print(rnd['group'].value_counts().to_string())


if __name__ == '__main__':
    run()
