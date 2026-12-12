"""HTTP 接口层：方案管理、逐步执行、运行记录、能力清单。

接口面按"一条流程的生命周期"设计，而不是照搬某个旧前端的路径：

| 方法 | 路径 | 作用 |
|------|------|------|
| GET | ``/api/health`` | 版本、设备、依赖就绪度 |
| GET | ``/api/solutions`` | 方案列表 |
| GET | ``/api/solutions/{id}`` | 方案详情（含步骤与校验结果） |
| POST | ``/api/solutions/save`` | 新建或覆盖方案 |
| DELETE | ``/api/solutions/{id}`` | 删除方案 |
| GET | ``/api/solutions/{id}/steps`` | 步骤清单与最近状态 |
| POST | ``/api/solutions/{id}/run`` | 跑全部（或指定若干步） |
| POST | ``/api/solutions/{id}/steps/{step}/run`` | 跑单步（支持 ``force`` 重跑） |
| POST | ``/api/runs/{run_id}/stop`` | 请求停止（当前步骤跑完后生效） |
| GET | ``/api/runs`` | 最近运行 |
| GET | ``/api/runs/{run_id}`` | 运行详情 |
| GET | ``/api/runs/{run_id}/logs`` | 日志（可按 step 过滤、tail） |
| GET | ``/api/runs/{run_id}/files`` | 产物清单 |
| GET | ``/api/runs/{run_id}/content`` | 读某个产物内容 |
| GET | ``/api/capabilities`` | 当前环境能跑哪些能力（来自能力注册表） |
| GET | ``/api/templates`` | 内置方案模板 |
| GET/POST | ``/api/config`` | 全局配置读写 |

执行是**后台线程**：接口立即返回 ``run_id``，前端轮询 ``/api/runs/{run_id}`` 看进度。
同步等待会让一个长任务把浏览器拖到超时。
"""
from __future__ import annotations

import threading
import traceback
from typing import Any
from urllib.parse import unquote

from ..core.registry import CAPABILITIES, LINES
from .store import Store


class Api:
    """纯逻辑层：不依赖任何 Web 框架，方便单元测试直接调用。"""

    def __init__(self, store: Store, workdir: str | None = None) -> None:
        self.store = store
        self.workdir = workdir
        self._stop_flags: dict[str, bool] = {}
        self._tune = None

    @property
    def tune(self):
        """调参队列懒加载：目录放在服务数据目录下，重启后能续跑。"""
        if self._tune is None:
            from ..ml.queue import TuneQueue

            self._tune = TuneQueue(self.store.root / "tune")
            self._tune.recover()  # 上次进程残留的 running 标成 interrupted
        return self._tune

    # -- 分发 -------------------------------------------------------------
    def handle(self, method: str, path: str, query: dict | None = None,
               body: dict | None = None) -> tuple[int, Any]:
        query = query or {}
        body = body or {}
        parts = [unquote(p) for p in path.strip("/").split("/") if p]

        try:
            if not parts or parts[0] != "api":
                return 404, {"error": "not found", "path": path}
            tail = parts[1:]

            if tail == ["health"]:
                return self.health()
            if tail == ["capabilities"]:
                return self.capabilities()
            if tail == ["templates"]:
                return self.templates()
            if tail == ["config"]:
                return (200, self.store.config()) if method == "GET" else (200, self.store.save_config(body))

            if tail and tail[0] == "solutions":
                return self._solutions(method, tail[1:], body, query)
            if tail and tail[0] == "runs":
                return self._runs(method, tail[1:], query)
            if tail and tail[0] == "tune":
                return self._tune_api(method, tail[1:], body, query)
            return 404, {"error": "未知接口", "path": path}
        except PermissionError as exc:
            return 403, {"error": str(exc)}
        except FileNotFoundError as exc:
            return 404, {"error": f"找不到 {exc}"}
        except KeyError as exc:
            return 400, {"error": f"缺少参数 {exc}"}
        except ValueError as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:  # 兜底：不让服务因为单个请求崩掉
            traceback.print_exc()
            return 500, {"error": f"{type(exc).__name__}: {exc}"}

    # -- 元信息 -----------------------------------------------------------
    def health(self) -> tuple[int, dict]:
        import kunai_std as ks

        info = {"version": ks.__version__, "solutions": len(self.store.list_solutions())}
        try:
            info["doctor"] = ks.doctor()
        except Exception as exc:
            info["doctor_error"] = f"{type(exc).__name__}: {exc}"
        return 200, info

    def capabilities(self) -> tuple[int, dict]:
        lines = {}
        for key, cn in LINES.items():
            caps = [c for c in CAPABILITIES if c.line == key]
            ready = sum(1 for c in caps if c.available()[0])
            lines[cn] = {"ready": ready, "total": len(caps)}
        rows = [{"line": c.line, "name": c.name, "desc": c.desc,
                 "ready": c.available()[0], "hint": c.available()[1]} for c in CAPABILITIES]
        return 200, {"lines": lines, "total": len(rows), "items": rows}

    def templates(self) -> tuple[int, dict]:
        from ..solutions import catalog

        df = catalog.list_templates()
        return 200, {"items": df.to_dict("records")}

    # -- 方案 -------------------------------------------------------------
    def _solutions(self, method: str, tail: list[str], body: dict,
                   query: dict) -> tuple[int, Any]:
        if not tail:
            if method == "GET":
                return 200, {"items": self.store.list_solutions()}
            return 405, {"error": "用 /api/solutions/save 保存"}

        if tail == ["save"] and method == "POST":
            spec = self.store.save_solution(body)
            return 200, self._with_validation(spec)

        sid = tail[0]
        if len(tail) == 1:
            if method == "GET":
                spec = self.store.get_solution(sid)
                if spec is None:
                    return 404, {"error": f"没有方案 {sid}"}
                return 200, self._with_validation(spec)
            if method == "DELETE":
                return (200, {"deleted": sid}) if self.store.delete_solution(sid) else (
                    404, {"error": f"没有方案 {sid}"})

        spec = self.store.get_solution(sid)
        if spec is None:
            return 404, {"error": f"没有方案 {sid}"}

        if tail[1:] == ["steps"] and method == "GET":
            runs = [r for r in self.store.list_runs(50) if r.get("solution_id") == sid]
            latest = self.store.get_run(runs[0]["run_id"]) if runs else None
            steps = []
            for s in spec.get("steps") or []:
                steps.append({"id": s.get("id"), "desc": s.get("desc") or s.get("call"),
                              "call": s.get("call"),
                              "status": (latest or {}).get("steps", {}).get(s.get("id", ""), {})
                              .get("status", "pending")})
            return 200, {"solution": sid, "steps": steps, "last_run": runs[0]["run_id"] if runs else None}

        if tail[1:] == ["run"] and method == "POST":
            steps = body.get("steps") or [s["id"] for s in spec.get("steps") or []]
            return self._start_run(spec, steps, force=bool(body.get("force", False)))

        if len(tail) >= 4 and tail[1] == "steps" and tail[3] == "run" and method == "POST":
            return self._start_run(spec, [tail[2]], force=bool(body.get("force", True)))

        return 404, {"error": "未知的方案接口", "tail": tail}

    def _with_validation(self, spec: dict) -> dict:
        from ..solutions import SolutionSpec

        try:
            problems = SolutionSpec.from_dict(spec).validate()
        except Exception as exc:
            problems = [f"{type(exc).__name__}: {exc}"]
        return {**spec, "problems": problems, "runnable": not problems}

    # -- 执行 -------------------------------------------------------------
    def _start_run(self, spec: dict, steps: list[str], force: bool) -> tuple[int, dict]:
        rec = self.store.new_run(spec["id"], [s["id"] for s in spec.get("steps") or []])
        run_id = rec["run_id"]
        self._stop_flags[run_id] = False
        t = threading.Thread(target=self._execute, args=(run_id, spec, steps, force),
                             daemon=True)
        t.start()
        return 202, {"run_id": run_id, "solution": spec["id"], "steps": steps}

    def _execute(self, run_id: str, spec: dict, steps: list[str], force: bool) -> None:
        from ..solutions import SolutionRunner, SolutionSpec

        try:
            parsed = SolutionSpec.from_dict(spec)
            runner = SolutionRunner(parsed, workdir=self.store.runs_dir / run_id,
                                    verbose=False, use_id_subdir=False)
            order = [s.id for s in parsed.topo_order()]
            todo = [s for s in order if s in steps]

            for sid in todo:
                if self._stop_flags.get(run_id):
                    self.store.append_log(run_id, sid, "收到停止请求，跳过后续步骤")
                    self.store.update_step(run_id, sid, status="skipped")
                    continue
                self.store.update_step(run_id, sid, status="running")
                self.store.append_log(run_id, sid, f"开始执行 {parsed.step(sid).call}")
                rec = runner.run_step(sid, force=force)
                self.store.update_step(run_id, sid, **{k: v for k, v in rec.items()
                                                       if k in ("status", "duration", "summary",
                                                                 "error", "result")})
                self.store.append_log(run_id, sid, f"{rec.get('status')} "
                                                   f"{rec.get('error', '')}".strip())
        except Exception as exc:
            self.store.append_log(run_id, "runner", f"{type(exc).__name__}: {exc}")
            self.store.update_step(run_id, "runner", status="failed", error=str(exc))
        finally:
            # 本次没跑到的步骤标 skipped，否则前端会一直显示"pending"以为还在跑
            rec = self.store.get_run(run_id) or {}
            for sid, st in (rec.get("steps") or {}).items():
                if st.get("status") in (None, "pending", "running"):
                    self.store.update_step(run_id, sid, status="skipped")
            rec = self.store.get_run(run_id) or {}
            if rec.get("status") == "running":
                rec["status"] = "finished"
                self.store.save_run(rec)

    # -- 运行记录 ---------------------------------------------------------
    def _runs(self, method: str, tail: list[str], query: dict) -> tuple[int, Any]:
        if not tail:
            return 200, {"items": self.store.list_runs(int(query.get("limit", 20)))}
        run_id = tail[0]
        rec = self.store.get_run(run_id)
        if rec is None:
            return 404, {"error": f"没有运行 {run_id}"}

        if len(tail) == 1:
            return 200, rec
        if tail[1] == "logs":
            return 200, {"items": self.store.read_logs(run_id, query.get("step"),
                                                       int(query.get("tail", 300)))}
        if tail[1] == "files":
            return 200, {"items": self.store.list_files(run_id)}
        if tail[1] == "content":
            rel = query.get("path")
            if not rel:
                return 400, {"error": "缺少 path 参数"}
            return 200, self.store.read_file(run_id, rel)
        if tail[1] == "stop" and method == "POST":
            self._stop_flags[run_id] = True
            self.store.update_step(run_id, "runner", status="stopping")
            self.store.append_log(run_id, "runner", "已请求停止：当前步骤结束后不再继续")
            return 200, {"run_id": run_id, "stopping": True}
        return 404, {"error": "未知的运行接口", "tail": tail}

    # -- 调参队列（等价原平台的 11 个 tune 端点）---------------------------
    def _tune_api(self, method: str, tail: list[str], body: dict,
                  query: dict) -> tuple[int, Any]:
        """``/api/tune/jobs`` 一族。

        与原平台 11 个端点的对应关系：generate/save → POST jobs；
        start/pause/resume/retry/cancel → POST jobs/{id}/{动作}；
        items/record/item → GET jobs/{id}/items；params → 创建时的 grid；
        delete → DELETE jobs/{id}；export 为新增（结果落 CSV）。
        """
        q = self.tune

        if not tail:
            return 404, {"error": "用 /api/tune/jobs"}
        if tail == ["estimate"] and method == "POST":
            return 200, q.estimate(body.get("grid") or {}, cv=int(body.get("cv", 5)))

        if tail[0] != "jobs":
            return 404, {"error": "未知的调参接口", "tail": tail}
        rest = tail[1:]

        if not rest:
            if method == "GET":
                df = q.list_jobs(query.get("status"))
                return 200, {"items": df.to_dict("records")}
            if method == "POST":
                required = ("data", "outcome", "features")
                missing = [k for k in required if not body.get(k)]
                if missing:
                    return 400, {"error": f"缺少字段：{missing}"}
                if not body.get("grid"):
                    return 400, {"error": "缺少 grid（参数网格）"}
                job = q.submit(
                    data=body["data"], outcome=body["outcome"], features=body["features"],
                    grid=body["grid"], model=body.get("model", "logit_np"),
                    cv=int(body.get("cv", 5)), seed=int(body.get("seed", 42)),
                    metric=body.get("metric", "auc"),
                    categorical=body.get("categorical"), name=body.get("name"),
                )
                return 202, self._tune_view(job)

        job_id = rest[0]
        # 队列的 get 抛 KeyError，会被外层当成"缺少参数"返回 400，
        # 这里显式转成 404，前端才能区分"任务不存在"与"请求写错了"
        try:
            q.get(job_id)
        except KeyError:
            return 404, {"error": f"没有调参任务 {job_id}"}

        if len(rest) == 1:
            if method == "GET":
                return 200, self._tune_view(q.get(job_id))
            if method == "DELETE":
                return (200, {"deleted": job_id}) if q.delete(job_id) else (
                    404, {"error": f"没有调参任务 {job_id}"})

        action = rest[1] if len(rest) > 1 else ""
        if action == "items" and method == "GET":
            df = q.items(job_id)
            return 200, {"job_id": job_id, "items": df.to_dict("records")}
        if action == "best" and method == "GET":
            best = q.best(job_id)
            return (200, best) if best else (404, {"error": "还没有成功的组合"})
        if action == "export" and method == "POST":
            path = q.export(job_id, body.get("path"))
            return 200, {"job_id": job_id, "path": str(path)}
        if action in ("start", "pause", "resume", "retry", "cancel") and method == "POST":
            if action == "start":
                out = q.start(job_id)
            elif action == "pause":
                out = q.pause(job_id)
            elif action == "resume":
                out = q.resume(job_id)
            elif action == "retry":
                out = q.retry(job_id, only_failed=bool(body.get("only_failed", True)))
            else:
                out = q.cancel(job_id)
            return 200, {**out, "job": self._tune_view(q.get(job_id))}
        return 404, {"error": "未知的调参动作", "action": action}

    def _tune_view(self, job: dict) -> dict:
        """任务详情：附带进度计数与当前最优，前端不用自己算。"""
        items = job.get("items") or []
        ok = [i for i in items if i["status"] == "success"]
        best = max(ok, key=lambda i: i["score"] or float("-inf"), default=None)
        return {
            "id": job["id"], "name": job["name"], "status": job["status"],
            "model": job["model"], "cv": job["cv"], "seed": job["seed"],
            "data": job["data"], "outcome": job["outcome"],
            "features": job["features"], "grid": job.get("grid"),
            "created": job["created"], "updated": job["updated"], "note": job.get("note"),
            "progress": {
                "total": len(items),
                "success": len(ok),
                "failed": sum(1 for i in items if i["status"] == "failed"),
                "pending": sum(1 for i in items if i["status"] == "pending"),
            },
            "best": ({"idx": best["idx"], "params": best["params"],
                      "score": best["score"], "sd": best["sd"]} if best else None),
        }
