"""中介效应分析 — 接入 medstat.mediation_analysis（Baron-Kenny + Bootstrap）。

处理 → 中介 → 结局，分解总效应为直接/间接效应并给 Bootstrap 95%CI。
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

import pandas as pd
from mediation_analysis import bootstrap_ci, mediation_fit

df = pd.read_csv(r"E:/kunai/data/clinical/survival_data.csv")
print(f"数据: {df.shape[0]} 例，处理 = Cov_Smk，中介 = InflammatoryIndex，结局 = label")

med = mediation_fit(df, treatment="Cov_Smk", mediator="InflammatoryIndex", outcome="label")
print("\n【中介效应分解（Baron-Kenny）】")
print(f"  a 路径 (处理→中介):   {med['a']:.4f}  (p={med['p_a']:.4f})")
print(f"  b 路径 (中介→结局):   {med['b']:.4f}  (p={med['p_b']:.4f})")
print(f"  总效应 c:             {med['c_total']:.4f}")
print(f"  直接效应 c':          {med['direct']:.4f}")
print(f"  间接效应 a·b:         {med['indirect']:.4f}")
print(f"  中介比例:             {med['proportion_mediated']:.3f}")

boot = bootstrap_ci(df, treatment="Cov_Smk", mediator="InflammatoryIndex", outcome="label",
                    n_boot=1000, seed=42)
print("\n【间接效应 Bootstrap 95%CI】")
print(f"  {boot['estimate']:.4f} (95%CI: {boot['ci_low']:.4f} ~ {boot['ci_high']:.4f})")
