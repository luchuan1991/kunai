"""kunai 受控 worker 协议入口。

从标准输入读取一条任务 JSON，只加载 ``clinical_workloads`` 下的固定入口；
绝不执行请求中提供的 shell、文件路径或 Python 表达式。
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from typing import Any


ENTRYPOINT = re.compile(r"^(clinical_workloads(?:\.[A-Za-z_][A-Za-z0-9_]*)*):([A-Za-z_][A-Za-z0-9_]*)$")


def execute(payload: dict[str, Any], target: str) -> dict[str, Any]:
    entrypoint = payload.get("entrypoint", "")
    match = ENTRYPOINT.fullmatch(entrypoint)
    if not match:
        raise ValueError("worker 拒绝未白名单的模型入口")
    module = importlib.import_module(match.group(1))
    func = getattr(module, match.group(2), None)
    if not callable(func):
        raise ValueError("已登记的模型入口不存在")
    output = func({
        "task_id": payload["task_id"],
        "data_reference": payload["data_reference"],
        "model_id": payload["model_id"],
        "parameters": payload.get("parameters", {}),
        "target": target,
    })
    if not isinstance(output, dict):
        raise ValueError("模型入口必须返回 JSON 对象")
    return {"status": "ok", "target": target, "result": output}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["cpu_local", "gpu_remote"], required=True)
    args = parser.parse_args()
    try:
        payload = json.load(sys.stdin)
        print(json.dumps(execute(payload, args.target), ensure_ascii=False))
        return 0
    except Exception as exc:  # worker 错误不回显原始数据引用
        print(json.dumps({"status": "error", "message": type(exc).__name__}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
