"""
dataset.py —— sol8 数据划分 (Step0)。

生成 split_info/ 目录：
  - label-RND-{i}.csv   完整样本表，含 ID(.nii.gz)、label、group ∈ {train, val, test}
  - train-RND-{i}.txt   训练样本（ID 映射为 .npy 两通道文件）
  - val-RND-{i}.txt     验证+测试样本（ID 映射为 .npy）
  - labels.txt          类别标签

用法：python main.py --mode data
"""

# -*- coding: utf-8 -*-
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

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

LABEL_PATH = _KP("E:/kunai/data/imaging/CT/label.csv")
N_TRAILS = 10
TEST_SIZE = 0.3   # 先划出 30% 作为独立测试集
VAL_SIZE = 0.3    # 训练集内部再划出 30% 作为验证集


def _to_npy_id(x):
    """0.nii.gz -> 0.npy"""
    return str(x).split(".")[0] + ".npy"


def run(config_path="config.yaml"):
    os.makedirs("split_info", exist_ok=True)
    data = pd.read_csv(LABEL_PATH)
    data["ID"] = data["ID"].astype(str)

    labels = sorted(pd.unique(data["label"]))
    with open("split_info/labels.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(str(l) for l in labels))

    for i in range(N_TRAILS):
        # 1) train / test（分层）
        tr_idx, te_idx = train_test_split(
            np.arange(len(data)), test_size=TEST_SIZE, random_state=i,
            stratify=data["label"].values)
        train = data.iloc[tr_idx].copy()
        test = data.iloc[te_idx].copy()

        # 2) train / val（分层）
        tr2_idx, va_idx = train_test_split(
            np.arange(len(train)), test_size=VAL_SIZE, random_state=i,
            stratify=train["label"].values)
        train2 = train.iloc[tr2_idx].copy()
        val = train.iloc[va_idx].copy()

        train2["group"] = "train"
        val["group"] = "val"
        test["group"] = "test"
        full = pd.concat([train2, val, test], axis=0, ignore_index=True)
        full.to_csv(f"split_info/label-RND-{i}.csv", index=False)

        for df, tag in [(train2, "train"), (pd.concat([val, test], axis=0), "val")]:
            out = df.copy()
            out["ID"] = out["ID"].map(_to_npy_id)
            out[["ID", "label"]].to_csv(
                f"split_info/{tag}-RND-{i}.txt", sep="\t", index=False, header=False)

    print("[dataset] 划分完成，写入 split_info/")
    print("[dataset] 样本量分布:", full["group"].value_counts().to_dict())
    print("[dataset] 标签分布:", full["label"].value_counts().to_dict())
