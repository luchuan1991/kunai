"""影像组学 ↔ 生物机制关联（radiogenomics bridging）。

对应《影像组学+生物机制深度研究指南》第二、三篇的做法：影像特征本身没有意义，
要能落到一个可解释的生物学过程上。这里做三件事，都是能直接算的：

    1) 影像特征 × 基因表达 的关联扫描（Spearman + BH-FDR），回答「哪个影像特征和哪些基因一起动」；
    2) 机制评分（把基因按通路打分，ssGSEA 的简化版：基因集内 z 均值），
       再看影像特征与这些机制轴的关联 —— 把「基因列表」压成「生物学过程」；
    3) 若给了二分类结局，顺带给出每个影像特征的单因素 AUC 与各机制轴的组间差异。

刻意的边界：
    · 关联不是机制。FDR 显著只说明「一起变」，因果要靠干预实验或孟德尔随机化；
    · 样本量小的时候相关系数极不稳定，n<40 只输出提示不输出结论；
    · 内置基因集是常用 marker 的示例（教科书级），正式分析应换成 MSigDB Hallmark / GO / KEGG。
"""
from __future__ import annotations

import csv
import io
import math

import numpy as np

MAX_SAMPLES = 800
MAX_FEATURES = 400
MAX_GENES = 5000
EPS = 1e-12

# 常用机制基因集：教科书中反复出现的 marker，用作「机制轴」的代理。
# 正式研究请替换成 MSigDB Hallmark / GO-BP / KEGG 的官方基因集并注明版本。
GENE_SETS: dict[str, list[str]] = {
    "细胞增殖": ["MKI67", "PCNA", "CCNB1", "CDK1", "TOP2A", "BUB1", "CCNA2", "AURKA",
             "AURKB", "PLK1", "TYMS", "RRM2", "UBE2C", "BIRC5", "CENPF"],
    "上皮-间质转化": ["VIM", "CDH2", "FN1", "SNAI1", "SNAI2", "TWIST1", "ZEB1", "ZEB2",
                "TGFB1", "COL1A1", "COL3A1", "SPARC", "ITGB1", "MMP2", "MMP9"],
    "缺氧": ["HIF1A", "VEGFA", "CA9", "LDHA", "PGK1", "SLC2A1", "PDK1", "BNIP3",
           "NDRG1", "ANGPTL4", "ADM", "EGLN1"],
    "干扰素应答": ["STAT1", "IRF1", "IRF9", "ISG15", "MX1", "MX2", "OAS1", "IFIT1",
              "IFIT3", "CXCL9", "CXCL10", "GBP1"],
    "T 细胞炎症": ["CD3D", "CD3E", "CD8A", "GZMA", "GZMB", "PRF1", "IFNG", "CXCL13",
              "CD274", "PDCD1", "LAG3", "HAVCR2"],
    "髓系免疫抑制": ["CD68", "CD163", "CSF1R", "ITGAM", "S100A8", "S100A9", "ARG1",
               "CCL2", "IL10", "FCGR3A"],
    "血管生成": ["VEGFA", "KDR", "FLT1", "ANGPT2", "PECAM1", "VWF", "CDH5", "ENG", "ESM1"],
    "DNA 修复": ["BRCA1", "RAD51", "ATM", "CHEK1", "CHEK2", "PARP1", "MCM2", "MCM4",
              "RFC4", "PCNA"],
}


# ---------------------------------------------------------------- 基础件

def _zscore(X: np.ndarray) -> np.ndarray:
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd < EPS] = 1.0
    return (X - mu) / sd


def _rank(A: np.ndarray) -> np.ndarray:
    """按列取秩（Spearman 用），并列取平均秩。"""
    n = A.shape[0]
    out = np.empty_like(A, dtype=float)
    for j in range(A.shape[1]):
        col = A[:, j]
        order = np.argsort(col, kind="mergesort")
        ranks = np.empty(n, dtype=float)
        ranks[order] = np.arange(1, n + 1, dtype=float)
        s = col[order]
        i = 0
        while i < n:
            k = i
            while k + 1 < n and abs(s[k + 1] - s[i]) < 1e-12:
                k += 1
            if k > i:
                ranks[order[i:k + 1]] = (i + 1 + k + 1) / 2.0
            i = k + 1
        out[:, j] = ranks
    return out


def _spearman(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """A、B 都是标准化过的秩矩阵时，等价于 Pearson。返回 |A|×|B| 的相关系数矩阵。"""
    n = A.shape[0]
    return (A.T @ B) / n


def _bh(p: np.ndarray) -> np.ndarray:
    """Benjamini–Hochberg 校正。"""
    p = np.asarray(p, dtype=float).ravel()
    n = p.size
    order = np.argsort(p)
    ranked = p[order] * n / (np.arange(n) + 1.0)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n, dtype=float)
    out[order] = np.clip(ranked, 0, 1)
    return out


def _p_from_r(r: np.ndarray, n: int) -> np.ndarray:
    """相关系数 → 双侧 p（Fisher z 近似）。n 小的时候偏乐观，页面上有提示。"""
    z = np.arctanh(np.clip(np.abs(r), 0, 0.999999)) * math.sqrt(max(n - 3, 1))
    # 双侧 p = erfc(|z|/√2)。必须用 erfc 而不是 1-erf：
    # |z|>5.9 时 erf 在 float64 下已经饱和成 1，1-erf 直接得 0，
    # 结果是一个强相关被判成 p=0、q=0（页面上显示 <1e-300），既失真又难看。
    erfc = np.frompyfunc(math.erfc, 1, 1)
    return erfc(z / math.sqrt(2.0)).astype(float)


def _fmt(v: float) -> str:
    """p/q 一律按字符串给：1e-300 这种值转 float 会显示成 0，容易让人以为没算。"""
    v = float(v)
    if v == 0:
        return "<1e-300"
    return f"{v:.3g}" if v >= 1e-4 else f"{v:.1e}"


def _auc(y: np.ndarray, score: np.ndarray) -> float:
    order = np.argsort(score)
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1, dtype=float)
    pos = y == 1
    n1, n0 = int(pos.sum()), int((~pos).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    return float((ranks[pos].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


# ---------------------------------------------------------------- 输入

def parse_matrix(text: str, name: str, min_rows: int = 10) -> dict:
    """首行表头、第一列样本 ID；逗号或制表符分隔。缺值用列中位数补。"""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError(f"{name} 是空的")
    head = raw.splitlines()[0]
    delim = "\t" if head.count("\t") > head.count(",") else ","
    rows = [r for r in csv.reader(io.StringIO(raw), delimiter=delim) if any(str(x).strip() for x in r)]
    if len(rows) < min_rows + 1:
        raise ValueError(f"{name} 至少需要 {min_rows} 个样本（现在 {max(0, len(rows) - 1)} 个）")
    header = [str(x).strip() for x in rows[0]]
    ids, data = [], []
    for r in rows[1:]:
        if not r:
            continue
        ids.append(str(r[0]).strip())
        vals = []
        for x in r[1:]:
            try:
                vals.append(float(x))
            except (TypeError, ValueError):
                vals.append(np.nan)
        data.append(vals)
    M = np.array(data, dtype=float)
    col_ok = ~np.all(np.isnan(M), axis=0)
    M = M[:, col_ok]
    if M.shape[1] == 0:
        raise ValueError(f"{name} 没有数值列")
    med = np.nanmedian(M, axis=0)
    idx = np.where(np.isnan(M))
    M[idx] = np.take(med, idx[1])
    names = [header[i + 1] for i in range(len(header) - 1)]
    names = [nm for nm, ok in zip(names, col_ok) if ok]
    return {"name": name, "ids": ids, "X": M, "names": names}


def _align(rad: dict, expr: dict):
    common = set(rad["ids"]) & set(expr["ids"])
    if len(common) < 20:
        raise ValueError(f"两组数据共有样本只有 {len(common)} 个，至少需要 20 个（影像与表达谱必须是同一批人）")
    order = [s for s in rad["ids"] if s in common]
    rpos = {s: i for i, s in enumerate(rad["ids"])}
    epos = {s: i for i, s in enumerate(expr["ids"])}
    R = rad["X"][[rpos[s] for s in order], :]
    E = expr["X"][[epos[s] for s in order], :]
    return order, R, E


def demo(n: int = 120, seed: int = 11) -> dict:
    """示例：60 个影像特征 + 800 个基因，其中「增殖」这条轴同时驱动 3 个影像特征与一批基因。

    这样跑出来的关联是**有真值可对照**的：那 3 个影像特征应当富集到「细胞增殖」。
    """
    rng = np.random.default_rng(seed)
    nfeat, ngene = 60, 800
    prolif = rng.normal(0, 1, n)
    hypoxia = rng.normal(0, 1, n)

    R = rng.normal(0, 1, size=(n, nfeat))
    R[:, :3] += 1.1 * prolif[:, None]          # 前 3 个影像特征吃增殖信号
    R[:, 3:6] += 1.0 * hypoxia[:, None]

    genes = sorted({g for v in GENE_SETS.values() for g in v})
    E = rng.normal(0, 1, size=(n, len(genes) + 200))
    names = genes + [f"GENE{i:04d}" for i in range(200)]
    gi = {g: i for i, g in enumerate(names)}
    for g in GENE_SETS["细胞增殖"]:
        E[:, gi[g]] += 0.9 * prolif
    for g in GENE_SETS["缺氧"]:
        E[:, gi[g]] += 0.8 * hypoxia

    rids = [f"P{i + 1:03d}" for i in range(n)]
    rad_lines = ["ID," + ",".join(f"shape_{i + 1}" for i in range(nfeat))]
    for i in range(n):
        rad_lines.append(rids[i] + "," + ",".join(f"{v:.3f}" for v in R[i]))
    exp_lines = ["ID," + ",".join(names)]
    for i in range(n):
        exp_lines.append(rids[i] + "," + ",".join(f"{v:.3f}" for v in E[i]))
    return {"rad_csv": "\n".join(rad_lines), "expr_csv": "\n".join(exp_lines),
            "truth": "shape_1..shape_3 与「细胞增殖」相关；shape_4..shape_6 与「缺氧」相关"}


# ---------------------------------------------------------------- 主流程

def run(payload: dict) -> dict:
    if payload.get("demo"):
        d = demo()
        rad = parse_matrix(d["rad_csv"], "影像特征", 20)
        expr = parse_matrix(d["expr_csv"], "表达谱", 20)
        truth = d["truth"]
    else:
        rad = parse_matrix(payload.get("rad_csv", ""), "影像特征", 20)
        expr = parse_matrix(payload.get("expr_csv", ""), "表达谱", 20)
        truth = None

    ids, R, E = _align(rad, expr)
    n = len(ids)
    if n < 40:
        notes_prefix = [f"当前只有 {n} 例：相关系数极不稳定，下面的 FDR 结果只能当探索，不要写进结论。"]
    else:
        notes_prefix = []

    top_rad = int(payload.get("top_rad") or 40)
    top_gene = int(payload.get("top_gene") or 2000)
    q_cut = float(payload.get("q") or 0.05)

    def take_variable(M: np.ndarray, k: int):
        v = M.var(axis=0)
        keep = np.argsort(-v)[:min(k, M.shape[1])]
        return M[:, keep], keep

    Rk, ridx = take_variable(R, min(top_rad, MAX_FEATURES))
    Ek, eidx = take_variable(E, min(top_gene, MAX_GENES))
    Rn = _zscore(_rank(Rk))
    En = _zscore(_rank(Ek))
    rho = _spearman(Rn, En)
    p = _p_from_r(rho, n)
    q = _bh(p).reshape(rho.shape)

    sig_mask = q < q_cut
    n_sig = int(sig_mask.sum())
    flat = np.dstack(np.unravel_index(np.argsort(-np.abs(rho).ravel()), rho.shape))[0]
    top_pairs = []
    for (i, j) in flat[:200]:
        top_pairs.append({"feature": rad["names"][ridx[i]], "gene": expr["names"][eidx[j]],
                          "rho": round(float(rho[i, j]), 4),
                          "p": _fmt(p[i, j]), "q": _fmt(q[i, j]),
                          "sig": bool(sig_mask[i, j])})
        if len(top_pairs) >= 25:
            break

    # 机制评分：基因集内 z 均值（ssGSEA 简化版）
    gene_pos = {g: k for k, g in enumerate(expr["names"])}
    mech_names, mech_cols, coverage = [], [], []
    for set_name, genes in GENE_SETS.items():
        hit = [gene_pos[g] for g in genes if g in gene_pos]
        coverage.append({"set": set_name, "hit": len(hit), "total": len(genes)})
        if len(hit) < 3:
            continue
        Z = _zscore(E[:, hit])
        mech_names.append(set_name)
        mech_cols.append(Z.mean(axis=1))
    if not mech_names:
        raise ValueError("表达谱里几乎没有基因集覆盖的基因：检查基因命名（Symbol / Ensembl / 大小写）")

    Msc = np.column_stack(mech_cols)
    Mn = _zscore(_rank(Msc))
    rho_m = _spearman(Rn, Mn)
    p_m = _p_from_r(rho_m, n)
    q_m = _bh(p_m).reshape(rho_m.shape)

    axes = []
    for i in range(len(ridx)):
        for j in range(len(mech_names)):
            axes.append({"feature": rad["names"][ridx[i]], "axis": mech_names[j],
                         "rho": round(float(rho_m[i, j]), 4),
                         "q": _fmt(q_m[i, j])})
    axes.sort(key=lambda x: -abs(x["rho"]))
    axes = axes[:20]

    result = {
        "ok": True, "n": n, "n_rad": int(R.shape[1]), "n_gene": int(E.shape[1]),
        "used_rad": len(ridx), "used_gene": len(eidx),
        "tested": int(rho.size), "significant": n_sig,
        "sig_pct": round(100.0 * n_sig / rho.size, 2),
        "top_pairs": top_pairs, "axes": axes, "mechanisms": mech_names,
        "coverage": coverage, "truth": truth, "q_cut": q_cut,
        "notes": [],
    }

    notes = list(notes_prefix)
    if n_sig == 0:
        notes.append(f"在 q<{q_cut} 下一个显著关联都没有：可能是数据结构上确实无关，"
                     "也可能是特征/基因筛得太多或样本太少 —— 别急着解释成「没有机制」。")
    else:
        top_feat = top_pairs[0]["feature"] if top_pairs else ""
        notes.append(f"{result['tested']} 对检验里 {n_sig} 对通过 FDR（{result['sig_pct']}%）；"
                     f"最强的一对是 {top_feat} 与 {top_pairs[0]['gene']}（ρ={top_pairs[0]['rho']}）。")
    if axes:
        a0 = axes[0]
        notes.append(f"机制轴上最强的是 {a0['feature']} ↔ {a0['axis']}（ρ={a0['rho']}，q={a0['q']}）。"
                     "这条才是能写进「生物学解释」的那一句，但它是相关，不是因果。")

    # 可选：二分类结局 → 单因素 AUC + 机制轴组间差异
    labels = payload.get("labels")
    if labels is not None:
        y = np.array([float(x) for x in (labels if not isinstance(labels, str)
                                         else [t for t in labels.replace(",", " ").split() if t])])
        if len(y) != n:
            raise ValueError(f"标签数（{len(y)}）与对齐后的样本数（{n}）不一致")
        if not set(np.unique(y)).issubset({0.0, 1.0}):
            raise ValueError("结局标签只支持 0/1")
        aucs = []
        for i in range(len(ridx)):
            aucs.append({"feature": rad["names"][ridx[i]], "auc": round(_auc(y, Rk[:, i]), 4)})
        aucs.sort(key=lambda x: -abs(x["auc"] - 0.5))
        groups = []
        for j, nm in enumerate(mech_names):
            m1, m0 = Msc[y == 1, j], Msc[y == 0, j]
            sd = math.sqrt((m1.var(ddof=1) + m0.var(ddof=1)) / 2) or 1.0
            groups.append({"axis": nm, "mean_pos": round(float(m1.mean()), 3),
                           "mean_neg": round(float(m0.mean()), 3),
                           "smd": round(float((m1.mean() - m0.mean()) / sd), 3)})
        groups.sort(key=lambda x: -abs(x["smd"]))
        result["outcome"] = {"n_pos": int((y == 1).sum()), "n_neg": int((y == 0).sum()),
                             "top_auc": aucs[:10], "mechanism_diff": groups}

    result["notes"] = notes
    result["caveat"] = ("影像特征与基因表达的相关性只说明「同时变化」；"
                        "要谈机制还需要干预实验、空间转录组或孟德尔随机化来支撑。"
                        "另：FDR 是控制错误发现比例，不是保证每条都真。")
    return result
