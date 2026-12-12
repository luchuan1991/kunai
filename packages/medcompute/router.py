"""本地 / 云端路由决策。

一条铁律：**能本地算的绝不上云，需要大显存的才上云。**

判断依据不是「任务听起来重不重」，而是四个可量化的量：

1. 需不需要 GPU（传统统计、影像组学特征提取都是 CPU 活）
2. 需要多少显存（本地够不够，留 15% 余量）
3. 要占本地机器多久（超过阈值就上云，别让医生的电脑卡半天）
4. 数据含不含 PHI（含则必须过脱敏网关，且要有伦理审批）

每条决策都带一句人话理由，直接显示在界面上——用户点「运行」之后要知道
「为什么这次走云端、花了多少钱」，而不是黑箱。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from .local_exec import Hardware

#: 云端卡型目录：统一卡名 → (显存 GB, 参考单价 元/时)
#: 价格取 AutoDL 2026-11 官网价，仅用于**估算**，实际以所选平台为准。
GPU_CATALOG: dict[str, tuple[int, float]] = {
    "3080Ti": (12, 0.98),
    "3090": (24, 1.32),
    "4090": (24, 1.88),
    "4090-48G": (48, 1.98),
    "A800": (80, 5.59),
    "H800": (80, 9.98),
}

#: 环境配置、数据上传、依赖安装占用的额外开机时长系数
OVERHEAD_FACTOR = 1.5


class UnroutableError(RuntimeError):
    """既跑不了本地、也没有可用云端通道。"""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


@dataclass
class TaskProfile:
    """任务画像——由调用方（GUI 方法卡片 / CLI）填写。"""

    name: str = "task"
    needs_gpu: bool = False
    vram_gb: float = 0.0          # 峰值显存需求，0 表示不需要 GPU
    gpu_hours: float = 0.3        # 预估显卡占用小时数
    data_mb: float = 0.0          # 上传数据量
    contains_phi: bool = False    # 是否含可识别个人健康信息
    est_local_seconds: float = 0.0  # 本地预估耗时（0 表示未知，用 gpu_hours 推）

    @classmethod
    def cpu_task(cls, name: str = "cpu-task", contains_phi: bool = False) -> "TaskProfile":
        return cls(name=name, needs_gpu=False, contains_phi=contains_phi)

    @classmethod
    def gpu_task(cls, vram_gb: float, gpu_hours: float = 0.5,
                 name: str = "gpu-task", contains_phi: bool = False,
                 data_mb: float = 0.0) -> "TaskProfile":
        return cls(name=name, needs_gpu=True, vram_gb=vram_gb, gpu_hours=gpu_hours,
                   data_mb=data_mb, contains_phi=contains_phi)


@dataclass
class RoutePolicy:
    """路由策略——用户可在设置里改，默认偏保守（省钱 + 数据不出机器）。"""

    prefer_local: bool = True
    vram_headroom: float = 0.85       # 本地显存要用到 85% 以内才算「够」
    max_local_minutes: float = 30.0   # 本地跑超过这么久就上云，别占着机器
    cloud_order: tuple[str, ...] = ("compshare", "autodl")  # 云端优先级
    allow_phi_cloud: bool = False     # 含 PHI 是否允许上云（需先脱敏 + 伦理审批）
    max_cost_yuan: float = 200.0      # 单次任务成本上限，超过只警告不拦截


@dataclass
class RouteDecision:
    """路由结果。"""

    where: Literal["local", "cloud"]
    reason: str
    provider: str = ""
    gpu: str = ""
    est_minutes: float = 0.0
    est_cost_yuan: float = 0.0
    warnings: list[str] = field(default_factory=list)

    def explain(self) -> str:
        head = "本地执行" if self.where == "local" else f"云端执行（{self.provider}）"
        bits = [f"{head}：{self.reason}"]
        if self.where == "cloud":
            bits.append(f"预计 {self.est_minutes:.0f} 分钟 / ¥{self.est_cost_yuan:.1f}")
            if self.gpu:
                bits.append(f"卡型 {self.gpu}")
        bits.extend(f"⚠ {w}" for w in self.warnings)
        return "\n".join(bits)


def pick_gpu(vram_gb: float, spot: bool = False) -> str:
    """选最小的能装下任务的卡。装不下返回显存最大的那款。"""
    candidates = sorted(GPU_CATALOG.items(), key=lambda kv: kv[1][0])
    for name, (vram, _) in candidates:
        if vram >= vram_gb:
            return name
    return candidates[-1][0]


def estimate_cost(vram_gb: float, gpu_hours: float) -> tuple[str, float]:
    """估算 (卡型, 元)。含环境配置与传输的额外开机时长。"""
    gpu = pick_gpu(vram_gb)
    price = GPU_CATALOG[gpu][1]
    return gpu, round(gpu_hours * OVERHEAD_FACTOR * price, 2)


def decide(
    profile: TaskProfile,
    hardware: Hardware,
    available: tuple[str, ...] | list[str] = (),
    policy: RoutePolicy | None = None,
) -> RouteDecision:
    """给出路由决策。

    Parameters
    ----------
    profile
        任务画像。
    hardware
        :func:`medcompute.local_exec.probe_hardware` 的结果。
    available
        已配置凭证的云端平台名列表（决定云端能不能走）。
    """
    policy = policy or RoutePolicy()
    warnings: list[str] = []
    cloud_ok = bool(available)

    # -------- 1. 不需要 GPU：一律本地
    if not profile.needs_gpu:
        if profile.contains_phi:
            warnings.append("含 PHI，全程留在本机，未发生任何上传")
        return RouteDecision(
            where="local",
            reason="纯 CPU 任务（统计 / 传统 ML / 特征提取），本地跑最快且数据不出机器",
            est_minutes=round((profile.est_local_seconds or 600) / 60, 1),
            warnings=warnings,
        )

    # -------- 2. 需要 GPU，但本地够用
    local_vram = hardware.vram_gb
    need = profile.vram_gb
    est_minutes = round(
        (profile.est_local_seconds / 60) if profile.est_local_seconds
        else profile.gpu_hours * 60 / max(len(hardware.gpus), 1), 1
    )
    fits_local = local_vram > 0 and local_vram * policy.vram_headroom >= need
    too_slow_local = est_minutes > policy.max_local_minutes

    # -------- 3. 含 PHI 的合规闸门（先判，避免误判成「云端更快」）
    if profile.contains_phi and not policy.allow_phi_cloud:
        if fits_local:
            warnings.append("含 PHI：已强制本地执行（策略未允许上云）")
            return RouteDecision(
                where="local",
                reason=f"本地 {hardware.gpu} 显存够（需 {need:.0f}G），含 PHI 故不出机器",
                gpu=str(hardware.gpu),
                est_minutes=est_minutes,
                warnings=warnings,
            )
        raise UnroutableError(
            f"任务需要 {need:.0f}G 显存，本机只有 {local_vram:.0f}G；"
            "且数据含 PHI 而策略禁止上云",
            hint="在设置里允许「脱敏后上云」，或先做去标识化再运行",
        )

    if fits_local and policy.prefer_local and not too_slow_local:
        if profile.contains_phi:
            warnings.append("含 PHI：本机执行，未上传")
        return RouteDecision(
            where="local",
            reason=(
                f"本地 {hardware.gpu} 显存够（需 {need:.0f}G），"
                f"预计 {est_minutes:.0f} 分钟，不必花钱上云"
            ),
            gpu=str(hardware.gpu),
            est_minutes=est_minutes,
            warnings=warnings,
        )

    # -------- 4. 该上云了，先确认有没有通道
    if not cloud_ok:
        hint = "在「算力设置」里填入 CompShare 公钥/私钥或 AutoDL Token"
        if fits_local:
            # 本地能跑但太慢，没云端就退回本地
            warnings.append("没有可用云端通道，退回本地执行（会占用本机较久）")
            return RouteDecision(
                where="local",
                reason=f"本地可以跑但预计 {est_minutes:.0f} 分钟；无云端凭证故仍走本地",
                gpu=str(hardware.gpu),
                est_minutes=est_minutes,
                warnings=warnings,
            )
        raise UnroutableError(
            f"任务需要 {need:.0f}G 显存，本机只有 {local_vram:.0f}G，且未配置云端算力",
            hint=hint,
        )

    provider = next((p for p in policy.cloud_order if p in available), available[0])
    gpu, cost = estimate_cost(need, profile.gpu_hours)
    est_cloud_minutes = round(profile.gpu_hours * 60 * OVERHEAD_FACTOR + 2, 1)

    if fits_local and too_slow_local:
        reason = f"本地能跑但预计 {est_minutes:.0f} 分钟，超过 {policy.max_local_minutes:.0f} 分钟上限，转云端"
    elif local_vram > 0:
        reason = f"需要 {need:.0f}G 显存，本地只有 {local_vram:.0f}G，转云端 {gpu}"
    else:
        reason = f"本机无 NVIDIA 显卡，任务需要 {need:.0f}G 显存，转云端 {gpu}"

    if profile.contains_phi:
        warnings.append("含 PHI：上传前必须过脱敏网关，并填写伦理审批编号")
    if cost > policy.max_cost_yuan:
        warnings.append(f"预估费用 ¥{cost:.0f} 超过单次上限 ¥{policy.max_cost_yuan:.0f}")
    if profile.data_mb > 500:
        warnings.append(f"数据 {profile.data_mb:.0f} MB 偏大，建议走共享盘而非命令内联")

    return RouteDecision(
        where="cloud",
        reason=reason,
        provider=provider,
        gpu=gpu,
        est_minutes=est_cloud_minutes,
        est_cost_yuan=cost,
        warnings=warnings,
    )
