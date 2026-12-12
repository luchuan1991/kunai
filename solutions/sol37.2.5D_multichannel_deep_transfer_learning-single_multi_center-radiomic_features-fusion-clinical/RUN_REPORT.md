# sol37 跑通报告（2.5D 多通道深度学习 + 组学 + 临床融合）

## 结论（TL;DR）

sol37 全链路已在**本机 CPU**（`meddl-cpu` venv，py3.13 + torch2.13+cpu）端到端跑通：数据划分 → 2.5D 多通道（5 通道）深度学习训练 → 深度学习特征提取 → 传统组学建模 → DL+组学融合建模 → 临床基线统计与建模 → 效能评估/算法对比/签名对比 → Nomogram 汇总。

## 演示数据（本机复用）

| 输入 | 路径 | 说明 |
|------|------|------|
| DL 2.5D 5通道 | `E:/kunai/data/imaging/CT/crop25d/*.npy` | (224,224,5) uint8，198 有效样本（1 个损坏文件 `165.npy` 已改名 `.corrupt`） |
| 组学影像+mask | `E:/kunai/data/imaging/CT/{images,masks}/` | 237 个 `.nii.gz` |
| 预提取组学特征 | `features/rad_features.csv` | 198×108（复用，跳过慢速 pyradiomics） |
| 临床 | `E:/kunai/data/clinical/clinical.csv` | 8 个临床特征 |
| 多中心标签 | `split_info/label-RND-0.csv` | train/val/test = 118/40/40（分层） |

## 各步骤跑通结果

| Step | 状态 | 关键产物 / 指标 |
|------|------|----------------|
| Step0 数据划分 | ✅（预生成） | `split_info/{label-RND-0.csv, train/val-RND-0.txt, labels.txt}` |
| Step1.1 DL 训练 | ✅ | resnet50 best val_auc=0.587；**resnet101 best val_auc=0.713** |
| Step1.2 DL 特征提取 | ✅ | resnet101 avgpool 2048 维 → PCA 压缩 64 维 `features/compress_features.csv` |
| Step2.1 Grad-CAM | ⚠️ 未跑（见"遗留"） | 可选可视化 |
| Step3 传统组学 | ✅ | Lasso 选 7 特征，`Radiomics_{LR,SVM,KNN,RF,ET,XGB,LGB}_{train,test}.csv` |
| Step4 DL+组学融合 | ✅ | 171 特征（64 DL + 107 组学），`DLR_*.csv`；SVM test AUC=0.721 |
| Step5.1 临床基线 | ✅ | `data/clinic_sel.csv`（8 特征）、`results/unimulti.csv` |
| Step5.2 临床建模 | ✅ | `Clinic_*.csv` |
| Step6.1 DL 效能评估 | ✅ | `DeepLearning_resnet101_{train,val,test}.csv` |
| Step6.2 算法对比 | ✅ | ROC/Delong/NRI/IDI/DCA/校准曲线 |
| Step6.3 签名对比 | ✅ | Radiomics vs DeepLearning |
| Step6.4 Nomogram 汇总 | ✅ | **`img/nomogram.png` + `results/metrics.csv`** |

## 最终四模型效能（test 集）

| Signature | AUC | Acc | Sens | Spec |
|-----------|-----|-----|------|------|
| Clinic (ExtraTrees) | 0.536 | 0.675 | 0.417 | 0.786 |
| Radiomics (SVM) | 0.762 | 0.725 | 0.917 | 0.643 |
| DeepLearning (resnet101) | 0.673 | 0.750 | 0.500 | 0.857 |
| **Combined (Nomogram)** | 0.643 | 0.825 | 0.500 | 0.964 |

（train 集 Combined AUC=0.855、Radiomics=0.828；演示数据仅用于链路验证，数值不代表临床意义）

## 为跑通所做的修改

### 1. 开源库 `packages/medml/zkey_algo/` 补齐
- `custom/Manager.py`：新增 `zkey_algo()` no-op（nb2py 脚本调用）。
- `comp2.init_from_zkey`：从 checkpoint 首个 4D 卷积推断 `in_channels`，`_adapt_in_channels` 后 `load_state_dict`（支持 5 通道模型加载）。
- `comp2.extract`：新增 `_load_npy_tensor`，支持多通道 `.npy`（对齐 run_classification 的归一化）。
- `classification/run_classification.main`：新增 per-epoch 日志 `train/valid/Epoch-{0..N-1}.txt`（供 sol36~39 Step 脚本按 0 索引读取）。
- `datasets/image_loader.default_loader`：`.npy` 返回 numpy 数组（Grad-CAM 取 `shape[-1]`）。

### 2. Step 脚本本地化修补（ID 映射 + 健壮性）
- **ID 映射 `.nii.gz` ↔ `.npy`**：Step1.1/Step6.1 `get_log` 的 `+ '.gz'` → `+ '.nii.gz'`；Step4 `dl_feature` 的 `.replace('.npy','.gz')` → `.replace('.npy','.nii.gz')`。
- **Lasso 选 0 特征回退**：Step3/Step4 增加 `if not feat_coef: feat_coef = list(zip(column_names, model.coef_))`。
- **corr 前排除字符串列**：Step3/Step4/Step5.2 的 `.corr()` 排除 `group` 列（否则 `ValueError: could not convert string to float`）。
- **无显著临床变量回退**：Step5.1 增加 `if uni_v.empty` 退化为全变量（演示数据无 p<0.05 临床特征）。
- **sklearn1.9 兼容**：Step6.4 `LogisticRegression(penalty='none')` → `penalty=None`。

### 3. config.yaml 本地化
`data_pattern`/`radio_dir`/`clinic_file` 指向本地；`train_file`/`val_file` 统一 RND-0；`sel_model_name: resnet101`；`sel_model.Clinic: ExtraTrees`（原为拼写错误的 ExTraTrees）。

## 遗留事项

1. **Step2.1 Grad-CAM 未跑**：开源库 `target_layer_mapping` 是函数而非原版字典（`target_layer_mapping[model+'_2D']` 会 TypeError），且 monai GradCAM 需适配 5 通道 transformer。属可选可视化，不影响主链路。
2. **损坏数据 `165.npy`**：已改名 `data/imaging/CT/crop25d/165.npy.corrupt`（128 字节截断文件），建议重新跑 crop2.5D 生成。
3. 演示数据 label 与临床特征无真实关联（随机/弱相关），指标仅验证链路可跑通，无临床统计意义。

## 复现命令

```bash
# 环境：C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu/Scripts/python.exe
# 运行器：_archive/run_step.py（注入无头 display + zkey_algo 路径 + Agg）
cd E:/kunai
SOL="solutions/sol37.2.5D_multichannel_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical"
python _archive/run_step.py "$SOL" "$SOL/Step3. 传统组学建模.py"   # 依此类推
# Step1.1 训练已缓存，如需重跑 eval 用 _archive/sol37_step11_eval.py
```
