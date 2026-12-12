"""多尺度特征融合（2 个）：ASFF 与 CEDNet 式级联融合。

共同前提
--------
两者的输入都是**一组不同分辨率的特征图**（典型来自骨干的 stage2/3/4/5 或 FPN 的 P3/P4/P5），
输出也是特征图，因此不能像注意力那样"挂在一层卷积后面"，
而是替换掉原网络的 neck（FPN/PAN 那一层）。

在医学影像上的用法
------------------
* 结节/病灶尺寸跨度大（3mm 到 30mm）：单尺度特征抓不全，多尺度融合几乎是必需项。
* **分割**（肿瘤勾画）与**检测**（结节定位）用得多；**整图分类**收益有限，
  因为全局池化已经把多尺度信息压成一个向量了。

命名更正（重要）
----------------
清单里第 8 项写作 "CFNet（2023）"，但 arXiv:2302.06052 实际是
**CEDNet: A Cascade Encoder-Decoder Network for Dense Prediction**（Zhang et al., 清华，2023），
不是 CFNet。本模块按 CEDNet 的"级联 + 高层引导低层"思想实现，命名也用 ``CEDFusion``。
另外提醒：CV 领域另有多个同名 CFNet（立体匹配、显著性检测），引用时务必核对 arXiv 号，
不要顺着二手清单抄题目——这是投稿被审稿人抓到的常见硬伤。
"""
from __future__ import annotations

from collections.abc import Sequence

import torch
import torch.nn.functional as F
from torch import nn


def _norm(channels: int) -> nn.Module:
    return nn.BatchNorm2d(channels)


class ASFF(nn.Module):
    """ASFF：Adaptive Spatial Feature Fusion（arXiv:1911.09516）。

    做法：各尺度先 1×1 卷积压到同一通道数并 resize 到参考尺度，
    再用 1×1 卷积学一张**逐像素**的权重图，沿尺度维 softmax 后加权求和。

    与"直接相加/拼接"的区别：权重是空间可变的——病灶区域可能主要由高分辨率层主导，
    背景区域由低分辨率层主导，ASFF 允许这种分区。

    Args:
        in_channels: 各尺度输入通道（顺序与 ``forward`` 的 ``feats`` 一致）。
        out_channels: 输出通道（默认取第一个尺度的通道）。
        ref: 参考尺度下标，输出分辨率与 ``feats[ref]`` 相同。默认 0（最高分辨率）。
    """

    def __init__(
        self,
        in_channels: Sequence[int],
        out_channels: int | None = None,
        ref: int = 0,
    ) -> None:
        super().__init__()
        self.num_levels = len(in_channels)
        self.ref = ref
        out_channels = out_channels or in_channels[0]
        self.out_channels = out_channels
        self.compress = nn.ModuleList(
            nn.Sequential(
                nn.Conv2d(c, out_channels, 1, bias=False),
                _norm(out_channels),
                nn.ReLU(inplace=True),
            )
            for c in in_channels
        )
        self.weight = nn.ModuleList(nn.Conv2d(out_channels, 1, 1) for _ in in_channels)

    def forward(self, feats: Sequence[torch.Tensor]) -> torch.Tensor:
        if len(feats) != self.num_levels:
            raise ValueError(f"ASFF 期望 {self.num_levels} 个尺度，收到 {len(feats)}")
        size = feats[self.ref].shape[-2:]
        maps = [
            f if f.shape[-2:] == size else F.interpolate(f, size=size, mode="bilinear",
                                                         align_corners=False)
            for f in (c(x) for c, x in zip(self.compress, feats, strict=False))
        ]
        w = torch.cat([m(x) for m, x in zip(self.weight, maps, strict=False)], dim=1)  # B,L,H,W
        w = w.softmax(dim=1)
        out = sum(w[:, i:i + 1] * maps[i] for i in range(self.num_levels))
        return out                                       # type: ignore[return-value]


class _ResFusionBlock(nn.Module):
    """两层 3×3 残差块（融合后的通道混合与非线性）。"""

    def __init__(self, channels: int) -> None:
        super().__init__()
        self.body = nn.Sequential(
            nn.Conv2d(channels, channels, 3, padding=1, bias=False),
            _norm(channels), nn.ReLU(inplace=True),
            nn.Conv2d(channels, channels, 3, padding=1, bias=False),
            _norm(channels),
        )
        self.act = nn.ReLU(inplace=True)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.act(x + self.body(x))


class CEDFusion(nn.Module):
    """CEDNet 式级联多尺度融合（arXiv:2302.06052，**自实现，非官方逐行复刻**）。

    与 FPN 的关键差异：FPN 是"骨干跑完再融合"（融合被推迟到末端），CEDNet 主张
    **每一级都做融合，且用高层特征回头引导低层**。这里的实现是它的轻量版：

    1. 从最深层（最低分辨率）开始，逐级上采样；
    2. 每一步与同级侧向特征相加后过一个残差块——高层语义在这一步"注入"低层；
    3. 每一级都输出一个融合特征，供下游头（检测/分割/分类）按需取用。

    Args:
        in_channels: 各尺度通道，顺序 **高分辨率 → 低分辨率**。
        out_channels: 统一输出通道。
        mid_channels: 内部工作通道，默认取 ``out_channels // 2``（省参数）。
    """

    def __init__(
        self,
        in_channels: Sequence[int],
        out_channels: int = 256,
        mid_channels: int | None = None,
    ) -> None:
        super().__init__()
        mid = mid_channels or max(16, out_channels // 2)
        self.num_levels = len(in_channels)
        self.lateral = nn.ModuleList(nn.Conv2d(c, mid, 1, bias=False) for c in in_channels)
        self.lateral_bn = nn.ModuleList(_norm(mid) for _ in in_channels)
        self.blocks = nn.ModuleList(_ResFusionBlock(mid) for _ in range(self.num_levels - 1))
        self.head = nn.Sequential(
            nn.Conv2d(mid, out_channels, 3, padding=1, bias=False),
            _norm(out_channels), nn.ReLU(inplace=True),
        )

    def forward(self, feats: Sequence[torch.Tensor]) -> list[torch.Tensor]:
        if len(feats) != self.num_levels:
            raise ValueError(f"CEDFusion 期望 {self.num_levels} 个尺度，收到 {len(feats)}")
        laterals = [bn(c(f)) for c, bn, f in zip(self.lateral, self.lateral_bn, feats, strict=False)]
        outs: list[torch.Tensor | None] = [None] * self.num_levels
        cur = laterals[-1]
        outs[-1] = self.head(cur)
        for i in range(self.num_levels - 2, -1, -1):
            up = F.interpolate(cur, size=laterals[i].shape[-2:], mode="bilinear",
                               align_corners=False)
            cur = self.blocks[i](up + laterals[i])
            outs[i] = self.head(cur)
        return [o for o in outs if o is not None]
