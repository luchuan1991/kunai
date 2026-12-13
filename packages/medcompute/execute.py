"""统一执行入口：按路由决策把任务派到本地或云端。

上层的使用方式只有一句：

    >>> res = TaskRunner().run(script="python train.py", profile=TaskProfile.gpu_task(24))
    >>> res.where, res.ok
    ('local', True)

内部负责五件事：

1. 探硬件 → 问路由器 → 得到「本地还是云端、哪家、多少钱」；
2. 含 PHI 时，把文本类输入文件先过脱敏网关（**在离开本机之前**）；
3. 本地走 :class:`~.local_exec.LocalRunner`，云端走 ``provider.run_remote``；
4. 云端平台失败时按优先级换下一家（凭证错、缺货、通道不可用都算）；
5. 收集日志、产物、耗时、费用，原样回报。

不做的事：不猜显存、不自动重试远程命令（CompShare 明确禁止重试，可能重复计算）。
"""

from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import ComputeConfig
from .desensitize import Desensitizer
from .local_exec import Hardware, LocalRunner, probe_hardware
from .provider import (REGISTRY, CloudRun, ComputeError, ErrorKind, InstanceSpec,
                       ensure_builtin)
from .router import RouteDecision, RoutePolicy, TaskProfile, UnroutableError, decide
from .storage import S3Config, SharedPathChannel, StorageError, pick_channel

#: 可以安全过脱敏的文件后缀（二进制一律不动）
TEXT_SUFFIXES = {".csv", ".tsv", ".txt", ".json", ".jsonl", ".md", ".yaml", ".yml"}


@dataclass
class TaskResult:
    """一次任务的完整结果。"""

    ok: bool
    where: str = "local"              # local / cloud
    provider: str = ""
    reason: str = ""
    log: str = ""
    files: dict[str, bytes] = field(default_factory=dict)
    elapsed_s: float = 0.0
    cost_yuan: float = 0.0
    job_id: str = ""
    workdir: Path | None = None
    scrubbed: int = 0                 # 上传前替换掉的标识符个数
    attempts: list[str] = field(default_factory=list)
    decision: RouteDecision | None = None
    staged: list[dict[str, Any]] = field(default_factory=list)  # 大文件的远端引用摘要

    def summary(self) -> str:
        head = f"[{self.where}{'/' + self.provider if self.provider else ''}] {'成功' if self.ok else '失败'}"
        bits = [head, f"{self.elapsed_s:.0f}s"]
        if self.where == "cloud":
            bits.append(f"¥{self.cost_yuan:.2f}")
        if self.scrubbed:
            bits.append(f"脱敏 {self.scrubbed} 处")
        return " · ".join(bits)


class TaskRunner:
    """本地优先、云端兜底的执行器。"""

    def __init__(
        self,
        config: ComputeConfig | None = None,
        policy: RoutePolicy | None = None,
        hardware: Hardware | None = None,
        desensitizer: Desensitizer | None = None,
        registry=None,
    ):
        self.config = config or ComputeConfig.load()
        self.policy = policy or _policy_from(self.config)
        self.hardware = hardware or probe_hardware(fast=False)
        self.desensitizer = desensitizer or Desensitizer()
        self.registry = registry or REGISTRY
        # 构造失败的原因留在这里，供 CLI 自检与界面显示：
        # 只说「实例化失败」等于没说，用户不知道该改凭证还是该装依赖。
        self.build_errors: list[str] = []
        if registry is None:
            self.import_errors = ensure_builtin()
        else:
            self.import_errors = []

    # ------------------------------------------------------------------ 主入口

    def plan(self, profile: TaskProfile) -> RouteDecision:
        """只做决策不执行——界面上先显示「将要走哪里、多少钱」。"""
        return decide(profile, self.hardware, self._available(), self.policy)

    def run(
        self,
        script: str,
        files: dict[str, bytes] | None = None,
        profile: TaskProfile | None = None,
        timeout: int = 3600,
        dry_run: bool = False,
        paths: dict[str, Path] | None = None,
        approved_gpu: str | None = None,
        price_limit: float | None = None,
    ) -> TaskResult:
        """跑一个任务。

        Parameters
        ----------
        script
            bash 脚本；云端与本地执行的都是它（Linux / Git Bash 语义）。
        files
            小文件，键为相对路径。会内联进命令，**别放 GB 级数据**。
        paths
            大文件，键为任务内相对路径、值为本地绝对路径。走
            :mod:`medcompute.storage`：上传对象存储或软链共享盘，命令里只留引用。
        dry_run
            只返回决策和预计开销，不真正执行。
        """
        profile = profile or TaskProfile()
        files = dict(files or {})
        paths = dict(paths or {})
        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]

        decision = self.plan(profile)
        if dry_run:
            return TaskResult(
                ok=True, where=decision.where, provider=decision.provider,
                reason=decision.explain(), log=decision.explain(), job_id=job_id,
                decision=decision,
            )

        files, scrubbed = self._scrub_phi(files, profile)
        paths, path_hits = self._scrub_paths(paths, profile)
        scrubbed += path_hits

        if decision.where == "local":
            return self._run_local(script, files, timeout, decision, job_id, scrubbed, paths)
        if approved_gpu is not None and (not approved_gpu or decision.gpu != approved_gpu
                                         or decision.provider != "autodl" or not price_limit):
            raise ComputeError("云端路由已变化，请重新提交任务", ErrorKind.QUOTA)
        return self._run_cloud(script, files, timeout, decision, profile, job_id,
                               scrubbed, paths, price_limit)

    # ------------------------------------------------------------------ 本地

    def _run_local(self, script, files, timeout, decision, job_id, scrubbed,
                   paths=None) -> TaskResult:
        runner = LocalRunner()
        # 本地不需要传输，直接把原路径链进任务目录，省一次 GB 级复制
        linked = {name: str(p) for name, p in (paths or {}).items() if Path(p).exists()}
        res = runner.run(script, files, timeout=timeout, linked=linked)
        return TaskResult(
            ok=res.ok,
            where="local",
            reason=decision.reason,
            log=res.log,
            files=res.files,
            elapsed_s=res.elapsed_s,
            cost_yuan=0.0,
            job_id=job_id,
            workdir=res.workdir,
            scrubbed=scrubbed,
            decision=decision,
        )

    # ------------------------------------------------------------------ 云端

    def _run_cloud(self, script, files, timeout, decision, profile, job_id, scrubbed,
                   paths=None, price_limit=None) -> TaskResult:
        order = [decision.provider]
        if price_limit is None:
            order.extend(p for p in self.policy.cloud_order if p != decision.provider)
        providers = {p.name: p for p in self._build_providers()}
        spec = InstanceSpec(
            gpu=decision.gpu or "4090", price_limit=price_limit,
            vram_gb=int(profile.vram_gb or 24),
            name=f"kunai-{job_id}",
            max_hours=max(profile.gpu_hours * 1.5, 0.5),
        )

        # 数据先落地，再开卡：传几十分钟数据时不该同时在付显卡钱
        staged = self._stage(paths, job_id)

        attempts: list[str] = []
        last_error: Exception | None = None
        for name in order:
            provider = providers.get(name)
            if provider is None:
                continue
            attempts.append(name)
            try:
                run: CloudRun = provider.run_remote(script, files, spec=spec,
                                                    timeout=timeout, staged=staged)
            except ComputeError as exc:
                last_error = exc
                # 通道/库存/凭证问题换下一家；余额不足和超时直接抛（换家也没用）
                if exc.kind in (ErrorKind.CHANNEL, ErrorKind.CAPACITY, ErrorKind.AUTH):
                    continue
                raise
            return TaskResult(
                ok=run.ok,
                where="cloud",
                provider=name,
                reason=decision.reason,
                log=run.log,
                files=run.files,
                elapsed_s=run.elapsed_s,
                cost_yuan=run.cost_yuan,
                job_id=job_id,
                scrubbed=scrubbed,
                attempts=attempts,
                decision=decision,
                staged=[s.public_view() for s in staged],
            )

        if last_error:
            raise last_error
        raise UnroutableError(
            "没有可用的云端平台",
            hint="在「算力设置」里填 CompShare 公钥/私钥或 AutoDL Token",
        )

    # ------------------------------------------------------------------ 内部

    def _available(self) -> list[str]:
        """有凭证且能实例化的平台名。"""
        names = self.config.provider_names()
        built = {p.name for p in self._build_providers()}
        return [n for n in names if n in built]

    def _build_providers(self) -> list:
        self.build_errors = []
        try:
            return self.registry.build(self.config.provider_creds(),
                                       errors=self.build_errors)
        except Exception as exc:  # noqa: BLE001 - 单个平台配置坏了不影响其他
            self.build_errors.append(f"注册表构造异常：{type(exc).__name__}: {exc}")
            return []

    def _scrub_phi(self, files: dict[str, bytes], profile: TaskProfile) -> tuple[dict[str, bytes], int]:
        """含 PHI 时把文本文件就地脱敏。**这是上传前的最后一道闸。**"""
        if not profile.contains_phi or not files:
            return files, 0
        out: dict[str, bytes] = {}
        hits = 0
        for name, data in files.items():
            if Path(name).suffix.lower() not in TEXT_SUFFIXES:
                out[name] = data
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                out[name] = data
                continue
            hits += self.desensitizer.scan(text).total
            out[name] = self.desensitizer.scrub(text).encode("utf-8")
        return out, hits

    def _scrub_paths(self, paths: dict[str, Path], profile: TaskProfile,
                     ) -> tuple[dict[str, Path], int]:
        """大文件脱敏。文本流式处理，二进制原样放行。

        GB 级 CSV 不能整个读进内存，用 :func:`~.desensitize.scrub_file` 逐行洗。
        切片、影像这类二进制不含可识别文本，动了反而毁数据，直接放过。
        脱敏结果写到同目录的 ``*.scrubbed`` 临时文件，随任务目录一起清理。
        """
        if not profile.contains_phi or not paths:
            return paths, 0
        out: dict[str, Path] = {}
        hits = 0
        for name, path in paths.items():
            path = Path(path)
            if path.suffix.lower() not in TEXT_SUFFIXES or not path.exists():
                out[name] = path
                continue
            from .desensitize import scrub_file

            target = path.with_name(path.name + ".scrubbed")
            hits += scrub_file(path, target, self.desensitizer)
            out[name] = target
        return out, hits

    def _stage(self, paths: dict[str, Path] | None, job_id: str) -> list:
        """把大文件送到云端能取到的地方，返回 :class:`~.storage.StagedFile` 列表。

        **在开卡之前完成**：传 2 GB 切片可能要半小时，这半小时不该同时在付
        显卡钱。通道选不出来就直接失败，不要等开完卡才发现没数据。
        """
        if not paths:
            return []
        existing = {n: Path(p) for n, p in paths.items() if Path(p).exists()}
        if not existing:
            raise StorageError("大文件路径都不存在，请检查输入")

        total = sum(p.stat().st_size for p in existing.values())
        config = S3Config.from_env()
        shared = os.getenv("KUNAI_SHARED_ROOT", "")
        channel = pick_channel(total, config, shared, allow_inline=False)

        try:
            return channel.stage(existing, prefix=f"{job_id}/")
        except StorageError:
            raise
        except Exception as exc:  # noqa: BLE001 - 存储层的意外要转成通道错误
            raise StorageError(f"数据通道 {channel.name} 失败：{exc}") from exc


def _policy_from(config: ComputeConfig) -> RoutePolicy:
    """把配置里的 policy 字典映射成 :class:`RoutePolicy`。"""
    raw: dict[str, Any] = config.policy or {}
    allowed = set(RoutePolicy.__dataclass_fields__)
    kwargs = {k: v for k, v in raw.items() if k in allowed}
    if "cloud_order" in kwargs:
        kwargs["cloud_order"] = tuple(kwargs["cloud_order"])
    return RoutePolicy(**kwargs)
