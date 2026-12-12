"""ex01 · 描述性统计与规范三线表（Table 1）

演示内容
--------
- 用合成临床队列生成「基线特征表」（论文 Table 1 标准形式）
- 按预后分组（stage：预后好 / 预后差）分层描述连续与分类变量
- 自动给出组间比较 p 值（t 检验 / χ² 检验）
- 输出可直接贴进论文的 Markdown 三线表

映射平台资产
------------
- 包 `medstat` 模块 `01_descriptive_normality` / `02_three_line_table`
- 课程 M1 章节 1.1；方案 sol57（公共数据库挖掘）
- 合规：使用合成数据，无任何真实患者信息
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))

import numpy as np
import pandas as pd
from scipy import stats

from toy_data import make_clinical_cohort
from run_utils import setup_output, banner, hr

OUT = setup_output(__file__)


def _fmt_mean_sd(x: np.ndarray) -> str:
    return f"{x.mean():.1f} ± {x.std(ddof=1):.1f}"


def _fmt_median_iqr(x: np.ndarray) -> str:
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    return f"{med:.1f} ({q1:.1f}–{q3:.1f})"


def build_table1(df: pd.DataFrame, group: str, continuous: list[str], categorical: list[str]):
    """构建分层三线表的行列表。"""
    g0, g1 = df[df[group] == 0], df[df[group] == 1]
    rows = []
    for c in continuous:
        a, b = df.loc[g0.index, c].values, df.loc[g1.index, c].values
        t, p = stats.ttest_ind(a, b, equal_var=False)
        rows.append((c, _fmt_mean_sd(a), _fmt_mean_sd(b), f"{p:.3f}"))
    for c in categorical:
        a, b = df[c].values[g0.index], df[c].values[g1.index]
        # 以 0 为参考水平做 χ²
        ct = pd.crosstab(df[group], df[c])
        chi2, p, _, _ = stats.chi2_contingency(ct)
        rate0 = f"{(a == 1).mean()*100:.1f}%"
        rate1 = f"{(b == 1).mean()*100:.1f}%"
        rows.append((c, rate0, rate1, f"{p:.3f}"))
    return rows


def main():
    banner("ex01 描述性统计与规范三线表")
    df = make_clinical_cohort(n=600, seed=42)
    hr(f"合成队列样本量 N = {len(df)}")

    continuous = ["age", "bmi", "sbp", "egfr", "proteinuria"]
    categorical = ["gender"]
    rows = build_table1(df, group="stage", continuous=continuous, categorical=categorical)

    # 打印 Markdown 三线表
    print("\n表 1. 基线特征（按预后分组）")
    print("| 变量 | 预后好 (n=%) | 预后差 (n=%) | p 值 |")
    print("|------|------------|------------|------|")
    n0 = int((df["stage"] == 0).sum())
    n1 = int((df["stage"] == 1).sum())
    print(f"| **样本量** | {n0} | {n1} | — |")
    for name, v0, v1, p in rows:
        print(f"| {name} | {v0} | {v1} | {p} |")

    # 保存为 CSV 便于复用
    tbl = pd.DataFrame(rows, columns=["variable", "group0", "group1", "p_value"])
    tbl.to_csv(OUT / "table1.csv", index=False)
    hr("已将 Table 1 保存到 output/table1.csv")
    banner("完成")


if __name__ == "__main__":
    main()
