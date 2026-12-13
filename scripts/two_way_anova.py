# -*- coding: utf-8 -*-
"""双因素方差分析（Two-way ANOVA）离线表格输出

复现平台卡片：前两列为分组自变量，第三列为因变量。
同时给「含交互」与「无交互」两张 ANOVA 表，以及各单元描述统计。

口径：固定效应 OLS + Type II 平方和（statsmodels anova_lm typ=2）；
平衡设计下 Type I / II / III 的主效应与交互项平方和一致。
F 检验 p 值为右尾 F 分布；显著性标记 p<0.001 ****, <0.01 **, <0.05 *, 否则 ns。

输出：
    output/双因素方差分析/双因素方差分析.xlsx（3 个工作表）
    output/双因素方差分析/双因素方差分析_含交互.csv
    output/双因素方差分析/双因素方差分析_无交互.csv
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/双因素方差分析.xlsx"
OUT_DIR = Path(r"D:/kunai/output/双因素方差分析")

MODELS = {
    "含交互": "Value ~ C(Group) * C(Time)",
    "无交互": "Value ~ C(Group) + C(Time)",
}
LABELS = {
    "C(Group)": "Group（组别）",
    "C(Time)": "Time（时间）",
    "C(Group):C(Time)": "Group × Time（交互）",
    "Residual": "残差 / Residual",
}


def stars(p: float) -> str:
    if not pd.notna(p):
        return ""
    if p < 0.001:
        return "****"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def anova_table(df: pd.DataFrame, formula: str, label: str) -> tuple[pd.DataFrame, float]:
    model = smf.ols(formula, data=df).fit()
    a = sm.stats.anova_lm(model, typ=2).reset_index()
    # anova_lm 的列顺序是 sum_sq, df, F, PR(>F)，别按 df 在前来命名
    a.columns = ["term", "sum_sq", "df", "F", "p"]
    a["df"] = a["df"].astype(int)
    a["source"] = a["term"].map(lambda t: LABELS.get(t, t))
    a["mean_sq"] = a["sum_sq"] / a["df"]
    a["eta2"] = a["sum_sq"] / a["sum_sq"].sum()
    a["sig"] = a["p"].map(stars)

    rows = []
    for _, r in a.iterrows():
        rows.append({
            "变异来源": r["source"],
            "df": int(r["df"]),
            "SS 平方和": round(float(r["sum_sq"]), 4),
            "MS 均方": round(float(r["mean_sq"]), 4),
            "F": "" if pd.isna(r["F"]) else round(float(r["F"]), 4),
            "P 值": "" if pd.isna(r["p"]) else float(f"{r['p']:.6g}"),
            "显著性": r["sig"],
            "η²": round(float(r["eta2"]), 4),
        })
    out = pd.DataFrame(rows)
    return out, float(model.rsquared)


def main() -> None:
    raw = pd.read_excel(DATA_FILE)
    raw.columns = ["Group", "Time", "Value"]
    df = raw.dropna(subset=["Group", "Time", "Value"]).copy()
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    df = df.dropna(subset=["Value"])
    n_a, n_b = df["Group"].nunique(), df["Time"].nunique()
    print(f"数据 {len(df)} 行；Group {n_a} 水平 × Time {n_b} 水平")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tables, r2s = {}, {}
    for label, formula in MODELS.items():
        t, r2 = anova_table(df, formula, label)
        tables[label], r2s[label] = t, r2
        csv = OUT_DIR / f"双因素方差分析_{label}.csv"
        t.to_csv(csv, index=False, encoding="utf-8-sig")
        print(f"\n=== {label}（R²={r2:.4f}）===")
        print(t.to_string(index=False))
        print(f"-> {csv.name}  {os.path.getsize(csv) / 1024:.1f} KB")

    desc = (df.groupby(["Group", "Time"])["Value"]
            .agg(n="count", mean="mean", sd="std")
            .reset_index().round(4))

    xlsx = OUT_DIR / "双因素方差分析.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        for label, t in tables.items():
            meta = pd.DataFrame({"模型": [f"{label}（R²={r2s[label]:.4f}）"]})
            meta.to_excel(w, sheet_name=label, index=False, startrow=0)
            t.to_excel(w, sheet_name=label, index=False, startrow=2)
        desc.to_excel(w, sheet_name="描述统计", index=False)
    print(f"\n-> {xlsx.name}  {os.path.getsize(xlsx) / 1024:.1f} KB")


if __name__ == "__main__":
    main()
