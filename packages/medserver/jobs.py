"""任务生命周期：提交 → 排队 → 执行 → 产物。

设计要点
--------
1. **任务在服务端跑，不在前端跑。** 前端只是提交参数和轮询状态；算法入口、
   中间文件、模型权重全部留在后端进程与 ``~/.kunai/jobs`` 里，前端拿不到。
2. **状态机只有五个值**，前端画进度条不需要理解内部阶段。
3. **产物落盘并签名**，下载链接带 10 分钟寿命，防止链接被转发后长期可用。
4. 执行器可注入：:func:`dispatch` 默认把活交给 :mod:`medcompute`，测试时换成
   假执行器即可，不必真跑 torch。
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

Status = str  # queued | running | done | failed | canceled


class JobError(RuntimeError):
    """任务级错误。message 可直接给用户看。"""


def jobs_root() -> Path:
    root = Path(os.getenv("KUNAI_JOBS_DIR") or (Path.home() / ".kunai" / "jobs"))
    root.mkdir(parents=True, exist_ok=True)
    return root


@dataclass
class Job:
    id: str
    method: str
    status: Status = "queued"
    progress: float = 0.0
    stage: str = "排队中"
    created_at: float = field(default_factory=time.time)
    started_at: float = 0.0
    finished_at: float = 0.0
    params: dict[str, Any] = field(default_factory=dict)
    artifacts: list[str] = field(default_factory=list)
    message: str = ""
    cost_yuan: float = 0.0
    scrubbed: int = 0

    def public_view(self) -> dict[str, Any]:
        """给前端的视图：不含 params 里的原始 PHI，也不含内部路径。"""
        return {
            "id": self.id,
            "method": self.method,
            "status": self.status,
            "progress": round(self.progress, 1),
            "stage": self.stage,
            "created_at": self.created_at,
            "elapsed_s": round((self.finished_at or time.time()) - (self.started_at or self.created_at), 1),
            "artifacts": list(self.artifacts),
            "message": self.message,
            "cost_yuan": round(self.cost_yuan, 2),
            "scrubbed": self.scrubbed,
        }


# ---------------------------------------------------------------------------
# 执行器
# ---------------------------------------------------------------------------
def dispatch(method: str, impl: str, params: dict[str, Any], workdir: Path,
             on_progress: Callable[[float, str], None]) -> dict[str, Any]:
    """把任务交给 kunai 的计算层。

    返回 ``{"artifacts": [...相对路径], "cost_yuan": float, "scrubbed": int}``。

    三种 engine 走三条路：``local`` 与 ``cloud`` 交给 :class:`medcompute.execute.TaskRunner`
    （它自己判断本地还是上云），``llm`` 直接调国产大模型。**本模块不做算法**，
    只负责把参数变命令、把结果变产物。
    """
    from .methods import REGISTRY

    card = REGISTRY.get_or_none(method)
    if card is None:
        raise JobError("方法已下线，请刷新界面")

    if card.engine == "llm":
        return _run_llm(card, params, workdir, on_progress)

    try:
        from medcompute.execute import TaskRunner
        from medcompute.router import TaskProfile
    except Exception as exc:  # noqa: BLE001 - 计算层是可选依赖
        raise JobError(
            "未找到计算层 medcompute。请确认 packages/ 已随安装包分发，"
            "开发环境请设置 PYTHONPATH=packages"
        ) from exc

    out_dir = workdir / "outputs"
    on_progress(8, "读取输入")
    # 输入文件按大小分流：小文件内联进命令，大文件走对象存储/共享盘。
    # 一律 read_bytes() 会在 GB 级切片上直接把内存吃光。
    try:
        from medcompute.storage import INLINE_LIMIT
    except Exception:  # noqa: BLE001
        INLINE_LIMIT = 150_000

    files: dict[str, bytes] = {}
    paths: dict[str, Path] = {}
    for key, value in params.items():
        if not isinstance(value, str):
            continue
        candidate = Path(value)
        if not candidate.is_file():
            continue
        rel = f"inputs/{key}{candidate.suffix}"
        if candidate.stat().st_size <= INLINE_LIMIT:
            files[rel] = candidate.read_bytes()
        else:
            paths[rel] = candidate

    # 用绝对路径调分派器：子进程的 cwd 是任务目录，包名解析不到 medserver
    entry = Path(__file__).resolve().with_name("dispatch_run.py")
    pkg_root = Path(__file__).resolve().parents[1]
    script = (
        f'PYTHONPATH="{pkg_root}" "{sys.executable}" "{entry}" {impl} '
        f"--params params.json --out outputs"
    )

    profile = (
        TaskProfile.cpu_task(name=method, contains_phi=True)
        if card.engine == "local"
        else TaskProfile.gpu_task(vram_gb=card.min_gpu_gb,
                                  gpu_hours=card.est_minutes / 60.0,
                                  name=method, contains_phi=True)
    )

    on_progress(15, "分派算力")
    runner = TaskRunner()
    result = runner.run(script, files=files, profile=profile, paths=paths)

    on_progress(88, "收集产物")
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[str] = []
    for name, payload in (result.files or {}).items():
        rel = Path("outputs") / Path(name).name
        (workdir / rel).parent.mkdir(parents=True, exist_ok=True)
        (workdir / rel).write_bytes(payload)
        artifacts.append(rel.as_posix())

    if not result.ok:
        detail = (result.log or "").strip().splitlines()[-1:] or ["无日志"]
        raise JobError(f"计算未完成：{detail[0][:200]}")

    return {
        "artifacts": artifacts,
        "cost_yuan": float(result.cost_yuan or 0.0),
        "scrubbed": int(result.scrubbed or 0),
    }


def _run_llm(card: Any, params: dict[str, Any], workdir: Path,
             on_progress: Callable[[float, str], None]) -> dict[str, Any]:
    """大模型类方法：走国产 API，出参写 JSON 产物。"""
    try:
        from medcompute.llm import build_client
    except Exception as exc:  # noqa: BLE001
        raise JobError("未找到大模型模块 medcompute.llm") from exc

    text = str(params.get("text", ""))
    schema = str(params.get("schema", ""))
    if not text:
        raise JobError("缺少病历文本")

    on_progress(30, "调用大模型")
    try:
        client = build_client()
    except Exception as exc:  # noqa: BLE001 - 未配 Key 属于可解释失败
        raise JobError(f"未配置大模型：{exc}") from exc

    reply = client.complete(
        f"从下列病历中抽取字段 {schema}，输出 JSON。\n\n{text}", max_tokens=1024
    )
    on_progress(85, "写入结果")
    out = workdir / "outputs" / "extract.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"text": reply.text, "model": reply.model,
                    "provider": reply.provider, "usage": reply.usage},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {"artifacts": ["outputs/extract.json"],
            "cost_yuan": 0.0, "scrubbed": int(getattr(reply, "scrubbed", 0) or 0)}


# ---------------------------------------------------------------------------
# 任务管理
# ---------------------------------------------------------------------------
class JobManager:
    def __init__(self, max_workers: int = 2,
                 executor: Callable[..., dict[str, Any]] | None = None) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="kunai-job")
        self._executor = executor or dispatch

    # -- 查询 --------------------------------------------------------------
    def get(self, job_id: str) -> Job:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise JobError("任务不存在或已被清理")
        return job

    def list(self, limit: int = 50) -> list[Job]:
        with self._lock:
            items = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
        return items[:limit]

    # -- 提交 --------------------------------------------------------------
    def submit(self, method: str, impl: str, params: dict[str, Any]) -> Job:
        job = Job(id="job_" + secrets.token_hex(6), method=method, params=dict(params))
        workdir = jobs_root() / job.id
        (workdir / "outputs").mkdir(parents=True, exist_ok=True)
        (workdir / "params.json").write_text(
            json.dumps(params, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        with self._lock:
            self._jobs[job.id] = job
        self._pool.submit(self._run, job, impl, workdir)
        return job

    def cancel(self, job_id: str) -> Job:
        job = self.get(job_id)
        if job.status in ("done", "failed", "canceled"):
            return job
        job.status = "canceled"
        job.stage = "已取消"
        job.finished_at = time.time()
        return job

    # -- 内部 --------------------------------------------------------------
    def _progress(self, job: Job) -> Callable[[float, str], None]:
        def _cb(pct: float, stage: str) -> None:
            job.progress = max(0.0, min(100.0, float(pct)))
            job.stage = stage
        return _cb

    def _run(self, job: Job, impl: str, workdir: Path) -> None:
        job.status = "running"
        job.started_at = time.time()
        job.stage = "启动"
        try:
            if job.status == "canceled":
                return
            out = self._executor(job.method, impl, job.params, workdir, self._progress(job))
            job.artifacts = [str(a) for a in out.get("artifacts", [])]
            job.cost_yuan = float(out.get("cost_yuan", 0.0) or 0.0)
            job.scrubbed = int(out.get("scrubbed", 0) or 0)
            job.progress = 100.0
            job.status = "done"
            job.stage = "完成"
        except JobError as exc:
            job.status = "failed"
            job.stage = "失败"
            job.message = str(exc)
        except Exception as exc:  # noqa: BLE001 - 后台线程必须兜住一切
            job.status = "failed"
            job.stage = "失败"
            job.message = f"内部错误：{type(exc).__name__}"
            (workdir / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        finally:
            if job.status != "canceled":
                job.finished_at = time.time()
            (workdir / "job.json").write_text(
                json.dumps(asdict(job), ensure_ascii=False, indent=2), encoding="utf-8"
            )

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


MANAGER = JobManager()
