"""算法入口分派器：``python -m medserver.dispatch_run <impl> --params ... --out ...``。

为什么需要这一层
----------------
方法卡里的 ``impl`` 是形如 ``kunai.medstat.survival.cox_multivariable`` 的逻辑名，
不带 ``kunai.`` 前缀的包名才是真实模块（``medstat.survival``）。这一层负责：

1. 名字映射：``kunai.medstat.x`` → ``medstat.x``
2. 调用约定：目标函数签名 ``run(params: dict, out_dir: Path) -> list[str]``
3. 失败人话：模块不存在时说「该方法在当前版本尚未实现」，而不是抛 ImportError 栈

它跑在子进程里（由 :class:`medcompute.execute.TaskRunner` 启动），所以任务崩了
不会带崩后端进程。
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
import traceback
from pathlib import Path


def resolve(impl: str) -> tuple[str, str]:
    """``kunai.medstat.survival.cox_multivariable`` → (``medstat.survival``, ``cox_multivariable``)"""
    name = impl[6:] if impl.startswith("kunai.") else impl
    if "." not in name:
        raise ValueError(f"实现名缺少模块前缀：{impl}")
    module, func = name.rsplit(".", 1)
    return module, func


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="medserver.dispatch_run", description="方法实现分派")
    parser.add_argument("impl")
    parser.add_argument("--params", default="params.json")
    parser.add_argument("--out", default="outputs")
    args = parser.parse_args(argv)

    params_path = Path(args.params)
    params: dict = {}
    if params_path.exists():
        raw = params_path.read_text(encoding="utf-8").strip()
        if raw:
            try:
                params = json.loads(raw)
            except json.JSONDecodeError as exc:
                print(f"参数文件不是合法 JSON：{exc}", file=sys.stderr)
                return 2
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        module_name, func_name = resolve(args.impl)
    except ValueError as exc:
        print(f"实现名非法：{exc}", file=sys.stderr)
        return 2

    try:
        module = importlib.import_module(module_name)
    except ImportError:
        print(
            f"该方法在当前版本尚未实现：{args.impl}\n"
            f"缺少模块 {module_name}。请升级到包含该模块的版本，"
            f"或联系服务商确认授权范围",
            file=sys.stderr,
        )
        return 3

    func = getattr(module, func_name, None)
    if not callable(func):
        print(f"模块 {module_name} 中没有可调用的 {func_name}", file=sys.stderr)
        return 4

    try:
        artifacts = func(params, out_dir)
    except TypeError:
        # 兼容只接收 params 的老实现
        artifacts = func(params)
    except Exception:  # noqa: BLE001 - 子进程要留下完整栈给 error.log
        traceback.print_exc()
        return 1

    result = [str(a) for a in (artifacts or [])]
    (out_dir / "artifacts.json").write_text(
        json.dumps(result, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps({"artifacts": result}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
