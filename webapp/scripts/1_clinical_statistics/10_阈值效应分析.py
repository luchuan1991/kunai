"""阈值效应分析 — 接入 medstat.threshold_effect（分段线性回归找拐点）。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401

import pandas as pd
from threshold_effect import piecewise_fit

df = pd.read_csv(r"E:/kunai/data/clinical/clinical.csv")
print(f"数据: {df.shape[0]} 例，暴露 x = BMI，结局 y = age")

result = piecewise_fit(df, x="BMI", y="age")
print("\n【阈值效应分析结果】")
for k, v in result.items():
    print(f"  {k}: {v}")
