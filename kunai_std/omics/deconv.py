"""G6 组学反卷积：从 bulk 推细胞组成（「贵数据 → 便宜数据」的映射）。

对应通用问题 Q06
----------------
bulk 表达矩阵（或 H&E）→ 细胞组成/空间表达，与金标准 PCC ≥0.7，且跨平台不崩。

三条实现路线（按性价比排序，全部内置）
----------------------------------
1. ``nnls``：非负最小二乘，最稳的基线，几乎不会崩；
2. ``poisson``：把 bulk 计数当泊松观测做 IRLS 重加权，比 NNLS 更贴测序数据的噪声结构；
3. ``softmax``：torch 里对每个样本学一组单纯形上的比例（DECODE 的最小可复现版），
   带 L2 约束，样本间可共享签名矩阵。

真实数据用法：``--data bulk.csv --signature signature.csv``（基因 × 细胞类型）。
演示数据自带真值，因此能直接报 PCC —— 换成真实数据时，金标准只能来自
scRNA-seq 或流式，这一步是整条线的主要瓶颈（不是算力）。

命令
----
    kunai-std omics deconv --demo
    kunai-std omics deconv --data bulk.csv --signature sig.csv
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from ..core.config import RunContext
from ..core.gaputil import pcc, require_torch, seed_all
from ..core.gaputil import progress
from ..core.result import Result


@dataclass
class DeconvConfig:
    method: str = "all"        # all | nnls | poisson | softmax
    irls_iters: int = 6
    softmax_steps: int = 300
    lr: float = 0.05
    l2: float = 1e-3
    seed: int = 42
    device: str = "auto"


def _nnls_fit(bulk: np.ndarray, sig: np.ndarray) -> np.ndarray:
    """逐样本 NNLS。``bulk``: n×g，``sig``: g×k。返回 n×k。"""
    out = []
    for row in bulk:
        w, _ = nnls(sig, row)
        s = w.sum()
        out.append(w / s if s > 0 else w)
    return np.array(out)


def _poisson_irls(bulk: np.ndarray, sig: np.ndarray, iters: int = 6) -> np.ndarray:
    """泊松似然的 IRLS：以当前拟合值为方差做加权 NNLS（近似负二项的前一步）。"""
    est = _nnls_fit(bulk, sig)
    for _ in range(iters):
        new = []
        for row, f in zip(bulk, est):
            mu = sig @ f
            wgt = 1.0 / np.sqrt(np.clip(mu, 1e-3, None))  # 方差 ∝ 均值
            w, _ = nnls(sig * wgt[:, None], row * wgt)
            s = w.sum()
            new.append(w / s if s > 0 else w)
        est = np.array(new)
    return est


def _softmax_fit(bulk: np.ndarray, sig: np.ndarray, steps: int, lr: float, l2: float,
                 seed: int, device: str = "auto") -> np.ndarray:
    """单样本比例 = softmax(θ)，最小化泊松 NLL（DECODE 的最小实现）。"""
    require_torch("omics deconv --method softmax")
    import torch

    from ..core.nputil import device as np_device

    seed_all(seed)
    dev = np_device(device)
    S = torch.from_numpy(sig.astype(np.float32)).to(dev)
    B = torch.from_numpy(bulk.astype(np.float32)).to(dev)
    theta = torch.zeros(len(bulk), sig.shape[1], requires_grad=True, device=dev)
    opt = torch.optim.Adam([theta], lr=lr)
    for _ in range(steps):
        p = torch.softmax(theta, -1)
        mu = p @ S.T
        loss = (mu - B * torch.log(mu + 1e-6)).mean() + l2 * (p**2).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
    with torch.no_grad():
        return torch.softmax(theta, -1).numpy()


def _report(truth: np.ndarray, est: np.ndarray, mask: np.ndarray | None = None) -> dict:
    """按细胞类型算 PCC，再取平均；同时给整体 RMSE。"""
    t = truth if mask is None else truth[mask]
    e = est if mask is None else est[mask]
    ps = [pcc(t[:, j], e[:, j]) for j in range(t.shape[1])]
    return {"PCC": float(np.nanmean(ps)), "RMSE": float(np.sqrt(((t - e) ** 2).mean())),
            "PCC_min": float(np.nanmin(ps))}


def deconvolve(data: str | Path | None = None, signature: str | Path | None = None,
               cfg: DeconvConfig | None = None, run: RunContext | None = None,
               demo: bool = False) -> Result:
    cfg = cfg or DeconvConfig()
    seed_all(cfg.seed)
    res = Result.create("G6 bulk 反卷积", run, method=cfg.method)

    from ..core import synth
    from ..core.io import style

    if demo or data is None:
        bulk, frac, sig = synth.bulk_deconv(n_bulk=30, n_genes=200, n_cell=5, seed=cfg.seed)
        truth = frac
        gene_names = [f"G{i}" for i in range(sig.shape[0])]
        cell_names = ["T", "B", "NK", "Mono", "Fib"]
        res.add_text("演示数据：bulk = 签名矩阵 × 真值比例 + 泊松噪声（含平台增益模拟）")
        # 平台效应：后半样本整体乘一个增益，模拟跨平台/跨批次
        half = len(bulk) // 2
        bulk = bulk.copy()
        bulk[half:] *= 1.35
    else:
        bdf = pd.read_csv(data, index_col=0)
        sdf = pd.read_csv(signature, index_col=0)
        genes = bdf.index.intersection(sdf.index)
        bulk = bdf.loc[genes].to_numpy(float).T
        sig = sdf.loc[genes].to_numpy(float)
        truth = None
        gene_names, cell_names = list(genes), list(sdf.columns)

    sig = sig / np.clip(sig.sum(0, keepdims=True), 1e-9, None) * sig.sum(0, keepdims=True).mean()

    results, ests = {}, {}
    progress(f"反卷积：{len(bulk)} 个样本 × {sig.shape[1]} 类细胞")
    todo = ["nnls", "poisson", "softmax"] if cfg.method == "all" else [cfg.method]
    if "nnls" in todo:
        ests["nnls"] = _nnls_fit(bulk, sig)
    if "poisson" in todo:
        ests["poisson"] = _poisson_irls(bulk, sig, cfg.irls_iters)
    if "softmax" in todo:
        # 演示规模下 softmax 分支按样本循环，避免显存/时间随批量膨胀
        ests["softmax"] = _softmax_fit(bulk, sig, cfg.softmax_steps, cfg.lr, cfg.l2,
                                       cfg.seed, cfg.device)

    rows = []
    for name, est in ests.items():
        if truth is not None:
            m = _report(truth, est)
            rows.append({"方法": name, "PCC": round(m["PCC"], 3),
                         "最差细胞类型 PCC": round(m["PCC_min"], 3),
                         "RMSE": round(m["RMSE"], 4)})
            # 跨平台（后半样本）单独看
            half = len(bulk) // 2
            mask = np.zeros(len(bulk), bool)
            mask[half:] = True
            m2 = _report(truth, est, mask)
            rows[-1]["跨平台 PCC"] = round(m2["PCC"], 3)
        else:
            rows.append({"方法": name, "PCC": np.nan, "最差细胞类型 PCC": np.nan, "RMSE": np.nan})
    table = pd.DataFrame(rows)
    res.add_table("反卷积对照", table)

    best = max(ests, key=lambda k: table.loc[table["方法"] == k, "PCC"].iloc[0]
               if truth is not None else 0)
    if truth is not None:
        m = _report(truth, ests[best])
        res.add_metric("最佳方法", best)
        res.add_metric("PCC", round(m["PCC"], 3))
        res.add_metric("RMSE", round(m["RMSE"], 4))
        half = len(bulk) // 2
        mask = np.zeros(len(bulk), bool)
        mask[half:] = True
        res.add_metric("跨平台PCC", round(_report(truth, ests[best], mask)["PCC"], 3))
        if m["PCC"] < 0.7:
            res.warn("PCC <0.7：签名矩阵与 bulk 的基因交集/归一化是首要排查点，不是换模型")
        try:
            import matplotlib.pyplot as plt

            style()
            fig, ax = plt.subplots(figsize=(3.6, 3.4))
            ax.scatter(truth.ravel(), ests[best].ravel(), s=6, alpha=0.6)
            ax.plot([0, 1], [0, 1], "k--", lw=0.8)
            ax.set_xlabel("真值比例")
            ax.set_ylabel(f"估计（{best}）")
            ax.set_title(f"PCC={m['PCC']:.3f}")
            res.add_figure(fig, "truth_vs_est")
        except Exception as exc:
            res.warn(f"散点图未生成：{type(exc).__name__}")

    out = pd.DataFrame(ests[best], columns=cell_names)
    res.add_table("细胞比例估计", out.round(4))
    res.add_text("反卷积的瓶颈是金标准（scRNA-seq / 流式），不是算法；"
                 "没有配对金标准就只能报「与已发表签名的一致性」，不能报 PCC。")
    res.save()
    return res
