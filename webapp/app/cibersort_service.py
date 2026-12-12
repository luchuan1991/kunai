"""CIBERSORT 免疫浸润反卷积（本地实现）。

思路与 Newman 等 2015 一致：给定「基因 × 细胞类型」的签名矩阵 G 和一个 bulk 样本 y，
对每个样本解一个 nu-SVR（线性核，nu=0.25，C=1），取系数作为各细胞类型的相对丰度，
负值截零后归一化到 1。

与原始 CIBERSORT.R 的差异（都写在 README 里，不要在方法段声称"完全一致"）：
- 用 scikit-learn 的 nu-SVR 求解，与 R 的 e1071::svm 在数值上可能有 1e-3 级差异；
- 默认做分位数归一化（可关），但目标分布取签名矩阵的均值分位，与 CIBERSORT 的实现细节略有出入；
- 没有实现置换检验（p-value），所以不输出"deconvolution P-value"。

参考数据支持三种输入：
1. 签名矩阵 CSV（基因 × 细胞类型）——最可靠，任何单细胞流程都能导出；
2. .rds（R 对象）——用 pyreadr 尽力解析，Seurat 的 S4 结构若无法解析会给出明确的导出指引；
3. .h5ad（Scanpy/AnnData）——读 X 与 obs 里的聚类列，按类别求均值表达。
"""
from __future__ import annotations

import csv
import io
import os
from typing import Any

import numpy as np

CLUSTER_KEYS = ["celltype", "cell_type", "cellType", "seurat_clusters", "cluster",
                "clusters", "annotation", "ident", "leiden", "louvain", "majorType"]


def _read_table(raw: bytes) -> tuple[list[str], list[list[str]]]:
    """读 CSV/TSV，返回 (表头, 行)。自动判分隔符、容忍 BOM 与引号。"""
    text = raw.decode("utf-8-sig", errors="replace")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("文件是空的")
    delim = "\t" if lines[0].count("\t") >= lines[0].count(",") else ","
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delim))
    head = [h.strip() for h in rows[0]]
    return head, [[c.strip() for c in r] for r in rows[1:] if any(c.strip() for c in r)]


def load_signature_csv(raw: bytes) -> dict[str, Any]:
    head, rows = _read_table(raw)
    if len(head) < 2:
        raise ValueError("签名矩阵至少要有 2 列：基因 + 1 个细胞类型")
    types = head[1:]
    genes, mat = [], []
    for r in rows:
        if not r or not r[0]:
            continue
        vals = []
        for j in range(1, len(types) + 1):
            try:
                vals.append(float(r[j]))
            except (ValueError, IndexError):
                vals.append(np.nan)
        if not np.isfinite(np.array(vals, dtype=float)).any():
            continue
        genes.append(r[0].upper())
        mat.append(vals)
    if len(genes) < 10:
        raise ValueError("签名矩阵只有 %d 个基因，太少了" % len(genes))
    M = np.array(mat, dtype=float)
    # 缺失按该基因在各类中的均值补
    col_mean = np.nanmean(M, axis=0)
    idx = np.where(~np.isfinite(M))
    M[idx] = np.take(col_mean, idx[1])
    return {"genes": genes, "types": types, "matrix": M,
            "source": "CSV 签名矩阵", "note": ""}


def load_signature_h5ad(raw: bytes, path: str) -> dict[str, Any]:
    import anndata as ad
    import scipy.sparse as sp

    a = ad.read_h5ad(path)
    key = next((k for k in CLUSTER_KEYS if k in a.obs.columns), None)
    if key is None:
        cats = [c for c in a.obs.columns if str(a.obs[c].dtype) in ("category", "object")]
        if not cats:
            raise ValueError("h5ad 的 obs 里找不到聚类/注释列（试过 %s）" % "、".join(CLUSTER_KEYS))
        key = cats[0]
    labels = a.obs[key].astype(str).values
    X = a.X.toarray() if sp.issparse(a.X) else np.asarray(a.X)
    genes = [str(g).upper() for g in a.var_names]
    types = sorted(set(labels))
    M = np.zeros((len(genes), len(types)))
    for j, t in enumerate(types):
        m = labels == t
        if m.any():
            M[:, j] = X[m].mean(axis=0)
    return {"genes": genes, "types": types, "matrix": M,
            "source": "h5ad（obs.%s）" % key, "note": "%d 个细胞" % len(labels)}


def load_signature_rds(raw: bytes, path: str) -> dict[str, Any]:
    """尽力解析 .rds。Seurat 是 S4 对象，librdata 通常读不了——读不了就给出可执行的导出指引。"""
    try:
        import pyreadr
    except ImportError as e:  # pragma: no cover
        raise ValueError("服务端未安装 pyreadr，无法读 .rds；请改用签名矩阵 CSV") from e
    try:
        res = pyreadr.read_r(path)
    except Exception as e:
        raise ValueError(
            "这个 .rds 解析失败（" + type(e).__name__ + "）。Seurat 是 S4 对象，pyreadr/librdata "
            "通常读不了。请在 R 里导出签名矩阵后再上传：\n"
            "  library(Seurat)\n"
            "  m <- AverageExpression(obj, assays='RNA', slot='data')$RNA\n"
            "  write.csv(as.matrix(m), 'signature.csv')\n"
            "（列名就是细胞类型，行名是基因）") from e

    # 若恰好是可读的对象，尝试找「基因 × 细胞类型」的矩阵
    for _k, df in res.items():
        if hasattr(df, "shape") and getattr(df, "ndim", 0) == 2 and df.shape[0] > 10 and df.shape[1] >= 2:
            genes = [str(g).upper() for g in df.index]
            types = [str(c) for c in df.columns]
            M = np.asarray(df.values, dtype=float)
            return {"genes": genes, "types": types, "matrix": M,
                    "source": "rds", "note": ""}
    raise ValueError(
        "这个 .rds 读出来不是「基因 × 细胞类型」的矩阵（多半是 Seurat S4 对象）。"
        "请在 R 里先导出：\n"
        "  library(Seurat)\n"
        "  m <- AverageExpression(obj, assays='RNA', slot='data')$RNA\n"
        "  write.csv(as.matrix(m), 'signature.csv')")


def load_signature(fname: str, raw: bytes, tmpdir: str) -> dict[str, Any]:
    low = fname.lower()
    if low.endswith((".csv", ".txt", ".tsv")):
        return load_signature_csv(raw)
    path = os.path.join(tmpdir, os.path.basename(fname))
    with open(path, "wb") as f:
        f.write(raw)
    if low.endswith(".rds") or low.endswith(".rdata"):
        return load_signature_rds(raw, path)
    if low.endswith(".h5ad"):
        return load_signature_h5ad(raw, path)
    raise ValueError("参考文件只支持 .csv / .rds / .h5ad，收到的是 " + fname)


def load_bulk(raw: bytes) -> dict[str, Any]:
    head, rows = _read_table(raw)
    if len(head) < 2:
        raise ValueError("表达矩阵至少要有 1 个基因列 + 1 个样本列")
    samples = head[1:]
    genes, mat = [], []
    for r in rows:
        if not r or not r[0]:
            continue
        try:
            vals = [float(r[j]) for j in range(1, len(samples) + 1)]
        except (ValueError, IndexError):
            continue
        if not all(np.isfinite(vals)):
            continue
        genes.append(r[0].upper())
        mat.append(vals)
    if len(genes) < 10:
        raise ValueError("表达矩阵有效行只有 %d 行" % len(genes))
    return {"genes": genes, "samples": samples, "matrix": np.array(mat, dtype=float)}


def load_groups(raw: bytes, samples: list[str]) -> dict[str, str]:
    """支持两种格式：两列（sample, group）长表；或 samples × groups 的 0/1 宽表。"""
    head, rows = _read_table(raw)
    low = [h.lower() for h in head]

    # 长表：表头里能找到 sample/group
    if len(head) >= 2 and ("sample" in low[0] or "样本" in head[0]) and (
            "group" in low[1] or "分组" in head[1] or "type" in low[1]):
        out = {r[0]: r[1] for r in rows if len(r) >= 2 and r[0]}
        return {s: out.get(s, "") for s in samples}

    # 宽表：首列样本名，其余列是分组名，格子里 0/1
    if len(head) >= 2 and all(h not in ("", "group") for h in head[1:]):
        numeric = all(
            len(r) > 1 and all((c.strip() in ("", "0", "1", "0.0", "1.0", "NA", "na")) for c in r[1:])
            for r in rows[:50])
        if numeric:
            cols = head[1:]
            out = {}
            for r in rows:
                if not r or not r[0]:
                    continue
                hit = [cols[j - 1] for j in range(1, min(len(r), len(cols) + 1))
                       if r[j].strip() in ("1", "1.0")]
                out[r[0]] = hit[0] if hit else ""
            return {s: out.get(s, "") for s in samples}

    # 兜底：当作两列长表
    out = {r[0]: r[1] for r in rows if len(r) >= 2 and r[0]}
    return {s: out.get(s, "") for s in samples}


def quantile_normalize(target: np.ndarray, x: np.ndarray) -> np.ndarray:
    """把 x 每一列的分布映射到 target 的分位分布（按秩一一对应）。"""
    ref = np.sort(target.ravel())
    n = ref.size
    k = x.shape[0]                     # 基因数
    grid = np.interp(np.linspace(0, n - 1, k), np.arange(n), ref)   # 目标分位取值
    out = np.empty_like(x, dtype=float)
    for j in range(x.shape[1]):
        order = np.argsort(x[:, j])
        out[order, j] = grid           # 最小的映射到最小分位
    return out


def run(sig: dict[str, Any], bulk: dict[str, Any], groups: dict[str, str],
        nu: float = 0.25, C: float = 1.0, qn: bool = True) -> dict[str, Any]:
    from sklearn.svm import NuSVR

    # 基因取交集（大小写不敏感）
    g2i = {g: i for i, g in enumerate(sig["genes"])}
    common, rows_sig, rows_bulk = [], [], []
    for i, g in enumerate(bulk["genes"]):
        j = g2i.get(g)
        if j is None:
            continue
        common.append(g)
        rows_sig.append(j)
        rows_bulk.append(i)
    if len(common) < 10:
        raise ValueError("签名矩阵与表达矩阵的共同基因只有 %d 个，无法反卷积。"
                         "请确认两边都用基因符号（不是 Ensembl ID），且物种一致。" % len(common))

    G = sig["matrix"][rows_sig, :]          # 基因 × 细胞类型
    Y = bulk["matrix"][rows_bulk, :]        # 基因 × 样本
    if qn:
        Y = quantile_normalize(G, Y)
    # 线性尺度上做 SVR，与 CIBERSORT 的 scale=FALSE 一致
    Y = np.clip(Y, 0, None)

    k = len(sig["types"])
    frac = np.zeros((k, Y.shape[1]))
    for j in range(Y.shape[1]):
        y = Y[:, j]
        try:
            # 必须用 NuSVR：sklearn 的 SVR 是 ε-SVR，不接受 nu，硬传 nu 会静默退化
            # （曾因此得到全部 0.2 的等值输出）
            svr = NuSVR(kernel="linear", nu=nu, C=C)
            svr.fit(G, y)
            w = np.asarray(svr.coef_).ravel().astype(float).copy()
        except Exception:
            w = np.zeros(k)
        w[w < 0] = 0.0
        s = w.sum()
        frac[:, j] = w / s if s > 1e-12 else np.full(k, 1.0 / k)

    samples = bulk["samples"]
    return {
        "cellTypes": sig["types"],
        "samples": samples,
        "groups": [groups.get(s, "") for s in samples],
        "fractions": [[round(float(frac[i, j]), 5) for j in range(len(samples))] for i in range(k)],
        "meta": {
            "nGenesCommon": len(common),
            "nGenesSig": len(sig["genes"]),
            "nGenesBulk": len(bulk["genes"]),
            "nu": nu, "C": C, "quantileNorm": bool(qn),
            "source": sig.get("source", ""),
            "sourceNote": sig.get("note", ""),
        },
    }
