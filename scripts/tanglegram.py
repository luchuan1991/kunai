# -*- coding: utf-8 -*-
"""
配对连线进化树（tanglegram）
左：Newick 系统发育树（cladogram，叶对齐）
右：基于丰度表的 Bray-Curtis + UPGMA 层次聚类树
中间：同一菌株在两树间的对应连线，按分组着色

两个输入（与平台一致）：
  数据一 Newick（表格 A1 单元格）
  数据二 表格：groups / labels / 丰度列
"""
from __future__ import annotations
from pathlib import Path
import re
import sys
import numpy as np
import pandas as pd
from scipy.spatial.distance import squareform
from scipy.cluster.hierarchy import linkage, leaves_list, cophenet
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from phylo_tree import NewickParser, iter_nodes

OUT = Path(r"D:\kunai\data\配对连线进化树_output")
NW_FILE = Path(__file__).resolve().parents[1] / "data/microbiome/配对连线进化树.xlsx"
TB_FILE = Path(__file__).resolve().parents[1] / "data/microbiome/配对连线进化树 (1).xlsx"
DIST_METHOD = "bray"
LINKAGE_METHOD = "average"


def load_newick(path: Path) -> str:
    raw = str(pd.read_excel(path, header=None).iloc[0, 0])
    s = raw.strip()
    s = re.sub(r":\s*([0-9.eE+-]+)\s*:\s*([0-9.eE+-]+)", r":\1", s)   # 规范重复枝长
    if not s.endswith(";"):
        s += ";"
    return s


def bray_curtis(X: np.ndarray) -> np.ndarray:
    n = X.shape[0]
    D = np.zeros((n, n))
    for i in range(n - 1):
        num = np.abs(X[i] - X[i + 1:]).sum(axis=1)
        den = (X[i] + X[i + 1:]).sum(axis=1)
        d = num / np.where(den == 0, np.nan, den)
        D[i, i + 1:] = d
        D[i + 1:, i] = d
    return np.nan_to_num(D, nan=0.0)


def crossing_count(left_order: list[str], right_order: list[str]) -> tuple[int, int]:
    """把右树顺序映射到左树序号，统计逆序对（即连线交叉数）。"""
    pos = {g: i for i, g in enumerate(left_order)}
    seq = [pos[g] for g in right_order]
    inv = 0
    for i in range(len(seq)):
        for j in range(i + 1, len(seq)):
            if seq[i] > seq[j]:
                inv += 1
    return inv, len(seq) * (len(seq) - 1) // 2


def patristic_matrix(root, leaves) -> np.ndarray:
    """叶间树距离（枝长累加）"""
    def path(n):
        out = []
        while n is not None:
            out.append(n)
            n = n.parent
        return out
    def set_parent(n, par=None, d=0.0):
        n.parent, n.depth = par, d + n.length
        for c in n.children:
            set_parent(c, n, n.depth)
    set_parent(root)
    m = len(leaves)
    P = np.zeros((m, m))
    for i, a in enumerate(leaves):
        pa = path(a)
        ids = {id(x) for x in pa}
        for j, b in enumerate(leaves):
            lca = next(x for x in pa if id(x) in ids and id(x) in {id(y) for y in path(b)})
            P[i, j] = a.depth + b.depth - 2 * lca.depth
    return P


def mantel(P: np.ndarray, D: np.ndarray, n_perm: int = 999, seed: int = 20261123) -> dict:
    from scipy.stats import spearmanr
    iu = np.triu_indices_from(P, k=1)
    r, p = spearmanr(P[iu], D[iu])
    rng = np.random.default_rng(seed)
    cnt = 0
    for _ in range(n_perm):
        perm = rng.permutation(P.shape[0])
        rr, _ = spearmanr(P[iu], D[np.ix_(perm, perm)][iu])
        if rr >= r:
            cnt += 1
    return {"r": float(r), "p": float(p), "p_perm": (cnt + 1) / (n_perm + 1)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    # —— 输入 1：Newick ——
    nw = load_newick(NW_FILE)
    (OUT / "tree_newick.txt").write_text(nw, encoding="utf-8")
    root = NewickParser(nw).parse()
    all_nodes = list(iter_nodes(root))
    leaves = [n for n in all_nodes if not n.children]
    leaf_names = [n.name.strip() for n in leaves]
    for n in leaves:
        n.name = n.name.strip()

    # —— 输入 2：丰度表 ——
    tb = pd.read_excel(TB_FILE)
    tb.columns = [str(c).strip() for c in tb.columns]
    tb = tb.rename(columns={tb.columns[0]: "groups", tb.columns[1]: "labels"})
    tb["labels"] = tb["labels"].astype(str).str.strip()
    tb = tb.set_index("labels")
    groups = tb["groups"].astype(str).str.strip()
    abund = tb.drop(columns=["groups"]).apply(pd.to_numeric, errors="coerce").fillna(0.0)

    # —— 对齐两套标签 ——
    missing_in_table = [x for x in leaf_names if x not in abund.index]
    missing_in_tree = [x for x in abund.index if x not in leaf_names]
    common = [x for x in leaf_names if x in abund.index]
    print(f"叶 {len(leaf_names)} 个 | 表 {len(abund)} 行 | 共有 {len(common)}")
    print("  仅在树中:", missing_in_table or "无")
    print("  仅在表中:", missing_in_tree or "无")

    # —— 左树 patristic 距离 + Mantel 检验 ——
    leaf_objs = [n for n in leaves if n.name in common]
    leaf_objs.sort(key=lambda x: common.index(x.name))
    P = patristic_matrix(root, leaf_objs)
    nearest = []
    for i, nm in enumerate(common):
        row = [(P[i, j], common[j]) for j in range(len(common)) if j != i]
        row.sort()
        nearest.append({"label": nm, "nearest": row[0][1], "patristic": round(row[0][0], 4)})
    nearest_df = pd.DataFrame(nearest)

    # —— 右树：Bray-Curtis + UPGMA ——
    X = abund.loc[common].to_numpy(dtype=float)
    D = bray_curtis(X)
    Z = linkage(squareform(D, checks=False), method=LINKAGE_METHOD)
    coph, _ = cophenet(Z, squareform(D, checks=False))
    right_order = [common[i] for i in leaves_list(Z)]

    # —— 两树一致性指标 ——
    left_order = [n for n in leaf_names if n in common]
    lpos = {g: i for i, g in enumerate(left_order)}
    rpos = {g: i for i, g in enumerate(right_order)}
    rho, pval = spearmanr([lpos[g] for g in left_order], [rpos[g] for g in left_order])
    inv, inv_max = crossing_count(left_order, right_order)

    zero_pairs = [(common[i], common[j], round(float(D[i, j]), 4))
                  for i in range(len(common)) for j in range(i + 1, len(common))
                  if P[i, j] == 0]
    mant_r = mantel(P, D)
    stats = pd.DataFrame({
        "指标": ["菌株数", "共有菌株", "分组数", "距离算法", "聚类算法",
                 "Bray-Curtis 均值", "cophenetic 相关",
                 "叶序 Spearman ρ", "ρ 的 p 值",
                 "连线交叉数", "最大可能交叉数", "交叉率",
                 "patristic 距离最大", "零枝长菌株对", "Mantel Spearman r", "Mantel p（置换）"],
        "数值": [len(leaf_names), len(common), groups.nunique(), DIST_METHOD, LINKAGE_METHOD,
                 round(float(D[np.triu_indices_from(D, k=1)].mean()), 4), round(float(coph), 4),
                 round(float(rho), 4), round(float(pval), 4),
                 inv, inv_max, f"{inv / inv_max * 100:.1f}%",
                 round(float(P.max()), 4), len(zero_pairs), round(mant_r["r"], 4),
                 round(mant_r["p_perm"], 4)],
    })

    pair = pd.DataFrame({
        "label": left_order,
        "group": [groups[g] for g in left_order],
        "pos_left": [i + 1 for i in range(len(left_order))],
        "pos_right": [rpos[g] + 1 for g in left_order],
        "shift": [rpos[g] - lpos[g] for g in left_order],
    })

    with pd.ExcelWriter(OUT / "tanglegram_result.xlsx", engine="openpyxl") as w:
        stats.to_excel(w, sheet_name="summary", index=False)
        pair.to_excel(w, sheet_name="leaf_positions", index=False)
        nearest_df.to_excel(w, sheet_name="nearest_neighbor", index=False)
        pd.DataFrame(zero_pairs, columns=["label_1", "label_2", "bray_curtis"]).to_excel(
            w, sheet_name="zero_patristic_pairs", index=False)
        pd.DataFrame(P, index=common, columns=common).round(6).reset_index().rename(
            columns={"index": "label"}).to_excel(w, sheet_name="patristic", index=False)
        pd.DataFrame(D, index=common, columns=common).round(6).reset_index().rename(
            columns={"index": "label"}).to_excel(w, sheet_name="bray_curtis", index=False)
        pd.DataFrame(Z, columns=["left", "right", "distance", "n_leaves"]).to_excel(
            w, sheet_name="linkage", index=False)

    pair.to_csv(OUT / "leaf_positions.csv", index=False, encoding="utf-8-sig")
    np.save(OUT / "linkage.npy", Z)
    (OUT / "labels_order.json").write_text(
        pd.Series({"left": left_order, "right": right_order}).to_json(), encoding="utf-8")

    print()
    print(stats.to_string(index=False))
    print()
    print(pair.to_string(index=False))
    print("\n左序:", left_order)
    print("右序:", right_order)
    print(f"\nMantel: r={mant_r['r']:.4f} p={mant_r['p']:.4f} p_perm={mant_r['p_perm']:.4f}")
    print("零枝长对:", zero_pairs)
    print("输出:", OUT)


if __name__ == "__main__":
    main()
