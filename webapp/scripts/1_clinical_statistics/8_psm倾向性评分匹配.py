"""倾向性评分匹配（PSM）— 接入 medstat.propensity_score_matching。

倾向得分估计 → 最近邻匹配 → 匹配前后 SMD 均衡性检验，全程真实临床数据。
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

import pandas as pd
from propensity_score_matching import run_psm

df = pd.read_csv(r"E:/kunai/data/clinical/clinical.csv")
print(f"数据: {df.shape[0]} 例，处理 = chemotherapy，协变量 = [age, BMI, gender, smoke, drink]")

result = run_psm(
    df,
    treatment="chemotherapy",
    covariates=["age", "BMI", "gender", "smoke", "drink"],
)
print(f"\n【匹配规模】治疗组 {result['n_treated']} / 对照组 {result['n_control']}")
print("\n【匹配前后协变量均衡性 SMD（<0.1 为均衡）】")
print(result["balance"].to_string(index=False))
