"""图存储：纯 Python 三元组图，零依赖（不装 networkx / Neo4j 也能用）。

为什么不用 networkx
------------------
临床知识图谱通常几千到几万条三元组，dict 索引足够快；networkx 反而是额外依赖。
需要进图数据库时用 :meth:`Graph.to_cypher` 导出，Neo4j 侧 MERGE 即可。

数据形态
--------
三元组 ``(头实体, 关系, 尾实体)``，例如 ``("四君子汤", "组成", "人参")``。
关系是有向的，但查询默认双向（医生问"人参出现在哪些方里"同样合理）。
"""
from __future__ import annotations

import json
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd


@dataclass
class Graph:
    """最小可用知识图谱。"""

    triples: list[tuple[str, str, str]] = field(default_factory=list)
    out_index: dict[str, list[tuple[str, str]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    in_index: dict[str, list[tuple[str, str]]] = field(
        default_factory=lambda: defaultdict(list)
    )

    # -- 构建 -------------------------------------------------------------
    def add(self, head: str, relation: str, tail: str) -> bool:
        """加一条三元组。重复返回 False。"""
        h, r, t = str(head).strip(), str(relation).strip(), str(tail).strip()
        if not h or not r or not t:
            return False
        if (h, r, t) in self.triples:
            return False
        self.triples.append((h, r, t))
        self.out_index[h].append((r, t))
        self.in_index[t].append((h, r))
        return True

    def add_many(self, rows) -> int:
        added = 0
        for h, r, t in rows:
            added += int(self.add(h, r, t))
        return added

    def __len__(self) -> int:
        return len(self.triples)

    # -- 基本查询 ---------------------------------------------------------
    def entities(self) -> list[str]:
        return sorted(set(self.out_index) | set(self.in_index))

    def relations(self) -> list[str]:
        return sorted({r for _, r, _ in self.triples})

    def neighbors(
        self, entity: str, relation: str | None = None, direction: str = "both"
    ) -> list[tuple[str, str, str]]:
        """返回邻接三元组（统一为 头-关系-尾 的方向）。"""
        out: list[tuple[str, str, str]] = []
        if direction in {"out", "both"}:
            out += [(entity, r, t) for r, t in self.out_index.get(entity, [])]
        if direction in {"in", "both"}:
            out += [(h, r, entity) for h, r in self.in_index.get(entity, [])]
        if relation:
            out = [x for x in out if x[1] == relation]
        return out

    def k_hop(self, entity: str, hops: int = 2) -> list[tuple[str, str, str]]:
        """k 跳邻域（BFS，去重）。"""
        seen_edges: set[tuple[str, str, str]] = set()
        seen_nodes = {entity}
        frontier = deque([(entity, 0)])
        while frontier:
            node, depth = frontier.popleft()
            if depth >= hops:
                continue
            for e in self.neighbors(node):
                seen_edges.add(e)
                for nxt in (e[0], e[2]):
                    if nxt not in seen_nodes:
                        seen_nodes.add(nxt)
                        frontier.append((nxt, depth + 1))
        return sorted(seen_edges)

    def paths(self, src: str, dst: str, max_depth: int = 3) -> list[list[tuple[str, str, str]]]:
        """两个实体之间的路径（最多 max_depth 条边），用于解释"为什么相关"。"""
        results: list[list[tuple[str, str, str]]] = []

        def dfs(node: str, target: str, trail, visited):
            if len(results) >= 20 or len(trail) > max_depth:
                return
            if node == target and trail:
                results.append(list(trail))
                return
            for e in self.neighbors(node):
                nxt = e[2] if e[0] == node else e[0]
                if nxt in visited:
                    continue
                trail.append(e)
                dfs(nxt, target, trail, visited | {nxt})
                trail.pop()

        if src in self.out_index or src in self.in_index:
            dfs(src, dst, [], {src})
        return results

    def match_entities(self, text: str, min_len: int = 2) -> list[str]:
        """在问句中找出图谱里出现的实体（按长度优先，避免短词误命中）。"""
        hits = [e for e in self.entities() if len(e) >= min_len and e in text]
        return sorted(set(hits), key=len, reverse=True)

    # -- 导出 -------------------------------------------------------------
    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.triples, columns=["head", "relation", "tail"])

    def to_cypher(self, label: str = "Entity") -> list[str]:
        """导出 Cypher MERGE 语句（Neo4j 可直接批量执行）。"""
        stmts = []
        for h, r, t in self.triples:
            rel = "".join(ch if ch.isalnum() else "_" for ch in r).upper()
            if not rel or rel[0].isdigit():
                rel = f"R_{rel}"
            hh = h.replace("'", "\\'")
            tt = t.replace("'", "\\'")
            stmts.append(
                f"MERGE (a:{label} {{name:'{hh}'}}) "
                f"MERGE (b:{label} {{name:'{tt}'}}) "
                f"MERGE (a)-[:{rel}]->(b);"
            )
        return stmts

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            for h, r, t in self.triples:
                f.write(json.dumps([h, r, t], ensure_ascii=False) + "\n")
        return p

    @classmethod
    def load(cls, path: str | Path) -> Graph:
        g = cls()
        with Path(path).open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    h, r, t = json.loads(line)
                    g.add(h, r, t)
        return g

    def stats(self) -> dict:
        return {
            "三元组": len(self.triples),
            "实体": len(self.entities()),
            "关系类型": len(self.relations()),
            "关系分布": {r: sum(1 for _, rr, _ in self.triples if rr == r)
                        for r in self.relations()},
        }
