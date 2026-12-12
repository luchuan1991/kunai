"""模型构建：torchvision 预训练骨干 + 自定义小 CNN 兜底。

设计考虑
--------
* **单通道医学影像**：把第一层卷积的权重在通道维求平均，保留预训练信息
  （比随机初始化好，是迁移学习在灰度图上的常规做法）
* **无 torchvision 时**：退回 4 层小 CNN，保证流程能跑通（精度会低，仅用于验证管线）
* **不改设备语义**：模型只在 CPU 上构建，由训练脚本统一 ``.to(device)``
"""
from __future__ import annotations

VISION_ZOO = {
    "resnet18": 512, "resnet34": 512, "resnet50": 2048,
    "densenet121": 1024, "efficientnet_b0": 1280,
}

SUPPORTED = sorted(VISION_ZOO)


def _adapt_first_conv(conv, in_channels: int):
    """把 3 通道首层卷积改成 ``in_channels`` 通道（权重沿通道维平均）。"""
    import torch

    if conv.in_channels == in_channels:
        return conv
    weight = conv.weight.data
    new = torch.nn.Conv2d(
        in_channels, conv.out_channels, kernel_size=conv.kernel_size,
        stride=conv.stride, padding=conv.padding, bias=conv.bias is not None,
    )
    with torch.no_grad():
        if in_channels == 1:
            new.weight.copy_(weight.mean(dim=1, keepdim=True))
        else:
            # 少数通道：循环取前几张、求平均
            idx = [i % weight.shape[1] for i in range(in_channels)]
            new.weight.copy_(weight[:, idx].mean(dim=1, keepdim=True).repeat(1, in_channels, 1, 1))
        if conv.bias is not None:
            new.bias.copy_(conv.bias)
    return new


def build_model(
    name: str = "resnet18",
    num_classes: int = 2,
    in_channels: int = 3,
    pretrained: bool = False,
    attn: str | None = None,
    attn_every: int = 1,
    conv: str | None = None,
    stn: bool = False,
    kernel_num: int = 4,
):
    """构建分类模型。``pretrained`` 为 True 时需要能访问权重缓存或本地权重文件。

    即插即用装配（见 :mod:`kunai_std.dl.pnp`）
    ------------------------------------------
    ``attn``：给每个卷积后挂注意力（``se`` / ``gam`` / ``ca`` / ``simam`` /
    ``triplet`` / ``fan``）；``conv="odconv"`` 把卷积换成动态卷积；
    ``stn=True`` 前置空间变换网络。三者可组合，但**一次只建议开一种**，
    否则消融实验没法归因。

    注意：注入后参数名会变（``conv1.weight`` → ``conv1.conv.weight``），
    自带的 checkpoint 元数据会记录这些配置，用 :func:`load_checkpoint` 重建即可。
    """
    import torch

    name = name.lower()
    try:
        import torchvision.models as tvm
    except ImportError:
        # 没有 torchvision 时**不能**对任意名字都返回 _small_cnn：
        # 前端选 "不存在的网络" 也会拿到一个能跑的模型，用户以为装上了那个骨干。
        # 正确做法是照常校验名字，只有已知骨干才降级，并且要能看出来降级了。
        if name not in VISION_ZOO:
            raise ValueError(
                f"不支持的骨干 {name}，可选：{SUPPORTED}"
                "（当前环境未安装 torchvision，只提供内置 _small_cnn 兜底）")
        model = _small_cnn(num_classes, in_channels)
        return _enhance(model, attn, attn_every, conv, stn, in_channels, kernel_num)

    if name not in VISION_ZOO:
        raise ValueError(f"不支持的骨干 {name}，可选：{SUPPORTED}")

    weights = None
    if pretrained:
        try:
            weights = "DEFAULT"
        except Exception:  # pragma: no cover
            weights = None
    try:
        model = getattr(tvm, name)(weights=weights)
    except Exception:
        model = getattr(tvm, name)(weights=None)

    if name.startswith("resnet"):
        model.conv1 = _adapt_first_conv(model.conv1, in_channels)
        model.fc = torch.nn.Linear(model.fc.in_features, num_classes)
    elif name.startswith("densenet"):
        model.features.conv0 = _adapt_first_conv(model.features.conv0, in_channels)
        model.classifier = torch.nn.Linear(model.classifier.in_features, num_classes)
    elif name.startswith("efficientnet"):
        model.features[0][0] = _adapt_first_conv(model.features[0][0], in_channels)
        model.classifier[-1] = torch.nn.Linear(model.classifier[-1].in_features, num_classes)
    return _enhance(model, attn, attn_every, conv, stn, in_channels, kernel_num)


def _enhance(model, attn, attn_every, conv, stn, in_channels, kernel_num):
    """按需装配即插即用模块；全部为 None/False 时原样返回（零开销）。"""
    if not (attn or conv or stn):
        return model
    from .pnp.inject import enhance_model

    return enhance_model(model, attn=attn, conv=conv, stn=stn, in_channels=in_channels,
                         attn_every=attn_every, kernel_num=kernel_num)


def _small_cnn(num_classes: int, in_channels: int):
    """无 torchvision 时的兜底网络（4 个卷积块 + 全局池化）。"""
    import torch

    return torch.nn.Sequential(
        torch.nn.Conv2d(in_channels, 32, 3, padding=1), torch.nn.BatchNorm2d(32), torch.nn.ReLU(),
        torch.nn.MaxPool2d(2),
        torch.nn.Conv2d(32, 64, 3, padding=1), torch.nn.BatchNorm2d(64), torch.nn.ReLU(),
        torch.nn.MaxPool2d(2),
        torch.nn.Conv2d(64, 128, 3, padding=1), torch.nn.BatchNorm2d(128), torch.nn.ReLU(),
        torch.nn.MaxPool2d(2),
        torch.nn.Conv2d(128, 256, 3, padding=1), torch.nn.BatchNorm2d(256), torch.nn.ReLU(),
        torch.nn.AdaptiveAvgPool2d(1), torch.nn.Flatten(),
        torch.nn.Linear(256, num_classes),
    )


def count_params(model) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)
