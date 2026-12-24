"""富集分析：ORA（超几何）与预排序 GSEA。

为什么单独一个模块
------------------
差异表达只回答"哪些基因变了"，审稿人下一步必问"这些基因落在什么通路上"。
这一步在 R 里靠 clusterProfiler，在 Python 里靠 gseapy，两者都要联网取基因集、
或依赖 Bioconductor。医院内网装不上、也连不上 KEGG 的时代，流程就断在这里。

所以本模块做三件事：

1. **基因集随包内置**（KEGG / GO BP-MF-CC / Reactome / MSigDB Hallmark，共 1MB gzip），
   离线可用；同时支持任意 GMT 文件，想换 MSigDB 全库直接 ``--library path.gmt``。
2. **两种方法都给**：过表征分析 ORA（拿差异基因列表）与预排序 GSEA（拿全基因排序），
   后者不依赖人为的 p 值阈值，是当前转录组论文更被接受的做法。
3. **只依赖 numpy/pandas/scipy**，超几何用 ``scipy.stats.hypergeom``，GSEA 的零分布
   用基因集置换（1000 次）自己在 numpy 里算，不引入第三方。

口径说明（写方法学部分可直接引用）
----------------------------------
- ORA：``P = hypergeom.sf(k-1, M, K, n)``，M=背景基因数，K=通路在背景内的基因数，
  n=输入基因在背景内的数目，k=交集数；多重校正用 Benjamini-Hochberg。
- ORA 的背景（universe）**强烈建议传全部检出基因**（如 20000 个表达基因）。
  不传时退化为"所有通路基因的并集"，p 值会偏小，函数会给出警告。
- GSEA：加权 Kolmogorov-Smirnov 型富集分数（weight=1，即按 |logFC| 加权），
  零分布用**基因集置换**（随机取等大小基因集）1000 次；NES = ES / 同号零分布均值；
  FDR 用 BH 校正名义 p（与 GSEApy 的 FDR 定义略有差异，论文中需按实际写法描述）。
"""
from __future__ import annotations

import gzip
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core import theme  # 配图配色
from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result

__all__ = [
    "LIBRARIES", "LIBRARY_LABEL", "read_gmt", "write_gmt", "load_gene_sets",
    "ora", "gsea_preranked", "plot_enrich_bar", "plot_enrich_dot", "gsea_plot",
    "enrichment",
]

_DATA_DIR = Path(__file__).with_name("data")

#: 内置基因集：短名 → 文件（均为 Enrichr 同名库的 GMT）
LIBRARIES: dict[str, str] = {
    "kegg": "kegg_2021_human.gmt.gz",
    "go_bp": "go_bp_2023.gmt.gz",
    "go_mf": "go_mf_2023.gmt.gz",
    "go_cc": "go_cc_2023.gmt.gz",
    "reactome": "reactome_2022.gmt.gz",
    "hallmark": "hallmark_2020.gmt.gz",
}

LIBRARY_LABEL: dict[str, str] = {
    "kegg": "KEGG 2021 Human",
    "go_bp": "GO Biological Process 2023",
    "go_mf": "GO Molecular Function 2023",
    "go_cc": "GO Cellular Component 2023",
    "reactome": "Reactome 2022",
    "hallmark": "MSigDB Hallmark 2020",
}


# ---------------------------------------------------------------------------
# GMT 读写
# ---------------------------------------------------------------------------
def read_gmt(path: str | Path) -> dict[str, list[str]]:
    """读 GMT（Tab 分隔：通路名、描述、基因…）。支持 ``.gz``。"""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"找不到基因集文件：{p}")
    opener = gzip.open if p.suffix == ".gz" else open
    sets: dict[str, list[str]] = {}
    with opener(p, "rt", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            cells = [c.strip() for c in line.rstrip("\n").split("\t")]
            if len(cells) < 3 or not cells[0]:
                continue
            genes = [g for g in cells[2:] if g]
            if genes:
                sets[cells[0]] = genes
    if not sets:
        raise ValueError(f"{p} 里没有解析到任何基因集，确认是 GMT 格式")
    return sets


def write_gmt(sets: dict[str, list[str]], path: str | Path) -> Path:
    """把基因集写成 GMT，便于把自建通路（如"我们中心的标志物组合"）用于批量检验。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        for name, genes in sets.items():
            fh.write(f"{name}\tna\t" + "\t".join(str(g) for g in genes) + "\n")
    return p


def load_gene_sets(spec: str | Path) -> dict[str, list[str]]:
    """按名字或路径加载基因集。

    ``spec`` 可以是：
    - 内置短名：``kegg`` / ``go_bp`` / ``go_mf`` / ``go_cc`` / ``reactome`` / ``hallmark``
    - 组合：``kegg+go_bp``（同名通路不会去重合并，需调用方自行注意）
    - 外部文件：``/data/msigdb/h.all.v2023.gmt``（``.gmt`` 或 ``.gmt.gz``）
    """
    if not isinstance(spec, (str, Path)):
        raise TypeError("spec 需要是字符串或路径")
    text = str(spec)
    if text.lower().endswith((".gmt", ".gmt.gz")):
        return read_gmt(text)

    merged: dict[str, list[str]] = {}
    for token in [t for t in text.replace(",", "+").split("+") if t]:
        key = token.strip().lower()
        if key not in LIBRARIES:
            raise ValueError(
                f"未知基因集 {key}；可选 {sorted(LIBRARIES)}，或直接给 .gmt 文件路径"
            )
        for name, genes in read_gmt(_DATA_DIR / LIBRARIES[key]).items():
            merged[f"{name}" if name not in merged else f"{name} [{key}]"] = genes
    return merged


def libraries() -> pd.DataFrame:
    """列出内置基因集与其通路数（给 `kunai-std enrich libraries` 用）。"""
    rows = []
    for key, fn in LIBRARIES.items():
        path = _DATA_DIR / fn
        n = 0
        if path.exists():
            with gzip.open(path, "rt", encoding="utf-8", errors="ignore") as fh:
                n = sum(1 for line in fh if line.strip())
        rows.append({"library": key, "name": LIBRARY_LABEL.get(key, key),
                     "sets": n, "file": fn, "mb": round(path.stat().st_size / 1e6, 2)
                     if path.exists() else None})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# ORA：过表征分析
# ---------------------------------------------------------------------------
#: Linux 单个文件名上限（字节）。超过就不可能是路径，不必再问文件系统。
_FILENAME_MAX = 255


def _looks_like_file(text: str) -> bool:
    """判断一串输入是不是"真实存在的文件路径"。

    不能直接 ``Path(text).is_file()``：前端常传 ``"TP53,EGFR,..."`` 这种逗号串，
    几十个基因拼起来会超过 Linux 的 255 字节文件名上限，``is_file()`` 直接抛
    ``OSError [Errno 36] File name too long``（Windows 不抛，所以本机测不出来）。
    因此先按长度和换行短路，再问文件系统。
    """
    if len(text.encode("utf-8", "ignore")) > _FILENAME_MAX or "\n" in text:
        return False
    try:
        return Path(text).is_file()
    except OSError:
        return False


def ora(
    genes,
    gene_sets: dict[str, list[str]] | str,
    universe=None,
    min_size: int = 3,
    max_size: int = 500,
    min_overlap: int = 1,
) -> pd.DataFrame:
    """过表征分析（超几何检验 + BH 校正）。

    参数
    ----
    genes : 输入基因列表（通常是差异基因，符号须与基因集一致，如 HGNC symbol）
    gene_sets : 基因集字典，或内置库名/ GMT 路径（自动调 :func:`load_gene_sets`）
    universe : 背景基因。**建议传全部检出基因**；不传时用通路基因并集（p 偏小）
    min_size / max_size : 只检验落在该区间的通路（太小无意义、太大无特异性）
    min_overlap : 至少命中几个基因才输出

    返回
    ----
    DataFrame，按 ``p`` 升序：term / overlap / set_size / query_size / universe /
    expected / fold / gene_ratio / bg_ratio / p / fdr / genes
    """
    # 图库里 genes 字段是"选一个文件"，这里兼容 csv/txt（取首列）与 xlsx。
    # 但必须先区分"路径"和"一串基因"：前端常直接传 "TP53,EGFR,..." 这种逗号串，
    # 以前无条件当文件读，Path("TP53,EGFR").suffix 是 ".EGFR"，于是抛 FileNotFoundError。
    # 判据只有一条：**文件真的存在**才按文件读，否则交给下面的字符串分支去拆。
    # Linux 上文件名上限 255 字节，几十个基因拼成的逗号串会先让 is_file() 抛
    # OSError [Errno 36] File name too long（Windows 不抛），所以要包一层。
    if isinstance(genes, str) and not _looks_like_file(genes):
        pass  # 交给后面的 re.split，不在这里做文件读取
    elif isinstance(genes, (str, Path)):
        _p = Path(genes)
        if _p.suffix.lower() in (".xlsx", ".xls"):
            _df = pd.read_excel(_p)
        else:
            try:
                _df = pd.read_csv(_p, encoding="utf-8-sig")
            except UnicodeDecodeError:
                _df = pd.read_csv(_p, encoding="gbk")
        if _df.shape[1] >= 1:
            genes = _df.iloc[:, 0].astype(str).str.strip().tolist()
        else:
            genes = str(genes)
    if isinstance(genes, str):
        genes = [g.strip() for g in re.split(r"[\s,;]+", genes) if g.strip()]
    if isinstance(gene_sets, (str, Path)):
        gene_sets = load_gene_sets(gene_sets)
    # 前端传进来的是"路径"或"一行逗号分隔的基因"：
    # 直接 set("TP53,EGFR") 会拆成单个字符，交集恒为空，富集结果一条都没有
    if isinstance(genes, (str, Path)):
        text = str(genes)
        path = Path(text)
        if path.exists() and path.is_file():
            genes = [g.strip() for g in
                     path.read_text(encoding="utf-8", errors="ignore").splitlines()]
        else:
            genes = [g for g in re.split(r"[,;\s]+", text) if g]

    query_all = {str(g).strip().upper() for g in genes if str(g).strip()}
    if not query_all:
        raise ValueError("输入基因列表为空")

    if universe is None:
        bg = set()
        for v in gene_sets.values():
            bg.update(str(g).strip().upper() for g in v)
        universe_set = bg
        approx = True
    else:
        universe_set = {str(g).strip().upper() for g in universe if str(g).strip()}
        approx = False
    if not universe_set:
        raise ValueError("背景基因集为空")

    query = query_all & universe_set
    M = len(universe_set)
    n = len(query)
    if n == 0:
        raise ValueError("输入基因与背景没有交集，检查基因名格式（symbol / Ensembl ID）")

    rows = []
    for term, members in gene_sets.items():
        member_set = {str(g).strip().upper() for g in members}
        in_bg = member_set & universe_set
        K = len(in_bg)
        if K < min_size or K > max_size:
            continue
        hits = query & in_bg
        k = len(hits)
        if k < min_overlap:
            continue
        p = float(st.hypergeom.sf(k - 1, M, K, n))
        expected = n * K / M
        rows.append({
            "term": term,
            "overlap": k,
            "set_size": K,
            "query_size": n,
            "universe": M,
            "expected": round(expected, 3),
            "fold": round((k / n) / (K / M), 3) if K and n else np.nan,
            "gene_ratio": round(k / n, 4),
            "bg_ratio": round(K / M, 4),
            "p": p,
            "genes": "/".join(sorted(hits)[:25]) + ("…" if k > 25 else ""),
            "_approx_bg": approx,
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["term", "overlap", "set_size", "query_size", "universe",
                                     "expected", "fold", "gene_ratio", "bg_ratio", "p", "fdr",
                                     "genes"])
    from . import bh_fdr

    df["fdr"] = bh_fdr(df["p"].to_numpy())
    df = df.sort_values(["p", "overlap"], ascending=[True, False]).reset_index(drop=True)
    return df.drop(columns=["_approx_bg"])


def _ora_background_note(df: pd.DataFrame, universe) -> str | None:
    if universe is None and not df.empty:
        return ("未提供背景基因（universe），已退化为通路基因并集，p 值偏小；"
                "发表时请传全部检出基因（如 20000 个表达基因）")
    return None


# ---------------------------------------------------------------------------
# GSEA：预排序
# ---------------------------------------------------------------------------
def _to_ranks(ranks) -> pd.Series:
    # 网页端只能给"服务器路径"，不会传进来一个 DataFrame：
    # 不认路径的话会把字符串转成 NaN 序列，报"排序基因只有 0 个"，看着像数据不够
    if isinstance(ranks, (str, Path)):
        p = Path(str(ranks))
        if not p.exists():
            raise ValueError(f"排序文件不存在：{p}")
        df = pd.read_csv(p)
        if df.shape[1] < 2:
            raise ValueError(f"{p.name} 需要两列：基因、排序值（如 logFC）")
        ranks = df
    if isinstance(ranks, pd.DataFrame):
        if ranks.shape[1] < 2:
            raise ValueError("DataFrame 至少需要两列（基因、排序值）")
        ranks = pd.Series(ranks.iloc[:, 1].to_numpy(dtype=float),
                          index=ranks.iloc[:, 0].astype(str).to_numpy())
    elif isinstance(ranks, dict):
        ranks = pd.Series(ranks, dtype=float)
    else:
        ranks = pd.Series(ranks, dtype=float)
    r = pd.to_numeric(ranks, errors="coerce").dropna()
    r.index = r.index.astype(str).str.upper()
    r = r[~r.index.duplicated(keep="first")].sort_values(ascending=False)
    if len(r) < 100:
        raise ValueError(f"排序基因只有 {len(r)} 个，GSEA 至少需要 100 个")
    return r


def _es(indicator: np.ndarray, w: np.ndarray) -> np.ndarray:
    """一行或多行指示矩阵的富集分数（加权 KS）。indicator: (P, N) 布尔。"""
    ind = np.atleast_2d(indicator)
    hit = ind * w
    tot = hit.sum(axis=1, keepdims=True)
    tot[tot == 0] = 1.0
    run_hit = np.cumsum(hit, axis=1) / tot
    n_miss = (~ind).sum(axis=1, keepdims=True).astype(float)
    n_miss[n_miss == 0] = 1.0
    run_miss = np.cumsum(~ind, axis=1) / n_miss
    dev = run_hit - run_miss
    idx = np.argmax(np.abs(dev), axis=1)
    return dev[np.arange(dev.shape[0]), idx]


def gsea_preranked(
    ranks,
    gene_sets: dict[str, list[str]] | str,
    n_perm: int = 1000,
    min_size: int = 15,
    max_size: int = 500,
    weight: float = 1.0,
    seed: int = 0,
    chunk: int = 250,
) -> pd.DataFrame:
    """预排序 GSEA（基因集置换）。

    参数
    ----
    ranks : Series / dict / 两列 DataFrame（基因, 排序值，常用 logFC 或 -log10(p)*sign）
    n_perm : 置换次数（默认 1000；小于 500 时 p 值精度有限，会给出提示）
    weight : KS 权重指数，1 表示按 |排序值| 加权（GSEA 默认），0 为不加权

    返回
    ----
    DataFrame，按 NES 绝对值降序：term / size / ES / NES / p / fdr / direction / genes
    """
    if isinstance(ranks, (str, Path)):
        _p = Path(ranks)
        if not _p.is_file():
            # 前端把"路径"和"数据"混在一栏传，报清楚是哪个文件不存在，
            # 比 pandas 抛 FileNotFoundError 更容易定位到界面上哪一栏填错
            raise ValueError(f"排序文件不存在：{_p}（请给两列 CSV：基因, 排序值）")
        if _p.suffix.lower() in (".xlsx", ".xls"):
            ranks = pd.read_excel(_p)
        else:
            try:
                ranks = pd.read_csv(_p, encoding="utf-8-sig")
            except UnicodeDecodeError:
                ranks = pd.read_csv(_p, encoding="gbk")
    if isinstance(gene_sets, (str, Path)):
        gene_sets = load_gene_sets(gene_sets)
    r = _to_ranks(ranks)
    genes = r.index.to_numpy()
    values = r.to_numpy(dtype=float)
    N = len(genes)
    w = np.abs(values) ** float(weight)
    rng = np.random.default_rng(seed)

    # 一次性生成 n_perm 个随机排列，取前 k 列即为"大小 k 的随机基因集"
    perm_order = np.argsort(rng.random((n_perm, N)), axis=1)

    rows = []
    for term, members in gene_sets.items():
        member_set = {str(g).strip().upper() for g in members}
        pos = np.flatnonzero(np.isin(genes, list(member_set)))
        k = pos.size
        if k < min_size or k > max_size:
            continue
        ind = np.zeros(N, dtype=bool)
        ind[pos] = True
        es_obs = float(_es(ind, w)[0])

        null = np.empty(n_perm)
        for start in range(0, n_perm, chunk):
            block = perm_order[start:start + chunk, :k]
            ind_block = np.zeros((block.shape[0], N), dtype=bool)
            np.put_along_axis(ind_block, block, True, axis=1)
            null[start:start + block.shape[0]] = _es(ind_block, w)

        pos_null = null[null >= 0]
        neg_null = null[null < 0]
        if es_obs >= 0:
            denom = float(np.mean(pos_null)) if pos_null.size else np.nan
            p = float((pos_null >= es_obs).sum() + 1) / (pos_null.size + 1) if pos_null.size else 1.0
        else:
            denom = float(np.mean(np.abs(neg_null))) if neg_null.size else np.nan
            p = float((neg_null <= es_obs).sum() + 1) / (neg_null.size + 1) if neg_null.size else 1.0
        nes = es_obs / denom if denom and np.isfinite(denom) else np.nan

        rows.append({
            "term": term,
            "size": k,
            "ES": round(es_obs, 4),
            "NES": round(nes, 4) if np.isfinite(nes) else np.nan,
            "p": p,
            "direction": "激活" if es_obs > 0 else "抑制",
            "leading_edge": "/".join(genes[pos][:25]) + ("…" if k > 25 else ""),
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["term", "size", "ES", "NES", "p", "fdr",
                                     "direction", "leading_edge"])
    from . import bh_fdr

    df["fdr"] = bh_fdr(df["p"].to_numpy())
    df = df.reindex(df["NES"].abs().sort_values(ascending=False).index).reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# 图
# ---------------------------------------------------------------------------
_PALETTE = theme.palette()
theme.register(globals(), "_PALETTE")


def plot_enrich_bar(df: pd.DataFrame, top: int = 15, metric: str = "p", ax=None):
    """横向条形图：-log10(校正 p) 定长度，颜色随显著性由浅到深。

    旧版按 ``fold`` 正负二值上色，一批结果里 fold 通常同号，整张图会退化成
    单色；改成按 -log10(FDR) 连续映射后，深浅本身就能读出强弱。
    """
    import textwrap

    import matplotlib.pyplot as plt
    from matplotlib.colors import Normalize

    style()
    if df.empty:
        raise ValueError("没有可画的结果")
    d = df.head(top).iloc[::-1]
    col = "fdr" if "fdr" in d.columns and metric == "p" else metric
    score = -np.log10(np.clip(d[col].to_numpy(dtype=float), 1e-300, 1))

    fig, ax = (plt.subplots(figsize=(7.8, max(3.0, 0.40 * len(d) + 1.5)),
                            layout="constrained")
               if ax is None else (ax.figure, ax))

    cmap = plt.get_cmap("YlOrRd")
    nrm = Normalize(vmin=min(1.0, float(score.min())), vmax=float(score.max()))
    colors = [cmap(0.18 + 0.64 * nrm(v)) for v in score]

    bars = ax.barh(range(len(d)), score, color=colors, edgecolor="white",
                   linewidth=0.6, height=0.66)

    ax.set_yticks(range(len(d)))
    ax.set_yticklabels([textwrap.fill(str(t), 34) for t in d["term"]], fontsize=8.6)
    ax.set_xlabel(f"-log10({'FDR' if col == 'fdr' else 'P'})　虚线 = P = 0.05", fontsize=9)

    span = float(score.max()) if score.size else 1.0
    ax.set_xlim(0, span * 1.13)
    for b, v in zip(bars, score):
        ax.text(b.get_width() + span * 0.012, b.get_y() + b.get_height() / 2,
                f"{v:.1f}", va="center", fontsize=7.6, color="#555")

    thr = -np.log10(0.05)
    if thr < span * 1.13:
        ax.axvline(thr, ls="--", lw=0.9, c="#B8B8B8", zorder=0)

    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    return fig


def plot_enrich_dot(df: pd.DataFrame, top: int = 15, ax=None):
    """气泡图：x=GeneRatio，点大小=命中基因数，颜色=-log10(FDR)。"""
    import matplotlib.pyplot as plt

    style()
    if df.empty:
        raise ValueError("没有可画的结果")
    d = df.head(top).iloc[::-1]
    ratio = d["gene_ratio"].to_numpy(dtype=float) if "gene_ratio" in d.columns else \
        d["size"] / d["size"].max()
    size = d["overlap"].to_numpy(dtype=float) if "overlap" in d.columns else \
        d["size"].to_numpy(dtype=float)
    pv = np.clip(d["fdr"].to_numpy(dtype=float) if "fdr" in d.columns else d["p"].to_numpy(dtype=float),
                 1e-300, 1)

    import textwrap

    fig, ax = (plt.subplots(figsize=(7.8, max(3.0, 0.40 * len(d) + 1.6)), layout="constrained")
               if ax is None else (ax.figure, ax))
    sc = ax.scatter(ratio, range(len(d)), s=40 + 420 * (size / max(size.max(), 1)),
                    c=-np.log10(pv), cmap="viridis", edgecolors="white", linewidths=0.8,
                    alpha=0.92)
    ax.set_yticks(range(len(d)))
    ax.set_yticklabels([textwrap.fill(str(t), 34) for t in d["term"]], fontsize=8.6)
    ax.set_xlabel("Gene Ratio", fontsize=9)
    ax.grid(axis="x", ls=":", lw=0.7, alpha=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    cb = fig.colorbar(sc, ax=ax, pad=0.02, fraction=0.03)
    cb.set_label("-log10(FDR)")
    return fig


def gsea_plot(ranks, term_genes, term: str = "", ax=None):
    """经典 GSEA 曲线：上为运行富集分数，下为命中基因在排序中的位置。"""
    import matplotlib.pyplot as plt

    style()
    r = _to_ranks(ranks)
    genes = r.index.to_numpy()
    w = np.abs(r.to_numpy(dtype=float))
    member = {str(g).strip().upper() for g in term_genes}
    ind = np.isin(genes, list(member))
    if not ind.any():
        raise ValueError("该基因集与排序基因无交集")
    N = len(genes)
    hit = ind * w
    run_hit = np.cumsum(hit) / hit.sum()
    run_miss = np.cumsum(~ind) / (~ind).sum()
    dev = run_hit - run_miss
    es = dev[np.argmax(np.abs(dev))]

    if ax is None:
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 4.4), sharex=True,
                                     gridspec_kw={"height_ratios": [3, 1], "hspace": 0.06})
    else:
        a1, a2 = ax
        fig = a1.figure
    x = np.arange(N)
    a1.plot(x, dev, c=_PALETTE[0], lw=1.8)
    a1.axhline(0, c="#999", lw=0.8)
    i = int(np.argmax(np.abs(dev)))
    a1.vlines(i, 0, es, color=_PALETTE[1], lw=1.2, ls="--")
    a1.text(i, es, f"  ES={es:.3f}", color=_PALETTE[1], fontsize=9,
            va="bottom" if es > 0 else "top")
    a1.set_ylabel("Running ES")
    a1.set_title(f"GSEA: {term}" if term else "GSEA", fontsize=11)
    for s in ("top", "right"):
        a1.spines[s].set_visible(False)

    a2.vlines(np.flatnonzero(ind), 0, 1, color="#333", lw=0.7)
    a2.set_yticks([])
    a2.set_xlabel("Gene rank（左=上调，右=下调）")
    a2.set_xlim(0, N)
    for s in ("top", "right", "left"):
        a2.spines[s].set_visible(False)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# 一站式入口
# ---------------------------------------------------------------------------
def enrichment(
    method: str = "ora",
    genes=None,
    ranks=None,
    gene_sets: str = "kegg",
    universe=None,
    top: int = 15,
    n_perm: int = 1000,
    min_size: int | None = None,
    max_size: int | None = None,
    run: RunContext | None = None,
) -> Result:
    """跑富集并产出表格与图。

    ``method="ora"`` 需要 ``genes``（差异基因列表）；
    ``method="gsea"`` 需要 ``ranks``（全基因排序值）。
    """
    if isinstance(gene_sets, (str, Path)) and str(gene_sets).lower().endswith((".gmt", ".gmt.gz")):
        sets_name = Path(gene_sets).name
    else:
        sets_name = "+".join(LIBRARY_LABEL.get(k, k)
                             for k in str(gene_sets).replace(",", "+").split("+"))

    if method == "ora":
        if genes is None:
            raise ValueError("ORA 需要 genes（差异基因列表）")
        df = ora(genes, gene_sets, universe=universe,
                 min_size=3 if min_size is None else min_size,
                 max_size=500 if max_size is None else max_size)
        res = Result.create(f"富集分析 ORA（{sets_name}）", run,
                            n_input=len(set(map(str, genes))), n_terms=len(df),
                            library=sets_name)
        if df.empty:
            res.warn("没有任何通路达到输出条件，检查基因名是否与基因集一致（HGNC symbol）")
            res.save()
            return res
        res.add_table("enrichment", df.round({"p": 6, "fdr": 6}))
        res.add_metric("n_significant", int((df["fdr"] < 0.05).sum()))
        res.add_metric("top_term", df.iloc[0]["term"])
        note = _ora_background_note(df, universe)
        if note:
            res.warn(note)
        res.add_text(f"输入 {res.metrics['n_input']} 个基因，检验 {len(df)} 条通路，"
                     f"FDR<0.05 命中 {res.metrics['n_significant']} 条；"
                     f"最显著：{df.iloc[0]['term']}（P={df.iloc[0]['p']:.2e}）。")
        res.add_figure(plot_enrich_bar(df, top=top), "bar")
        res.add_figure(plot_enrich_dot(df, top=top), "dot")
        res.save()
        return res

    if method == "gsea":
        if ranks is None:
            raise ValueError("GSEA 需要 ranks（全基因排序值）")
        sets = load_gene_sets(gene_sets) if isinstance(gene_sets, (str, Path)) else gene_sets
        if len(sets) > 800:
            raise ValueError(
                f"该基因集含 {len(sets)} 条通路，GSEA（每条 1000 次置换）会跑十几分钟。"
                "建议改用 kegg / hallmark，或先用指标筛选到 500 条以内再跑"
            )
        df = gsea_preranked(ranks, sets, n_perm=n_perm,
                            min_size=15 if min_size is None else min_size,
                            max_size=500 if max_size is None else max_size)
        res = Result.create(f"富集分析 GSEA（{sets_name}）", run,
                            n_genes=len(_to_ranks(ranks)), n_terms=len(df),
                            n_perm=n_perm, library=sets_name)
        if n_perm < 500:
            res.warn(f"置换次数仅 {n_perm}，p 值精度有限；发表建议 ≥1000")
        if df.empty:
            res.warn("没有通路满足大小条件；若基因数少，请调小 min_size 或换 hallmark 库")
            res.save()
            return res
        res.add_table("gsea", df.round({"ES": 4, "NES": 4, "p": 6, "fdr": 6}))
        res.add_metric("n_significant", int((df["fdr"] < 0.05).sum()))
        res.add_metric("top_term", df.iloc[0]["term"])
        res.add_text(f"检验 {len(df)} 条通路（{n_perm} 次置换），FDR<0.05 命中 "
                     f"{res.metrics['n_significant']} 条；最强富集：{df.iloc[0]['term']}"
                     f"（NES={df.iloc[0]['NES']}）。")
        res.add_figure(plot_enrich_bar(df, top=top), "bar")
        top_term = df.iloc[0]["term"]
        try:
            res.add_figure(gsea_plot(ranks, sets[top_term], top_term), "gsea_curve")
        except Exception as exc:  # 图失败不影响表
            res.warn(f"GSEA 曲线未生成：{type(exc).__name__}: {exc}")
        res.save()
        return res

    raise ValueError(f"未知富集方法 {method}（ora / gsea）")
