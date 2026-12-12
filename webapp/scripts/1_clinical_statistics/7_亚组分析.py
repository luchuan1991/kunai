"""亚组分析 + 森林图 — 接入 medstat.subgroup_forest_plot。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401

import pandas as pd
from subgroup_forest_plot import forest_plot, subgroup_analysis

df = pd.read_csv(r"E:/kunai/data/clinical/clinical.csv")
print(f"数据: {df.shape[0]} 例，结局 = chemotherapy，暴露 = smoke，亚组 = gender")

results = subgroup_analysis(df, outcome="chemotherapy", treatment="smoke", subgroup_var="gender")
print("\n【亚组分析结果（各亚组 OR + 交互检验）】")
print(results.to_string(index=False))

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "subgroup_forest.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
forest_plot(results, save_path=out)
print(f"\n森林图已保存: {out}")
