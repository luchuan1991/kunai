#!/usr/bin/env python3
"""相关 + 线性回归 — 使用真实临床数据。

1) Pearson / Spearman 相关：Exp_VD vs InflammatoryIndex
2) 相关矩阵（下三角）
3) 一元线性回归：InflammatoryIndex ~ Exp_VD
4) 多元线性回归：InflammatoryIndex ~ Exp_VD + Cov_Age + Cov_Smk

数据：E:/kunai/data/clinical/Quantitative_data.csv（已复制到 data/raw/）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from correlation_regression import (
    correlation_matrix,
    load_data,
    multiple_lr,
    pearson,
    plot_correlation_matrix,
    plot_simple_lr,
    simple_lr,
    spearman,
)
from correlation_regression.utils import fmt_ci, save_table


def main():
    print("=" * 70)
    print("相关 + 线性回归 (Correlation & Regression)")
    print("=" * 70)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    out_dir = str(Path(__file__).parent / "output")

    # --- 1. 相关 ---
    print("\n" + "-" * 70)
    print("1) 相关：Exp_VD vs InflammatoryIndex")
    print("-" * 70)
    r, p = pearson(df["Exp_VD"], df["InflammatoryIndex"])
    rho, ps = spearman(df["Exp_VD"], df["InflammatoryIndex"])
    print(f"  Pearson:  r = {r:.4f}, p = {p:.4f}")
    print(f"  Spearman: rho = {rho:.4f}, p = {ps:.4f}")

    # --- 2. 相关矩阵 ---
    print("\n" + "-" * 70)
    print("2) 相关矩阵（Pearson，下三角，单元格为 r (p)）")
    print("-" * 70)
    cols = ["Exp_VD", "Cov_Age", "InflammatoryIndex"]
    corr_mat = correlation_matrix(df, cols, method="pearson")
    print(corr_mat.to_string())
    save_table(corr_mat, f"{out_dir}/tables/correlation_matrix.csv")
    plot_correlation_matrix(df, cols, method="pearson",
                            path=f"{out_dir}/figures/correlation_matrix.png")

    # --- 3. 一元线性回归 ---
    print("\n" + "-" * 70)
    print("3) 一元线性回归：InflammatoryIndex ~ Exp_VD")
    print("-" * 70)
    s = simple_lr(df, x="Exp_VD", y="InflammatoryIndex")
    print(f"  intercept = {s['intercept']:.4f}")
    print(f"  beta      = {s['beta']:.4f} (95%CI {fmt_ci(s['ci_lower'], s['ci_upper'])})")
    print(f"  se = {s['se']:.4f}, t = {s['t']:.3f}, p = {s['p']:.4f}")
    print(f"  R² = {s['r2']:.4f}")
    save_table(pd_lr_table(s), f"{out_dir}/tables/simple_lr.csv")
    plot_simple_lr(df, x="Exp_VD", y="InflammatoryIndex",
                   path=f"{out_dir}/figures/simple_lr.png")

    # --- 4. 多元线性回归 ---
    print("\n" + "-" * 70)
    print("4) 多元线性回归：InflammatoryIndex ~ Exp_VD + Cov_Age + Cov_Smk")
    print("-" * 70)
    m = multiple_lr(df, y="InflammatoryIndex", xs=["Exp_VD", "Cov_Age", "Cov_Smk"])
    print(f"  n = {m.attrs['n']}, R² = {m.attrs['r2']:.4f}, adj R² = {m.attrs['adj_r2']:.4f}")
    show = m[["term", "beta", "se", "t", "p_fmt", "ci_fmt"]]
    print(show.to_string(index=False))
    save_table(m, f"{out_dir}/tables/multiple_lr.csv")

    print("\n" + "=" * 70)
    print("分析完成。")
    print(f"  表: {out_dir}/tables/*.csv")
    print(f"  图: {out_dir}/figures/*.png")
    print("=" * 70)


def pd_lr_table(s: dict):
    """把 simple_lr 的 dict 转成单行 DataFrame 以便保存。"""
    import pandas as pd
    return pd.DataFrame([{
        "term": "Exp_VD",
        "beta": s["beta"], "se": s["se"], "t": s["t"], "p": s["p"],
        "ci_lower": s["ci_lower"], "ci_upper": s["ci_upper"],
        "intercept": s["intercept"], "r2": s["r2"],
    }])


if __name__ == "__main__":
    main()
