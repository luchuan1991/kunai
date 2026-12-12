"""ex02 · 生存分析：Kaplan–Meier 曲线 + Log-rank + Cox 回归

演示内容
--------
- 手写 Kaplan–Meier  estimator（不依赖 lifelines，纯 numpy 实现）
- Log-rank 检验比较预后分组生存差异
- Cox 比例风险回归（statsmodels.Phreg）给出校正风险比 aHR
- 保存 KM 生存曲线图

映射平台资产
------------
- 包 `medstat` 模块 `10_survival_analysis` / `11_cox_confounding`
- 课程 M1 章节 1.2；方案 sol14 / sol39（生存分析）
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from toy_data import make_clinical_cohort
from run_utils import setup_output, banner, hr, savefig

OUT = setup_output(__file__)


def kaplan_meier(time: np.ndarray, event: np.ndarray):
    """返回排序时间点与逐步生存的 S(t)。"""
    order = np.argsort(time, kind="mergesort")
    t, e = time[order], event[order]
    uniq = np.unique(t)
    n = len(t)
    surv = []
    at_risk = n
    s = 1.0
    for u in uniq:
        mask = t == u
        d = int(e[mask].sum())
        at_risk_before = int((t >= u).sum())
        if at_risk_before > 0:
            s *= 1 - d / at_risk_before
        surv.append(s)
    return uniq, np.array(surv)


def logrank(time: np.ndarray, event: np.ndarray, group: np.ndarray) -> float:
    """两组的 Log-rank 检验，返回 p 值。"""
    g0, g1 = group == 0, group == 1
    t_all = np.unique(time)
    obs = exp = 0.0
    var = 0.0
    for u in t_all:
        n_at = int((time >= u).sum())
        d_at = int(((time == u) & (event == 1)).sum())
        n0 = int(((time >= u) & g0).sum())
        n1 = int(((time >= u) & g1).sum())
        if d_at == 0 or n_at == 0:
            continue
        e0 = d_at * n0 / n_at
        e1 = d_at * n1 / n_at
        obs += int(((time == u) & (event == 1) & g0).sum())
        exp += e0
        var += d_at * (n0 / n_at) * (1 - n0 / n_at) * (n_at - d_at) / max(n_at - 1, 1)
    z = (obs - exp) / np.sqrt(var) if var > 0 else 0.0
    p = 2 * (1 - stats.norm.cdf(abs(z)))
    return obs, exp, p


def main():
    banner("ex02 生存分析 KM + Log-rank + Cox")
    df = make_clinical_cohort(n=600, seed=42)

    # KM 分两层
    fig, ax = plt.subplots(figsize=(6, 4))
    for g, color, label in [(0, "tab:blue", "预后好"), (1, "tab:red", "预后差")]:
        sub = df[df["stage"] == g]
        t, s = kaplan_meier(sub["time"].values, sub["event"].values)
        ax.step(np.concatenate([[0], t]), np.concatenate([[1.0], s]), where="post",
                color=color, label=label)
    ax.set_xlabel("随访时间（月）")
    ax.set_ylabel("生存概率 S(t)")
    ax.set_title("Kaplan–Meier 生存曲线")
    ax.legend()
    savefig(fig, OUT / "km_curve.png")
    plt.close(fig)

    obs, exp, p = logrank(df["time"].values, df["event"].values, df["stage"].values)
    hr(f"Log-rank: 观察组事件={obs}, 期望={exp:.1f}, p={p:.2e}")

    # Cox 比例风险回归
    X = df[["age", "bmi", "egfr", "proteinuria", "gender"]].copy()
    X["egfr"] = (X["egfr"] - X["egfr"].mean()) / X["egfr"].std()
    X = sm.add_constant(X)
    model = sm.PHReg(df["time"], X, status=df["event"]).fit()
    params = pd.Series(model.params, index=X.columns)
    ci = pd.DataFrame(model.conf_int(), index=X.columns, columns=["lo", "hi"])
    hr("Cox 回归（aHR, 部分）：")
    for name in ["age", "egfr", "proteinuria"]:
        hr_ = float(np.exp(params[name]))
        lo, hi = np.exp(ci.loc[name])
        print(f"    {name:12s} aHR={hr_:.2f}  95%CI [{lo:.2f}, {hi:.2f}]")

    with open(OUT / "cox_summary.txt", "w") as f:
        f.write(str(model.summary))
    hr("Cox 摘要已保存到 output/cox_summary.txt")
    banner("完成")


if __name__ == "__main__":
    main()
