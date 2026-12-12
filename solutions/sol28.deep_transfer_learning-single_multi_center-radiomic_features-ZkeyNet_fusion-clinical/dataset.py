"""
dataset.py —— sol28 Step0：多中心数据划分。

从 label_multicenter.csv（ID,label,group，group ∈ {train,val}）划分出三组：
  - 外部验证集（原 group != train）→ test
  - 原 group == train 内部再分 train / val（分层采样，保持类别比例）

生成：
  split_info/labels.txt           全部类别标签（供 DL 训练读取）
  split_info/label-RND-{i}.csv    ID,label,group（group ∈ train/val/test）
  split_info/train-RND-{i}.txt    train 样本的 .png 文件名 \t label（tab 分隔，无表头）
  split_info/val-RND-{i}.txt      val+test 样本的 .png 文件名 \t label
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

from config import get_param

LABEL_PATH = _KP("E:/kunai/data/imaging/CT/label_multicenter.csv")
N_TRAILS = 10
TEST_SIZE = 0.3


def main():
    os.makedirs("split_info", exist_ok=True)
    group_col = get_param("dataset_column", "group")
    label_col = get_param("task_column", "label")

    data = pd.read_csv(LABEL_PATH)
    data[label_col] = data[label_col].astype(int)
    print(f"[dataset] 原始样本 {len(data)}，group 分布：")
    print(data[group_col].value_counts())

    # 外部验证集（原 group != train）→ test
    train_pool = data[data[group_col] == "train"].reset_index(drop=True)
    test_pool = data[data[group_col] != "train"].reset_index(drop=True)
    test_pool = test_pool.copy()
    test_pool[group_col] = "test"
    print(f"[dataset] train_pool={len(train_pool)} test_pool={len(test_pool)}")

    # labels.txt（供 DL 训练读取类别）
    labels = sorted(pd.unique(data[label_col]))
    with open("split_info/labels.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(str(l) for l in labels))

    for i in range(N_TRAILS):
        tr_idx, va_idx = train_test_split(
            np.arange(len(train_pool)), test_size=TEST_SIZE,
            random_state=i, stratify=train_pool[label_col].values)
        tr = train_pool.iloc[tr_idx].copy()
        va = train_pool.iloc[va_idx].copy()
        tr[group_col] = "train"
        va[group_col] = "val"
        rnd = pd.concat([tr, va, test_pool], axis=0, ignore_index=True)
        rnd.to_csv(f"split_info/label-RND-{i}.csv", index=False)

        # DL 列表（.nii.gz → .png）
        rnd_dl = rnd.copy()
        rnd_dl["ID"] = rnd_dl["ID"].map(lambda x: str(x).split(".")[0] + ".png")
        rnd_dl[rnd_dl[group_col] == "train"][["ID", label_col]].to_csv(
            f"split_info/train-RND-{i}.txt", sep="\t", index=False, header=False)
        rnd_dl[rnd_dl[group_col] != "train"][["ID", label_col]].to_csv(
            f"split_info/val-RND-{i}.txt", sep="\t", index=False, header=False)

    chk = pd.read_csv("split_info/label-RND-0.csv")
    print("[dataset] split_info/label-RND-0.csv group 分布：")
    print(chk[group_col].value_counts())
    print("[dataset] 完成。")


if __name__ == "__main__":
    main()
