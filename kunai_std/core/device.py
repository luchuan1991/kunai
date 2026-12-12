"""设备解析：NPU / CUDA / CPU 三态，一处判断，全库复用。

为什么不让各模块自己写 ``torch.cuda.is_available()``
------------------------------------------------
kunai 主仓里这样的判断散落在 70 个文件，迁到昇腾后要靠运行时垫片兜。
标准库从源头改掉：**只在这里判断一次**，业务代码一律调 :func:`resolve`。

约定
----
``KUNAI_DEVICE`` = ``auto``（默认） / ``npu:0`` / ``cuda:0`` / ``cpu``。
``auto`` 的顺序是 npu → cuda → cpu，与医院实际部署一致（有昇腾优先用昇腾）。
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class DeviceInfo:
    kind: str          # npu | cuda | cpu
    index: int
    name: str
    available: bool
    backend: str       # 供日志显示的版本串

    @property
    def spec(self) -> str:
        return "cpu" if self.kind == "cpu" else f"{self.kind}:{self.index}"


def _try_npu() -> DeviceInfo | None:
    try:
        import torch
        import torch_npu  # noqa: F401
    except Exception:
        return None
    try:
        if not torch.npu.is_available():
            return None
        idx = int(os.getenv("KUNAI_NPU_INDEX", "0"))
        name = torch.npu.get_device_name(idx)
        return DeviceInfo("npu", idx, name, True, f"torch_npu {getattr(torch_npu, '__version__', '?')}")
    except Exception:
        return None


def _try_cuda() -> DeviceInfo | None:
    try:
        import torch
    except Exception:
        return None
    try:
        if not torch.cuda.is_available():
            return None
        idx = int(os.getenv("KUNAI_CUDA_INDEX", "0"))
        return DeviceInfo("cuda", idx, torch.cuda.get_device_name(idx), True, torch.__version__)
    except Exception:
        return None


def _cpu() -> DeviceInfo:
    try:
        import torch

        backend = f"torch {torch.__version__} (cpu)"
    except Exception:
        backend = "未安装 torch（仅统计/ML 可用）"
    return DeviceInfo("cpu", 0, "CPU", True, backend)


def resolve(prefer: str | None = None) -> DeviceInfo:
    """按 ``prefer`` 或环境变量解析设备。显式指定但不可用时**报错**，不静默降级。"""
    want = (prefer or os.getenv("KUNAI_DEVICE", "auto")).strip().lower()

    if want == "cpu":
        return _cpu()
    if want.startswith("npu"):
        info = _try_npu()
        if info is None:
            raise RuntimeError(
                "指定了 NPU 但 torch.npu 不可用：检查 /dev/davinci*、CANN set_env.sh、"
                "torch_npu 版本是否与 torch 匹配（见 kunai/README §4.3）"
            )
        return info
    if want.startswith("cuda"):
        info = _try_cuda()
        if info is None:
            raise RuntimeError("指定了 CUDA 但 torch.cuda 不可用：驱动或 torch 版本不匹配")
        return info

    # auto
    return _try_npu() or _try_cuda() or _cpu()


def torch_device(prefer: str | None = None):
    """返回 ``torch.device``。仅在真正需要 torch 的 DL 模块里调用。"""
    import torch

    return torch.device(resolve(prefer).spec)


def report(prefer: str | None = None) -> dict:
    """给自检脚本/日志用的设备摘要。"""
    info = resolve(prefer)
    return {
        "device": info.spec,
        "kind": info.kind,
        "name": info.name,
        "backend": info.backend,
    }


def amprec(prefer: str | None = None) -> str:
    """混合精度策略：NPU 用 bfloat16（910B 对 bf16 支持最好），CUDA 用 float16。"""
    return "bf16" if resolve(prefer).kind == "npu" else "fp16"
