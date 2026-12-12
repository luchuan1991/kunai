"""假设检验 — 接入 medstat.hypothesis_testing（自动选 t / MWU / 卡方 / Fisher）。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401

import pandas as pd
from hypothesis_testing import run_all

df = pd.read_csv(r"E:/kunai/data/clinical/clinical.csv")
print(f"数据: {df.shape[0]} 例 × {df.shape[1]} 列")

result = run_all(
    df,
    group_col="chemotherapy",
    continuous_cols=["age", "BMI"],
    categorical_cols=["gender", "degree", "Tstage", "smoke", "drink"],
)
print("\n【批量假设检验结果】")
print(result.to_string(index=False))
