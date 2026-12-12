"""loop 工程：长程执行 + 断点自动续跑。

三条硬规则（继承 kunai_std.solutions.runner 的成熟语义，提升到运行时层）
------------------------------------------------------------------------
1. **一步一状态**：``state.json`` 记 pending/running/success/failed/blocked，
   任何时刻都能回答"跑到哪了、上一步产物在哪、为什么挂了"。
2. **续跑不重算**：已 success 的步骤默认跳过；``force=True`` 才强制重跑，
   改一个参数不必从头算。进程崩溃/机器重启后调 :meth:`LoopRunner.run` 自动续。
3. **失败有上下文**：异常与 traceback 写进 ``logs/<step>.log``，
   下游节点标 ``blocked``，不在终端只留一行 Error。

断点时机
--------
每步执行**前**写 running、执行**后**写终态，均为原子写（tmp + replace）。
进程在任意一步被杀，最多重跑当前步，不会丢已完成步骤。
"""
from __future__ import annotations

import json
import time
import traceback
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .artifacts import RunArtifacts
from .executor import Executor
from .graph import TaskGraph
from .paths import RuntimePaths

VALID = {"pending", "running", "success", "failed", "blocked", "skipped"}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class StepState:
    """单步状态记录。"""

    status: str
    updated: str = ""
    started: str = ""
    finished: str = ""
    duration: float = 0.0
    attempts: int = 0
    returncode: int | None = None
    error: str = ""
    summary: str = ""
    host: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LoopRunner:
    """按 DAG 拓扑序执行，支持断点续跑。"""

    def __init__(self, paths: RuntimePaths, executor: Executor) -> None:
        self.paths = paths
        self.executor = executor

    def _state_path(self, run_id: str) -> Path:
        return self.paths.run_dir(run_id) / "state.json"

    def state(self, run_id: str) -> dict[str, Any]:
        p = self._state_path(run_id)
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass
        return {"schema": "kunai.runtime.state.v1", "run_id": run_id,
                "updated": _now(), "steps": {}}

    def _save(self, run_id: str, st: dict[str, Any]) -> None:
        st["updated"] = _now()
        p = self._state_path(run_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)

    def status(self, run_id: str, graph: TaskGraph | None = None) -> list[dict[str, Any]]:
        """状态表；给了 graph 就连未开始的节点一起列出。"""
        st = self.state(run_id)
        ids = graph.topo_order() if graph else list(st["steps"])
        rows = []
        for tid in ids:
            rec = st["steps"].get(tid, {})
            rows.append({"id": tid, "status": rec.get("status", "pending"),
                         "attempts": rec.get("attempts", 0),
                         "duration": rec.get("duration", 0.0),
                         "error": rec.get("error", "")})
        return rows

    def run(
        self,
        graph: TaskGraph,
        run_id: str,
        force: bool = False,
        stop_on_error: bool = True,
        artifact: RunArtifacts | None = None,
    ) -> dict[str, Any]:
        """执行（或续跑）一张任务图。

        ``force=False`` 时跳过已 success 的节点；失败节点总是重跑。
        上游失败时下游标 blocked，不会带着脏输入继续。
        """
        problems = graph.validate()
        if problems:
            raise ValueError("任务图校验未通过：\n- " + "\n- ".join(problems))

        art = artifact or RunArtifacts(self.paths, run_id)
        art.ensure()
        st = self.state(run_id)
        order = graph.topo_order()
        # 初始化未见过的节点
        for tid in order:
            st["steps"].setdefault(tid, StepState("pending").to_dict())
        self._save(run_id, st)

        failed: list[str] = []
        for tid in order:
            task = graph.task(tid)
            rec = StepState(**st["steps"][tid])
            if rec.status == "success" and not force:
                continue
            # 依赖检查
            deps = list(graph.g.predecessors(tid))
            bad_deps = [d for d in deps if st["steps"].get(d, {}).get("status") != "success"]
            if bad_deps:
                rec.status = "blocked"
                rec.error = "上游未成功：" + ", ".join(bad_deps)
                rec.updated = _now()
                st["steps"][tid] = rec.to_dict()
                self._save(run_id, st)
                failed.append(tid)
                if stop_on_error:
                    break
                continue

            # 执行前：写 running（原子），记录 attempt
            rec.status = "running"
            rec.started = _now()
            rec.updated = rec.started
            rec.attempts += 1
            rec.error = ""
            rec.host = task.host or "local"
            st["steps"][tid] = rec.to_dict()
            self._save(run_id, st)

            t0 = time.time()
            try:
                res = self.executor.execute(task, workdir=art.step_dir(tid))
                rec.returncode = res.returncode
                rec.summary = res.summary
                if res.ok:
                    rec.status = "success"
                else:
                    rec.status = "failed"
                    rec.error = res.error or (res.stderr[-400:] if res.stderr else "执行失败")
            except Exception as exc:  # noqa: BLE001 - 任何异常都要落状态，不能静默
                rec.status = "failed"
                rec.error = f"{type(exc).__name__}: {exc}"
                art.log(tid, traceback.format_exc())

            rec.finished = _now()
            rec.duration = round(time.time() - t0, 2)
            rec.updated = rec.finished
            st["steps"][tid] = rec.to_dict()
            self._save(run_id, st)
            if res_ok(rec):
                art.log(tid, f"[{rec.finished}] success in {rec.duration}s host={rec.host}")
            else:
                art.log(tid, f"[{rec.finished}] failed: {rec.error}")
                failed.append(tid)
                if stop_on_error:
                    # 把直接下游标 blocked，用户能看出"谁被谁连累"，而不是停在不明不白的 pending
                    for down in graph.g.successors(tid):
                        down_rec = StepState(**st["steps"][down])
                        if down_rec.status == "pending":
                            down_rec.status = "blocked"
                            down_rec.error = f"上游失败：{tid}"
                            down_rec.updated = _now()
                            st["steps"][down] = down_rec.to_dict()
                    self._save(run_id, st)
                    break

        done = sum(1 for tid in order if st["steps"][tid].get("status") == "success")
        summary = {
            "run_id": run_id,
            "total": len(order),
            "success": done,
            "failed": failed,
            "complete": done == len(order),
            "state_file": str(self._state_path(run_id)),
        }
        art.write_manifest({"graph": graph.to_dict(), "run": summary})
        return summary


def res_ok(rec: StepState) -> bool:
    return rec.status == "success"
