"""生成数据操作演示数据（临床随访宽表 + 长表），供门户「数据处理」逐项点通用。"""
from pathlib import Path

import numpy as np
import pandas as pd

out = Path("data/dataops_demo")
out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(20261124)

n = 120
treat = rng.choice([1, 2], size=n, p=[0.5, 0.5])          # 1=试验组 2=对照组
center = rng.choice(["中心A", "中心B", "中心C"], size=n, p=[0.4, 0.35, 0.25])
age = np.clip(rng.normal(58, 12, n), 22, 84).round(0)
sex = rng.choice([1, 2], size=n, p=[0.55, 0.45])          # 1=男 2=女
bmi = np.clip(rng.normal(24.5, 3.4, n), 16.5, 36).round(1)
sbp0 = np.clip(rng.normal(148, 16, n), 105, 195).round(0)
dbp0 = np.clip(rng.normal(88, 10, n), 60, 118).round(0)
egfr = np.clip(rng.normal(52, 18, n), 8, 118).round(0)
k = np.clip(rng.normal(4.4, 0.55, n), 2.8, 6.4).round(2)

# 随访收缩压：试验组降得更多、随时间递减
drop = np.where(treat == 1, 16, 7)
sbp3 = np.clip(sbp0 - drop * 0.55 + rng.normal(0, 6, n), 92, 190).round(0)
sbp6 = np.clip(sbp0 - drop * 0.85 + rng.normal(0, 7, n), 90, 188).round(0)
sbp12 = np.clip(sbp0 - drop * 1.0 + rng.normal(0, 8, n), 88, 186).round(0)

df = pd.DataFrame({
    "患者编号": [f"PT{i:03d}" for i in range(1, n + 1)],
    "中心": center,
    "分组": treat,
    "年龄": age.astype(int),
    "性别": sex,
    "BMI": bmi,
    "收缩压_基线": sbp0.astype(int),
    "舒张压_基线": dbp0.astype(int),
    "eGFR": egfr.astype(int),
    "血钾": k,
    "收缩压_3月": sbp3.astype(int),
    "收缩压_6月": sbp6.astype(int),
    "收缩压_12月": sbp12.astype(int),
})
# 故意留 4 个缺失 + 3 条重复入组记录（查重、缺失概览才有东西可看）
for c in ("BMI", "血钾", "eGFR"):
    df.loc[rng.choice(df.index, 2, replace=False), c] = np.nan
df = pd.concat([df, df.iloc[[5, 17, 88]].assign(收缩压_12月=lambda d: d["收缩压_12月"] + 2)],
               ignore_index=True)
df.to_csv(out / "ckd_followup.csv", index=False, encoding="utf-8-sig")

# 长表：同一批患者三个时点，用于"长转宽"
long = df.iloc[:60][["患者编号", "分组"]].copy()
rows = []
for t, col in (("基线", "收缩压_基线"), ("3月", "收缩压_3月"), ("6月", "收缩压_6月")):
    part = long.copy()
    part["时点"] = t
    part["收缩压"] = df.iloc[:60][col].to_numpy()
    rows.append(part)
pd.concat(rows, ignore_index=True).to_csv(out / "ckd_long.csv", index=False, encoding="utf-8-sig")

print("宽表", df.shape, "长表", pd.concat(rows).shape)
print(df.head(3).to_string(index=False))
