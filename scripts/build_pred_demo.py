"""造预测模型演示队列：训练集 / 内部验证集 / 外部测试集。

刻意做成三件不同的事，否则测不出问题：
- 训练集 n=600，真实 AUC≈0.78；
- 验证集 n=250，来自同一总体（内部验证，校准应良好）；
- 外部测试集 n=180，**截距更高**（基线风险更高、人群更重），
  用来暴露「区分度还行但校准斜率明显偏离 1」这个典型外部验证场景。
"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path("data/pred_demo")
OUT.mkdir(parents=True, exist_ok=True)

# 真实模型（logit 尺度）
B = {"age": 0.035, "male": 0.45, "egfr": -0.022, "albumin": -0.055, "crp": 0.16}


def cohort(n: int, intercept: float, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = np.clip(rng.normal(60, 12, n), 22, 88)
    male = rng.choice(["男", "女"], n, p=[0.56, 0.44])
    egfr = np.clip(rng.normal(52, 20, n), 6, 120)
    albumin = np.clip(rng.normal(38, 5, n), 20, 52)
    crp = np.round(np.abs(rng.gamma(1.6, 4.5, n)), 2)

    lp = (intercept + B["age"] * (age - 60) + B["male"] * (male == "男")
          + B["egfr"] * (egfr - 52) + B["albumin"] * (albumin - 38)
          + B["crp"] * (crp - 7))
    p = 1 / (1 + np.exp(-lp))
    y = rng.binomial(1, p)

    df = pd.DataFrame({
        "结局": y, "年龄": age.round(1), "性别": male,
        "eGFR": egfr.round(1), "白蛋白": albumin.round(1), "CRP": crp,
    })
    df["基础模型"] = np.round(p, 4)                       # 临床可得的基线模型概率
    # 新模型：加入 CRP 的非线性项 + 少量噪声，AUC 应略高于基础模型
    lp2 = lp + 0.006 * (crp - 7) ** 2 / 10 + rng.normal(0, 0.25, n)
    df["新模型"] = np.round(1 / (1 + np.exp(-lp2)), 4)
    return df


train = cohort(600, -1.10, 20261124)
valid = cohort(250, -1.10, 20261125)
external = cohort(180, -0.35, 20261126)        # 截距抬高 0.75 → 基线风险更高

for name, df in (("train", train), ("valid", valid), ("external", external)):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig")
    print(f"{name:9s} n={len(df):3d} 事件率={df['结局'].mean():.3f} "
          f"基础模型均值={df['基础模型'].mean():.3f}")
