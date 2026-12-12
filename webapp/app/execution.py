"""受控的本机 CPU / 2 号机 GPU 调度器。"""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

from .clinical import TaskTransition, store
from .config import BASE_DIR, GPU_EXECUTION


def _worker_payload(spec: dict[str, Any]) -> bytes:
    return json.dumps({
        "task_id": spec["id"],
        "data_reference": spec["data_reference"],
        "model_id": spec["model_id"],
        "entrypoint": spec["entrypoint"],
        "parameters": spec["parameters"],
    }, ensure_ascii=False).encode("utf-8")


def dispatch_task(task_id: str, actor: str) -> dict[str, Any]:
    """执行一个已登记模型入口，绝不接受调用方提供的命令行。"""
    spec = store.get_execution_spec(task_id, actor)
    target = spec["compute_target"]
    local_worker = BASE_DIR / "worker_agent.py"
    if target == "cpu_local":
        command = [sys.executable, str(local_worker), "--target", "cpu_local"]
        timeout = int(GPU_EXECUTION.get("cpu_timeout_seconds", 1800))
    elif target == "gpu_remote":
        if not GPU_EXECUTION.get("enabled"):
            raise ValueError("远程 GPU 调度未启用")
        host = str(GPU_EXECUTION.get("host", "")).strip()
        user = str(GPU_EXECUTION.get("user", "")).strip()
        remote_python = str(GPU_EXECUTION.get("python", "")).strip()
        remote_worker = str(GPU_EXECUTION.get("worker_path", "")).strip()
        if not all((host, user, remote_python, remote_worker)):
            raise ValueError("远程 GPU 配置不完整")
        remote_command = f'"{remote_python}" "{remote_worker}" --target gpu_remote'
        command = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", f"{user}@{host}", remote_command]
        timeout = int(GPU_EXECUTION.get("timeout_seconds", 1800))
    else:
        raise ValueError("未知计算目标")

    store.transition_task(task_id, TaskTransition(to_status="running", note=f"dispatched to {target}"), actor)
    try:
        proc = subprocess.run(
            command, input=_worker_payload(spec), capture_output=True, timeout=timeout,
            cwd=str(BASE_DIR), check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        store.transition_task(task_id, TaskTransition(to_status="failed", note="worker unavailable or timed out"), actor)
        raise RuntimeError("任务执行器不可用或超时") from exc

    if proc.returncode != 0:
        store.transition_task(task_id, TaskTransition(to_status="failed", note="worker returned an error"), actor)
        raise RuntimeError("任务执行失败；详见受控 worker 日志")
    try:
        result = json.loads(proc.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        store.transition_task(task_id, TaskTransition(to_status="failed", note="worker returned invalid protocol"), actor)
        raise RuntimeError("worker 返回格式无效") from exc
    store.transition_task(
        task_id,
        TaskTransition(to_status="awaiting_clinician_review", note="worker completed; awaiting review"),
        actor,
    )
    return {"task_id": task_id, "target": target, "worker_result": result}
