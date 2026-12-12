"""调参队列：批量提交、暂停、续跑、重试，进程重启不丢进度。

为什么需要队列而不是"多调几次 grid_search"
------------------------------------------
`grid_search` 是同步的：跑 60 组参数 × 5 折，中途想停只能 Ctrl+C，之前算完的 40 组
全部作废；机器重启更是什么都不剩。真实场景里调参往往是"晚上挂着跑、早上看结果"，
这就必须有三样东西：

1. **队列持久化**：每个参数组合的状态落盘，进程被杀也能从断点继续
2. **组合间可暂停**：单个组合的 5 折不打断（打断等于白算），但一组算完就检查暂停
3. **失败可重试**：某组参数不合法（如 ``max_depth=0``）只失败那一组，重试只重跑失败的

状态机
------
::

    pending ──start──> running ──┬─ 全部成功 ──> success
       ↑                  │      ├─ 成功+失败 ─> partial
       │                  │      └─ 全失败 ────> failed
       │                  ├──pause──> paused ──resume──> running
       │                  └──cancel─> cancelled
       └────retry─────────┘（只把 failed 项重置为 pending）

``interrupted`` 是"上次进程退出时还在 running"的残留状态——启动时
:meth:`TuneQueue.recover` 会把它标出来，之后可直接 ``resume``，不会假装还在跑。

一个容易踩的点：**partial 不能当 success 报**。60 组里 55 组成立、5 组参数非法，
最优参数若来自那 55 组是可信的，但方法学段必须写明"5 组未收敛/报错"，
否则等于隐藏了搜索空间里的失败。
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from .tune import _prepare, _score_combo, _to_py

#: 终止态与可继续态
DONE = ("success", "partial", "failed", "cancelled")
RESUMABLE = ("pending", "paused", "interrupted", "partial", "failed")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _atomic_write(path: Path, payload: Any) -> None:
    """原子写 JSON。

    Windows 上有两个坑，都会让任务状态永远停在 running（异常被 worker 吞掉）：
    1. 同一任务被 pause/resume 与 worker 同时写时，若共用同一个 ``*.tmp``，
       一方 replace 掉另一方正在写的临时文件 → ``PermissionError``；
    2. 目标文件被杀软/索引服务短暂占用时 ``replace`` 也会失败。
    所以临时文件名带上进程+线程，并对 ``OSError`` 做几次极短重试。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=1, default=str)
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.{threading.get_ident()}.tmp")
    last: OSError | None = None
    for attempt in range(12):
        try:
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(path)
            return
        except OSError as exc:            # WinError 5/32：被占用
            last = exc
            time.sleep(0.01 * (attempt + 1))
    # 实在换不了就直接覆盖写：宁可冒一次非原子风险，也不能让状态写不进去
    try:
        path.write_text(text, encoding="utf-8")
    except OSError:
        if last is not None:
            raise last


class TuneQueue:
    """一个目录一个队列；``max_concurrent=1`` 时任务串行（避免 CPU 线程超卖）。"""

    def __init__(self, root: str | Path = "tune_queue", verbose: bool = False) -> None:
        self.root = Path(root)
        self.jobs_dir = self.root / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.verbose = verbose
        self._lock = threading.RLock()
        self._flags: dict[str, dict[str, bool]] = {}
        self._worker: threading.Thread | None = None
        # 正在被某个 worker 执行的任务 id：同一任务绝不能让两个线程同时跑，
        # 否则两边各自 _save 会互相覆盖，最终状态可能永远停在 running
        self._active: set[str] = set()

    # -- 持久化 -----------------------------------------------------------
    def _path(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def _save(self, job: dict) -> None:
        _atomic_write(self._path(job["id"]), job)

    def _load(self, job_id: str) -> dict:
        path = self._path(job_id)
        if not path.exists():
            raise KeyError(f"没有调参任务 {job_id!r}")
        # 与写入侧并发时有两种失败，都必须重试：
        # 1) 读到半截文件 → JSONDecodeError；
        # 2) **Windows 共享冲突 → PermissionError**：写端正 replace 该文件时，
        #    读端 open 会被拒（Errno 13）。这条原来没接住，界面上表现为
        #    "任务状态查不出来"，测试里表现为卡住/直接抛错。
        last: Exception | None = None
        for attempt in range(20):
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                last = exc
            except OSError as exc:            # PermissionError 是 OSError 子类
                last = exc
            time.sleep(0.005 * (attempt + 1))
        if last is not None:
            raise last
        raise KeyError(job_id)          # pragma: no cover

    def _flag(self, job_id: str) -> dict[str, bool]:
        return self._flags.setdefault(job_id, {"pause": False, "cancel": False})

    # -- 提交（对应原平台"批量生成 / 保存任务"）----------------------------
    def submit(
        self,
        data: str | Path,
        outcome: str,
        features: Iterable[str],
        grid: dict[str, list] | list[dict],
        model: str = "logit_np",
        cv: int = 5,
        seed: int = 42,
        metric: str = "auc",
        categorical: Iterable[str] | None = None,
        name: str | None = None,
        job_id: str | None = None,
    ) -> dict:
        """把一个参数网格展开成任务；每个组合是队列里的一行。"""
        from .tune import param_grid

        combos = param_grid(**grid) if isinstance(grid, dict) else [dict(g) for g in grid]
        if not combos:
            raise ValueError("参数网格为空")
        data_path = Path(data).resolve()
        if not data_path.exists():
            raise FileNotFoundError(f"数据文件不存在：{data_path}")

        jid = job_id or f"tune-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
        job = {
            "id": jid,
            "name": name or f"{model} × {len(combos)} 组参数",
            "data": str(data_path),
            "outcome": outcome,
            "features": list(features),
            "categorical": list(categorical) if categorical else None,
            "model": model,
            "grid": {"combos": combos},
            "cv": cv,
            "seed": seed,
            "metric": metric,
            "status": "pending",
            "created": _now(),
            "updated": _now(),
            "note": "",
            "items": [
                {"idx": i, "params": {k: _to_py(v) for k, v in c.items()},
                 "status": "pending", "score": None, "sd": None, "folds": 0,
                 "error": "", "duration": None, "started": None, "finished": None}
                for i, c in enumerate(combos)
            ],
        }
        with self._lock:
            self._save(job)
        return job

    def submit_many(self, jobs: list[dict]) -> list[dict]:
        """批量提交多份任务定义（每份参数同 :meth:`submit`）。"""
        return [self.submit(**j) for j in jobs]

    # -- 查询 -------------------------------------------------------------
    def list_jobs(self, status: str | None = None) -> pd.DataFrame:
        rows = []
        for p in sorted(self.jobs_dir.glob("*.json"), key=lambda x: x.stat().st_mtime,
                        reverse=True):
            try:
                job = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if status and job.get("status") != status:
                continue
            items = job.get("items") or []
            rows.append({
                "id": job["id"], "name": job["name"], "status": job["status"],
                "model": job["model"], "combos": len(items),
                "done": sum(1 for i in items if i["status"] == "success"),
                "failed": sum(1 for i in items if i["status"] == "failed"),
                "best_score": max((i["score"] for i in items
                                   if i["status"] == "success" and i["score"] is not None),
                                  default=None),
                "updated": job["updated"],
            })
        return pd.DataFrame(rows)

    def get(self, job_id: str) -> dict:
        return self._load(job_id)

    def items(self, job_id: str) -> pd.DataFrame:
        """逐组合明细（相当于原平台的 items 表）。"""
        job = self._load(job_id)
        rows = []
        for it in job["items"]:
            rows.append({"idx": it["idx"], **it["params"], "status": it["status"],
                         "score": it["score"], "sd": it["sd"], "folds": it["folds"],
                         "duration": it["duration"], "error": it["error"]})
        table = pd.DataFrame(rows)
        if "score" in table.columns:
            table = table.sort_values("score", ascending=False, na_position="last")
        return table.reset_index(drop=True)

    def best(self, job_id: str) -> dict | None:
        """最优组合（只从成功的组合里选，不把失败项当 0 分参与比较）。"""
        job = self._load(job_id)
        ok = [i for i in job["items"] if i["status"] == "success" and i["score"] is not None]
        if not ok:
            return None
        top = max(ok, key=lambda i: i["score"])
        second = sorted((i["score"] for i in ok), reverse=True)[1:2]
        margin = round(top["score"] - second[0], 4) if second else None
        return {"idx": top["idx"], "params": top["params"], "score": top["score"],
                "sd": top["sd"], "margin": margin,
                # 与 grid_search 同一口径：差距小于 0.01 时不能把随机波动写成"最优参数"
                "unstable": margin is not None and margin < 0.01}

    # -- 控制（对应 start / pause / resume / retry / cancel / delete）------
    def start(self, job_id: str | None = None) -> dict:
        """启动任务；``job_id`` 为空时启动队列里所有 pending 任务。"""
        with self._lock:
            if job_id:
                job = self._load(job_id)
                if job["status"] not in RESUMABLE:
                    raise ValueError(f"任务状态 {job['status']} 不可启动")
                job["status"] = "pending"
                job["note"] = ""
                self._save(job)
            self._flag(job_id or "-")["cancel"] = False  # 保留 pause：start 后立刻 pause 不应被吞
            self._ensure_worker()
        return {"started": True, "job_id": job_id, "worker": bool(self._worker and self._worker.is_alive())}

    def pause(self, job_id: str) -> dict:
        """请求暂停：当前组合算完后停（不打断正在跑的 5 折）。"""
        flag = self._flag(job_id)
        flag["pause"] = True
        job = self._load(job_id)
        if job["status"] == "pending":
            job["status"] = "paused"
            job["updated"] = _now()
            self._save(job)
        return {"job_id": job_id, "pause_requested": True}

    def resume(self, job_id: str) -> dict:
        """续跑：跳过已成功组合，从剩余 pending 继续。"""
        flag = self._flag(job_id)
        flag["pause"] = False
        job = self._load(job_id)
        if job["status"] in set(DONE) - {"partial", "failed"}:
            raise ValueError(f"任务已结束（{job['status']}），如需重跑用 retry")
        # 没有待跑项时不能 resume：worker 找不到活会一直挂在 pending，
        # 看起来像"启动了但没动"。全失败的情况必须走 retry。
        if not any(i["status"] == "pending" for i in job["items"]):
            raise ValueError("没有待跑的组合；全部失败请用 retry，已完成请用 retry(only_failed=False)")
        job["status"] = "pending"
        job["updated"] = _now()
        self._save(job)
        return self.start(job_id)

    def cancel(self, job_id: str) -> dict:
        flag = self._flag(job_id)
        flag["cancel"] = True
        flag["pause"] = False
        job = self._load(job_id)
        for it in job["items"]:
            if it["status"] in ("pending", "failed"):
                it["status"] = "cancelled"
        job["status"] = "cancelled"
        job["updated"] = _now()
        self._save(job)
        return {"job_id": job_id, "cancelled": True}

    def retry(self, job_id: str, only_failed: bool = True) -> dict:
        """重试失败项；``only_failed=False`` 表示**全部重跑**（含已成功的组合）。"""
        job = self._load(job_id)
        reset = 0
        for it in job["items"]:
            if it["status"] == "failed" or (not only_failed and it["status"] != "pending"):
                it.update({"status": "pending", "error": "", "score": None,
                           "sd": None, "folds": 0, "duration": None})
                reset += 1
        if not reset:
            return {"job_id": job_id, "reset": 0, "message": "没有需要重试的组合"}
        job["status"] = "pending"
        job["note"] = f"重试 {reset} 组"
        job["updated"] = _now()
        self._save(job)
        self.start(job_id)
        return {"job_id": job_id, "reset": reset}

    def delete(self, job_id: str) -> bool:
        with self._lock:
            self.cancel(job_id)
            path = self._path(job_id)
            if path.exists():
                path.unlink()
                self._flags.pop(job_id, None)
                return True
        return False

    # -- 执行 -------------------------------------------------------------
    def _ensure_worker(self) -> None:
        with self._lock:
            # 只有线程**还没有开始退出**才算活着。线程决定 return 到真正结束之间
            # is_alive() 仍是 True，此时新任务会被漏掉、一直挂在 pending。
            # _loop 在退出分支里持锁把 _worker 置 None，这里就不会误判。
            if self._worker is not None and self._worker.is_alive():
                return
            self._worker = threading.Thread(target=self._loop, daemon=True,
                                            name="tune-queue")
            self._worker.start()

    def _next_job(self) -> str | None:
        for p in sorted(self.jobs_dir.glob("*.json")):
            try:
                job = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if job.get("id") in self._active:
                continue          # 已有 worker 在跑，别再派一次
            if job.get("status") in ("pending", "interrupted") and any(
                    i["status"] == "pending" for i in job.get("items", [])):
                return job["id"]
        return None

    def _loop(self) -> None:
        """串行消费：一个任务跑完接下一个（``max_concurrent=1`` 的简单实现）。"""
        while True:
            job_id = self._next_job()
            if not job_id:
                # 退出前持锁再确认一次，并把 _worker 置空：
                # resume 恰好落在"已决定返回、但线程还没结束"的窗口时，
                # 否则新任务没人接、状态永远停在 pending/running（实测偶发）
                with self._lock:
                    job_id = self._next_job()
                    if not job_id:
                        self._worker = None
                        return
            with self._lock:
                if job_id in self._active:
                    time.sleep(0.02)
                    continue
                self._active.add(job_id)
            try:
                self._run_job(job_id)
            except Exception:  # 队列本身不能因为单个任务崩掉
                if self.verbose:
                    traceback.print_exc()
                # 崩了必须把状态落成 failed：留在 running 会让界面一直转圈，
                # 用户既看不到错误也没法 retry（这正是之前"卡在 running"的形态）
                try:
                    rec = self._load(job_id)
                    if rec.get("status") == "running":
                        rec["status"] = "failed"
                        rec["note"] = f"执行中断：{sys.exc_info()[1]!r}"[:300]
                        self._save(rec)
                except Exception:  # noqa: BLE001
                    pass
            finally:
                with self._lock:
                    self._active.discard(job_id)

    def _run_job(self, job_id: str) -> None:
        job = self._load(job_id)
        flag = self._flag(job_id)
        # 这里不清 pause/cancel：清了会把"启动后立即暂停"的请求吞掉。
        # pause 由 resume 清，cancel 由 start 清。
        job["status"] = "running"
        job["updated"] = _now()
        self._save(job)
        if self.verbose:
            print(f"[tune] ▶ {job_id} {job['name']}")

        try:
            df = pd.read_csv(job["data"])
            prep = _prepare(df, job["outcome"], job["features"], job.get("categorical"),
                            job["cv"], job["seed"])
        except Exception as exc:
            job = self._load(job_id)
            job["status"] = "failed"
            job["note"] = f"数据准备失败：{type(exc).__name__}: {exc}"
            for it in job["items"]:
                if it["status"] == "pending":
                    it["status"] = "failed"
                    it["error"] = job["note"]
            self._save(job)
            return

        for it in job["items"]:
            if flag["cancel"]:
                break
            if it["status"] != "pending":
                continue
            if flag["pause"]:
                job = self._load(job_id)
                job["status"] = "paused"
                job["updated"] = _now()
                self._save(job)
                if self.verbose:
                    print(f"[tune] ⏸ {job_id} 暂停于第 {it['idx']} 组")
                return

            rec = self._load(job_id)
            target = next(x for x in rec["items"] if x["idx"] == it["idx"])
            target["status"] = "running"
            target["started"] = _now()
            self._save(rec)

            t0 = time.time()
            try:
                res = _score_combo(prep, job["features"], job["model"], it["params"],
                                   job["seed"], job["metric"])
                ok = res.get("错误") == "" and res.get("CV_" + job["metric"]) is not None
                update = {"status": "success" if ok else "failed",
                          "score": res.get("CV_" + job["metric"]),
                          "sd": res.get("SD"), "folds": res.get("折数"),
                          "error": res.get("错误", "")}
            except Exception as exc:
                update = {"status": "failed", "score": None, "sd": None, "folds": 0,
                          "error": f"{type(exc).__name__}: {exc}"}

            rec = self._load(job_id)
            target = next(x for x in rec["items"] if x["idx"] == it["idx"])
            target.update({**update, "duration": round(time.time() - t0, 2),
                           "finished": _now()})
            rec["updated"] = _now()
            self._save(rec)
            if self.verbose:
                print(f"[tune]   {it['idx']:>3d} {update['status']:<7s} "
                      f"{update['score']}  {update['error'][:40]}")

        job = self._load(job_id)
        job["status"] = self._summary_status(job)
        job["updated"] = _now()
        self._save(job)
        if self.verbose:
            print(f"[tune] ■ {job_id} → {job['status']}")

    @staticmethod
    def _summary_status(job: dict) -> str:
        """汇总状态：有成功有失败是 partial，不能报 success。"""
        items = job.get("items") or []
        if any(i["status"] == "running" for i in items):
            return "running"
        ok = sum(1 for i in items if i["status"] == "success")
        bad = sum(1 for i in items if i["status"] == "failed")
        left = sum(1 for i in items if i["status"] == "pending")
        if left:
            return "paused" if job.get("status") == "paused" else "pending"
        if ok and bad:
            return "partial"
        if ok:
            return "success"
        if bad:
            return "failed"
        return job.get("status", "cancelled")

    def run_to_completion(self, job_id: str, timeout: float = 600.0) -> dict:
        """同步跑完（测试与 CLI 用）：不依赖后台线程，便于断言。"""
        self._run_job(job_id)
        job = self._load(job_id)
        return job

    # -- 恢复与导出 -------------------------------------------------------
    def recover(self) -> list[str]:
        """进程启动时调用：把上次残留的 running 标成 interrupted（可 resume）。"""
        fixed = []
        for p in self.jobs_dir.glob("*.json"):
            try:
                job = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if job.get("status") == "running":
                for it in job["items"]:
                    if it["status"] == "running":
                        it["status"] = "pending"
                        it["error"] = "进程中断，已回到待跑"
                job["status"] = "interrupted"
                job["note"] = "上次运行被中断，可 resume 续跑"
                job["updated"] = _now()
                self._save(job)
                fixed.append(job["id"])
        return fixed

    def export(self, job_id: str, path: str | Path | None = None) -> Path:
        """导出逐组合结果 CSV（论文附表直接用）。"""
        self._load(job_id)  # 先校验存在：不存在时抛 KeyError，而不是导出个空表
        table = self.items(job_id)
        out = Path(path) if path else self.root / "exports" / f"{job_id}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(out, index=False, encoding="utf-8-sig")
        return out

    def estimate(self, grid: dict[str, list] | list[dict], cv: int = 5) -> dict:
        """预估组合数与折数（提交前给个心理预期，避免一次挂 5000 组）。"""
        from .tune import param_grid

        combos = param_grid(**grid) if isinstance(grid, dict) else list(grid)
        return {"combos": len(combos), "cv": cv, "total_fits": len(combos) * cv}
