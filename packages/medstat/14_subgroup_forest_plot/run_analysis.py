#!/usr/bin/env python3
"""亚组分析 + 森林图（含 treatment×subgroup 交互检验）。

使用真实临床数据 clinical.csv：
  结局 outcome = chemotherapy，暴露 treatment = smoke，亚组 subgroup_var = degree（0/1/2）。
  对每个 degree 水平拟合 smoke 的 logistic（OR/CI/p），并做 smoke×degree 交互检验。

输出：
  - output/tables/subgroup_results.csv   亚组 OR/CI/p 表
  - output/figures/forest_plot.png       森林图（OR 对数刻度）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import matplotlib
matplotlib.use("Agg")

from subgroup_forest_plot import (
    fmt_or,
    fmt_pvalue,
    forest_plot,
    load_data,
    subgroup_analysis,
)
from subgroup_forest_plot.utils import save_table


def main():
    print("=" * 64)
    print("亚组分析 + 森林图 (Subgroup Forest Plot)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")

    outcome = "chemotherapy"
    treatment = "smoke"
    subgroup_var = "degree"
    out_dir = Path(__file__).parent / "output"

    results = subgroup_analysis(df, outcome=outcome, treatment=treatment,
                                subgroup_var=subgroup_var)

    print("\n" + "-" * 64)
    print(f"亚组结果: treatment={treatment}, subgroup={subgroup_var}")
    print("-" * 64)
    show = results.copy()
    show["or_fmt"] = [fmt_or(o, lo, hi) for o, lo, hi in
                      zip(show["or"], show["ci_low"], show["ci_high"])]
    show["p_fmt"] = [fmt_pvalue(p) for p in show["p_value"]]
    print(show[["level", "n", "n_events", "or_fmt", "p_fmt"]].to_string(index=False))

    lr = results.attrs.get("lr_stat")
    df_inter = results.attrs.get("df_interaction")
    p_inter = results.attrs.get("p_interaction")
    print(f"\n交互检验 (LR test): chi2 = {lr:.3f}, df = {df_inter}, p = {fmt_pvalue(p_inter)}")

    save_table(results, out_dir / "tables" / "subgroup_results.csv")
    forest_plot(results, save_path=str(out_dir / "figures" / "forest_plot.png"),
                title=f"Forest plot: {treatment} on {outcome} by {subgroup_var}")

    print("\n" + "=" * 64)
    print("分析完成。")
    print(f"  表: {out_dir}/tables/subgroup_results.csv")
    print(f"  图: {out_dir}/figures/forest_plot.png")
    print("=" * 64)


if __name__ == "__main__":
    main()
