#!/usr/bin/env python3
"""线性回归逐步控制混杂 — 使用真实临床数据。

对连续结局 InflammatoryIndex，以 Exp_VD 为暴露变量，依次拟合：
  Model1（粗模型，仅暴露）
  Model2（暴露 + 前一半协变量）
  Model3（暴露 + 全部协变量）
输出各模型暴露变量的 beta、SE、p 值与 95% CI 对比表。

数据：E:/kunai/data/clinical/Quantitative_data.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from linear_regression_confounding import (
    fit_all,
    fmt_beta,
    fmt_pvalue,
    load_data,
    save_table,
)
from linear_regression_confounding.config import TABLE_OUTPUT


def main():
    print("=" * 64)
    print("线性回归逐步控制混杂 (Linear Regression Confounding)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    outcome = "InflammatoryIndex"
    exposure = "Exp_VD"
    covariates = ["Cov_Age", "Cov_Gen", "Cov_Smk", "Cov_Alc", "Cov_HBP", "Cov_CVD"]

    result = fit_all(df, outcome=outcome, exposure=exposure, covariates=covariates)

    print("\n暴露变量 Exp_VD 的逐步校正效应:")
    print("-" * 64)
    for _, row in result.iterrows():
        print(f"[{row['model']}] beta = {fmt_beta(row['exposure_beta'], row['ci_lower'], row['ci_upper'])}, "
              f"SE = {row['se']:.4f}, p = {fmt_pvalue(row['p'])}")
        print(f"            校正协变量: {row['adjusted_covariates']}")

    out_path = str(TABLE_OUTPUT / "linear_confounding.csv")
    save_table(result, out_path)
    print("\n" + "=" * 64)
    print(f"分析完成。对比表已保存至: {out_path}")
    print("=" * 64)


if __name__ == "__main__":
    main()
