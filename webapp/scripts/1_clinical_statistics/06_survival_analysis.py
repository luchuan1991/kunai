"""生存分析 KM 曲线 + Log-rank — 接入 medstat.survival_analysis。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401

import pandas as pd
from survival_analysis import fit_and_plot, test as logrank_test

df = pd.read_csv(r"E:/kunai/data/clinical/survival_data.csv")
print(f"数据: {df.shape[0]} 例，生存时间 = TTS，事件 = label，分组 = Cov_Smk")

print("\n【Log-rank 检验（按 Cov_Smk 分组）】")
print(logrank_test(df, duration="TTS", event="label", group="Cov_Smk").to_string(index=False))

fig = fit_and_plot(df, duration="TTS", event="label", group="Cov_Smk")
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "km_survival.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
fig.savefig(out, dpi=150, bbox_inches="tight")
print(f"\nKM 生存曲线已保存: {out}")
