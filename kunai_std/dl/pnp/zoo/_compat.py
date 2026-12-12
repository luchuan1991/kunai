"""timm 工具函数垫片：让上游 82 个模块**不装 timm 也能跑**。

为什么需要它
------------
上游代码（External-Attention-pytorch）大量 `from timm.models.layers import DropPath, to_2tuple,
trunc_normal_`。timm 是训练框架级别的依赖（几十 MB，且版本漂移严重：`timm.models.layers`
在 1.0 被移到 `timm.layers`，`timm.models.helpers.load_pretrained` 已删除）。
为了"迁进来就能跑、且不把 timm 塞进医院内网"，这里按 timm 的**语义**重写了上游真正用到的
几个工具函数。

边界（必须知道）
----------------
* 这里**不是** timm 的替代品：ViT/DeiT/Swin 等整模型仍需要真 timm，相关模块在清单里标
  `needs=timm`，不做假兼容。
* `load_pretrained` 被改成**空实现**（只返回模型）：内网环境不应静默联网下载权重。
  需要预训练权重请显式传 `pretrained_cfg` 并自行加载。
* `register_model` 是本地注册表，不会污染 timm 的全局 registry。

正确性保证：每个函数的行为由上游自带的自测块验证（`python -m kunai_std.dl.pnp.zoo._check`），
不是"看起来像"就算。
"""
from __future__ import annotations

import math
import warnings
from itertools import repeat

import torch
from torch import nn

__all__ = [
    "to_2tuple", "to_ntuple", "trunc_normal_", "DropPath", "Mlp", "PatchEmbed",
    "SqueezeExcite", "register_model", "load_pretrained", "_cfg",
    "IMAGENET_DEFAULT_MEAN", "IMAGENET_DEFAULT_STD",
    "IMAGENET_INCEPTION_MEAN", "IMAGENET_INCEPTION_STD",
    "LOCAL_MODELS",
]

#: ImageNet 归一化常量（与 timm 一致，供上游 `pretrained_cfg` 使用）
IMAGENET_DEFAULT_MEAN = (0.485, 0.456, 0.406)
IMAGENET_DEFAULT_STD = (0.229, 0.224, 0.225)
IMAGENET_INCEPTION_MEAN = (0.5, 0.5, 0.5)
IMAGENET_INCEPTION_STD = (0.5, 0.5, 0.5)
IMAGENET_DPN_MEAN = (124 / 255, 117 / 255, 104 / 255)
IMAGENET_DPN_STD = tuple([1 / (0.0167 * 255)] * 3)

#: `@register_model` 注册进来的模型（name → 可调用）
LOCAL_MODELS: dict[str, object] = {}


def to_2tuple(x):
    """int → (x, x)；可迭代 → tuple(x)。与 timm 语义一致。"""
    if isinstance(x, int):
        return (x, x)
    return tuple(x)


def to_ntuple(n: int):
    """返回"把标量扩成 n 元组"的函数（timm 同名工具）。"""

    def _ntuple(x):
        if isinstance(x, int):
            return tuple(repeat(x, n))
        return tuple(x)

    return _ntuple


def _no_grad_trunc_normal_(tensor, mean, std, a, b):
    """截断正态初始化（timm 同名实现的等价版本）。"""

    def norm_cdf(x):
        return (1.0 + math.erf(x / math.sqrt(2.0))) / 2.0

    with torch.no_grad():
        lo = norm_cdf((a - mean) / std)
        hi = norm_cdf((b - mean) / std)
        tensor.uniform_(2 * lo - 1, 2 * hi - 1)
        tensor.erfinv_()
        tensor.mul_(std * math.sqrt(2.0))
        tensor.add_(mean)
        tensor.clamp_(min=a, max=b)
        return tensor


def trunc_normal_(tensor, mean: float = 0.0, std: float = 1.0, a: float = -2.0, b: float = 2.0):
    """截断正态初始化（ViT 系默认用 std=0.02）。"""
    return _no_grad_trunc_normal_(tensor, mean, std, a, b)


class DropPath(nn.Module):
    """Stochastic depth（逐样本随机丢弃整个残差分支）。"""

    def __init__(self, drop_prob: float | None = None) -> None:
        super().__init__()
        self.drop_prob = float(drop_prob or 0.0)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if self.drop_prob == 0.0 or not self.training:
            return x
        keep = 1.0 - self.drop_prob
        shape = (x.shape[0],) + (1,) * (x.ndim - 1)
        mask = keep + torch.rand(shape, dtype=x.dtype, device=x.device)
        return x.div(keep) * mask.floor_()

    def extra_repr(self) -> str:  # pragma: no cover
        return f"drop_prob={round(self.drop_prob, 3):0.3f}"


class Mlp(nn.Module):
    """ViT 的前馈层（Linear → GELU → Dropout → Linear → Dropout）。"""

    def __init__(
        self,
        in_features: int,
        hidden_features: int | None = None,
        out_features: int | None = None,
        act_layer=nn.GELU,
        drop: float = 0.0,
    ) -> None:
        super().__init__()
        out_features = out_features or in_features
        hidden_features = hidden_features or in_features
        self.fc1 = nn.Linear(in_features, hidden_features)
        self.act = act_layer()
        self.fc2 = nn.Linear(hidden_features, out_features)
        self.drop = nn.Dropout(drop)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.drop(self.fc2(self.drop(self.act(self.fc1(x)))))


class PatchEmbed(nn.Module):
    """图像切块嵌入（timm 0.6 签名）。

    ``flatten=True`` 返回 ``(B, N, C)``；``False`` 返回 ``(B, C, H', W')``。
    """

    def __init__(
        self,
        img_size: int = 224,
        patch_size: int = 16,
        in_chans: int = 3,
        embed_dim: int = 768,
        norm_layer=None,
        flatten: bool = True,
        bias: bool = True,
    ) -> None:
        super().__init__()
        img_size = to_2tuple(img_size)
        patch_size = to_2tuple(patch_size)
        self.img_size = img_size
        self.patch_size = patch_size
        self.grid_size = (img_size[0] // patch_size[0], img_size[1] // patch_size[1])
        self.num_patches = self.grid_size[0] * self.grid_size[1]
        self.flatten = flatten
        self.proj = nn.Conv2d(in_chans, embed_dim, kernel_size=patch_size,
                              stride=patch_size, bias=bias)
        self.norm = norm_layer(embed_dim) if norm_layer else nn.Identity()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.proj(x)
        if self.flatten:
            x = x.flatten(2).transpose(1, 2)  # B,C,H,W → B,N,C
        return self.norm(x)


class SqueezeExcite(nn.Module):
    """EfficientNet 里的 SE 模块（timm `efficientnet_blocks.SqueezeExcite`）。"""

    def __init__(
        self,
        in_chs: int,
        rd_ratio: float = 0.25,
        rd_channels: int | None = None,
        rd_divisor: int = 8,
        act_layer=nn.ReLU,
        gate_layer=nn.Sigmoid,
        **_,
    ) -> None:
        super().__init__()
        rd_chs = rd_channels or max(1, int(in_chs * rd_ratio + 0.5) // rd_divisor * rd_divisor)
        self.conv_reduce = nn.Conv2d(in_chs, rd_chs, 1, bias=True)
        self.act1 = act_layer(inplace=True)
        self.conv_expand = nn.Conv2d(rd_chs, in_chs, 1, bias=True)
        self.gate = gate_layer()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        s = x.mean((2, 3), keepdim=True)
        s = self.conv_expand(self.act1(self.conv_reduce(s)))
        return x * self.gate(s)


def register_model(fn=None, **_):
    """注册模型到本地表（不触碰 timm 全局 registry）。支持有无括号两种写法。"""

    def _wrap(f):
        LOCAL_MODELS[f.__name__.lower()] = f
        return f

    return _wrap if fn is None else _wrap(fn)


def load_pretrained(model, cfg=None, num_classes: int = 1000, in_chans: int = 3, **_):
    """空实现：内网不联网拉权重。

    上游代码用它加载 ImageNet 预训练权重；kunai 的立场是**显式**加载
    （自己下载好权重后 `load_state_dict`），避免内网环境下静默卡在下载或偷偷出网。
    """
    if cfg is not None and num_classes != 1000:
        warnings.warn("load_pretrained 为本地空实现：未加载任何预训练权重", stacklevel=2)
    return model


def _cfg(url: str = "", **kwargs):
    """构造 `pretrained_cfg` 字典（字段与 timm 对齐，缺省值一致）。"""
    default = {
        "url": url,
        "num_classes": 1000,
        "input_size": (3, 224, 224),
        "pool_size": None,
        "crop_pct": 0.9,
        "interpolation": "bicubic",
        "mean": IMAGENET_DEFAULT_MEAN,
        "std": IMAGENET_DEFAULT_STD,
        "first_conv": "patch_embed.proj",
        "classifier": "head",
    }
    default.update(kwargs)
    return default
