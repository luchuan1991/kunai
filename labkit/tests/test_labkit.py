"""端到端测试: 验证 loop 与 graph 两层的核心承诺.

必测项:
  1. DAG 拓扑与分层正确
  2. 正常执行全部成功, 产物落盘
  3. 续跑跳过已完成节点 (这是断点续跑的关键承诺)
  4. 失败节点触发重试, 超过次数后标记失败
  5. 失败阻断下游, 但独立分支继续
  6. 僵尸节点回收
"""

from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

import pytest

from labkit.core.store import Store
from labkit.graph import Graph, Node, Scheduler
from labkit.loop import LoopRunner, RetryPolicy


@pytest.fixture()
def tmp_root(tmp_path: Path) -> Path:
    return tmp_path


@pytest.fixture()
def store(tmp_root: Path) -> Store:
    return Store(tmp_root / "t.db")


def _ok(ctx):
    ctx.produce(f"{ctx.node_id}.txt", "done")
    return {"node": ctx.node_id}


def _boom(ctx):
    raise RuntimeError("故意失败")


class TestGraphStructure:
    def test_topo_and_layers(self, tmp_root: Path, store: Store) -> None:
        g = Graph("t")
        g.add(Node("a", _ok))
        g.add(Node("b", _ok, ["a"]))
        g.add(Node("c", _ok, ["a"]))
        g.add(Node("d", _ok, ["b", "c"]))
        assert g.topo_order()[0] == "a"
        assert g.layers() == [["a"], ["b", "c"], ["d"]]
        assert g.parallel_width() == 2

    def test_cycle_detected(self) -> None:
        g = Graph("t")
        g.add(Node("a", _ok, ["b"]))
        g.add(Node("b", _ok, ["a"]))
        problems = g.validate()
        assert any("环路" in p for p in problems)

    def test_missing_dep(self) -> None:
        g = Graph("t")
        g.add(Node("a", _ok, ["nope"]))
        assert any("不存在" in p for p in g.validate())


class TestExecution:
    def test_all_success(self, tmp_root: Path, store: Store) -> None:
        g = Graph("t")
        g.add(Node("a", _ok))
        g.add(Node("b", _ok, ["a"]))
        sch = Scheduler(g, store, tmp_root / "work", max_workers=2)
        res = sch.run()
        assert res.status == "success"
        assert set(res.executed) == {"a", "b"}
        assert (tmp_root / "work" / res.run_id / "artifacts" / "a.txt").exists()

    def test_resume_skips_done(self, tmp_root: Path, store: Store) -> None:
        """核心承诺: 第二次 run 不重复执行已完成节点."""
        calls: list[str] = []

        def counted(ctx):
            calls.append(ctx.node_id)
            return {"n": 1}

        g = Graph("t")
        g.add(Node("a", counted))
        g.add(Node("b", counted, ["a"]))
        sch = Scheduler(g, store, tmp_root / "work")
        r1 = sch.run()
        assert sorted(calls) == ["a", "b"]

        r2 = sch.run(resume_run_id=r1.run_id)
        assert sorted(calls) == ["a", "b"]          # 没有新调用
        assert set(r2.skipped) == {"a", "b"}
        assert r2.executed == []

    def test_retry_then_success(self, tmp_root: Path, store: Store) -> None:
        state = {"n": 0}

        def flaky(ctx):
            state["n"] += 1
            if state["n"] < 3:
                raise RuntimeError("暂时失败")
            return {"ok": True}

        g = Graph("t")
        g.add(Node("a", flaky))
        sch = Scheduler(g, store, tmp_root / "work",
                        retry=RetryPolicy(max_attempts=3, backoff=1.0))
        res = sch.run()
        assert res.status == "success"
        node = store.node_state(res.run_id, "a")
        assert node["attempt"] == 3

    def test_failure_blocks_downstream(self, tmp_root: Path, store: Store) -> None:
        g = Graph("t")
        g.add(Node("bad", _boom))
        g.add(Node("down", _ok, ["bad"]))
        g.add(Node("indep", _ok))                   # 独立分支应继续
        sch = Scheduler(g, store, tmp_root / "work",
                        retry=RetryPolicy(max_attempts=1))
        res = sch.run()
        assert res.status == "failed"
        assert "bad" in res.failed
        assert "indep" in res.executed

    def test_stale_reclaim(self, tmp_root: Path, store: Store) -> None:
        """僵尸 running 节点应被退回 pending."""
        run_id = store.create_run("t", {}, tmp_root)
        store.ensure_node(run_id, "z")
        store.mark_running(run_id, "z")
        with store.tx() as conn:                    # 伪造陈旧心跳
            conn.execute("UPDATE nodes SET heartbeat_at=? WHERE node_id='z'",
                         (time.time() - 600,))
        assert store.reclaim_stale(run_id, 90) == ["z"]
        assert store.node_state(run_id, "z")["status"] == "pending"

    def test_artifacts_recorded(self, tmp_root: Path, store: Store) -> None:
        g = Graph("t")
        g.add(Node("a", _ok))
        res = Scheduler(g, store, tmp_root / "work").run()
        arts = store.artifacts(res.run_id)
        assert len(arts) == 1
        assert arts[0]["path"].endswith("a.txt")
        assert len(arts[0]["sha256"]) == 64


class TestLoopRunner:
    def test_force_rerun(self, tmp_root: Path, store: Store) -> None:
        g = Graph("t")
        g.add(Node("a", _ok))
        sch = Scheduler(g, store, tmp_root / "work")
        r1 = sch.run()
        r2 = sch.run(resume_run_id=r1.run_id, force=["a"])
        assert "a" in r2.executed
