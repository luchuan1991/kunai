"""G1 自监督预训练（SimCLR/MoCo-lite）：把「用别人权重」变成「造自己的表征」。

对应通用问题 Q01
----------------
无标注图像池 → 通用表征 → 在 K 个下游少标注任务上超过随机初始化基线。

本实现刻意**不引第三方 SSL 库**（lightning-bolts/solo-learn 都会把依赖拖到不可控），
只保留 Q01 抽象里必需的四件：多裁剪增强、NT-Xent 对比损失、EMA teacher、线性探测评测。
规模按单机 CPU 可验证设计，换成 8 卡时只需放大 ``--epochs/--bs/--backbone``。

命令
----
    kunai-std pretrain ssl --demo
    kunai-std pretrain ssl --data _data/demo/ssl --epochs 100 --bs 256 --size 224
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.gaputil import (
    progress,
    auroc,
    logit_fit,
    logit_predict,
    require_torch,
    seed_all,
    stratified_split,
)
from ..core.result import Result

if TYPE_CHECKING:  # 只给类型注解用；运行期 torch 仍按需导入（require_torch）
    import torch


@dataclass
class SSLConfig:
    size: int = 32
    epochs: int = 6
    steps_per_epoch: int = 8
    batch_size: int = 24
    lr: float = 2e-3
    weight_decay: float = 1e-4
    temperature: float = 0.2
    n_local: int = 2
    ema: float = 0.99
    dim: int = 96
    seed: int = 42
    device: str = "auto"
    amp: bool = False          # NPU/CUDA 上开 bf16（910B 首选）；CPU 上是空操作
    extra: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# 模型
# ---------------------------------------------------------------------------
def _make_encoder(dim: int = 96):
    import torch.nn as nn

    def block(cin, cout):
        return nn.Sequential(
            nn.Conv2d(cin, cout, 3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
        )

    return nn.Sequential(block(3, 32), block(32, 64), block(64, dim),
                         nn.AdaptiveAvgPool2d(1), nn.Flatten())


def _make_head(dim: int, out: int = 64):
    import torch.nn as nn

    return nn.Sequential(nn.Linear(dim, dim), nn.ReLU(inplace=True), nn.Linear(dim, out))


# ---------------------------------------------------------------------------
# 增强：2 全局裁剪 + n 局部裁剪
# ---------------------------------------------------------------------------
def _crop(img, ratio: float, rng: np.random.Generator):
    """img: H×W×C float32 → 随机裁剪并缩放回原尺寸（最近邻，够用且快）。"""
    h, w = img.shape[:2]
    ch, cw = max(8, int(h * ratio)), max(8, int(w * ratio))
    y0 = rng.integers(0, h - ch + 1)
    x0 = rng.integers(0, w - cw + 1)
    patch = img[y0:y0 + ch, x0:x0 + cw]
    # 双线性缩放到原尺寸：用 numpy 索引近似（步长采样），避免引 torch 的插值
    yi = (np.linspace(0, ch - 1, h)).astype(int)
    xi = (np.linspace(0, cw - 1, w)).astype(int)
    out = patch[yi][:, xi]
    if rng.random() < 0.5:
        out = out[:, ::-1]
    out = out * rng.uniform(0.85, 1.15) + rng.uniform(-0.05, 0.05)
    return np.clip(out, 0, 1)


def _two_view_batch(pool: np.ndarray, batch: np.ndarray, cfg: SSLConfig, rng):
    """返回 [B, 2+n_local, C, H, W] 的张量。"""
    import torch

    views = []
    for i in batch:
        im = pool[i]
        crops = [_crop(im, 0.7, rng), _crop(im, 0.7, rng)]
        crops += [_crop(im, 0.4, rng) for _ in range(cfg.n_local)]
        views.append(np.stack(crops))
    arr = np.stack(views).astype(np.float32).transpose(0, 1, 4, 2, 3)
    return torch.from_numpy(arr)


def _nt_xent(z: "torch.Tensor", tau: float):
    """z: [B, V, D]，同一行的不同视图互为正样本。"""
    import torch
    import torch.nn.functional as F

    b, v, d = z.shape
    z = F.normalize(z.reshape(b * v, d), dim=1)
    sim = z @ z.t() / tau
    # 屏蔽自身
    mask = torch.eye(b * v, dtype=torch.bool, device=z.device)
    sim = sim.masked_fill(mask, -1e4)
    # 正样本：同一原图的其他视图
    pos = torch.zeros_like(mask)
    for i in range(b):
        idx = torch.arange(i * v, (i + 1) * v)
        pos[idx[:, None], idx[None, :]] = True
    pos &= ~mask
    log_prob = sim - torch.logsumexp(sim, dim=1, keepdim=True)
    return -(log_prob.masked_fill(~pos, 0).sum(1) / pos.sum(1).clamp(min=1)).mean()


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def ssl_pretrain(data: str | Path | None = None, cfg: SSLConfig | None = None,
                 run: RunContext | None = None, demo: bool = False) -> Result:
    """自监督预训练 + 线性探测。``data`` 目录须含 ``pool/*.npy`` 与 ``labeled/{0,1}/*.npy``。"""
    require_torch("pretrain ssl")
    cfg = cfg or SSLConfig()
    seed_all(cfg.seed)
    res = Result.create("G1 自监督预训练", run, method="SimCLR/MoCo-lite", epochs=cfg.epochs)

    from ..core import synth
    from ..core.io import style

    if demo or data is None:
        from ..core.config import load

        root = load().data_dir / "demo" / "ssl"  # 不能用相对路径：Linux 上 cwd 不固定
        if not (root / "labels.csv").exists():
            info = synth.write_patch_pool(root, n_unlabeled=96, n_labeled=48, size=cfg.size,
                                          seed=cfg.seed)
            res.add_text(f"演示数据已生成：{info}")
        data = root
    data = Path(data)
    pool_files = sorted((data / "pool").glob("*.npy"))
    if not pool_files:
        raise FileNotFoundError(f"{data}/pool 下没有 .npy 图像")
    pool = np.stack([np.load(p) for p in pool_files])
    labels = pd.read_csv(data / "labels.csv")

    import torch
    import torch.nn.functional as F

    from ..core.gaputil import torch_device
    from ..core.nputil import autocast

    device = torch_device(cfg.device)
    enc = _make_encoder(cfg.dim).to(device)
    head = _make_head(cfg.dim).to(device)
    teacher_enc = _make_encoder(cfg.dim).to(device)
    teacher_head = _make_head(cfg.dim).to(device)
    teacher_enc.load_state_dict(enc.state_dict())
    teacher_head.load_state_dict(head.state_dict())
    for p in list(teacher_enc.parameters()) + list(teacher_head.parameters()):
        p.requires_grad_(False)

    opt = torch.optim.AdamW(list(enc.parameters()) + list(head.parameters()),
                            lr=cfg.lr, weight_decay=cfg.weight_decay)
    rng = np.random.default_rng(cfg.seed)
    n = len(pool)
    history = []
    t0 = time.time()
    for ep in range(cfg.epochs):
        ep_loss = 0.0
        for _ in range(cfg.steps_per_epoch):
            idx = rng.integers(0, n, cfg.batch_size)
            x = _two_view_batch(pool, idx, cfg, rng).to(device)  # [B,V,C,H,W]
            b, v = x.shape[:2]
            flat = x.reshape(b * v, *x.shape[2:])
            with autocast(cfg.device, cfg.amp):
                z = head(enc(flat))
            z = z.float().reshape(b, v, -1)   # 对比损失在 fp32 里算，bf16 会掉精度
            loss = _nt_xent(z, cfg.temperature)
            # EMA teacher 的一致性项：学生主视图向教师靠拢（MoCo 的简化版，无队列）
            with torch.no_grad(), autocast(cfg.device, cfg.amp):
                zt = teacher_head(teacher_enc(x[:, 0])).detach().float()
            loss = loss + 0.5 * F.mse_loss(F.normalize(z[:, 0], dim=1), F.normalize(zt, dim=1))
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(list(enc.parameters()) + list(head.parameters()), 5.0)
            opt.step()
            with torch.no_grad():
                for ps, pt in zip(enc.parameters(), teacher_enc.parameters()):
                    pt.mul_(cfg.ema).add_(ps.detach(), alpha=1 - cfg.ema)
                for ps, pt in zip(head.parameters(), teacher_head.parameters()):
                    pt.mul_(cfg.ema).add_(ps.detach(), alpha=1 - cfg.ema)
            ep_loss += float(loss)
        avg = ep_loss / cfg.steps_per_epoch
        history.append(avg)
        progress(f"epoch {ep + 1}/{cfg.epochs} 对比损失 {avg:.4f}",
                 epoch=ep + 1, total=cfg.epochs, loss=round(avg, 4))

    # ---- 线性探测：冻结 SSL 编码器 vs 随机初始化编码器 ----
    probe = _linear_probe(pool, labels, data, enc, cfg, device)
    rand_enc = _make_encoder(cfg.dim).to(device)  # 同结构未训练
    probe_rand = _linear_probe(pool, labels, data, rand_enc, cfg, device)

    fig = None
    try:
        import matplotlib.pyplot as plt

        style()
        fig, ax = plt.subplots(figsize=(4.2, 2.8))
        ax.plot(range(1, len(history) + 1), history, "-o", ms=3)
        ax.set_xlabel("epoch")
        ax.set_ylabel("NT-Xent + EMA 一致性")
        ax.set_title("SSL 预训练损失")
    except Exception as exc:  # 画图失败不影响指标
        res.warn(f"损失曲线未生成：{type(exc).__name__}")
    if fig is not None:
        res.add_figure(fig, "ssl_loss")

    res.add_table("线性探测对照", pd.DataFrame([
        {"编码器": "SSL（本命令产出）", "AUC": probe["auc"], "准确率": probe["acc"],
         "可训练参数": probe["params"]},
        {"编码器": "随机初始化（同结构）", "AUC": probe_rand["auc"], "准确率": probe_rand["acc"],
         "可训练参数": probe_rand["params"]},
    ]))
    res.add_metric("ssl_auc", probe["auc"])
    res.add_metric("random_auc", probe_rand["auc"])
    res.add_metric("delta_auc", probe["auc"] - probe_rand["auc"])
    res.add_metric("epochs", cfg.epochs)
    res.add_metric("minutes", round((time.time() - t0) / 60, 2))
    res.add_metric("n_unlabeled", len(pool))
    res.add_metric("n_labeled", len(labels))
    res.add_text("SSL 相对随机初始化的 AUC 增量是 Q01 的唯一判据；"
                 "若增量 ≤0，先检查增强是否破坏了类别信号（本条最常见）。")
    if probe["auc"] - probe_rand["auc"] < 0.03:
        res.warn("AUC 增量 <0.03：数据量过小或增强过强，真实数据上应继续预训练而非从头训练")
    res.add_metric("图", "见 figures/")
    res.save()
    return res


def _linear_probe(pool, labels: pd.DataFrame, data: Path, enc, cfg: SSLConfig, device) -> dict:
    """冻结编码器提特征 → numpy 逻辑回归 → 留出集 AUC。"""
    import torch

    feats = []
    enc.eval()
    with torch.no_grad():
        for p in labels["path"]:
            arr = np.load(p).astype(np.float32)
            x = torch.from_numpy(arr.transpose(2, 0, 1)[None]).to(device)
            feats.append(enc(x).cpu().numpy()[0])
    X = np.stack(feats)
    y = labels["label"].to_numpy()
    tr, te = stratified_split(y, 0.35, cfg.seed)
    coef, b = logit_fit(X[tr], y[tr], l2=1.0)
    p = logit_predict(X[te], coef, b)
    acc = float(((p >= 0.5).astype(int) == y[te]).mean())
    n_params = sum(x.numel() for x in enc.parameters())
    return {"auc": auroc(y[te], p), "acc": acc, "params": int(n_params)}
