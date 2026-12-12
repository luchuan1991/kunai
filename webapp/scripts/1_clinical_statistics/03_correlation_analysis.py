"""相关分析 + 线性回归 — 接入 medstat.correlation_regression。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401

import pandas as pd
from correlation_regression import correlation_matrix, multiple_lr

df = pd.read_csv(r"E:/kunai/data/clinical/Quantitative_data.csv")
print(f"数据: {df.shape[0]} 例 × {df.shape[1]} 列")

print("\n【Pearson 相关矩阵】")
print(correlation_matrix(df, ["Exp_VD", "Cov_Age", "InflammatoryIndex"], method="pearson").to_string(index=False))

print("\n【多元线性回归 (InflammatoryIndex ~ Exp_VD + Cov_Age + Cov_Smk)】")
print(multiple_lr(df, "InflammatoryIndex", ["Exp_VD", "Cov_Age", "Cov_Smk"]).to_string(index=False))
