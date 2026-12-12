#!/usr/bin/env python3
"""阈值效应：分段线性回归（piecewise linear regression）寻找拐点。

使用真实临床数据 clinical.csv：
  自变量 x = BMI，因变量 y = age（演示阈值效应）。
  遍历 5%~95% 分位区间的候选拐点，选 SSE 最小者，并做单一线性 vs 分段的对数似然比检验。

输出：
  - output/tables/piecewise_result.csv   分段回归结果
  - output/figures/piecewise_fit.png     分段拟合图（散点 + 两段拟合线 + 拐点）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from threshold_effect import fmt_pvalue, load_data, piecewise_fit
from threshold_effect.utils import save_figure, save_table


def main():
    print("=" * 64)
    print("阈值效应 (Threshold Effect / Piecewise Regression)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")

    x = "BMI"
    y = "age"
    out_dir = Path(__file__).parent / "output"

    res = piecewise_fit(df, x=x, y=y, n_candidates=100)

    print("\n" + "-" * 64)
    print(f"分段线性回归: x={x}, y={y}")
    print("-" * 64)
    print(f"拐点 (breakpoint) = {res['breakpoint']:.3f}")
    print(f"拐点前斜率 slope1 = {res['slope1']:.3f}")
    print(f"拐点后斜率 slope2 = {res['slope2']:.3f}")
    print(f"斜率增量 delta = {res['delta_slope']:.3f}")
    print(f"分段模型整体 F 检验 p = {fmt_pvalue(res['model_p'])}")
    print(f"单一线性 vs 分段 LR 检验: chi2 = {res['lr_stat']:.3f}, p = {fmt_pvalue(res['p_lr'])}")
    print(f"R2: 线性 = {res['r2_linear']:.4f}, 分段 = {res['r2_piecewise']:.4f}")

    result_df = pd.DataFrame({
        "metric": ["breakpoint", "slope1", "slope2", "delta_slope",
                   "model_p", "lr_stat", "p_lr", "r2_linear", "r2_piecewise"],
        "value": [res["breakpoint"], res["slope1"], res["slope2"], res["delta_slope"],
                  res["model_p"], res["lr_stat"], res["p_lr"],
                  res["r2_linear"], res["r2_piecewise"]],
    })
    save_table(result_df, out_dir / "tables" / "piecewise_result.csv")

    # 绘制散点 + 两段拟合线 + 拐点
    xv = df[x].astype(float).values
    yv = df[y].astype(float).values
    k = res["breakpoint"]
    b0 = float(res["model"].params[0])
    b1 = res["slope1"]
    b2 = res["slope2"]

    fig, ax = plt.subplots(figsize=(7, 5))
    ax.scatter(xv, yv, s=12, alpha=0.5, color="#4C72B0", label="data")
    xs_left = np.linspace(xv.min(), k, 50)
    xs_right = np.linspace(k, xv.max(), 50)
    ax.plot(xs_left, b0 + b1 * xs_left, color="#C44E52", lw=2, label="segment 1")
    ax.plot(xs_right, b0 + b1 * k + b2 * (xs_right - k), color="#55A868", lw=2,
            label="segment 2")
    ax.axvline(k, color="gray", ls="--", lw=1.2, label=f"breakpoint = {k:.3f}")
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    ax.set_title("Piecewise Linear Regression")
    ax.legend(loc="best")
    save_figure(fig, out_dir / "figures" / "piecewise_fit.png")
    plt.close(fig)

    print("\n" + "=" * 64)
    print("分析完成。")
    print(f"  拐点 = {res['breakpoint']:.3f}")
    print(f"  两段斜率 = {res['slope1']:.3f} / {res['slope2']:.3f}")
    print(f"  LR 检验 p = {fmt_pvalue(res['p_lr'])}")
    print(f"  表: {out_dir}/tables/piecewise_result.csv")
    print(f"  图: {out_dir}/figures/piecewise_fit.png")
    print("=" * 64)


if __name__ == "__main__":
    main()
