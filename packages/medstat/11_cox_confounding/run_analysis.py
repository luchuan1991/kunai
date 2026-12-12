#!/usr/bin/env python3
"""Cox 比例风险回归逐步控制混杂 — 使用真实临床数据。

对生存结局（duration=TTS, event=label），以 Exp_VD 为暴露变量，依次拟合：
  Model1（粗 HR，仅暴露）
  Model2（暴露 + 前一半协变量）
  Model3（校正 HR，暴露 + 全部协变量）
输出各模型暴露变量的 HR、95% CI 与 p 值对比表。

数据：E:/kunai/data/clinical/survival_data.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from cox_confounding import (
    fit_all,
    fmt_hr,
    fmt_pvalue,
    load_data,
    save_table,
)
from cox_confounding.config import TABLE_OUTPUT


def main():
    print("=" * 64)
    print("Cox 比例风险回归逐步控制混杂 (Cox Confounding)")
    print("=" * 64)

    df = load_data()
    print(f"数据维度: {df.shape}")
    print(f"列: {list(df.columns)}")

    duration = "TTS"
    event = "label"
    exposure = "Exp_VD"
    covariates = ["Cov_Age", "Cov_Gen", "Cov_Smk", "Cov_Alc", "Cov_HBP", "Cov_CVD"]

    result = fit_all(df, duration=duration, event=event,
                     exposure=exposure, covariates=covariates)

    print("\n暴露变量 Exp_VD 的逐步校正 HR:")
    print("-" * 64)
    for _, row in result.iterrows():
        print(f"[{row['model']}] HR = {fmt_hr(row['HR'], row['ci_lower'], row['ci_upper'])}, "
              f"p = {fmt_pvalue(row['p'])}")
        print(f"            校正协变量: {row['adjusted_covariates']}")

    out_path = str(TABLE_OUTPUT / "cox_confounding.csv")
    save_table(result, out_path)
    print("\n" + "=" * 64)
    print(f"分析完成。对比表已保存至: {out_path}")
    print("=" * 64)


if __name__ == "__main__":
    main()
