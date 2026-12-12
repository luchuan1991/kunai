# sol12 跑通报告（3D 深度学习 + 组学 + 临床融合）

## 结论

sol12 已完整跑通 `data → train → eval` 全流程，产出最终指标 `results/metrics.csv`。
核心阻塞是原版加密模块 `zkey_algo.classification3d` 缺失，本方案以纯公开库（torch + monai）
重写，彻底去加密依赖。

## 完成内容

### 1. 开源 classification3d 模块（新增，替代加密模块）

`zkey_open/zkey_algo/classification3d/` 下 4 个文件：

| 文件 | 作用 |
|------|------|
| `__init__.py` | 导出 `build_model` / `list_models` |
| `models.py` | 3D 模型构建：monai resnet10~200 + DenseNet + 纯 torch 重写的 ShuffleNet3D / SimpleViT3D（去 einops 依赖） |
| `run_classification3d.py` | List 模式 3D 训练循环 `main(Args)`，训练后自动生成 DTL 预测 CSV |
| `eval_classification3d.py` | `init_from_zkey3d`（加载模型）+ `extract_features`（特征提取）+ `gradcam3d` |

统一输入约定 `(B, C, D, H, W)`，CT 单通道 D=48/H=64/W=64。

### 2. sol12 方案代码清理与重构

- `train.py`：重写为 Step1（3D DL 训练）→ Step3（3D 特征提取）→ Step4（组学）→ Step5（DLR 融合）
- `eval.py`：保留临床基线/临床模型/Nomogram 三函数，删除遗留 notebook 代码
- `inference.py` / `dataset.py` / `main.py`：对齐开源模块，实现 `data` 模式（从 `label_multicenter.csv` 生成划分）
- `config.yaml`：补充 `roi_size` / `batch_size` / `n_classes` / `pca_components` / `multi_center_label`

### 3. 关键修复

| 问题 | 修复 |
|------|------|
| 3D 张量维度错误（4D vs 5D） | 统一 `permute(0,1,4,2,3)` 转 `(B,C,D,H,W)` |
| sklearn PCA 多线程 BLAS 卡死 | 改 numpy SVD 手写 PCA |
| `lasso_cv_coefs`（100×5 网格）过慢 | 改 sklearn `LassoCV` |
| Nomogram merge `-0` 列冲突 | 只保留 `ID` + 模型概率列 |
| 临床多因素无显著变量 → 空特征 | 退化到全部临床特征 |

## 最终指标（test 集）

| Signature | Accuracy | AUC | 说明 |
|-----------|----------|-----|------|
| Clinic | 0.776 | 0.653 | 临床基线 |
| Rad | 0.714 | 0.724 | 传统组学 |
| DTL | 0.694 | 0.513 | 3D DL 直接预测 |
| DLR | 0.694 | 0.724 | DL+组学融合 |
| **Combined** | **0.755** | **0.763** | **Nomogram（临床+DLR）** |

> 注：epoch=3 + 237 例小数据仅作"跑通"验证，AUC 不作为最终建模结论；
> 正式建模需在 2 号机 GPU 加 epoch / 调参。

## 运行方式

```bash
# 2 号机 kunai 环境（torch 2.7.1+cu118）
cd E:\kunai\solutions\sol12.3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical
set PYTHONPATH=E:\kunai\zkey_open
set MPLBACKEND=Agg & set KMP_DUPLICATE_LIB_OK=TRUE
set OMP_NUM_THREADS=1 & set MKL_NUM_THREADS=1 & set OPENBLAS_NUM_THREADS=1

C:/ProgramData/Anaconda3/envs/kunai/python.exe main.py --mode data
C:/ProgramData/Anaconda3/envs/kunai/python.exe main.py --mode train
C:/ProgramData/Anaconda3/envs/kunai/python.exe main.py --mode eval
```

## 产物

- `dl_models/{resnet101,DenseNet121,ShuffleNet,SimpleViT}/viz/best_model.pth` —— 4 个 3D 模型
- `results/metrics.csv` —— 最终指标（Clinic/Rad/DTL/DLR/Combined × train/test）
- `results/DTL_*`、`Rad_*`、`DLR_*`、`Clinic_*`、`Nomo_*` —— 各签名预测
- `features/dl_features.csv`、`Rad_rad_features.csv` —— DL/组学特征
- `split_info/` —— 数据划分
