#!/usr/bin/env python3
"""中介分析（Baron-Kenny）+ Bootstrap 置信区间。

使用真实数据 survival_data.csv：
  treatment = Cov_Smk，mediator = InflammatoryIndex，outcome = label（二分类，用 Logit）。
  三回归得 a、b、c'；间接效应 = a*b；Bootstrap(1000, seed=42) 得 2.5%/97.5% CI。

输出：
  - output/tables/mediation_result.csv   中介效应分解
  - output/tables/bootstrap_ci.csv       Bootstrap CI
  - output/figures/indirect_effect_boot.png  Bootstrap 间接效应分布
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from mediation_analysis import bootstrap_ci, fmt_pvalue, load_data, mediation_fit
from mediation_analysis.utils import save_figure, save_table


def main():
    print("=" * 64)
    print("中介分析 (Mediation Analysis, Baron-Kenny + Bootstrap)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")

    treatment = "Cov_Smk"
    mediator = "InflammatoryIndex"
    outcome = "label"
    out_dir = Path(__file__).parent / "output"

    res = mediation_fit(df, treatment=treatment, mediator=mediator, outcome=outcome)

    print("\n" + "-" * 64)
    print(f"中介模型: {treatment} -> {mediator} -> {outcome}"
          f"（结局二分类={res['outcome_binary']}，用 {'Logit' if res['outcome_binary'] else 'OLS'}）")
    print("-" * 64)
    print(f"a (treatment->mediator)     = {res['a']:.4f}  (p={fmt_pvalue(res['p_a'])})")
    print(f"b (mediator->outcome)       = {res['b']:.4f}  (p={fmt_pvalue(res['p_b'])})")
    print(f"c (total effect)            = {res['c_total']:.4f}  (p={fmt_pvalue(res['p_c'])})")
    print(f"c' (direct effect)          = {res['c_prime']:.4f}  (p={fmt_pvalue(res['p_c_prime'])})")
    print(f"间接效应 indirect (a*b)      = {res['indirect']:.4f}")
    print(f"总效应 total (a*b+c')        = {res['total_effect']:.4f}")
    print(f"中介比例 proportion mediated = {res['proportion_mediated']:.4f}")

    result_df = pd.DataFrame({
        "metric": ["a", "b", "c_total", "c_prime", "indirect", "direct",
                   "total_effect", "proportion_mediated",
                   "p_a", "p_b", "p_c", "p_c_prime"],
        "value": [res["a"], res["b"], res["c_total"], res["c_prime"],
                  res["indirect"], res["direct"], res["total_effect"],
                  res["proportion_mediated"],
                  res["p_a"], res["p_b"], res["p_c"], res["p_c_prime"]],
    })
    save_table(result_df, out_dir / "tables" / "mediation_result.csv")

    # --- Bootstrap CI ---
    print("\n" + "-" * 64)
    print("Bootstrap 间接效应置信区间 (n=1000, seed=42)")
    print("-" * 64)
    boot = bootstrap_ci(df, treatment, mediator, outcome, n_boot=1000, seed=42)
    print(f"间接效应点估计 = {boot['estimate']:.4f}")
    print(f"95% CI = {boot['ci_low']:.4f} ~ {boot['ci_high']:.4f}")
    print(f"有效 bootstrap 样本数 = {boot['n_boot_used']}")

    boot_df = pd.DataFrame({
        "metric": ["estimate", "ci_low", "ci_high", "n_boot_used"],
        "value": [boot["estimate"], boot["ci_low"], boot["ci_high"],
                  boot["n_boot_used"]],
    })
    save_table(boot_df, out_dir / "tables" / "bootstrap_ci.csv")

    fig, ax = plt.subplots(figsize=(7, 5))
    ax.hist(boot["boot"], bins=40, color="#4C72B0", alpha=0.8)
    ax.axvline(boot["ci_low"], color="#C44E52", ls="--", lw=1.2, label="2.5%")
    ax.axvline(boot["ci_high"], color="#C44E52", ls="--", lw=1.2, label="97.5%")
    ax.axvline(boot["estimate"], color="black", lw=1.5, label="estimate")
    ax.set_xlabel("Indirect effect (a*b)")
    ax.set_ylabel("Frequency")
    ax.set_title("Bootstrap Distribution of Indirect Effect")
    ax.legend(loc="best")
    save_figure(fig, out_dir / "figures" / "indirect_effect_boot.png")
    plt.close(fig)

    print("\n" + "=" * 64)
    print("分析完成。")
    print(f"  间接效应 = {res['indirect']:.4f}, Bootstrap 95%CI = {boot['ci_low']:.4f} ~ {boot['ci_high']:.4f}")
    print(f"  中介比例 = {res['proportion_mediated']:.4f}")
    print(f"  表: {out_dir}/tables/mediation_result.csv, bootstrap_ci.csv")
    print(f"  图: {out_dir}/figures/indirect_effect_boot.png")
    print("=" * 64)


if __name__ == "__main__":
    main()
