# `dl`

深度学习（dl）：图像分类、推理、深度特征、Grad-CAM。需要 torch（NPU 需 torch_npu）。| 需求 | 入口 |

- 文件数：8，代码行数约 1551

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 41 | 深度学习（dl）：图像分类、推理、深度特征、Grad-CAM。需要 torch（NPU 需 torch_npu）。| 需求 | 入口 | |
| `data.py` | 164 | 图像数据管线：目录即数据集（ImageFolder 约定），NPU 友好。目录约定 |
| `features.py` | 12 | 深度特征提取入口（实现与批量推理同文件，便于共用数据管线）。注册表里 ``dl.features:extract_features`` 指向这里；实际实现见 |
| `gradcam.py` | 143 | Grad-CAM：让医生看到"模型在看哪里"。实现要点 |
| `models.py` | 130 | 模型构建：torchvision 预训练骨干 + 自定义小 CNN 兜底。设计考虑 |
| `predict.py` | 153 | 推理与特征提取：把训练好的模型变成"可交付的表"。两个高频需求 |
| `segmentation.py` | 663 | 2D U-Net 分割流水线（自动勾画），补齐 meddl 缺失的分割能力。为什么是 2D 切片而不是 3D |
| `train.py` | 245 | 图像分类训练：设备自适应（NPU/CUDA/CPU）+ bf16 混合精度 + 早停。在昇腾上的三个关键细节 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `FolderIndex` | 类 | `data.py` | 目录扫描结果：样本路径、标签、类别名。 |
| `scan_folder` | 函数 | `data.py` | 扫描 ``root`` 下的类别子目录，返回索引。 |
| `load_image` | 函数 | `data.py` | 读一张图为 CHW float 张量（0–1）。``.npy`` 直接按数组读（已是切片/体素）。 |
| `ImageFolderDataset` | 类 | `data.py` | 最小 Dataset 实现（避免依赖 torchvision.datasets）。 |
| `make_loader` | 函数 | `data.py` | 构造 DataLoader。``workers`` 在 NPU 上建议 0–4（pickle 开销大）。 |
| `GradCAM` | 类 | `gradcam.py` | 极简 Grad-CAM（Selvaraju et al., 2017）。 |
| `gradcam` | 函数 | `gradcam.py` | 对单张图生成 Grad-CAM 叠加图。 |
| `build_model` | 函数 | `models.py` | 构建分类模型。``pretrained`` 为 True 时需要能访问权重缓存或本地权重文件。即插即用装配（见 :mod:`kunai_std.dl.pnp`） |
| `count_params` | 函数 | `models.py` | — |
| `predict_folder` | 函数 | `predict.py` | 对目录内所有图像批量预测，输出概率表。 |
| `extract_features` | 函数 | `predict.py` | 抽取深度特征（全局平均池化向量），输出 CSV 供后续建模。不给 ``checkpoint`` 时用 ImageNet 预训练权重，可用 ``attn`` / ``conv`` / ``stn`` |
| `dice` | 函数 | `segmentation.py` | Dice 相似系数。空对空记 1.0（两者都没有病灶，视为一致）。 |
| `iou` | 函数 | `segmentation.py` | 交并比（Jaccard）。两者都空记 1.0。 |
| `hausdorff95` | 函数 | `segmentation.py` | 95 分位 Hausdorff 距离（毫米）。任一方为空时返回 nan。 |
| `largest_component` | 函数 | `segmentation.py` | 只保留最大连通域（去掉伪阳性小斑块）。 |
| `fill_holes` | 函数 | `segmentation.py` | 填内部空洞（肿瘤内部坏死区常被漏标）。 |
| `postprocess` | 函数 | `segmentation.py` | 概率图/布尔图 → 干净掩膜：阈值 → 去小斑块 → 填洞 → 最小体积过滤。 |
| `foreground_slices` | 函数 | `segmentation.py` | 返回含前景（该层前景体素 ≥ ``min_pixels``）的层号，并向两侧各扩 ``margin`` 层。默认沿**最后一维**切层（``Volume.data`` 为 ``(x, y, z)``） |
| `case_metrics` | 函数 | `segmentation.py` | 单例体素级指标（pred 为概率图时按 0.5 二值化）。 |
| `prepare_cases` | 函数 | `segmentation.py` | 扫描 ``root/images`` 与 ``root/masks``，返回每例的形状/层数/前景层数。不需要 torch：可以先在医院服务器上跑，确认"影像与掩膜是否配对、标注是否为空、 |
| `SegConfig` | 类 | `segmentation.py` | — |
| `build_unet` | 函数 | `segmentation.py` | 标准 U-Net（depth 次下采样 + 转置卷积上采样 + 跳连）。base=32/depth=4 约 7.8M 参数。 |
| `train_segmenter` | 函数 | `segmentation.py` | 训练 2D U-Net。目录约定 ``root/images/*.nii.gz`` + ``root/masks/*.nii.gz``。 |
| `predict_volume` | 函数 | `segmentation.py` | 逐层预测并拼回 3D 概率图（不后处理，阈值交给调用方）。层在最后一维。 |
| `evaluate_case` | 函数 | `segmentation.py` | 单例体积级评估：读取 → 归一化 → 逐层预测 → 后处理 → Dice/HD95。 |
| `segment_folder` | 函数 | `segmentation.py` | 用训练好的权重批量勾画，mask 写成 NIfTI（可直接进影像组学流水线）。 |
| `TrainConfig` | 类 | `train.py` | — |
| `train_image_classifier` | 函数 | `train.py` | 训练一个图像分类模型。 |
| `load_checkpoint` | 函数 | `train.py` | 加载训练好的 checkpoint，返回 (model, classes, meta)。按 checkpoint 里记录的装配配置（``attn`` / ``conv`` / ``stn``）重建同一 |

## 依赖

`numpy`、`pandas`、`scipy`、`torch`

## 对外导出（`__init__.__all__`）

`scan_folder`、`load_image`、`FolderIndex`、`ImageFolderDataset`、`make_loader`、`build_model`、`count_params`、`SUPPORTED`、`TrainConfig`、`train_image_classifier`、`load_checkpoint`、`predict_folder`、`extract_features`、`GradCAM`、`gradcam`、`pnp`、`SegConfig`、`build_unet`、`train_segmenter`、`predict_volume`、`segment_folder`、`dice`、`iou`、`hausdorff95`、`postprocess`、`foreground_slices`、`case_metrics`、`prepare_cases`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
