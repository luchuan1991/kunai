"""
Dataset splitting for sol13: Delta radiomics (Pre/Post/Delta) with clinical.

从 CT/label.csv（ID,label）生成分层 train/val/test 三折划分，
写入 split_info/label-RND-0.csv（ID,label,group），供 train/eval 使用。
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
import re

import pandas as pd
from sklearn.model_selection import train_test_split


def _numeric_key(s):
    """按 ID 的数字前缀排序（如 '0.nii.gz' -> 0，'10.nii.gz' -> 10）。"""
    m = re.match(r"(\d+)", str(s).split(".")[0])
    return int(m.group(1)) if m else 0


def run():
    src = _KP("E:/kunai/data/imaging/CT/label.csv")  # ID, label（237 例单时相 CT）
    data = pd.read_csv(src)

    # 分层 70% train / 30% (val+test)，再从 30% 里 50/50 分 val/test
    train, rest = train_test_split(
        data, test_size=0.3, stratify=data["label"], random_state=0)
    val, test = train_test_split(
        rest, test_size=0.5, stratify=rest["label"], random_state=0)

    train = train.copy()
    val = val.copy()
    test = test.copy()
    train["group"] = "train"
    val["group"] = "val"
    test["group"] = "test"

    out = pd.concat([train, val, test], axis=0)
    out["_key"] = out["ID"].map(_numeric_key)
    out = out.sort_values("_key").drop(columns="_key")
    out = out[["ID", "label", "group"]].reset_index(drop=True)

    os.makedirs("split_info", exist_ok=True)
    out.to_csv("split_info/label-RND-0.csv", index=False)
    print("[dataset] 生成 split_info/label-RND-0.csv，样本数：")
    print(out["group"].value_counts().to_string())


if __name__ == "__main__":
    run()
