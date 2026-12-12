# sol36: 3D 自动勾画 + 3D 深度学习 + 组学 + 临床融合

## 用途

实现「3D 自动勾画 → 3D 深度学习迁移学习 → 影像组学特征 → DL+组学融合 → 临床 → Nomogram」完整多模态管线，用于体积医学图像分类。本方案为 sol12（3D DL + 组学 + 融合 + 临床）与 sol22（3D 自动勾画）的组合，已完成「去 onekey 化」改写，只依赖开源库 `packages/medml`（torch + monai + nibabel），无加密组件。

## 工作流

| 模式 | 说明 |
|------|------|
| `data` | 从多中心 label 生成 train/val 划分与 DL 列表文件（`split_info/`） |
| `train` | Step0 3D 自动勾画（UNet 分割训练+推理）→ Step1 3D DL 训练（resnet101/DenseNet121/ShuffleNet/SimpleViT）→ Step3 深度特征提取 → Step4 传统组学 → Step5 DL+Rad 融合 |
| `infer` | 3D Grad-CAM 可视化 + 3D 深度特征提取 |
| `eval` | 分割评估（Dice/mIoU）+ 临床基线 + 临床模型 + Nomogram 汇总 |

## 输入

- `config.yaml`：数据路径、分割参数（`seg_model_name`/`seg_epochs`/`seg_roi_size`）、DL 参数（`model_names`/`epoch`/`roi_size`）、组学/临床/汇总参数
- 3D NIfTI 图像（`images/`）与掩膜（`masks/`），237 例 CT
- 多中心 label（`ID,label,group`）、临床数据 `clinical.csv`

## 输出

- `split_info/`：划分 CSV 与列表 TXT
- `seg_models/`：分割模型 + 推理掩膜
- `dl_models/`：4 个 3D DL 模型 + 预测
- `features/`：组学特征 `Rad_rad_features.csv`、深度特征 `dl_features.csv`
- `models/`：机器学习模型 pkl
- `results/`：各签名预测 CSV、`metrics.csv`、`seg_metrics.csv`
- `img/`：ROC、混淆矩阵、Nomogram 等图

## 运行方式

本机 CPU（数据划分 / 组学 / 临床部分）：

```bash
PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE \
  python main.py --mode data
```

2 号机 GPU（kunai 环境，torch 2.7.1+cu118；分割 + 3D DL 训练）：

```bash
cd E:\kunai\solutions\sol36.auto_segmentation-3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical
set PYTHONPATH=E:\kunai\zkey_open
set MPLBACKEND=Agg
set KMP_DUPLICATE_LIB_OK=TRUE
set MKL_THREADING_LAYER=SEQUENTIAL
python main.py --mode train
python main.py --mode eval
```

> 注：`epoch=3` + 237 例小数据仅作「跑通」验证，AUC 不作为最终建模结论；正式建模需增加 epoch 并调参。

## 关键实现

- 3D 分割/分类/特征提取调用开源模块 `zkey_algo.segmentation3D` 与 `zkey_algo.classification3d`（torch + monai + nibabel，无 pyradiomics/SimpleITK 依赖）
- 深度特征用 numpy SVD 手写 PCA（避免 sklearn PCA 多线程 BLAS 卡死）
- 3D 张量统一 `(B, C, D, H, W)`
