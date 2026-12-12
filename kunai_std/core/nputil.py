"""昇腾 / CUDA / CPU 三态的训练辅助件（G1–G13 共用）。

为什么单独一层
--------------
`core.device.resolve` 只回答「用哪个设备」，但真正上昇腾还有四件事必须做对，
散在各模块里写就会出现「一个命令能跑、另一个命令崩」：

1. **设当前卡**：``torch.npu.set_device(idx)`` 不调用，多卡机器上会默认落在 0 卡；
2. **算子兼容**：昇腾部分版本不支持 ``Tensor.index_reduce(..., 'amax')`` /
   双精度 ``float64``，遇到就整段报错；
3. **混合精度**：910B 对 bfloat16 支持最好（README §5.3），fp16 有算子会回落；
4. **同步计时**：NPU 是异步执行，不同步就计时失真、HBM 不及时释放。

Linux 上的额外约定
------------------
* 所有路径由 :func:`kunai_std.core.config.load` 给出，**不写相对路径** ——
  在 ``/opt/kunai`` 下跑和在 ``~`` 下跑，结果必须一致；
* 不假设 ``fork``（容器里常被禁），进程池一律显式传参、模块级函数。
"""
from __future__ import annotations

import contextlib
import warnings

from .device import resolve


# ---------------------------------------------------------------------------
# 设备
# ---------------------------------------------------------------------------
def device(prefer: str | None = None):
    """解析设备并**设为当前卡**。返回 ``torch.device``。"""
    import torch

    info = resolve(prefer)
    if info.kind == "npu":
        torch.npu.set_device(info.index)
    elif info.kind == "cuda":
        torch.cuda.set_device(info.index)
    return torch.device(info.spec)


_KIND_CACHE: dict[str, str] = {}


def kind(prefer: str | None = None) -> str:
    """设备类型（带缓存）。

    训练循环里每步调一次 ``resolve`` 会反复走 ``torch.npu.is_available()``，
    在 2000 步的训练里能白花几秒 —— 设备类型在进程生命周期内不会变，缓存是安全的。
    """
    key = (prefer or "auto").lower()
    if key not in _KIND_CACHE:
        _KIND_CACHE[key] = resolve(prefer).kind
    return _KIND_CACHE[key]


def reset_cache() -> None:
    """切换 KUNAI_DEVICE 后显式清缓存（测试用）。"""
    _KIND_CACHE.clear()


def sync(prefer: str | None = None) -> None:
    """计时/落盘前同步一次；NPU 异步执行，不同步会得到虚高的吞吐。"""
    info = resolve(prefer)
    try:
        import torch

        if info.kind == "npu":
            torch.npu.synchronize()
        elif info.kind == "cuda":
            torch.cuda.synchronize()
    except Exception:
        pass


def amp_dtype(prefer: str | None = None):
    """混合精度 dtype：NPU/CUDA 用 bfloat16（910B 首选），CPU 返回 None。"""
    import torch

    k = kind(prefer)
    if k in ("npu", "cuda"):
        return torch.bfloat16
    return None


@contextlib.contextmanager
def autocast(prefer: str | None = None, enabled: bool = True):
    """训练循环的 autocast 上下文。``enabled=False`` 或 CPU 时是空操作。

    用法::

        with autocast(cfg.device, cfg.amp):
            logits = model(x)
        loss = loss_fn(logits.float(), y)   # 损失始终在 fp32 里算
    """
    if not enabled:
        yield
        return
    k = kind(prefer)
    if k == "cpu":
        yield
        return
    import torch

    try:
        with torch.autocast(device_type=k, dtype=amp_dtype(prefer)):
            yield
    except (RuntimeError, TypeError):
        # 老版本 torch_npu 没有 autocast 时会抛，退回 fp32 而不是崩掉整个训练
        yield


def to_device(t, prefer: str | None = None, dtype=None):
    """搬张量/模型，顺便把 float64 压成 float32（NPU 不支持 fp64）。"""
    import torch

    if isinstance(t, torch.Tensor) and t.dtype == torch.float64:
        t = t.float()
    if dtype is not None and isinstance(t, torch.Tensor) and t.is_floating_point():
        t = t.to(dtype)
    return t.to(device(prefer))


# ---------------------------------------------------------------------------
# 算子兼容
# ---------------------------------------------------------------------------
def segment_max(values, index, n: int):
    """按 index 做分段最大值（图级 readout 用）。

    先试 ``index_reduce(amax)``（快），失败则按图循环 `masked max`。
    后者可微、任何后端都能跑 —— 昇腾部分版本的 amax 归约不可用，这条路是必须的兜底。
    """
    import torch

    d = values.size(1)
    fill = torch.finfo(values.dtype).min if values.is_floating_point() else torch.iinfo(values.dtype).min
    out = torch.full((n, d), fill, device=values.device, dtype=values.dtype)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")   # index_reduce 仍是 beta
            return out.index_reduce_(0, index, values, "amax", include_self=True)
    except Exception:
        rows = []
        uniq = torch.unique(index)
        for g in uniq.tolist():
            m = (index == g).unsqueeze(1)
            rows.append(torch.where(m, values, torch.full_like(values, fill)).max(0).values)
        res = torch.full((n, d), fill, device=values.device, dtype=values.dtype)
        res[uniq] = torch.stack(rows)
        return res


def as_float32(array):
    """numpy 侧统一精度：NPU 不吃 float64，入口就压平，免得中途炸。"""
    import numpy as np

    return np.asarray(array, dtype=np.float32)
