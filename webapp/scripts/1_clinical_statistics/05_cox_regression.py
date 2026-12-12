"""Cox 比例风险回归控制混杂 — 接入 medstat.cox_confounding（粗 HR → aHR）。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401

import pandas as pd
from cox_confounding import fit_all

df = pd.read_csv(r"E:/kunai/data/clinical/survival_data.csv")
print(f"数据: {df.shape[0]} 例，生存时间 = TTS，事件 = label，暴露 = Exp_VD")

result = fit_all(
    df,
    duration="TTS",
    event="label",
    exposure="Exp_VD",
    covariates=["Cov_Age", "Cov_Gen", "Cov_Smk", "Cov_Alc", "Cov_HBP", "Cov_CVD"],
)
print("\n【Cox 逐步控制混杂（粗 HR → aHR）】")
print(result.to_string(index=False))
