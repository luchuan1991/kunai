# -*- coding: utf-8 -*-
"""卡方检验离线出表

本次未附数据文件，按平台卡片截图示例：
        阳性  阴性
肺炎      8    12
非肺炎    3    32

可用 --input 传自己的 xlsx/csv（首行列名、首列行名，中间为计数）。
默认给连续性校正卡方（Yates），同时给 Pearson 卡方作对照。

输出：
    output/卡方检验/卡方检验.xlsx
    output/卡方检验/卡方检验.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

OUT_DIR = Path(r"D:/kunai/output/卡方检验")

EXAMPLE = pd.DataFrame(
    [[8, 12], [3, 32]],
    index=["肺炎", "非肺炎"],
    columns=["阳性", "阴性"],
)


def load(path: str | None) -> tuple[pd.DataFrame, str]:
    if not path:
        return EXAMPLE, "平台卡片截图示例（肺炎/非肺炎 × 阳性/阴性）"
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(p, index_col=0)
    else:
        df = pd.read_csv(p, index_col=0)
    df = df.apply(pd.to_numeric, errors="coerce").dropna()
    if df.shape[0] < 2 or df.shape[1] < 2:
        raise SystemExit("列联表至少 2 行 × 2 列")
    if (df.to_numpy() < 0).any() or not np.allclose(df.to_numpy(), np.round(df.to_numpy())):
        raise SystemExit("单元格必须为非负整数计数")
    return df, str(p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", help="可选：自己的列联表 xlsx/csv")
    args = ap.parse_args()

    table, source = load(args.input)
    a = table.to_numpy(int)
    n = int(a.sum())
    corr_chi2, corr_p, dof, exp = chi2_contingency(a, correction=True)
    pear_chi2, pear_p, _, _ = chi2_contingency(a, correction=False)
    min_t = float(exp.min())
    k = min(a.shape)
    cramers_v = float(np.sqrt(pear_chi2 / (n * (k - 1))))

    if n < 40 or min_t < 1:
        advice = "T<1 或 n<40：建议改用 Fisher 精确检验"
    elif min_t < 5:
        advice = "1<T<5 且 n≥40：建议用连续性校正卡方检验"
    else:
        advice = "T≥5 且 n≥40：Pearson 卡方检验适用"

    result = pd.DataFrame([
        {"项目": "检验方法", "结果": "连续性校正卡方检验（Yates）+ Pearson 对照"},
        {"项目": "列联表维度", "结果": f"{a.shape[0]} × {a.shape[1]}"},
        {"项目": "总样本数 N", "结果": n},
        {"项目": "自由度 df", "结果": int(dof)},
        {"项目": "最小理论频数 Tmin", "结果": round(min_t, 4)},
        {"项目": "χ²（连续性校正）", "结果": round(float(corr_chi2), 6)},
        {"项目": "P 值（连续性校正）", "结果": float(f"{corr_p:.8g}")},
        {"项目": "χ²（Pearson）", "结果": round(float(pear_chi2), 6)},
        {"项目": "P 值（Pearson）", "结果": float(f"{pear_p:.8g}")},
        {"项目": "Cramér's V", "结果": round(cramers_v, 4)},
        {"项目": "显著性（α=0.05，校正）", "结果": "显著" if corr_p < 0.05 else "不显著"},
        {"项目": "方法学提示", "结果": advice},
    ])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv = OUT_DIR / "卡方检验.csv"
    result.to_csv(csv, index=False, encoding="utf-8-sig")
    expected = pd.DataFrame(exp, index=[str(x) + "_理论" for x in table.index],
                            columns=table.columns)
    xlsx = OUT_DIR / "卡方检验.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        result.to_excel(w, sheet_name="检验结果", index=False)
        table.to_excel(w, sheet_name="观察频数")
        expected.to_excel(w, sheet_name="理论频数")
        pd.DataFrame([{"说明": "数据来源", "内容": source}]).to_excel(
            w, sheet_name="说明", index=False)

    print("列联表：")
    print(table.to_string())
    print(f"\n校正 χ²={corr_chi2:.4f}, p={corr_p:.6g}; Pearson χ²={pear_chi2:.4f}, p={pear_p:.6g}")
    print("理论频数：", exp.tolist(), "Tmin=", min_t)
    print(advice)
    print(f"-> {csv.name}, {xlsx.name}")


if __name__ == "__main__":
    main()
