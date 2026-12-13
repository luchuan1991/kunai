# -*- coding: utf-8 -*-
"""
矩形分组进化树（grouped rectangular dendrogram）
等价实现生信平台「微生物生信 > 矩形分组进化树」

输入（与平台一致）：
  1) 丰度表：OTU_id + 各样本列
  2) 分组表：id / group 两列
参数（与平台一致）：
  距离算法 bray（Bray-Curtis），聚类算法 average（UPGMA）
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial.distance import squareform
from scipy.cluster.hierarchy import linkage, leaves_list, cophenet

DATA = Path(__file__).resolve().parents[1] / "data/microbiome/矩形分组进化树.xlsx"
GROUP = Path(__file__).resolve().parents[1] / "data/microbiome/矩形分组进化树 (1).xlsx"
OUT = Path(r"D:\kunai\data\矩形分组进化树_output")

DIST_METHOD = "bray"
LINKAGE_METHOD = "average"
SEED = 20261123


def bray_curtis(X: np.ndarray) -> np.ndarray:
    """Bray-Curtis 相异度：sum|xi-xj| / sum(xi+xj)，X 为 样本 × 特征。"""
    n = X.shape[0]
    D = np.zeros((n, n))
    for i in range(n - 1):
        denom = X[i] + X[i + 1:]
        num = np.abs(X[i] - X[i + 1:]).sum(axis=1)
        d = num / np.where(denom.sum(axis=1) == 0, np.nan, denom.sum(axis=1))
        D[i, i + 1:] = d
        D[i + 1:, i] = d
    return np.nan_to_num(D, nan=0.0)


def permanova_like(D: np.ndarray, labels: np.ndarray, n_perm: int = 999,
                   rng: np.random.Generator | None = None) -> dict:
    """组间/组内距离比 + 置换检验（无需外部依赖的简化 ANOSIM 型统计量）。"""
    rng = rng or np.random.default_rng(SEED)
    iu = np.triu_indices_from(D, k=1)

    def stat(lab):
        same = lab[iu[0]] == lab[iu[1]]
        d = D[iu]
        within = d[same].mean()
        between = d[~same].mean()
        return between / within, within, between

    s0, w0, b0 = stat(labels)
    cnt = 0
    for _ in range(n_perm):
        s, _, _ = stat(rng.permutation(labels))
        if s >= s0:
            cnt += 1
    return {"ratio": s0, "within": w0, "between": b0,
            "p": (cnt + 1) / (n_perm + 1)}


def monophyly(Z: np.ndarray, leaf_labels: np.ndarray, groups: np.ndarray) -> pd.DataFrame:
    """检查每个分组在树上是否为单系（该组所有叶汇聚于一个内部节点）。"""
    n = len(leaf_labels)
    members = {i: {i} for i in range(n)}
    rows = []
    target = {g: set(np.flatnonzero(groups == g)) for g in np.unique(groups)}
    found = {g: False for g in target}
    for k, (a, b, dist, cnt) in enumerate(Z):
        new = members[int(a)] | members[int(b)]
        members[n + k] = new
        for g, s in target.items():
            if not found[g] and s == new:
                found[g] = True
                rows.append({"group": g, "monophyletic": True, "node_size": len(new)})
    for g, s in target.items():
        if not found[g]:
            rows.append({"group": g, "monophyletic": False, "node_size": len(s)})
    return pd.DataFrame(rows).sort_values("group").reset_index(drop=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    dat = pd.read_excel(DATA)
    dat = dat.dropna(how="all")
    dat = dat[dat.iloc[:, 0].notna()].reset_index(drop=True)
    dat.columns = [str(c).strip() for c in dat.columns]
    dat = dat.rename(columns={dat.columns[0]: "OTU"}).drop_duplicates("OTU").set_index("OTU")
    counts = dat.apply(pd.to_numeric, errors="coerce").fillna(0.0).round().astype(np.int64)

    grp = pd.read_excel(GROUP)
    grp.columns = [str(c).strip().lower() for c in grp.columns]
    grp = grp.iloc[:, :2]
    grp.columns = ["id", "group"]
    grp["id"] = grp["id"].astype(str).str.strip()
    grp["group"] = grp["group"].astype(str).str.strip()

    samples = list(counts.columns)
    assert set(samples) == set(grp["id"]), "样本名与分组表不一致"
    gmap = dict(zip(grp["id"], grp["group"]))
    labels = np.array([gmap[s] for s in samples])
    order_groups = sorted(set(labels))

    # 样本 × OTU，相对丰度（Bray-Curtis 对总量不敏感，但仍先转置）
    X = counts.T.to_numpy(dtype=float)
    D = bray_curtis(X)
    assert np.allclose(D, D.T)

    Z = linkage(squareform(D, checks=False), method=LINKAGE_METHOD)
    coph, _ = cophenet(Z, squareform(D, checks=False))

    leaf_order = leaves_list(Z)          # 叶在树上的排列顺序
    ordered_samples = [samples[i] for i in leaf_order]

    # —— 统计 ——
    st = permanova_like(D, labels)
    within_rows = []
    for g in order_groups:
        idx = np.flatnonzero(labels == g)
        sub = D[np.ix_(idx, idx)]
        iu = np.triu_indices_from(sub, k=1)
        within_rows.append({"group": g, "n": len(idx),
                            "mean_within_bray": round(float(sub[iu].mean()), 4)})
    within_df = pd.DataFrame(within_rows)

    mono = monophyly(Z, np.array(samples), labels)
    summary = pd.DataFrame({
        "指标": ["OTU 数", "样本数", "分组数", "每组样本数", "距离算法", "聚类算法",
                 "Bray-Curtis 均值", "Bray-Curtis 范围", "组内平均距离",
                 "组间平均距离", "组间/组内比", "置换检验 p（999 次）",
                 "cophenetic 相关系数", "单系分组数"],
        "数值": [
            counts.shape[0], counts.shape[1], len(order_groups),
            "/".join(str(int((labels == g).sum())) for g in order_groups),
            DIST_METHOD, LINKAGE_METHOD,
            round(float(D[np.triu_indices_from(D, k=1)].mean()), 4),
            f"{D[np.triu_indices_from(D, k=1)].min():.4f} – {D[np.triu_indices_from(D, k=1)].max():.4f}",
            round(st["within"], 4), round(st["between"], 4),
            round(st["ratio"], 3), st["p"],
            round(float(coph), 4), f"{int(mono.monophyletic.sum())}/{len(mono)}",
        ],
    })

    # —— 距离矩阵与导出 ——
    Ddf = pd.DataFrame(D, index=samples, columns=samples).round(6)
    grp_out = pd.DataFrame({"sample": samples, "group": labels,
                            "tree_order": [ordered_samples.index(s) + 1 for s in samples]})

    with pd.ExcelWriter(OUT / "grouped_tree_result.xlsx", engine="openpyxl") as w:
        summary.to_excel(w, sheet_name="summary", index=False)
        within_df.to_excel(w, sheet_name="within_group_distance", index=False)
        mono.to_excel(w, sheet_name="monophyly", index=False)
        grp_out.to_excel(w, sheet_name="sample_group", index=False)
        Ddf.reset_index().rename(columns={"index": "sample"}).to_excel(
            w, sheet_name="bray_curtis", index=False)
        pd.DataFrame(Z, columns=["left", "right", "distance", "n_leaves"]).to_excel(
            w, sheet_name="linkage", index=False)

    Ddf.to_csv(OUT / "bray_curtis_distance.csv")
    np.save(OUT / "linkage.npy", Z)
    grp_out.to_csv(OUT / "sample_group.csv", index=False, encoding="utf-8-sig")
    mono.to_csv(OUT / "monophyly.csv", index=False, encoding="utf-8-sig")

    print(summary.to_string(index=False))
    print()
    print(within_df.to_string(index=False))
    print()
    print(mono.to_string(index=False))
    print("\n叶序:", ordered_samples)
    print("输出:", OUT)


if __name__ == "__main__":
    main()
