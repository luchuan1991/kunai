"""机器学习线演示数据：多中心队列 + 多视图打分矩阵。

队列刻意做成三件事：
- 三个中心（A/B/C）事件率不同 → 支持"按中心留一验证"（by_center / test_center）；
- 有 2 个与结局无关的噪声变量 → 特征筛选（select_features）才有东西可筛；
- 有轻微缺失 → 验证 missing 策略（median/indicator）真能起作用。
"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path("data/ml_demo")
OUT.mkdir(parents=True, exist_ok=True)

rng = np.random.default_rng(20261124)
n = 900
center = rng.choice(["中心A", "中心B", "中心C"], n, p=[0.45, 0.33, 0.22])
# 中心效应：C 中心病人更重
center_shift = pd.Series(center).map({"中心A": -0.25, "中心B": 0.0, "中心C": 0.45}).to_numpy()

age = np.clip(rng.normal(61, 12, n), 20, 90)
sex = rng.choice(["男", "女"], n, p=[0.55, 0.45])
bmi = np.clip(rng.normal(24, 4, n), 14, 40)
egfr = np.clip(rng.normal(54, 20, n), 5, 120)
albumin = np.clip(rng.normal(38, 5, n), 18, 52)
crp = np.round(np.abs(rng.gamma(1.7, 4.2, n)), 2)

lp = (-1.05 + center_shift + 0.030 * (age - 61) + 0.42 * (sex == "男")
      - 0.020 * (egfr - 54) - 0.060 * (albumin - 38) + 0.14 * (crp - 7))
y = rng.binomial(1, 1 / (1 + np.exp(-lp)))

df = pd.DataFrame({
    "结局": y, "中心": center, "年龄": age.round(1), "性别": sex, "BMI": bmi.round(1),
    "eGFR": egfr.round(1), "白蛋白": albumin.round(1), "CRP": crp,
    # 两个与结局无关的变量：特征筛选应当把它们剔掉
    "噪声1": np.round(rng.normal(0, 1, n), 2),
    "噪声2": np.round(rng.normal(10, 3, n), 2),
})
for col in ("BMI", "CRP"):
    idx = rng.choice(n, int(n * 0.04), replace=False)
    df.loc[idx, col] = np.nan                      # 4% 缺失，走插补路径

df.to_csv(OUT / "cohort.csv", index=False, encoding="utf-8-sig")
print(df.shape, "| 事件率", round(y.mean(), 3))
print(df.groupby("中心")["结局"].agg(["size", "mean"]).round(3).to_string())

# ---- 多视图打分：3 个模型（临床/影像/组学）对同一批病人的预测概率 ----
rng2 = np.random.default_rng(7)
views = []
for i, (name, strength) in enumerate((("临床", 1.0), ("影像", 0.55), ("组学", 0.35))):
    noise = rng2.normal(0, 0.28 / strength, n)
    s = 1 / (1 + np.exp(-(lp + noise)))
    views.append(pd.Series(np.round(s, 4), name=name))
mat = pd.concat(views, axis=1)
mat.insert(0, "患者编号", [f"P{i+1:04d}" for i in range(n)])
mat["结局"] = y
mat.iloc[:540].to_csv(OUT / "views_ref.csv", index=False, encoding="utf-8-sig")   # 训练/参考
mat.iloc[540:].to_csv(OUT / "views_test.csv", index=False, encoding="utf-8-sig")  # 验证
print("多视图：", mat.shape)
