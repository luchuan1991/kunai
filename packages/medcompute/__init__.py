"""medcompute — kunai 算力路由层。

一句话：**能本地算的本地算，要显卡的上云，要模型的走国产 API。**

子模块
------
核心链路
- `local_exec`  ：硬件探测 + 本地执行器（CPU 任务不出机器）
- `router`      ：本地 / 云端决策（显存、耗时、PHI 三重判据）
- `execute`     ：统一执行入口，按决策派发并收集结果
- `provider`    ：算力平台抽象（能力声明 + 错误归一 + 任务打包）

云端实现
- `autodl`      ：AutoDL 客户端 + Provider 适配（守候通道）
- `compshare`   ：优云智算 Provider（exec 快路径，UCloud 签名）
- `runner`      ：AutoDL 守候通道编排（start_command + Jupyter 文件通道）

辅助
- `llm`         ：国产大模型统一调用（DeepSeek / 硅基流动 / 百炼 / 共绩 / 蓝耘 ...）
- `desensitize` ：PHI 脱敏网关（上传前最后一道闸）
- `config`      ：凭证与策略（~/.kunai/compute.json，环境变量优先）
- `cli`         ：python -m medcompute doctor / run / llm / set

设计约束（与 kunai 主仓一致）
------------------------------
- 零重依赖：只依赖 ``requests`` 与标准库；
- 金额、时长在返回值里换算成人类单位，不把「0.001 元」这种坑抛给上层；
- 医学数据默认不出本地；含 PHI 的任务要么本地跑，要么先脱敏再上传。

快速开始
--------
>>> from medcompute.execute import TaskRunner
>>> from medcompute.router import TaskProfile
>>> res = TaskRunner().run("python cox.py", profile=TaskProfile.cpu_task("cox"))
>>> res.where
'local'
"""

from __future__ import annotations

import importlib

__version__ = "0.2.0"

#: 子模块名 → 一句话说明
SUBMODULES = {
    "local_exec": "硬件探测 + 本地执行器",
    "router": "本地/云端路由决策",
    "execute": "统一执行入口",
    "provider": "算力平台抽象",
    "autodl": "AutoDL 通道",
    "compshare": "优云智算通道",
    "runner": "AutoDL 守候通道编排",
    "llm": "国产大模型调用",
    "desensitize": "PHI 脱敏网关",
    "config": "凭证与策略",
    "cli": "命令行入口",
}

__all__ = [
    "SUBMODULES",
    "get",
    "list_modules",
    "plan_task",
    "run_task",
    "__version__",
]


def get(name: str):
    """按名字取子模块（延迟导入，缺依赖时抛带提示的 ImportError）。"""
    if name not in SUBMODULES:
        raise KeyError(f"没有这个子模块：{name}（可用：{sorted(SUBMODULES)}）")
    try:
        return importlib.import_module(f"{__name__}.{name}")
    except ImportError as exc:
        raise ImportError(f"medcompute.{name} 依赖未装齐：{exc}") from exc


def list_modules() -> list[dict]:
    return [{"name": k, "desc": v} for k, v in SUBMODULES.items()]


def plan_task(profile=None, **kw):
    """不执行，只问「这个任务会走哪、多少钱」。"""
    from .execute import TaskRunner
    from .router import TaskProfile

    return TaskRunner().plan(profile or TaskProfile(**kw))


def run_task(script: str, files: dict | None = None, profile=None, timeout: int = 3600):
    """执行一个任务，自动决定本地还是云端。"""
    from .execute import TaskRunner

    return TaskRunner().run(script, files=files, profile=profile, timeout=timeout)
