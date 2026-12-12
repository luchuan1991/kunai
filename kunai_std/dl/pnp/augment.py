"""数据增强：MedAugment（arXiv:2306.17466）的轻量实现。

为什么不用 albumentations / torchvision.transforms
------------------------------------------------
1. 那两者都作用在 **PIL/numpy** 上，与 NPU 训练循环之间要多一次 H2D 拷贝；
   这里直接在 **张量上** 做，dataset 里和 GPU 上都可用。
2. 医学影像的增强不能照搬自然图像：**竖直翻转（上下翻转）在胸片/CT 上是"病理改变"**
   （内脏反位、气胸左右、肝脏上下），一律禁用；大角度旋转也会破坏解剖先验。
   所以本模块的几何增强上限默认很保守（±10°、±10% 缩放、±5% 剪切）。

MedAugment 的核心主张
--------------------
"增强策略应该由数据集的统计特性决定"：先在小样本上搜索子策略，
再固定超参训练。本实现给出论文里的操作集合（几何 + 灰度），
子策略搜索（AutoAugment 式）需要额外的搜索循环，未包含——
真实项目里**手工调 3–5 个超参 + 交叉验证**通常就够，搜索成本常高于收益。
"""
from __future__ import annotations

import math

import torch
import torch.nn.functional as F
from torch import nn


def _rand(b: int, low: float, high: float, device) -> torch.Tensor:
    return torch.rand(b, device=device) * (high - low) + low


class MedAugment(nn.Module):
    """医学影像张量增强（B,C,H,W，取值 [0,1]）。

    每个操作独立按概率生效，**几何操作合并成一次仿射采样**（只插值一次，减少模糊）。

    Args:
        p: 每个操作生效的概率。
        max_rotate: 最大旋转角（度）。
        max_scale: 最大缩放比例（0.1 即 ±10%）。
        max_translate: 最大平移（相对边长的比例）。
        max_shear: 最大剪切角（度）。
        contrast: 对比度扰动幅度。
        brightness: 亮度扰动幅度（绝对量）。
        gamma: gamma 扰动上限（1.2 表示 γ∈[1/1.2, 1.2]）。
        noise_std: 高斯噪声标准差。
        blur_p: 额外的高斯模糊概率（默认 0，医学影像慎用：会抹掉微钙化等细节）。
        disable_flip: 是否禁用所有翻转（默认 True，见模块文档）。
    """

    def __init__(
        self,
        p: float = 0.5,
        max_rotate: float = 10.0,
        max_scale: float = 0.1,
        max_translate: float = 0.05,
        max_shear: float = 5.0,
        contrast: float = 0.2,
        brightness: float = 0.1,
        gamma: float = 1.2,
        noise_std: float = 0.02,
        blur_p: float = 0.0,
    ) -> None:
        super().__init__()
        self.p = p
        self.max_rotate = max_rotate
        self.max_scale = max_scale
        self.max_translate = max_translate
        self.max_shear = max_shear
        self.contrast = contrast
        self.brightness = brightness
        self.gamma = gamma
        self.noise_std = noise_std
        self.blur_p = blur_p
        kernel = torch.tensor([[1.0, 2.0, 1.0], [2.0, 4.0, 2.0], [1.0, 2.0, 1.0]]) / 16.0
        self.register_buffer("blur_kernel", kernel.view(1, 1, 3, 3), persistent=False)

    # ---------------- 几何 ----------------
    def _theta(self, b: int, device) -> torch.Tensor:
        ang = _rand(b, -self.max_rotate, self.max_rotate, device) * math.pi / 180
        scl = 1.0 + _rand(b, -self.max_scale, self.max_scale, device)
        shr = _rand(b, -self.max_shear, self.max_shear, device) * math.pi / 180
        tx = _rand(b, -self.max_translate, self.max_translate, device)
        ty = _rand(b, -self.max_translate, self.max_translate, device)
        cos, sin = ang.cos(), ang.sin()
        tsh = shr.tan()
        row0 = torch.stack([cos * scl, cos * scl * tsh - sin * scl, tx], dim=-1)
        row1 = torch.stack([sin * scl, sin * scl * tsh + cos * scl, ty], dim=-1)
        return torch.stack([row0, row1], dim=1)

    def _geometric(self, x: torch.Tensor) -> torch.Tensor:
        b, _, h, w = x.shape
        theta = self._theta(b, x.device)
        grid = F.affine_grid(theta, x.shape, align_corners=False)
        return F.grid_sample(x, grid, mode="bilinear", padding_mode="border", align_corners=False)

    # ---------------- 灰度 ----------------
    def _photometric(self, x: torch.Tensor) -> torch.Tensor:
        b = x.shape[0]
        device = x.device
        mask = lambda: (torch.rand(b, 1, 1, 1, device=device) < self.p).float()  # noqa: E731

        if self.contrast > 0:
            m = _rand(b, 1 - self.contrast, 1 + self.contrast, device).view(b, 1, 1, 1)
            mean = x.mean(dim=(1, 2, 3), keepdim=True)
            x = x + mask() * ((x - mean) * (m - 1))
        if self.brightness > 0:
            d = _rand(b, -self.brightness, self.brightness, device).view(b, 1, 1, 1)
            x = x + mask() * d
        if self.gamma > 0:
            lo = 1.0 / self.gamma
            g = _rand(b, lo, self.gamma, device).view(b, 1, 1, 1)
            x = torch.where(mask().bool(), x.clamp_min(1e-6) ** g, x)
        if self.noise_std > 0:
            n = torch.randn_like(x) * self.noise_std
            x = x + mask() * n
        if self.blur_p > 0:
            k = self.blur_kernel.to(dtype=x.dtype).repeat(x.shape[1], 1, 1, 1)
            blurred = F.conv2d(x, k, padding=1, groups=x.shape[1])
            x = torch.where((torch.rand(b, 1, 1, 1, device=device) < self.blur_p), blurred, x)
        return x

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """x: (B,C,H,W) 或 (C,H,W)，返回值截断到 [0,1] 以保证后续归一化有意义。"""
        squeeze = x.dim() == 3
        if squeeze:
            x = x.unsqueeze(0)
        x = self._geometric(x)
        x = self._photometric(x)
        x = x.clamp(0.0, 1.0)
        return x.squeeze(0) if squeeze else x
