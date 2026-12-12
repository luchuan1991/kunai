"""graph 工程：把一次科研分析拆成 DAG，拓扑调度、环检测、分层执行。

为什么不用线性列表
------------------
临床分析常有分叉汇聚：影像特征与临床表可并行提取，再一起喂给融合模型。
线性脚本要么硬编码顺序，要么靠人记依赖；DAG 把依赖显式化，loop 据此
决定"哪些能并行、哪些要等、断在哪一步"。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

import networkx as nx


@dataclass
class Task:
    """一个原子任务节点。

    ``engine`` ∈ python | r | latex | shell；``command`` 是要在该引擎里跑的东西
    （python/R 为脚本路径或代码，latex 为 .tex 文件，shell 为命令串）。
    ``depends`` 是上游任务 id 列表。
    """

    id: str
    engine: str
    command: str
    depends: list[str] = field(default_factory=list)
    host: str | None = None          # None=本地；填 SSH 别名=远端执行
    params: dict[str, Any] = field(default_factory=dict)
    timeout: int = 1800

    def __post_init__(self) -> None:
        if not self.id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in self.id):
            raise ValueError(f"非法任务 id：{self.id!r}")
        if self.engine not in ("python", "r", "latex", "shell"):
            raise ValueError(f"未知引擎：{self.engine!r}（应为 python/r/latex/shell）")


class TaskGraph:
    """基于 networkx.DiGraph 的任务图。"""

    def __init__(self, tasks: Iterable[Task]) -> None:
        self.g = nx.DiGraph()
        self._tasks: dict[str, Task] = {}
        for t in tasks:
            if t.id in self._tasks:
                raise ValueError(f"重复任务 id：{t.id}")
            self._tasks[t.id] = t
            self.g.add_node(t.id, task=t)
        for t in self._tasks.values():
            for dep in t.depends:
                if dep not in self._tasks:
                    raise ValueError(f"任务 {t.id} 依赖未定义的 {dep}")
                self.g.add_edge(dep, t.id)

    @property
    def tasks(self) -> dict[str, Task]:
        return dict(self._tasks)

    def task(self, task_id: str) -> Task:
        return self._tasks[task_id]

    def validate(self) -> list[str]:
        """返回结构问题列表；空列表表示合法。"""
        problems: list[str] = []
        if not nx.is_directed_acyclic_graph(self.g):
            cycles = nx.find_cycle(self.g)
            problems.append("存在环：" + " → ".join(u for u, _ in cycles))
        return problems

    def topo_order(self) -> list[str]:
        """拓扑序。有环时抛 ValueError（先调 validate 可拿友好提示）。"""
        try:
            return list(nx.topological_sort(self.g))
        except nx.NetworkXUnfeasible as exc:
            raise ValueError("任务图有环，无法拓扑排序：" + "; ".join(self.validate())) from exc

    def layers(self) -> list[list[str]]:
        """分层：同层任务无依赖，可并行执行。用于前端甘特/graph 视图。"""
        order = self.topo_order()
        depth: dict[str, int] = {}
        for tid in order:
            deps = list(self.g.predecessors(tid))
            depth[tid] = 0 if not deps else max(depth[d] for d in deps) + 1
        max_d = max(depth.values(), default=-1)
        return [[tid for tid in order if depth[tid] == d] for d in range(max_d + 1)]

    def downstream(self, task_id: str) -> list[str]:
        """给定任务失败时，会被波及的下游节点（含自身）。"""
        return [task_id, *nx.descendants(self.g, task_id)]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "kunai.runtime.graph.v1",
            "nodes": [vars(t) for t in self._tasks.values()],
            "edges": [{"from": u, "to": v} for u, v in self.g.edges()],
            "layers": self.layers(),
        }
