# sol36 跑通报告（3D 自动勾画 + 3D 深度学习 + 组学 + 临床融合）

## 结论

sol36 已完整跑通 `data → train → eval` 全流程，产出最终指标 `results/metrics.csv` 与分割评估 `results/seg_metrics.csv`。

本方案 = sol12（3D DL + 组学 + 融合 + 临床）+ sol22（3D 自动勾画）的组合，已完成「去 onekey 化」改写，只依赖开源库 `packages/medml`（torch + monai + nibabel），无加密组件。

## 完成内容

### 1. 去 onekey 化改写

sol36 原始为 16 个 Step*.py 脚本（onekey 平台 Jupyter 风格），改写为 `main.py` 结构（对齐 sol12/sol22 已验证模式）：

| 文件 | 来源 | 作用 |
|------|------|------|
| `main.py` | sol12 + seg | `data/train/infer/eval` 四模式入口 |
| `config.py` | sol12 | 统一 `get_param()` 配置加载 |
| `dataset.py` | sol12 | `data` 模式生成数据划分（`val→test` 映射） |
| `train.py` | sol12 + sol22 | Step0 分割 → Step1 3D DL → Step3 特征 → Step4 组学 → Step5 融合 |
| `eval.py` | sol12 + sol22 | 分割评估 + 临床基线 + 临床模型 + Nomogram |
| `inference.py` | sol12 | 3D Grad-CAM + 特征提取 |
| `config.yaml` | sol12 + seg 参数 | 本地数据路径 + 分割参数 |

### 2. 3D 自动勾画集成

`train.py` 新增 `step0_segmentation()`（UNet 分割训练 + 推理，调用 `zkey_algo.segmentation3D`），`eval.py` 新增 `run_seg_eval()`（Dice/mIoU 评估）。

### 3. 跨机同步（本机 → 2号机）

- 2号机 `zkey_open/zkey_algo` 缺 `segmentation3D` 模块 → 已同步（本机 `packages/medml/zkey_algo/segmentation3D`）
- sol36 改写文件 + `split_info` → 已同步
- CT 数据（237 例 images/masks/clinical）2号机已有，无需同步

### 4. 关键修复

| 问题 | 修复 |
|------|------|
| `MPLBACKEND=Agg ` 尾随空格（cmd `set` 坑） | 改为 Python 启动器内 `os.environ` 设置 |
| `glob(...)` 应为 `glob.glob(...)`（eval.py 笔误） | 已修复 |
| 2号机 numpy1.26.4 LAPACK 死锁 | `MKL_THREADING_LAYER=SEQUENTIAL` |
| 后台 SSH + shell 重定向 / bat LF 换行问题 | 改用 Python 启动器内部写日志（时间戳文件名） |

## 运行方式

```bash
# 2 号机 kunai 环境（torch 2.7.1+cu118）
cd E:\kunai\solutions\sol36.auto_segmentation-3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical
C:/ProgramData/Anaconda3/envs/kunai/python.exe -u launcher.py data
C:/ProgramData/Anaconda3/envs/kunai/python.exe -u launcher.py train
C:/ProgramData/Anaconda3/envs/kunai/python.exe -u launcher.py eval
```

> `launcher.py` 内部设置 `PYTHONPATH=E:/kunai/zkey_open`、`MPLBACKEND=Agg`、`MKL_THREADING_LAYER=SEQUENTIAL` 等，并把输出写到时间戳日志。

## 最终指标

### 分割评估（237 样本）

| 模型 | Dice | mIOU |
|------|------|------|
| UNet | 0.6252 | 0.5835 |

### 签名对比（test 集）

| Signature | Accuracy | AUC | 说明 |
|-----------|----------|-----|------|
| Clinic | 0.7755 | 0.6528 | 临床基线 |
| Rad | 0.7143 | 0.7244 | 传统组学 |
| DTL | 0.5102 | 0.6154 | 3D DL 直接预测 |
| DLR | 0.6735 | 0.6966 | DL+组学融合 |
| **Combined** | **0.6939** | **0.7500** | **Nomogram（临床+DLR）** |

3D DL 各模型 3 epoch 验证集 acc：resnet101=0.714、DenseNet121≈0.73、ShuffleNet=0.735、SimpleViT=0.735。

> 注：`epoch=3` + 237 例小数据仅作「跑通」验证，AUC 不作为最终建模结论；正式建模需在 GPU 增加 epoch / 调参。

## 产物

- `seg_models/UNet/UNet.pth` + `infer/` —— 3D 自动勾画模型与推理掩膜
- `dl_models/{resnet101,DenseNet121,ShuffleNet,SimpleViT}/viz/best_model.pth` —— 4 个 3D 模型
- `results/metrics.csv` —— 最终指标（Clinic/Rad/DTL/DLR/Combined × train/test）
- `results/seg_metrics.csv` —— 分割评估（Dice/mIoU）
- `results/{Clinic,Rad,DTL,DLR}_*、Nomo_*` —— 各签名预测
- `features/{Rad_rad_features.csv, dl_features.csv}` —— 组学/DL 特征
- `img/{train,test}_auc.svg` 等 —— ROC 与可视化
