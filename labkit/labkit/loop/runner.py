"""loop 工程: 长程执行与断点续跑.

职责边界:
  loop 只管"把一个节点可靠地跑完", 不管节点之间谁先谁后 ——
  那是 graph 的事. 这样两张皮可以独立演进与测试.

可靠性机制:
  1. 状态机持久化     每个节点状态写 SQLite, 进程死了状态还在
  2. 心跳             运行中定期更新 heartbeat_at
  3. 僵尸回收         心跳超时的 running 节点被退回 pending, 可被续跑接管
  4. 幂等续跑         success 的节点直接跳过, 不重复执行
  5. 重试策略         可配置次数与退避, 区分"可重试"与"终态失败"
  6. 优雅中断         收到 SIGINT 时把 running 节点标 interrupted 而非 failed
"""

from __future__ import annotations

import logging
import signal
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Protocol

from ..core.context import RunContext
from ..core.store import Store

log = logging.getLogger("labkit.loop")

TaskFn = Callable[[RunContext], Any]


class Task(Protocol):
    id: str
    fn: TaskFn


@dataclass
class RetryPolicy:
    """重试策略. max_attempts 含首次执行."""
    max_attempts: int = 1
    backoff: float = 2.0          # 退避基数, 第 n 次等待 backoff**n 秒
    max_backoff: float = 60.0
    retry_on: tuple[type[BaseException], ...] = (Exception,)

    def delay(self, attempt: int) -> float:
        return min(self.backoff ** max(attempt, 1), self.max_backoff)


class NullHeartbeat:
    def beat(self) -> None: ...
    def start(self) -> None: ...
    def stop(self) -> None: ...


class Heartbeat:
    """后台线程定期打心跳. 长任务跑几分钟以上时必须有."""

    def __init__(self, store: Store, run_id: str, node_id: str,
                 interval: float = 15.0) -> None:
        self.store = store
        self.run_id = run_id
        self.node_id = node_id
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def beat(self) -> None:
        try:
            self.store.heartbeat(self.run_id, self.node_id)
        except Exception:  # noqa: BLE001
            log.debug("心跳写入失败", exc_info=True)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            self.beat()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)


@dataclass
class LoopResult:
    run_id: str
    status: str                        # success / failed / interrupted
    executed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    reclaimed: list[str] = field(default_factory=list)
    duration: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id, "status": self.status,
            "executed": self.executed, "skipped": self.skipped,
            "failed": self.failed, "reclaimed": self.reclaimed,
            "duration": round(self.duration, 2),
        }


class LoopRunner:
    """单线程顺序执行一串任务, 支持断点续跑.

    graph 层会调用 run_nodes 反复推进"当前可执行"的节点,
    因此这里必须保证: 同一个节点被调用两次也不会重复执行已完成的工作.
    """

    def __init__(self, store: Store, work_root: Path, *,
                 retry: RetryPolicy | None = None,
                 heartbeat_interval: float = 15.0,
                 stale_seconds: int = 90) -> None:
        self.store = store
        self.work_root = Path(work_root)
        self.retry = retry or RetryPolicy()
        self.heartbeat_interval = heartbeat_interval
        self.stale_seconds = stale_seconds
        self._interrupt = False

    # ---------- 中断处理 ----------

    def install_signal_handlers(self) -> None:
        def handler(signum, _frame):  # noqa: ANN001
            log.warning("收到信号 %s, 准备优雅退出", signum)
            self._interrupt = True

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, handler)
            except (ValueError, OSError):
                pass

    # ---------- 核心执行 ----------

    def run_nodes(self, run_id: str, nodes: list[tuple[Task, dict[str, Any]]],
                  *, force: list[str] | None = None) -> LoopResult:
        """顺序执行给定节点. 已完成且未 force 的节点跳过."""
        t0 = time.time()
        force_set = set(force or [])
        res = LoopResult(run_id=run_id, status="success")

        reclaimed = self.store.reclaim_stale(run_id, self.stale_seconds)
        if reclaimed:
            log.info("接管僵尸节点: %s", reclaimed)
            res.reclaimed = reclaimed

        for task, params in nodes:
            if self._interrupt:
                res.status = "interrupted"
                break
            node_id = getattr(task, "id", None) or getattr(task, "name", "unknown")
            self.store.ensure_node(run_id, node_id)
            state = self.store.node_state(run_id, node_id) or {}

            if state.get("status") == "success" and node_id not in force_set:
                res.skipped.append(node_id)
                continue
            if node_id in force_set:
                self.store.reset_node(run_id, node_id)

            status, err = self._execute_one(run_id, node_id, task, params)
            if status == "success":
                res.executed.append(node_id)
            elif status == "skipped":
                res.skipped.append(node_id)
            else:
                res.failed[node_id] = err or "未知错误"
                res.status = "failed"
                log.error("节点 %s 失败: %s", node_id, err)
                break

        if self._interrupt and res.status == "success":
            res.status = "interrupted"
        res.duration = time.time() - t0
        final = {"success": "success", "failed": "failed"}.get(res.status, "interrupted")
        self.store.update_run(run_id, status=final,
                              finished_at=time.time() if final != "interrupted" else None)
        return res

    def _execute_one(self, run_id: str, node_id: str, task: Task,
                     params: dict[str, Any]) -> tuple[str, str | None]:
        attempts = max(1, self.retry.max_attempts)
        last_err: str | None = None

        for attempt in range(1, attempts + 1):
            log_path = self.work_root / run_id / "logs" / f"{node_id}.a{attempt}.log"
            self.store.mark_running(run_id, node_id, str(log_path))
            ctx = RunContext.create(run_id, node_id, self.work_root, params)
            hb = Heartbeat(self.store, run_id, node_id, self.heartbeat_interval)
            hb.start()
            t0 = time.time()
            try:
                self.work_root.joinpath(run_id, "logs").mkdir(parents=True, exist_ok=True)
                result = task.fn(ctx)  # type: ignore[union-attr]
                out = result if isinstance(result, (dict, list, str, int, float, type(None))) \
                    else {"result": repr(result)}
                hb.stop()
                self._record_artifacts(run_id, node_id, ctx)
                ctx.write_manifest()
                self.store.mark_done(run_id, node_id, "success", output=out)
                log.info("节点 %s 成功 (%.2fs, 第%d次)", node_id, time.time() - t0, attempt)
                return "success", None
            except _SkipNode as exc:
                hb.stop()
                self.store.mark_done(run_id, node_id, "skipped", output={"reason": str(exc)})
                log.info("节点 %s 跳过: %s", node_id, exc)
                return "skipped", None
            except BaseException as exc:  # noqa: BLE001
                hb.stop()
                last_err = f"{type(exc).__name__}: {exc}"
                tb = traceback.format_exc()
                self._write_error_log(log_path, tb)
                log.warning("节点 %s 第%d次失败: %s", node_id, attempt, last_err)
                if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                    self.store.mark_done(run_id, node_id, "failed", error="interrupted")
                    raise
                retryable = isinstance(exc, self.retry.retry_on)
                if attempt < attempts and retryable:
                    d = self.retry.delay(attempt)
                    log.info("%.1fs 后重试 %s", d, node_id)
                    self.store.reset_node(run_id, node_id)
                    if _sleep_interruptible(d, self):
                        return "failed", "用户中断"
                    continue
                self.store.mark_done(run_id, node_id, "failed", error=last_err)
                return "failed", last_err
        return "failed", last_err

    def _record_artifacts(self, run_id: str, node_id: str, ctx: RunContext) -> None:
        for item in ctx.produced:
            try:
                self.store.record_artifact(
                    run_id, node_id, Path(item["path"]),
                    kind=item.get("kind", ""), sha256=item.get("sha256", ""),
                )
            except Exception:  # noqa: BLE001
                log.debug("产物登记失败: %s", item, exc_info=True)

    @staticmethod
    def _write_error_log(log_path: Path, tb: str) -> None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("\n--- traceback ---\n" + tb)


class _SkipNode(Exception):
    """任务主动声明跳过 (例如前置条件不满足)."""


def skip(reason: str) -> None:
    """在任务函数里调用, 表示该节点本次跳过而非失败."""
    raise _SkipNode(reason)


def _sleep_interruptible(seconds: float, runner: LoopRunner) -> bool:
    """可被中断的 sleep, 返回 True 表示收到中断."""
    end = time.time() + seconds
    while time.time() < end:
        if runner._interrupt:
            return True
        time.sleep(min(0.5, end - time.time()))
    return False


def run_forever(step: Callable[[], bool], *, poll_seconds: float = 30.0,
                runner: LoopRunner | None = None,
                on_tick: Callable[[], None] | None = None) -> None:
    """守护循环: 反复调用 step(), 直到它返回 True 表示全部完成.

    用途: 长时间挂机跑研究任务. step 内部每次只推进一小步,
    这样即使中途断电, 重启后从数据库状态继续.
    """
    while True:
        if runner is not None and runner._interrupt:
            log.info("守护循环收到中断, 退出")
            return
        if step():
            log.info("全部节点完成, 守护循环退出")
            return
        if on_tick:
            try:
                on_tick()
            except Exception:  # noqa: BLE001
                log.debug("on_tick 出错", exc_info=True)
        time.sleep(poll_seconds)
