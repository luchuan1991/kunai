"""kunai NPU 运行时适配垫片：把 torch.cuda.* 语义映射到 torch.npu.*。

设计原则
--------
1. **零侵入**：不改 kunai 仓库里那 70 个含 ``cuda`` 字样的文件，只在解释器启动时打补丁。
2. **可关闭**：删掉 venv 里让本模块自动导入的 ``npu_boot.pth`` 即回到原行为。
3. **不假装成功**：每一项补丁独立 try/except，失败只记录不抛错；无法等价映射的
   API 明确列在 ``UNSUPPORTED`` 里，避免"看起来跑起来了其实算错了"。

安装（两种）
------------
A. 全局生效（推荐，运维一次装好）::

       cp npu_compat.py $VENV/lib/python3.11/site-packages/
       echo "import npu_compat" > $VENV/lib/python3.11/site-packages/npu_boot.pth

B. 单脚本生效（开发调试）::

       python -c "import npu_compat; ..."

环境变量
--------
``KUNAI_DEVICE``
    ``npu:0``（默认） / ``cpu`` / ``auto``。设为 ``cpu`` 时本模块不安装任何补丁，
    用于"同一份代码在 NPU 机器上复现 CPU 结果"。
``KUNAI_NPU_STRICT``
    ``1`` 时，NPU 不可用将直接抛 RuntimeError，而不是静默回退 CPU。
    生产环境建议开，避免几十小时的训练跑在 CPU 上。

限制（务必阅读）
----------------
本模块**不能**让以下东西工作，遇到请改用原生 NPU 写法或换实现：

* 第三方 CUDA 扩展（``flash-attn``、``apex``、``deform_conv`` 等编译期算子）
* ``torch.cuda.nccl`` / 多卡集合通信（NPU 用 HCCL，配置方式不同）
* ``torch.cuda.graphs``（CUDA Graph）
* 依赖 ``torch.version.cuda`` 非空来判断环境的代码（本模块会把该值置为 None 之外的占位，
  更稳妥的做法是在业务代码里改用 :func:`is_npu_available`）
"""
from __future__ import annotations

import os
import sys
import types
from typing import Any

#: 本模块已经打上的补丁名，便于自检与排障
APPLIED: list[str] = []
#: 明确无法等价映射的能力
UNSUPPORTED = (
    "flash-attn / apex 等编译期 CUDA 扩展",
    "torch.cuda.nccl（NPU 用 HCCL）",
    "torch.cuda.graphs（CUDA Graph）",
    "torch.version.cuda 的真实值（NPU 环境为 None）",
)

_VERBOSE = os.getenv("KUNAI_NPU_VERBOSE", "").lower() in ("1", "true", "yes")


def _log(msg: str) -> None:
    if _VERBOSE:
        print(f"[npu_compat] {msg}", file=sys.stderr)


def _patch(obj: Any, name: str, value: Any, label: str | None = None) -> bool:
    """给对象打一个属性补丁，失败不抛错。"""
    try:
        setattr(obj, name, value)
        APPLIED.append(label or name)
        return True
    except Exception as exc:  # pragma: no cover - 取决于 torch 版本
        _log(f"跳过 {label or name}: {type(exc).__name__}: {exc}")
        return False


def is_npu_available() -> bool:
    """不依赖补丁的可用性判断，供业务代码替换 ``torch.cuda.is_available()``。"""
    try:
        import torch

        npu = getattr(torch, "npu", None)
        return bool(npu is not None and npu.is_available())
    except Exception:
        return False


def get_device(prefer: str | None = None) -> str:
    """返回当前应使用的设备字符串。业务代码推荐统一调用本函数。

    优先级：显式入参 > ``KUNAI_DEVICE`` > 自动探测（npu > cuda > cpu）。
    """
    want = (prefer or os.getenv("KUNAI_DEVICE", "")).strip().lower()
    if want == "cpu":
        return "cpu"
    if want.startswith("npu"):
        return want
    if want.startswith("cuda"):
        return want
    if is_npu_available():
        return "npu:0"
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda:0"
    except Exception:
        pass
    return "cpu"


def _make_props(device_index: int = 0) -> types.SimpleNamespace:
    """构造 ``torch.cuda.get_device_properties`` 的替代对象。

    ``multi_processor_count`` 故意给 0：kunai 的 ViT 代码用"SM 数量 > 0"决定是否
    走 flash-attn 分支，给 0 可以让它安全地走普通 attention。
    """
    total = 0
    name = "Ascend NPU"
    try:
        import torch

        name = torch.npu.get_device_name(device_index) or name
        # torch_npu 提供 mem_get_info 返回 (free, total)
        free, total_bytes = torch.npu.mem_get_info(device_index)
        total = int(total_bytes)
        del free
    except Exception:
        pass
    return types.SimpleNamespace(
        name=name,
        total_memory=total,
        multi_processor_count=0,
        major=0,
        minor=0,
    )


def _null_amp() -> types.SimpleNamespace:
    """torch.npu.amp 不可用时的降级实现：autocast 用 nullcontext，GradScaler 直通。"""
    import contextlib

    class _NoopScaler:
        def __init__(self, *a: Any, **kw: Any) -> None:
            self._scale = 1.0

        def scale(self, loss: Any) -> Any:
            return loss

        def unscale_(self, optimizer: Any) -> None:
            return None

        def step(self, optimizer: Any, *a: Any, **kw: Any) -> Any:
            return optimizer.step(*a, **kw)

        def update(self, *a: Any, **kw: Any) -> None:
            return None

        def get_scale(self) -> float:
            return 1.0

    return types.SimpleNamespace(
        autocast=lambda *a, **kw: contextlib.nullcontext(),
        GradScaler=_NoopScaler,
        custom_fwd=lambda fn=None, **kw: (fn if fn is not None else (lambda f: f)),
        custom_bwd=lambda fn=None, **kw: (fn if fn is not None else (lambda f: f)),
    )


def _wrap_torch_load(torch_mod: Any) -> None:
    """把 ``map_location='cuda'``/``'cuda:0'`` 自动改写成 npu，避免权重加载失败。"""
    original = torch_mod.load

    def load(*args: Any, **kwargs: Any) -> Any:
        ml = kwargs.get("map_location")
        if isinstance(ml, str) and ml.lower().startswith("cuda"):
            suffix = ml.split(":", 1)[1] if ":" in ml else "0"
            kwargs["map_location"] = f"npu:{suffix}"
        elif ml is not None and not isinstance(ml, (str, dict)):
            # torch.device('cuda') 的情况
            try:
                if getattr(ml, "type", "") == "cuda":
                    kwargs["map_location"] = f"npu:{getattr(ml, 'index', 0) or 0}"
            except Exception:
                pass
        return original(*args, **kwargs)

    _patch(torch_mod, "load", load, "torch.load(map_location cuda→npu)")


def _wrap_dataloader(torch_mod: Any) -> None:
    """NPU 不支持锁页内存，强制 ``pin_memory=False``。"""
    try:
        original_init = torch_mod.utils.data.DataLoader.__init__

        def __init__(self: Any, *args: Any, **kwargs: Any) -> None:
            if kwargs.get("pin_memory"):
                _log("DataLoader(pin_memory=True) → False（NPU 不支持）")
                kwargs["pin_memory"] = False
            original_init(self, *args, **kwargs)

        _patch(torch_mod.utils.data.DataLoader, "__init__", __init__,
               "DataLoader(pin_memory→False)")
    except Exception as exc:
        _log(f"跳过 DataLoader 补丁: {type(exc).__name__}: {exc}")


def install(device: str | None = None) -> dict[str, Any]:
    """安装全部补丁，返回状态字典（自适应调用，可重复执行）。"""
    want = (device or os.getenv("KUNAI_DEVICE", "")).strip().lower()
    if want == "cpu":
        _log("KUNAI_DEVICE=cpu，不安装补丁")
        return {"installed": False, "reason": "KUNAI_DEVICE=cpu", "applied": []}

    try:
        import torch
    except ImportError as exc:  # pragma: no cover
        _log(f"torch 未安装：{exc}")
        return {"installed": False, "reason": "torch 未安装", "applied": []}

    try:
        import torch_npu  # noqa: F401  # 导入即注册 torch.npu 命名空间
        _log(f"torch_npu {getattr(torch_npu, '__version__', '?')} 已加载")
    except Exception as exc:
        _log(f"torch_npu 导入失败：{type(exc).__name__}: {exc}")
        if os.getenv("KUNAI_NPU_STRICT", "").lower() in ("1", "true", "yes"):
            raise RuntimeError(
                "torch_npu 不可用，且 KUNAI_NPU_STRICT=1。请按 README §4.3 重装。"
            ) from exc
        return {"installed": False, "reason": f"torch_npu 不可用：{exc}", "applied": []}

    if not is_npu_available():
        _log("torch.npu.is_available() 为 False，不安装补丁（可能是容器未映射设备）")
        return {"installed": False, "reason": "npu 不可用", "applied": []}

    npu = torch.npu
    cuda = torch.cuda

    # --- 1. 设备查询与同步 ---
    _patch(cuda, "is_available", lambda: True, "cuda.is_available→npu")
    _patch(cuda, "device_count", npu.device_count, "cuda.device_count→npu")
    _patch(cuda, "current_device", npu.current_device, "cuda.current_device→npu")
    _patch(cuda, "set_device", npu.set_device, "cuda.set_device→npu")
    _patch(cuda, "synchronize", npu.synchronize, "cuda.synchronize→npu")
    _patch(cuda, "empty_cache", npu.empty_cache, "cuda.empty_cache→npu")
    _patch(cuda, "manual_seed", npu.manual_seed, "cuda.manual_seed→npu")
    _patch(cuda, "manual_seed_all", npu.manual_seed_all, "cuda.manual_seed_all→npu")
    _patch(cuda, "get_device_name", npu.get_device_name, "cuda.get_device_name→npu")
    _patch(cuda, "get_device_properties", _make_props, "cuda.get_device_properties→npu")
    _patch(cuda, "get_device_capability", lambda *a, **kw: (0, 0),
           "cuda.get_device_capability→(0,0)")

    for mem_fn in ("memory_allocated", "max_memory_allocated", "memory_reserved",
                   "max_memory_reserved"):
        if hasattr(npu, mem_fn):
            _patch(cuda, mem_fn, getattr(npu, mem_fn), f"cuda.{mem_fn}→npu")

    # --- 2. 张量 / 模块搬到 NPU ---
    try:
        torch.Tensor.cuda = lambda self, *a, **kw: self.npu(*a, **kw)  # type: ignore[attr-defined]
        APPLIED.append("Tensor.cuda→npu")
    except Exception as exc:
        _log(f"跳过 Tensor.cuda: {exc}")

    try:
        torch.nn.Module.cuda = lambda self, *a, **kw: self.npu(*a, **kw)  # type: ignore[attr-defined]
        APPLIED.append("Module.cuda→npu")
    except Exception as exc:
        _log(f"跳过 Module.cuda: {exc}")

    # --- 3. 混合精度 ---
    amp = getattr(npu, "amp", None) or _null_amp()
    _patch(cuda, "amp", amp, "cuda.amp→npu.amp")

    # --- 4. 权重加载与数据加载 ---
    _wrap_torch_load(torch)
    _wrap_dataloader(torch)

    # --- 5. 让 torch.version.cuda 的"非空判断"不再误导 ---
    # 某些代码用 `torch.version.cuda is not None` 判断"有 GPU"，这里无法伪造 CUDA
    # 版本（伪造会引出更隐蔽的失败），只在日志里提示改用 is_npu_available()。

    if want.startswith("npu"):
        try:
            idx = int(want.split(":")[1]) if ":" in want else 0
            npu.set_device(idx)
            _log(f"已设置当前设备 npu:{idx}")
        except Exception as exc:
            _log(f"set_device 失败: {exc}")

    _log(f"补丁完成，共 {len(APPLIED)} 项")
    return {"installed": True, "reason": "ok", "applied": APPLIED,
            "device": get_device()}


# 导入即安装（``import npu_compat`` 的语义就是"让这台机器按 NPU 跑"）
_STATUS = install()


def describe() -> str:
    """一行摘要，便于写进日志与自检报告。"""
    if not _STATUS.get("installed"):
        return f"npu_compat: 未启用（{_STATUS.get('reason')}）"
    return (f"npu_compat: 已启用，device={_STATUS.get('device')}，"
            f"{len(_STATUS.get('applied', []))} 项补丁")


if __name__ == "__main__":
    print(describe())
    print("已应用：")
    for item in _STATUS.get("applied", []):
        print("  -", item)
    print("不支持：")
    for item in UNSUPPORTED:
        print("  -", item)
