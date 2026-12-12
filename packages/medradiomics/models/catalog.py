from __future__ import annotations

DL_MODEL_FAMILIES = [
    {"id": "cnn", "label": "CNN 经典"},
    {"id": "transformer", "label": "Transformer"},
    {"id": "medical3d", "label": "3D Medical"},
]


DL_MODEL_OPTIONS = [
    {
        "id": "resnet18",
        "label": "ResNet18",
        "code": "RES18",
        "family": "cnn",
        "tone": "轻量稳定",
        "caption": "教学和小样本基线优先，速度快，适合第一版深度特征。",
        "input": "2D slice",
        "params": "11M",
        "embedding": "512-d",
        "tier": "Free",
    },
    {
        "id": "resnet50",
        "label": "ResNet50",
        "code": "RES50",
        "family": "cnn",
        "tone": "经典强基线",
        "caption": "常用论文结构，表达能力更强，适合作为主力 CNN backbone。",
        "input": "2D slice",
        "params": "25M",
        "embedding": "2048-d",
        "tier": "Free",
    },
    {
        "id": "densenet121",
        "label": "DenseNet121",
        "code": "DNS121",
        "family": "cnn",
        "tone": "医学常用",
        "caption": "医学影像分类常见结构，特征复用充分，小样本表现稳。",
        "input": "2D slice",
        "params": "8M",
        "embedding": "1024-d",
        "tier": "VIP",
    },
    {
        "id": "efficientnet_b0",
        "label": "EfficientNet-B0",
        "code": "EFFB0",
        "family": "cnn",
        "tone": "高效轻量",
        "caption": "参数少、速度快，适合普通电脑和批量教学运行。",
        "input": "2D slice",
        "params": "5M",
        "embedding": "1280-d",
        "tier": "Free",
    },
    {
        "id": "vit_base",
        "label": "ViT-Base",
        "code": "VIT",
        "family": "transformer",
        "tone": "全局注意力",
        "caption": "适合探索全局纹理和空间关系，作为创新路线保留。",
        "input": "patch",
        "params": "86M",
        "embedding": "768-d",
        "tier": "VIP",
    },
    {
        "id": "swin_tiny",
        "label": "Swin-Tiny",
        "code": "SWIN",
        "family": "transformer",
        "tone": "层级窗口",
        "caption": "窗口注意力更适合影像局部结构，适合进阶实验。",
        "input": "patch",
        "params": "28M",
        "embedding": "768-d",
        "tier": "VIP",
    },
    {
        "id": "medical_transformer",
        "label": "Medical ViT-B/16",
        "code": "MTR",
        "family": "transformer",
        "tone": "医学微调",
        "caption": "真实 ViT-B/16 骨干叠加医学增强训练模板；正式研究保存本队列微调权重。",
        "input": "patch",
        "params": "86M",
        "embedding": "768-d",
        "tier": "VIP",
    },
    {
        "id": "resnet3d18",
        "label": "3D ResNet18",
        "code": "3D18",
        "family": "medical3d",
        "tone": "体数据基线",
        "caption": "直接面向体数据，适合 CT/MR 体积级深度特征提取。",
        "input": "3D volume",
        "params": "33M",
        "embedding": "512-d",
        "tier": "VIP",
    },
    {
        "id": "resnet3d50",
        "label": "3D ResNet50",
        "code": "3D50",
        "family": "medical3d",
        "tone": "体数据增强",
        "caption": "更强的 3D CNN 结构，适合样本量和算力更充足的实验。",
        "input": "3D volume",
        "params": "46M",
        "embedding": "2048-d",
        "tier": "VIP",
    },
]


MODEL_OPTIONS_BY_ID = {item["id"]: dict(item) for item in DL_MODEL_OPTIONS}

TORCHVISION_MODEL_ALIASES = {
    "resnet18": "resnet18",
    "resnet50": "resnet50",
    "densenet121": "densenet121",
    "efficientnet_b0": "efficientnet_b0",
    "vit_base": "vit_b_16",
    "medical_transformer": "vit_b_16",
    "swin_tiny": "swin_t",
}

MODEL_TIER = {model_id: str(item.get("tier", "VIP")) for model_id, item in MODEL_OPTIONS_BY_ID.items()}

DEFAULT_MODEL_CONFIG = {
    "modelId": "resnet18",
    "modelLabel": "ResNet18",
    "modelCode": "RES18",
    "family": "cnn",
    "input": "2D slice",
    "embedding": "512-d",
    "engine": "torch",
    "device": "auto",
    "weights": "none",
    "weightPath": "",
    "pretrained": "imagenet",
    "allowWeightDownload": True,
    "sliceSize": [224, 224],
    "volumeSize": [32, 96, 96],
}

def model_option(model_id: str):
    option = MODEL_OPTIONS_BY_ID.get(str(model_id or ""))
    return dict(option) if option else None
