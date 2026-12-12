"""描述统计 + 正态性检验 + 三线表 — 接入 medstat.descriptive_normality。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

import pandas as pd
from descriptive_normality import continuous_summary, generate_baseline_table, shapiro_test

DATA = r"E:/kunai/data/clinical/clinical.csv"
df = pd.read_csv(DATA)
print(f"数据: {df.shape[0]} 例 × {df.shape[1]} 列，列名: {list(df.columns)}")

cont_cols = ["age", "BMI"]
cat_cols = ["gender", "degree", "Tstage", "smoke", "drink"]

print("\n【连续变量描述统计】")
print(continuous_summary(df, cont_cols)[["variable", "summary", "method", "n", "normal"]].to_string(index=False))

print("\n【正态性检验 (Shapiro-Wilk)】")
print(shapiro_test(df, cont_cols).to_string(index=False))

print("\n【基线三线表 Table 1（按 chemotherapy 分组）】")
tbl = generate_baseline_table(df, group_col="chemotherapy",
                              continuous_cols=cont_cols, categorical_cols=cat_cols)
print(tbl.to_string(index=False))
