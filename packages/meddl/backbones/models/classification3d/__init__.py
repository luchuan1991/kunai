# -*- coding: UTF-8 -*-

from .DenseNet import DenseNet121, DenseNet201, DenseNet169, DenseNet264

from .resnet import ResNet, resnet10, resnet18, resnet34, resnet50, resnet101, resnet152, resnet200
from .ShuffleNet import ShuffleNet
from .EfficientNet import EfficientNet3D
from meddl.backbones.models.vits.cct_3d import CCT
from meddl.backbones.models.vits.vit_3d import ViT
from meddl.backbones.models.vits.simple_vit_3d import SimpleViT

# zkey_pretrained.classification3d.unet 依赖已剥离的 Zkey 加密模块
# （meddl.backbones.core.encrypt.security.load_zkey），属历史遗留，优雅降级跳过。
try:
    from meddl.backbones.models.zkey_pretrained.classification3d.unet import UNetClassification
except ImportError as _e:
    UNetClassification = None  # type: ignore[assignment]
# from .resnet import resnet18 as resnet18_3d
