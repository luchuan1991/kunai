"""graph 工程: 把任务拆解成 DAG, 并行推进子智能体.

与 loop 的分工:
  graph 回答"谁依赖谁、谁能同时跑"
  loop  回答"每个节点怎么可靠跑完"

调度模型:
  1. 拓扑排序求就绪集 (所有前置都 success 的节点)
  2. 就绪集里可并行的节点丢进线程池
  3. 单节点失败 -> 默认阻断其下游, 但独立分支继续跑
  4. 全部节点进终态 -> 结束

为什么用线程而不是 asyncio:
  子任务主体是 subprocess 与外部命令 (R、xelatex、SSH),
  这些是阻塞 IO, 线程模型最直接, 也不需要把用户函数改成 async.
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..core.context import RunContext
from ..core.store import Store
from ..loop.runner import LoopRunner, RetryPolicy, TaskFn

log = logging.getLogger("labkit.graph")


@dataclass
class Node:
    """DAG 中的一个节点.

    fn 签名: fn(ctx: RunContext) -> dict
    params 会原样放进 ctx.params, 可用于覆盖配置.
    """

    id: str
    fn: TaskFn
    deps: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    retries: int | None = None        # 覆盖全局重试次数
    agent: str = "main"               # 归属的子智能体名, 仅作标注与统计
    optional: bool = False            # True 时失败不阻断整体

    def __post_init__(self) -> None:
        if not self.id or not self.id.replace("-", "").replace("_", "").isalnum():
            raise ValueError(f"非法节点 id: {self.id!r}")


class Graph:
    """DAG 定义与校验."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._nodes: dict[str, Node] = {}

    def add(self, node: Node) -> "Graph":
        if node.id in self._nodes:
            raise ValueError(f"节点 id 重复: {node.id}")
        self._nodes[node.id] = node
        return self

    def node(self, node_id: str, deps: list[str] | None = None, *,
             params: dict[str, Any] | None = None, retries: int | None = None,
             agent: str = "main", optional: bool = False
             ) -> Callable[[TaskFn], TaskFn]:
        """装饰器写法: @g.node("clean", deps=["load"])"""
        def deco(fn: TaskFn) -> TaskFn:
            self.add(Node(node_id, fn, list(deps or []), dict(params or {}),
                          retries, agent, optional))
            return fn
        return deco

    @property
    def nodes(self) -> list[Node]:
        return list(self._nodes.values())

    def get(self, node_id: str) -> Node:
        return self._nodes[node_id]

    def validate(self) -> list[str]:
        """返回问题列表, 空表示合法."""
        problems: list[str] = []
        for n in self._nodes.values():
            for d in n.deps:
                if d not in self._nodes:
                    problems.append(f"{n.id} 依赖不存在的节点 {d}")
        if problems:
            return problems          # 依赖缺失时不再做环检测, 否则 KeyError
        # 环检测
        try:
            self.topo_order()
        except ValueError as exc:
            problems.append(str(exc))
        return problems

    def topo_order(self) -> list[str]:
        indeg = {nid: len(set(n.deps)) for nid, n in self._nodes.items()}
        ready = [nid for nid, d in indeg.items() if d == 0]
        order: list[str] = []
        succ: dict[str, list[str]] = {nid: [] for nid in self._nodes}
        for n in self._nodes.values():
            for d in set(n.deps):
                succ[d].append(n.id)
        while ready:
            cur = ready.pop(0)
            order.append(cur)
            for s in succ[cur]:
                indeg[s] -= 1
                if indeg[s] == 0:
                    ready.append(s)
        if len(order) != len(self._nodes):
            remaining = set(self._nodes) - set(order)
            raise ValueError(f"存在环路, 涉及节点: {sorted(remaining)}")
        return order

    def layers(self) -> list[list[str]]:
        """按拓扑层级分组, 同层节点彼此无依赖, 天然可并行."""
        depth: dict[str, int] = {}
        for nid in self.topo_order():
            n = self._nodes[nid]
            depth[nid] = 0 if not n.deps else max(depth[d] for d in n.deps) + 1
        out: dict[int, list[str]] = {}
        for nid, d in depth.items():
            out.setdefault(d, []).append(nid)
        return [out[k] for k in sorted(out)]

    def descendants(self, node_id: str) -> set[str]:
        """某节点的全部下游, 用于失败阻断."""
        succ: dict[str, list[str]] = {nid: [] for nid in self._nodes}
        for n in self._nodes.values():
            for d in n.deps:
                succ[d].append(n.id)
        seen: set[str] = set()
        stack = [node_id]
        while stack:
            cur = stack.pop()
            for s in succ[cur]:
                if s not in seen:
                    seen.add(s)
                    stack.append(s)
        return seen

    def parallel_width(self) -> int:
        """最大同层宽度, 即理论最大并行度."""
        return max((len(layer) for layer in self.layers()), default=1)

    def describe(self) -> str:
        lines = [f"Graph[{self.name}] 节点 {len(self._nodes)}, "
                 f"最大并行度 {self.parallel_width()}"]
        for i, layer in enumerate(self.layers()):
            tags = [f"{nid}({self._nodes[nid].agent})" for nid in layer]
            lines.append(f"  L{i}: " + " | ".join(tags))
        return "\n".join(lines)


@dataclass
class ScheduleResult:
    run_id: str
    status: str
    executed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    blocked: dict[str, str] = field(default_factory=dict)
    duration: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id, "status": self.status,
            "executed": self.executed, "skipped": self.skipped,
            "failed": self.failed, "blocked": self.blocked,
            "duration": round(self.duration, 2),
        }


class Scheduler:
    """按 DAG 并行推进.

    max_workers 控制同时跑几个节点. 对 GPU 远程任务,
    通常应该设成 GPU 服务器能接受的并发数, 而非 CPU 核数.
    """

    def __init__(self, graph: Graph, store: Store, work_root: Path, *,
                 max_workers: int = 4,
                 retry: RetryPolicy | None = None,
                 stale_seconds: int = 90) -> None:
        problems = graph.validate()
        if problems:
            raise ValueError("图校验失败: " + "; ".join(problems))
        self.graph = graph
        self.store = store
        self.work_root = Path(work_root)
        self.max_workers = max(1, max_workers)
        self.retry = retry or RetryPolicy()
        self.stale_seconds = stale_seconds

    # ---------- 续跑入口 ----------

    def run(self, *, resume_run_id: str | None = None,
            force: list[str] | None = None) -> ScheduleResult:
        """执行或续跑整张图.

        续跑判定完全基于数据库状态, 因此同一张图可以:
          run() -> 崩 -> 再 run() 自动跳过已完成节点
        """
        t0 = time.time()
        run_id = resume_run_id or self.store.create_run(
            self.graph.name,
            {"nodes": {n.id: {"deps": n.deps, "agent": n.agent} for n in self.graph.nodes}},
            self.work_root / "__pending__",
        )
        if resume_run_id:
            log.info("续跑 run %s", run_id)

        for n in self.graph.nodes:
            self.store.ensure_node(run_id, n.id)

        res = ScheduleResult(run_id=run_id, status="success")
        self._record_preexisting(run_id, res)
        force_set = set(force or [])
        if force_set:
            for fid in force_set:
                res.skipped = [s for s in res.skipped if s != fid]
                res.blocked.pop(fid, None)
        for nid in force_set:
            self.store.reset_node(run_id, nid)

        reclaimed = self.store.reclaim_stale(run_id, self.stale_seconds)
        if reclaimed:
            log.info("接管僵尸节点: %s", reclaimed)

        self.store.update_run(run_id, status="running", workdir=str(self.work_root / run_id))
        blocked: dict[str, str] = {}

        while True:
            states = {n["node_id"]: n["status"] for n in self.store.all_nodes(run_id)}
            if all(s in ("success", "failed", "skipped") for s in states.values()):
                break

            ready = self._ready_nodes(states, blocked)
            if not ready:
                # 没有就绪节点但也没结束 -> 死锁或全部被阻断
                pending = [k for k, v in states.items() if v not in
                           ("success", "failed", "skipped")]
                if pending:
                    log.warning("无可执行节点, 待定节点: %s", pending)
                    for p in pending:
                        blocked.setdefault(p, "前置节点无法完成")
                break

            batch = ready[: self.max_workers]
            log.info("就绪批次: %s", batch)
            outcomes = self._run_batch(run_id, batch)

            for nid, (status, err) in outcomes.items():
                if status == "success":
                    res.executed.append(nid)
                elif status == "skipped":
                    res.skipped.append(nid)
                else:
                    res.failed[nid] = err or "未知错误"
                    node = self.graph.get(nid)
                    if not node.optional:
                        for d in self.graph.descendants(nid):
                            blocked.setdefault(d, f"上游 {nid} 失败")
                        if node.optional:
                            continue
                        # 非 optional 失败: 只阻断下游, 独立分支继续
                        for d in self.graph.descendants(nid):
                            self.store.mark_done(run_id, d, "skipped",
                                                 output={"blocked_by": nid})

        res.blocked = blocked
        if res.failed:
            res.status = "failed"
        self.store.update_run(run_id, status=res.status, finished_at=time.time())
        res.duration = time.time() - t0
        return res

    def _ready_nodes(self, states: dict[str, str], blocked: dict[str, str]) -> list[str]:
        ready: list[str] = []
        for n in self.graph.nodes:
            if states.get(n.id) not in (None, "pending"):
                continue
            if n.id in blocked:
                continue
            if all(states.get(d) == "success" or self._dep_soft_ok(d, states)
                   for d in n.deps):
                ready.append(n.id)
        # 稳定顺序: 按拓扑序
        order = {nid: i for i, nid in enumerate(self.graph.topo_order())}
        return sorted(ready, key=lambda x: order.get(x, 1 << 30))

    def _record_preexisting(self, run_id: str, res: ScheduleResult) -> None:
        """把本次续跑前已处于终态的节点记进结果, 避免"静默跳过"。

        用户需要知道: 哪些是这次真跑的, 哪些是上次就完成的.
        """
        for n in self.store.all_nodes(run_id):
            if n["status"] == "success":
                res.skipped.append(n["node_id"])
            elif n["status"] in ("failed", "skipped"):
                res.blocked.setdefault(n["node_id"], f"上次状态: {n['status']}")

    def _dep_soft_ok(self, dep: str, states: dict[str, str]) -> bool:
        """optional 节点失败/跳过时, 下游仍可继续."""
        node = self.graph.get(dep)
        return node.optional and states.get(dep) in ("failed", "skipped")

    def _run_batch(self, run_id: str,
                   batch: list[str]) -> dict[str, tuple[str, str | None]]:
        """并行执行一批节点, 每个节点内部仍走 loop 的可靠性机制."""
        out: dict[str, tuple[str, str | None]] = {}

        def one(nid: str) -> tuple[str, str | None]:
            node = self.graph.get(nid)
            rt = self.retry
            if node.retries is not None:
                rt = RetryPolicy(max_attempts=max(1, node.retries),
                                 backoff=self.retry.backoff,
                                 max_backoff=self.retry.max_backoff)
            # 每个节点用独立 LoopRunner, 避免共享 _interrupt 状态互相干扰
            runner = LoopRunner(self.store, self.work_root, retry=rt,
                                stale_seconds=self.stale_seconds)
            r = runner.run_nodes(run_id, [(node, node.params)])
            if r.executed:
                return "success", None
            if r.skipped:
                return "skipped", None
            err = next(iter(r.failed.values()), "失败")
            return "failed", err

        if len(batch) == 1:
            only = batch[0]
            out[only] = one(only)
            return out

        with ThreadPoolExecutor(max_workers=min(self.max_workers, len(batch)),
                                thread_name_prefix="labkit") as pool:
            futs = {pool.submit(one, nid): nid for nid in batch}
            for fut in as_completed(futs):
                nid = futs[fut]
                try:
                    out[nid] = fut.result()
                except Exception as exc:  # noqa: BLE001
                    out[nid] = ("failed", f"{type(exc).__name__}: {exc}")
        return out


def load_graph_from_dict(spec: dict[str, Any],
                         registry: dict[str, TaskFn]) -> Graph:
    """从纯数据结构构造图, 便于把流程存成 YAML/JSON.

    spec 形如:
      {"name": "analysis",
       "nodes": [{"id": "load", "fn": "load_data", "deps": []},
                 {"id": "fit",  "fn": "fit_model", "deps": ["load"], "agent": "modeler"}]}
    """
    g = Graph(spec.get("name", "graph"))
    for item in spec.get("nodes", []):
        fn_name = item["fn"]
        if fn_name not in registry:
            raise KeyError(f"任务函数 {fn_name} 未注册")
        g.add(Node(
            id=item["id"],
            fn=registry[fn_name],
            deps=list(item.get("deps", [])),
            params=dict(item.get("params", {})),
            retries=item.get("retries"),
            agent=item.get("agent", "main"),
            optional=bool(item.get("optional", False)),
        ))
    return g
