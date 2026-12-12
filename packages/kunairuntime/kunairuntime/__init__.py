"""kunairuntime：kunai 的统一科研运行时。

四件事，一条链：

1. **主机**（:mod:`kunairuntime.hosts`）—— 登记 SSH 云主机（别名/用户/地址/端口/私钥），
   私钥落 ``var/runtime/ssh_keys/``（600 权限、随 ``var/`` 被 gitignore）。
2. **引擎与设备**（:mod:`kunairuntime.engines`）—— Python / R / LaTeX 三引擎探测，
   本地 CUDA/NPU 与远程 GPU 统一成 :class:`~kunairuntime.engines.DeviceProfile`。
3. **编排**（:mod:`kunairuntime.graph` + :mod:`kunairuntime.loop`）—— graph 把任务拆成
   DAG，loop 负责长程执行与断点续跑（已成功跳过、失败重跑、失败上下文落日志）。
4. **执行与成果**（:mod:`kunairuntime.executor` + :mod:`kunairuntime.artifacts`）——
   本地/SSH 统一执行；每次运行一个 ``var/runtime/<run_id>/`` 目录，manifest 为唯一清单。

设计约束
--------
* **零重依赖**：仅 networkx（DAG）；SSH 走系统 ``ssh``，不引 paramiko。
* **路径不硬编码**：根目录按 ``KUNAI_RUNTIME_HOME`` → 上传 ``root`` 参数 → cwd 顺序解析。
* **不碰 PHI**：运行时只接收去标识化数据；私钥与凭据永不写进 manifest。

用法::

    from kunairuntime import Runtime, Task

    rt = Runtime(root=".")        # 或设环境变量 KUNAI_RUNTIME_HOME
    g = rt.graph([Task("clean", "python", "scripts/clean.py"),
                  Task("model", "python", "scripts/model.py", depends=["clean"])])
    rt.loop.run(g, run_id="demo")
"""
from __future__ import annotations

from .artifacts import RunArtifacts
from .engines import DeviceProfile, EngineProbe, detect_engines, probe_device
from .executor import ExecResult, Executor
from .graph import Task, TaskGraph
from .hosts import Host, HostRegistry
from .loop import LoopRunner, StepState

__all__ = [
    "Runtime",
    "Host", "HostRegistry",
    "EngineProbe", "DeviceProfile", "detect_engines", "probe_device",
    "Task", "TaskGraph",
    "LoopRunner", "StepState",
    "Executor", "ExecResult",
    "RunArtifacts",
]


class Runtime:
    """门面对象：把主机/引擎/图/循环/执行器装配到一起。"""

    def __init__(self, root: str | None = None, host: str | None = None) -> None:
        from .paths import RuntimePaths

        self.paths = RuntimePaths(root)
        self.hosts = HostRegistry(self.paths)
        self.executor = Executor(self.paths, self.hosts)
        self.loop = LoopRunner(self.paths, self.executor)
        self._host = host

    def engines(self) -> EngineProbe:
        return detect_engines(self._host, self.hosts)

    def device(self, host: str | None = None) -> DeviceProfile:
        return probe_device(host or self._host, self.hosts)

    def graph(self, tasks) -> TaskGraph:
        return TaskGraph(tasks)

    def artifacts(self, run_id: str) -> RunArtifacts:
        return RunArtifacts(self.paths, run_id)
