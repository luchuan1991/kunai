#!/usr/bin/env python3
"""逻辑回归逐步控制混杂 — 使用真实临床数据。

对二分类结局 chemotherapy，以 age 为暴露变量，依次拟合：
  Model1（粗 OR，仅暴露）
  Model2（暴露 + 前一半协变量）
  Model3（校正 OR，暴露 + 全部协变量）
输出各模型暴露变量的 OR、95% CI 与 p 值对比表。

数据：E:/kunai/data/clinical/clinical.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from logistic_confounding import (
    fit_all,
    fmt_or,
    fmt_pvalue,
    load_data,
    save_table,
)
from logistic_confounding.config import TABLE_OUTPUT


def main():
    print("=" * 64)
    print("逻辑回归逐步控制混杂 (Logistic Regression Confounding)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    outcome = "chemotherapy"
    exposure = "age"
    covariates = ["BMI", "gender", "smoke", "drink"]

    result = fit_all(df, outcome=outcome, exposure=exposure, covariates=covariates)

    print("\n暴露变量 age 的逐步校正 OR:")
    print("-" * 64)
    for _, row in result.iterrows():
        print(f"[{row['model']}] OR = {fmt_or(row['OR'], row['ci_lower'], row['ci_upper'])}, "
              f"p = {fmt_pvalue(row['p'])}")
        print(f"            校正协变量: {row['adjusted_covariates']}")

    out_path = str(TABLE_OUTPUT / "logistic_confounding.csv")
    save_table(result, out_path)
    print("\n" + "=" * 64)
    print(f"分析完成。对比表已保存至: {out_path}")
    print("=" * 64)


if __name__ == "__main__":
    main()
