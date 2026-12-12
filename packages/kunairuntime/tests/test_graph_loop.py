"""graph DAG 与 loop 断点续跑测试。用真实 shell 任务跑通，不 mock。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from kunairuntime import Executor, Runtime, Task, TaskGraph
from kunairuntime.artifacts import RunArtifacts
from kunairuntime.loop import LoopRunner
from kunairuntime.paths import RuntimePaths


def _py_task(task_id: str, body: str, deps=None, **kw) -> Task:
    """写一个 python 脚本并返回 Task（用 shell 引擎直接写文件更稳）。"""
    return Task(task_id, "python", f"scripts/{task_id}.py", depends=deps or [], **kw)


def _make_scripts(root: Path, workdir_name: str, spec: dict[str, str]) -> None:
    """在每个 step 的 script 目录里造脚本，供 executor 执行。"""
    pass


def test_graph_topo_layers_and_cycle(tmp_path):
    tasks = [
        Task("a", "python", "a.py"),
        Task("b", "python", "b.py", depends=["a"]),
        Task("c", "python", "c.py", depends=["a"]),
        Task("d", "python", "d.py", depends=["b", "c"]),
    ]
    g = TaskGraph(tasks)
    assert g.validate() == []
    order = g.topo_order()
    assert order.index("a") < order.index("b") < order.index("d")
    assert order.index("a") < order.index("c") < order.index("d")
    layers = g.layers()
    assert layers[0] == ["a"]
    assert set(layers[1]) == {"b", "c"}
    assert layers[2] == ["d"]
    assert set(g.downstream("b")) == {"b", "d"}

    bad = TaskGraph([
        Task("x", "python", "x.py", depends=["y"]),
        Task("y", "python", "y.py", depends=["x"]),
    ])
    assert any("环" in p for p in bad.validate())


def test_loop_runs_and_resumes(tmp_path, monkeypatch):
    """真跑两个 python 脚本，中断后续跑应跳过已成功步骤。"""
    paths = RuntimePaths(tmp_path)
    reg = __import__("kunairuntime.hosts", fromlist=["HostRegistry"]).HostRegistry(paths)
    exe = Executor(paths, reg)
    loop = LoopRunner(paths, exe)

    graph = TaskGraph([
        Task("one", "python", "one.py"),
        Task("two", "python", "two.py", depends=["one"]),
    ])
    art = RunArtifacts(paths, "demo")
    art.ensure()

    # 造脚本：各写一个 out 文件
    for tid in ("one", "two"):
        d = art.step_dir(tid)
        (d / f"{tid}.py").write_text(
            f"from pathlib import Path\nPath('out_{tid}.txt').write_text('ok')\n",
            encoding="utf-8",
        )

    # 手动把 one 标成 success，模拟"上次跑到这"
    st = loop.state("demo")
    from kunairuntime.loop import StepState
    st["steps"]["one"] = StepState("success", attempts=1).to_dict()
    loop._save("demo", st)

    summary = loop.run(graph, "demo", artifact=art)
    assert summary["complete"] is True
    assert summary["success"] == 2
    # one 被跳过，没有新增 attempt
    assert loop.state("demo")["steps"]["one"]["attempts"] == 1
    assert (art.step_dir("two") / "out_two.txt").exists()

    # 再跑一次：全部跳过
    summary2 = loop.run(graph, "demo", artifact=art)
    assert summary2["complete"] is True
    assert loop.state("demo")["steps"]["two"]["attempts"] == 1


def test_loop_blocks_downstream_on_failure(tmp_path):
    paths = RuntimePaths(tmp_path)
    reg = __import__("kunairuntime.hosts", fromlist=["HostRegistry"]).HostRegistry(paths)
    loop = LoopRunner(paths, Executor(paths, reg))
    graph = TaskGraph([
        Task("bad", "python", "missing.py"),
        Task("down", "python", "down.py", depends=["bad"]),
    ])
    art = RunArtifacts(paths, "r2")
    art.ensure()
    summary = loop.run(graph, "r2", artifact=art)
    assert summary["complete"] is False
    st = loop.state("r2")
    assert st["steps"]["bad"]["status"] == "failed"
    assert st["steps"]["down"]["status"] == "blocked"
    assert "上游" in st["steps"]["down"]["error"]


def test_runtime_facade(tmp_path):
    rt = Runtime(root=str(tmp_path))
    eng = rt.engines()
    # 解释器版本一定有；包是否齐取决于本机装没装 install_runtime.ps1，不强求
    assert eng.python["version"]
    assert isinstance(eng.python["missing"], list)
    assert eng.r["available"] in (True, False)
    assert rt.artifacts("x").dir == tmp_path / "var" / "runtime" / "runs" / "x"
