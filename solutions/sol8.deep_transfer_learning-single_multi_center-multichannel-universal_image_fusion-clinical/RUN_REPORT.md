# sol8 跑通报告（深度迁移学习 · 多通道万能图像融合 · 临床）

## 结论

sol8 全流程已在本机跑通（data → train → eval → infer），数据来自 `E:/kunai/data/imaging/CT/`（237 例 CT + ROI mask + 临床表）。

## 方案定位

2D 深度学习多通道图像融合：用 ROI mask 定位肿瘤，取肿瘤最大层 + 相邻层组成 **2 通道 npy**，训练 ResNet50/ResNet101 做二分类，再融合临床特征构建 Nomogram。

## 数据与流水线

| 步骤 | 命令 | 结果 |
|------|------|------|
| 0. 预处理 | `preprocess_multichannel.py` | 237 例 `.nii.gz` → 237 个 `(224,224,2)` 两通道 `.npy` |
| 1. 划分 | `python main.py --mode data` | train=115 / val=50 / test=72 |
| 2. 训练 | `python main.py --mode train` | resnet50 + resnet101（3 epoch，CPU 冒烟） |
| 3. 评估 | `python main.py --mode eval` | 临床基线 + 临床模型 + DL + 融合 Nomogram |
| 4. 可视化 | `python main.py --mode infer` | 两模型 Grad-CAM 热力图 |

## 训练结果（3 epoch 冒烟，AUC 偏低属预期）

| 模型 | val AUC |
|------|---------|
| ResNet101 (2ch) | 0.6302 |
| ResNet50 (2ch) | 0.6528 |

## 融合评估结果（val+test, n=122）

| Signature | Acc | AUC | 95% CI | Sens | Spec |
|-----------|-----|-----|--------|------|------|
| Clinic (LR) | 0.459 | 0.569 | 0.458–0.679 | 0.949 | 0.229 |
| MC2_resnet50 | 0.697 | 0.653 | 0.523–0.782 | 0.641 | 0.723 |
| Combined | 0.656 | 0.637 | 0.516–0.759 | 0.487 | 0.735 |

## 关键改动

1. **新增 `preprocess_multichannel.py`**：nii.gz+mask → 2 通道 npy（通道 0=肿瘤最大层，通道 1=相邻层，共用 bbox 裁剪对齐）。
2. **重写 `dataset.py`**：3-way 分层划分（train/val/test），生成 `split_info/`。
3. **重写 `train.py` / `eval.py` / `inference.py`**：对齐开源 `zkey_algo`，去掉 `_SPEC.csv` 依赖，改为读取 `BST_*_RESULTS.txt`；inference 改用纯 torch Grad-CAM（去 monai 依赖）。
4. **增强 `zkey_algo/classification/run_classification.py`**：支持 `.npy` 多通道输入 + `in_channels` 首层卷积改写（向后兼容 PNG）。
5. **修复 `zkey_algo/custom/components/metrics.py` 的 DeLong 95%CI**：原实现方差公式错误（CI 不含 AUC），已按 DeLong (1988) 修正。

## 运行环境

- 预处理/划分/评估：`kunai-sol` venv（numpy/scipy/sklearn/xgboost/lightgbm/nibabel）
- 训练/推理：`meddl-cpu` venv（torch 2.13 CPU 冒烟）
- 命令前缀：`PYTHONPATH=E:/kunai/solutions MPLBACKEND=Agg`

## 后续事项

- **正式训练需在 2 号机 GPU（RTX 4090）**：`config.yaml` 当前 `epoch: 3` 仅为冒烟，正式应设 30–50；本机 CPU 仅用于跑通验证。
- `summary_models` 中 `Clinic` 用 LR 代表，临床特征本身区分度有限（p 值均 > 0.05），融合后 AUC 主要来自 DL 分支。
