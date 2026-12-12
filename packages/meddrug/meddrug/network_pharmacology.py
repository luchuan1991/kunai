"""网络药理学：成分-靶点-疾病网络、网络邻近性、随机游走。

对应资产库第三十七章（成分-靶点-疾病网络、PPI、网络邻近性、RWR）。

用法：
    from meddrug.network_pharmacology import build_network, network_proximity, rwr
    G = build_network(component_target_edges, disease_genes)
    d = network_proximity(G, targets, disease_genes)
    scores = rwr(G, seeds, restart=0.8)
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

try:
    import networkx as nx
    _HAS_NX = True
except ImportError:  # pragma: no cover
    _HAS_NX = False


def build_network(component_target_edges: List[Tuple[str, str]],
                  ppi_edges: Optional[List[Tuple[str, str]]] = None,
                  disease_genes: Optional[Iterable[str]] = None):
    """构建成分-靶点-疾病网络（MultiGraph）。

    component_target_edges: [(成分, 靶点), ...]
    ppi_edges: [(蛋白A, 蛋白B), ...] 蛋白互作边
    disease_genes: 疾病相关基因集合
    """
    if not _HAS_NX:
        raise ImportError("需要 networkx，请 `pip install networkx`")
    G = nx.Graph()
    for c, t in component_target_edges:
        G.add_edge(c, t, type="compound-target")
    if ppi_edges:
        for a, b in ppi_edges:
            G.add_edge(a, b, type="ppi")
    if disease_genes:
        for g in disease_genes:
            if g not in G:
                G.add_node(g)
            G.nodes[g]["disease"] = True
    return G


def network_proximity(G, source: Iterable[str], target: Iterable[str]) -> float:
    """网络邻近度：源节点集到目标节点集的平均最短路径。

    值越小表示源（药物靶点）与目标（疾病基因）在网络中越近。
    """
    if not _HAS_NX:
        raise ImportError("需要 networkx")
    source = list(source)
    target = list(target)
    dists = []
    for s in source:
        if s not in G:
            continue
        ds = []
        for t in target:
            if t not in G:
                continue
            try:
                ds.append(nx.shortest_path_length(G, s, t))
            except nx.NetworkXNoPath:
                pass
        if ds:
            dists.append(min(ds))  # 每个源取最近的目标
    if not dists:
        return float("inf")
    return float(np.mean(dists))


def rwr(G, seeds: Iterable[str], restart: float = 0.8,
        max_iter: int = 100, tol: float = 1e-6) -> Dict[str, float]:
    """带重启的随机游走（RWR）。seeds 为初始节点集，返回每个节点的稳态访问概率。"""
    if not _HAS_NX:
        raise ImportError("需要 networkx")
    nodes = list(G.nodes())
    idx = {n: i for i, n in enumerate(nodes)}
    n = len(nodes)
    # 转移矩阵（列归一化）
    P = np.zeros((n, n), dtype=float)
    for u, v in G.edges():
        P[idx[v], idx[u]] = 1.0
    deg = P.sum(axis=0)
    deg[deg == 0] = 1.0
    P = P / deg

    p0 = np.zeros(n, dtype=float)
    for s in seeds:
        if s in idx:
            p0[idx[s]] += 1.0
    if p0.sum() == 0:
        p0[:] = 1.0 / n
    else:
        p0 = p0 / p0.sum()

    p = p0.copy()
    for _ in range(max_iter):
        p_new = (1 - restart) * (P @ p) + restart * p0
        if np.abs(p_new - p).sum() < tol:
            p = p_new
            break
        p = p_new
    return {nodes[i]: float(p[i]) for i in range(n)}
