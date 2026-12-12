#!/usr/bin/env python3
"""定量资料批量差异性分析 — 使用真实临床数据。

对每个定量变量，按分组变量自动选择参数/非参数检验，输出统计表与箱线图。

演示两个场景：
  1. 两组比较：按高血压状态 Cov_HBP（0/1）
  2. 多组比较：按吸烟状态 Cov_Smk（0/1/3）
数据：E:/kunai/data/clinical/Quantitative_data.csv（已复制到 data/raw/）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from quantitative_difference import detect_group_columns, load_data, run_all


def main():
    print("=" * 64)
    print("定量资料批量差异性分析 (Quantitative Difference)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    group_candidates = detect_group_columns(df)
    print(f"候选分组列: {group_candidates}")

    # 本数据集中真正的连续定量变量。Cov_* 为整数编码协变量，不作为结局比较。
    quant_cols = ["Exp_VD", "Cov_Age", "InflammatoryIndex"]
    out_dir = str(Path(__file__).parent / "output")

    # --- 1. 两组比较（高血压） ---
    print("\n" + "-" * 64)
    print("1) 两组比较：高血压状态 Cov_HBP (0=无 / 1=有)")
    print("-" * 64)
    report2 = run_all(df, group_col="Cov_HBP", numeric_cols=quant_cols,
                      output_dir=out_dir, plot=True)
    show_cols = ["variable", "method", "statistic", "p_value_fmt"] + \
                [c for c in report2.columns if c.startswith("Cov_HBP")]
    print(report2[show_cols].to_string(index=False))

    # --- 2. 多组比较（吸烟状态） ---
    print("\n" + "-" * 64)
    print("2) 多组比较：吸烟状态 Cov_Smk (0=不吸 / 1=吸 / 3=重度)")
    print("-" * 64)
    report3 = run_all(df, group_col="Cov_Smk", numeric_cols=quant_cols,
                      output_dir=out_dir, plot=True)
    show_cols = ["variable", "method", "statistic", "p_value_fmt"] + \
                [c for c in report3.columns if c.startswith("Cov_Smk")]
    print(report3[show_cols].to_string(index=False))

    print("\n" + "=" * 64)
    print("分析完成。")
    print(f"  统计表: {out_dir}/tables/difference_<group>.csv")
    print(f"  箱线图: {out_dir}/figures/boxplot_<group>.png")
    print("=" * 64)


if __name__ == "__main__":
    main()
