#!/usr/bin/env python3
"""趋势检验（P for trend）+ 限制性立方样条（RCS）。

使用真实临床数据 clinical.csv：
  结局 outcome = chemotherapy，暴露 exposure = age（趋势检验），
  RCS 用 exposure = BMI（3 节点 Harrell 10/50/90 百分位）。

输出：
  - output/tables/trend_test_age.csv       年龄分位趋势检验表
  - output/tables/rcs_bmi.csv              BMI RCS 拟合结果
  - output/figures/rcs_bmi.png             BMI 与化疗概率的 RCS 曲线
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from linear_trend_rcs import (
    fmt_pvalue,
    load_data,
    rcs_basis,
    rcs_fit,
    trend_test,
)
from linear_trend_rcs.utils import save_figure, save_table


def main():
    print("=" * 64)
    print("趋势检验 + 限制性立方样条 (Trend Test & RCS)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")

    outcome = "chemotherapy"
    out_dir = Path(__file__).parent / "output"

    # --- 1. 趋势检验：age 与 chemotherapy ---
    print("\n" + "-" * 64)
    print("1) 线性趋势检验: exposure=age, outcome=chemotherapy")
    print("-" * 64)
    trend = trend_test(df, exposure="age", outcome=outcome, n_categories=4)
    print(f"P for trend = {fmt_pvalue(trend['p_trend'])}")
    print(f"每单位(组中位数) OR = {trend['or_per_unit']:.4f} "
          f"({trend['ci_low']:.4f}-{trend['ci_high']:.4f})")
    cat = trend["category_table"]
    print(cat.to_string(index=False))
    save_table(cat, out_dir / "tables" / "trend_test_age.csv")

    # --- 2. RCS：BMI 与 chemotherapy ---
    print("\n" + "-" * 64)
    print("2) 限制性立方样条: exposure=BMI, outcome=chemotherapy (3 knots)")
    print("-" * 64)
    rcs = rcs_fit(df, exposure="BMI", outcome=outcome, n_knots=3)
    print(f"节点 (knots) = {np.round(rcs['knots'], 3)}")
    print(f"系数 = { {k: round(v, 4) for k, v in rcs['coef'].items()} }")
    print(f"总 p (似然比) = {fmt_pvalue(rcs['p_overall'])}")
    print(f"非线性 p (似然比) = {fmt_pvalue(rcs['p_nonlinear'])}")

    import pandas as pd
    rcs_tbl = pd.DataFrame({
        "knot": [f"k{i+1}" for i in range(len(rcs["knots"]))],
        "value": rcs["knots"],
    })
    save_table(rcs_tbl, out_dir / "tables" / "rcs_bmi.csv")

    # RCS 曲线（预测概率 vs BMI）
    bmi = df["BMI"].astype(float)
    xs = np.linspace(bmi.min(), bmi.max(), 200)
    basis_x = rcs_basis(xs, rcs["knots"])
    Xx = np.column_stack([np.ones_like(xs), basis_x])
    beta = np.array(list(rcs["coef"].values()))
    logit = Xx @ beta
    prob = 1.0 / (1.0 + np.exp(-logit))

    fig, ax = plt.subplots(figsize=(7, 5))
    ax.plot(xs, prob, color="#4C72B0", lw=2, label="RCS fitted")
    for k in rcs["knots"]:
        ax.axvline(k, color="#C44E52", ls=":", lw=1)
    ax.set_xlabel("BMI")
    ax.set_ylabel("Predicted probability of chemotherapy")
    ax.set_title("Restricted Cubic Spline (3 knots)")
    ax.legend(loc="upper right")
    save_figure(fig, out_dir / "figures" / "rcs_bmi.png")
    plt.close(fig)

    print("\n" + "=" * 64)
    print("分析完成。")
    print(f"  P for trend (age) = {fmt_pvalue(trend['p_trend'])}")
    print(f"  RCS 总 p = {fmt_pvalue(rcs['p_overall'])}, 非线性 p = {fmt_pvalue(rcs['p_nonlinear'])}")
    print(f"  表: {out_dir}/tables/trend_test_age.csv, rcs_bmi.csv")
    print(f"  图: {out_dir}/figures/rcs_bmi.png")
    print("=" * 64)


if __name__ == "__main__":
    main()
