"""调参队列：提交、暂停、续跑、重试、持久化、崩溃恢复。"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
import pytest

from kunai_std.ml.queue import TuneQueue


@pytest.fixture()
def env(tmp_path):
    rng = np.random.default_rng(5)
    n = 300
    df = pd.DataFrame({"age": rng.normal(58, 10, n), "crp": np.abs(rng.normal(8, 3, n))})
    df["y"] = ((-6 + 0.07 * df.age + 0.3 * df.crp + rng.normal(0, 1, n)) > 0.5).astype(int)
    csv = tmp_path / "d.csv"
    df.to_csv(csv, index=False, encoding="utf-8-sig")
    return {"csv": str(csv), "q": TuneQueue(tmp_path / "queue")}


def _wait(q, job_id, states, timeout=90.0):
    # 整套跑时前面几百个测试已把 CPU 占满，worker 线程被挤慢；30s 会偶发
    # "还在 running" 的假失败（单跑必过）。给足时间，断言语义不变。
    end = time.time() + timeout
    while time.time() < end:
        job = q.get(job_id)
        if job["status"] in states:
            return job
        time.sleep(0.05)
    return q.get(job_id)


def test_submit_expands_grid_and_persists(env):
    q, csv = env["q"], env["csv"]
    job = q.submit(csv, "y", ["age", "crp"], grid={"max_iter": [20, 40, 60]}, cv=3)
    assert len(job["items"]) == 3
    assert job["status"] == "pending"
    assert all(it["status"] == "pending" for it in job["items"])
    # 落盘即持久化：新实例能读到，且参数是原生类型（能 json 序列化）
    again = TuneQueue(q.root).get(job["id"])
    assert again["items"][0]["params"]["max_iter"] in (20, 40, 60)

    with pytest.raises(ValueError, match="参数网格为空"):
        q.submit(csv, "y", ["age"], grid={})
    with pytest.raises(FileNotFoundError):
        q.submit(str(q.root / "nope.csv"), "y", ["age"], grid={"a": [1]})


def test_run_completes_and_reports_best(env):
    q, csv = env["q"], env["csv"]
    job = q.submit(csv, "y", ["age", "crp"], grid={"max_iter": [20, 40]}, cv=3)
    q.run_to_completion(job["id"])
    done = q.get(job["id"])
    assert done["status"] == "success"
    assert all(it["status"] == "success" and it["score"] for it in done["items"])
    best = q.best(job["id"])
    assert best["score"] == max(it["score"] for it in done["items"])
    assert "unstable" in best
    assert len(q.items(job["id"])) == 2


def test_partial_when_some_combos_invalid(env):
    """一组合法 + 一组参数非法 → partial，不能报 success。"""
    q, csv = env["q"], env["csv"]
    job = q.submit(csv, "y", ["age", "crp"],
                   grid=[{"max_iter": 20}, {"不存在的参数": 1}], cv=3)
    q.run_to_completion(job["id"])
    got = q.get(job["id"])
    assert got["status"] == "partial"
    statuses = sorted(it["status"] for it in got["items"])
    assert statuses == ["failed", "success"]
    failed = next(it for it in got["items"] if it["status"] == "failed")
    assert "TypeError" in failed["error"]


def test_retry_resets_only_failed(env):
    q, csv = env["q"], env["csv"]
    job = q.submit(csv, "y", ["age", "crp"],
                   grid=[{"max_iter": 20}, {"不存在的参数": 1}], cv=3)
    q.run_to_completion(job["id"])
    ok_score = next(it["score"] for it in q.get(job["id"])["items"]
                    if it["status"] == "success")

    info = q.retry(job["id"])
    assert info["reset"] == 1, "只应重置失败的那一组"
    _wait(q, job["id"], {"partial", "failed", "success"})
    after = q.get(job["id"])
    # 成功项的成绩不能被重跑覆盖
    assert next(it["score"] for it in after["items"] if it["status"] == "success") == ok_score
    assert after["status"] == "partial"

    assert q.retry(job["id"], only_failed=False)["reset"] == 2


def test_pause_between_combos_then_resume(env):
    """暂停只在组合之间生效；续跑跳过已完成的组合。"""
    q, csv = env["q"], env["csv"]
    # 组合数不能少：3 组在 300 行上跑不到 1 秒，暂停请求发出去时 job 可能已经结束，
    # 「暂停在组合之间」根本来不及发生——问题是太快，不是太慢。5 组留出足够间隙。
    job = q.submit(csv, "y", ["age", "crp"], grid={"max_iter": [10, 20, 40, 80, 160]},
                   cv=5)
    q.start(job["id"])
    for _ in range(400):
        cur = q.get(job["id"])
        done = sum(1 for i in cur["items"] if i["status"] in ("success", "failed"))
        if done >= 1 and done < len(cur["items"]):
            break
        if cur["status"] in ("success", "failed"):
            break
        time.sleep(0.02)
    q.pause(job["id"])
    paused = _wait(q, job["id"], {"paused", "success", "failed"})
    n_done = sum(1 for i in paused["items"] if i["status"] == "success")
    assert paused["status"] == "paused"
    assert 0 < n_done < len(paused["items"])

    # 暂停期间不会再有组合完成
    time.sleep(0.3)
    assert sum(1 for i in q.get(job["id"])["items"] if i["status"] == "success") == n_done

    q.resume(job["id"])
    # 整套跑时 CPU 被四百多个测试占满，续跑剩余组合可能远超 90 秒；
    # 断言的是"续跑能跑完"，不是"在某个墙钟时间内跑完"——超时只能说明机器忙。
    final = _wait(q, job["id"], {"success", "partial", "failed"}, timeout=120)
    assert final["status"] == "success", {
        "status": final["status"],
        "done": sum(1 for i in final["items"] if i["status"] == "success"),
        "total": len(final["items"]),
        "pending": sum(1 for i in final["items"] if i["status"] == "pending"),
    }
    assert all(i["status"] == "success" for i in final["items"])


def test_resume_without_pending_is_rejected(env):
    q, csv = env["q"], env["csv"]
    job = q.submit(csv, "y", ["age"], grid={"不存在的参数": 1}, cv=3)
    q.run_to_completion(job["id"])
    assert q.get(job["id"])["status"] == "failed"
    with pytest.raises(ValueError, match="没有待跑的组合"):
        q.resume(job["id"])


def test_recover_marks_interrupted_running_job(env):
    """模拟进程被杀：手工把状态改成 running，recover 应改回可续跑状态。"""
    q, csv = env["q"], env["csv"]
    job = q.submit(csv, "y", ["age"], grid={"max_iter": [20]}, cv=3)
    path = q.jobs_dir / f"{job['id']}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["status"] = "running"
    raw["items"][0]["status"] = "running"
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    fresh = TuneQueue(q.root)
    assert fresh.recover() == [job["id"]]
    fixed = fresh.get(job["id"])
    assert fixed["status"] == "interrupted"
    assert fixed["items"][0]["status"] == "pending"

    fresh.resume(job["id"])
    assert _wait(fresh, job["id"], {"success", "failed"})["status"] == "success"


def test_cancel_and_export(env):
    q, csv = env["q"], env["csv"]
    job = q.submit(csv, "y", ["age", "crp"], grid={"max_iter": [20, 40]}, cv=3)
    q.cancel(job["id"])
    assert q.get(job["id"])["status"] == "cancelled"
    assert all(i["status"] == "cancelled" for i in q.get(job["id"])["items"])

    job2 = q.submit(csv, "y", ["age", "crp"], grid={"max_iter": [20]}, cv=3)
    q.run_to_completion(job2["id"])
    out = q.export(job2["id"])
    assert out.exists()
    table = pd.read_csv(out)
    assert {"idx", "status", "score"} <= set(table.columns)
    assert len(table) == 1

    assert q.estimate({"a": [1, 2], "b": ["x"]}, cv=5) == {
        "combos": 2, "cv": 5, "total_fits": 10}
    assert q.delete(job["id"]) is True
    with pytest.raises(KeyError):
        q.get(job["id"])


def test_worker_restarts_after_idle(env):
    """worker 空闲退出后必须能被重新唤起。

    真实故障：``_loop`` 决定 return 之后、线程真正结束之前 ``is_alive()`` 仍是 True，
    此时 ``_ensure_worker`` 会误判"已经有 worker"而不新建线程，新任务永远挂在 pending
    （整套跑 CPU 被占满时偶发；表现为 pause→resume 后状态一直 running）。
    """
    q, csv = env["q"], env["csv"]

    first = q.submit(csv, "y", ["age"], grid={"max_iter": [20, 40]}, cv=3)
    q.start(first["id"])
    done = _wait(q, first["id"], {"success", "partial", "failed"})
    assert done["status"] == "success"

    # 空闲后 worker 应已退出并把句柄置空（否则下次无从判断该不该新建）
    for _ in range(100):
        if q._worker is None:
            break
        time.sleep(0.05)
    assert q._worker is None, "空闲退出后 _worker 应被置为 None"

    second = q.submit(csv, "y", ["age"], grid={"max_iter": [60]}, cv=3)
    q.start(second["id"])
    done2 = _wait(q, second["id"], {"success", "partial", "failed"}, timeout=60)
    assert done2["status"] == "success"


def test_pause_then_resume_repeatedly(env):
    """连续暂停/续跑三轮：每轮都要能继续，状态不会卡在 running。"""
    q, csv = env["q"], env["csv"]
    job = q.submit(csv, "y", ["age", "crp"],
                   grid={"max_iter": [10, 20, 40, 80, 160, 320, 640]}, cv=3)
    q.start(job["id"])
    for _ in range(3):
        for _ in range(400):
            cur = q.get(job["id"])
            if cur["status"] in ("success", "partial", "failed"):
                break
            if any(i["status"] == "running" for i in cur["items"]):
                break
            time.sleep(0.02)
        if q.get(job["id"])["status"] in ("success", "partial", "failed"):
            break
        q.pause(job["id"])
        _wait(q, job["id"], {"paused", "success", "partial", "failed"})
        q.resume(job["id"])
    final = _wait(q, job["id"], {"success", "partial", "failed"})
    assert final["status"] == "success", final
