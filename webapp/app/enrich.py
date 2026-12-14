"""GO / KEGG 富集分析：本地超几何检验，注释库离线缓存。

数据源（首次自动下载，之后直接读缓存）：

| 库 | 文件 | 来源 |
|---|---|---|
| KEGG 通路 | `path_list.txt` / `link.txt` | rest.kegg.jp（Homo sapiens） |
| Entrez→symbol | `hgnc.txt` | HGNC complete set（17 MB，44566 条） |
| GO 注释 | `goa_human.gaf.gz` | EBI GOA（goa_human，11 MB） |
| GO 本体 | `go-basic.obo` | geneontology.org（31 MB） |

口径：
- 背景（universe）= 注释库里出现过的全部人类基因，不是全基因组——否则 p 值会系统性偏小
- 检验 = 超几何右尾，`scipy.stats.hypergeom.sf(k-1, M, n, N)`
- 多重比较 = Benjamini-Hochberg（自己实现，不依赖 statsmodels）
- GO 富集按 BP / CC / MF 三个分支分开出表，混在一起没有意义

一个必须记住的限制：GOA 的注释带证据码，这里不区分 IEA（电子推断）与实验证据。
做机制结论时应只看有实验证据的条目，这张表只用来定位方向。
"""

from __future__ import annotations

import gzip
import pickle
import re
import subprocess
import time
from uuid import uuid4
from pathlib import Path

import numpy as np
from scipy.stats import hypergeom

LIB = Path(__file__).resolve().parents[2] / "var" / "cache" / "enrich"
CACHE = LIB / "parsed.pkl"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

KEGG_FILES = {
    "path_list.txt": "https://rest.kegg.jp/list/pathway/hsa",
    "link.txt": "https://rest.kegg.jp/link/hsa/pathway",
}
#: KEGG 的 /list/hsa 约 3 MB，实测多次下载都在 784 KB 处被截断（AKT1 等常见基因缺失），
#: 因此 Entrez→symbol 改用 HGNC 官方表，链路是 KEGG 的 hsa:<Entrez> → HGNC → symbol。
HGNC_URL = "https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt"
GO_GAF = "https://ftp.ebi.ac.uk/pub/databases/GO/goa/HUMAN/goa_human.gaf.gz"
# 直链，少一次 302；32 MB，不给足时间是下不完的（300 秒那次实测只到 60%）
GO_OBO = "https://current.geneontology.org/ontology/go-basic.obo"

MAX_GENES = 2000
MIN_TERM_SIZE = 3
MAX_TERM_SIZE = 1000


def library_status() -> dict:
    def ok(p: Path) -> bool:
        return p.exists() and p.stat().st_size > 1000

    files = {k: ok(LIB / k) for k in KEGG_FILES}
    files["hgnc.txt"] = ok(LIB / "hgnc.txt")
    go = ok(LIB / "goa_human.gaf.gz") and ok(LIB / "go-basic.obo")
    return {
        "dir": str(LIB),
        "kegg": all(v for k, v in files.items() if k != "hgnc.txt") and files["hgnc.txt"],
        "go": go,
        "parsed": CACHE.exists(),
        "detail": {**files, "goa_human.gaf.gz": ok(LIB / "goa_human.gaf.gz"),
                   "go-basic.obo": ok(LIB / "go-basic.obo")},
    }


def _download(url: str, target: Path, timeout: int = 300) -> bool:
    if target.exists() and target.stat().st_size > 1000:
        return True
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["curl", "-sL", "-A", UA, "--max-time", str(timeout - 10),
                        url, "-o", str(target)],
                       capture_output=True, timeout=timeout)
    except Exception:
        return False
    return target.exists() and target.stat().st_size > 1000


def ensure_library(progress=None) -> dict:
    """缺什么下什么。返回每项是否就绪。"""
    out = {}
    for name, url in KEGG_FILES.items():
        if progress:
            progress(f"检查 KEGG {name}")
        out[name] = _download(url, LIB / name, timeout=180)
        time.sleep(1.2)                      # KEGG 限 3 请求/秒
    if progress:
        progress("检查 GO 注释（11 MB）")
    out["goa"] = _download(GO_GAF, LIB / "goa_human.gaf.gz", timeout=600)
    if progress:
        progress("检查 GO 本体（31 MB）")
    out["obo"] = _download(GO_OBO, LIB / "go-basic.obo", timeout=1800)
    if progress:
        progress("检查基因符号映射（HGNC，17 MB）")
    out["hgnc"] = _download(HGNC_URL, LIB / "hgnc.txt", timeout=600)
    return out


def _entrez_map() -> dict[str, str]:
    """Entrez Gene ID → 基因符号。用 HGNC 官方表；KEGG 的 hsa 编号就是 Entrez ID。"""
    sym: dict[str, str] = {}
    fp = LIB / "hgnc.txt"
    if not fp.exists():
        return sym
    import csv
    with fp.open(encoding="utf-8", errors="ignore") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            e = (row.get("entrez_id") or "").strip()
            s = (row.get("symbol") or "").strip()
            if e and s and e not in sym:
                sym[e] = s.upper()
    return sym


def _parse_kegg() -> dict:
    sym = _entrez_map()

    names: dict[str, str] = {}
    for ln in (LIB / "path_list.txt").read_text(encoding="utf-8", errors="ignore").splitlines():
        if "\t" not in ln:
            continue
        pid, nm = ln.split("\t", 1)
        names[pid.replace("path:", "")] = nm.split(" - Homo sapiens")[0].strip()

    pathways: dict[str, set[str]] = {}
    for ln in (LIB / "link.txt").read_text(encoding="utf-8", errors="ignore").splitlines():
        if "\t" not in ln:
            continue
        pid, gid = ln.split("\t", 1)
        pid = pid.replace("path:", "")
        g = sym.get(gid.strip().replace("hsa:", ""))
        if g:
            pathways.setdefault(pid, set()).add(g)
    return {"names": names, "sets": pathways}


def _parse_obo() -> dict:
    """只取 term 的 name 与 namespace，以及 is_a（用于后续可能的层级扩展）。"""
    terms: dict[str, dict] = {}
    cur = None
    for ln in (LIB / "go-basic.obo").read_text(encoding="utf-8", errors="ignore").splitlines():
        if ln.startswith("id: GO:"):
            cur = ln[4:].strip()
            terms[cur] = {"name": "", "ns": ""}
        elif cur and ln.startswith("name: "):
            terms[cur]["name"] = ln[6:].strip()
        elif cur and ln.startswith("namespace: "):
            terms[cur]["ns"] = ln[11:].strip()
        elif ln.startswith("["):        # 进入 typedef 等其他段
            cur = None
    return terms


def _parse_gaf() -> dict[str, set[str]]:
    """gene symbol → GO ID。跳过 NOT 限定，只留正向注释。"""
    out: dict[str, set[str]] = {}
    fp = LIB / "goa_human.gaf.gz"
    with gzip.open(fp, "rt", encoding="utf-8", errors="ignore") as fh:
        for ln in fh:
            if ln.startswith("!"):
                continue
            f = ln.rstrip("\n").split("\t")
            if len(f) < 9:
                continue
            qual, go_id, sym = f[3], f[4], f[2]
            if not go_id.startswith("GO:"):
                continue
            if "NOT" in qual:
                continue
            s = sym.upper()
            out.setdefault(go_id, set()).add(s)
    return out


def load_library() -> dict:
    """解析三份库并缓存成 pickle，后续调用毫秒级。"""
    newest = max((LIB / f).stat().st_mtime for f in ("link.txt", "hgnc.txt")
                 if (LIB / f).exists())
    if CACHE.exists() and CACHE.stat().st_mtime > newest:
        try:
            return pickle.loads(CACHE.read_bytes())
        except Exception:
            pass
    kegg = _parse_kegg()
    terms = _parse_obo()
    go = _parse_gaf()
    # 只保留有名字的 GO term，避免输出一堆裸 ID
    go = {g: s for g, s in go.items() if g in terms and terms[g]["name"]}
    data = {"kegg": kegg, "go_terms": terms, "go_sets": go,
            "built": time.strftime("%Y-%m-%d %H:%M")}
    CACHE.write_bytes(pickle.dumps(data, protocol=4))
    return data


def _bh(pvals: list[float]) -> list[float]:
    n = len(pvals)
    if n == 0:
        return []
    order = np.argsort(pvals)
    q = np.empty(n, dtype=float)
    prev = 1.0
    for rank, idx in enumerate(order[::-1], start=1):
        val = pvals[int(idx)] * n / (n - rank + 1)
        prev = min(prev, val)
        q[int(idx)] = min(prev, 1.0)
    return [float(x) for x in q]


def _enrich(genes: set[str], sets: dict[str, set[str]], labels: dict[str, str],
            universe: set[str], ns_filter: dict[str, str] | None = None) -> list[dict]:
    N = len(genes & universe)
    if N < 2:
        return []
    M = len(universe)
    rows = []
    pvals = []
    for key, members in sets.items():
        mem = members & universe
        n = len(mem)
        if n < MIN_TERM_SIZE or n > MAX_TERM_SIZE:
            continue
        hit = genes & mem
        k = len(hit)
        # 先按预设大小确定检验族，展示所需的最小命中数不能缩小 BH 分母。
        p = float(hypergeom.sf(k - 1, M, n, N)) if k else 1.0
        pvals.append(p)
        if k < 2:
            continue
        row = {"id": key, "term": labels.get(key, key), "overlap": k,
               "term_size": n, "input_size": N, "p": p,
               "genes": sorted(hit),
               # clusterProfiler 同名的四个衍生列，公式写在这里，便于逐格核对
               "gene_ratio": f"{k}/{N}",
               "bg_ratio": f"{n}/{M}",
               "rich_factor": round(k / n, 4) if n else 0.0,
               "fold_enrichment": round((k / N) / (n / M), 3) if n and N and M else 0.0}
        if ns_filter:
            row["namespace"] = ns_filter.get(key, "")
        rows.append((len(pvals) - 1, row))
    qs = _bh(pvals)
    rows = [dict(row, fdr=qs[index], n_tested=len(pvals)) for index, row in rows]
    rows.sort(key=lambda r: (r["p"], -r["overlap"]))
    return rows


def run(genes: list[str], kind: str = "kegg", max_terms: int = 60) -> dict:
    if kind not in {"go", "kegg"}:
        raise ValueError("请选择 GO 或 KEGG")
    st = library_status()
    if kind == "kegg" and not st["kegg"]:
        raise RuntimeError("KEGG 注释库未就绪，请先初始化")
    if kind == "go" and not (st["go"] and st["parsed"]):
        raise RuntimeError("GO 注释库未就绪，请先初始化")

    gl = list(dict.fromkeys(g.strip().upper() for g in genes if g and g.strip()))
    if not 2 <= len(gl) <= MAX_GENES:
        raise ValueError(f"请输入 2 至 {MAX_GENES} 个不同的基因符号")

    lib = load_library()
    data = set(gl)
    if kind == "kegg":
        sets = lib["kegg"]["sets"]
        labels = lib["kegg"]["names"]
        universe = set().union(*sets.values()) if sets else set()
        rows = _enrich(data, sets, labels, universe)
        job = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:10]
        return {"kind": "kegg", "rows": rows[:max_terms], "all_rows": rows, "n_terms": len(rows),
                "n_input": len(gl), "n_mapped": len(data & universe),
                "universe": len(universe), "built": lib.get("built", ""),
                "job": job, "figures": _plot("kegg", rows[:max_terms], job)}

    terms = lib["go_terms"]
    sets = lib["go_sets"]
    ns = {g: terms[g]["ns"] for g in terms}
    labels = {g: terms[g]["name"] for g in terms}
    universe = set().union(*sets.values()) if sets else set()
    rows = _enrich(data, sets, labels, universe, ns)
    by_ns = {}
    for r in rows:
        by_ns.setdefault(r["namespace"] or "other", []).append(r)
    job = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:10]
    return {"kind": "go", "by_namespace": by_ns, "rows": rows[:max_terms],
            "n_terms": len(rows), "n_input": len(gl), "n_mapped": len(data & universe),
            "universe": len(universe), "built": lib.get("built", ""),
            "ns_counts": {k: len(v) for k, v in by_ns.items()},
            "job": job, "figures": _plot("go", rows[:max_terms], job)}


FIGDIR = Path(__file__).resolve().parents[2] / "var" / "output" / "enrich"


def _plot(kind: str, rows: list[dict], job: str) -> dict:
    """四张图：条形、气泡、基因-条目网络（KEGG 另给条目-条目相似网络，对应面板的 EMAP）。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import networkx as nx

    plt.rcParams["font.family"] = ["Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    out = FIGDIR / job
    out.mkdir(parents=True, exist_ok=True)
    top = [r for r in rows if r.get("fdr") is not None][:15]
    if not top:
        return {}
    figs = {}
    names = [r["term"][:46] for r in top][::-1]
    counts = [r["overlap"] for r in top][::-1]
    fdr = [max(r["fdr"], 1e-300) for r in top][::-1]
    colors = [-np.log10(v) for v in fdr]

    # 图 A 条形：命中基因数，颜色 -log10 FDR
    fig, ax = plt.subplots(figsize=(7.2, max(3.2, 0.34 * len(top))), dpi=200)
    sc = ax.barh(names, counts, color=plt.cm.viridis(
        np.array(colors) / (max(colors) + 1e-9)))
    ax.set_xlabel("命中基因数", fontsize=9)
    ax.tick_params(labelsize=7.5)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    cb = fig.colorbar(plt.cm.ScalarMappable(cmap="viridis",
                                            norm=plt.Normalize(0, max(colors))),
                      ax=ax, fraction=.03, pad=.02)
    cb.set_label("-log10(FDR)", fontsize=8)
    cb.ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(out / "bar.png", facecolor="white")
    plt.close(fig)

    # 图 B 气泡：x=GeneRatio，y=条目，点大小=count，颜色=p.adjust
    ratio = [r["overlap"] / max(r["input_size"], 1) for r in top][::-1]
    fig, ax = plt.subplots(figsize=(7.0, max(3.2, 0.34 * len(top))), dpi=200)
    s2 = ax.scatter(ratio, range(len(top)), s=[12 + c * 9 for c in counts],
                    c=colors, cmap="viridis", edgecolors="#5b6b7a", linewidths=.4)
    ax.set_yticks(range(len(top)))
    ax.set_yticklabels(names, fontsize=7.5)
    ax.set_xlabel("GeneRatio", fontsize=9)
    ax.grid(alpha=.18)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    cb = fig.colorbar(s2, ax=ax, fraction=.03, pad=.02)
    cb.set_label("-log10(FDR)", fontsize=8)
    cb.ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(out / "dot.png", facecolor="white")
    plt.close(fig)
    figs["bar"] = f"/api/tools/enrich/fig/{job}/bar.png"
    figs["dot"] = f"/api/tools/enrich/fig/{job}/dot.png"

    # 图 C 基因-条目二部网络（前 8 个条目）
    g = nx.Graph()
    for i, r in enumerate(top[:8]):
        t = f"T{i}"
        g.add_node(t, kind="term", label=r["term"][:28])
        for gene in r["genes"][:8]:
            g.add_node(gene, kind="gene")
            g.add_edge(t, gene)
    if g.number_of_edges():
        pos = nx.spring_layout(g, k=0.55, seed=3, iterations=60)
        fig, ax = plt.subplots(figsize=(6.6, 5.0), dpi=200)
        terms = [n for n, d in g.nodes(data=True) if d["kind"] == "term"]
        genes = [n for n, d in g.nodes(data=True) if d["kind"] == "gene"]
        nx.draw_networkx_edges(g, pos, ax=ax, alpha=.25, width=.7)
        nx.draw_networkx_nodes(g, pos, nodelist=terms, ax=ax, node_size=520,
                               node_color="#2F80ED", edgecolors="white")
        nx.draw_networkx_nodes(g, pos, nodelist=genes, ax=ax, node_size=90,
                               node_color="#F2994A", edgecolors="white")
        nx.draw_networkx_labels(g, pos, ax=ax, font_size=6.5,
                                labels={n: (g.nodes[n].get("label") or n)[:22] for n in terms},
                                font_color="white", font_family="Microsoft YaHei")
        nx.draw_networkx_labels(g, pos, ax=ax, font_size=6,
                                labels={n: n for n in genes}, font_color="#334155")
        ax.set_axis_off()
        fig.tight_layout(pad=0.2)
        fig.savefig(out / "net.png", facecolor="white")
        plt.close(fig)
        figs["net"] = f"/api/tools/enrich/fig/{job}/net.png"

    # 图 D 条目-条目相似网络（仅 KEGG，对应面板 EMAP）：两通路共享基因的 Jaccard
    if kind == "kegg":
        h = nx.Graph()
        sets = {r["id"]: set(r["genes"]) for r in top[:12]}
        for a in sets:
            for b in sets:
                if a >= b:
                    continue
                inter = len(sets[a] & sets[b])
                if not inter:
                    continue
                jac = inter / len(sets[a] | sets[b])
                if jac >= 0.08:
                    h.add_edge(a, b, weight=jac)
        if h.number_of_edges():
            lab = {r["id"]: r["term"][:24] for r in top}
            pos = nx.spring_layout(h, k=0.9, seed=5, iterations=80, weight="weight")
            fig, ax = plt.subplots(figsize=(6.6, 4.8), dpi=200)
            nx.draw_networkx_edges(h, pos, ax=ax, alpha=.35,
                                   width=[1 + 3 * d["weight"] for _, _, d in h.edges(data=True)])
            nx.draw_networkx_nodes(h, pos, ax=ax, node_size=420, node_color="#27AE60",
                                   edgecolors="white")
            nx.draw_networkx_labels(h, pos, ax=ax, font_size=6.2,
                                    labels={n: lab.get(n, n) for n in h.nodes()},
                                    font_color="white", font_family="Microsoft YaHei")
            ax.set_axis_off()
            fig.tight_layout(pad=0.2)
            fig.savefig(out / "emap.png", facecolor="white")
            plt.close(fig)
            figs["emap"] = f"/api/tools/enrich/fig/{job}/emap.png"
    return figs


def manifest() -> dict:
    st = library_status()
    return {"status": st, "max_genes": MAX_GENES,
            "kegg_url": "https://www.kegg.jp/pathway/",
            "go_url": "https://www.ebi.ac.uk/QuickGO/term/",
            "note": "背景为注释库中出现的全部人类基因；检验为超几何右尾，FDR 为 Benjamini-Hochberg"}
