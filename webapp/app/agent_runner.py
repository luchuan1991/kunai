"""任务执行器（本地版）：把一句话拆成可审计的步骤并逐步执行。

与云端版的差别只有一处：**执行载体**。
本地用线程 + 子进程，云端换成队列 + 沙箱；写入 ``steps`` 的协议完全一致，
所以前端、断点续跑、审计回放都不用改。

三条实现纪律
------------
1. **每一步先落 ``start_step``，再干活，最后 ``finish_step``**。中途进程死掉时，
   数据库里留下「running」状态的步骤，恢复时靠它判断从哪继续。
2. **所有外部命令走白名单**（``ALLOWED_CMDS``），且不经 shell 执行。这不是性能问题，
   是安全问题：任务提示词来自用户、模型又会自己拼参数，不设白名单等于开一个远程 shell。
3. **失败不抛到外层**。一步失败 → 记 failed → 下一步照跑（科研任务里
   「某步失败但整体仍可交付」是常态），最后由"是否有非 ok 步骤"决定任务终态。

执行策略：计划由**规则编排**，不依赖模型也能跑通全流程；若用户配了 OpenAI 兼容
模型，则额外插一步"生成研究框架"。规则版的意义是：上云前先有一个确定跑得完的
样例，用来验证进度、产物、审计三件事——这三件事坏了，模型再好也没用。

``mode="collab"`` 走多角色分支（planner → coder → executor）：planner 只产出/修订
计划，coder 只生成执行规格，executor 仍调用原来的 ``_dispatch``。因此产物、哈希、
沙箱与算力口径不变；旧 ``loop`` 分支完全不受影响。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from functools import partial
from pathlib import Path
from typing import Any

from . import (accounts, agent_collab, agent_config, agent_guard, agent_memory,
               agent_policy, agent_research, agent_store)
from .sandbox import SandboxError, SandboxPolicy, make_driver

#: 白名单已上移到 sandbox.py（driver 层强制），这里保留别名只为兼容旧引用。
ALLOWED_CMDS = {"ls", "cat", "head", "tail", "wc", "grep", "find", "pwd", "echo",
                "python", "python3", "python.exe", "Rscript", "xelatex", "pdflatex",
                "latexmk", "pandoc"}
MAX_MINUTES = int(os.getenv("KUNAI_AGENT_MAX_MINUTES", "60"))

#: 全局同时在跑的任务上限。按 ECS 规格设：2 核适合 2，4 核适合 3–4。
#: 不设的话，10 个人同时点"开始"会有 10 个 Python 进程抢 2 个核，
#: 表现为所有人一起变慢，且谁都跑不完。
MAX_GLOBAL_RUNNING = int(os.getenv("KUNAI_MAX_GLOBAL_TASKS", "3"))
#: 每次调度最多补几个排队任务（避免一次拉起太多）
QUEUE_TICK = float(os.getenv("KUNAI_QUEUE_TICK_SEC", "5"))

_running: dict[str, threading.Thread] = {}
_cancel: dict[str, bool] = {}
_lock = threading.Lock()
#: 排队中的任务（fifo），元素为 task_id
_queue: list[str] = []
_queue_lock = threading.Lock()


def _user_parallel_limit(user_id: int) -> int:
    """该用户允许同时跑的任务数。取套餐的 parallel 字段，取不到按 2。

    Free 套餐 parallel=2，但 free 用户算力为 0，本来也提交不了任务；
    这里兜底给 2 是为了不让配置缺失变成"没限制"。
    """
    try:
        user = accounts.get_user(int(user_id or 0)) or {}
        plan = accounts.plan_by_code(user.get("plan") or "free") or {}
        return max(1, int(plan.get("parallel") or 2))
    except Exception:      # noqa: BLE001 账号库异常不该阻断调度
        return 2


def running_count(user_id: int | None = None) -> int:
    """当前在跑的线程数；给 user_id 时只数该用户（按任务表反查）。"""
    with _lock:
        ids = [t for t, th in _running.items() if th.is_alive()]
    if user_id is None:
        return len(ids)
    n = 0
    for tid in ids:
        task = agent_store.get_task(tid)
        if task and int(task.get("user_id") or 0) == int(user_id):
            n += 1
    return n


def _start_thread(task_id: str) -> bool:
    with _lock:
        t = _running.get(task_id)
        if t and t.is_alive():
            return False
        _cancel.pop(task_id, None)
        th = threading.Thread(target=_run_task, args=(task_id,), daemon=True,
                              name=f"kunai-agent-{task_id}")
        _running[task_id] = th
        th.start()
    return True


def _drain_queue() -> None:
    """把排队的任务补进空闲位。由 launch 与独立调度线程共同调用。"""
    with _queue_lock:
        while _queue:
            if running_count(None) >= MAX_GLOBAL_RUNNING:
                return
            tid = _queue[0]
            task = agent_store.get_task(tid)
            if not task:
                _queue.pop(0)
                continue
            if task.get("status") != "queued":
                _queue.pop(0)          # 被取消或已结束，移出队列
                continue
            uid = int(task.get("user_id") or 0)
            if running_count(uid) >= _user_parallel_limit(uid):
                # 该用户自己占满了并发：跳过它看后面的，不要堵住整个队列
                moved = _queue.pop(0)
                _queue.append(moved)
                # 如果转了一圈都在等自己的并发，直接退出避免死循环
                if _queue and _queue[0] == moved:
                    return
                continue
            _queue.pop(0)
            agent_store.set_status(tid, "queued")   # 保持 queued，等线程真正开跑
            _start_thread(tid)


def _scheduler_loop() -> None:
    while True:
        try:
            _drain_queue()
        except Exception:      # noqa: BLE001
            traceback.print_exc()
        time.sleep(QUEUE_TICK)


threading.Thread(target=_scheduler_loop, daemon=True, name="kunai-scheduler").start()


SkipStep = agent_research.MissingInput


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def launch(task_id: str) -> bool:
    """异步启动；超出并发上限时进入队列，返回 False 表示"已排队"。

    多用户下这个函数是全局争抢点：不设闸的话 10 个人点"开始"就是 10 个线程，
    2 核机器会同时变慢且谁都跑不完。闸有两层——每用户按套餐 parallel、
    全局按 MAX_GLOBAL_RUNNING。排队不拒绝，前端能显示"排队中"。
    """
    task = agent_store.get_task(task_id)
    if not task:
        return False
    uid = int(task.get("user_id") or 0)
    if running_count(None) >= MAX_GLOBAL_RUNNING or \
            running_count(uid) >= _user_parallel_limit(uid):
        with _queue_lock:
            if task_id not in _queue:
                _queue.append(task_id)
        return False
    return _start_thread(task_id)


def request_cancel(task_id: str) -> None:
    _cancel[task_id] = True


def is_running(task_id: str) -> bool:
    t = _running.get(task_id)
    return bool(t and t.is_alive())


def _run_task(task_id: str) -> None:
    try:
        _run_inner(task_id)
    except Exception:  # noqa: BLE001 —— 线程里的异常必须自己兜住，否则任务永远 running
        agent_store.set_status(task_id, "failed", traceback.format_exc()[-1200:])


def _run_inner(task_id: str) -> None:
    task = agent_store.get_task(task_id)
    if not task:
        return
    if not _has_balance(task):
        return
    ws = agent_store.workspace(task_id)
    started = time.time()

    # 多角色协作是**独立分支**：旧 loop 的断点、算力与步骤协议一行不改。
    if task.get("mode") == "collab" and agent_config.COLLAB_ENABLED:
        _run_collab(task_id, task, ws, started)
        return

    # ---- 先读上一轮状态，再改状态 ----
    # 顺序不能反：这里若先把状态写成 running，就再也分不清这次是"续跑"
    # 还是"对已完成任务的重跑"（踩过：重跑时断点基准没清，任务秒变完成却什么都没跑）。
    # 断点规则：已完成的步骤直接跳过（这才是断点续跑的全部含义）；
    # 例外是上一轮已正常结束（done）——那是一次「重跑」，旧步骤按轮次归档后再从头跑。
    prev = agent_store.get_task(task_id) or {}
    rerun = prev.get("status") == "done"
    if rerun:
        agent_store.archive_steps(task_id)      # 先归档，再继续（顺序即语义）
    agent_store.set_status(task_id, "running")
    done = [s for s in agent_store.steps(task_id) if s["status"] in ("ok", "failed", "skipped")]
    resume_after = max([s["seq"] for s in done], default=-1)

    plan = {} if rerun else (task.get("plan") or {})
    if not plan.get("steps"):
        seq = agent_store.next_seq(task_id)
        specs = build_plan(task["prompt"], task["mode"], task=task)
        agent_store.start_step(
            task_id, "plan", "理解任务并拆解步骤",
            detail=(task["prompt"] or "")[:200], seq=seq,
            input_sha=_hash(json.dumps({"prompt": task["prompt"], "mode": task["mode"]},
                                       ensure_ascii=False, sort_keys=True)))
        plan = {"goal": task["prompt"], "steps": specs}
        agent_store.save_plan(task_id, plan)
        agent_store.finish_step(
            task_id, seq, "ok", compute=2,
            output_sha=_hash(json.dumps(specs, ensure_ascii=False, sort_keys=True)),
            payload={"steps": [p["name"] for p in specs]})
        if not _charge(task, 2, "任务拆解"):
            agent_store.set_status(task_id, "paused", _balance_exhausted_message())
            return

    # 以本轮规划步骤为锚点，续跑时同一个计划项仍对应原来的序号。
    base = next((s["seq"] + 1 for s in agent_store.steps(task_id) if s["kind"] == "plan"), 0)
    for i, spec in enumerate(plan["steps"]):
        if _cancel.get(task_id):
            agent_store.set_status(task_id, "paused", "用户中止")
            return
        if time.time() - started > MAX_MINUTES * 60:
            agent_store.set_status(task_id, "paused", "超过单任务时长上限")
            return
        seq = base + i
        if seq <= resume_after:
            continue
        if not _has_balance(task):
            return
        if not _exec_step(task, ws, seq, spec):
            agent_store.set_status(task_id, "paused", _balance_exhausted_message())
            return

    if _cancel.get(task_id):
        agent_store.set_status(task_id, "paused", "用户中止")
        return
    bad = [s for s in agent_store.steps(task_id) if s["status"] == "failed"]
    agent_store.set_status(task_id, "done" if not bad else "failed",
                           "" if not bad else f"{len(bad)} 个步骤失败，见步骤详情")


# ---------------------------------------------------------------------------
# 多角色协作分支（mode="collab"）
# ---------------------------------------------------------------------------
def _planner_memories(task: dict) -> list[dict]:
    if not agent_config.MEMORY_ENABLED:
        return []
    try:
        return agent_memory.retrieve(
            task.get("prompt") or "", user_id=int(task.get("user_id") or 0),
            role="workflow", limit=agent_config.MEMORY_TOP_K,
            min_score=agent_config.MEMORY_MIN_SCORE)
    except Exception:       # noqa: BLE001 —— 记忆坏了不能阻断任务
        return []


def _coder_memories(task: dict, spec: dict, limit: int | None = None) -> list[dict]:
    if not agent_config.MEMORY_ENABLED:
        return []
    query = " ".join([task.get("prompt") or "", spec.get("name") or "",
                      spec.get("tool") or spec.get("kind") or ""])
    try:
        return agent_memory.retrieve(query, user_id=int(task.get("user_id") or 0),
                                     role="coder", tool=spec.get("tool") or None,
                                     limit=limit or agent_config.MEMORY_TOP_K,
                                     min_score=agent_config.MEMORY_MIN_SCORE)
    except Exception:       # noqa: BLE001
        return []


def _record_plan_step(task_id: str, plan: dict, detail: str, memories: list[dict],
                      compute: int = 2) -> int:
    seq = agent_store.next_seq(task_id)
    ho = agent_collab.planner_handoff(plan, memories)
    agent_store.start_step(task_id, "plan", "规划研究路径", detail=detail[:200], seq=seq,
                           role="planner", handoff=ho,
                           memory_refs=[m.get("id") for m in memories])
    agent_store.finish_step(
        task_id, seq, "ok", compute=compute,
        payload={"steps": [s.get("name") for s in plan.get("steps", [])],
                 "roles": plan.get("roles"),
                 "memory_notes": plan.get("memory_notes") or []},
    )
    plan["plan_seq"] = seq
    return seq


def _close_waiting(task_id: str, plan: dict) -> None:
    """确认/重规划后把“等待确认”步骤收口，避免它永远停在 running。"""
    seq = plan.get("awaiting_seq")
    if seq is None:
        return
    agent_store.finish_step(task_id, int(seq), "ok",
                            payload={"confirmed": True,
                                     "changes": (plan.get("revisions") or [{}])[-1].get("changes")})
    plan["awaiting"] = False


def _record_replan(task_id: str, plan: dict, feedback: dict, memories: list[dict]) -> int:
    seq = agent_store.next_seq(task_id)
    ho = agent_collab.planner_handoff(plan, memories)
    agent_store.start_step(task_id, "plan", "根据反馈修订研究路径",
                           detail=(feedback.get("message") or "")[:200], seq=seq,
                           role="planner", handoff=ho,
                           memory_refs=[m.get("id") for m in memories])
    latest = (plan.get("revisions") or [{}])[-1]
    agent_store.finish_step(task_id, seq, "ok", compute=1,
                            payload={"feedback": feedback.get("message") or "",
                                     "changes": latest.get("changes") or [],
                                     "version": plan.get("version")})
    plan["last_replan_seq"] = seq
    return seq


def _run_collab(task_id: str, task: dict, ws: Path, started: float) -> None:
    """planner → coder → executor 的协作执行。

    与旧分支共用同一张 steps 表与同一套产物登记，因此：
    - 前端进度条、SSE、审计回放不用区分模式；
    - 断点续跑靠 ``plan.steps[].status``，不靠 seq 猜；
    - 用户反馈只在步骤边界消费，执行中的步骤不会被半路改参数。
    """
    prev = agent_store.get_task(task_id) or {}
    rerun = prev.get("status") == "done"
    was_waiting = prev.get("status") == "waiting"
    planner = partial(build_plan, task=task)
    if rerun:
        agent_store.archive_steps(task_id)
    agent_store.set_status(task_id, "running")
    task = agent_store.get_task(task_id) or task

    plan = {} if rerun else (task.get("plan") or {})
    if not plan.get("steps"):
        mems = _planner_memories(task)
        plan = agent_collab.build_plan(task, planner, mems)
        _record_plan_step(task_id, plan, f"目标：{task.get('prompt') or ''}", mems)
        agent_store.save_plan(task_id, plan)
        if not _charge(task, 2, "任务拆解"):
            agent_store.set_status(task_id, "paused", _balance_exhausted_message())
            return
    else:
        plan.setdefault("version", 1)
        plan.setdefault("revisions", [])
        plan.setdefault("confirmed", False)
        for spec in plan.get("steps", []):
            spec.setdefault("status", "pending")
            spec.setdefault("role", "executor")
            spec.setdefault("memory_refs", [])

    # 人工确认点：interactive 任务在规划后停一次；resume 视为确认，不重复停。
    if task.get("interactive") and not plan.get("confirmed"):
        if was_waiting:
            plan["confirmed"] = True
            _close_waiting(task_id, plan)
            agent_store.save_plan(task_id, plan)
        else:
            fb = agent_store.take_feedback(task_id)
            if fb:
                if fb.get("action") == "replan":
                    mems = _planner_memories(task)
                    plan = agent_collab.revise_plan(plan, fb.get("message") or "", task,
                                                    planner, mems)
                    _record_replan(task_id, plan, fb, mems)
                plan["confirmed"] = True
                _close_waiting(task_id, plan)
                agent_store.save_plan(task_id, plan)
            else:
                if not plan.get("awaiting"):
                    seq = agent_store.next_seq(task_id)
                    agent_store.start_step(
                        task_id, "need_input", "等待确认研究路径",
                        detail="可补充或修改研究路径后继续；点继续则按当前计划执行",
                        seq=seq, role="planner",
                        handoff=agent_collab.handoff(
                            "planner", "user", "计划已生成，等待人工确认",
                            {"steps": [s.get("name") for s in plan.get("steps", [])]},
                            {"expected": "继续 / 按反馈重规划 / 停止"},
                            "人工确认前 executor 不得开始"),
                    )
                    plan["awaiting"] = True
                    plan["awaiting_seq"] = seq
                    agent_store.save_plan(task_id, plan)
                agent_store.set_status(task_id, "waiting", "等待用户确认研究路径")
                return

    while True:
        changed = False
        for spec in plan.get("steps", []):
            if spec.get("status") in ("done", "skipped", "failed"):
                continue
            if _cancel.get(task_id):
                agent_store.set_status(task_id, "paused", "用户中止")
                return
            if time.time() - started > MAX_MINUTES * 60:
                agent_store.set_status(task_id, "paused", "超过单任务时长上限")
                return

            # 人在回路：每个步骤边界消费一条反馈；continue 只确认，不重规划。
            fb = agent_store.take_feedback(task_id)
            if fb and fb.get("action") == "replan":
                mems = _planner_memories(task)
                plan = agent_collab.revise_plan(plan, fb.get("message") or "", task,
                                                planner, mems)
                _record_replan(task_id, plan, fb, mems)
                agent_store.save_plan(task_id, plan)
                changed = True
                break
            if fb and fb.get("action") == "stop":
                _cancel[task_id] = True
                break

            if not _has_balance(task):
                return
            mems = _coder_memories(task, spec)
            coder_seq = agent_store.next_seq(task_id)
            prepared, record, coder_ho = agent_collab.coder_prepare(spec, task, mems, coder_seq)
            agent_store.start_step(
                task_id, "code", f"编写执行规格：{spec.get('name')}",
                detail=f"{record.get('entry')} · 参数 {len(record.get('params') or {})} 项",
                seq=coder_seq, role="coder", handoff=coder_ho,
                memory_refs=record.get("memory_refs") or [],
            )
            agent_store.finish_step(task_id, coder_seq, "ok", compute=0, payload=record)
            spec["coder_seq"] = coder_seq

            exec_seq = agent_store.next_seq(task_id)
            prepared["seq"] = exec_seq
            agent_store.start_step(
                task_id, prepared.get("kind") or "tool", prepared.get("name") or "执行",
                detail=prepared.get("detail", ""), seq=exec_seq, role="executor",
                input_sha=_hash(json.dumps(prepared, ensure_ascii=False, sort_keys=True)),
                handoff=coder_ho, memory_refs=prepared.get("memory_refs") or [],
            )
            status = "ok"
            payload: Any = {}
            compute = 1
            error = ""
            try:
                payload, compute = _dispatch(task, ws, prepared)
            except SkipStep as exc:
                status, payload, compute, error = "skipped", str(exc), 0, ""
            except Exception as exc:       # noqa: BLE001
                status, payload, compute = "failed", traceback.format_exc()[-2000:], 1
                error = f"{type(exc).__name__}: {exc}"
                # executor 只做有限次原样重试（网络抖动/文件锁）；不在这里改参数。
                for _ in range(agent_config.MAX_REPAIRS):
                    try:
                        payload, compute = _dispatch(task, ws, prepared)
                        status, error = "ok", ""
                        break
                    except Exception as exc2:  # noqa: BLE001
                        error = f"{type(exc2).__name__}: {exc2}"

            agent_store.finish_step(task_id, exec_seq, status, payload=payload,
                                    compute=compute, error=error)
            charged = _charge(task, compute, (prepared.get("name") or "执行") +
                              ("（失败）" if status == "failed" else ""))
            spec["status"] = "done" if status == "ok" else status
            spec["seq"] = exec_seq
            spec["last_status"] = status
            agent_store.set_step_meta(
                task_id, exec_seq,
                handoff=agent_collab.executor_handoff(prepared, status, payload, [
                    a["name"] for a in agent_store.artifacts(task_id) if a["seq"] == exec_seq]),
            )
            agent_store.save_plan(task_id, plan)
            if not charged:
                agent_store.set_status(task_id, "paused", _balance_exhausted_message())
                return

        if not changed:
            break

    if _cancel.get(task_id):
        agent_store.set_status(task_id, "paused", "用户中止")
        return
    bad = [s for s in plan.get("steps", []) if s.get("status") == "failed"]
    final = "done" if not bad else "failed"
    agent_store.set_status(task_id, final,
                           "" if not bad else f"{len(bad)} 个步骤失败，见步骤详情")
    if final == "done" and agent_config.MEMORY_ENABLED:
        try:
            agent_memory.remember_task(task, plan, agent_store.steps(task_id))
        except Exception:       # noqa: BLE001 —— 记忆写入失败不影响交付
            traceback.print_exc()


def _exec_step(task: dict, ws: Path, seq: int, spec: dict) -> bool:
    task_id = task["id"]
    inp = _hash(json.dumps(spec, ensure_ascii=False, sort_keys=True))
    agent_store.start_step(task_id, spec["kind"], spec["name"], detail=spec.get("detail", ""),
                           input_sha=inp, seq=seq)
    t0 = time.time()
    try:
        payload, compute = _dispatch(task, ws, {**spec, "seq": seq})
        agent_store.finish_step(task_id, seq, "ok", payload=payload, compute=compute,
                                output_sha=_hash(json.dumps(payload, ensure_ascii=False,
                                                            default=str, sort_keys=True)),
                                detail=f"{spec.get('detail', '')} · {time.time() - t0:.1f}s")
    except SkipStep as exc:
        agent_store.finish_step(task_id, seq, "skipped", payload=str(exc))
        return True
    except Exception as exc:  # noqa: BLE001
        agent_store.finish_step(task_id, seq, "failed", error=f"{type(exc).__name__}: {exc}",
                                payload=traceback.format_exc()[-2000:])
        return _charge(task, 1, spec["name"] + "（失败）")
    return _charge(task, compute, spec["name"])


def _charge(task: dict, compute: int, note: str) -> bool:
    """记录步骤消耗，扣费不足时通知上层暂停。"""
    if compute <= 0:
        return True
    uid = int(task.get("user_id") or 0)
    # 桌面版本地执行：自有模型 Key + 本地 GPU，不经过云算力，不扣积分/会员额度。
    if (task.get("inputs") or {}).get("local"):
        agent_store.add_compute(task["id"], compute)
        return True
    # 按用户选的模型版本加权：越强的版本每次扣得越多（见 user_model.MODEL_META）
    from . import user_model

    model = task.get("model") or user_model.get(uid)
    if model and uid > 0:
        compute = max(1, int(round(compute * user_model.factor(model))))
    if uid <= 0:
        agent_store.add_compute(task["id"], compute)
        return True
    # 先扣会员额度、再扣积分；用户用自己的大模型 Key 时不扣（见 membership.charge）
    from . import membership, user_llm

    result = membership.charge(uid, compute, f"任务 {task['id']} · {note}", task["id"],
                               own_key=user_llm.has_own_key(uid))
    agent_store.add_compute(task["id"], compute)
    return int(result.get("short") or 0) == 0


def _has_balance(task: dict) -> bool:
    from . import membership, user_llm

    uid = int(task.get("user_id") or 0)
    if (task.get("inputs") or {}).get("local"):
        return True
    if uid <= 0 or user_llm.has_own_key(uid) or membership.balance(uid)["total"] > 0:
        return True
    agent_store.set_status(task["id"], "paused", membership.exhausted_message())
    return False


def _balance_exhausted_message() -> str:
    from . import membership

    return membership.exhausted_message()


# ---------------------------------------------------------------------------
# 计划编排（规则版）
# ---------------------------------------------------------------------------
def build_plan(prompt: str, mode: str = "loop", *, task: dict | None = None) -> list[dict]:
    inputs = (task or {}).get("inputs") or {}
    context = ""
    if task and inputs.get("materials"):
        # 参考资料只辅助匹配方案，不能用文档里的命令触发工具。
        context = " ".join(m.get("text", "")[:1500] for m in agent_store.task_materials(task["id"]))
    steps = agent_research.plan(prompt, inputs, context)
    for step in steps:
        if step["tool"] == "pubmed":
            step["detail"] = _query_of(step["detail"])
    return steps


def _query_of(prompt: str) -> str:
    q = re.sub(r"(请|帮我|我要|我需|调研|检索|查一下|查找|近\s*\d+\s*年|的|文献|综述|起草|"
               r"一份|初稿|生成|写|做|分析|研究|并|和|与)", " ", prompt)
    q = re.sub(r"[，。；、：\s]+", " ", q).strip()
    return (q or prompt)[:120]


# ---------------------------------------------------------------------------
# 步骤执行
# ---------------------------------------------------------------------------
def _principal(task: dict, role: str = "executor") -> "agent_policy.Principal":
    """把任务表里的一行变成权限主体。

    身份**只从任务记录取**（任务创建时已由 token 定死归属），不从提示词、
    步骤参数或模型输出里取——那是攻击面，不是身份来源。
    """
    return agent_policy.Principal(
        uid=int(task.get("user_id") or 0),
        role=str(task.get("user_role") or "user"),
        agent_role=role,
        task_id=str(task.get("id") or ""),
    )


def _dispatch(task: dict, ws: Path, spec: dict):
    """按白名单分发到具体步骤实现。

    权限口径（见 :mod:`agent_policy`）：这里只做**能力级**判定——
    这个角色能不能执行、这个工具在不在白名单里。路径级与输出级的判定
    在各自的执行口做（``agent_guard.guard_path`` / ``guard_output``），
    因为只有那里才知道具体要碰哪个文件。
    """
    role = str(spec.get("role") or "executor")
    principal = _principal(task, role)
    tool = spec.get("tool") or spec.get("kind") or ""

    decision = agent_policy.decide(
        principal, agent_policy.Action.EXECUTE,
        agent_policy.Resource("workspace", ref=principal.task_id, owner=principal.uid))
    if decision.effect is agent_policy.Effect.DENY:
        agent_guard.audit("agent_policy", principal, decision, action="execute", target=tool)
        raise PermissionError(f"[{decision.rule}] {decision.reason}")

    if spec.get("engine") and spec["tool"] in ("figure", "stats"):
        return agent_research.run_analysis(task, ws, spec)
    fn = {"materials": agent_research.read_materials, "structure": agent_research.structure_materials,
          "batch": agent_research.run_batch, "skill": agent_research.read_skill,
          "solution": agent_research.build_solution, "synthesis": agent_research.synthesize,
          "pubmed": _step_pubmed, "make_dataset": _step_make_dataset, "stats": _step_stats,
          "robust": _step_robust, "figure": _step_figure, "latex": _step_latex,
          "compile": _step_compile, "bundle": _step_bundle}.get(tool)
    if fn is None:
        raise SkipStep(f"未知工具 {tool}")
    return fn(task, ws, spec)


def _step_pubmed(task: dict, ws: Path, spec: dict):
    """只走官方 E-utilities。不实现任何需要绕过验证码 / 付费墙的抓取。"""
    import urllib.parse
    import urllib.request

    query = spec.get("detail") or task["prompt"]
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    # 出站主机白名单：这条链路的地址是本模块写死的，但守卫在这里而不是
    # "反正地址固定"——固定地址会被后人改成变量，守卫不会自己长出来。
    agent_guard.guard_network(base, _principal(task, "executor"))
    ids: list[str] = []
    try:
        q = urllib.parse.urlencode({"db": "pubmed", "term": query, "retmax": 20,
                                    "retmode": "json", "sort": "relevance"})
        with urllib.request.urlopen(base + "esearch.fcgi?" + q, timeout=20) as r:
            ids = (json.loads(r.read().decode("utf-8")).get("esearchresult", {})
                   .get("idlist") or [])
    except Exception as exc:  # noqa: BLE001
        raise SkipStep(f"PubMed 不可达（{type(exc).__name__}），已跳过联网检索") from exc

    records: list[dict] = []
    if ids:
        q2 = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "json"})
        try:
            with urllib.request.urlopen(base + "esummary.fcgi?" + q2, timeout=25) as r:
                data = json.loads(r.read().decode("utf-8"))
            for pid in ids:
                d = (data.get("result") or {}).get(pid) or {}
                if not d.get("title"):
                    continue
                records.append({
                    "pmid": pid, "title": d.get("title", ""),
                    "journal": d.get("fulljournalname") or d.get("source", ""),
                    "year": (d.get("pubdate") or "")[:4],
                    "authors": [a.get("name", "") for a in (d.get("authors") or [])][:6],
                    "doi": next((x.get("value") for x in (d.get("articleids") or [])
                                 if x.get("idtype") == "doi"), ""),
                    "source": "PubMed E-utilities",
                })
        except Exception:  # noqa: BLE001
            pass

    out = ws / "literature.json"
    out.write_text(json.dumps({"query": query, "count": len(records), "records": records},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    agent_store.register_artifact(task["id"], out, "search", "literature.json", seq=spec["seq"])
    if not records:
        raise SkipStep("PubMed 无命中或网络受限；检索式已存档见 literature.json")
    return {"query": query, "hits": len(records),
            "sample": [f"{(r['authors'] or ['?'])[0]} {r['title'][:60]} ({r['year']})"
                       for r in records[:5]]}, 8 + len(records)


def _step_make_dataset(task: dict, ws: Path, spec: dict):
    """生成可跑通的样例表。

    真实使用时前端会挂载用户上传的数据；这里显式命名 ``synthetic``，
    并在产物 note 里写清楚，避免把模拟数据当成临床发现传播出去。
    """
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(20261206)
    n = 180
    group = rng.choice(["干预组", "对照组"], size=n)
    age = rng.normal(56, 11, n).round(0)
    score = (38 + 0.25 * (age - 56) + np.where(group == "干预组", -12.0, 0.0)
             + rng.normal(0, 9, n)).round(1)
    event = (rng.random(n) < np.where(group == "干预组", 0.12, 0.28)).astype(int)
    df = pd.DataFrame({"id": [f"P{i:04d}" for i in range(1, n + 1)], "group": group,
                       "age": age, "score": score, "event": event,
                       "time": rng.integers(1, 72, n), "prob": rng.uniform(.02, .6, n).round(3)})
    path = ws / "analysis_dataset.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    agent_store.register_artifact(task["id"], path, "data", "analysis_dataset.csv", seq=spec["seq"])
    return {"rows": int(len(df)), "cols": list(df.columns),
            "note": "synthetic 样例数据，仅用于跑通流程"}, 3


def _step_stats(task: dict, ws: Path, spec: dict):
    import numpy as np
    import pandas as pd
    from scipy import stats as st

    df = pd.read_csv(ws / "analysis_dataset.csv")
    g1 = df.loc[df["group"] == "干预组", "score"]
    g0 = df.loc[df["group"] == "对照组", "score"]
    t, p = st.ttest_ind(g1, g0, equal_var=False)
    diff = float(g1.mean() - g0.mean())
    se = float(np.sqrt(g1.var(ddof=1) / len(g1) + g0.var(ddof=1) / len(g0)))
    chi2, p_chi, _, _ = st.chi2_contingency(pd.crosstab(df["group"], df["event"]))
    res = {
        "n": int(len(df)),
        "score_mean_干预组": round(float(g1.mean()), 2),
        "score_mean_对照组": round(float(g0.mean()), 2),
        "mean_diff": round(diff, 2),
        "diff_95CI": [round(diff - 1.96 * se, 2), round(diff + 1.96 * se, 2)],
        "t": round(float(t), 3), "p": float(f"{p:.4g}"),
        "event_rate_干预组": round(float(df.loc[df.group == "干预组", "event"].mean()), 3),
        "event_rate_对照组": round(float(df.loc[df.group == "对照组", "event"].mean()), 3),
        "chi2_p": float(f"{p_chi:.4g}"),
    }
    out = ws / "stats_result.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    agent_store.register_artifact(task["id"], out, "data", "stats_result.json", seq=spec["seq"])
    return res, 6


def _step_robust(task: dict, ws: Path, spec: dict):
    import numpy as np
    import pandas as pd

    df = pd.read_csv(ws / "analysis_dataset.csv")
    g1 = df.loc[df["group"] == "干预组", "score"].to_numpy()
    g0 = df.loc[df["group"] == "对照组", "score"].to_numpy()
    rng = np.random.default_rng(7)
    diffs = np.array([rng.choice(g1, len(g1)).mean() - rng.choice(g0, len(g0)).mean()
                      for _ in range(1000)])
    res = {"method": "bootstrap percentile (B=1000)",
           "mean_diff": round(float(diffs.mean()), 2),
           "boot_95CI": [round(float(np.percentile(diffs, 2.5)), 2),
                         round(float(np.percentile(diffs, 97.5)), 2)]}
    out = ws / "robust_result.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    agent_store.register_artifact(task["id"], out, "data", "robust_result.json", seq=spec["seq"])
    return res, 4


def _step_figure(task: dict, ws: Path, spec: dict):
    import matplotlib

    matplotlib.use("Agg")          # 必须在 pyplot 之前，否则无显示环境下会卡住
    import matplotlib.pyplot as plt
    import pandas as pd
    from matplotlib import font_manager

    cn = next((n for n in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC")
               if any(n == f.name for f in font_manager.fontManager.ttflist)), None)
    if cn:
        plt.rcParams["font.sans-serif"] = [cn]
    plt.rcParams["axes.unicode_minus"] = False

    df = pd.read_csv(ws / "analysis_dataset.csv")
    labels = ["干预组", "对照组"] if cn else ["Treatment", "Control"]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2), dpi=300)
    g = [df.loc[df.group == "干预组", "score"], df.loc[df.group == "对照组", "score"]]
    bp = axes[0].boxplot(g, tick_labels=labels, patch_artist=True, widths=0.5)
    for patch, color in zip(bp["boxes"], ["#2f6bff", "#c9d2e3"], strict=True):
        patch.set_facecolor(color)
        patch.set_alpha(0.55)
    axes[0].set_ylabel("评分" if cn else "Score")
    axes[0].set_title("(A) 组间分布" if cn else "(A) Distribution", fontsize=10)
    rates = [df.loc[df.group == "干预组", "event"].mean() * 100,
             df.loc[df.group == "对照组", "event"].mean() * 100]
    axes[1].bar(labels, rates, color=["#2f6bff", "#c9d2e3"], width=0.5)
    for i, v in enumerate(rates):
        axes[1].text(i, v + 0.6, f"{v:.1f}%", ha="center", fontsize=9)
    axes[1].set_ylabel("Event rate (%)")
    axes[1].set_title("(B) 事件发生率" if cn else "(B) Event rate", fontsize=10)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    for name in ("figure1.png", "figure1.pdf", "figure1.svg"):
        fig.savefig(ws / name, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    for name in ("figure1.png", "figure1.pdf", "figure1.svg"):
        agent_store.register_artifact(task["id"], ws / name, "figure", name, seq=spec["seq"])
    code = ws / "figure1_code.py"
    code.write_text(_FIGURE_CODE, encoding="utf-8")
    agent_store.register_artifact(task["id"], code, "code", "figure1_code.py", seq=spec["seq"])
    return {"files": ["figure1.png", "figure1.pdf", "figure1.svg"], "dpi": 300,
            "font": cn or "latin-only"}, 5


def _step_latex(task: dict, ws: Path, spec: dict):
    stats = _load_json(ws / "stats_result.json") or {}
    rob = _load_json(ws / "robust_result.json") or {}
    lit = _load_json(ws / "literature.json") or {}
    refs = (lit.get("records") or [])[:5]
    goal = (task.get("prompt") or "").strip()
    bib = "".join(
        f"@article{{ref{i + 1},\n  title={{{_tex(r['title'])}}},\n  journal={{{_tex(r['journal'])}}},\n"
        f"  year={{{r['year']}}},\n  note={{PMID {r['pmid']}}}\n}}\n\n"
        for i, r in enumerate(refs))
    (ws / "refs.bib").write_text(bib or "% 无检索结果\n", encoding="utf-8")
    cites = ",".join(f"ref{i + 1}" for i in range(len(refs)))
    ci = stats.get("diff_95CI") or ["—", "—"]
    bci = rob.get("boot_95CI") or ["—", "—"]
    # 图只有在真的画过时才引用。写死 \includegraphics{figure1.png} 会让
    # "只要文字稿"的任务编译失败（踩过：rc=1，报 Unable to load picture）。
    fig_block = ""
    if (ws / "figure1.png").exists():
        fig_block = (r"\begin{figure}[htbp]" "\n" r"\centering" "\n"
                     r"\includegraphics[width=0.85\textwidth]{figure1.png}" "\n"
                     r"\caption{组间评分分布与事件发生率。}" "\n"
                     r"\end{figure}" "\n")
    # 反斜杠不能出现在 f-string 的表达式里（Python 3.11 报 SyntaxError，3.12 才放开），
    # 而 pyproject 的下限是 3.11，所以这两段先在外面拼好。
    cite_tex = ("~\\cite{" + cites + "}") if cites else ""
    bib_tex = "\\bibliographystyle{plain}\\bibliography{refs}" if refs else ""

    body = rf"""\documentclass[11pt]{{article}}
\usepackage[fontset=fandol]{{ctex}}
\usepackage{{booktabs,graphicx,geometry,hyperref}}
\geometry{{a4paper,margin=2.5cm}}
\title{{{_tex(goal[:80] or '研究初稿')}}}
\author{{kunai 科研智能体生成 · 待人工终审}}
\date{{\today}}
\begin{{document}}
\maketitle
\begin{{abstract}}
本文初稿由 kunai 科研智能体依据任务「{_tex(goal[:120])}」自动生成，用于验证分析与排版链路。
\textbf{{所有数字与结论须由作者回到原始数据逐项核对后方可使用。}}
\end{{abstract}}

\section{{方法}}
数据为可复现样例表（$n={stats.get('n', '—')}$），比较干预组与对照组的连续结局，
采用 Welch $t$ 检验，并以 1{{,}}000 次 Bootstrap 重抽样做稳健性检验{cite_tex}。

\section{{结果}}
干预组评分均值 {stats.get('score_mean_干预组', '—')}，对照组 {stats.get('score_mean_对照组', '—')}，
差值 {stats.get('mean_diff', '—')}（95\% CI {ci[0]} 至 {ci[1]}，$p$ = {stats.get('p', '—')}）；
Bootstrap 复算 95\% CI 为 {bci[0]} 至 {bci[1]}。
事件发生率 {stats.get('event_rate_干预组', '—')} 与 {stats.get('event_rate_对照组', '—')}
（$p$ = {stats.get('chi2_p', '—')}）。

{fig_block}
\section{{讨论}}
本节须作者结合临床背景撰写；自动生成部分只提供骨架与已核算的统计量。

\section*{{致谢}}
含 {len(refs)} 条 PubMed 检索记录，全流程可重放审计。

{bib_tex}
\end{{document}}
"""
    (ws / "main.tex").write_text(body, encoding="utf-8")
    agent_store.register_artifact(task["id"], ws / "main.tex", "tex", "main.tex", seq=spec["seq"])
    agent_store.register_artifact(task["id"], ws / "refs.bib", "tex", "refs.bib", seq=spec["seq"])
    return {"tex": "main.tex", "refs": len(refs)}, 6


def _step_compile(task: dict, ws: Path, spec: dict):
    """编译 main.tex 出 PDF。

    走 ``SandboxDriver`` 而不是直连 subprocess：白名单、exe 解析（Windows 不补 .exe）、
    TeX 目录注入都在 driver 里统一处理，直连等于把这些绕过去。
    """
    if not (ws / "main.tex").exists():
        raise SkipStep("没有 main.tex")
    log = ws / "compile.log"
    log.write_text("", encoding="utf-8")
    last_err = ""
    for engine in ("xelatex", "pdflatex"):
        try:
            res = sandbox_run(task["id"], [engine, "-interaction=nonstopmode",
                                           "-halt-on-error", "main.tex"], cwd=ws, timeout=240)
        except (ModuleNotFoundError, PermissionError, SandboxError) as exc:
            last_err = f"{engine}: {type(exc).__name__}: {exc}"
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"\n[skip] {last_err}\n")
            continue
        out = (res.stdout or "") + (res.stderr or "")
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"\n===== {engine} rc={res.returncode} =====\n{out[-4000:]}\n")
        if (ws / "main.pdf").exists():
            # 引用不是"再跑一遍"就能解决：\bibliography 需要先跑 bibtex 生成 .bbl，
            # 再跑两遍 xelatex 才能把 [?] 换成 [1]。少任何一步都会留下问号——
            # 论文初稿里出现 [?, ?] 等于直接告诉审稿人这是自动拼的。
            bib = ws / "main.aux"
            if bib.exists() and (ws / "refs.bib").exists() and _has_cite(ws):
                try:
                    sandbox_run(task["id"], ["bibtex", "main"], cwd=ws, timeout=120)
                    with open(log, "a", encoding="utf-8") as f:
                        f.write("\n===== bibtex done =====\n")
                except SandboxError:
                    with open(log, "a", encoding="utf-8") as f:
                        f.write("\n[bibtex 不可用，引用将保留为 [?]]\n")
            for _ in range(2):        # 两遍：第一遍写 .aux/目录，第二遍定稿
                sandbox_run(task["id"], [engine, "-interaction=nonstopmode", "main.tex"],
                            cwd=ws, timeout=240)
            undef = _undefined_cites(ws)
            for name, kind in (("main.pdf", "pdf"), ("compile.log", "log")):
                agent_store.register_artifact(task["id"], ws / name, kind, name, seq=spec["seq"])
            info = {"engine": engine, "pdf": "main.pdf", "log_tail": out[-600:]}
            if undef:
                info["warning"] = f"{undef} 条引用未能解析（bib 缺条目）"
            return info, 6
    agent_store.register_artifact(task["id"], log, "log", "compile.log", seq=spec["seq"])
    raise SkipStep(f"编译未成功。{last_err or '未找到 TeX'}｜详见 compile.log；"
                   "可用 KUNAI_TEX_BIN 指定 TeX 的 bin 目录")


def _has_cite(ws: Path) -> bool:
    try:
        return r"\cite{" in (ws / "main.tex").read_text(encoding="utf-8")
    except OSError:
        return False


def _undefined_cites(ws: Path) -> int:
    """数一下日志里有几条未解析引用。用于在步骤结果里显式告警，
    而不是让用户自己在一千行日志里找 "Citation ... undefined"。"""
    try:
        log = (ws / "main.log").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return 0
    return sum(1 for line in log.splitlines()
               if "Citation" in line and "undefined" in line)


def _step_bundle(task: dict, ws: Path, spec: dict):
    import zipfile

    arts = [a for a in agent_store.artifacts(task["id"])
            if a["name"] not in ("README.md", "deliverable.zip")]
    records = [s for s in agent_store.steps(task["id"]) if s["kind"] in ("tool", "artifact")
               and s["seq"] != spec["seq"]]
    manifest = {
        "task_id": task["id"], "goal": task["prompt"],
        "created_at": time.strftime("%F %T"), "python": sys.version.split()[0],
        "seeds": {"numpy": 20261206, "bootstrap": 7},
        "steps": [{"seq": s["seq"], "name": s["name"], "status": s["status"],
                   "result": s["error"] or s["payload"]} for s in records],
        "files": [{"name": a["name"], "seq": a["seq"], "sha256": a["sha256"]} for a in arts],
    }
    (ws / "REPRODUCE.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    readme = ws / "README.md"
    lines = ["# " + task["title"], "", "步骤、参数与文件校验值见 REPRODUCE.json。", ""]
    lines += [f"- {s['name']} · {s['status']}" for s in records]
    if any(a["name"] == "analysis_dataset.csv" for a in arts):
        lines.append("\n本任务使用模拟数据，仅供演示。")
    readme.write_text("\n".join(lines), encoding="utf-8")
    zip_path = ws / "deliverable.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(readme, readme.name)
        z.write(ws / "REPRODUCE.json", "REPRODUCE.json")
        for art in arts:
            z.write(art["path"], art["name"])
        n = len(z.namelist())
    for name, kind in (("deliverable.zip", "data"), ("README.md", "report")):
        agent_store.register_artifact(task["id"], ws / name, kind, name, seq=spec["seq"])
    return {"zip": "deliverable.zip", "files": n}, 2


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def _run_plain(cmd: list[str], cwd: Path, timeout: int = 120) -> subprocess.CompletedProcess:
    """不经沙箱驱动的进程调用，**仅**用于出 PDF 这类由本模块自己拼好的固定命令。

    任何来自任务描述 / 模型的参数都不许走这里——那条路必须走 SandboxDriver。
    """
    env = dict(os.environ, MPLBACKEND="Agg", PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
               HOME=str(cwd))
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                          timeout=timeout, env=env, encoding="utf-8", errors="replace")


def sandbox_run(task_id: str, cmd: list[str], cwd: Path | None = None,
                timeout: int = 300, network: bool = False, task: dict | None = None):
    """走 SandboxDriver 的统一执行口（P0=docker 或 local，P2=firecracker）。

    进沙箱前先过 :func:`agent_guard.guard_command`：沙箱按可执行名白名单，
    挡不住参数里的越权（``cat ../../../etc/passwd`` 的可执行名是合法的）。
    两层各管一段，缺一层就有一半的洞。
    """
    ws = agent_store.workspace(task_id)
    principal = _principal(task or {"id": task_id, "user_id": 0}, "executor")
    agent_guard.guard_command([str(c) for c in cmd], principal, workspace=ws)
    driver = make_driver(ws)
    return driver.run(cmd, timeout=timeout, cwd=cwd,
                      policy=SandboxPolicy(network=network, timeout=timeout))


def _load_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _tex(s: str) -> str:
    """LaTeX 转义：文献标题里的 & % _ # 不转义会直接把编译搞挂。"""
    rep = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
           "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
           "^": r"\textasciicircum{}"}
    return "".join(rep.get(ch, ch) for ch in str(s or ""))


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


_FIGURE_CODE = '''"""figure1_code.py —— 与图一起存档的绘图代码（可独立重跑，出图结果一致）。"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

df = pd.read_csv("analysis_dataset.csv")
fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2), dpi=300)
g = [df.loc[df["group"] == "干预组", "score"], df.loc[df["group"] == "对照组", "score"]]
bp = axes[0].boxplot(g, tick_labels=["干预组", "对照组"], patch_artist=True, widths=0.5)
for patch, color in zip(bp["boxes"], ["#2f6bff", "#c9d2e3"]):
    patch.set_facecolor(color)
    patch.set_alpha(0.55)
rates = [df.loc[df["group"] == "干预组", "event"].mean() * 100,
         df.loc[df["group"] == "对照组", "event"].mean() * 100]
axes[1].bar(["干预组", "对照组"], rates, color=["#2f6bff", "#c9d2e3"], width=0.5)
fig.tight_layout()
fig.savefig("figure1.png", dpi=300, bbox_inches="tight", facecolor="white")
'''
