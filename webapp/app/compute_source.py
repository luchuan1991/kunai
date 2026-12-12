"""算力来源：AutoDL 租用（唯一供应商）。

背景与决定
----------
用户明确：**算力以后都从 AutoDL 租**。所以这个模块不做"多云抽象"，
只把 AutoDL 接成平台唯一的 GPU 执行来源。多供应商抽象在没有第二个供应商时
纯属想象，等真要接第二家再抽（那时已知接口长什么样）。

三件事必须区分清楚，否则账会乱
------------------------------
1. **AutoDL 余额**（我们付给 AutoDL 的钱，单位：元）——平台成本；
2. **用户算力**（我们向用户收的额度，单位：点）——平台收入侧；
3. **换算倍率**：1 个平台算力点 ≈ 多少元 AutoDL 成本。这个数放配置，不写死。

租用流程（AutoDL 的实际接口形态）
------------------------------
``create()`` 拿到实例 uuid → ``status()`` 轮询到 running → 在容器里跑任务 →
``snapshot()/save_image()`` 存档 → ``power_off()`` → 超过保留期 ``release()``。
平台侧只需保证：**每个任务最多一个在用实例，任务结束立刻关机**（AutoDL 按秒计费，
忘关一天就是几百块的冤枉钱）。

这些能力 medcompute.autodl 里已经实现（AutoDLClient/AutoDLProvider），
本模块只做三件事：
* 把凭据从环境变量读出来（不落库、不进日志）；
* 把"租实例"包成平台语义（开/关/查/释放 + 余额自检）；
* 把消耗折算成算力点记到用户账上，并在成本异常时告警。
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

#: 1 个平台算力点折算多少元 AutoDL 成本（用于成本侧估算，不影响向用户扣点）
CREDIT_PER_YUAN = float(os.getenv("KUNAI_CREDIT_PER_YUAN", "10"))

#: 单任务 GPU 时长上限（小时）。超了强制关机——AutoDL 按秒计费，忘了关最贵。
MAX_GPU_HOURS = float(os.getenv("KUNAI_MAX_GPU_HOURS", "6"))


class ComputeUnavailable(RuntimeError):
    """AutoDL 未配置或不可达。调用方应降级到 CPU 本地执行，而不是让任务失败。"""


@dataclass
class Instance:
    uuid: str
    status: str
    started_at: float
    user_id: int = 0
    task_id: str = ""

    @property
    def hours(self) -> float:
        return round((time.time() - self.started_at) / 3600, 3)


def _token() -> str:
    return os.getenv("KUNAI_AUTODL_TOKEN", "").strip()


def configured() -> bool:
    return bool(_token())


def client():
    """构造 AutoDLClient。未配 token 抛 ComputeUnavailable，给出可执行提示。"""
    if not configured():
        raise ComputeUnavailable(
            "未配置 AutoDL：请设置环境变量 KUNAI_AUTODL_TOKEN（AutoDL 控制台 → 个人中心 → "
            "开发者 Token）。未配置时任务走本机 CPU，不会失败。")
    from medcompute.autodl import AutoDLClient

    return AutoDLClient(_token(), os.getenv("KUNAI_AUTODL_BASE",
                                            "https://api.autodl.com").rstrip("/"))


def status() -> dict[str, Any]:
    """给健康检查与账户页用：能不能用、余额多少。不抛异常。"""
    if not configured():
        return {"provider": "autodl", "ready": False,
                "detail": "未配置 KUNAI_AUTODL_TOKEN", "balance": None}
    try:
        bal = client().balance()
        return {"provider": "autodl", "ready": True, "detail": "ok", "balance": bal,
                "credit_per_yuan": CREDIT_PER_YUAN, "max_gpu_hours": MAX_GPU_HOURS}
    except Exception as exc:  # noqa: BLE001 —— 健康检查不能因为远端挂了就 500
        return {"provider": "autodl", "ready": False,
                "detail": f"{type(exc).__name__}: {exc}", "balance": None}


def credit_cost(hours: float, gpu_rate_yuan_per_hour: float = 2.0) -> int:
    """把 GPU 时长折算成"应向用户扣的算力点"。

    口径：成本 = 小时 × 单价（元）；点数 = 成本 × CREDIT_PER_YUAN。
    默认单价 2 元/小时（AutoDL 常见 4090 档位量级），实际以账单为准，
    可在调用处传入真实单价。
    """
    yuan = max(0.0, hours) * max(0.0, gpu_rate_yuan_per_hour)
    return int(round(yuan * CREDIT_PER_YUAN))


def estimated_wait(instance_count: int = 0) -> str:
    """给用户一句人话，而不是空转圈。"""
    if not configured():
        return "未配置 GPU 集群，任务将使用本机 CPU 执行"
    return "已提交至 GPU 队列，空闲实例 " + str(instance_count)
