"""ex04 · 因果初探：倾向性得分匹配（PSM）+ E-value 敏感度分析

演示内容
--------
- 构造含混杂的暴露-结局场景（合成）
- 逻辑回归估计倾向得分（PS），最近邻 1:1 匹配
- 平衡性检验：匹配前后标准化均数差（SMD）与 Love plot
- 粗略 OR vs 匹配后 OR 对比
- E-value 量化「未被测量的混杂」需多强才能解释结果

映射平台资产
------------
- 包 `medcausal`（PSM / E-value）；`medstat` 模块 `12_propensity_score_matching`
- 课程 M1 章节 1.5；方案 sol40（因果推断）
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from run_utils import setup_output, banner, hr, savefig

OUT = setup_output(__file__)


def make_confounded_cohort(n=800, seed=5):
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, n)                      # 混杂因子
    # 暴露概率随 X 升高（混杂：X 同时影响 T 与 Y）
    pT = 1 / (1 + np.exp(-(0.8 * X)))
    T = (rng.random(n) < pT).astype(int)
    # 结局：真效应很小（OR≈1.3），但混杂造成明显偏倚
    logit = 0.3 * T + 0.9 * X + rng.normal(0, 0.5, n)
    Y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    return pd.DataFrame({"X": X, "T": T, "Y": Y})


def smd(a, b):
    """两组连续变量的标准化均数差。"""
    m0, m1 = a.mean(), b.mean()
    s0, s1 = a.std(ddof=1), b.std(ddof=1)
    sp = np.sqrt((s0**2 + s1**2) / 2)
    return (m1 - m0) / sp if sp > 0 else 0.0


def e_value(or_val: float) -> float:
    """VanderWeele E-value：解释观察到的关联所需的最小混杂强度。"""
    or_val = max(or_val, 1.0)
    return or_val + np.sqrt(or_val * (or_val - 1.0))


def main():
    banner("ex04 PSM + E-value")
    df = make_confounded_cohort()
    # 粗略 OR（未调整）
    ct = pd.crosstab(df["T"], df["Y"])
    crude_or = (ct.loc[1, 1] * ct.loc[0, 0]) / (ct.loc[1, 0] * ct.loc[0, 1])
    hr(f"粗略 OR(T→Y) = {crude_or:.2f}（含混杂偏倚）")

    # 倾向得分 + 最近邻匹配
    ps_model = LogisticRegression(max_iter=1000).fit(df[["X"]], df["T"])
    df["ps"] = ps_model.predict_proba(df[["X"]])[:, 1]
    treated = df[df["T"] == 1].copy()
    control = df[df["T"] == 0].copy()
    matched = []
    for _, row in treated.iterrows():
        d = (control["ps"] - row["ps"]).abs()
        j = d.idxmin()
        matched.append(j)
        control = control.drop(j)
    matched_df = pd.concat([treated, df.loc[matched]])

    # 匹配后 OR
    cm = pd.crosstab(matched_df["T"], matched_df["Y"])
    matched_or = (cm.loc[1, 1] * cm.loc[0, 0]) / (cm.loc[1, 0] * cm.loc[0, 1])
    hr(f"匹配后 OR(T→Y) = {matched_or:.2f}（混杂得到平衡）")

    # Love plot：匹配前后 SMD
    smd_before = smd(df[df.T == 1]["X"], df[df.T == 0]["X"])
    smd_after = smd(matched_df[matched_df.T == 1]["X"], matched_df[matched_df.T == 0]["X"])
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.scatter([smd_before, smd_after], [0, 1], s=80, color=["tab:red", "tab:green"])
    ax.axvline(0.1, ls="--", color="gray", label="SMD=0.1 阈值")
    ax.set_yticks([0, 1]); ax.set_yticklabels(["匹配前", "匹配后"])
    ax.set_xlabel("标准化均数差 |SMD|")
    ax.set_title("Love plot（平衡性）"); ax.legend()
    savefig(fig, OUT / "love_plot.png")
    plt.close(fig)

    ev = e_value(matched_or)
    hr(f"E-value(匹配后 OR={matched_or:.2f}) = {ev:.2f}")
    hr("含义：需存在一个使暴露与结局 OR≥%.2f 的未测混杂，才能解释该关联" % ev)
    banner("完成")


if __name__ == "__main__":
    main()
