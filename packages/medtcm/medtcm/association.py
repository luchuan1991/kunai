"""关联规则（Apriori，调 mlxtend）与药对共现网络。

对应需求 TCM-6。算法接现成库（``mlxtend.frequent_patterns.apriori`` /
``association_rules``），**非重造**。共现网络为纯 pandas 实现（药对在同一方剂中共现
的次数）。

输入 ``df`` 为「方剂-中药」长表：``formula_col`` 标识方剂，``herb_col`` 标识中药名，
每行 = 一味药的一次出现。中药名先经标准化（正名聚合）。
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Optional

import pandas as pd

from .normalize import HerbNormalizer


def _transaction_table(df: pd.DataFrame, formula_col: str, herb_col: str,
                       normalizer: Optional[HerbNormalizer]) -> pd.DataFrame:
    """构造「方剂 × 中药」0/1 事务表（行=方剂，列=正名药味）。"""
    if normalizer is None:
        normalizer = HerbNormalizer()
    work = df[[formula_col, herb_col]].dropna().copy()
    work[herb_col] = work[herb_col].astype(str).str.strip().map(normalizer.to_canonical)
    work = work[work[herb_col] != ""]
    txn = pd.crosstab(work[formula_col], work[herb_col])
    # 返回 bool 型事务表（mlxtend apriori 对 bool 型有更优路径，且无 DeprecationWarning）
    return txn > 0


def apriori_rules(df: pd.DataFrame, formula_col: str, herb_col: str,
                  min_support: float = 0.1, min_confidence: float = 0.5,
                  metric: str = "lift", min_threshold: float = 1.0,
                  normalizer: Optional[HerbNormalizer] = None
                  ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apriori 关联规则。

    返回 ``(frequent_itemsets, rules)``；rules 含 support/confidence/lift 等列。
    依赖 mlxtend（P1 唯一新增第三方依赖），未安装时抛出带安装提示的 ImportError。
    """
    try:
        from mlxtend.frequent_patterns import apriori, association_rules
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的友好提示
        raise ImportError(
            "Apriori 需要 mlxtend，请执行 `pip install mlxtend>=0.23.0` 后再运行。"
        ) from exc

    txn = _transaction_table(df, formula_col, herb_col, normalizer)
    if txn.empty or txn.shape[1] < 2:
        raise ValueError("事务表为空或药味不足（至少需要 2 味），无法做关联规则。")

    freq = apriori(txn, min_support=min_support, use_colnames=True)
    if freq.empty:
        return pd.DataFrame(columns=["support", "itemsets"]), \
            pd.DataFrame(columns=["antecedents", "consequents", "support",
                                  "confidence", "lift"])
    rules = association_rules(freq, metric=metric, min_threshold=min_threshold)
    # 对以 min_confidence 过滤（mlxtend 的 association_rules 不含置信度阈值参数）
    rules = rules[rules["confidence"] >= min_confidence]
    return freq, rules


def cooccurrence_network(df: pd.DataFrame, formula_col: str, herb_col: str,
                         min_count: int = 2, top_n: int = 100,
                         normalizer: Optional[HerbNormalizer] = None
                         ) -> list[tuple[str, str, int]]:
    """药对共现网络：返回 ``[(药A, 药B, 共现次数)]`` 列表（按共现次数降序）。"""
    if normalizer is None:
        normalizer = HerbNormalizer()
    work = df[[formula_col, herb_col]].dropna().copy()
    work[herb_col] = work[herb_col].astype(str).str.strip().map(normalizer.to_canonical)
    work = work[work[herb_col] != ""]

    pair_counter: Counter = Counter()
    for _, group in work.groupby(formula_col):
        herbs = sorted(set(group[herb_col].tolist()))
        for a, b in combinations(herbs, 2):
            pair_counter[(a, b)] += 1

    edges = [(a, b, c) for (a, b), c in pair_counter.items() if c >= min_count]
    edges.sort(key=lambda x: (-x[2], x[0], x[1]))
    return edges[:top_n]


def plot_network(edges: list[tuple[str, str, int]], out_path: str | Path) -> Path:
    """把共现边列表画成网络图（matplotlib，Agg 后端），保存 PNG 并返回路径。

    复用 networkx（medkg 既有依赖）做力导向布局。
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import networkx as nx

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    g = nx.Graph()
    for a, b, w in edges:
        g.add_edge(a, b, weight=w)
    if g.number_of_nodes() == 0:
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.text(0.5, 0.5, "无满足阈值的共现药对", ha="center", va="center")
        ax.axis("off")
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        plt.close("all")
        return out_path

    pos = nx.spring_layout(g, k=1.2, seed=42)
    weights = [g[u][v]["weight"] for u, v in g.edges()]
    max_w = max(weights) if weights else 1
    fig, ax = plt.subplots(figsize=(10, 8))
    nx.draw_networkx_nodes(g, pos, ax=ax, node_color="#5b8cff", node_size=520, alpha=0.9)
    nx.draw_networkx_labels(g, pos, ax=ax, font_size=9, font_family="sans-serif")
    nx.draw_networkx_edges(g, pos, ax=ax, width=[1 + 3 * w / max_w for w in weights],
                           alpha=0.6, edge_color="#9aa6be")
    ax.set_title("Herb Co-occurrence Network")
    ax.axis("off")
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close("all")
    return out_path


class AssociationMiner:
    """关联规则/共现网络门面类（对应设计类图 AssociationMiner）。"""

    def apriori_rules(self, df, formula_col, herb_col, min_support=0.1,
                      min_confidence=0.5, metric="lift", min_threshold=1.0,
                      normalizer=None):
        return apriori_rules(df, formula_col, herb_col, min_support, min_confidence,
                             metric, min_threshold, normalizer)

    def cooccurrence_network(self, df, formula_col, herb_col, min_count=2,
                             top_n=100, normalizer=None):
        return cooccurrence_network(df, formula_col, herb_col, min_count, top_n, normalizer)

    def plot_network(self, edges, out_path):
        return plot_network(edges, out_path)
