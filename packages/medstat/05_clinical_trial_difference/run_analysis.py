#!/usr/bin/env python3
"""临床试验差值分析 — 使用真实临床数据。

1) CFB：按 Cov_Gen 分组，计算 Cov_Age(基线) -> Exp_VD(随访) 的 change-from-baseline，
   组间比较（正态 t / 非正态 MWU）。
2) ANCOVA：以 Cov_Age 为基线协变量（+ Cov_Smk、Cov_Alc），校正后比较 Cov_Gen
   对 Exp_VD 的影响，输出校正组间差、95%CI 与 p 值。

数据：E:/kunai/data/clinical/Quantitative_data.csv（已复制到 data/raw/）
注：本数据集无真正的重复测量，CFB 的 baseline/followup 为演示性配对。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from clinical_trial_difference import ancova, cfb, load_data, plot_cfb
from clinical_trial_difference.utils import fmt_ci, save_table


def main():
    print("=" * 70)
    print("临床试验差值分析 (Clinical Trial Difference)")
    print("=" * 70)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    out_dir = str(Path(__file__).parent / "output")

    # --- 1. CFB ---
    print("\n" + "-" * 70)
    print("1) Change-from-baseline：Cov_Gen 分组，Cov_Age(基线) -> Exp_VD(随访)")
    print("-" * 70)
    cfb_df = cfb(df, group_col="Cov_Gen", baseline_col="Cov_Age",
                 followup_col="Exp_VD")
    print(cfb_df.to_string(index=False))
    save_table(cfb_df, f"{out_dir}/tables/cfb_Cov_Gen.csv")

    # --- 2. ANCOVA ---
    print("\n" + "-" * 70)
    print("2) ANCOVA：Exp_VD ~ Cov_Gen + Cov_Age(基线) + Cov_Smk + Cov_Alc")
    print("-" * 70)
    res = ancova(df, group_col="Cov_Gen", outcome_col="Exp_VD",
                 baseline_col="Cov_Age", covariates=["Cov_Smk", "Cov_Alc"])
    print(f"  样本量 n = {res['n']}, 参照组 = {res['group_col']}={res['reference']}, R² = {res['r2']:.4f}")
    if res["adjusted_difference"] is not None:
        print(f"  校正后组间差: {res['adjusted_difference']:.3f} "
              f"(95%CI {fmt_ci(res['ci_lower'], res['ci_upper'])})")
        print(f"  SE = {res['se']:.3f}, p = {res['p_value']:.4f}")
    print("\n  系数表:")
    coef = res["coefficients"][["term", "coef", "se", "t", "p_value_fmt", "ci_fmt"]]
    print(coef.to_string(index=False))
    save_table(res["coefficients"], f"{out_dir}/tables/ancova_Cov_Gen.csv")

    # --- 图 ---
    plot_cfb(df, "Cov_Gen", "Cov_Age", "Exp_VD", f"{out_dir}/figures/cfb_Cov_Gen.png")

    print("\n" + "=" * 70)
    print("分析完成。")
    print(f"  表: {out_dir}/tables/cfb_Cov_Gen.csv, ancova_Cov_Gen.csv")
    print(f"  图: {out_dir}/figures/cfb_Cov_Gen.png")
    print("=" * 70)


if __name__ == "__main__":
    main()
