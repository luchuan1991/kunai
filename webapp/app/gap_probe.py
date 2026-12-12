"""子进程探测小工具：只导入 torch（+torch_npu），**不导入 kunai_std**。

为什么不直接在 ``_probe`` 里写多行 ``-c`` 代码
------------------------------------------
跨平台传多行字符串给 ``python -c`` 很容易被转义吃掉（反斜杠 → 换行符丢失），
写成文件最稳；而且这个文件本身可以被测试直接调用，不必起子进程。
"""
from __future__ import annotations

import importlib.util


def device_kind() -> str:
    """npu → cuda → cpu。与 ``kunai_std.core.device.resolve`` 的 auto 顺序一致。"""
    import torch

    if importlib.util.find_spec("torch_npu") is not None:
        try:
            import torch_npu  # noqa: F401

            if torch.npu.is_available():
                return "npu"
        except Exception:
            pass
    return "cuda" if torch.cuda.is_available() else "cpu"


def torch_version() -> str:
    import torch

    return torch.__version__


if __name__ == "__main__":
    print(device_kind())
