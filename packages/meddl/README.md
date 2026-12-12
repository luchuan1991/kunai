# meddl · 深度学习模块

> 医学深度学习算法库，涵盖分类、分割、检测、生存分析等任务，面向医学影像与临床数据分析。

---

## 目录结构

```
meddl/
├── backbones/                 # 模型库（234 个网络定义，可 import）
│   ├── models/                # backbone 与高级模型
│   │   ├── resnet.py / vgg.py / densenet.py / mobilenet*.py  # 经典 backbone
│   │   ├── vits/              # Vision Transformer 变体
│   │   ├── gcn/               # 图神经网络
│   │   ├── segmentation/      # 分割网络（UNet 家族等）
│   │   ├── detection/         # 检测网络（Faster R-CNN / Mask R-CNN）
│   │   ├── fusion/            # 多模态融合（DNN / MultiCubeNet / ViT）
│   │   ├── end2end/           # 端到端多模态（ZkeyNet / 跨注意力）
│   │   └── classification25d/3d # 2.5D / 3D 分类
│   ├── ops/                   # 检测算子（RoIAlign / FPN / FocalLoss）
│   ├── transforms/            # 图像变换
│   └── io/                    # 视频等 I/O
│
├── end2end_binary/            # 二分类端到端流水线（含 train_standard 标准版）
├── end2end_multiclass/        # 多分类
├── end2end_multilabel/        # 多标签
├── end2end_regression/        # 回归
├── end2end_survival/          # 生存分析
├── feature_extraction_2d/3d/  # 2D / 3D 特征提取
├── feature_extraction_text/   # 文本特征提取（NER / 检索 / 舌诊，含 BERT 权重）
├── image_detection/           # 目标检测
└── image_segmentation/        # 图像分割
```

---

## backbones 模型库

`backbones` 是可直接 `import` 的模型定义库，迁移自历史 Zkey 核心模块，包含 ResNet / VGG / DenseNet / MobileNet / ViT / GCN 等经典 backbone 与多模态融合模型。

```python
from meddl.backbones.models import resnet
model = resnet.resnet50(pretrained=False)
```

## 预训练权重大本营（meddl.pretrained）

`pretrain/` 存放本地权重（26 个模型 + MANIFEST 索引），通过 `meddl.pretrained` 桥接：

```python
from meddl import pretrained

model = pretrained.load("resnet50")       # 本地权重一键装配（离线优先）

# 彻底离线化：backbones 的 pretrained=True 全部走本地权重
pretrained.patch_offline()
model = resnet.resnet50(pretrained=True)  # 本地加载，0 联网（URL 命中 MANIFEST 时）
pretrained.unpatch_offline()              # 需要时恢复联网逻辑
```

> 离线化覆盖 meddl 内三种导入方式（`from .utils` / `from meddl.backbones.models.utils` /
> `from torch.hub`）；本地没有的 URL 自动回退联网，不影响其他 torch.hub 用法。
> 权重清单、加载示例与维护规范见 `pretrain/README.md`。

> 注：backbones 中部分模型（MONAI 医学影像模型）遵循 Apache 2.0 许可证，版权声明保留于源码中。

---

## 端到端流水线

各 `end2end_*` / `feature_extraction_*` / `image_*` 子目录为**可直接运行的端到端脚本**，统一入口：

```bash
python main.py --mode data    # 数据准备与划分
python main.py --mode train   # 模型训练
python main.py --mode eval    # 效能评估
python main.py --mode infer   # 推理与可视化
```

> 说明：历史版本中部分训练脚本依赖已停用的 Zkey 核心算法（原 PyArmor 加密剥离），相关文件已归档至 `_archive/meddl_broken/`。当前保留的是不依赖历史算法的标准实现；如需重建分类/分割训练能力，请基于 `backbones` 模型库 + 标准 PyTorch 重写，而非依赖已归档的历史代码。

---

## 依赖

核心零重依赖；`backbones` 依赖 `torch` / `monai` / `einops`（可选安装）：

```bash
pip install torch monai einops vit-pytorch
```
