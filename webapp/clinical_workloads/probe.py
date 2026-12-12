"""基础设施探针，仅用于验证 CPU/GPU 任务路由，不做临床推理。"""

from __future__ import annotations

import subprocess
from typing import Any


def run(context: dict[str, Any]) -> dict[str, Any]:
    if context["target"] == "cpu_local":
        return {"execution": "local_cpu", "ready": True}
    probe = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=15, check=False)
    return {
        "execution": "remote_gpu",
        "ready": probe.returncode == 0,
        "gpu": probe.stdout.strip() if probe.returncode == 0 else None,
    }
