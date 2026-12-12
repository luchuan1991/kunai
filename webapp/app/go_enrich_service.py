"""富集分析（GO）· 单细胞版：marker 表 → 超几何 + BH + Storey q

与已有两个 GO 富集的分工
  - app/go_service.py       蛋白组用（键为 UniProt accession）
  - app/go_gene_service.py  差异基因列表用（键为基因符号，可选 BP/CC/MF）
  - 本文件                   单细胞 marker 表（FindAllMarkers 形状）：先按簇与 marker 阈值筛基因，
                            再复用 go_gene_service 的注释库与超几何实现，三条路径 p 值口径一致。

本文件只做三件事：
  1. 认列名（直接复用 kegg_enrich_service.rows_from_table，两家面板形状相同）；
  2. marker 筛选 + 「功能选择」传成 aspect（all / BP / CC / MF）；
  3. 补 Storey q（go_gene_service 只给 BH 的 padj，而面板的颜色定义里有 qvalue 这一项）。

口径与 clusterProfiler::enrichGO 对齐：
  术语大小 10–500（minGSSize / maxGSSize 默认值）、超几何右尾、BH 给 p.adjust、
  Storey（λ=0.5）给 qvalue、GeneRatio = k/n、BgRatio = M/N、Count = k。
  注意 ont = "ALL" 是把 BP/CC/MF 三个本体混在一起排 p 值：条目多的 CC 容易霸榜，
  所以返回值里带上三个本体的条目数，页面据此提示。
"""
from __future__ import annotations

from . import go_gene_service as go_svc
from .kegg_enrich_service import (  # 同一套列名识别与 marker 筛选
    R_SNIPPET, filter_markers, rows_from_table,
)
from .kegg_gene_service import storey_q

MIN_SIZE = 10
MAX_SIZE = 500

ASPECT_CN = {"BP": "生物学过程", "CC": "细胞组分", "MF": "分子功能", "ALL": "all"}


def info() -> dict:
    base = go_svc.info()
    base.update({
        "sizes": {"minSize": MIN_SIZE, "maxSize": MAX_SIZE},
        "aspects": [{"id": "all", "cn": "all"}, {"id": "BP", "cn": "BP"},
                    {"id": "CC", "cn": "CC"}, {"id": "MF", "cn": "MF"}],
        "rds": {
            "accept": [".rds", ".rda", ".rdata"],
            "note": "只在 rds 里存的是 data.frame（marker 表 / 基因表）时能直读；"
                    "Seurat 的 S4 对象读不动，页面会给 R 导出片段。",
            "code": R_SNIPPET,
        },
    })
    return base


def enrich(markers: list[dict], species: str = 'hsa', cluster: str = 'all',
           aspect: str = 'all', lfc: float | None = 0.25, padj_cut: float | None = 0.05,
           top_per_cluster: int = 0, min_size: int = MIN_SIZE,
           max_size: int = MAX_SIZE) -> dict:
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

    want = (aspect or 'all').upper()
    res = None
    try:
        res = go_svc.enrich(genes, species=species, id_type='SYMBOL', aspect=want,
                            min_size=min_size, max_size=max_size, p_cut=1.0, fc=fc or None)
    except ValueError as e:
        # go_gene_service 的原始文案在提「ENSEMBL 要 ENSG…」，可本卡固定走 SYMBOL，
        # 那句提示会把用户带到错误方向，这里换成本卡口径再抛。
        if '没对上 GO 注释' not in str(e):
            raise
        cn = dict(go_svc.SPECIES).get(species, species)
        raise ValueError(
            f"{len(genes)} 个基因在「{cn}」的 GO 注释里一个都没对上。"
            f"先确认三件事：①基因符号写法（人全大写、小鼠首字母大写其余小写）；"
            f"②是否把 Ensembl ID（ENSG00000…）当成符号传了；③物种选择是否与数据一致。"
        ) from e

    # Storey q：go_gene_service 只算 BH，这里补上，颜色定义里要用
    q = storey_q([r['p'] for r in res['rows']])
    strata = {"BP": 0, "CC": 0, "MF": 0}
    for r, qv in zip(res['rows'], q):
        r['qvalue'] = qv
        r['aspectCN'] = ASPECT_CN.get(r.get('aspect'), r.get('aspect'))
        strata[r.get('aspect')] = strata.get(r.get('aspect'), 0) + 1

    res["aspect"] = want
    res["aspectCounts"] = strata
    res["dominant"] = max(strata, key=strata.get) if any(strata.values()) else None
    res["markers"] = {
        "total": len(markers),
        "used": len(genes),
        "dropped": sel["dropped"],
        "flags": sel["flags"],
        "filter": {"cluster": cluster, "lfc": lfc, "padjCut": padj_cut,
                   "topPerCluster": top_per_cluster, "aspect": want},
        "clusters": sorted({r.get('cluster') or '' for r in markers if (r.get('cluster') or '') != ''}),
    }
    return res


# ---------------------------------------------------------------- 示例数据
# 每簇给几个真实 GO 术语的名字片段（名字里带空格就是精确子串匹配），
# 从库里挑大小合适的那个术语，取其中一部分基因当阳性 marker。
DEMO_CLUSTERS = [
    ("0", "Macrophage", ["lysosome", "phagocytic vesicle", "antigen processing and presentation"]),
    ("1", "T cell", ["T cell receptor signaling pathway", "T cell activation"]),
    ("2", "Epithelial", ["cell-cell junction", "epithelial cell differentiation"]),
    ("3", "B cell", ["B cell receptor signaling pathway", "B cell activation"]),
    ("4", "Endothelial", ["chemokine-mediated signaling pathway", "angiogenesis"]),
    ("5", "Cycling", ["mitotic cell cycle", "DNA replication"]),
    ("6", "Stressed", ["response to oxidative stress", "apoptotic process"]),
    ("7", "Fibroblast", ["extracellular matrix organization", "collagen fibril organization"]),
]


def demo(max_genes: int = 45) -> dict:
    """用 GO 库里真实的术语造一张 FindAllMarkers 形状的示例表。

    每簇取 2–3 条术语的基因当阳性 marker（log2FC 1.0–2.8、padj 极显著），
    再掺 200 个不显著基因当噪声——跑出来的气泡图形状与真实数据一致，
    也顺带演示 log2FC / padj 筛选确实在起作用。
    """
    data = go_svc.load('hsa')
    terms = data.get('terms') or {}

    def find(substr, lo=25, hi=400):
        """按名字片段找术语，优先取落在 [lo, hi] 个基因区间的那个（太大太小都不适合当示例）。"""
        hits = [(k, t) for k, t in terms.items() if substr.lower() in str(t.get('n', '')).lower()]
        if not hits:
            return None
        ok = [(k, t) for k, t in hits if lo <= len(t['g']) <= hi]
        pool = ok or hits
        pool.sort(key=lambda kv: abs(len(kv[1]['g']) - 60))
        return pool[0]

    seed = 20261123

    def rnd():
        nonlocal seed
        seed = (1103515245 * seed + 12345) % 2147483648
        return seed / 2147483648

    out, missing, used = [], [], []
    for cid, cell, names in DEMO_CLUSTERS:
        picked = []
        for nm in names:
            hit = find(nm)
            if not hit:
                missing.append(nm)
                continue
            go_id, t = hit
            members = list(t['g'])
            k = max(8, min(max_genes, int(len(members) * 0.3)))
            step = max(1, len(members) // k)
            picked.extend(members[::step][:k])
            used.append({"id": go_id, "name": t['n'], "aspect": t.get('a'), "size": len(members)})
        seen = set()
        for g in picked:
            gu = g.upper()
            if gu in seen:
                continue
            seen.add(gu)
            out.append({"gene": g, "cluster": cid,
                        "log2FC": round(1.0 + rnd() * 1.8, 3),
                        "p": 1e-12 * (1 + rnd()), "padj": round(1e-10 * (1 + rnd()), 12),
                        "cellType": cell})
        for i in range(200):                      # 噪声：会被 log2FC / padj 阈值筛掉
            out.append({"gene": 'BG%04d' % (i + 1), "cluster": cid,
                        "log2FC": round(rnd() * 0.2, 3),
                        "p": 0.01 + rnd() * 0.9, "padj": 0.2 + rnd() * 0.8,
                        "cellType": cell})
    return {"rows": out, "clusters": [{"id": c, "cell": n} for c, n, _ in DEMO_CLUSTERS],
            "terms": used, "missing": missing,
            "source": "构造示例（基因取自 GO 库 hsa 的真实术语）"}


from .rds_io import read_rds  # noqa: E402,F401
