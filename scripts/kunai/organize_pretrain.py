# -*- coding: UTF-8 -*-
"""
organize_pretrain.py — kunai 预训练权重大本营（Model Hub）重组脚本

功能：
  1. 将 pretrain/ 下 27 个散落的权重文件，按"架构族 / 任务"移动到分类子目录；
  2. 规范化文件名（kebab-case：<arch>_<variant>_<source>.pth）；
  3. 计算 sha256，生成 MANIFEST.json（机器可读索引 + 加载配置）；
  4. 将非权重文件 distutils-precedence.pth 隔离到 _archive/pretrain_stray/。

设计原则（对齐平台）：
  - 同盘 mv 为元数据重命名，瞬时且安全，不涉及数据拷贝；
  - 脚本幂等：源文件不存在或目标已存在则跳过；
  - MANIFEST 是权重大本营的"单一事实源"，loader 与文档均以其为准。

用法：
  python scripts/organize_pretrain.py            # 执行重组 + 生成 MANIFEST
  python scripts/organize_pretrain.py --check    # 仅校验，不移动
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

# ---------------------------------------------------------------------------
# 路径约定
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]          # E:/kunai
PRETRAIN = ROOT / "pretrain"
ARCHIVE_STRAY = ROOT / "_archive" / "pretrain_stray"

# ---------------------------------------------------------------------------
# 映射：原始文件名 -> (规范化相对路径, MANIFEST 元数据)
# 相对路径均相对于 pretrain/ 目录。
# params_mb / input_size 标注为 "approx" 的来自公开架构规格，
# 标注为 "unknown" 的为自定义权重，需加载后解析（严谨性优先，不臆造）。
# ---------------------------------------------------------------------------
MAPPING: list[tuple[str, str, dict]] = [
    # ---- CNN 图像分类 backbone ----
    ("AlexNet.pth", "classification/cnn/alexnet/alexnet.pth", dict(
        key="alexnet", architecture="AlexNet (自定义，首层 48 通道)", family="cnn", task="image-classification",
        source="自定义（5 类，非标准结构）", dataset="未知", input_size=[3, 227, 227],
        num_classes=5, params_mb="unknown (需加载解析)",
        notes="自定义 5 类 AlexNet 变体：首层 48 通道（非标准 64）、classifier 4608→2048→2048→5，非 torchvision ImageNet 官方权重。")),
    ("vgg16Net.pth", "classification/cnn/vgg/vgg16.pth", dict(
        key="vgg16", architecture="VGG-16", family="cnn", task="image-classification",
        source="自定义（5 类）", dataset="未知", input_size=[3, 224, 224],
        num_classes=5, params_mb="approx 138.4",
        notes="13 卷积 + 3 全连接的 VGG-16 架构，但末层 classifier.6 为 5 类输出（非 ImageNet 1000 类），属自定义训练权重。")),
    ("googleNet.pth", "classification/cnn/googlenet/googlenet.pth", dict(
        key="googlenet", architecture="GoogLeNet (Inception v1)", family="cnn", task="image-classification",
        source="自定义（5 类，旧版结构）", dataset="未知", input_size=[3, 224, 224],
        num_classes=5, params_mb="approx 6.6",
        notes="旧版 GoogLeNet 结构（conv1.conv 命名）+ 5 类输出（fc/aux 均为 5 类），非 torchvision ImageNet 官方权重。")),
    ("resNet34.pth", "classification/cnn/resnet/resnet34.pth", dict(
        key="resnet34", architecture="ResNet-34", family="cnn", task="image-classification",
        source="自定义（5 类）", dataset="未知", input_size=[3, 224, 224],
        num_classes=5, params_mb="approx 21.8",
        notes="2D ResNet-34 架构，末层 fc 为 5 类输出（非 ImageNet 1000 类），属自定义训练权重；区别于 resnet34_torchvision 官方权重。")),
    ("resnet34-333f7ec4.pth", "classification/cnn/resnet/resnet34_torchvision.pth", dict(
        key="resnet34_torchvision", architecture="ResNet-34", family="cnn", task="image-classification",
        source="torchvision 官方 (hash 333f7ec4)", dataset="ImageNet-1k", input_size=[3, 224, 224],
        num_classes=1000, params_mb="approx 21.8",
        notes="torchvision 官方发布权重（文件名含官方校验哈希 333f7ec4），1000 类 ImageNet，加载已验证通过；与 resnet34.pth（5 类自定义）区分存放。")),
    # ---- 2D 官方权重（torchvision ImageNet，可一键加载）----
    ("resnet18.pth", "classification/cnn/resnet/resnet18.pth", dict(
        key="resnet18", architecture="ResNet-18", family="cnn", task="image-classification",
        source="torchvision (ImageNet-1k)", dataset="ImageNet-1k", input_size=[3, 224, 224],
        num_classes=1000, params_mb="approx 11.7",
        notes="torchvision 官方 2D ImageNet 权重（hash f37072fd），最常用轻量 backbone，医学影像迁移学习首选基线。")),
    ("resnet50.pth", "classification/cnn/resnet/resnet50.pth", dict(
        key="resnet50", architecture="ResNet-50", family="cnn", task="image-classification",
        source="torchvision (ImageNet-1k)", dataset="ImageNet-1k", input_size=[3, 224, 224],
        num_classes=1000, params_mb="approx 25.6",
        notes="torchvision 官方 2D ImageNet 权重（hash 0676ba61），深度残差标准 backbone。")),
    ("resnet101.pth", "classification/cnn/resnet/resnet101.pth", dict(
        key="resnet101", architecture="ResNet-101", family="cnn", task="image-classification",
        source="torchvision (ImageNet-1k)", dataset="ImageNet-1k", input_size=[3, 224, 224],
        num_classes=1000, params_mb="approx 44.5",
        notes="torchvision 官方 2D ImageNet 权重（hash 63fe2227），更深残差网络。")),
    ("resnet152.pth", "classification/cnn/resnet/resnet152.pth", dict(
        key="resnet152", architecture="ResNet-152", family="cnn", task="image-classification",
        source="torchvision (ImageNet-1k)", dataset="ImageNet-1k", input_size=[3, 224, 224],
        num_classes=1000, params_mb="approx 60.2",
        notes="torchvision 官方 2D ImageNet 权重（hash 394f9c45），极深残差网络。")),

    # ---- 3D backbone（疑似 MedicalNet/Med3D，非 2D，重命名 *_3d 区分）----
    ("resnet10_3d.pth", "classification/cnn/resnet/resnet10_3d.pth", dict(
        key="resnet10_3d", architecture="ResNet-10 (3D backbone)", family="cnn", task="volume-classification",
        source="第三方 3D 医学影像预训练（疑似 MedicalNet/Med3D）", dataset="未知（3D 医学体数据，单通道）",
        input_size="[1, D, H, W]", num_classes="无分类头 (backbone)", params_mb="unknown (需加载解析)",
        notes="3D ResNet-10 backbone：conv1 为 3D 卷积 (64,1,7,7,7)、单通道、无 fc 分类头、含 DataParallel module. 前缀；疑似 MedicalNet/Med3D 迁移学习 backbone。")),
    ("resnet18_3d.pth", "classification/cnn/resnet/resnet18_3d.pth", dict(
        key="resnet18_3d", architecture="ResNet-18 (3D backbone)", family="cnn", task="volume-classification",
        source="第三方 3D 医学影像预训练（疑似 MedicalNet/Med3D）", dataset="未知（3D 医学体数据，单通道）",
        input_size="[1, D, H, W]", num_classes="无分类头 (backbone)", params_mb="unknown (需加载解析)",
        notes="3D ResNet-18 backbone：conv1 为 3D 卷积 (64,1,7,7,7)、单通道、无 fc、含 module. 前缀；疑似 MedicalNet/Med3D。")),
    ("resnet50_3d.pth", "classification/cnn/resnet/resnet50_3d.pth", dict(
        key="resnet50_3d", architecture="ResNet-50 (3D backbone)", family="cnn", task="volume-classification",
        source="第三方 3D 医学影像预训练（疑似 MedicalNet/Med3D）", dataset="未知（3D 医学体数据，单通道）",
        input_size="[1, D, H, W]", num_classes="无分类头 (backbone)", params_mb="unknown (需加载解析)",
        notes="3D ResNet-50 backbone：conv1 为 3D 卷积 (64,1,7,7,7)、单通道、无 fc、含 module. 前缀；疑似 MedicalNet/Med3D。")),
    ("resnet101_3d.pth", "classification/cnn/resnet/resnet101_3d.pth", dict(
        key="resnet101_3d", architecture="ResNet-101 (3D backbone)", family="cnn", task="volume-classification",
        source="第三方 3D 医学影像预训练（疑似 MedicalNet/Med3D）", dataset="未知（3D 医学体数据，单通道）",
        input_size="[1, D, H, W]", num_classes="无分类头 (backbone)", params_mb="unknown (需加载解析)",
        notes="3D ResNet-101 backbone：conv1 为 3D 卷积 (64,1,7,7,7)、单通道、无 fc、含 module. 前缀；疑似 MedicalNet/Med3D。")),
    ("resnet152_3d.pth", "classification/cnn/resnet/resnet152_3d.pth", dict(
        key="resnet152_3d", architecture="ResNet-152 (3D backbone)", family="cnn", task="volume-classification",
        source="第三方 3D 医学影像预训练（疑似 MedicalNet/Med3D）", dataset="未知（3D 医学体数据，单通道）",
        input_size="[1, D, H, W]", num_classes="无分类头 (backbone)", params_mb="unknown (需加载解析)",
        notes="3D ResNet-152 backbone：conv1 为 3D 卷积 (64,1,7,7,7)、单通道、无 fc、含 module. 前缀；疑似 MedicalNet/Med3D。")),
    ("resnet200_3d.pth", "classification/cnn/resnet/resnet200_3d.pth", dict(
        key="resnet200_3d", architecture="ResNet-200 (3D backbone)", family="cnn", task="volume-classification",
        source="第三方 3D 医学影像预训练（疑似 MedicalNet/Med3D）", dataset="未知（3D 医学体数据，单通道）",
        input_size="[1, D, H, W]", num_classes="无分类头 (backbone)", params_mb="unknown (需加载解析)",
        notes="3D ResNet-200 backbone：conv1 为 3D 卷积 (64,1,7,7,7)、单通道、无 fc、含 module. 前缀；疑似 MedicalNet/Med3D。")),
    ("densenet121.pth", "classification/cnn/densenet/densenet121.pth", dict(
        key="densenet121", architecture="DenseNet-121", family="cnn", task="image-classification",
        source="torchvision (ImageNet-1k)", dataset="ImageNet-1k", input_size=[3, 224, 224],
        num_classes=1000, params_mb="approx 8.0",
        notes="密集连接，参数效率高，医学影像分类常用。sha256 与官方一致；但为旧版 torchvision 格式（conv.N/norm.N 命名、无 num_batches_tracked），加载需键重映射。")),
    ("densenet161.pth", "classification/cnn/densenet/densenet161.pth", dict(
        key="densenet161", architecture="DenseNet-161", family="cnn", task="image-classification",
        source="torchvision (ImageNet-1k)", dataset="ImageNet-1k", input_size=[3, 224, 224],
        num_classes=1000, params_mb="approx 28.7",
        notes="更大密集网络，容量与精度权衡更优。sha256 与官方一致；但为旧版 torchvision 格式（conv.N/norm.N 命名、无 num_batches_tracked），加载需键重映射。")),
    ("densenet169.pth", "classification/cnn/densenet/densenet169.pth", dict(
        key="densenet169", architecture="DenseNet-169", family="cnn", task="image-classification",
        source="torchvision (ImageNet-1k)", dataset="ImageNet-1k", input_size=[3, 224, 224],
        num_classes=1000, params_mb="approx 14.1",
        notes="中等密集网络，介于 121 与 161 之间。sha256 与官方一致；但为旧版 torchvision 格式（conv.N/norm.N 命名、无 num_batches_tracked），加载需键重映射。")),

    # ---- Transformer backbone ----
    ("vit3d.pth", "classification/transformer/vit3d/vit3d.pth", dict(
        key="vit3d", architecture="ViT-3D (3D Vision Transformer)", family="transformer",
        task="volume-classification", source="自定义 / 3D 影像预训练", dataset="未知 (3D 体数据)",
        input_size="[C, D, H, W] 待解析", num_classes=2,
        params_mb="unknown (需加载解析)",
        notes="3D 视觉 Transformer，对应 meddl/backbones/models/vits/vit_3d.py；文件为训练 checkpoint（含 model/optimizer/epoch），model 含 image_encoder(768 维)+fc，末层 fc 为 2 类输出。")),

    # ---- 目标检测（MTCNN 人脸检测）----
    ("PNet.pth", "detection/mtcnn/pnet.pth", dict(
        key="mtcnn_pnet", architecture="MTCNN-PNet", family="cnn", task="face-detection",
        source="第三方 (MTCNN 官方)", dataset="WIDER Face + CelebA", input_size=[3, 12, 12],
        num_classes="proposal + bbox + landmark", params_mb="tiny (<0.1)",
        notes="MTCNN 提议网络，生成候选窗口。")),
    ("RNet.pth", "detection/mtcnn/rnet.pth", dict(
        key="mtcnn_rnet", architecture="MTCNN-RNet", family="cnn", task="face-detection",
        source="第三方 (MTCNN 官方)", dataset="WIDER Face + CelebA", input_size=[3, 24, 24],
        num_classes="refine bbox + landmark", params_mb="tiny (<0.1)",
        notes="MTCNN  refine 网络，过滤误检并微调框。")),
    ("ONet.pth", "detection/mtcnn/onet.pth", dict(
        key="mtcnn_onet", architecture="MTCNN-ONet", family="cnn", task="face-detection",
        source="第三方 (MTCNN 官方)", dataset="WIDER Face + CelebA", input_size=[3, 48, 48],
        num_classes="final bbox + 5-pt landmark", params_mb="tiny (~1.5MB)",
        notes="MTCNN 输出网络，输出最终框与五点 landmarks；可用于人脸对齐预处理。")),

    # ---- 分割 ----
    ("sam_vit_h_4b8939.pth", "segmentation/sam/sam_vit_h.pth", dict(
        key="sam_vit_h", architecture="SAM ViT-H (Segment Anything)", family="transformer",
        task="promptable-segmentation", source="Meta FAIR 官方 (hash 4b8939)",
        dataset="SA-1B", input_size=[3, 1024, 1024], num_classes="promptable mask",
        params_mb="approx 641 (image encoder)",
        notes="基础分割模型，对应 meddl/backbones 的 segmentation 体系；可零样本迁移到医学影像分割。")),
    ("TRY_2_UNET_SIMPEL_NP_1.pth", "segmentation/unet/unet_basic.pth", dict(
        key="unet_basic", architecture="U-Net (down/up 结构，自定义)", family="cnn", task="semantic-segmentation",
        source="自定义 / 训练产物", dataset="未知 (推测 2D 医学影像)", input_size="[3, H, W]",
        num_classes="unknown", params_mb="unknown (需加载解析)",
        notes="自定义 2D U-Net（down/up 命名结构、in_channels=3），非 meddl 的 MONAI 风格 UNet；原文件名 TRY_2_UNET_SIMPEL_NP_1，用于医学影像分割基线。")),

    # ---- 超分辨率 ----
    ("RCAN_BIX2.pt", "super_resolution/rcan/rcan_x2.pt", dict(
        key="rcan_x2", architecture="RCAN (Residual Channel Attention) x2", family="cnn",
        task="super-resolution", source="第三方 (RCAN 官方)", dataset="DIV2K (推测)",
        input_size="[3, H, W]", num_classes="x2 upscale", params_mb="unknown (需加载解析)",
        notes="残差通道注意力超分，2 倍放大；可用于低分辨率病理/影像增强。")),
    ("RCAN_BIX4.pt", "super_resolution/rcan/rcan_x4.pt", dict(
        key="rcan_x4", architecture="RCAN (Residual Channel Attention) x4", family="cnn",
        task="super-resolution", source="第三方 (RCAN 官方)", dataset="DIV2K (推测)",
        input_size="[3, H, W]", num_classes="x4 upscale", params_mb="unknown (需加载解析)",
        notes="残差通道注意力超分，4 倍放大；同上，用于影像超分预处理。")),

    # ---- 生成式 / GAN ----
    ("patch_GAN.pth", "generative/patchgan/patchgan.pth", dict(
        key="patchgan", architecture="UNet 生成器（unet_list 结构，疑似）", family="cnn", task="image-generation",
        source="第三方（pix2pix / CycleGAN，疑似生成器）", dataset="未知", input_size="[1, H, W] (in_channels=1)",
        num_classes="out_channels=3 (RGB 输出)", params_mb="unknown (需加载解析)",
        notes="文件名 patch_GAN 但结构为 unet_list.0 的 U-Net（inc 单通道 → outc 3 通道 RGB），疑似 pix2pix/CycleGAN 的生成器而非判别器；待进一步核实用途。")),

    # ---- 自定义 / 待归类 ----
    ("Lenet.pth", "custom/lenet/lenet.pth", dict(
        key="lenet", architecture="LeNet", family="cnn", task="image-classification",
        source="自定义 / 教学", dataset="未知 (3 通道输入，疑似 CIFAR 类)", input_size=[3, 32, 32],
        num_classes=10, params_mb="tiny (~0.5MB)",
        notes="早期 CNN 教学网络：首层 conv1 为 3 通道输入（非 MNIST 单通道）、16 通道、末层 10 类，参数量极小，用于教学演示。")),
    ("LeNet5.pth", "custom/lenet/lenet5.pth", dict(
        key="lenet5", architecture="LeNet-5", family="cnn", task="image-classification",
        source="自定义 / 教学", dataset="未知 (单通道，2 类)", input_size=[1, 32, 32],
        num_classes=2, params_mb="tiny (~0.25MB)",
        notes="经典 LeNet-5 结构（nn.Sequential 包装），但末层为 2 类输出（非标准 10 类），与 lenet.pth 区分存放。")),
    ("sx_dsnsewuzeng_res18_3.pth", "custom/sx_res18/sx_dsnsewuzeng_res18_3.pth", dict(
        key="sx_res18", architecture="ResNet-18 (自定义训练)", family="cnn", task="unknown (自定义任务)",
        source="自定义训练产物 (sx_ 前缀)", dataset="未知", input_size=[3, 224, 224],
        num_classes=2, params_mb="approx 11.7",
        notes="自定义训练的 ResNet-18 权重（文件名含私有命名），末层 f2 为 2 类输出，归入 custom 待进一步标注用途。")),
]

# 非权重文件：应隔离，不属于模型大本营
STRAY_FILES = [
    ("distutils-precedence.pth", dict(
        reason="Python sitecustomize 启动配置文件（151 字节），并非模型权重，已从权重大本营移出。")),
]

# 建模后端（builder）规则：决定 load_pretrained.py 如何装配该权重对应的网络
#   torchvision : 官方权重 + torchvision 模型构建，且本地权重与之严格匹配（已实测可加载）
#   meddl       : 由 packages/meddl/backbones 的架构定义构建
#   manual      : 需按 MANIFEST.notes / loader 指引手动构建（无标准一键构建，或权重与标准架构不匹配）
#
# 溯源演进（2026-08-14 整顿 → 2026-08-15 补齐 2D 官方权重）：
#   - resnet18/50/101/152 已重新采集 torchvision 官方 2D ImageNet 权重 → torchvision
#   - resnet10/18/50/101/152/200 的 3D backbone 重命名为 *_3d → manual
#   - alexnet/vgg16/googlenet/resnet34 为 5 类自定义（非 ImageNet 1000 类）→ manual
#   - vit3d 为训练 checkpoint、unet_basic 为 down/up 自定义 U-Net（非 meddl MONAI UNet）→ manual
BUILDER_RULES: dict[str, str] = {
    # --- torchvision 官方构建（本地权重与标准架构匹配，已实测可加载）---
    "resnet18": "torchvision", "resnet50": "torchvision",
    "resnet101": "torchvision", "resnet152": "torchvision",
    "resnet34_torchvision": "torchvision",
    "densenet121": "torchvision", "densenet161": "torchvision", "densenet169": "torchvision",
    # --- 其余：手动构建（3D backbone / 自定义类别数 / checkpoint / 自定义结构）---
    "alexnet": "manual", "vgg16": "manual", "googlenet": "manual", "resnet34": "manual",
    "resnet10_3d": "manual", "resnet18_3d": "manual", "resnet50_3d": "manual",
    "resnet101_3d": "manual", "resnet152_3d": "manual", "resnet200_3d": "manual",
    "vit3d": "manual", "unet_basic": "manual",
    "sam_vit_h": "manual", "mtcnn_pnet": "manual", "mtcnn_rnet": "manual",
    "mtcnn_onet": "manual", "rcan_x2": "manual", "rcan_x4": "manual",
    "patchgan": "manual", "lenet": "manual", "lenet5": "manual", "sx_res18": "manual",
}

# 权重对应的官方下载 URL（用于 meddl.pretrained.patch_offline 的"本地优先"离线化映射）。
# 值取自 meddl/backbones 各模型文件的 model_urls（平台自身代码为准）。
# 未收录的 key 表示本地权重非该官方 URL 对应（3D backbone / 5 类自定义 / checkpoint 等），
# 离线化时自然回退联网，避免把官方 2D URL 错误重定向到不匹配的本地权重。
URLS_BY_KEY: dict[str, list[str]] = {
    "resnet18": ["https://download.pytorch.org/models/resnet18-f37072fd.pth"],
    "resnet50": ["https://download.pytorch.org/models/resnet50-0676ba61.pth"],
    "resnet101": ["https://download.pytorch.org/models/resnet101-63fe2227.pth"],
    "resnet152": ["https://download.pytorch.org/models/resnet152-394f9c45.pth"],
    "resnet34_torchvision": [
        # 本地文件同源（文件名即官方哈希 333f7ec4）
        "https://download.pytorch.org/models/resnet34-333f7ec4.pth",
        # meddl/backbones 实际请求版本（同架构官方权重，哈希不同，作为替代）
        "https://download.pytorch.org/models/resnet34-b627a593.pth",
    ],
    "densenet121": ["https://download.pytorch.org/models/densenet121-a639ec97.pth"],
    "densenet161": ["https://download.pytorch.org/models/densenet161-8d451a50.pth"],
    "densenet169": ["https://download.pytorch.org/models/densenet169-b2777c0a.pth"],
}


def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="仅校验，不移动、不写 MANIFEST")
    ap.add_argument("--no-sha", action="store_true",
                    help="跳过 sha256 重算，复用现有 MANIFEST 中的哈希（文件未变动时快速重建）")
    args = ap.parse_args()

    PRETRAIN.mkdir(parents=True, exist_ok=True)
    ARCHIVE_STRAY.mkdir(parents=True, exist_ok=True)

    # --no-sha：加载既有 MANIFEST 作哈希缓存
    sha_cache: dict[str, str] = {}
    old_manifest_path = PRETRAIN / "MANIFEST.json"
    if args.no_sha and old_manifest_path.exists():
        try:
            old = json.loads(old_manifest_path.read_text(encoding="utf-8"))
            sha_cache = {m["key"]: m["sha256"] for m in old.get("models", [])}
        except Exception:
            sha_cache = {}

    moved, skipped, missing = [], [], []
    manifest: list[dict] = []
    total_bytes = 0

    def _sha_of(key: str, final: Path) -> str:
        """计算 sha256；--no-sha 时优先复用 MANIFEST 缓存；--check 时跳过。"""
        if args.check:
            return "CHECK_MODE"
        if args.no_sha and key in sha_cache and sha_cache[key] != "CHECK_MODE":
            return sha_cache[key]
        return sha256_of(final)

    for old_name, rel_path, meta in MAPPING:
        src = PRETRAIN / old_name
        dst = PRETRAIN / rel_path
        key = meta["key"]

        if not src.exists():
            if not dst.exists():
                # 源与目标都不存在：真正缺失
                missing.append(old_name)
                continue
            # 源已移动、目标已就位：视为已组织，按最终位置登记
            skipped.append(rel_path)
            final = dst
        else:
            if dst.exists():
                skipped.append(rel_path)
                final = dst
            else:
                if not args.check:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), str(dst))
                moved.append(rel_path)
                final = dst if dst.exists() else src

        sha = _sha_of(key, final)
        size = final.stat().st_size
        total_bytes += size
        manifest.append({
            "key": key,
            "file": rel_path,
            "architecture": meta["architecture"],
            "family": meta["family"],
            "task": meta["task"],
            "builder": BUILDER_RULES.get(key, "manual"),
            "urls": URLS_BY_KEY.get(key, []),
            "source": meta["source"],
            "dataset": meta.get("dataset", "unknown"),
            "input_size": meta.get("input_size", "unknown"),
            "num_classes": meta.get("num_classes", "unknown"),
            "params_mb": meta.get("params_mb", "unknown"),
            "size_bytes": size,
            "sha256": sha,
            "notes": meta.get("notes", ""),
        })

    # 隔离非权重文件
    for old_name, info in STRAY_FILES:
        src = PRETRAIN / old_name
        if not src.exists():
            # 已被隔离过，按归档位置补登
            dst = ARCHIVE_STRAY / old_name
            if dst.exists():
                skipped.append(f"_archive/pretrain_stray/{old_name}")
                manifest.append({
                    "key": f"stray::{old_name}",
                    "file": f"_archive/pretrain_stray/{old_name}",
                    "architecture": "non-model file",
                    "family": "stray", "task": "n/a", "builder": "manual",
                    "source": "Python runtime", "dataset": "n/a",
                    "input_size": "n/a", "num_classes": "n/a", "params_mb": "n/a",
                    "size_bytes": dst.stat().st_size,
                    "sha256": _sha_of(f"stray::{old_name}", dst),
                    "notes": info["reason"],
                })
            continue
        dst = ARCHIVE_STRAY / old_name
        size = src.stat().st_size  # 移动前取 size，避免移动后 src 失效
        if not dst.exists():
            if not args.check:
                shutil.move(str(src), str(dst))
            moved.append(f"_archive/pretrain_stray/{old_name}")
        else:
            skipped.append(f"_archive/pretrain_stray/{old_name}")
        manifest.append({
            "key": f"stray::{old_name}",
            "file": f"_archive/pretrain_stray/{old_name}",
            "architecture": "non-model file",
            "family": "stray", "task": "n/a", "builder": "manual",
            "source": "Python runtime", "dataset": "n/a",
            "input_size": "n/a", "num_classes": "n/a", "params_mb": "n/a",
            "size_bytes": size,
            "sha256": _sha_of(f"stray::{old_name}", dst) if dst.exists() else "CHECK_MODE",
            "notes": info["reason"],
        })

    # 排序：按 family 再按 key，便于阅读
    manifest.sort(key=lambda m: (m["family"], m["key"]))

    summary = {
        "name": "kunai-pretrain-hub",
        "description": "kunai 预训练权重大本营（Model Hub）索引。与 packages/meddl/backbones 的架构定义一一对应。",
        "generated_by": "scripts/organize_pretrain.py",
        "total_models": len([m for m in manifest if m["family"] != "stray"]),
        "total_files": len(manifest),
        "total_size_bytes": total_bytes,
        "total_size_human": human_size(total_bytes),
        "models": manifest,
    }

    if not args.check:
        (PRETRAIN / "MANIFEST.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # 控制台报告
    print(f"[organize_pretrain] mode={'CHECK' if args.check else 'APPLY'}")
    print(f"  已移动/就位: {len(moved)}  (本次新增 {len([m for m in moved if not m.startswith('_archive') or True])})")
    print(f"  已跳过(已存在): {len(skipped)}")
    print(f"  源缺失: {len(missing)} -> {missing}")
    print(f"  模型总数: {summary['total_models']}  文件总数: {summary['total_files']}")
    print(f"  总体积: {summary['total_size_human']}")
    if missing:
        print("  警告：以下源文件未在 pretrain/ 找到（可能已移动或命名变化）：", missing)


if __name__ == "__main__":
    main()
