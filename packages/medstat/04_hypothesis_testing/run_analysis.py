#!/usr/bin/env python3
"""基本假设检验 — 使用真实临床数据。

按分组变量（化疗状态 chemotherapy）对连续变量（age、BMI）自动选择 t / Mann-Whitney U，
对分类变量（gender、degree、Tstage、smoke、drink）做卡方 / Fisher 精确检验，
并输出统一结果表。

数据：E:/kunai/data/clinical/clinical.csv（已复制到 data/raw/）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from hypothesis_testing import (
    chi_square,
    fisher_exact,
    load_data,
    mannwhitney,
    run_all,
    t_test,
)


def main():
    print("=" * 70)
    print("基本假设检验 (Hypothesis Testing)")
    print("=" * 70)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    out_dir = str(Path(__file__).parent / "output")

    # --- 单函数演示：化疗组 vs 非化疗组的年龄差异 ---
    print("\n" + "-" * 70)
    print("单函数演示：age 在 chemotherapy 两组的差异")
    print("-" * 70)
    g0 = df[df["chemotherapy"] == 0]["age"].dropna()
    g1 = df[df["chemotherapy"] == 1]["age"].dropna()
    t, p = t_test(g0, g1)
    u, pu = mannwhitney(g0, g1)
    print(f"  t 检验:   t = {t:.3f}, p = {p:.4f}")
    print(f"  MWU 检验: U = {u:.3f}, p = {pu:.4f}")

    # --- 单函数演示：smoke x drink 2x2 列联表 ---
    print("\n" + "-" * 70)
    print("单函数演示：smoke x drink 的卡方 / Fisher 精确检验")
    print("-" * 70)
    ctab = df[["smoke", "drink"]].dropna()
    table = ctab.groupby(["smoke", "drink"]).size().unstack(fill_value=0)
    chi2, p_chi, dof = chi_square(table)
    or_, p_fish = fisher_exact(table)
    print(f"  列联表:\n{table.to_string()}")
    print(f"  卡方检验:   chi2 = {chi2:.3f}, df = {dof}, p = {p_chi:.4f}")
    print(f"  Fisher 检验: OR = {or_:.3f}, p = {p_fish:.4f}")

    # --- 批量入口：按化疗状态 ---
    print("\n" + "-" * 70)
    print("批量检验：按 chemotherapy (0=未化疗 / 1=化疗)")
    print("-" * 70)
    report = run_all(
        df,
        group_col="chemotherapy",
        continuous_cols=["age", "BMI"],
        categorical_cols=["gender", "degree", "Tstage", "smoke", "drink"],
    )
    show = [c for c in report.columns if c != "group_col"]
    print(report[show].to_string(index=False))

    # 保存结果表
    from hypothesis_testing.utils import save_table
    save_table(report, f"{out_dir}/tables/hypothesis_testing.csv")

    print("\n" + "=" * 70)
    print("分析完成。")
    print(f"  结果表: {out_dir}/tables/hypothesis_testing.csv")
    print("=" * 70)


if __name__ == "__main__":
    main()
