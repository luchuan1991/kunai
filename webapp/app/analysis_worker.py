"""分析工作台受控 worker（子进程入口）。

用法：``python -m app.analysis_worker <spec.json>``

spec.json 字段（由 AnalysisService 生成，请求字段不含任何可执行路径）：
    task_id / input_path / params / out_dir

安全边界：本进程只按 ``task_id`` 从 ``analysis_registry`` 反查 adapter 名，
再 ``importlib.import_module("app.analysis_adapters")`` + ``getattr`` 定位适配函数；
绝不接受 module/path/CLI 字符串。
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd

from .analysis_artifacts import Artifact, write_manifest
from .analysis_registry import ADAPTERS, get_task
from .config import BASE_DIR, package_paths


def _inject_package_paths() -> None:
    """把 packages 入口注入 sys.path（与 runner._env_with_packages 同一来源）。"""
    for p in package_paths():
        if p not in sys.path:
            sys.path.insert(0, p)
    # 确保 app 包可 import（python -m 运行时 cwd=webapp 根已覆盖，这里兜底）
    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))


def _load_df(input_path: str) -> pd.DataFrame:
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"输入文件不存在: {input_path}")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(path)
    raise ValueError(f"不支持的文件类型: {suffix}")


def _resolve_adapter(task_id: str):
    """白名单反查：task_id -> adapter 函数。"""
    task = get_task(task_id)
    if task is None:
        raise ValueError(f"未登记的任务: {task_id}")
    adapter_name = ADAPTERS.get(task_id)
    if not adapter_name:
        raise ValueError(f"任务 {task_id} 缺少 adapter 映射")
    module = importlib.import_module("app.analysis_adapters")
    func = getattr(module, adapter_name, None)
    if not callable(func):
        raise ValueError(f"适配器 {adapter_name} 不存在")
    return func, task


def main(spec_path: str) -> int:
    _inject_package_paths()
    spec: dict[str, Any] = json.loads(Path(spec_path).read_text(encoding="utf-8"))

    task_id = spec["task_id"]
    input_path = spec["input_path"]
    params = dict(spec.get("params") or {})
    out_dir = str(spec["out_dir"])

    started = time.time()
    try:
        adapter, task = _resolve_adapter(task_id)
        df = _load_df(input_path)
        artifacts: list[Artifact] = adapter(df, params, out_dir)
        elapsed = time.time() - started
        write_manifest(out_dir, artifacts, params=params, status="completed",
                       elapsed=elapsed, message=f"任务 {task['label']} 完成")
        print(json.dumps({"status": "completed", "task_id": task_id,
                          "elapsed": round(elapsed, 3),
                          "artifacts": [a.name for a in artifacts]},
                         ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001
        elapsed = time.time() - started
        message = f"{type(exc).__name__}: {exc}"
        try:
            write_manifest(out_dir, [], params=params, status="failed",
                           elapsed=elapsed, stderr=[message], message=message)
        except Exception:  # noqa: BLE001
            pass
        print(json.dumps({"status": "failed", "task_id": task_id,
                          "message": message}, ensure_ascii=False))
        print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="kunai 分析工作台受控 worker")
    parser.add_argument("spec_path", help="spec.json 路径")
    args = parser.parse_args()
    raise SystemExit(main(args.spec_path))
