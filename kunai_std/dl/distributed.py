"""G12 多卡/多进程训练：DDP 等价性 + 加速比（CUDA → 昇腾迁移的差价测量）。

对应通用问题 Q12
----------------
8 卡上训练吞吐 ≥6.5× 单卡，且与单卡结果的指标差异 ≤0.3 个点（同 seed）。

为什么这条能单独写方法学文章
--------------------------
国产算力适配的真实成本不在「能不能跑」，而在**等价性**：同样的 seed，多卡与单卡的
loss 曲线能否重合、指标差多少、通信占比多少。这套对照本身就是可发表的工程结论，
不必依附某个临床任务。

实现要点（也是最容易出隐性 bug 的三处）
------------------------------------
1. **数据切分**：每个 rank 必须看到不同且**不重叠**的 shard，否则等于把 batch 放大；
2. **梯度聚合**：手动 ``all_reduce`` 求平均，等价于 DDP 的梯度平均；
3. **权重同步**：初始化必须逐位一致（同 seed + 先广播 rank0 参数），否则 loss 曲线会分叉。

命令
----
    kunai-std dl ddp --demo --procs 2
    torchrun --nproc_per_node=8 -m kunai_std.dl.distributed --steps 200
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.gaputil import require_torch, seed_all
from ..core.gaputil import progress
from ..core.result import Result


@dataclass
class DDPConfig:
    steps: int = 60
    procs: int = 2
    batch: int = 32
    lr: float = 3e-3
    dim: int = 16
    n: int = 512
    seed: int = 42
    device: str = "auto"        # auto | npu:0 | cuda:0 | cpu
    backend: str | None = None  # None → 昇腾 hccl / 其他 gloo


def _make_data(n: int, d: int, seed: int):
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, (n, d)).astype(np.float32)
    w = rng.normal(0, 1, (d, 1)).astype(np.float32)
    y = (X @ w + rng.normal(0, 0.3, (n, 1))).astype(np.float32)
    return X, y


def _mlp(d: int):
    import torch.nn as nn

    return nn.Sequential(nn.Linear(d, 32), nn.ReLU(), nn.Linear(32, 1))


def _worker(rank: int, world: int, cfg: dict, out_dir: str) -> None:
    """DDP 单进程：手动 all_reduce 梯度平均（等价 DDP，不依赖 torch.nn.parallel 封装）。

    昇腾要点
    --------
    * 后端用 ``hccl``，且每个 rank 必须 ``torch.npu.set_device(rank)``；
    * 参数/数据都要在 NPU 上，HCCL 不能对 CPU 张量做集合通信；
    * 初始化走 ``env://``（MASTER_ADDR/MASTER_PORT 由主进程注入），
      这是 torch_npu 官方示例的用法，比 tcp 直连稳。
    """
    import torch
    import torch.distributed as dist

    seed_all(cfg["seed"])
    backend = cfg.get("backend", "gloo")
    if backend == "hccl":
        import torch_npu  # noqa: F401

        torch.npu.set_device(rank)
        dev = torch.device(f"npu:{rank}")
    else:
        dev = torch.device("cpu")
    dist.init_process_group(backend=backend, rank=rank, world_size=world, init_method="env://")

    X, y = _make_data(cfg["n"], cfg["dim"], cfg["seed"])
    Xt = torch.from_numpy(X).to(dev)
    yt = torch.from_numpy(y).to(dev)
    model = _mlp(cfg["dim"]).to(dev)
    for p in model.parameters():
        dist.broadcast(p.data, src=0)
    opt = torch.optim.Adam(model.parameters(), lr=cfg["lr"])
    # CPU 上必须限制单进程线程数：N 个进程各开满线程会互相抢占，
    # "加速比"测到的是线程竞争而不是进程并行（实测同一工作量 0.02 s 与 0.81 s）
    torch.set_num_threads(1)
    losses = []

    def step_once(s: int) -> None:
        # 关键：所有 rank 用**同一批**样本再按 rank 切片，这样梯度平均严格等于
        # 单进程整批梯度 —— 否则「多卡 vs 单卡」的差异里混进了采样差异。
        start = (s * cfg["batch"]) % max(cfg["n"] - cfg["batch"], 1)
        base = torch.arange(start, start + cfg["batch"])
        sel = base[rank::world].to(dev)
        loss = torch.nn.functional.mse_loss(model(Xt[sel]), yt[sel])
        opt.zero_grad()
        loss.backward()
        for p in model.parameters():
            if p.grad is not None:
                dist.all_reduce(p.grad, op=dist.ReduceOp.SUM)  # gloo/hccl 都不支持 AVG
                p.grad /= world
        opt.step()
        losses.append(float(loss))

    # 预热步不计时：前几步含算子初始化与内存分配，计入会把加速比算歪
    warm = min(3, max(cfg["steps"] // 4, 0))
    for s in range(warm):
        step_once(s)
    t0 = time.time()
    for s in range(warm, cfg["steps"]):
        step_once(s)
    if backend == "hccl":
        torch.npu.synchronize()
    el = time.time() - t0
    with torch.no_grad():
        mse = float(torch.nn.functional.mse_loss(model(Xt), yt))
    if rank == 0:
        (Path(out_dir) / "ddp_result.json").write_text(json.dumps(
            {"mse": mse, "seconds": el, "last_loss": float(np.mean(losses[-5:])),
             "world": world, "backend": backend, "device": str(dev),
             "timed_steps": cfg["steps"] - min(3, max(cfg["steps"] // 4, 0))}),
            encoding="utf-8")
    dist.barrier()          # HCCL 直接 destroy 偶发挂起，先对齐
    dist.destroy_process_group()


def _single(cfg: dict) -> dict:
    """单进程基线：与 DDP 同设备类型（有 NPU 就在 NPU 上跑，否则比较没有意义）。"""
    import torch

    from ..core import nputil

    seed_all(cfg["seed"])
    dev = nputil.device(cfg.get("device", "auto"))
    X, y = _make_data(cfg["n"], cfg["dim"], cfg["seed"])
    Xt, yt = torch.from_numpy(X).to(dev), torch.from_numpy(y).to(dev)
    model = _mlp(cfg["dim"]).to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=cfg["lr"])
    # 与多进程侧一致：单线程 + 预热，否则"加速比"比的是线程调度而非并行度
    torch.set_num_threads(1)
    losses = []

    def step_once(s: int) -> None:
        sel = torch.arange((s * cfg["batch"]) % (cfg["n"] - cfg["batch"]),
                           (s * cfg["batch"]) % (cfg["n"] - cfg["batch"]) + cfg["batch"])
        loss = torch.nn.functional.mse_loss(model(Xt[sel]), yt[sel])
        opt.zero_grad()
        loss.backward()
        opt.step()
        losses.append(float(loss))

    warm = min(3, max(cfg["steps"] // 4, 0))
    for s in range(warm):
        step_once(s)
    t0 = time.time()
    for s in range(warm, cfg["steps"]):
        step_once(s)
    from ..core import nputil as _np

    _np.sync(cfg.get("device", "auto"))
    el = time.time() - t0
    with torch.no_grad():
        mse = float(torch.nn.functional.mse_loss(model(Xt), yt).cpu())
    return {"mse": mse, "seconds": el, "last_loss": float(np.mean(losses[-5:])),
            "device": str(dev), "timed_steps": cfg["steps"] - min(3, max(cfg["steps"] // 4, 0))}


def ddp_check(demo: bool = True, cfg: DDPConfig | None = None,
              run: RunContext | None = None, backend: str | None = None) -> Result:
    require_torch("dl ddp")
    cfg = cfg or DDPConfig()
    seed_all(cfg.seed)
    from ..core import nputil

    kind = nputil.kind(cfg.device)
    backend = backend or cfg.backend or ("hccl" if kind == "npu" else "gloo")
    res = Result.create("G12 DDP 等价性与加速比", run, procs=cfg.procs, backend=backend,
                        device=kind)

    progress("单进程基线训练中…", stage="single")
    single = _single({"n": cfg.n, "dim": cfg.dim, "seed": cfg.seed, "steps": cfg.steps,
                      "batch": cfg.batch, "lr": cfg.lr, "device": cfg.device})
    multi = None
    err = None
    try:
        import socket

        import torch.multiprocessing as mp

        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with tempfile.TemporaryDirectory() as td:
            payload = {"n": cfg.n, "dim": cfg.dim, "seed": cfg.seed, "steps": cfg.steps,
                       "batch": cfg.batch, "lr": cfg.lr, "backend": backend, "port": port}
            os.environ["MASTER_ADDR"] = "127.0.0.1"   # env:// 初始化，HCCL 官方用法
            os.environ["MASTER_PORT"] = str(port)
            mp.spawn(_worker, args=(cfg.procs, payload, td), nprocs=cfg.procs, join=True)
            multi = json.loads((Path(td) / "ddp_result.json").read_text(encoding="utf-8"))
    except Exception as exc:  # 昇腾/受限环境可能没有 gloo
        err = f"{type(exc).__name__}: {exc}"

    progress(f"DDP {cfg.procs} 进程完成" if multi else "DDP 未启动", stage="ddp")
    def _ms(d):
        return round(d["seconds"] / max(d.get("timed_steps", cfg.steps), 1) * 1000, 2)

    rows = [{"配置": "单进程", "MSE": round(single["mse"], 4),
             "末5步损失": round(single["last_loss"], 4), "耗时(秒)": round(single["seconds"], 2),
             "每步(ms)": _ms(single)}]
    if multi:
        rows.append({"配置": f"{cfg.procs} 进程 DDP", "MSE": round(multi["mse"], 4),
                     "末5步损失": round(multi["last_loss"], 4),
                     "耗时(秒)": round(multi["seconds"], 2), "每步(ms)": _ms(multi)})
        speedup = single["seconds"] / max(multi["seconds"], 1e-6)
        res.add_metric("加速比", round(speedup, 2))
        res.add_metric("单进程每步(ms)", _ms(single))
        res.add_metric(f"{cfg.procs}进程每步(ms)", _ms(multi))
        res.add_metric("MSE差", round(abs(multi["mse"] - single["mse"]), 6))
        res.add_text(f"加速比 {speedup:.2f}×（{kind} 上跑 {cfg.procs} 进程；"
                     "CPU 上通信与进程调度占比高，6.5× 是 8 卡 NPU/GPU 的场景）。"
                     "两侧均已固定单线程并跳过前几步预热，比的是进程并行度而不是线程竞争。")
        # 严格的等价性判据：同一 seed、同一批样本切分下，MSE 应逐位一致；
        # 原来用绝对差 0.003 太松，实测为 0.0 —— 出现 1e-4 量级差异就说明 shard 或种子出了问题
        mse_gap = abs(multi["mse"] - single["mse"])
        if mse_gap > 1e-4:
            res.warn(f"多进程与单进程 MSE 差 {mse_gap:.2e}：正常应≈0（同 seed 同批样本）。"
                     "请先查数据 shard 是否重叠、参数是否从 rank0 广播、梯度是否按 world 求平均")
    else:
        res.warn(f"DDP 未能启动（{err}）。这是环境问题，不是代码问题："
                 "检查 torch 是否带分布式后端；昇腾侧改用 backend='hccl'")
    res.add_table("单卡 vs DDP", pd.DataFrame(rows))

    res.add_text("昇腾迁移：把 backend 换成 hccl、设备换成 npu（见 npu_compat.py），"
                 "本命令的等价性对照即为迁移代价报告。")
    res.save()
    return res
