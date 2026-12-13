# -*- coding: utf-8 -*-
"""
相对丰度计算 —— 等价实现生信平台「微生物生信 > 相对丰度计算」

公式：某 OTU 在某样本中的相对丰度 = 该 OTU 计数 / 该样本所有 OTU 计数之和
输出保留平台的小数形式（0~1），另附百分比形式与统计校验。
"""
from pathlib import Path
import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "data/microbiome/相对丰度计算.xlsx"
OUT = Path(r"D:\kunai\data\相对丰度计算_output")


def load_counts(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=0)
    df = df.dropna(how="all")
    df = df[df.iloc[:, 0].notna()].reset_index(drop=True)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "OTU"})
    df["OTU"] = df["OTU"].astype(str).str.strip()
    df = df.drop_duplicates(subset="OTU", keep="first")
    mat = df.set_index("OTU").apply(pd.to_numeric, errors="coerce").fillna(0.0)
    assert (mat.values >= 0).all(), "存在负值"
    return mat.round().astype(np.int64)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mat = load_counts(SRC)

    colsum = mat.sum(axis=0).astype(np.int64)
    rel = mat.div(colsum, axis=1)                 # 小数形式（平台输出）
    rel_pct = rel * 100                           # 百分比形式

    # 校验：每列和必须为 1（浮点容差）
    resid = (rel.sum(axis=0) - 1).abs().max()

    # 汇总：Top N 累计贡献 + 检出 OTU 数
    top_rows = []
    for s in mat.columns:
        v = mat[s].sort_values(ascending=False)
        total = int(colsum[s])
        cum = np.cumsum(v.values) / total
        top_rows.append({
            "sample": s,
            "total_counts": total,
            "otu_detected": int((mat[s] > 0).sum()),
            "otu_zero": int((mat[s] == 0).sum()),
            "top1_pct": round(cum[0] * 100, 3),
            "top5_pct": round(cum[4] * 100, 3),
            "top10_pct": round(cum[9] * 100, 3),
            "top20_pct": round(cum[19] * 100, 3),
            "top50_pct": round(cum[49] * 100, 3),
            "shannon": round(float(-(rel[s][rel[s] > 0] * np.log(rel[s][rel[s] > 0])).sum()), 4),
            "simpson": round(float(1 - (rel[s] ** 2).sum()), 4),
            "pielou_evenness": round(
                float(-(rel[s][rel[s] > 0] * np.log(rel[s][rel[s] > 0])).sum()
                      / np.log(int((mat[s] > 0).sum()))), 4),
        })
    summ = pd.DataFrame(top_rows)

    summary = pd.DataFrame({
        "指标": ["OTU 数", "样本数", "样本名", "总 reads", "平均单样本 reads",
                 "最大单样本 reads", "最小单样本 reads", "深度倍数",
                 "每列相对丰度之和（应=1）", "最大绝对误差"],
        "数值": [mat.shape[0], mat.shape[1], ", ".join(mat.columns),
                 int(colsum.sum()), int(colsum.mean()), int(colsum.max()),
                 int(colsum.min()), round(float(colsum.max() / colsum.min()), 2),
                 "1.000000", f"{resid:.2e}"],
    })

    with pd.ExcelWriter(OUT / "relative_abundance_result.xlsx", engine="openpyxl") as w:
        summary.to_excel(w, sheet_name="summary", index=False)
        summ.to_excel(w, sheet_name="sample_stats", index=False)
        rel.reset_index().to_excel(w, sheet_name="relative_abundance", index=False)
        rel_pct.round(6).reset_index().to_excel(w, sheet_name="relative_pct", index=False)
        colsum.rename("total_counts").reset_index().rename(
            columns={"index": "sample"}).to_excel(w, sheet_name="library_size", index=False)

    rel.reset_index().to_csv(OUT / "relative_abundance.txt", sep="\t", index=False)
    rel_pct.round(6).reset_index().to_csv(OUT / "relative_pct.csv", index=False)
    summ.to_csv(OUT / "sample_stats.csv", index=False, encoding="utf-8-sig")

    print(summary.to_string(index=False))
    print()
    print(summ.to_string(index=False))
    print("\n输出目录:", OUT)


if __name__ == "__main__":
    main()
