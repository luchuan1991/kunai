"""Logistic 回归 — 接入 medstat.logistic_regression（单因素 → 多因素，OR + 95%CI）。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401

import pandas as pd
from logistic_regression import multivariate_fit, univariate_fit

df = pd.read_csv(r"E:/kunai/data/clinical/clinical.csv")
features = ["age", "BMI", "gender", "smoke", "drink"]
print(f"数据: {df.shape[0]} 例，结局 = chemotherapy，特征 = {features}")

print("\n【单因素 Logistic 回归（粗 OR）】")
print(univariate_fit(df, "chemotherapy", features).to_string(index=False))

print("\n【多因素 Logistic 回归（aOR）】")
print(multivariate_fit(df, "chemotherapy", features).to_string(index=False))
