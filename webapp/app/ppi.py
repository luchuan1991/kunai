"""蛋白互作网络（PPI）：STRING 查询 + 网络指标 + 两种布局出图。

数据来源：STRING v12 的 network API（required_score 取 150/400/700/900，对应 combined score）。

分析口径：
- 只用 `preferredName`（基因符号），不用 STRING 内部 ID，输出才能和靶点表对上
- degree = 直接相连的互作数（与 TCMSP 一致），另算 betweenness 供参考
- Top N 核心靶点 = 按 degree 降序取前 N，**同时保留子图内的边**（不是只留星形边）
- 孤立节点（degree=0）不进入 Top N，也不会出现在图里

出两张图：
1. 环形图：节点沿圆周排列，边为弧线——节点多时能看出整体连通结构，边缘的「梳齿」就是低度节点
2. 力导向图：节点大小随 degree，DEG 模式下按 log2FC 着色（红上调 / 绿下调）

SVG 的文字用 `svg.fonttype='none'`，浏览器按系统字体渲染，可在 Illustrator 里改字。
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
from matplotlib.patches import FancyArrowPatch

ROOT = Path(__file__).resolve().parents[2]
FIGDIR = ROOT / "var" / "output" / "ppi"
CACHE = ROOT / "var" / "cache" / "ppi"
CACHE_DAYS = 7

API = "https://string-db.org/api/tsv/network"
MAX_GENES = 500
MAX_EDGES = 20000
LEVELS = {"low": 150, "medium": 400, "high": 700, "highest": 900}


class PPIFailed(RuntimeError):
    pass


def parse_gene_csv(text: str) -> tuple[list[str], dict[str, dict]]:
    """读 CSV。兼容 `gene` / `Gene` / `symbol` 列；若带 log2FoldChange 则顺手取表达量。"""
    text = (text or "").strip()
    if not text:
        raise ValueError("CSV 内容为空")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise ValueError("CSV 没有数据行")
    cols = {c.strip().lower(): c for c in rows[0].keys() if c}

    gene_col = None
    for cand in ("gene", "genes", "symbol", "gene_name", "genesymbol", "target"):
        if cand in cols:
            gene_col = cols[cand]
            break
    if gene_col is None:
        # 退一步：只有一列时直接当基因列
        if len(cols) == 1:
            gene_col = list(rows[0].keys())[0]
        else:
            raise ValueError("CSV 中找不到基因列（需包含 gene / symbol / Gene 之一）")

    lfc_col = next((cols[k] for k in ("log2foldchange", "log2fc", "logfc") if k in cols), None)
    chg_col = next((cols[k] for k in ("change", "regulation", "direction") if k in cols), None)

    genes: list[str] = []
    extra: dict[str, dict] = {}
    for r in rows:
        g = (r.get(gene_col) or "").strip()
        if not g or not g.isascii():
            continue
        g = g.upper()
        if g not in genes:
            genes.append(g)
        rec = {}
        if lfc_col:
            try:
                rec["log2fc"] = float(r.get(lfc_col) or "")
            except ValueError:
                pass
        if chg_col:
            v = (r.get(chg_col) or "").strip().lower()
            if v:
                rec["change"] = v
        if rec:
            extra[g] = rec
    if not genes:
        raise ValueError("没有解析出有效基因符号")
    return genes[:MAX_GENES], extra


def _cache_key(genes: list[str], score: int, species: int) -> str:
    raw = "|".join(sorted(genes)) + f"|{score}|{species}"
    return hashlib.md5(raw.encode()).hexdigest()[:16]


def _http(url: str) -> str:
    """先 urllib，失败退回 curl。这台机器走代理隧道，urllib 偶尔吃 502，curl 能过。"""
    last = ""
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "kunai-platform/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", errors="ignore")
        except Exception as exc:
            last = type(exc).__name__
        time.sleep(1.5)
    try:
        out = subprocess.run(["curl", "-sL", "--max-time", "75", "-A", "kunai-platform/1.0", url],
                             capture_output=True, timeout=90)
        if out.returncode == 0 and out.stdout:
            return out.stdout.decode("utf-8", errors="ignore")
    except Exception as exc:
        last = type(exc).__name__
    raise PPIFailed(f"STRING 查询失败（{last}）。网络或代理异常，稍后重试；"
                    f"已分析的基因组合会被缓存，重复分析不再联网")


def fetch_network(genes: list[str], required_score: int = 400, species: int = 9606) -> list[dict]:
    """调 STRING，带 7 天缓存。一次最多 2000 个 identifier，这里上游已限 500。"""
    if not genes:
        return []
    CACHE.mkdir(parents=True, exist_ok=True)
    key = _cache_key(genes, required_score, species)
    fp = CACHE / f"{key}.json"
    if fp.exists() and (time.time() - fp.stat().st_mtime) < CACHE_DAYS * 86400:
        try:
            return json.loads(fp.read_text(encoding="utf-8"))
        except ValueError:
            pass

    q = urllib.parse.urlencode({
        "identifiers": "\r".join(genes),
        "species": species,
        "required_score": required_score,
        "caller_identity": "kunai-platform",
    })
    raw = _http(f"{API}?{q}")
    if not raw.strip() or raw.lstrip().startswith("<"):
        raise PPIFailed("STRING 返回为空或格式异常（基因符号可能无法识别）")

    edges = []
    rd = csv.DictReader(io.StringIO(raw), delimiter="\t")
    for row in rd:
        a = (row.get("preferredName_A") or "").strip()
        b = (row.get("preferredName_B") or "").strip()
        try:
            sc = float(row.get("score") or 0)
        except ValueError:
            continue
        if a and b and a != b:
            edges.append({"a": a, "b": b, "score": sc})
        if len(edges) >= MAX_EDGES:
            break
    try:
        fp.write_text(json.dumps(edges, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return edges


def build_graph(edges: list[dict], genes: list[str]) -> nx.Graph:
    G = nx.Graph()
    G.add_nodes_from(genes)
    for e in edges:
        G.add_edge(e["a"], e["b"], weight=e["score"])
    return G


def _style() -> None:
    matplotlib.rcParams.update({
        "font.family": "Arial", "font.size": 8,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })


def draw_circular(G: nx.Graph, deg: dict, out: Path, extra: dict, label_top: int = 25) -> None:
    _style()
    nodes = sorted(G.nodes(), key=lambda n: (-deg.get(n, 0), n))
    n = len(nodes)
    if n == 0:
        raise PPIFailed("网络没有节点")
    ang = np.linspace(np.pi / 2, np.pi / 2 - 2 * np.pi, n, endpoint=False)
    pos = {nd: (np.cos(a), np.sin(a)) for nd, a in zip(nodes, ang)}

    fig, ax = plt.subplots(figsize=(6.2, 6.2))
    fig.subplots_adjust(left=0.04, right=0.78, top=0.97, bottom=0.03)
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_xlim(-1.24, 1.24); ax.set_ylim(-1.42, 1.24)

    ws = [G[u][v]["weight"] for u, v in G.edges()]
    if ws:
        w0, w1 = min(ws), max(ws)
    else:
        w0 = w1 = 1.0
    for u, v, d in G.edges(data=True):
        t = (d["weight"] - w0) / max(w1 - w0, 1e-9)
        ax.add_patch(FancyArrowPatch(pos[u], pos[v], arrowstyle="-",
                                     connectionstyle="arc3,rad=0.18",
                                     lw=0.35 + 0.95 * t,
                                     color="#C0392B" if d["weight"] >= 0.7 else "#7FA6C9",
                                     alpha=0.30 + 0.35 * t, shrinkA=2, shrinkB=2, zorder=1))

    dmax = max(deg.values()) if deg else 1
    for nd, a in zip(nodes, ang):
        x, y = pos[nd]
        c = "#2F80ED"
        if nd in extra:
            ch = (extra[nd].get("change") or "").lower()
            lfc = extra[nd].get("log2fc")
            if ch == "up" or (lfc is not None and lfc > 0):
                c = "#C0392B"
            elif ch == "down" or (lfc is not None and lfc < 0):
                c = "#2E7D32"
        ax.scatter([x], [y], s=8 + 92 * (deg.get(nd, 0) / max(dmax, 1)),
                   c=c, edgecolors="white", linewidths=0.5, zorder=3)

    for i, (nd, a) in enumerate(zip(nodes, ang)):
        if deg.get(nd, 0) < deg.get(nodes[min(label_top, len(nodes) - 1)], 0) and i > label_top:
            continue
        # 接近正上/正下的节点不旋转：转 180° 会让文字倒置，读起来比不旋转更差
        if abs(np.cos(a)) < 0.34:
            ax.text(np.cos(a) * 1.075, np.sin(a) * 1.11, nd, rotation=0,
                    ha="center", va="bottom" if np.sin(a) > 0 else "top",
                    fontsize=4.4, color="#334155", zorder=4)
        else:
            rot = np.degrees(a)
            ha = "left"
            if np.cos(a) < 0:
                rot += 180
                ha = "right"
            ax.text(np.cos(a) * 1.075, np.sin(a) * 1.075, nd, rotation=rot,
                    rotation_mode="anchor", ha=ha, va="center", fontsize=4.4,
                    color="#334155", zorder=4)

    # 图例：节点大小 = degree，颜色 = 上下调
    axl = fig.add_axes([0.80, 0.33, 0.18, 0.34])
    axl.set_xlim(0, 1); axl.set_ylim(0, 1); axl.axis("off")
    axl.text(0, 0.96, "Degree", fontsize=7.5, fontweight="bold", va="top")
    for i, frac in enumerate((0.15, 0.5, 1.0)):
        axl.scatter([0.09], [0.78 - i * 0.13], s=8 + 92 * frac, c="#2F80ED",
                    edgecolors="white", linewidths=0.5)
        axl.text(0.2, 0.78 - i * 0.13, str(int(round(dmax * frac))), fontsize=6.5, va="center")
    if extra:
        axl.text(0, 0.40, "Regulation", fontsize=7.5, fontweight="bold", va="top")
        for i, (lab, c) in enumerate((("up", "#C0392B"), ("down", "#2E7D32"))):
            axl.scatter([0.09], [0.22 - i * 0.11], s=26, c=c, edgecolors="white", linewidths=0.5)
            axl.text(0.2, 0.22 - i * 0.11, lab, fontsize=6.5, va="center")
    ax.text(0, -1.34, f"Top {G.number_of_nodes()} hub proteins · {G.number_of_edges()} interactions",
            ha="center", fontsize=7, color="#64748b")

    fig.savefig(out, format="svg", facecolor="white")
    plt.close(fig)


def draw_network(G: nx.Graph, deg: dict, out: Path, extra: dict) -> None:
    _style()
    fig, ax = plt.subplots(figsize=(6.4, 5.6))
    fig.subplots_adjust(left=0.03, right=0.98, top=0.95, bottom=0.03)
    ax.axis("off")
    if G.number_of_nodes() == 1:
        pos = {list(G.nodes())[0]: (0, 0)}
    else:
        pos = nx.spring_layout(G, k=0.9 / np.sqrt(max(G.number_of_nodes(), 2)),
                               iterations=180, seed=42, weight="weight")

    # 归一化到 [-1,1] 铺满画布：spring_layout 会把叶节点甩得很远，不做缩放会留下大片空白
    xs0 = np.array([pos[n][0] for n in G])
    ys0 = np.array([pos[n][1] for n in G])
    cx, cy = (xs0.max() + xs0.min()) / 2, (ys0.max() + ys0.min()) / 2
    span = max(xs0.max() - xs0.min(), ys0.max() - ys0.min(), 1e-6)
    def _compress(v):
        # 幂次压缩：极端坐标（只连一两条边的叶节点）收进来，避免主网络被挤到一角
        return float(np.sign(v) * (abs(v) ** 0.82))

    pos = {n: (_compress((pos[n][0] - cx) / span * 2), _compress((pos[n][1] - cy) / span * 2))
           for n in G}

    ws = [G[u][v]["weight"] for u, v in G.edges()]
    w0, w1 = (min(ws), max(ws)) if ws else (1.0, 1.0)
    for u, v, d in G.edges(data=True):
        t = (d["weight"] - w0) / max(w1 - w0, 1e-9)
        ax.plot([pos[u][0], pos[v][0]], [pos[u][1], pos[v][1]],
                color="#c8d2dc", lw=0.25 + 0.55 * t, alpha=0.55, zorder=1)

    dmax = max(deg.values()) if deg else 1
    xs, ys, ss, cs = [], [], [], []
    for nd in G.nodes():
        x, y = pos[nd]
        xs.append(x); ys.append(y)
        ss.append(12 + 240 * (deg.get(nd, 0) / max(dmax, 1)) ** 0.7)
        c = "#2F80ED"
        if nd in extra:
            ch = (extra[nd].get("change") or "").lower()
            lfc = extra[nd].get("log2fc")
            if ch == "up" or (lfc is not None and lfc > 0):
                c = "#C0392B"
            elif ch == "down" or (lfc is not None and lfc < 0):
                c = "#2E7D32"
        cs.append(c)
    ax.scatter(xs, ys, s=ss, c=cs, edgecolors="white", linewidths=0.5, zorder=3)

    top = sorted(G.nodes(), key=lambda n: -deg.get(n, 0))[:20]
    for nd in top:
        x, y = pos[nd]
        # 上方优先；贴近画布顶部时改放下方，避免标签被裁
        up = y < 0.82
        ax.annotate(nd, xy=(x, y), xytext=(0, 8 if up else -8), textcoords="offset points",
                    ha="center", va="bottom" if up else "top",
                    fontsize=5.2, color="#1e293b", zorder=5,
                    bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.85))

    ax.set_xlim(-1.18, 1.18); ax.set_ylim(-1.14, 1.18)
    ax.set_title(f"Top {G.number_of_nodes()} hub proteins · {G.number_of_edges()} edges",
                 fontsize=8.5, pad=6)
    # 图例放进图内右下角，避免右侧整条 20% 留白
    axl = ax.inset_axes([0.80, 0.02, 0.19, 0.24])
    axl.set_xlim(0, 1); axl.set_ylim(0, 1); axl.axis("off")
    axl.text(0, 1.02, "Degree", fontsize=7.5, fontweight="bold", va="bottom")
    for i, frac in enumerate((0.15, 0.5, 1.0)):
        axl.scatter([0.12], [0.72 - i * 0.24], s=12 + 240 * frac ** 0.7, c="#2F80ED",
                    edgecolors="white", linewidths=0.5)
        axl.text(0.32, 0.72 - i * 0.24, str(int(round(dmax * frac))), fontsize=6.5, va="center")

    fig.savefig(out, format="svg", facecolor="white")
    plt.close(fig)


def run(csv_text: str, level: str = "medium", top: int = 100, species: int = 9606,
        *, local_example: bool = False) -> dict:
    genes, extra = parse_gene_csv(csv_text)
    if level not in LEVELS:
        raise ValueError("未知置信度等级")
    score = LEVELS[level]
    source = "STRING"
    if local_example:
        from .analysis_examples import snapshot
        db = snapshot("ppi")
        if set(genes) != set(db["genes"]) or species != 9606:
            raise ValueError("示例快照仅覆盖内置人类基因列表，请重新载入示例")
        edges = [e for e in db["edges"] if e["score"] >= score / 1000]
        source = db["source"] + " · 本地快照"
    else:
        edges = fetch_network(genes, score, species)
    G = build_graph(edges, genes)

    deg = dict(G.degree())
    betw = nx.betweenness_centrality(G, weight=None) if G.number_of_edges() else {}

    ranked = sorted(deg.items(), key=lambda kv: (-kv[1], kv[0]))
    top_n = [(g, d) for g, d in ranked if d > 0][:max(5, min(top, 100))]

    tensor = {
        "n_input": len(genes),
        "n_nodes": G.number_of_nodes(),
        "n_edges": G.number_of_edges(),
        "n_isolated": sum(1 for _, d in deg.items() if d == 0),
        "level": level,
        "required_score": score,
        "extra": extra,
    }

    FIGDIR.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:12]
    figs = {}
    if top_n:
        sub = G.subgraph([g for g, _ in top_n]).copy()
        sdeg = dict(sub.degree())
        try:
            draw_circular(sub, sdeg, FIGDIR / f"{token}_circle.svg", extra)
            figs["circle"] = f"/api/tools/ppi/figure/{token}_circle.svg"
        except Exception:
            pass
        try:
            draw_network(sub, sdeg, FIGDIR / f"{token}_force.svg", extra)
            figs["force"] = f"/api/tools/ppi/figure/{token}_force.svg"
        except Exception:
            pass

    rows = [{"gene": g, "degree": d,
             "betweenness": round(betw.get(g, 0.0), 5),
             **{k: v for k, v in extra.get(g, {}).items()}}
            for g, d in ranked[:max(100, len(top_n))]]

    return {**tensor, "rows": rows, "top": [g for g, _ in top_n],
            "figures": figs, "token": token,
            "source": source, "note": source + "。degree 为直接互作数；betweenness 见明细表。"
                    "Top N 取 degree 降序且 degree>0 的节点，孤立节点不入选。"}


def manifest() -> dict:
    return {"levels": LEVELS, "max_genes": MAX_GENES, "default_top": 100,
            "species": {"9606": "Homo sapiens"},
            "template_ppi": "gene", "template_deg": "gene, log2FoldChange, change"}
