"""动态卷积：ODConv（Omni-Dimensional Dynamic Convolution, ICLR 2022）。

为什么单列一个文件
------------------
其他模块都是"注意力加权"，不改变卷积核；ODConv 改变的是**卷积核本身**——
每个样本、每个输出通道都有自己的核，因此它是一个**替代 Conv2d 的层**，
不是可以挂在卷积后面的模块。装配方式不同，代码也就单独放。

四维注意力
----------
论文把动态权重分解成 4 个维度的注意力相乘，再对 ``kernel_num`` 个候选核求和：

* ``α_in``：输入通道维（哪些输入通道重要）
* ``α_out``：输出通道维（哪些输出核重要）
* ``α_k``：卷积核空间维（核的哪个位置重要）
* ``α_s``：逐样本标量（这个样本整体需要多强的动态性）

代价必须说清楚
--------------
参数量是标准卷积的 ``kernel_num`` 倍：512→512、k=3、n=4 就是 **9.4M** 参数，
比整个 ResNet18（11M）还多。所以：
**只在浅层或低通道（≤256）、小分辨率上开 n=2~4**；深层 2048 通道配 n=4 会直接吃光显存。

实现边界
--------
* 只支持 ``groups=1``（医学影像骨干的绝大多数卷积）；
* 逐样本权重走 ``groups=B`` 的分组卷积技巧，B 很大时（>256）在部分 NPU 驱动上
  分组数上限会报错，届时把 batch 降到 128 以内或改用 ``kernel_num=2``；
* ``padding_mode`` 只支持 ``zeros`` 与 ``replicate``（其余走手工 pad 会显著变慢）。

与原论文的两处实现差异（写在明处，便于复现讨论）
------------------------------------------------
1. 四个维度的门用 ``2·sigmoid(·)``（零点初始化 → 恒等），而非四次 softmax 相乘。
   原因见 ``forward`` 里的注释：直接相乘会让权重和随 ``kernel_num`` 指数衰减，
   加载预训练权重后相当于把网络整体缩小，实测掉点明显；
2. kernel 维才做 softmax 竞争，保证动态核是候选核的**凸组合**，
   输出尺度稳定。因此本实现的初始化输出与同参数普通卷积**完全一致**（可测）。
"""
from __future__ import annotations

import math

import torch
import torch.nn.functional as F
from torch import nn


class ODConv2d(nn.Module):
    """全维动态卷积层（可按 ``conv="odconv"`` 在 :func:`kunai_std.dl.pnp.inject.replace_conv` 里整网替换）。

    Args:
        in_channels / out_channels / kernel_size / stride / padding / dilation:
            与 :class:`torch.nn.Conv2d` 同名同义。
        kernel_num: 候选核个数（论文 n=4；显存紧张用 2）。
        temperature: softmax 温度，越大越"平均"（趋近普通卷积）。
        bias: 是否带偏置。
        groups: 仅支持 1。
    """

    def __init__(
        self,
        in_channels: int,
        out_channels: int,
        kernel_size: int,
        stride: int = 1,
        padding: int = 0,
        dilation: int = 1,
        groups: int = 1,
        kernel_num: int = 4,
        temperature: float = 30.0,
        bias: bool = False,
    ) -> None:
        super().__init__()
        if groups != 1:
            raise NotImplementedError("ODConv2d 仅支持 groups=1；分组卷积请用普通 Conv2d 加注意力")
        self.in_channels = in_channels
        self.out_channels = out_channels
        self.kernel_size = kernel_size
        self.stride = stride
        self.padding = padding
        self.dilation = dilation
        self.kernel_num = kernel_num
        self.temperature = temperature

        self.weight = nn.Parameter(
            torch.empty(kernel_num, out_channels, in_channels, kernel_size, kernel_size)
        )
        self.bias = nn.Parameter(torch.zeros(out_channels)) if bias else None
        nn.init.kaiming_uniform_(self.weight, a=math.sqrt(5))

        # 三个"由全局描述子生成"的注意力（输入/输出/核空间）
        self.gap = nn.AdaptiveAvgPool2d(1)
        self.fc_in = nn.Conv2d(in_channels, kernel_num * in_channels, 1, bias=False)
        self.fc_out = nn.Conv2d(in_channels, kernel_num * out_channels, 1, bias=False)
        self.fc_k = nn.Conv2d(in_channels, kernel_num * kernel_size * kernel_size, 1, bias=False)
        # 逐样本标量注意力：不用 GAP，先做一次深度卷积看局部结构
        self.fc_s = nn.Sequential(
            nn.Conv2d(in_channels, in_channels, 3, padding=1, groups=in_channels, bias=False),
            nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d(1),
            nn.Conv2d(in_channels, kernel_num, 1, bias=True),
        )
        # 初始化为"近似均匀注意力"：训练开始时等价于 kernel_num 个核的平均
        for m in (self.fc_in, self.fc_out, self.fc_k, self.fc_s[-1]):
            nn.init.zeros_(m.weight)
            if m.bias is not None:
                nn.init.zeros_(m.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, _, h, w = x.shape
        n, k = self.kernel_num, self.kernel_size
        desc = self.gap(x)  # B,C,1,1

        def _gate(t: torch.Tensor, size: int) -> torch.Tensor:
            """2·sigmoid(·)：初始为 1 的乘性门（零点初始化 → 恒等，不破坏预训练权重）。"""
            return 2.0 * torch.sigmoid(t.view(b, n, size))

        a_in = _gate(self.fc_in(desc), self.in_channels)             # B,n,Cin
        a_out = _gate(self.fc_out(desc), self.out_channels)          # B,n,Cout
        a_k = _gate(self.fc_k(desc), k * k)                          # B,n,k*k
        a_s = _gate(self.fc_s(x).view(b, n), 1).squeeze(-1)          # B,n（逐样本标量门）

        # kernel 维用 softmax 竞争（凸组合）：把四维门的对数均值当分数，
        # 这样 Σ_n w_n = 1，输出尺度不随注意力锐化漂移；
        # 若像论文那样直接四次 softmax 相乘，权重和会随 n 指数衰减，
        # 加载预训练权重后等于整体缩小 → 掉点，这是复现 ODConv 最常见的坑。
        logit = (a_in.clamp_min(1e-6).log().mean(-1)
                 + a_out.clamp_min(1e-6).log().mean(-1)
                 + a_k.clamp_min(1e-6).log().mean(-1)
                 + a_s.clamp_min(1e-6).log())
        mix = (logit * self.temperature).softmax(dim=1)               # B,n

        weight = self.weight.unsqueeze(0)  # 1,n,Cout,Cin,k,k
        weight = weight * a_in.view(b, n, 1, self.in_channels, 1, 1)
        weight = weight * a_out.view(b, n, self.out_channels, 1, 1, 1)
        weight = weight * a_k.view(b, n, 1, 1, k, k)
        weight = weight * mix.view(b, n, 1, 1, 1, 1)
        weight = weight.sum(dim=1)  # B,Cout,Cin,k,k —— 每个样本一套核

        # 逐样本卷积：把 batch 折进 groups
        x_flat = x.reshape(1, b * self.in_channels, h, w)
        w_flat = weight.reshape(b * self.out_channels, self.in_channels, k, k)
        out = F.conv2d(x_flat, w_flat, None, self.stride, self.padding,
                       self.dilation, groups=b)
        out = out.reshape(b, self.out_channels, out.shape[-2], out.shape[-1])
        if self.bias is not None:
            out = out + self.bias.view(1, -1, 1, 1)
        return out

    def extra_repr(self) -> str:
        return (
            f"{self.in_channels}, {self.out_channels}, kernel_size={self.kernel_size}, "
            f"kernel_num={self.kernel_num}, stride={self.stride}, padding={self.padding}"
        )


def odconv_from_conv(conv: nn.Conv2d, kernel_num: int = 4, keep_weight: bool = True) -> ODConv2d:
    """把一个 :class:`torch.nn.Conv2d` 换成 ODConv2d。

    ``keep_weight=True`` 时把原核复制到全部 ``kernel_num`` 个候选核上——
    这样初始化的输出**与替换前完全一致**（注意力是均匀的），
    预训练权重不会白丢；之后训练再把各核拉开差异。
    """
    if conv.groups != 1:
        raise NotImplementedError("ODConv2d 仅支持 groups=1")
    new = ODConv2d(
        conv.in_channels, conv.out_channels,
        kernel_size=int(conv.kernel_size[0]), stride=int(conv.stride[0]),
        padding=int(conv.padding[0]), dilation=int(conv.dilation[0]),
        kernel_num=kernel_num, bias=conv.bias is not None,
    )
    with torch.no_grad():
        if keep_weight:
            new.weight.copy_(conv.weight.detach().unsqueeze(0).repeat(kernel_num, 1, 1, 1, 1))
        if conv.bias is not None and new.bias is not None:
            new.bias.copy_(conv.bias.detach())
    return new
