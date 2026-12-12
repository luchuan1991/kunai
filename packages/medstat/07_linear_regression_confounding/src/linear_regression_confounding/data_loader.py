"""线性回归混杂分析的数据加载。"""
from __future__ import annotations

import os

import pandas as pd

from .config import CLINICAL_DATA_PATH, DEFAULT_DATASET


def load_data(file_path: str = None) -> pd.DataFrame:
    """
    加载定量数据集（Quantitative_data.csv）。

    解析顺序：
      1. 显式 ``file_path`` 参数；
      2. 模块内 ``data/raw/Quantitative_data.csv``（自包含兜底）；
      3. 共享临床数据目录 ``E:/kunai/data/clinical/Quantitative_data.csv``。
    """
    candidates = []
    if file_path is not None:
        candidates.append(file_path)
    candidates.append(str(DEFAULT_DATASET))
    candidates.append(str(CLINICAL_DATA_PATH))

    for path in candidates:
        if path and os.path.exists(path):
            print(f"Loading data from: {path}")
            return pd.read_csv(path)

    raise FileNotFoundError(
        "Could not locate Quantitative_data.csv. "
        "Provide an explicit file_path, or place the file under data/raw/."
    )
