"""把即插即用模块装进现成骨干：注意力注入 / 卷积替换 / 前置 STN。

三种装配方式对应三种模块类型
----------------------------
| 模块类型 | 装配方式 | 函数 |
|----------|----------|------|
| 注意力（形状不变） | 包在 Conv2d 后面 | :func:`inject_attention` |
| 动态卷积（换层） | 替换 Conv2d 本身 | :func:`replace_conv` |
| 空间变换（前置） | 包在整个网络前面 | :func:`prepend_stn` |
| 融合（换 neck） | 手工替换 neck | 见 :mod:`.fusion`（不自动注入） |

**checkpoint 兼容性（最容易踩的坑）**
注入后参数名会变：``conv1.weight`` → ``conv1.conv.weight``，
旧的 checkpoint 直接 ``load_state_dict`` 会报 missing/unexpected keys。
本库的做法是把注入配置（``attn`` / ``conv`` / ``stn``）写进 checkpoint 元数据，
:func:`kunai_std.dl.train.load_checkpoint` 读元数据后按同样方式重建——
所以**用本库训练+推理不会出问题，但手写的 ckpt 需要用 ``strict=False`` 或自建映射**。

一句经验
--------
一次只加一种结构改动。同时加 STN + ODConv + 注意力，涨点了你也不知道是谁的功劳，
掉点了更不知道该删哪个。要发论文就做逐项消融，这在审稿人那里是必答题。
"""
from __future__ import annotations

import warnings

import torch
from torch import nn

from .attention import (
    GAM,
    CoordAttention,
    FANChannelAttention,
    SEAttention,
    SimAM,
    TripletAttention,
)
from .conv import odconv_from_conv
from .spatial import SpatialTransformer2d

#: 允许注入的注意力（名字 → 构造器）。全部满足"输入输出同形状"。
ATTENTION_BUILDERS = {
    "se": lambda c: SEAttention(c),
    "gam": lambda c: GAM(c),
    "ca": lambda c: CoordAttention(c),
    "simam": lambda c: SimAM(),
    "triplet": lambda c: TripletAttention(),
    "fan": lambda c: FANChannelAttention(c),
}

ATTENTION_ALIASES = {"coord": "ca", "coordatt": "ca", "none": None, "": None}


class AttentionConv(nn.Module):
    """``Conv2d`` 后接一个注意力模块（顺序不可颠倒：先卷积再重标定）。"""

    def __init__(self, conv: nn.Module, attn: nn.Module) -> None:
        super().__init__()
        self.conv = conv
        self.attn = attn

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.attn(self.conv(x))

    def extra_repr(self) -> str:  # pragma: no cover - 仅调试打印用
        return f"attn={type(self.attn).__name__}"


class StnModel(nn.Module):
    """STN + 骨干的包装器（STN 必须前置，见 :mod:`.spatial` 文档）。"""

    def __init__(self, backbone: nn.Module, in_channels: int, mode: str = "affine") -> None:
        super().__init__()
        self.stn = SpatialTransformer2d(in_channels, mode=mode)
        self.backbone = backbone

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone(self.stn(x))


def _leaves(model: nn.Module, cls: type) -> list[tuple[str, nn.Module]]:
    return [(n, m) for n, m in model.named_modules() if isinstance(m, cls)]


def _set_module(model: nn.Module, name: str, new: nn.Module) -> None:
    parent_name, _, attr = name.rpartition(".")
    parent = model.get_submodule(parent_name) if parent_name else model
    setattr(parent, attr, new)


def normalize_attn(attn: str | None) -> str | None:
    if attn is None:
        return None
    key = attn.lower().strip()
    key = ATTENTION_ALIASES.get(key, key)
    if key and key not in ATTENTION_BUILDERS:
        raise ValueError(f"不支持的注意力 {attn}，可选：{sorted(ATTENTION_BUILDERS)}")
    return key or None


def inject_attention(
    model: nn.Module,
    attn: str = "se",
    every: int = 1,
    min_channels: int = 8,
) -> nn.Module:
    """按顺序给每个 ``Conv2d`` 后面挂注意力（原地修改并返回同一对象）。

    Args:
        model: 任意含 ``Conv2d`` 的网络（torchvision 骨干、自建 CNN 都行）。
        attn: ``se`` / ``gam`` / ``ca`` / ``simam`` / ``triplet`` / ``fan``。
        every: 每 N 个卷积挂一次（2 表示隔一个挂一个，省参数与显存）。
        min_channels: 输出通道少于该值的卷积跳过（浅层小通道注意力意义不大，
            且 ``reduction`` 会把通道压到 1）。

    Returns:
        同一个 ``model``，便于链式调用。
    """
    key = normalize_attn(attn)
    if key is None:
        return model
    build = ATTENTION_BUILDERS[key]
    targets = _leaves(model, nn.Conv2d)
    n_hit = 0
    for i, (name, conv) in enumerate(targets):
        if i % max(every, 1) != 0 or conv.out_channels < min_channels:
            continue
        _set_module(model, name, AttentionConv(conv, build(conv.out_channels)))
        n_hit += 1
    if n_hit == 0:
        warnings.warn("没有任何卷积被注入注意力：检查 min_channels / every 设置", stacklevel=2)
    return model


def replace_conv(
    model: nn.Module,
    conv: str = "odconv",
    kernel_num: int = 4,
    min_channels: int = 32,
    max_channels: int | None = 512,
) -> nn.Module:
    """把 ``Conv2d`` 替换成动态卷积（目前只支持 ``odconv``）。

    Args:
        kernel_num: 每个卷积的候选核数。**参数量正比于它**，显存紧张就设 2。
        min_channels: 输出通道下限（小通道换动态核收益低、相对开销高）。
        max_channels: 输出通道上限，默认 512；深层 1024/2048 通道开动态核会爆显存。
    """
    if conv != "odconv":
        raise ValueError("replace_conv 目前只支持 'odconv'")
    n_hit = 0
    for name, c in _leaves(model, nn.Conv2d):
        if c.out_channels < min_channels:
            continue
        if max_channels is not None and c.out_channels > max_channels:
            continue
        if c.groups != 1:
            continue
        _set_module(model, name, odconv_from_conv(c, kernel_num=kernel_num))
        n_hit += 1
    if n_hit == 0:
        warnings.warn("没有卷积被替换：检查 min_channels / max_channels", stacklevel=2)
    return model


def prepend_stn(model: nn.Module, in_channels: int, mode: str = "affine") -> nn.Module:
    """在网络前面加 STN（返回包装后的新对象，不再原地改）。"""
    if isinstance(model, StnModel):
        return model
    return StnModel(model, in_channels, mode=mode)


def enhance_model(
    model: nn.Module,
    attn: str | None = None,
    conv: str | None = None,
    stn: bool = False,
    in_channels: int = 3,
    attn_every: int = 1,
    kernel_num: int = 4,
) -> nn.Module:
    """一次性装配：替换卷积 → 注入注意力 → 前置 STN（顺序有意如此）。

    替换卷积必须在注入注意力之前，否则注意力包住的旧卷积会被整体丢掉。
    """
    if conv:
        model = replace_conv(model, conv, kernel_num=kernel_num)
    if attn:
        model = inject_attention(model, attn, every=attn_every)
    if stn:
        model = prepend_stn(model, in_channels)
    return model


def describe(model: nn.Module) -> dict:
    """统计装配情况，便于在日志/论文里写清"加了什么"。"""
    types = [type(m).__name__ for m in model.modules()]
    return {
        "total_params": sum(p.numel() for p in model.parameters()),
        "trainable_params": sum(p.numel() for p in model.parameters() if p.requires_grad),
        "attention_convs": types.count("AttentionConv"),
        "odconv": types.count("ODConv2d"),
        "stn": types.count("StnModel"),
        "modules": sorted({t for t in types if t in
                           {"AttentionConv", "ODConv2d", "StnModel", "GAM", "SEAttention",
                            "CoordAttention", "SimAM", "TripletAttention",
                            "FANChannelAttention", "SpatialTransformer2d"}}),
    }
