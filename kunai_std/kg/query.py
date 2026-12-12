"""图查询：邻居、多跳、路径、子图，以及"这个实体是什么"的速览。

设计取向
--------
医生的问题通常只有四种：

* 「X 有哪些属性」→ :func:`neighbors`
* 「X 和 Y 有什么关系」→ :func:`paths`
* 「围绕 X 的两跳网络」→ :func:`k_hop`
* 「X 是什么」→ :func:`profile`

每种都给表格 + 一句人话结论，方便直接贴进病例讨论或论文。
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from .store import Graph


def as_graph(graph: Graph | str | Path) -> Graph:
    """允许直接传 jsonl 路径。"""
    if isinstance(graph, Graph):
        return graph
    return Graph.load(graph)


def neighbors(
    graph: Graph | str | Path, entity: str, relation: str | None = None, run: RunContext | None = None
) -> Result:
    g = as_graph(graph)
    edges = g.neighbors(entity, relation=relation)
    res = Result.create(f"邻居查询：{entity}", run, entity=entity, n=int(len(edges)))
    if not edges:
        res.add_text(f"图谱中没有找到「{entity}」的关系（检查实体名或先建图）。")
        res.save()
        return res
    res.add_table("edges", pd.DataFrame(edges, columns=["头实体", "关系", "尾实体"]))
    grouped: dict[str, list[str]] = {}
    for h, r, t in edges:
        other = t if h == entity else h
        grouped.setdefault(r, []).append(other)
    res.add_text("；".join(f"{entity} 的{k}：{'、'.join(v[:6])}" for k, v in grouped.items()))
    res.save()
    return res


def paths(
    graph: Graph | str | Path, src: str, dst: str, max_depth: int = 3,
    run: RunContext | None = None,
) -> Result:
    g = as_graph(graph)
    found = g.paths(src, dst, max_depth=max_depth)
    res = Result.create(f"路径查询：{src} → {dst}", run, n_paths=len(found))
    if not found:
        res.add_text(f"在 {max_depth} 跳内没有找到「{src}」到「{dst}」的路径。")
        res.save()
        return res
    rows = []
    for i, p in enumerate(found, 1):
        rows.append({
            "路径": i, "长度": len(p),
            "链": " → ".join([p[0][0]] + [f"-[{e[1]}]-{e[2]}" for e in p]),
        })
    res.add_table("paths", pd.DataFrame(rows))
    res.add_text(f"共 {len(found)} 条路径，最短 {min(len(p) for p in found)} 跳。")
    res.save()
    return res


def k_hop(
    graph: Graph | str | Path, entity: str, hops: int = 2, run: RunContext | None = None
) -> Result:
    g = as_graph(graph)
    edges = g.k_hop(entity, hops)
    res = Result.create(f"{hops} 跳子图：{entity}", run, n=int(len(edges)))
    res.add_table("edges", pd.DataFrame(edges, columns=["头实体", "关系", "尾实体"]))
    nodes = sorted({x for e in edges for x in (e[0], e[2])})
    res.add_metric("n_nodes", len(nodes))
    res.add_text(f"{hops} 跳内涉及 {len(nodes)} 个实体、{len(edges)} 条关系。")
    res.save()
    return res


def profile(graph: Graph | str | Path, entity: str, run: RunContext | None = None) -> Result:
    """实体画像：按关系分组列出所有指向/指出的边。"""
    g = as_graph(graph)
    edges = g.neighbors(entity)
    res = Result.create(f"实体画像：{entity}", run, n=int(len(edges)))
    if not edges:
        res.add_text(f"图谱中不存在实体「{entity}」。")
        res.save()
        return res
    rows = []
    for h, r, t in edges:
        rows.append({"关系": r, "方向": "出" if h == entity else "入",
                     "对方": t if h == entity else h})
    res.add_table("profile", pd.DataFrame(rows))
    res.add_text(f"「{entity}」共有 {len(edges)} 条关系，涉及 {len({r['关系'] for r in rows})} 种关系类型。")
    res.save()
    return res


def query(
    graph: Graph | str | Path,
    entity: str | None = None,
    target: str | None = None,
    hops: int = 1,
    run: RunContext | None = None,
) -> Result:
    """统一入口：给 entity + target 查路径；只给 entity 查邻居/多跳。"""
    if entity and target:
        return paths(graph, entity, target, max_depth=max(hops, 2), run=run)
    if not entity:
        raise ValueError("至少提供 entity")
    return neighbors(graph, entity, run=run) if hops <= 1 else k_hop(graph, entity, hops, run=run)
