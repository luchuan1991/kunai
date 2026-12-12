#!/usr/bin/env python3
"""倾向性评分匹配（PSM）— 使用真实临床数据。

对化疗（chemotherapy）这一处理变量，用 age/BMI/gender/smoke/drink 估计倾向性评分，
进行贪心最近邻 1:1 匹配，输出匹配前后各协变量的 SMD 对比表与平衡图。

数据：E:/kunai/data/clinical/clinical.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from propensity_score_matching import load_data, run_psm, save_figure, save_table
from propensity_score_matching.config import FIGURE_OUTPUT, SMD_THRESHOLD, TABLE_OUTPUT


def plot_smd(balance, path):
    """绘制匹配前后 SMD 对比水平条形图。"""
    covs = balance["covariate"].tolist()
    before = balance["SMD_before"].tolist()
    after = balance["SMD_after"].tolist()

    y = np.arange(len(covs))
    height = 0.35

    fig, ax = plt.subplots(figsize=(8, 0.6 * len(covs) + 1.5))
    ax.barh(y + height / 2, before, height, label="Before Matching", color="#C44E52")
    ax.barh(y - height / 2, after, height, label="After Matching", color="#4C72B0")

    ax.axvline(SMD_THRESHOLD, color="gray", linestyle="--", linewidth=1,
               label=f"SMD threshold {SMD_THRESHOLD}")
    ax.set_yticks(y)
    ax.set_yticklabels(covs)
    ax.set_xlabel("Standardized Mean Difference (SMD)")
    ax.set_title("Covariate Balance Before and After PSM")
    ax.legend()
    ax.grid(True, axis="x", alpha=0.3)
    plt.tight_layout()
    return fig


def main():
    print("=" * 64)
    print("倾向性评分匹配 (Propensity Score Matching)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    treatment = "chemotherapy"
    covariates = ["age", "BMI", "gender", "smoke", "drink"]

    result = run_psm(df, treatment=treatment, covariates=covariates)

    print("\n治疗组/对照组样本数（匹配前后）:")
    n_t0 = int((df[treatment] == 1).sum())
    n_c0 = int((df[treatment] == 0).sum())
    print(f"  匹配前: 治疗组 {n_t0}, 对照组 {n_c0}")
    print(f"  匹配后: 治疗组 {result['n_treated']}, 对照组 {result['n_control']}")

    print("\n协变量平衡 (SMD):")
    print("-" * 64)
    for _, row in result["balance"].iterrows():
        flag = " OK" if abs(row["SMD_after"]) < SMD_THRESHOLD else ""
        print(f"  {row['covariate']:<10} 匹配前 {row['SMD_before']:+.3f}  "
              f"匹配后 {row['SMD_after']:+.3f}{flag}")

    out_table = str(TABLE_OUTPUT / "psm_balance.csv")
    save_table(result["balance"], out_table)

    fig = plot_smd(result["balance"], "")
    out_fig = str(FIGURE_OUTPUT / "psm_smd_balance.png")
    save_figure(fig, out_fig)
    plt.close(fig)

    print("\n" + "=" * 64)
    print(f"分析完成。")
    print(f"  SMD 对比表: {out_table}")
    print(f"  平衡图: {out_fig}")
    print("=" * 64)


if __name__ == "__main__":
    main()
