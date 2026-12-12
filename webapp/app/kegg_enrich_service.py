"""富集分析（KEGG）· 单细胞版：marker 表 → 超几何 + BH + Storey q

与已有两个 KEGG 富集的分工
  - app/kegg_service.py       代谢物（C00031 这类 C 号）富集
  - app/kegg_gene_service.py  差异基因列表富集（ENSEMBL / SYMBOL）
  - 本文件                     单细胞 marker 表（FindAllMarkers 的形状）：先按簇与 marker 阈值筛基因，
                              再复用 kegg_gene_service 的超几何与背景集，所以三条路径的 p 值口径一致。

本文件不重复实现统计，只做三件事：
  1. 认列名（FindAllMarkers / 各家自动注释工具导出的列名五花八门）；
  2. 按簇、marker log2FC、padj、每簇取前 N 筛一遍，并把筛掉了多少条如实回传；
  3. 读 .rds（pyreadr，子进程隔离，读不动就返回 R 导出片段）。

口径与 clusterProfiler::enrichKEGG 对齐：
  通路大小 10–500（minGSSize / maxGSSize 默认值）、超几何右尾、BH 给 p.adjust、
  Storey（λ=0.5）给 qvalue、GeneRatio = k/n、BgRatio = M/N、Count = k。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from . import kegg_gene_service as gene_svc

# clusterProfiler 的默认通路大小窗口
MIN_SIZE = 10
MAX_SIZE = 500

GENE_COLS = ('gene', 'genes', 'symbol', 'symbols', 'gene_symbol', 'gene.symbol', 'hugo',
             'hugo_symbol', 'external_gene_name', 'genename', 'gene_name', '基因', 'gene_id')
CLUSTER_COLS = ('cluster', 'clusters', 'seurat_clusters', 'seuratcluster', 'group', 'groups',
                'celltype', 'cell_type', 'cell_types', '亚群', '簇', '分群')
LFC_COLS = ('avg_log2fc', 'avg_log2_fc', 'log2fc', 'log2_fold_change', 'logfc', 'log2fc_avg')
PADJ_COLS = ('p_val_adj', 'pval_adj', 'p_adj', 'padj', 'p_adjust', 'fdr', 'qvalue', 'q_val', 'qval')
P_COLS = ('p_val', 'pval', 'p_value', 'pvalue', 'p')

R_SNIPPET = (
    'library(Seurat)\n'
    'obj <- readRDS("seurat.rds")\n'
    'mk  <- FindAllMarkers(obj, only.pos = TRUE, logfc.threshold = 0.25)\n'
    'write.csv(mk, "markers.csv", row.names = FALSE)\n'
)


def info() -> dict:
    base = gene_svc.info()
    base.update({
        "sizes": {"minSize": MIN_SIZE, "maxSize": MAX_SIZE},
        "rds": {
            "accept": [".rds", ".rda", ".rdata"],
            "note": "只在 rds 里存的是 data.frame（marker 表 / 基因表）时能直读；"
                    "Seurat 的 S4 对象读不动，页面会给 R 导出片段。",
            "code": R_SNIPPET,
        },
    })
    return base


# ---------------------------------------------------------------- 列名识别
def _norm(c) -> str:
    return str(c).strip().lower().replace(' ', '_').replace('-', '_')


def pick_columns(header: list) -> dict:
    """按别名找列号；找不到返回 None。列名大小写、下划线、点都归一后再比。"""
    norm = [_norm(h) for h in header]
    out: dict[str, int] = {}
    for key, aliases in (('gene', GENE_COLS), ('cluster', CLUSTER_COLS), ('lfc', LFC_COLS),
                         ('padj', PADJ_COLS), ('p', P_COLS)):
        for i, h in enumerate(norm):
            if h in aliases:
                out[key] = i
                break
    return out


def _num(x):
    try:
        v = float(str(x).strip())
    except (TypeError, ValueError):
        return None
    return v if v == v else None          # NaN 丢掉


def rows_from_table(table: list[list]) -> dict:
    """二维表 → marker 记录。首行是列名；一个列名都认不出时按「无表头的基因列表」处理。"""
    table = [r for r in (table or []) if any(str(c).strip() for c in r)]
    if not table:
        return {"rows": [], "columns": {}, "header": []}
    header = [str(c).strip() for c in table[0]]
    cols = pick_columns(header)
    if cols:
        body = table[1:]
        cols.setdefault('gene', 0)
    else:                                   # 无表头：第一列当基因
        cols = {'gene': 0}
        body = table

    rows = []
    for r in body:
        def cell(k):
            i = cols.get(k)
            return r[i] if i is not None and i < len(r) else ''
        g = str(cell('gene')).strip()
        if not g:
            continue
        rows.append({
            "gene": g,
            "cluster": str(cell('cluster')).strip() if 'cluster' in cols else '',
            "log2FC": _num(cell('lfc')) if 'lfc' in cols else None,
            "padj": _num(cell('padj')) if 'padj' in cols else None,
            "p": _num(cell('p')) if 'p' in cols else None,
        })
    return {"rows": rows, "columns": {k: header[v] if v < len(header) else '' for k, v in cols.items()},
            "header": header}


# ---------------------------------------------------------------- marker 筛选
def filter_markers(rows: list[dict], cluster: str = 'all', lfc: float | None = 0.25,
                   padj_cut: float | None = 0.05, top_per_cluster: int = 0) -> dict:
    """按簇 + marker 阈值筛。表里没有该列时该条不生效（不是默认通过）。"""
    has_cluster = any((r.get('cluster') or '') != '' for r in rows)
    has_lfc = any(r.get('log2FC') is not None for r in rows)
    has_padj = any(r.get('padj') is not None for r in rows)

    kept, dropped = [], {"cluster": 0, "lfc": 0, "padj": 0, "top": 0, "nogene": 0}
    for r in rows:
        if not r.get('gene'):
            dropped["nogene"] += 1
            continue
        if cluster and cluster != 'all' and has_cluster and (r.get('cluster') or '') != cluster:
            dropped["cluster"] += 1
            continue
        if has_lfc and lfc is not None and (r.get('log2FC') is None or r['log2FC'] <= lfc):
            dropped["lfc"] += 1
            continue
        if has_padj and padj_cut is not None and (r.get('padj') is None or r['padj'] > padj_cut):
            dropped["padj"] += 1
            continue
        kept.append(r)

    if top_per_cluster and top_per_cluster > 0 and has_cluster:
        by = {}
        for r in kept:
            by.setdefault(r.get('cluster') or '', []).append(r)
        kept = []
        for _k, arr in by.items():
            arr.sort(key=lambda x: (x.get('padj') if x.get('padj') is not None else 1, x.get('p') or 1))
            kept.extend(arr[:top_per_cluster])

    return {"rows": kept, "dropped": dropped,
            "flags": {"cluster": has_cluster, "lfc": has_lfc, "padj": has_padj}}


def enrich(markers: list[dict], species: str = 'hsa', cluster: str = 'all',
           lfc: float | None = 0.25, padj_cut: float | None = 0.05, top_per_cluster: int = 0,
           min_size: int = MIN_SIZE, max_size: int = MAX_SIZE) -> dict:
    if not markers:
        raise ValueError("没有基因：检查文件是否有 gene 列（或第一列是基因名）")
    sel = filter_markers(markers, cluster, lfc, padj_cut, top_per_cluster)
    rows = sel["rows"]
    if not rows:
        raise ValueError("按当前筛选条件（簇 / log2FC / padj）一条 marker 都没剩下，"
                         "把阈值放宽或换一个簇再看")
    genes, fc = [], {}
    for r in rows:
        g = r['gene']
        if g not in fc:
            genes.append(g)
        if r.get('log2FC') is not None:
            fc[g] = float(r['log2FC'])

    res = gene_svc.enrich(genes, species=species, id_type='SYMBOL',
                          min_size=min_size, max_size=max_size, p_cut=1.0, fc=fc or None)
    clusters = sorted({r.get('cluster') or '' for r in markers if (r.get('cluster') or '') != ''})
    res["markers"] = {
        "total": len(markers),
        "used": len(genes),
        "dropped": sel["dropped"],
        "flags": sel["flags"],
        "filter": {"cluster": cluster, "lfc": lfc, "padjCut": padj_cut, "topPerCluster": top_per_cluster},
        "clusters": clusters,
    }
    return res


# ---------------------------------------------------------------- 示例数据
DEMO_CLUSTERS = [
    ("0", "Macrophage", ["Lysosome", "Phagosome", "Fc gamma R-mediated phagocytosis"]),
    ("1", "T cell", ["T cell receptor signaling pathway", "Antigen processing and presentation"]),
    ("2", "Epithelial", ["Ribosome", "Oxidative phosphorylation"]),
    ("3", "B cell", ["B cell receptor signaling pathway", "NF-kappa B signaling pathway"]),
    ("4", "Endothelial", ["Chemokine signaling pathway", "Focal adhesion"]),
    ("5", "Cycling", ["Cell cycle", "DNA replication"]),
    ("6", "Stressed", ["Apoptosis", "Autophagy - animal"]),
    ("7", "Fibroblast", ["ECM-receptor interaction", "TGF-beta signaling pathway"]),
]


def demo(max_genes: int = 60) -> dict:
    """用 KEGG 库里的真实通路造一张 FindAllMarkers 形状的示例表。

    每簇取 2–3 条通路的基因当「阳性 marker」（log2FC 1.0–2.8、padj 极显著），
    另掺 200 个不显著基因当噪声——这样跑出来的气泡图与真实数据同形，也演示了
    log2FC/padj 筛选确实在起作用。
    """
    data = gene_svc.load('hsa')
    paths = data.get('pathways') or {}
    seed = 20261123

    def rnd():
        nonlocal seed
        seed = (1103515245 * seed + 12345) % 2147483648
        return seed / 2147483648

    out, missing = [], []
    for cid, cell, ptxt in DEMO_CLUSTERS:
        genes = []
        for name in ptxt:
            p = paths.get(name)
            if not p:
                missing.append(name)
                continue
            members = p['g']
            k = max(10, min(max_genes, int(len(members) * 0.28)))
            step = max(1, len(members) // k)
            genes.extend(members[::step][:k])
        seen = set()
        for g in genes:
            gu = g.upper()
            if gu in seen:
                continue
            seen.add(gu)
            out.append({"gene": g, "cluster": cid,
                        "log2FC": round(1.0 + rnd() * 1.8, 3),
                        "p": 1e-12 * (1 + rnd()), "padj": round(1e-10 * (1 + rnd()), 12),
                        "cellType": cell})
        for i in range(200):                       # 噪声：会被 log2FC/padj 阈值筛掉
            out.append({"gene": 'BG%04d' % (i + 1), "cluster": cid,
                        "log2FC": round(rnd() * 0.2, 3),
                        "p": 0.01 + rnd() * 0.9, "padj": 0.2 + rnd() * 0.8,
                        "cellType": cell})
    return {"rows": out, "clusters": [{"id": c, "cell": n} for c, n, _ in DEMO_CLUSTERS],
            "missing": missing, "source": "构造示例（基因取自 KEGG_2021_Human 真实通路）"}


# ---------------------------------------------------------------- rds
# 读 rds 的实现已抽到 app/rds_io.py（inferCNV 卡也要用），这里保留同名入口。
from .rds_io import R_SNIPPET, read_rds  # noqa: E402,F401
