"""优云智算 CompShare（UCloud 系）算力 Provider。

与 AutoDL 的本质差别
--------------------
CompShare 提供 ``RunCompShareInstanceCommand``——**可以在实例里直接跑 bash**，
不需要「守候脚本 + Jupyter 文件通道」那套绕法。执行链路变成：

    Create → Describe(等 Running) → RunCommand → Delete

四个动作，没有 hack。代价是三条硬约束（官方文档 2026-10-28 版）：

1. **exec 只对 CPod 容器实例（``cpod-``）开放**，普通 ``uhost-`` 不行；
2. 命令最长 256 KiB，输出（stdout+stderr 合并）最长 1 MiB；
3. 同步执行服务端预算 1800 秒，**失败不等于没执行、不会回滚，禁止自动重试**。

所以这里实现的是「凭证签名 + 四个动作 + 错误归一」，任务编排交给上层；
文件通过 base64 内联进命令，超过上限直接报错而不是静默截断。

鉴权
----
控制台 → 账户中心 → API 密钥（公钥/私钥），UCloud Signature V2：

    signature = sha1( sha1(参数按名升序拼接) + private_key )

注意这套凭证和「模型广场的 API KEY」不是同一套，别混用。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable

import requests

from .provider import (
    REGISTRY,
    ComputeError,
    ComputeProvider,
    ErrorKind,
    Instance,
    InstanceSpec,
    RunOutput,
)

DEFAULT_BASE = "https://api.compshare.cn"
DEFAULT_REGION = "cn-wlcb"
DEFAULT_ZONE = "cn-wlcb-01"

#: 候选余额接口。**两个都未在官方文档出现**，保留只是为了万一平台补上。
#: 核实记录见 :meth:`CompshareClient.account_status`。
CANDIDATE_BALANCE_ACTIONS: tuple[str, ...] = (
    "DescribeCompShareAccount",
    "GetCompShareAccountBalance",
)


@dataclass
class AccountStatus:
    """账户查询结果。``known=False`` 表示平台没有这个接口，不是「余额为零」。"""

    known: bool
    balance: float | None
    source: str = ""
    hint: str = ""

    def describe(self) -> str:
        if self.known and self.balance is not None:
            return f"余额 ¥{self.balance:.2f}"
        return self.hint or "余额不可查询"

#: 统一卡名 → CompShare GpuType 枚举（官方「GPU 类型列表」）
GPU_TYPES: dict[str, str] = {
    "4090": "4090",
    "4090-48G": "4090_48G",
    "5090": "5090",
    "3090": "3090",
    "3080Ti": "3080Ti",
    "2080Ti": "2080Ti",
    "A100": "A100",
    "A800": "A800",
    "H20": "H20",
    "V100S": "V100S",
    "P40": "P40",
}

#: 卡型 → (显存 GB, 推荐 CPU 核数, 推荐内存 MB)
GPU_SHAPES: dict[str, tuple[int, int, int]] = {
    "4090": (24, 16, 64 * 1024),
    "4090_48G": (48, 20, 96 * 1024),
    "5090": (32, 16, 64 * 1024),
    "3090": (24, 12, 48 * 1024),
    "3080Ti": (12, 8, 32 * 1024),
    "2080Ti": (11, 8, 32 * 1024),
    "A100": (80, 24, 128 * 1024),
    "A800": (80, 24, 128 * 1024),
    "H20": (96, 18, 128 * 1024),
    "V100S": (32, 8, 32 * 1024),
    "P40": (24, 8, 32 * 1024),
}

#: 抢占式不支持的卡型（官方限制）
SPOT_UNSUPPORTED = {"4090_48G", "A800", "H20", "P40", "2080"}


def ucloud_sign(params: dict[str, str], private_key: str) -> str:
    """UCloud Signature V2：先对参数串 sha1，再拼私钥 sha1 一次。"""
    keys = sorted(k for k in params if k != "Signature")
    raw = "".join(f"{k}{params[k]}" for k in keys)
    first = hashlib.sha1(raw.encode()).hexdigest()
    return hashlib.sha1((first + private_key).encode()).hexdigest()


def _flat(value: Any) -> str:
    """把任意值转成 UCloud 表单里的字符串形式。"""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float, str)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class CompShareClient:
    """UCloud 泛化调用客户端（只依赖 requests）。

    Example
    -------
    >>> c = CompShareClient(public_key="...", private_key="...")
    >>> c.invoke("DescribeCompShareInstance", {"UHostIds": ["uhost-x"]})["RetCode"]
    0
    """

    def __init__(
        self,
        public_key: str,
        private_key: str,
        base_url: str = DEFAULT_BASE,
        region: str = DEFAULT_REGION,
        zone: str = DEFAULT_ZONE,
        timeout: int = 60,
        transport: Callable[[dict[str, str]], dict] | None = None,
    ):
        if not public_key or not private_key:
            raise ValueError("CompShare 需要 API 公钥/私钥（控制台 → 账户中心 → API 密钥）")
        self.public_key = public_key
        self.private_key = private_key
        self.base = base_url.rstrip("/")
        self.region = region
        self.zone = zone
        self.timeout = timeout
        self._transport = transport          # 测试注入点
        self._s = requests.Session()

    # ------------------------------------------------------------------ 底层

    def invoke(self, action: str, params: dict[str, Any] | None = None,
               timeout: int | None = None) -> dict:
        """调用一个 Action，返回原始响应（含 RetCode），非 0 抛 :class:`ComputeError`。"""
        body: dict[str, str] = {
            "Action": action,
            "PublicKey": self.public_key,
            "Region": self.region,
            "Zone": self.zone,
        }
        for key, value in (params or {}).items():
            if value is not None:
                body[key] = _flat(value)
        body["Signature"] = ucloud_sign(body, self.private_key)

        if self._transport is not None:
            data = self._transport(body)
        else:
            try:
                resp = self._s.post(
                    self.base,
                    data=body,
                    timeout=timeout or self.timeout,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                resp.raise_for_status()
                data = resp.json()
            except requests.RequestException as exc:
                raise ComputeError(f"网络请求失败：{exc}", ErrorKind.NETWORK, "compshare") from exc
            except ValueError as exc:
                raise ComputeError(
                    f"响应不是合法 JSON：{exc}", ErrorKind.UNKNOWN, "compshare"
                ) from exc

        ret = data.get("RetCode", 0)
        if ret != 0:
            raise ComputeError(
                data.get("Message", "未知错误"),
                _classify(data.get("Message", ""), ret),
                "compshare",
                code=str(ret),
                raw=data,
            )
        return data

    # ------------------------------------------------------------------ 账户

    def account_status(self) -> AccountStatus:
        """账户状态。**CompShare 官方 API 不提供余额查询接口。**

        核实于 2026-11-28：UCloud ucompshare API 索引共 60 余个接口，涵盖实例、
        镜像、团队、订单、价格，唯独没有「账户余额」。网上常见的
        ``DescribeAccountBalance`` 是 UAccount 产品的接口，不在算力平台网关下，
        调它只会拿到 ``RetCode != 0``。

        所以这里不再假装能查到余额：查不到就明确说查不到，让界面引导用户去
        控制台（console.compshare.cn → 费用中心）。**返回 -1 假装是数据比查不到
        更糟**，用户会以为自己还有 -1 元。
        """
        for action in CANDIDATE_BALANCE_ACTIONS:
            try:
                data = self.invoke(action, {})
            except ComputeError:
                continue
            for key in ("Balance", "Amount", "AvailableBalance", "RemainAmount"):
                if key in data:
                    try:
                        return AccountStatus(
                            known=True, balance=round(float(data[key]), 2),
                            source=action, hint="",
                        )
                    except (TypeError, ValueError):
                        continue
        return AccountStatus(
            known=False, balance=None, source="none",
            hint="算力平台未开放余额查询接口，请在 console.compshare.cn 费用中心查看；"
                 "任务提交前会因余额不足返回明确错误，不会静默失败",
        )

    def balance(self) -> float:
        """兼容旧调用。**查不到时返回 -1，调用方应改用 :meth:`account_status`。**"""
        status = self.account_status()
        return status.balance if status.known and status.balance is not None else -1.0

    # ------------------------------------------------------------------ 实例

    def check_capacity(self, spec: InstanceSpec, image_id: str) -> bool:
        """官方要求：创建前必须先查库存，别用 Describe 代替。"""
        gpu_type = GPU_TYPES.get(spec.gpu, spec.gpu)
        data = self.invoke(
            "CheckCompShareResourceCapacity",
            {
                "GpuType": gpu_type,
                "MachineType": "G",
                "MinimalCpuPlatform": "Auto",
                "CompShareImageId": image_id,
                "ChargeType": "Postpay",
                "Disks": [{"IsBoot": True, "Type": "CLOUD_SSD", "Size": max(spec.disk_gb, 60)}],
            },
        )
        specs = data.get("Specs") or []
        if not specs:
            return True
        for item in specs:
            if item.get("Gpu") == spec.count and item.get("ResourceEnough"):
                return True
        return False

    def create_instance(self, spec: InstanceSpec, image_id: str) -> Instance:
        gpu_type = GPU_TYPES.get(spec.gpu, spec.gpu)
        vram, cpu, mem = GPU_SHAPES.get(gpu_type, (spec.vram_gb, 16, 64 * 1024))
        charge = "Spot" if (spec.spot and gpu_type not in SPOT_UNSUPPORTED) else "Postpay"
        params = {
            "MachineType": "G",
            "CompShareImageId": image_id,
            "GpuType": gpu_type,
            "GPU": spec.count,
            "CPU": cpu,
            "Memory": mem,
            "ChargeType": charge,
            "MinimalCpuPlatform": "Auto",
            "Name": spec.name[:63],
            "Disks": [{"IsBoot": True, "Type": "CLOUD_SSD", "Size": max(spec.disk_gb, 60)}],
        }
        data = self.invoke("CreateCompShareInstance", params)
        ids = data.get("UHostIds") or []
        if not ids:
            raise ComputeError("创建成功但未返回实例 ID", ErrorKind.UNKNOWN, "compshare", raw=data)
        return Instance(provider="compshare", id=ids[0], status="Starting",
                        zone=self.zone, raw=data)

    def describe_instance(self, instance_id: str) -> Instance:
        data = self.invoke("DescribeCompShareInstance", {"UHostIds": [instance_id], "Limit": 100})
        for item in data.get("UHostSet") or []:
            if item.get("UHostId") == instance_id:
                return Instance(
                    provider="compshare",
                    id=instance_id,
                    status=item.get("State", ""),
                    price_per_hour=float(item.get("InstancePrice") or 0),
                    zone=item.get("Zone", self.zone),
                    raw=item,
                )
        raise ComputeError(f"实例 {instance_id} 不存在（可能已释放）", ErrorKind.UNKNOWN, "compshare")

    def run_command(self, instance_id: str, command: str, timeout: int = 1900) -> RunOutput:
        """同步执行。**不要自动重试**——失败可能已产生副作用。"""
        try:
            data = self.invoke(
                "RunCompShareInstanceCommand",
                {"InstanceId": instance_id, "Command": command, "Type": "sync"},
                timeout=timeout,
            )
        except ComputeError as exc:
            # 226656 = 命令执行失败（含非零退出、超时、输出超限、非 cpod 实例）
            output = ""
            if isinstance(exc.raw, dict):
                output = exc.raw.get("Output", "") or ""
            if exc.code == "226656" and output:
                return RunOutput(ok=False, output=output, exit_code=1)
            if exc.code == "226656":
                raise ComputeError(
                    "命令执行失败或实例不支持远程执行（需 cpod- 容器实例）",
                    ErrorKind.CHANNEL,
                    "compshare",
                    code=exc.code,
                    raw=exc.raw,
                ) from exc
            raise
        return RunOutput(ok=True, output=data.get("Output", "") or "")

    def delete_instance(self, instance_id: str) -> None:
        """释放实例。多个候选 Action 依次尝试，兼容平台不同时期的命名。"""
        last: ComputeError | None = None
        for action in ("DeleteCompShareInstance", "TerminateCompShareInstance",
                       "StopCompShareInstance"):
            try:
                self.invoke(action, {"UHostIds": [instance_id]})
                return
            except ComputeError as exc:
                last = exc
        if last:
            raise last


class CompShareProvider(ComputeProvider):
    """CompShare 的 Provider 实现（走 exec 快路径）。"""

    name = "compshare"
    label = "优云智算 CompShare"
    supports_exec = True
    supports_capacity_check = True
    supports_spot = True
    needs_watchdog = False

    #: 平台预置镜像 ID；留空时由用户在配置里填，或先用控制台复制
    DEFAULT_IMAGE = ""

    def __init__(self, public_key: str = "", private_key: str = "",
                 image: str = "", zone: str = "", region: str = "",
                 client: CompShareClient | None = None, **kw: Any):
        super().__init__(public_key=public_key, private_key=private_key, **kw)
        self.image = image or self.DEFAULT_IMAGE
        self.client = client or CompShareClient(
            public_key=public_key,
            private_key=private_key,
            region=region or DEFAULT_REGION,
            zone=zone or DEFAULT_ZONE,
        )

    def balance(self) -> float:
        """兼容旧调用，查不到返回 -1。新代码请用 :meth:`account_status`。"""
        return self.client.balance()

    def account_status(self) -> AccountStatus:
        return self.client.account_status()

    def capacity_ok(self, spec: InstanceSpec) -> bool:
        if not self.image:
            return True
        return self.client.check_capacity(spec, self.image)

    def create(self, spec: InstanceSpec) -> Instance:
        if not self.image:
            raise ComputeError(
                "未配置 CompShare 镜像 ID（控制台 → 镜像 → 复制 compshareImage-xxxx）",
                ErrorKind.CHANNEL,
                self.name,
            )
        if not self.capacity_ok(spec):
            raise ComputeError(
                f"{spec.gpu} 当前无库存", ErrorKind.CAPACITY, self.name
            )
        return self.client.create_instance(spec, self.image)

    def describe(self, instance_id: str) -> Instance:
        return self.client.describe_instance(instance_id)

    def exec(self, inst: Instance, command: str, timeout: int = 1800) -> RunOutput:
        if not inst.exec_ready:
            # 仍尝试一次：部分容器镜像的 ID 前缀与文档描述不同
            pass
        return self.client.run_command(inst.id, command, timeout=min(timeout + 100, 1900))

    def destroy(self, inst: Instance) -> None:
        try:
            self.client.delete_instance(inst.id)
        except Exception:  # noqa: BLE001 - 回收失败不掩盖主流程异常
            pass


def _classify(message: str, code: int) -> ErrorKind:
    """按平台文案猜错误类型，猜不出就归 UNKNOWN。"""
    text = (message or "").lower()
    if any(k in text for k in ("balance", "余额", "欠费", "insufficient")):
        return ErrorKind.BALANCE
    if any(k in text for k in ("stock", "capacity", "库存", "售罄", "no resource")):
        return ErrorKind.CAPACITY
    if any(k in text for k in ("quota", "配额", "limit exceed")):
        return ErrorKind.QUOTA
    if any(k in text for k in ("signature", "publickey", "签名", "认证", "unauthorized")):
        return ErrorKind.AUTH
    if any(k in text for k in ("timeout", "超时")):
        return ErrorKind.TIMEOUT
    return ErrorKind.UNKNOWN


REGISTRY.register(CompShareProvider)
