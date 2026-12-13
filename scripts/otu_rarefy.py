# -*- coding: utf-8 -*-
"""
OTU 丰度表抽平（rarefaction）—— 等价实现生信平台「微生物生信 > OTU抽平」

平台逻辑：将所有样本随机重抽样至统一数据量 = 各样本中最小序列数。

两种实现（对应平台抽平方法下拉框）：
  vegan    : vegan::rrarefy —— 严格随机无放回抽样（多元超几何分布），
             保留全部 OTU 行（含抽平后全零的行）
  phyloseq : phyloseq::rarefy_even_depth —— 内部同样调用 vegan 抽样，
             但会 prune 掉抽平后计数全为 0 的 OTU（增加 otu_table 的处理）

抽样数学：从某样本的 N 条 reads 中无放回抽 n 条，各 OTU 的抽中数服从
多元超几何分布。等价于逐条 sample()，但用顺序超几何抽样实现，避免
对 10^8 量级 reads 做物理重排。
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "data/microbiome/OTU抽平.xlsx"
OUT = Path(r"D:\kunai\data\OTU抽平_output")
SEED = 20261123


def load_otu(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=0)
    df = df.dropna(how="all")
    df = df[df.iloc[:, 0].notna()].reset_index(drop=True)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "OTU"})
    df["OTU"] = df["OTU"].astype(str).str.strip()
    df = df.drop_duplicates(subset="OTU", keep="first")
    mat = df.set_index("OTU").apply(pd.to_numeric, errors="coerce").fillna(0.0)
    mat = mat.round().astype(np.int64)          # 计数必须为整数
    assert (mat.values >= 0).all()
    return mat


def rarefy_column(counts: np.ndarray, depth: int, rng: np.random.Generator) -> np.ndarray:
    """对单个样本的计数向量做无放回随机抽样至 depth（多元超几何）。"""
    total = int(counts.sum())
    if total <= depth:
        return counts.copy()
    out = np.zeros_like(counts)
    need = depth
    pool = total
    nz = np.flatnonzero(counts)
    # 按丰度从大到小抽，减少循环尾部的小类别数量（分布等价）
    nz = nz[np.argsort(-counts[nz])]
    for i in nz:
        if need == 0:
            break
        c = int(counts[i])
        if c >= pool:                            # 最后一类兜底
            out[i] = need
            need = 0
            pool -= c
            break
        x = int(rng.hypergeometric(c, pool - c, need))
        out[i] = x
        need -= x
        pool -= c
    assert need == 0, "抽样未完成"
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mat = load_otu(SRC)
    depth_before = mat.sum(axis=0).astype(np.int64)
    target = int(depth_before.min())
    rng = np.random.default_rng(SEED)

    sampled = {}
    for s in mat.columns:
        sampled[s] = rarefy_column(mat[s].to_numpy(), target, rng)
    rare = pd.DataFrame(sampled, index=mat.index)
    depth_after = rare.sum(axis=0).astype(np.int64)
    assert (depth_after == target).all(), "抽平后深度不一致"

    # ---- vegan 结果：保留全部行 ----
    vegan_tbl = rare.copy()
    # ---- phyloseq 结果：剔除抽平后全零的 OTU ----
    nonzero = vegan_tbl.sum(axis=1) > 0
    phy_tbl = vegan_tbl.loc[nonzero]

    # ---- 前后一致性诊断 ----
    rel_before = mat.div(depth_before, axis=1)
    rel_after = rare.div(depth_after, axis=1)
    diag_rows = []
    for s in mat.columns:
        a, b = rel_before[s].to_numpy(), rel_after[s].to_numpy()
        m = (a > 0) | (b > 0)
        rho = pd.Series(a[m]).corr(pd.Series(b[m]), method="spearman")
        diag_rows.append({
            "sample": s,
            "depth_before": int(depth_before[s]),
            "depth_after": int(depth_after[s]),
            "reads_lost_pct": round((1 - depth_after[s] / depth_before[s]) * 100, 2),
            "otu_detected_before": int((mat[s] > 0).sum()),
            "otu_detected_after": int((rare[s] > 0).sum()),
            "otu_lost": int((mat[s] > 0).sum() - (rare[s] > 0).sum()),
            "spearman_rho": round(float(rho), 5),
        })
    diag = pd.DataFrame(diag_rows).sort_values("depth_before", ascending=False)

    summary = pd.DataFrame({
        "指标": [
            "样本数", "OTU 数（输入）", "抽平目标深度（最小样本序列数）", "抽平方法",
            "随机种子", "抽平前总 reads", "抽平后总 reads", "总 reads 损失率",
            "平均单样本损失率", "损失最大样本", "损失最小样本",
            "vegan 输出 OTU 数", "phyloseq 输出 OTU 数", "phyloseq 剔除的 OTU 数",
            "抽平后仍检出的 OTU（任一样本 >0）", "抽平后全部丢失的 OTU",
            "OTU 丰度结构保真度（Spearman ρ 均值）", "最低 ρ",
            "抽平后深度标准差",
        ],
        "数值": [
            mat.shape[1], mat.shape[0], target, "vegan + phyloseq 两版",
            SEED, int(depth_before.sum()), int(depth_after.sum()),
            f"{(1 - depth_after.sum() / depth_before.sum()) * 100:.2f}%",
            f"{diag.reads_lost_pct.mean():.2f}%",
            f"{diag.iloc[0]['sample']} ({diag.iloc[0]['reads_lost_pct']:.1f}%)",
            f"{diag.iloc[-1]['sample']} ({diag.iloc[-1]['reads_lost_pct']:.1f}%)",
            int(vegan_tbl.shape[0]), int(phy_tbl.shape[0]), int((~nonzero).sum()),
            int(nonzero.sum()), int((~nonzero).sum()),
            round(float(diag.spearman_rho.mean()), 5), round(float(diag.spearman_rho.min()), 5),
            int(depth_after.std()),
        ],
    })

    # ---- 导出 ----
    with pd.ExcelWriter(OUT / "OTU_rarefy_result.xlsx", engine="openpyxl") as w:
        summary.to_excel(w, sheet_name="summary", index=False)
        diag.to_excel(w, sheet_name="sample_diagnosis", index=False)
        vegan_tbl.reset_index().to_excel(w, sheet_name="rarefied_vegan", index=False)
        phy_tbl.reset_index().to_excel(w, sheet_name="rarefied_phyloseq", index=False)
        (rare.div(depth_after, axis=1) * 100).round(4).reset_index().to_excel(
            w, sheet_name="relative_pct", index=False)

    vegan_tbl.reset_index().to_csv(OUT / "OTU_rarefied_vegan.txt", sep="\t", index=False)
    phy_tbl.reset_index().to_csv(OUT / "OTU_rarefied_phyloseq.txt", sep="\t", index=False)
    diag.to_csv(OUT / "sample_diagnosis.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(OUT / "rarefy_summary.csv", index=False, encoding="utf-8-sig")

    print(summary.to_string(index=False))
    print()
    print(diag.to_string(index=False))
    print("\n输出目录:", OUT)


if __name__ == "__main__":
    main()
