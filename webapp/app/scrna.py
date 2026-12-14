"""单细胞分析：10x MTX / h5ad / 表达矩阵 → QC → 归一化 → HVG → PCA → UMAP → 聚类 → 标记基因 → 四张图。

为什么不用 Scanpy：本机是 Python 3.13 + 零重依赖的机器，scanpy 会拖进 numba/igraph/leidenalg
一大串；这里用 sklearn + scipy + umap-learn 把同一套步骤实现出来，每一步都能查到中间量。
算法对应关系写在界面上：PCA 用 TruncatedSVD（稀疏、不中心化），聚类用 KMeans（Scanpy 默认 Leiden，
本机没装 igraph，故明确标成 KMeans），标记基因用 Wilcoxon 秩和检验 + log2FC。

输入三种：
1. 内置 10x 数据（data/omics/单细胞流程.zip，6 个样本，各一套 barcodes/features/matrix）；
2. 服务器上 data/ 目录里的 .h5ad（anndata 读）；
3. 细胞 × 基因的 CSV/TSV 表达矩阵。

输出四张图（与面板一致）：UMAP、DotPlot、Violin、Heatmap；另出标记基因表与坐标表，
「人工注释」页签把 cluster 改名后重画 UMAP，不重跑整条流程。
"""

from __future__ import annotations

import gzip
import json
import time
from concurrent.futures import ProcessPoolExecutor
from importlib.util import find_spec
from multiprocessing import get_context
import uuid
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import scipy.sparse as sp
from scipy.io import mmread
from scipy.stats import mannwhitneyu
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CACHE = ROOT / "var" / "cache" / "scrna"
OUT = ROOT / "var" / "output" / "scrna"
BUILTIN = DATA / "omics" / "单细胞流程.zip"

MAX_CELLS = 12000
PALETTE = ["#E4572E", "#2F80ED", "#27AE60", "#9B51E0", "#F2C94C", "#00B8D9",
           "#EB5757", "#6FCF97", "#BB6BD9", "#56CCF2", "#F2994A", "#219653"]


class ScFailed(RuntimeError):
    pass


# ---------------------------------------------------------------- 数据源

def datasets() -> dict:
    items = []
    if BUILTIN.exists():
        samples = _builtin_samples()
        items.append({
            "id": "builtin:单细胞流程", "kind": "10x", "name": "单细胞流程（内置 6 样本）",
            "detail": f"{len(samples)} 个样本：{', '.join(samples)}",
            "samples": samples, "size": BUILTIN.stat().st_size,
        })
    for fp in sorted(DATA.glob("*.h5ad")):
        items.append({"id": f"h5ad:{fp.name}", "kind": "h5ad", "name": fp.name,
                      "detail": f"{fp.stat().st_size / 1048576:.1f} MB", "samples": []})
    return {"items": items, "max_cells": MAX_CELLS}


def _builtin_samples() -> list[str]:
    try:
        with zipfile.ZipFile(BUILTIN) as z:
            names = {n.split("/")[0] for n in z.namelist() if "/" in n}
        return sorted(n for n in names if n)
    except (OSError, zipfile.BadZipFile):
        return []


def _extract_builtin(samples: list[str]) -> Path:
    """把 10x 三个文件解到缓存目录，只解一次。"""
    base = CACHE / "builtin"
    stamp = base / ".ok"
    need = [s for s in samples if not (base / s / "matrix.mtx").exists()]
    if need:
        base.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(BUILTIN) as z:
            for s in need:
                d = base / s
                d.mkdir(parents=True, exist_ok=True)
                for f, out in (("barcodes.tsv.gz", "barcodes.tsv"),
                               ("features.tsv.gz", "features.tsv"),
                               ("matrix.mtx.gz", "matrix.mtx")):
                    src = f"{s}/{f}"
                    if src in z.namelist():
                        (d / out).write_bytes(gzip.decompress(z.read(src)))
    if not stamp.exists():
        stamp.write_text("ok", encoding="utf-8")
    return base


def _read_10x(d: Path) -> tuple[sp.csr_matrix, list[str]]:
    feats = []
    with open(d / "features.tsv", encoding="utf-8", errors="ignore") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2:
                feats.append(parts[1])
            elif parts and parts[0]:
                feats.append(parts[0])
    with open(d / "matrix.mtx", "rb") as f:
        m = mmread(f)
    x = sp.csr_matrix(m.T)          # mtx 是 genes × cells
    if x.shape[1] != len(feats):
        raise ScFailed(f"{d.name}: 矩阵列数 {x.shape[1]} 与基因数 {len(feats)} 不一致")
    return x, feats


def load(source: str, samples: list[str] | None = None, max_cells: int = MAX_CELLS) -> dict:
    kind, _, name = source.partition(":")
    if kind == "builtin":
        smp = samples or _builtin_samples()
        if not smp:
            raise ScFailed("内置数据里没有样本")
        base = _extract_builtin(smp)
        mats, genes, labels = [], None, []
        for s in smp:
            x, f = _read_10x(base / s)
            if genes is None:
                genes = f
            elif f != genes:
                raise ScFailed(f"{s}: 基因名称或顺序与其他样本不同，请先对齐基因表")
            mats.append(x)
            labels += [s] * x.shape[0]
        x = sp.vstack(mats, format="csr")
        sample = np.array(labels)
        title = "内置 10x（" + "、".join(smp) + "）"
    elif kind == "h5ad":
        import anndata as ad
        fp = DATA / name
        if not fp.exists():
            raise ScFailed(f"找不到 {fp}")
        a = ad.read_h5ad(fp)
        x = sp.csr_matrix(a.X)
        genes = [str(g) for g in a.var_names]
        sample = np.array([str(s) for s in a.obs.get("sample", ["sample"] * a.n_obs)])
        title = name
    else:
        raise ScFailed("不支持的数据源")

    if x.shape[0] > max_cells:
        rng = np.random.default_rng(0)
        idx = np.sort(rng.choice(x.shape[0], max_cells, replace=False))
        x = x[idx]
        sample = sample[idx]
    return {"x": x, "genes": genes, "sample": sample, "title": title}


# ---------------------------------------------------------------- 流程

def _qc(x: sp.csr_matrix, genes: list[str], min_genes: int, min_cells: int):
    cell_ok = np.asarray((x > 0).sum(1)).ravel() >= min_genes
    x = x[cell_ok]
    gene_ok = np.asarray((x > 0).sum(0)).ravel() >= min_cells
    genes = [g for g, k in zip(genes, gene_ok) if k]
    return x[:, gene_ok], genes, int((~cell_ok).sum())


def _normalize(x: sp.csr_matrix) -> sp.csr_matrix:
    tot = np.asarray(x.sum(1)).ravel()
    tot[tot == 0] = 1
    y = sp.diags(1e4 / tot) @ x
    y = y.tocsr()
    y.data = np.log1p(y.data)
    return y


def _hvg(x: sp.csr_matrix, n: int) -> np.ndarray:
    mean = np.asarray(x.mean(0)).ravel()
    mean2 = np.asarray(x.multiply(x).mean(0)).ravel()
    var = mean2 - mean ** 2
    return np.argsort(var)[::-1][:min(n, x.shape[1])]


# Numba 编译会捕获进程内其他请求的警告。独立进程只接收降维后的矩阵，
# 避免与并发加载的 sklearn 模型互相干扰，并复用首次编译的结果。
_umap_pool = ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn"))


def _fit_umap(pcs: np.ndarray, n_neighbors: int, min_dist: float) -> np.ndarray:
    import umap
    return umap.UMAP(n_neighbors=n_neighbors, min_dist=min_dist,
                     random_state=0, n_jobs=1).fit_transform(pcs)


def run(source: str, samples: list[str] | None = None, max_cells: int = 6000,
        min_genes: int = 200, min_cells: int = 3, n_hvg: int = 2000,
        n_pcs: int = 30, n_neighbors: int = 15, min_dist: float = 0.3,
        n_clusters: int = 8) -> dict:
    t0 = time.time()
    d = load(source, samples, max_cells)
    x, genes, dropped = _qc(d["x"], d["genes"], min_genes, min_cells)
    if x.shape[0] < 50:
        raise ScFailed(f"QC 后只剩 {x.shape[0]} 个细胞，阈值太严")

    xn = _normalize(x)
    hv = _hvg(xn, n_hvg)
    sub = xn[:, hv].tocsr()
    n_pcs = int(max(2, min(n_pcs, sub.shape[1] - 1, sub.shape[0] - 1)))
    pcs = TruncatedSVD(n_components=n_pcs, random_state=0).fit_transform(sub)

    if find_spec("umap") is None:
        from sklearn.manifold import TSNE
        emb = TSNE(n_components=2, perplexity=30, random_state=0,
                   init="pca").fit_transform(pcs)
        method = "t-SNE"
        reduction = "t-SNE（未安装 UMAP，perplexity=30）"
    else:
        try:
            emb = _umap_pool.submit(_fit_umap, pcs, n_neighbors, min_dist).result()
        except ModuleNotFoundError as exc:
            raise ScFailed(f"UMAP 缺少运行依赖 {exc.name}") from exc
        method = "UMAP"
        reduction = f"UMAP（n_neighbors={n_neighbors}, min_dist={min_dist}）"

    k = int(max(2, min(n_clusters, max(2, x.shape[0] // 20))))
    cl = KMeans(n_clusters=k, n_init=10, random_state=0).fit_predict(pcs)

    genes_hvg = [genes[i] for i in hv]
    markers = _markers(sub, genes_hvg, cl, top=5)

    job = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    outdir = OUT / job
    outdir.mkdir(parents=True, exist_ok=True)
    np.save(outdir / "emb.npy", emb)
    np.save(outdir / "clusters.npy", cl)
    (outdir / "meta.json").write_text(json.dumps({
        "method": method, "n_cells": int(x.shape[0]), "n_genes": int(x.shape[1]),
        "title": d["title"], "clusters": int(k),
        "samples": sorted(set(map(str, d["sample"]))),
        "markers": markers,
    }, ensure_ascii=False), encoding="utf-8")

    figs = _figures(outdir, emb, cl, sub, genes_hvg, markers, method)

    counts = np.bincount(cl, minlength=k)
    return {
        "job": job,
        "title": d["title"],
        "method": method,
        "n_cells": int(x.shape[0]),
        "n_genes": int(x.shape[1]),
        "n_hvg": int(len(hv)),
        "n_clusters": int(k),
        "dropped_cells": dropped,
        "samples": sorted(set(map(str, d["sample"]))),
        "clusters": [{"id": i, "label": f"C{i + 1}", "n": int(counts[i])} for i in range(k)],
        "markers": markers,
        "genes": genes_hvg[:80],
        "figures": figs,
        "seconds": round(time.time() - t0, 1),
        "note": (f"降维采用 TruncatedSVD({n_pcs}) → {reduction}。在 SVD 空间用 KMeans(k={k}) 聚类。"
                 "标记基因使用单侧 Mann–Whitney U 检验，每簇全部高变基因做 BH 校正。"
                 "log2FC 按归一化后平均表达量之比计算，伪计数为 1。每簇展示前 5 个，供探索性注释。"),
    }


def _markers(sub: sp.csr_matrix, genes: list[str], cl: np.ndarray, top: int = 5) -> list[dict]:
    from scipy.stats import false_discovery_control

    out = []
    for c in range(int(cl.max()) + 1):
        mask = cl == c
        if mask.sum() < 5:
            continue
        a = sub[mask]
        b = sub[~mask]
        if b.shape[0] < 5:
            continue
        rows = []
        pvals = np.ones(len(genes))
        for j, g in enumerate(genes):
            va = np.asarray(a[:, j].todense()).ravel()
            vb = np.asarray(b[:, j].todense()).ravel()
            if va.max() <= 0:
                continue
            try:
                u, p = mannwhitneyu(va, vb, alternative="greater")
            except ValueError:
                continue
            pvals[j] = p
            lfc = np.log2((np.expm1(va).mean() + 1) / (np.expm1(vb).mean() + 1))
            if lfc <= 0:
                continue
            rows.append({"index": j, "cluster": int(c), "gene": g, "log2fc": round(float(lfc), 2),
                         "p": float(p), "pct_in": round(float((va > 0).mean() * 100), 1),
                         "pct_out": round(float((vb > 0).mean() * 100), 1),
                         "score": float(lfc) * -np.log10(max(p, 1e-300))})
        rows.sort(key=lambda x: -x["score"])
        adjusted = false_discovery_control(pvals)
        for r in rows[:top]:
            r["fdr"] = float(adjusted[r.pop("index")])
            r["p"] = f"{r['p']:.3g}"
            out.append(r)
    return out


# ---------------------------------------------------------------- 出图

def _figures(outdir: Path, emb: np.ndarray, cl: np.ndarray, sub: sp.csr_matrix,
             genes: list[str], markers: list[dict], method: str,
             labels: dict[str, str] | None = None) -> dict:
    labels = labels or {}
    k = int(cl.max()) + 1
    name_of = lambda c: labels.get(str(c)) or f"C{c + 1}"   # noqa: E731
    colors = [PALETTE[i % len(PALETTE)] for i in range(k)]

    # 图 1 UMAP
    fig, ax = plt.subplots(figsize=(6.4, 5.2), dpi=200)
    for c in range(k):
        m = cl == c
        ax.scatter(emb[m, 0], emb[m, 1], s=3.2, c=colors[c], linewidths=0,
                   alpha=.75, label=f"{name_of(c)} (n={int(m.sum())})")
        ax.text(np.median(emb[m, 0]), np.median(emb[m, 1]), name_of(c),
                fontsize=9, weight="bold", ha="center", va="center",
                fontfamily="Microsoft YaHei",
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=.65))
    ax.set_xlabel(f"{method.lower()}_1", fontsize=9)
    ax.set_ylabel(f"{method.lower()}_2", fontsize=9)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(markerscale=4, fontsize=8, frameon=False, loc="center left", bbox_to_anchor=(1.0, .5))
    fig.tight_layout()
    fig.savefig(outdir / "umap.png", facecolor="white")
    plt.close(fig)

    # 选基因：每群第一个标记
    per = {}
    for m in markers:
        per.setdefault(m["cluster"], []).append(m["gene"])
    plot_genes = []
    for c in range(k):
        for g in per.get(c, [])[:3]:
            if g not in plot_genes:
                plot_genes.append(g)
    plot_genes = plot_genes[:36]
    idx = [genes.index(g) for g in plot_genes if g in genes]
    plot_genes = [genes[i] for i in idx]
    mat = np.asarray(sub[:, idx].todense()) if idx else np.zeros((sub.shape[0], 0))

    # 图 2 DotPlot（点大小=表达比例，颜色=标准化后的平均表达）
    if plot_genes:
        mean = np.vstack([mat[cl == c].mean(0) if (cl == c).any() else np.zeros(len(idx))
                          for c in range(k)])
        pct = np.vstack([(mat[cl == c] > 0).mean(0) if (cl == c).any() else np.zeros(len(idx))
                         for c in range(k)])
        z = (mean - mean.mean(0)) / (mean.std(0) + 1e-9)
        size = lambda p: 4 + (p * 100) * 1.15           # noqa: E731  p 是 0–1 的比例

        fig = plt.figure(figsize=(max(7.0, len(plot_genes) * .30), 4.8), dpi=200)
        ax = fig.add_axes([0.10, 0.30, 0.60, 0.60])
        cax = fig.add_axes([0.725, 0.34, 0.012, 0.40])
        lax = fig.add_axes([0.815, 0.30, 0.18, 0.55])
        lax.axis("off")

        xs, ys = np.meshgrid(np.arange(len(plot_genes)), np.arange(k))
        sc = ax.scatter(xs.ravel(), ys.ravel(), s=size(pct.ravel()),
                        c=z.ravel(), cmap="YlGnBu", vmin=-1.5, vmax=1.5,
                        linewidths=.3, edgecolors="#8fa8b8")
        ax.set_xticks(range(len(plot_genes)))
        ax.set_xticklabels(plot_genes, rotation=60, ha="right", fontsize=7.5)
        ax.set_yticks(range(k))
        ax.set_yticklabels([name_of(c) for c in range(k)], fontsize=8.5)
        ax.set_xlabel("Marker genes", fontsize=9)
        ax.set_ylabel("Cell type / cluster", fontsize=9)
        ax.grid(alpha=.18)
        ax.set_xlim(-0.6, len(plot_genes) - 0.4)
        ax.set_ylim(-0.6, k - 0.4)

        cb = fig.colorbar(sc, cax=cax)
        cb.set_label("Avg expr (z)", fontsize=8, labelpad=7)
        cb.ax.tick_params(labelsize=7)

        # 尺寸图例单独画在右侧空白轴里，避免和 colorbar 抢位置
        lax.text(0.0, 1.02, "Percent Expressed", fontsize=8.5, weight="bold",
                 transform=lax.transAxes, va="bottom")
        for i, pc_val in enumerate((25, 50, 75)):
            y = 0.72 - i * 0.24
            lax.scatter([0.12], [y], s=size(pc_val / 100), c="#9aa5b1",
                        edgecolors="#6b7280", linewidths=.4, transform=lax.transAxes)
            lax.text(0.30, y, f"{pc_val}%", fontsize=8, va="center", transform=lax.transAxes)
        fig.savefig(outdir / "dotplot.png", facecolor="white")
        plt.close(fig)

        # 图 3 Violin：取前 6 个基因
        vg = plot_genes[:6]
        vidx = [genes.index(g) for g in vg]
        vmat = np.asarray(sub[:, vidx].todense())
        fig, axes = plt.subplots(1, len(vg), figsize=(max(6.4, len(vg) * 1.35), 3.6),
                                 dpi=200, sharey=True)
        if len(vg) == 1:
            axes = [axes]
        for a, g, j in zip(axes, vg, range(len(vg))):
            data = [vmat[cl == c, j] for c in range(k) if (cl == c).any()]
            parts = a.violinplot(data, showextrema=False, widths=.85)
            for i, body in enumerate(parts["bodies"]):
                body.set_facecolor(colors[i % len(colors)])
                body.set_alpha(.75)
                body.set_edgecolor("white")
            a.set_title(g, fontsize=9, style="italic")
            a.set_xticks(range(1, len(data) + 1))
            a.set_xticklabels([name_of(c) for c in range(k) if (cl == c).any()],
                              rotation=90, fontsize=6.5)
            a.grid(axis="y", alpha=.15)
            a.set_xlabel("")
        axes[0].set_ylabel("Expression (log1p CP10K)", fontsize=8)
        fig.tight_layout()
        fig.savefig(outdir / "violin.png", facecolor="white")
        plt.close(fig)

        # 图 4 Heatmap：聚类平均表达 z-score
        fig, ax = plt.subplots(figsize=(max(6.0, len(plot_genes) * .24), 3.9), dpi=200)
        im = ax.imshow(z, aspect="auto", cmap="viridis", vmin=-1.8, vmax=1.8)
        ax.set_xticks(range(len(plot_genes)))
        ax.set_xticklabels(plot_genes, rotation=60, ha="right", fontsize=6.8, style="italic")
        ax.set_yticks(range(k))
        ax.set_yticklabels([name_of(c) for c in range(k)], fontsize=8.5)
        cb = fig.colorbar(im, ax=ax, fraction=.026, pad=.02)
        cb.set_label("score (z)", fontsize=8)
        cb.ax.tick_params(labelsize=7)
        ax.set_title("Cluster mean expression", fontsize=9)
        fig.tight_layout()
        fig.savefig(outdir / "heatmap.png", facecolor="white")
        plt.close(fig)
    else:
        for f in ("dotplot.png", "violin.png", "heatmap.png"):
            (outdir / f).write_bytes(b"")

    return {k2: f"/api/tools/scrna/fig/{outdir.name}/{k2}.png"
            for k2 in ("umap", "dotplot", "violin", "heatmap")}


def annotate(job: str, mapping: dict[str, str]) -> dict:
    outdir = OUT / (job or "").replace("..", "")
    meta_fp = outdir / "meta.json"
    if not meta_fp.exists():
        raise FileNotFoundError("分析结果不存在，先跑一次分析")
    meta = json.loads(meta_fp.read_text(encoding="utf-8"))
    emb = np.load(outdir / "emb.npy")
    cl = np.load(outdir / "clusters.npy")

    # 重画 UMAP 需要表达矩阵；标记基因图沿用上一轮，不重算
    figs = {k: f"/api/tools/scrna/fig/{outdir.name}/{k}.png" for k in
            ("umap", "dotplot", "violin", "heatmap")}
    fig, ax = plt.subplots(figsize=(6.4, 5.2), dpi=200)
    k = int(cl.max()) + 1
    for c in range(k):
        m = cl == c
        label = mapping.get(str(c)) or f"C{c + 1}"
        ax.scatter(emb[m, 0], emb[m, 1], s=3.2, c=PALETTE[c % len(PALETTE)],
                   linewidths=0, alpha=.75, label=f"{label} (n={int(m.sum())})")
        ax.text(np.median(emb[m, 0]), np.median(emb[m, 1]), label, fontsize=9, weight="bold",
                ha="center", va="center", fontfamily="Microsoft YaHei",
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=.65))
    ax.set_xlabel(f"{meta['method'].lower()}_1", fontsize=9)
    ax.set_ylabel(f"{meta['method'].lower()}_2", fontsize=9)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(markerscale=4, fontsize=8, frameon=False, loc="center left", bbox_to_anchor=(1.0, .5))
    fig.tight_layout()
    fig.savefig(outdir / "umap.png", facecolor="white")
    plt.close(fig)
    return {"job": job, "figure": figs["umap"],
            "clusters": [{"id": c, "label": mapping.get(str(c)) or f"C{c + 1}"} for c in range(k)]}


def save_upload(filename: str, data: bytes) -> dict:
    """上传 h5ad 到 data/ 目录并登记；只收 .h5ad，别的格式请走 10x 三件套。"""
    name = Path(filename or "").name
    if not name.lower().endswith(".h5ad"):
        raise ScFailed("只接受 .h5ad；10x 三件套请放到 data/ 下的子目录后告诉我，我登记成本地数据源")
    if len(data) > 800 * 1024 * 1024:
        raise ScFailed("文件超过 800 MB")
    fp = DATA / name
    DATA.mkdir(parents=True, exist_ok=True)
    fp.write_bytes(data)
    return {"ok": True, "id": f"h5ad:{name}", "bytes": len(data)}


def figure(job: str, name: str) -> Path:
    fp = OUT / job.replace("..", "").replace("/", "") / name.replace("..", "").replace("/", "")
    if not fp.exists() or fp.suffix.lower() != ".png" or fp.stat().st_size < 100:
        raise FileNotFoundError(name)
    return fp


def manifest() -> dict:
    return {
        "max_cells": MAX_CELLS,
        "datasets": datasets(),
        "steps": [
            ["QC", "细胞 ≥ 200 基因；基因 ≥ 3 个细胞"],
            ["归一化", "每细胞 1e4 计数 + log1p"],
            ["HVG", "按方差选取指定数量的高变基因"],
            ["降维", "TruncatedSVD → UMAP，参数取自上方表单"],
            ["聚类", "KMeans（Leiden 需 igraph，本机未装）"],
            ["标记基因", "Wilcoxon 秩和（cluster vs 其余）+ log2FC"],
        ],
        "unavailable": {"seurat": "Seurat 走 R，本机未装 R 环境；对应能力用本页 Python 流程实现"},
    }
