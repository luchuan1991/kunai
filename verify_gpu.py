#!/usr/bin/env python3
"""kunai-gpu 六线自检（NVIDIA CUDA / RTX 4090 版）。

与 verify_npu.py 的分工
-----------------------
``verify_npu.py``  昇腾 NPU：torch_npu + CANN + npu-smi
``verify_gpu.py``  NVIDIA CUDA：torch.cuda + nvidia-smi
两者共用同一套六线判定逻辑（``LINES`` / ``check_lines``），差异只在硬件层。
在 4090 上**不要**跑 verify_npu.py，它会把「没有 torch_npu」判成 FAIL。

用法::

    python verify_gpu.py                 # 全量检查
    python verify_gpu.py --offline       # 跳过 LLM/Neo4j 外部服务探测
    KUNAI_HOME=/home/kun/kunai python verify_gpu.py

输出约定与 npu 版一致：``OK`` 可运行 / ``SKIP`` 外部服务未启动（不算失败）/
``FAIL`` 需处理。退出码存在 FAIL 时返回 1，可直接用于部署门禁。
"""
from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import time
from pathlib import Path

import verify_npu as base  # 复用六线判定逻辑，避免两份维护

EXPECT_CUDA = "11.8"   # README §4.3：全部方案在 torch 2.7.1+cu118 下验证
EXPECT_CAP = "8.9"     # Ada / sm_89（4090 系列）


def check_system() -> None:
    arch = platform.machine()
    base._row(base.OK, "系统/架构", f"{platform.system()} {platform.release()} {arch}")
    if platform.system() != "Linux":
        base._row(base.WARN, "运行平台", "非 Linux：CUDA 训练可在 Windows 跑，但生产建议 Linux")


def check_nvidia_smi() -> tuple[bool, int]:
    """读卡型 / 显存 / 驱动 / 算力等级。返回 (是否健康, 显存 MiB)。"""
    smi = shutil.which("nvidia-smi")
    if not smi:
        base._row(base.FAIL, "NVIDIA 驱动", "未找到 nvidia-smi（驱动未装或不在 PATH）")
        return False, 0
    try:
        out = subprocess.run(
            [smi, "--query-gpu=name,memory.total,driver_version,compute_cap",
             "--format=csv,noheader"],
            capture_output=True, text=True, timeout=25,
        ).stdout.strip()
        first = out.splitlines()[0] if out else ""
        parts = [p.strip() for p in first.split(",")]
        name = parts[0] if parts else "?"
        mem_mib = int(parts[1].split()[0]) if len(parts) > 1 and parts[1].split() else 0
        drv = parts[2] if len(parts) > 2 else "?"
        cap = parts[3] if len(parts) > 3 else "?"
        n_gpu = len(out.splitlines())

        base._row(base.OK, "GPU 设备",
                  f"{n_gpu} 卡 | {name} | {mem_mib/1024:.1f} GB | 驱动 {drv} | sm_{cap}")
        if cap and cap != EXPECT_CAP:
            base._row(base.WARN, "算力等级", f"sm_{cap} 非 {EXPECT_CAP}，cu118 wheel 可能缺该架构 kernel")
        # 48G 不是原厂配置：4090 官方规格为 24G，48G 属第三方改板卡
        if mem_mib >= 48000 and "4090" in name:
            base._row(base.WARN, "改装卡提示",
                      "48G 为第三方改板（官方 24G）：散热/供电余量小，长跑需盯温度，"
                      "且消费卡无 ECC")
        return True, mem_mib
    except Exception as exc:
        base._row(base.FAIL, "GPU 设备", f"nvidia-smi 执行失败：{type(exc).__name__}")
        return False, 0


def check_torch_cuda() -> bool:
    try:
        import torch
    except Exception as exc:
        base._row(base.FAIL, "torch", f"导入失败：{type(exc).__name__}: {exc}")
        return False
    ver, cuda = torch.__version__, torch.version.cuda
    status = base.OK if (cuda or "").startswith(EXPECT_CUDA) else base.WARN
    base._row(status, "torch / CUDA", f"{ver} / cu{cuda}"
              + ("" if status == base.OK else f"（建议 cu{EXPECT_CUDA}，见 README §4.3）"))
    return True


def check_cuda_ready(mem_mib: int) -> bool:
    try:
        import torch

        if not torch.cuda.is_available():
            base._row(base.FAIL, "CUDA 可用", "torch.cuda.is_available()=False（查驱动与 wheel 匹配）")
            return False
        cnt = torch.cuda.device_count()
        free, total = torch.cuda.mem_get_info(0)
        base._row(base.OK, "CUDA 可用",
                  f"True，{cnt} 卡；cuda:0 空闲 {free/2**30:.1f}/{total/2**30:.1f} GB")
        return True
    except Exception as exc:
        base._row(base.FAIL, "CUDA 可用", f"{type(exc).__name__}: {exc}")
        return False


def check_cuda_compute() -> bool:
    """真跑一次 matmul + 反向，确认 kernel 能落地且有梯度。"""
    try:
        import torch

        dev = "cuda:0"
        torch.backends.cuda.matmul.allow_tf32 = True  # 4090 上 TF32 提速明显
        a = torch.randn(1024, 1024, device=dev)
        b = torch.randn(1024, 1024, device=dev, requires_grad=True)
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        (a @ b).sum().backward()
        torch.cuda.synchronize()
        ms = (time.perf_counter() - t0) * 1000
        grad_ok = b.grad is not None and bool(torch.isfinite(b.grad).all())
        tflops = (2 * 1024**3) / (ms / 1000) / 1e12
        base._row(base.OK if grad_ok else base.FAIL, "CUDA 计算",
                  f"1024³ matmul+反向 {ms:.0f} ms（≈{tflops:.1f} TFLOPS），"
                  f"梯度{'正常' if grad_ok else '异常'}")
        return grad_ok
    except Exception as exc:
        base._row(base.FAIL, "CUDA 计算", f"{type(exc).__name__}: {exc}")
        return False


def check_vram_budget(mem_mib: int) -> None:
    """按 48G 给出模型规模的可承载判断，避免上线后 OOM。"""
    gb = mem_mib / 1024
    if gb <= 0:
        return
    if gb >= 44:
        note = "可跑 Qwen2.5-14B FP16 推理（权重 29G + KV 约 10G），32B 需 4bit 量化"
    elif gb >= 22:
        note = "可跑 7B FP16 推理，14B 需 4bit 量化"
    else:
        note = "仅适合 7B 级及以下的 4bit 推理与影像任务"
    base._row(base.OK, "显存预算", f"{gb:.0f} GB → {note}")


def main() -> int:
    ap = argparse.ArgumentParser(description="kunai-gpu 六线自检")
    ap.add_argument("--offline", action="store_true", help="跳过外部服务探测")
    args = ap.parse_args()

    root = base._repo_root()
    print(f"kunai-gpu 自检  {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"仓库：{root}")
    print("=" * 78)

    check_system()
    smi_ok, mem_mib = check_nvidia_smi()
    has_torch = check_torch_cuda()
    if has_torch:
        if check_cuda_ready(mem_mib):
            check_cuda_compute()
            check_vram_budget(mem_mib)
        else:
            base._row(base.SKIP, "CUDA 计算", "设备不可用，跳过")
    else:
        base._row(base.SKIP, "CUDA 可用", "torch 未就绪，跳过")
        base._row(base.SKIP, "CUDA 计算", "torch 未就绪，跳过")

    base.check_lines(root, args.offline)

    print("=" * 78)
    res = base.results
    fail = sum(1 for s, _, _ in res if s == base.FAIL)
    warn = sum(1 for s, _, _ in res if s == base.WARN)
    skip = sum(1 for s, _, _ in res if s == base.SKIP)
    ok = sum(1 for s, _, _ in res if s == base.OK)
    lines_ok = sum(1 for s, n, _ in res
                   if n.startswith(("统计", "机器", "深度", "大模型", "知识", "智能"))
                   and s in (base.OK, base.SKIP))
    print(f"结论：{lines_ok}/6 条能力线可运行（OK {ok} / SKIP {skip} / WARN {warn} / FAIL {fail}）")
    if fail:
        print("存在 FAIL，按 README §8 逐项处理后重跑。")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
