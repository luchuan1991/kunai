# -*- coding: utf-8 -*-
"""Fisher 精确检验离线出表

本次用户未附数据文件，按平台卡片截图里的示例列联表：
        阴性  阳性
肺炎      8    16
非肺炎    3    10

可用 --input 传入自己的 xlsx/csv：首行列名、首列行名、其余为计数。
检验口径：R fisher.test / scipy.stats.fisher_exact，双侧 p 值，
超几何分布（r×c 表用固定边际的全部列联表枚举）。

输出：
    output/Fisher精确检验/Fisher精确检验.xlsx
    output/Fisher精确检验/Fisher精确检验.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

OUT_DIR = Path(r"D:/kunai/output/Fisher精确检验")

EXAMPLE = pd.DataFrame(
    [[8, 16], [3, 10]],
    index=["肺炎", "非肺炎"],
    columns=["阴性", "阳性"],
)


def load(path: str | None) -> tuple[pd.DataFrame, str]:
    if not path:
        return EXAMPLE, "平台卡片截图示例（肺炎/非肺炎 × 阴性/阳性）"
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(p, index_col=0)
    else:
        df = pd.read_csv(p, index_col=0)
    df = df.apply(pd.to_numeric, errors="coerce").dropna()
    if df.shape[0] < 2 or df.shape[1] < 2:
        raise SystemExit("列联表至少 2 行 × 2 列")
    if (df.to_numpy() < 0).any() or not np.allclose(df.to_numpy(), np.round(df.to_numpy())):
        raise SystemExit("列联表单元格必须为非负整数计数")
    return df, str(p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", help="可选：自己的列联表 xlsx/csv（首行列名、首列行名）")
    args = ap.parse_args()

    table, source = load(args.input)
    a = table.to_numpy(int)
    nr, nc = a.shape
    or_, p2 = fisher_exact(a, alternative="two-sided")
    p_less = fisher_exact(a, alternative="less")[1] if (nr, nc) == (2, 2) else np.nan
    p_greater = fisher_exact(a, alternative="greater")[1] if (nr, nc) == (2, 2) else np.nan

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result = pd.DataFrame([
        {"项目": "检验方法", "结果": "Fisher's exact test（双侧）"},
        {"项目": "列联表维度", "结果": f"{nr} × {nc}"},
        {"项目": "行水平", "结果": " / ".join(map(str, table.index))},
        {"项目": "列水平", "结果": " / ".join(map(str, table.columns))},
        {"项目": "总样本数 N", "结果": int(a.sum())},
        {"项目": "P 值（双侧）", "结果": float(f"{p2:.8g}")},
        {"项目": "P 值（单侧 less）", "结果": "" if np.isnan(p_less) else float(f"{p_less:.8g}")},
        {"项目": "P 值（单侧 greater）", "结果": "" if np.isnan(p_greater) else float(f"{p_greater:.8g}")},
        {"项目": "优势比 OR（2×2）", "结果": "" if (nr, nc) != (2, 2) else round(float(or_), 4)},
        {"项目": "显著性（α=0.05）", "结果": "显著" if p2 < 0.05 else "不显著"},
    ])
    csv = OUT_DIR / "Fisher精确检验.csv"
    result.to_csv(csv, index=False, encoding="utf-8-sig")
    xlsx = OUT_DIR / "Fisher精确检验.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        result.to_excel(w, sheet_name="检验结果", index=False)
        table.to_excel(w, sheet_name="列联表")
        pd.DataFrame([{"说明": "数据来源", "内容": source},
                      {"说明": "口径", "内容": "超几何分布；R fisher.test / scipy.stats.fisher_exact 双侧 p"},
                      {"说明": "适用条件", "内容": "n<40 或理论频数 T<1 时优于卡方检验"}]).to_excel(
            w, sheet_name="说明", index=False)

    print("列联表：")
    print(table.to_string())
    print(f"\n双侧 P = {p2:.6g}，OR = {or_:.4f}（{nr}×{nc}）")
    print(f"-> {csv.name}, {xlsx.name}")


if __name__ == "__main__":
    main()
