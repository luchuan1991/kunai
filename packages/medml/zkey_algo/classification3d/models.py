# -*- coding: utf-8 -*-
"""
开源 3D 分类模型库（替代加密 zkey_algo.classification3d 模型 zoo）。

仅依赖公开库 torch + monai。统一输入约定：(B, C, D, H, W)，
其中 C=通道数，D=深度（切片数），H/W=空间尺寸。

支持的模型名（与原版 config 的 model_names 对齐）：
- ResNet 系列：resnet10/18/34/50/101/152/200（monai 自带）
- DenseNet 系列：DenseNet121/169/201/264（monai 自带）
- ShuffleNet（纯 torch 重写的 3D 版）
- SimpleViT / ViT（纯 torch 重写的 3D 视频 ViT，去 einops 依赖）
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

__all__ = ["build_model", "list_models"]


# --------------------------------------------------------------------------- #
# 1. MONAI 自带的 ResNet / DenseNet（公开实现，直接复用）
# --------------------------------------------------------------------------- #
def _build_monai_resnet(name, num_classes, in_channels):
    from monai.networks.nets import (
        resnet10, resnet18, resnet34, resnet50, resnet101, resnet152, resnet200,
    )
    fns = {
        "resnet10": resnet10, "resnet18": resnet18, "resnet34": resnet34,
        "resnet50": resnet50, "resnet101": resnet101, "resnet152": resnet152,
        "resnet200": resnet200,
    }
    if name not in fns:
        raise ValueError(f"不支持的 ResNet 模型名：{name}")
    return fns[name](spatial_dims=3, n_input_channels=in_channels, num_classes=num_classes)


def _build_monai_densenet(name, num_classes, in_channels):
    from monai.networks.nets import DenseNet121, DenseNet169, DenseNet201, DenseNet264
    fns = {
        "DenseNet121": DenseNet121, "DenseNet169": DenseNet169,
        "DenseNet201": DenseNet201, "DenseNet264": DenseNet264,
    }
    if name not in fns:
        raise ValueError(f"不支持的 DenseNet 模型名：{name}")
    return fns[name](spatial_dims=3, in_channels=in_channels, out_channels=num_classes)


# --------------------------------------------------------------------------- #
# 2. ShuffleNet3D（纯 torch，源自公开 ShuffleNet 的 3D 移植）
# --------------------------------------------------------------------------- #
def _conv_bn3d(inp, oup, stride):
    return nn.Sequential(
        nn.Conv3d(inp, oup, kernel_size=3, stride=stride, padding=1, bias=False),
        nn.BatchNorm3d(oup),
        nn.ReLU(inplace=True),
    )


def _channel_shuffle(x, groups):
    """[N,C,D,H,W] -> 通道重排。"""
    batchsize, num_channels, depth, height, width = x.size()
    channels_per_group = num_channels // groups
    x = x.view(batchsize, groups, channels_per_group, depth, height, width)
    x = x.permute(0, 2, 1, 3, 4, 5).contiguous()
    x = x.view(batchsize, num_channels, depth, height, width)
    return x


class _ShuffleBottleneck(nn.Module):
    def __init__(self, in_planes, out_planes, stride, groups):
        super().__init__()
        self.stride = stride
        self.groups = groups
        mid_planes = out_planes // 4
        if self.stride == 2:
            out_planes = out_planes - in_planes
        g = 1 if in_planes == 24 else groups
        self.conv1 = nn.Conv3d(in_planes, mid_planes, kernel_size=1, groups=g, bias=False)
        self.bn1 = nn.BatchNorm3d(mid_planes)
        self.conv2 = nn.Conv3d(mid_planes, mid_planes, kernel_size=3, stride=stride,
                               padding=1, groups=mid_planes, bias=False)
        self.bn2 = nn.BatchNorm3d(mid_planes)
        self.conv3 = nn.Conv3d(mid_planes, out_planes, kernel_size=1, groups=groups, bias=False)
        self.bn3 = nn.BatchNorm3d(out_planes)
        self.relu = nn.ReLU(inplace=True)
        if stride == 2:
            self.shortcut = nn.AvgPool3d(kernel_size=(2, 3, 3), stride=2, padding=(0, 1, 1))

    def forward(self, x):
        out = self.relu(self.bn1(self.conv1(x)))
        out = _channel_shuffle(out, self.groups)
        out = self.bn2(self.conv2(out))
        out = self.bn3(self.conv3(out))
        if self.stride == 2:
            out = self.relu(torch.cat([out, self.shortcut(x)], 1))
        else:
            out = self.relu(out + x)
        return out


class ShuffleNet3D(nn.Module):
    def __init__(self, groups=1, width_mult=1, num_classes=2, in_channels=1, **kwargs):
        super().__init__()
        self.num_classes = num_classes
        self.groups = groups
        num_blocks = [4, 8, 4]
        if groups == 1:
            out_planes = [24, 144, 288, 567]
        elif groups == 2:
            out_planes = [24, 200, 400, 800]
        elif groups == 3:
            out_planes = [24, 240, 480, 960]
        elif groups == 4:
            out_planes = [24, 272, 544, 1088]
        elif groups == 8:
            out_planes = [24, 384, 768, 1536]
        else:
            raise ValueError(f"不支持的 groups={groups}")
        out_planes = [int(i * width_mult) for i in out_planes]
        self.in_planes = out_planes[0]
        self.conv1 = _conv_bn3d(in_channels, self.in_planes, stride=(1, 2, 2))
        self.maxpool = nn.MaxPool3d(kernel_size=3, stride=2, padding=1)
        self.layer1 = self._make_layer(out_planes[1], num_blocks[0], groups)
        self.layer2 = self._make_layer(out_planes[2], num_blocks[1], groups)
        self.layer3 = self._make_layer(out_planes[3], num_blocks[2], groups)
        self.avgpool = nn.AdaptiveAvgPool3d((1, 1, 1))
        self.classifier = nn.Sequential(
            nn.Dropout(0.2),
            nn.Linear(out_planes[3], self.num_classes),
        )

    def _make_layer(self, out_planes, num_blocks, groups):
        layers = []
        for i in range(num_blocks):
            stride = 2 if i == 0 else 1
            layers.append(_ShuffleBottleneck(self.in_planes, out_planes, stride=stride, groups=groups))
            self.in_planes = out_planes
        return nn.Sequential(*layers)

    def forward(self, x):
        out = self.conv1(x)
        out = self.maxpool(out)
        out = self.layer1(out)
        out = self.layer2(out)
        out = self.layer3(out)
        out = self.avgpool(out)
        out = out.view(out.size(0), -1)
        return self.classifier(out)


# --------------------------------------------------------------------------- #
# 3. SimpleViT3D（纯 torch，去掉 einops 依赖的 3D 视频 ViT）
# --------------------------------------------------------------------------- #
def _posemb_sincos_3d(f, h, w, dim, temperature=10000, dtype=torch.float32, device="cpu"):
    """3D sin-cos 位置编码，返回 (f*h*w, dim)。"""
    z, y, x = torch.meshgrid(
        torch.arange(f, device=device),
        torch.arange(h, device=device),
        torch.arange(w, device=device),
        indexing="ij",
    )
    fourier_dim = dim // 6
    omega = torch.arange(fourier_dim, device=device) / max(fourier_dim - 1, 1)
    omega = 1.0 / (temperature ** omega)
    z = z.flatten()[:, None] * omega[None, :]
    y = y.flatten()[:, None] * omega[None, :]
    x = x.flatten()[:, None] * omega[None, :]
    pe = torch.cat((x.sin(), x.cos(), y.sin(), y.cos(), z.sin(), z.cos()), dim=1)
    pe = F.pad(pe, (0, dim - (fourier_dim * 6)))
    return pe.type(dtype)


class _SimpleViTFeedForward(nn.Module):
    def __init__(self, dim, hidden_dim):
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(dim), nn.Linear(dim, hidden_dim), nn.GELU(), nn.Linear(hidden_dim, dim),
        )

    def forward(self, x):
        return self.net(x)


class _SimpleViTAttention(nn.Module):
    def __init__(self, dim, heads=8, dim_head=64):
        super().__init__()
        inner_dim = dim_head * heads
        self.heads = heads
        self.scale = dim_head ** -0.5
        self.norm = nn.LayerNorm(dim)
        self.attend = nn.Softmax(dim=-1)
        self.to_qkv = nn.Linear(dim, inner_dim * 3, bias=False)
        self.to_out = nn.Linear(inner_dim, dim, bias=False)

    def forward(self, x):
        x = self.norm(x)
        q, k, v = self.to_qkv(x).chunk(3, dim=-1)
        b, n, _ = q.shape
        # 'b n (h d) -> b h n d'
        q = q.reshape(b, n, self.heads, -1).transpose(1, 2)
        k = k.reshape(b, n, self.heads, -1).transpose(1, 2)
        v = v.reshape(b, n, self.heads, -1).transpose(1, 2)
        dots = torch.matmul(q, k.transpose(-1, -2)) * self.scale
        attn = self.attend(dots)
        out = torch.matmul(attn, v)
        # 'b h n d -> b n (h d)'
        out = out.transpose(1, 2).reshape(b, n, -1)
        return self.to_out(out)


class _SimpleViTTransformer(nn.Module):
    def __init__(self, dim, depth, heads, dim_head, mlp_dim):
        super().__init__()
        self.norm = nn.LayerNorm(dim)
        self.layers = nn.ModuleList([])
        for _ in range(depth):
            self.layers.append(nn.ModuleList([
                _SimpleViTAttention(dim, heads=heads, dim_head=dim_head),
                _SimpleViTFeedForward(dim, mlp_dim),
            ]))

    def forward(self, x):
        for attn, ff in self.layers:
            x = attn(x) + x
            x = ff(x) + x
        return self.norm(x)


class SimpleViT3D(nn.Module):
    """3D 视频 ViT，输入 (B, C, F, H, W)，F=深度(帧)。"""

    def __init__(self, image_size, image_patch_size, frames, frame_patch_size,
                 num_classes, dim, depth, heads, mlp_dim, in_channels=1, dim_head=64,
                 dropout=0.0, emb_dropout=0.0, **kwargs):
        super().__init__()
        self.image_patch_size = image_patch_size
        self.frame_patch_size = frame_patch_size
        image_h, image_w = (image_size, image_size) if isinstance(image_size, int) else image_size
        patch_h = patch_w = image_patch_size
        assert image_h % patch_h == 0 and image_w % patch_w == 0, "图像尺寸须被 patch 整除"
        assert frames % frame_patch_size == 0, "帧数须被 frame patch 整除"
        self.nf = frames // frame_patch_size
        self.nh = image_h // patch_h
        self.nw = image_w // patch_w
        num_patches = self.nf * self.nh * self.nw
        patch_dim = in_channels * patch_h * patch_w * frame_patch_size
        self.norm1 = nn.LayerNorm(patch_dim)
        self.to_embed = nn.Linear(patch_dim, dim)
        self.norm2 = nn.LayerNorm(dim)
        self.transformer = _SimpleViTTransformer(dim, depth, heads, dim_head, mlp_dim)
        self.linear_head = nn.Linear(dim, num_classes)

    def forward(self, video):
        b, c, f, h, w = video.shape
        pf, p1, p2 = self.frame_patch_size, self.image_patch_size, self.image_patch_size
        # 'b c (f pf) (h p1) (w p2) -> b f h w (p1 p2 pf c)'
        x = video.reshape(b, c, self.nf, pf, self.nh, p1, self.nw, p2)
        x = x.permute(0, 2, 4, 6, 3, 5, 7, 1)  # b nf nh nw pf p1 p2 c
        x = x.reshape(b, self.nf * self.nh * self.nw, pf * p1 * p2 * c)
        x = self.norm1(x)
        x = self.to_embed(x)
        x = self.norm2(x)
        pe = _posemb_sincos_3d(self.nf, self.nh, self.nw, x.shape[-1],
                               device=x.device, dtype=x.dtype)
        x = x + pe.unsqueeze(0)
        x = self.transformer(x)
        x = x.mean(dim=1)
        return self.linear_head(x)


# --------------------------------------------------------------------------- #
# 构建入口
# --------------------------------------------------------------------------- #
def list_models():
    return [
        "resnet10", "resnet18", "resnet34", "resnet50", "resnet101", "resnet152", "resnet200",
        "DenseNet121", "DenseNet169", "DenseNet201", "DenseNet264",
        "ShuffleNet", "SimpleViT", "ViT", "CCT",
    ]


def build_model(model_name, num_classes=2, in_channels=1, vit_settings=None, **kwargs):
    """按名称构建 3D 分类模型。

    参数：
        model_name   —— resnet*/DenseNet*/ShuffleNet/SimpleViT/ViT/CCT
        num_classes  —— 类别数
        in_channels  —— 输入通道数（CT 单通道=1）
        vit_settings —— ViT 系列所需的字典（image_size/frames/image_patch_size/
                        frame_patch_size/dim/depth/heads/mlp_dim）
    返回 nn.Module（未 .to(device)）。
    """
    name = str(model_name)
    low = name.lower()

    if low.startswith("resnet"):
        return _build_monai_resnet(low, num_classes, in_channels)

    if low.startswith("densenet"):
        # monai DenseNet 首字母大写规范
        canon = "DenseNet" + name[len("densenet"):] if name[:8].lower() == "densenet" else name
        return _build_monai_densenet(canon, num_classes, in_channels)

    if low == "shufflenet":
        return ShuffleNet3D(num_classes=num_classes, in_channels=in_channels, **kwargs)

    if low in ("simplevit", "vit", "cct"):
        vs = dict(vit_settings or {})
        vs.setdefault("image_size", 64)
        vs.setdefault("image_patch_size", 16)
        vs.setdefault("frames", 48)
        vs.setdefault("frame_patch_size", 2)
        vs.setdefault("dim", 1024)
        vs.setdefault("depth", 6)
        vs.setdefault("heads", 8)
        vs.setdefault("mlp_dim", 2048)
        vs.setdefault("in_channels", in_channels)
        vs.setdefault("num_classes", num_classes)
        return SimpleViT3D(**vs)

    raise ValueError(f"不支持的 3D 模型名：{model_name}")
