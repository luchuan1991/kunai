# -*- coding: utf-8 -*-
"""
OTU 筛选（对应生信平台「微生物生信 > OTU筛选」工具的等价实现）

规则（与平台参数一致）:
  1) 剔除 平均相对丰度 < MIN_MEAN_REL 的 OTU（默认 0.0001，即 0.01%）
  2) 剔除 出现样本数 < MIN_OCC_RATIO * 样本总数 的 OTU（默认 0.2，即 1/5）

平均相对丰度定义: 各样本内先做相对丰度归一化，再对样本取算术平均
                 （避免测序深度差异引入虚假相关性）

输出:
  out/OTU_filter_result.xlsx   —— counts / relative_abundance / summary / removed 四表
  out/OTU_filtered_counts.txt  —— 制表符分隔，可直接粘贴回平台
  out/OTU_filter_summary.csv   —— 筛选统计
"""
from pathlib import Path
import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "data/microbiome/OTU筛选.xlsx"
OUT = Path(r"D:\kunai\data\OTU筛选_output")
MIN_MEAN_REL = 1e-4      # 0.01%
MIN_OCC_RATIO = 0.2      # 1/5


def load_otu(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=0)
    df = df.dropna(how="all")
    df = df[df.iloc[:, 0].notna()].reset_index(drop=True)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "OTU"})
    df["OTU"] = df["OTU"].astype(str).str.strip()
    df = df.drop_duplicates(subset="OTU", keep="first")
    mat = df.set_index("OTU")
    mat = mat.apply(pd.to_numeric, errors="coerce").fillna(0.0)
    assert (mat.values >= 0).all(), "存在负丰度值"
    return mat


def filter_otu(mat: pd.DataFrame, min_mean_rel: float, min_occ_ratio: float):
    n_sample = mat.shape[1]
    lib = mat.sum(axis=0)
    rel = mat.div(lib, axis=1)
    mean_rel = rel.mean(axis=1)
    max_rel = rel.max(axis=1)
    n_present = (mat > 0).sum(axis=1)
    min_occ = min_occ_ratio * n_sample

    pass_ab = mean_rel >= min_mean_rel
    pass_occ = n_present >= min_occ
    keep = pass_ab & pass_occ

    tbl = pd.DataFrame({
        "OTU": mat.index,
        "total_counts": mat.sum(axis=1).astype(np.int64).values,
        "mean_rel_abund": mean_rel.values,
        "mean_rel_abund_pct": mean_rel.values * 100,
        "max_rel_abund": max_rel.values,
        "n_present": n_present.values,
        "prevalence": n_present.values / n_sample,
        "pass_abundance": pass_ab.values,
        "pass_prevalence": pass_occ.values,
        "keep": keep.values,
    }).sort_values("total_counts", ascending=False).reset_index(drop=True)

    tbl["drop_reason"] = np.select(
        [~tbl.pass_abundance & ~tbl.pass_prevalence,
         ~tbl.pass_abundance, ~tbl.pass_prevalence],
        ["丰度与频次均不达标", "仅丰度不达标", "仅频次不达标"], default="保留")
    return tbl, rel, keep


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mat = load_otu(SRC)
    tbl, rel, keep = filter_otu(mat, MIN_MEAN_REL, MIN_OCC_RATIO)

    kept_ids = tbl.loc[tbl.keep, "OTU"].tolist()
    kept_counts = mat.loc[kept_ids]
    kept_rel = rel.loc[kept_ids]

    n_all, n_keep = len(tbl), len(kept_ids)
    reads_all = int(mat.values.sum())
    reads_keep = int(kept_counts.values.sum())
    n_sample = mat.shape[1]

    # —— summary ——
    summary = pd.DataFrame({
        "指标": [
            "样本数", "OTU 总数（去重后）", "平均相对丰度阈值", "出现频次阈值",
            "频次阈值（样本数）", "保留 OTU 数", "剔除 OTU 数", "保留比例",
            "仅有丰度不达标", "仅频次不达标", "两项均不达标",
            "总 reads", "保留 OTU 的 reads", "保留 OTU reads 占比",
            "最小测序深度", "最大测序深度", "深度中位数",
        ],
        "数值": [
            n_sample, n_all, MIN_MEAN_REL, MIN_OCC_RATIO, MIN_OCC_RATIO * n_sample,
            n_keep, n_all - n_keep, f"{n_keep / n_all * 100:.2f}%",
            int((~tbl.pass_abundance & tbl.pass_prevalence).sum()),
            int((tbl.pass_abundance & ~tbl.pass_prevalence).sum()),
            int((~tbl.pass_abundance & ~tbl.pass_prevalence).sum()),
            reads_all, reads_keep, f"{reads_keep / reads_all * 100:.4f}%",
            int(mat.sum(axis=0).min()), int(mat.sum(axis=0).max()),
            int(mat.sum(axis=0).median()),
        ],
    })

    # —— 导出 ——
    lib = mat.sum(axis=0)
    kept_pct = (kept_counts.div(lib, axis=1) * 100).round(4)
    kept_pct.insert(0, "OTU", kept_pct.index)

    with pd.ExcelWriter(OUT / "OTU_filter_result.xlsx", engine="openpyxl") as w:
        summary.to_excel(w, sheet_name="summary", index=False)
        pd.DataFrame({"OTU": kept_ids}).to_excel(w, sheet_name="kept_OTU_list", index=False)
        kept_counts.reset_index().to_excel(w, sheet_name="counts", index=False)
        kept_pct.to_excel(w, sheet_name="relative_abundance_pct", index=False)
        tbl.to_excel(w, sheet_name="all_OTU_stat", index=False)

    kept_counts.reset_index().to_csv(OUT / "OTU_filtered_counts.txt", sep="\t", index=False)
    kept_pct.to_csv(OUT / "OTU_filtered_relative_pct.csv", index=False)
    summary.to_csv(OUT / "OTU_filter_summary.csv", index=False, encoding="utf-8-sig")
    tbl.to_csv(OUT / "all_OTU_stat.csv", index=False, encoding="utf-8-sig")

    print(summary.to_string(index=False))
    print("\n保留 OTU 丰度 top10:")
    print(kept_pct.head(10).to_string())
    print("\n输出目录:", OUT)


if __name__ == "__main__":
    main()
