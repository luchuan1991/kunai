"""空间变换与域泛化归一化（2 个）：STN、SAN-SAW。

这两个模块解决的是**几何/分布**层面的一致性问题，不是"特征选择"问题：

* **STN**：把输入图先摆正（旋转、缩放、剪切、平移），解决"摆位/体位不一致"。
  胸片、CT 重建、超声探头角度、病理切片扫描方向，都会引入这种差异。
* **SAN-SAW**：按语义类别做归一化与白化，解决"多中心扫描仪差异"。
  它是域泛化分割（CVPR 2022 Oral, arXiv:2204.00822）的核心组件。

为什么 STN 要放第一位而不是最后
--------------------------------
STN 是**可学习的前置变换**，它需要看到原图；如果先做重归一化再变换，
插值会二次污染像素。kunai 的装法是 ``stn → backbone``（见 :func:`..pnp.inject.prepend_stn`）。
"""
from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn


class SpatialTransformer2d(nn.Module):
    """STN：Spatial Transformer Networks（Jaderberg et al., NeurIPS 2015）。

    结构：定位网络（小 CNN → 全连接）输出变换参数 θ，再按 θ 采样出"摆正后"的特征图。
    采样用双线性插值，**可微**，所以能和主干一起端到端训练。

    初始化技巧：把最后一层权重置 0、偏置设为恒等变换参数，
    训练开始时 STN 等价于恒等映射，不会破坏预训练主干——这一步不做，
    随机初始化的 STN 在第一个 epoch 会把特征图搅乱，AUC 直接崩。

    Args:
        in_channels: 输入通道数。
        mode: ``"affine"``（6 参数：旋转/缩放/剪切/平移）或 ``"projective"``（8 参数：透视）。
            医学影像一般 affine 足够；内镜/眼底的透视畸变才需要 projective。
        out_size: 输出分辨率，``None`` 表示与输入一致。
        hidden: 定位网络中间通道。
    """

    def __init__(
        self,
        in_channels: int,
        mode: str = "affine",
        out_size: int | None = None,
        hidden: int = 16,
    ) -> None:
        super().__init__()
        if mode not in ("affine", "projective"):
            raise ValueError("mode 只支持 'affine' 或 'projective'")
        self.mode = mode
        self.out_size = out_size
        n_params = 6 if mode == "affine" else 8

        self.localize = nn.Sequential(
            nn.Conv2d(in_channels, hidden, 3, padding=1), nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Conv2d(hidden, hidden * 2, 3, padding=1), nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            nn.Linear(hidden * 2, n_params),
        )
        last = self.localize[-1]
        nn.init.zeros_(last.weight)
        with torch.no_grad():
            last.bias.zero_()
            last.bias[:6] = torch.tensor([1.0, 0.0, 0.0, 0.0, 1.0, 0.0])  # 恒等

    def _grid(self, theta: torch.Tensor, h: int, w: int) -> torch.Tensor:
        if self.mode == "affine":
            return F.affine_grid(theta.view(-1, 2, 3), (theta.shape[0], 1, h, w),
                                 align_corners=False)
        # 透视：齐次坐标变换后除以第三分量（8 个参数 + 末位 1 拼成 3×3）
        eye = torch.tensor([1.0], device=theta.device)
        mat = torch.cat([theta, eye.expand(theta.shape[0], -1)], dim=1).view(-1, 3, 3)
        ys = torch.linspace(-1, 1, h, device=theta.device)
        xs = torch.linspace(-1, 1, w, device=theta.device)
        gy, gx = torch.meshgrid(ys, xs, indexing="ij")
        ones = torch.ones_like(gx)
        coords = torch.stack([gx, gy, ones], dim=-1).unsqueeze(0).expand(theta.shape[0], -1, -1, -1)
        out = coords @ mat.transpose(1, 2)
        return out[..., :2] / (out[..., 2:3] + 1e-8)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        theta = self.localize(x)
        h = self.out_size or x.shape[-2]
        w = self.out_size or x.shape[-1]
        grid = self._grid(theta, h, w)
        return F.grid_sample(x, grid, mode="bilinear", padding_mode="border", align_corners=False)


class SemanticAwareNorm(nn.Module):
    """SAN：语义感知归一化（arXiv:2204.00822 组件）。

    普通 BN 用**全体**像素的均值方差，会把"肿瘤区"和"背景区"混在一起标准化；
    SAN 先按语义预测概率把像素分给各类，再在类内做归一化：

    ``y = Σ_k p_k · (x − μ_k) / σ_k``

    实现上用闭式展开避免逐类循环：
    ``y = x · Σ_k p_k/σ_k − Σ_k p_k·μ_k/σ_k``。

    Args:
        num_classes: 语义类别数（含背景）。
        eps: 方差平滑项（防除零）。
    """

    def __init__(self, num_classes: int, eps: float = 1e-5) -> None:
        super().__init__()
        self.num_classes = num_classes
        self.eps = eps

    def forward(self, feat: torch.Tensor, prob: torch.Tensor) -> torch.Tensor:
        b, c, h, w = feat.shape
        x = feat.flatten(2)                                     # B,C,N
        p = prob.flatten(2)                                     # B,K,N
        cnt = p.sum(dim=-1, keepdim=True).clamp_min(self.eps)   # B,K,1
        mean = torch.einsum("bkn,bcn->bkc", p, x) / cnt
        sq = torch.einsum("bkn,bcn->bkc", p, x * x) / cnt
        var = (sq - mean * mean).clamp_min(0.0)
        inv = 1.0 / (var + self.eps).sqrt()                     # B,K,C
        # y = Σ_k p_k/σ_k · x − Σ_k p_k·μ_k/σ_k（逐通道逐位置）
        a = torch.einsum("bkn,bkc->bcn", p, inv)                # B,C,N
        d = torch.einsum("bkn,bkc->bcn", p, mean * inv)         # B,C,N
        return (x * a - d).view(b, c, h, w)


class SemanticAwareWhitening(nn.Module):
    """SAW：语义感知白化（arXiv:2204.00822 组件）。

    比 SAN 更彻底：不仅去均值方差，还去**类内通道间相关性**（ZCA 白化）。
    多中心数据里，通道相关性会随扫描仪漂移，白化后这种二阶统计差异被抹平。

    代价与边界（必须知道）：
    * 每次前向要做 ``num_classes`` 次 ``C×C`` Cholesky，**建议 C ≤ 128、类别数 ≤ 5**；
    * 协方差靠当前 batch 估计，batch ≤ 4 时估计不稳，本实现会在类内像素过少时
      自动跳过该类白化（退化为恒等），不会 NaN；
    * 原论文用 EMA 统计量跨 batch 累积，这里用 batch 统计（小批量下更稳，
      也避免"训练/推理统计量不一致"这种隐性 bug）。
    """

    def __init__(self, num_classes: int, eps: float = 1e-3, min_count: int = 16) -> None:
        super().__init__()
        self.num_classes = num_classes
        self.eps = eps
        self.min_count = min_count

    def _whiten(self, xc: torch.Tensor, w: torch.Tensor) -> torch.Tensor:
        """xc: B,C,N（已减类内均值）；w: B,N 类内权重。返回白化后的 B,C,N。"""
        b, c = xc.shape[0], xc.shape[1]
        wsum = w.sum(dim=-1).clamp_min(1e-6)                       # B
        cov = torch.einsum("bn,bcn,bdn->bcd", w, xc, xc) / wsum.view(-1, 1, 1)
        eye = torch.eye(c, device=xc.device).repeat(b, 1, 1)
        reg = self.eps * cov.diagonal(dim1=-2, dim2=-1).mean(dim=-1).clamp_min(1e-6)
        cov = cov + reg.view(-1, 1, 1) * eye
        try:
            chol = torch.linalg.cholesky(cov)                       # Σ = L Lᵀ
            inv = torch.linalg.solve_triangular(
                chol.transpose(-1, -2), eye, upper=True
            )                                                       # Σ^(-1/2)
        except Exception:  # 数值不正定时退化为恒等，不让整轮训练崩掉
            return xc
        return torch.einsum("bcd,bdn->bcn", inv, xc)

    def forward(self, feat: torch.Tensor, prob: torch.Tensor) -> torch.Tensor:
        b, c, h, w = feat.shape
        x = feat.flatten(2)
        p = prob.flatten(2)
        out = torch.zeros_like(x)
        for k in range(self.num_classes):
            pk = p[:, k]                                            # B,N
            cnt = pk.sum(dim=-1, keepdim=True)
            safe = cnt.clamp_min(1e-6)
            mean = (pk.unsqueeze(1) * x).sum(dim=-1, keepdim=True) / safe.unsqueeze(-1)
            xc = x - mean
            ok = (cnt.squeeze(-1) >= self.min_count)
            whitened = self._whiten(xc, pk) if bool(ok.any()) else xc
            if not bool(ok.all()):
                whitened = torch.where(ok.view(-1, 1, 1), whitened, xc)
            out = out + pk.unsqueeze(1) * whitened
        return out.view(b, c, h, w)


class SANSAW(nn.Module):
    """SAN + SAW 串联（原论文顺序：先归一化，再白化）。

    Args:
        num_classes: 语义类别数。
        use_whitening: False 则只做 SAN（更便宜，C 大时建议关掉白化）。
    """

    def __init__(self, num_classes: int, use_whitening: bool = True) -> None:
        super().__init__()
        self.san = SemanticAwareNorm(num_classes)
        self.saw = SemanticAwareWhitening(num_classes) if use_whitening else None

    def forward(self, feat: torch.Tensor, prob: torch.Tensor) -> torch.Tensor:
        y = self.san(feat, prob)
        return self.saw(y, prob) if self.saw is not None else y
