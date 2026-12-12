"""G3 生成式建模（条件扩散）：小样本合成 → 下游可用性。

对应通用问题 Q03
----------------
每类 <200 例时，用生成模型合成「解剖合理、标签可控、下游有效」的样本，
使下游分类器 AUC 提升 ≥2 点，同时 FID 不劣于基线。

工程口径（照 3D Wavelet Diffusion 那篇的预算结论做降维）
------------------------------------------------------
* 分辨率压到 32²（对应论文里 256³ 的「先讲通故事」版本），单卡/CPU 可跑；
* 用 diffusers 的思路但**不引 diffusers**：DDPM 的噪声调度与采样器只有 60 行，
  自己写反而可控，且不把依赖拖进医院内网环境；
* 评估顺序固定：FID-lite/SSIM → 下游增广增益 → 真假判别。**下游增益才是审稿人认的表**。

命令
----
    kunai-std gen train --task synth --demo
    kunai-std gen train --task sr --demo --steps 200
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.gaputil import auroc, require_torch, seed_all, stratified_split
from ..core.gaputil import progress
from ..core.result import Result


@dataclass
class GenConfig:
    task: str = "synth"          # synth | sr
    size: int = 32
    steps: int = 120
    batch_size: int = 16
    lr: float = 2e-4
    timesteps: int = 60
    base: int = 32
    n_synth: int = 64
    seed: int = 42
    device: str = "auto"
    amp: bool = False          # NPU/CUDA 上开 bf16；损失仍在 fp32 里算


# ---------------------------------------------------------------------------
# 噪声调度
# ---------------------------------------------------------------------------
def _schedule(T: int, device):
    import torch

    beta = torch.linspace(1e-4, 0.02, T, device=device)
    alpha = 1 - beta
    abar = torch.cumprod(alpha, 0)
    return beta, alpha, abar


# ---------------------------------------------------------------------------
# 小 UNet（时间 + 类别条件）
# ---------------------------------------------------------------------------
def _build_unet(base: int, n_class: int, in_ch: int = 3):
    import torch
    import torch.nn as nn

    class Block(nn.Module):
        def __init__(self, cin, cout):
            super().__init__()
            self.net = nn.Sequential(
                nn.Conv2d(cin, cout, 3, padding=1), nn.GroupNorm(4, cout), nn.SiLU(),
                nn.Conv2d(cout, cout, 3, padding=1), nn.GroupNorm(4, cout), nn.SiLU(),
            )
            self.skip = nn.Conv2d(cin, cout, 1) if cin != cout else nn.Identity()
            self.down = nn.AvgPool2d(2)

        def forward(self, x):
            h = self.net(x) + self.skip(x)
            return h, self.down(h)

    class UNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.Sequential(nn.Linear(64, base), nn.SiLU(), nn.Linear(base, base))
            self.cls = nn.Embedding(n_class, base)
            self.emb2 = nn.Linear(base, base * 2)
            self.b1 = Block(in_ch, base)
            self.b2 = Block(base, base * 2)
            self.mid = nn.Sequential(nn.Conv2d(base * 2, base * 2, 3, padding=1),
                                     nn.GroupNorm(4, base * 2), nn.SiLU())
            self.u2 = nn.Conv2d(base * 2 + base * 2, base, 3, padding=1)
            self.u1 = nn.Conv2d(base + base, in_ch, 3, padding=1)

        def forward(self, x, t, y):
            temb = self.emb(self._sin(t)) + self.cls(y)
            h1, d1 = self.b1(x)
            h2, d2 = self.b2(d1)
            m = self.mid(d2) + self.emb2(temb)[:, :, None, None]
            m = torch.nn.functional.interpolate(m, size=d1.shape[-2:], mode="nearest")
            h = self.u2(torch.cat([m, h2], 1))
            h = torch.nn.functional.interpolate(h, size=x.shape[-2:], mode="nearest")
            return self.u1(torch.cat([h, h1], 1))

        @staticmethod
        def _sin(t):
            import torch

            half = 32
            f = torch.exp(-math.log(10000) * torch.arange(half, device=t.device) / half)
            a = t.float()[:, None] * f[None]
            return torch.cat([torch.sin(a), torch.cos(a)], 1)

    return UNet()


# ---------------------------------------------------------------------------
# 评估件
# ---------------------------------------------------------------------------
def _feat(imgs: np.ndarray) -> np.ndarray:
    """FID-lite 的特征：4×4 灰度均值 + 每通道均值/标准差（共 22 维）。"""
    g = imgs.mean(-1)
    pooled = g.reshape(len(g), 4, g.shape[1] // 4, 4, g.shape[2] // 4).mean((2, 4)).reshape(len(g), -1)
    stats = np.concatenate([imgs.mean((1, 2)), imgs.std((1, 2))], 1)
    return np.concatenate([pooled, stats], 1)


def _frechet(a: np.ndarray, b: np.ndarray) -> float:
    mu1, mu2 = a.mean(0), b.mean(0)
    c1, c2 = np.cov(a, rowvar=False), np.cov(b, rowvar=False)
    d = mu1 - mu2
    covmean = _sqrtm(c1 @ c2)
    return float(d @ d + np.trace(c1 + c2 - 2 * covmean))


def _sqrtm(m):
    m = (m + m.T) / 2
    w, v = np.linalg.eigh(m)
    w = np.clip(w, 0, None)
    return (v * np.sqrt(w)) @ v.T


def _ssim_lite(a: np.ndarray, b: np.ndarray) -> float:
    """全局 SSIM（常数项按 0.01/0.03 标准取值），够做论文里的粗略对照。"""
    a = a.reshape(-1).astype(float)
    b = b.reshape(-1).astype(float)
    mu_a, mu_b = a.mean(), b.mean()
    va, vb = a.var(), b.var()
    cov = ((a - mu_a) * (b - mu_b)).mean()
    c1, c2 = 0.01**2, 0.03**2
    return float(((2 * mu_a * mu_b + c1) * (2 * cov + c2)) /
                 ((mu_a**2 + mu_b**2 + c1) * (va + vb + c2)))


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def train_diffusion(demo: bool = False, cfg: GenConfig | None = None,
                    run: RunContext | None = None) -> Result:
    require_torch("gen train")
    cfg = cfg or GenConfig()
    seed_all(cfg.seed)
    res = Result.create(f"G3 条件扩散（{cfg.task}）", run, task=cfg.task, steps=cfg.steps)

    from ..core import synth
    from ..core.io import style

    imgs, y = synth.patches_hard(30, size=cfg.size, seed=cfg.seed)
    real = imgs
    tr, te = stratified_split(y, 0.35, cfg.seed)

    import torch
    import torch.nn.functional as F

    from ..core.gaputil import torch_device
    from ..core.nputil import autocast

    device = torch_device(cfg.device)
    x_tr = torch.from_numpy((real[tr] * 2 - 1).transpose(0, 3, 1, 2)).to(device)
    y_tr = torch.from_numpy(y[tr]).long().to(device)

    cond_ch = 0
    if cfg.task == "sr":  # 超分：低分辨率上采样作为条件通道
        low = F.interpolate(x_tr, scale_factor=0.5, mode="bilinear")
        low = F.interpolate(low, size=cfg.size, mode="bilinear")
        x_tr = torch.cat([x_tr, low], 1)
        cond_ch = 3
    model = _build_unet(cfg.base, 2, in_ch=3 + cond_ch).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr)
    T = cfg.timesteps
    beta, alpha, abar = _schedule(T, device)

    losses = []
    n = len(y_tr)
    g = torch.Generator().manual_seed(cfg.seed)
    for step in range(cfg.steps):
        idx = torch.randint(0, n, (min(cfg.batch_size, n),), generator=g).to(device)
        x0 = x_tr[idx]
        t = torch.randint(0, T, (x0.size(0),), generator=g).to(device)
        eps = torch.randn_like(x0)
        ab = abar[t][:, None, None, None]
        xt = ab.sqrt() * x0 + (1 - ab).sqrt() * eps
        with autocast(cfg.device, cfg.amp):
            pred = model(xt, t, y_tr[idx])
        pred = pred.float()
        if cfg.task == "sr":
            pred = pred[:, :3]
            tgt = eps[:, :3]
        else:
            tgt = eps
        loss = F.mse_loss(pred, tgt)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        losses.append(float(loss))
        if (step + 1) % 10 == 0 or step == 0:
            progress(f"diffusion step {step + 1}/{cfg.steps} loss {float(loss):.4f}",
                     step=step + 1, total=cfg.steps, loss=round(float(loss), 4))

    # ---- 采样 ----
    model.eval()
    n_per = cfg.n_synth // 2
    y_gen = torch.cat([torch.zeros(n_per), torch.ones(n_per)]).long().to(device)
    with torch.no_grad():
        xt = torch.randn(len(y_gen), 3 + cond_ch, cfg.size, cfg.size, device=device)
        cond = None
        if cfg.task == "sr":
            # SR 采样时条件通道来自真实低分辨率样本（逐样本循环，演示规模足够）
            src = x_tr[torch.randint(0, n, (len(y_gen),), generator=g).to(device), 3:]
            cond = src
        for t in reversed(range(T)):
            tt = torch.full((len(y_gen),), t, device=device, dtype=torch.long)
            with autocast(cfg.device, cfg.amp):
                eps = model(xt, tt, y_gen)
            eps = eps.float()
            if cfg.task == "sr":
                xt[:, 3:] = cond
                eps = eps[:, :3]
            a, ab_, b = alpha[t], abar[t], beta[t]
            mean = (xt[:, :3] - (1 - a).sqrt() / (1 - ab_).sqrt() * eps) / a.sqrt()
            if t > 0:
                xt = torch.cat([mean + b.sqrt() * torch.randn_like(mean), xt[:, 3:]], 1) \
                    if cfg.task == "sr" else mean + b.sqrt() * torch.randn_like(mean)
            else:
                xt = torch.cat([mean, xt[:, 3:]], 1) if cfg.task == "sr" else mean
    gen = xt[:, :3].clamp(-1, 1).cpu().numpy().transpose(0, 2, 3, 1)
    gen = (gen + 1) / 2
    real01 = real  # synth.patches 已是 0–1

    # ---- FID-lite / SSIM ----
    fid = _frechet(_feat(real01[te]), _feat(gen))
    # 与「最相近的真实样本」比结构相似度（跨样本逐张比 SSIM 没有意义）
    ssim = float(np.mean([max(_ssim_lite(real01[te][j], gen[i]) for j in range(min(len(te), 8)))
                          for i in range(len(gen))]))

    # ---- 下游增广增益：只用少量真实样本 vs 真实 + 合成 ----
    gain = _downstream_gain(real01, y, gen, y_gen.cpu().numpy(), cfg, device)

    # ---- 真假判别（目标 50%±10%，即「骗过人眼」）----
    disc = _real_fake_auc(real01[te], gen, cfg, device)

    # ---- 图 ----
    try:
        import matplotlib.pyplot as plt

        style()
        fig, axes = plt.subplots(2, 6, figsize=(7.2, 2.6))
        for i in range(6):
            axes[0, i].imshow(real01[i])
            axes[1, i].imshow(gen[i])
            axes[0, i].axis("off")
            axes[1, i].axis("off")
        axes[0, 0].set_title("真实", fontsize=9)
        axes[1, 0].set_title("合成", fontsize=9)
        fig.tight_layout()
        res.add_figure(fig, "real_vs_synth")
    except Exception as exc:
        res.warn(f"样本图未生成：{type(exc).__name__}")

    res.add_table("下游增广对照", pd.DataFrame(gain["table"]))
    res.add_metric("FID-lite", round(fid, 3))
    res.add_metric("SSIM", round(ssim, 3))
    res.add_metric("AUC_仅真实", round(gain["auc_real"], 4))
    res.add_metric("AUC_真实+合成", round(gain["auc_aug"], 4))
    res.add_metric("AUC_增量", round(gain["auc_aug"] - gain["auc_real"], 4))
    res.add_metric("真假判别AUC", round(disc, 3))
    res.add_metric("训练步数", cfg.steps)
    res.add_metric("最终损失", round(float(np.mean(losses[-10:])), 4))
    res.add_text("合成数据只能进训练增广，不得进外部验证集；真假判别 AUC 越接近 0.5 越像真实。")
    if gain["auc_aug"] - gain["auc_real"] < 0.02:
        res.warn("下游增益 <2 点：演示规模下常见，真实数据应增加合成量或提高分辨率")
    res.save()
    return res


def _downstream_gain(real, y, gen, y_gen, cfg: GenConfig, device) -> dict:
    """同 split 下：30 张真实 vs 30 张真实 + 合成，比较测试集 AUC。"""
    import torch
    import torch.nn as nn

    from ..core.gaputil import torch_device  # noqa: F401

    tr, te = stratified_split(y, 0.35, cfg.seed)
    keep = tr[:20]  # 模拟「标注很少」
    Xte = torch.from_numpy(real[te].transpose(0, 3, 1, 2).astype(np.float32)).to(device)
    yte = y[te]

    def fit(X, Y):
        net = nn.Sequential(nn.Conv2d(3, 16, 3, 2, 1), nn.ReLU(), nn.Conv2d(16, 32, 3, 2, 1),
                            nn.ReLU(), nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(32, 2)).to(device)
        opt = torch.optim.Adam(net.parameters(), lr=3e-3)
        Xt = torch.from_numpy(X.transpose(0, 3, 1, 2).astype(np.float32)).to(device)
        Yt = torch.from_numpy(Y).long().to(device)
        for _ in range(60):
            opt.zero_grad()
            loss = nn.functional.cross_entropy(net(Xt), Yt)
            loss.backward()
            opt.step()
        with torch.no_grad():
            p = torch.softmax(net(Xte), -1)[:, 1].cpu().numpy()
        return auroc(yte, p)

    auc_real = fit(real[keep], y[keep])
    auc_aug = fit(np.concatenate([real[keep], gen]), np.concatenate([y[keep], y_gen]))
    return {"auc_real": auc_real, "auc_aug": auc_aug,
            "table": [{"训练集": f"仅真实（{len(keep)} 例）", "AUC": round(auc_real, 4)},
                      {"训练集": f"真实 + 合成（+{len(gen)}）", "AUC": round(auc_aug, 4)}]}


def _real_fake_auc(real, gen, cfg: GenConfig, device) -> float:
    """真假判别：1.0 说明一眼假，0.5 说明无法区分。"""
    import torch
    import torch.nn as nn

    X = np.concatenate([real, gen])
    y = np.concatenate([np.zeros(len(real)), np.ones(len(gen))])
    rng = np.random.default_rng(cfg.seed)
    idx = rng.permutation(len(X))
    X, y = X[idx], y[idx]
    cut = int(len(X) * 0.5)
    net = nn.Sequential(nn.Conv2d(3, 16, 3, 2, 1), nn.ReLU(), nn.AdaptiveAvgPool2d(1),
                        nn.Flatten(), nn.Linear(16, 2)).to(device)
    opt = torch.optim.Adam(net.parameters(), lr=3e-3)
    Xt = torch.from_numpy(X[:cut].transpose(0, 3, 1, 2).astype(np.float32)).to(device)
    Yt = torch.from_numpy(y[:cut]).long().to(device)
    for _ in range(40):
        opt.zero_grad()
        nn.functional.cross_entropy(net(Xt), Yt).backward()
        opt.step()
    with torch.no_grad():
        p = torch.softmax(net(torch.from_numpy(X[cut:].transpose(0, 3, 1, 2).astype(np.float32)).to(device)), -1)[:, 1].cpu().numpy()
    return auroc(y[cut:], p)
