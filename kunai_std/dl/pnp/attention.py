"""通道 / 空间注意力模块（5 个）：GAM、SE、CA、SimAM、Triplet。

设计约束
--------
* **形状不变**：输入输出都是 ``(B, C, H, W)``、通道数与分辨率都不变，
  这样才能"插在任何卷积后面"而不改下游结构（这也是它们被称为"即插即用"的原因）。
* **零额外超参依赖**：减维比 ``reduction`` 用 ``max(8, C // r)`` 兜底，
  小通道（C=8 的浅层）不会因为整除问题报错。
* **bf16 友好**：不用 ``x ** 2`` 之外的特殊算子，NPU 上 bf16 前向不会回落。

一个必须知道的实验事实
----------------------
注意力模块在**小样本医学数据**上经常不涨点，甚至掉点：参数多、易过拟合，
且验证集只有几十例时 AUC 差异在噪声范围内。建议：
用 5 折交叉验证比较"有/无该模块"，配对 bootstrap 差值的 95%CI 跨 0 就不要写进论文。
"""
from __future__ import annotations

import torch
from torch import nn


class GAM(nn.Module):
    """GAM：Global Attention Mechanism（arXiv:2112.05561）。

    结构 = 通道注意力（在 ``(B,H,W,C)`` 排列上做 MLP）+ 空间注意力（7×7 卷积）。
    与原论文一致的地方是"先通道后空间、乘性叠加"；差异是原论文通道分支
    只做 MLP 不做 sigmoid（靠后续 BN 吸收），这里加 sigmoid 保证输出有界，
    在小学习率下更稳。

    Args:
        channels: 通道数。
        rate: 通道压缩比，隐藏层 = ``max(1, channels // rate)``。
        spatial_kernel: 空间分支卷积核（论文取 7）。
    """

    def __init__(self, channels: int, rate: int = 4, spatial_kernel: int = 7) -> None:
        super().__init__()
        hidden = max(1, channels // rate)
        self.channel = nn.Sequential(
            nn.Linear(channels, hidden, bias=True),
            nn.ReLU(inplace=True),
            nn.Linear(hidden, channels, bias=True),
        )
        self.spatial = nn.Sequential(
            nn.Conv2d(channels, hidden, spatial_kernel,
                      padding=spatial_kernel // 2, bias=False),
            nn.BatchNorm2d(hidden),
            nn.ReLU(inplace=True),
            nn.Conv2d(hidden, channels, spatial_kernel,
                      padding=spatial_kernel // 2, bias=False),
            nn.BatchNorm2d(channels),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # 通道注意力：permute 成 (B,H,W,C)，MLP 作用在最后一维
        y = self.channel(x.permute(0, 2, 3, 1))
        x = x * y.permute(0, 3, 1, 2).sigmoid()
        return x * self.spatial(x).sigmoid()


class SEAttention(nn.Module):
    """SE：Squeeze-and-Excitation（CVPR 2018）。

    全局平均池化 → 两层 FC（降维再升维）→ sigmoid → 逐通道重标定。
    最便宜的通道注意力：C=256 时只多 8.6k 参数，适合当"默认基线"。
    """

    def __init__(self, channels: int, reduction: int = 16) -> None:
        super().__init__()
        hidden = max(8, channels // reduction)
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.fc = nn.Sequential(
            nn.Linear(channels, hidden, bias=False),
            nn.ReLU(inplace=True),
            nn.Linear(hidden, channels, bias=False),
            nn.Sigmoid(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, c, _, _ = x.shape
        w = self.fc(self.pool(x).view(b, c)).view(b, c, 1, 1)
        return x * w


class CoordAttention(nn.Module):
    """CA：Coordinate Attention（CVPR 2021, arXiv:2103.02907）。

    同时沿 X、Y 两个方向做池化，把位置信息编码进通道权重。
    对医学影像的意义：病灶的**上下/左右位置**本身带诊断信息（如肺结节上叶 vs 下叶），
    SE 类纯通道注意力会把位置信息压掉，CA 保留得更好。

    Args:
        inp: 输入通道；``oup`` 输出通道（一般等于 ``inp``）。
    """

    def __init__(self, inp: int, oup: int | None = None, reduction: int = 32) -> None:
        super().__init__()
        oup = oup or inp
        mid = max(8, inp // reduction)
        self.pool_h = nn.AdaptiveAvgPool2d((None, 1))
        self.pool_w = nn.AdaptiveAvgPool2d((1, None))
        self.conv1 = nn.Conv2d(inp, mid, 1, bias=False)
        self.bn1 = nn.BatchNorm2d(mid)
        self.act = nn.Hardswish(inplace=True)
        self.conv_h = nn.Conv2d(mid, oup, 1, bias=False)
        self.conv_w = nn.Conv2d(mid, oup, 1, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, c, h, w = x.shape
        x_h = self.pool_h(x)                          # B,C,H,1
        x_w = self.pool_w(x).permute(0, 1, 3, 2)      # B,C,1,W → B,C,W,1
        y = self.act(self.bn1(self.conv1(torch.cat([x_h, x_w], dim=2))))
        x_h, x_w = torch.split(y, [h, w], dim=2)
        x_w = x_w.permute(0, 1, 3, 2)
        return x * self.conv_h(x_h).sigmoid() * self.conv_w(x_w).sigmoid()


class SimAM(nn.Module):
    """SimAM：无参数 3D 注意力（ICML 2021, PMLR v139）。

    用一个神经元的能量函数给每个位置打分，**不加任何可学习参数**，
    所以在小样本上过拟合风险最低，是"想加注意力又怕掉点"时的首选。

    Args:
        e_lambda: 能量函数正则项，论文推荐 1e-4。
    """

    def __init__(self, e_lambda: float = 1e-4) -> None:
        super().__init__()
        self.e_lambda = e_lambda

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        n = max(x.shape[2] * x.shape[3] - 1, 1)
        d = (x - x.mean(dim=(2, 3), keepdim=True)).pow(2)
        v = d.sum(dim=(2, 3), keepdim=True) / n
        weight = d / (4 * (v + self.e_lambda)) + 0.5
        return x * weight.sigmoid()


class _ZPool(nn.Module):
    """把通道维压成 2 通道（max + mean），供 triplet 的分支用。"""

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.cat([x.max(dim=1, keepdim=True)[0], x.mean(dim=1, keepdim=True)], dim=1)


class _TripletGate(nn.Module):
    """单分支：Z-Pool → 7×7 卷积 → BN → sigmoid → 重标定。"""

    def __init__(self, kernel_size: int = 7) -> None:
        super().__init__()
        self.compress = _ZPool()
        self.conv = nn.Conv2d(2, 1, kernel_size, padding=kernel_size // 2, bias=False)
        self.bn = nn.BatchNorm2d(1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x * self.bn(self.conv(self.compress(x))).sigmoid()


class TripletAttention(nn.Module):
    """Triplet Attention（arXiv:2010.03045）。

    三个分支分别在 (C,H)、(C,W)、(H,W) 三个平面上算注意力再取平均，
    补上了 SE（只通道）与 CBAM（通道+空间但不跨维）之间的空档。
    代价：3 次 7×7 卷积，分辨率大时比 SE 慢。

    Args:
        no_spatial: True 则只保留 (C,H)、(C,W) 两个分支（省 1/3 计算）。
    """

    def __init__(self, no_spatial: bool = False) -> None:
        super().__init__()
        self.no_spatial = no_spatial
        self.cw = _TripletGate()   # 在 (C,H) 平面
        self.hc = _TripletGate()   # 在 (C,W) 平面
        self.wc = None if no_spatial else _TripletGate()  # 在 (H,W) 平面

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        p1 = x.permute(0, 2, 1, 3).contiguous()          # B,H,C,W
        out1 = self.cw(p1).permute(0, 2, 1, 3).contiguous()

        p2 = x.permute(0, 3, 2, 1).contiguous()          # B,W,C,H
        out2 = self.hc(p2).permute(0, 3, 2, 1).contiguous()

        if self.wc is None:
            return (out1 + out2) / 2
        # 分支 3：压 C 维 → 权重图覆盖 (H, W)（就是原张量本身，不需 permute）
        out3 = self.wc(x)
        return (out1 + out2 + out3) / 3


class FANChannelAttention(nn.Module):
    """FAN 的注意力通道处理（arXiv:2204.12451, NVlabs/FAN）。

    原论文把"通道当 token、空间位置当特征"的多头注意力嵌进 ViT block，
    证明这种做法能提升对图像损坏（噪声/模糊/压缩）的鲁棒性——对**多中心
    不同扫描仪**的医学影像有直接价值：中心间差异本质上就是一种"损坏"。

    这里是抽出来的 2D 可插拔版本：1×1 Conv1d 生成 q/k/v，
    在通道维做多头自注意力，带残差。**非官方逐行复刻**（官方是 ViT 内部实现）。

    Args:
        dim: 通道数。
        num_heads: 头数；``dim`` 必须被整除，否则自动降到最大可行头数。
    """

    def __init__(self, dim: int, num_heads: int = 8, bias: bool = False) -> None:
        super().__init__()
        heads = max(1, min(num_heads, dim))
        while dim % heads:
            heads -= 1
        self.heads = heads
        self.dim = dim
        self.dh = dim // heads
        self.scale = self.dh ** -0.5
        self.qkv = nn.Conv1d(dim, 3 * dim, 1, bias=bias)
        self.proj = nn.Conv1d(dim, dim, 1, bias=bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, c, h, w = x.shape
        y = x.flatten(2)                                   # B,C,L
        qkv = self.qkv(y).view(b, 3, self.heads, self.dh, h * w)
        q, k, v = qkv[:, 0], qkv[:, 1], qkv[:, 2]          # B,heads,dh,L
        attn = (q @ k.transpose(-2, -1)) * self.scale      # B,heads,dh,dh
        out = (attn.softmax(dim=-1) @ v).reshape(b, c, h * w)
        return x + self.proj(out).view(b, c, h, w)
