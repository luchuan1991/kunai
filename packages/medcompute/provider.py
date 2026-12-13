"""算力 Provider 抽象层：把「开卡 / 执行 / 释放」抽成可替换的接口。

为什么需要这一层
----------------
AutoDL 和 CompShare 的差异不在接口名，在**能力**：

- AutoDL：没有「在实例内执行命令」的接口，只能靠 ``start_command`` + Jupyter 文件通道；
- CompShare：有 ``RunCompShareInstanceCommand``，但要 ``cpod-`` 容器实例，且命令输出上限 1 MiB。

所以上层编排 (``execute.py``) 不该写 ``if provider == "autodl"``，而该问
``provider.supports_exec``，然后走两条不同的执行路径。

统一错误语义
------------
五家平台的错误码各不相同，这里归一到 :class:`ErrorKind`，让上层能按语义决策
（余额不足 → 提示充值；库存不足 → 换卡型；凭证错误 → 引导重填）。
"""

from __future__ import annotations

import base64
import enum
import importlib
import time
from dataclasses import dataclass, field
from typing import Any


class ErrorKind(str, enum.Enum):
    """归一化后的错误类型。"""

    AUTH = "auth"            # 凭证无效
    REALNAME = "realname"    # 未完成实名/企业认证（平台侧硬门槛）
    BALANCE = "balance"      # 余额不足
    CAPACITY = "capacity"    # 该卡型无库存
    QUOTA = "quota"          # 账户配额已满
    CHANNEL = "channel"      # 执行通道不可用（如需 cpod 实例）
    TIMEOUT = "timeout"
    NETWORK = "network"
    UNKNOWN = "unknown"


class ComputeError(RuntimeError):
    """所有 provider 抛出的统一异常。"""

    def __init__(
        self,
        message: str,
        kind: ErrorKind = ErrorKind.UNKNOWN,
        provider: str = "",
        code: str = "",
        raw: dict | None = None,
    ):
        super().__init__(f"[{provider or '-'}/{kind.value}] {message}")
        self.kind = kind
        self.provider = provider
        self.code = code
        self.raw = raw or {}

    def actionable(self) -> str:
        """给界面直接显示的人话建议。"""
        return {
            ErrorKind.AUTH: "凭证无效，请到平台控制台重新生成密钥",
            ErrorKind.REALNAME: "未完成实名认证：到平台控制台「账号 → 实名认证」办完才能创建实例",
            ErrorKind.BALANCE: "账户余额不足，请充值后重试（10–20 元够跑数次任务）",
            ErrorKind.CAPACITY: "该卡型当前无库存，请换卡型或稍后重试",
            ErrorKind.QUOTA: "账户实例配额已满，请释放其他实例或联系平台提额",
            ErrorKind.CHANNEL: "该实例不支持远程执行命令，可能需改用容器实例",
            ErrorKind.TIMEOUT: "任务超时，已强制回收实例，请缩小数据量或延长时限",
            ErrorKind.NETWORK: "网络不通，请检查代理或医院内网限制",
        }.get(self.kind, "请查看平台控制台错误详情")


@dataclass
class InstanceSpec:
    """与平台无关的实例规格。

    各 provider 负责把自己的卡型号映射到平台枚举值。
    """

    gpu: str = "4090"          # 统一名：4090 / 3090 / 3080Ti / A800 / H800
    count: int = 1
    vram_gb: int = 24
    image: str = ""            # 平台镜像 ID，空则用 provider 默认镜像
    disk_gb: int = 100
    name: str = "kunai-job"
    spot: bool = False         # 抢占式（更便宜，可能被回收）
    max_hours: float = 2.0     # 硬性超时，到点强杀防烧钱
    price_limit: float | None = None


def check_hourly_rate(price: float, limit: float | None) -> None:
    if limit is not None and not 0 < price <= limit:
        raise ComputeError("实例时价缺失或超过预留上限，已停止执行", ErrorKind.QUOTA)


@dataclass
class Instance:
    """已创建的实例句柄。"""

    provider: str
    id: str
    status: str = ""
    price_per_hour: float = 0.0
    zone: str = ""
    raw: dict = field(default_factory=dict)

    @property
    def exec_ready(self) -> bool:
        """CompShare 的 exec 只对 cpod- 容器实例开放。"""
        return self.id.startswith("cpod-")


@dataclass
class RunOutput:
    """一次远程命令的执行结果。"""

    ok: bool
    output: str = ""
    exit_code: int = 0
    elapsed_s: float = 0.0


@dataclass
class CloudRun:
    """一次完整的云端任务结果。"""

    ok: bool
    log: str = ""
    files: dict[str, bytes] = field(default_factory=dict)
    elapsed_s: float = 0.0
    cost_yuan: float = 0.0
    instance_id: str = ""
    price_per_hour: float = 0.0


class ComputeProvider:
    """所有算力平台的公共接口（子类实现具体协议）。"""

    name: str = "base"
    label: str = "未命名平台"

    #: 是否支持「在实例内执行命令」
    supports_exec: bool = False
    #: 是否支持开卡前查库存
    supports_capacity_check: bool = False
    #: 是否支持抢占式实例
    supports_spot: bool = False
    #: 是否需要 Jupyter 守候通道（AutoDL 这类无 exec 的平台）
    needs_watchdog: bool = True

    def __init__(self, **creds: Any):
        self.creds = creds

    # ------------------------------------------------------------------ 账户

    def balance(self) -> float:
        """账户余额（元）。不支持则返回 -1。"""
        return -1.0

    def healthcheck(self) -> tuple[bool, str]:
        """凭证 + 网络连通性检查。返回 (是否可用, 说明)。"""
        try:
            bal = self.balance()
        except ComputeError as exc:
            return False, str(exc)
        if bal < 0:
            return True, "凭证可用（该平台不支持余额查询）"
        return True, f"凭证可用，余额 ¥{bal:.2f}"

    # ------------------------------------------------------------------ 实例

    def capacity_ok(self, spec: InstanceSpec) -> bool:
        """开卡前查库存。不支持则假定有货。"""
        return True

    def create(self, spec: InstanceSpec) -> Instance:
        raise NotImplementedError

    def wait_running(self, inst: Instance, timeout: int = 300, interval: int = 5) -> Instance:
        """轮询到实例可执行状态。"""
        t0 = time.time()
        while time.time() - t0 < timeout:
            inst = self.describe(inst.id)
            if inst.status in ("running", "Running"):
                return inst
            time.sleep(interval)
        raise ComputeError(f"实例 {inst.id} 启动超时（>{timeout}s）", ErrorKind.TIMEOUT, self.name)

    def describe(self, instance_id: str) -> Instance:
        raise NotImplementedError

    def exec(self, inst: Instance, command: str, timeout: int = 1800) -> RunOutput:
        """在实例内执行 bash 命令。不支持请保持 ``supports_exec=False``。"""
        raise ComputeError(f"{self.label} 不支持远程执行命令", ErrorKind.CHANNEL, self.name)

    def destroy(self, inst: Instance) -> None:
        """释放实例。实现里必须吞掉异常，回收失败不该掩盖主流程错误。"""
        raise NotImplementedError

    # ------------------------------------------------------------- 编排主入口

    def run_remote(
        self,
        script: str,
        files: dict[str, bytes] | None = None,
        spec: InstanceSpec | None = None,
        timeout: int = 3600,
        staged: list | None = None,
    ) -> CloudRun:
        """开卡 → 等就绪 → 跑 → 释放。**exec 路**的通用实现。

        没有 exec 能力的平台（AutoDL）请覆盖此方法，改用守候通道。
        ``finally`` 里无条件释放——忘记关机是这类产品最常见的事故。

        ``staged`` 是已经放到对象存储/共享盘的文件（见 :mod:`medcompute.storage`），
        ``pack_task`` 只生成「去哪儿取」的命令，不再把 GB 级内容塞进参数。
        """
        spec = spec or InstanceSpec()
        t0 = time.time()
        inst = self.create(spec)
        price = inst.price_per_hour
        try:
            inst = self.wait_running(inst)
            price = inst.price_per_hour or price
            cmd = self.pack_task(script, files or {}, staged=staged)
            out = self.exec(inst, cmd, timeout=min(timeout, int(spec.max_hours * 3600)))
            elapsed = time.time() - t0
            return CloudRun(
                ok=out.ok,
                log=out.output,
                elapsed_s=elapsed,
                cost_yuan=round(elapsed / 3600 * price, 2),
                instance_id=inst.id,
                price_per_hour=price,
            )
        finally:
            self.destroy(inst)

    # ------------------------------------------------------------- 任务打包

    @staticmethod
    def pack_task(script: str, files: dict[str, bytes],
                  workdir: str = "/workspace/kunai-job",
                  max_inline_bytes: int = 150_000,
                  staged: list | None = None) -> str:
        """把「脚本 + 文件」打包成一条自包含的 bash 命令。

        远端 exec 接口不提供文件上传通道，小文件只能 base64 内联；平台对命令长度
        有硬上限（CompShare 为 256 KiB）。所以：

        - 合计超过 ``max_inline_bytes`` 直接报错，不静默截断
        - GB 级数据由 :mod:`medcompute.storage` 先传到对象存储或共享盘，
          这里只生成「去哪儿取」的三行命令（``staged`` 参数）

        ``staged`` 里三种取法：``inline`` 直接解码、``url`` 用 curl 拉预签名地址、
        ``shared`` 软链到共享盘。实例内不需要 AK/SK，也不需要装 rclone。
        """
        payload = 0
        lines = [f"mkdir -p {workdir} && cd {workdir} || exit 97"]
        for name, data in files.items():
            payload += len(data)
            if payload > max_inline_bytes:
                raise ComputeError(
                    f"任务文件合计超过 {max_inline_bytes // 1000} KB，无法内联进命令；"
                    "请把大文件放共享盘/对象存储，脚本里直接读挂载路径",
                    ErrorKind.CHANNEL,
                )
            b64 = base64.b64encode(data).decode()
            lines.extend(_mkdir_parent(name))
            lines.append(f'echo "{b64}" | base64 -d > "{name}"')

        for item in staged or []:
            name = getattr(item, "name", "")
            mode = getattr(item, "mode", "")
            ref = getattr(item, "ref", "")
            if not name:
                continue
            lines.extend(_mkdir_parent(name))
            if mode == "inline":
                lines.append(f'echo "{ref}" | base64 -d > "{name}"')
            elif mode == "url":
                # 容器里 curl 与 wget 不一定同时存在，两条都试，避免白跑一次开机
                lines.append(
                    f'(curl -fsSL --retry 3 --retry-delay 2 -o "{name}" "{ref}" '
                    f'|| wget -q -O "{name}" "{ref}") || exit 98'
                )
            elif mode == "shared":
                lines.append(f'ln -sf "{ref}" "{name}" || exit 99')
            else:
                raise ComputeError(f"未知的取数方式：{mode}", ErrorKind.CHANNEL)

        lines.append("set -o pipefail")
        lines.append(script)
        return "\n".join(lines)


def _mkdir_parent(name: str) -> list[str]:
    """为 ``inputs/a.csv`` 这类带目录的文件名生成 mkdir。"""
    parent = name.rsplit("/", 1)[0] if "/" in name else ""
    return [f"mkdir -p {parent}"] if parent else []


class ProviderRegistry:
    """平台注册表：按名字取 provider，按可用性排序。"""

    def __init__(self) -> None:
        self._cls: dict[str, type[ComputeProvider]] = {}

    def register(self, cls: type[ComputeProvider]) -> type[ComputeProvider]:
        self._cls[cls.name] = cls
        return cls

    def names(self) -> list[str]:
        return list(self._cls)

    def registered(self) -> dict[str, type[ComputeProvider]]:
        """已注册的平台类（只读副本，给 CLI 展示能力用）。"""
        return dict(self._cls)

    def get(self, name: str, **creds: Any) -> ComputeProvider:
        if name not in self._cls:
            raise KeyError(f"未知算力平台：{name}（可用：{sorted(self._cls)}）")
        return self._cls[name](**creds)

    def build(self, config: dict[str, dict],
              errors: list[str] | None = None) -> list[ComputeProvider]:
        """按配置里出现的顺序实例化，跳过没填凭证的。

        ``errors`` 传一个 list 进来就收集失败原因（平台未注册 / 构造抛异常）。
        不传则静默跳过——旧行为保留，但**上层诊断一定要传**：
        之前这里 ``except Exception: continue`` 把原因全吞了，于是界面/自检
        只能看到「实例化失败」五个字，用户和我都无从下手。
        """
        out: list[ComputeProvider] = []
        for name, creds in config.items():
            if name not in self._cls:
                if errors is not None:
                    known = ", ".join(sorted(self._cls)) or "（空）"
                    errors.append(f"{name}: 平台未注册（已注册：{known}）")
                continue
            if not creds:
                continue
            try:
                out.append(self._cls[name](**creds))
            except Exception as exc:  # noqa: BLE001 - 单个平台配置坏了不影响其他
                if errors is not None:
                    errors.append(f"{name}: 构造失败 —— {type(exc).__name__}: {exc}")
                continue
        return out


REGISTRY = ProviderRegistry()


def ensure_builtin() -> list[str]:
    """把内置平台实现导入并注册，返回导入失败的模块名。

    为什么不写在模块顶层::

        autodl.py / compshare.py 都要 ``from .provider import ...``，
        顶层互引会成环；而且只用本地执行的人不该被迫装 requests。

    代价很实在：**没人调它时 REGISTRY 恒为空**。``doctor`` 正好踩了这个坑——
    它先问「配置了哪些平台」，注册表空 → 每个平台都报「实例化失败」，
    而真实原因是「实现模块根本没被 import」。所以 ``TaskRunner.__init__``
    与 CLI 自检都必须先调这里。
    """
    # 逐个平台判断，不能「有任何一个已注册就整体 return」：
    # 库里先 import 了 autodl（比如只测一条错误映射），注册表就非空了，
    # 若在这里提前返回，compshare 永远不会被导进来——两个平台的文件结构
    # 一模一样，这个坑只在「谁先被 import」上才显形。
    pkg = __package__ or "medcompute"
    known = set(REGISTRY.names())
    failed: list[str] = []
    for mod in ("autodl", "compshare"):
        if mod in known:
            continue
        try:
            importlib.import_module(f"{pkg}.{mod}")
        except Exception:  # noqa: BLE001 - 缺依赖时只影响该平台，本地执行照常
            failed.append(mod)
    return failed
