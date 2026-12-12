# sol27 跑通报告

> 方案：传统组学 · 2.5D vs 2D 深度学习 · (单)多中心 · 生存分析 · 临床
> 时间：2026-08-16
> 结论：**data / train / infer / eval 四阶段全部跑通，无报错**。

## 一、运行结果

| 阶段 | 状态 | 关键输出 |
|------|------|----------|
| data | PASS | `split_info/label-RND-0.csv`：237 例（train 188 / test 49）；2D 划分 train 131 / val 57 / test 49；2.5D 划分 train 130 / val 57 / test 11 |
| train | PASS | 2D resnet50（val C-index 0.5251）+ 2.5D resnet50（in_channels=5，val C-index 0.5092） |
| infer | PASS | 2D/2.5D 各 Grad-CAM 16 张 + 深度特征 2049 维 → PCA 压缩 32 维 |
| eval | PASS | 5 模型（Clinical/Radiomics/DL/DL25D/Combined）Cox + Nomogram + C-index(95%CI) + time-dependent ROC/DCA/校准 + KM |

### C-index 汇总（bootstrap 95% CI）

| 模型 | train | test |
|------|-------|------|
| Clinical | 0.7322 (0.6612–0.7854) | 0.4879 (0.3369–0.6541) |
| Radiomics | 0.5729 (0.4930–0.6463) | 0.4879 (0.3607–0.6208) |
| DL (2D) | 0.4801 (0.4039–0.5559) | 0.5182 (0.3735–0.6593) |
| DL25D (2.5D) | 0.5364 (0.4573–0.6203) | 0.1667 (0.0000–1.0000) |
| Combined | 0.7536 (0.6953–0.8056) | 0.5000 (0.0000–1.0000) |

## 二、本次修复（去 onekey 化 + 跑通）

### 1. 配置对齐（config.yaml）
- `data_pattern` → `crop2d`（2D 切片）、`data25d_pattern` → `crop25d`（5 通道 2.5D）；原配置都错指 `images`。
- `in_channels` 3 → 5（crop25d 为 5 通道堆叠切片）。
- `subsets` [train,val,test] → [train,test]（源数据仅 train/val，val 统一为 test）。
- 新增 `survival_file`/`rad_features_file`/`test_file`/`test25d_file`，复用预提取 `rad_features.csv`（237×108）。
- `summary_models` 增补 `DL25D`。

### 2. 重写 dataset.py
- 删除原脚本残留（Jupyter display、错误 ID 映射、鸡生蛋：`split_dataset4sol` 只产出 .txt，却去读 `label-RND-0.csv`）。
- 按 sol26 模式：`val→test`、写 `label-RND-0.csv`、train 内部分层拆 train/val、输出 3 列 TSV。
- 2D 映射 `.nii.gz→.png`，2.5D 映射 `.nii.gz→.npy`，并对 2.5D **过滤缺失/损坏 .npy**（165.npy 损坏）。

### 3. 重写 train.py
- 补 `test`/`test25d`、`in_channels`、`lr=1e-3`（原 1e-2 会发散）。
- 拆出 `_train_branch`，分别训练 2D（in_channels=3）与 2.5D（in_channels=5）。

### 4. 重写 eval.py
- 按 sol26 已验证模式重写，新增 `dl25d_model`（读 BST 结果，`.npy→.nii.gz`）。
- Combined = Radiomics + DL + DL25D + 临床特征，附 Nomogram（try/except 降级）。
- 统一风险分数约定：C-index 用 `concordance_index(duration, -risk, event)`，time-dependent AUC 用 `analysis_pred_binary(gt, risk)`。

### 5. 重写 inference.py / main.py
- inference.py：2D/2.5D 各自 Grad-CAM（2.5D 用纯 numpy 读 .npy + per-channel 面板）+ 特征提取（`extract` 已支持多通道 npy），修复 PCA 压缩文件名。
- main.py：改 `--mode` + `xxx.run()` 模式。

## 三、数据局限（重要）

- **crop25d 2.5D 数据不完整**：仅覆盖 ID 0~198（198 个有效 .npy，其中 165.npy 已损坏/缺失），即 train 全量 + test 前 11 例。test 组（49 例）中 38 例（ID 199~236）**缺 2.5D 数据**。
- 因此 DL25D 与 Combined 模型的 test 集仅 11 例（train 集 187 例不受影响）。C-index/DL25D@test=0.1667、Combined@test=0.5000 仅基于 11 例，无统计意义。
- 2D 管线（237 例）与 Radiomics/Clinical（237 例）完整。
- 补齐方式：在 2 号机（或本机）用 OKT-crop_max_roi 工具重跑 2.5D 裁剪，补全 38 例后重跑 data/train/eval 即可。

## 四、复现命令

```bash
cd "E:/kunai/solutions/sol27.radiomics-2.5D_vs_2D_deep_learning-single_multi_center-survival_analysis-clinical"
export PYTHONPATH="E:/kunai/packages/medml"
export MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE
PY="C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu/Scripts/python.exe"
"$PY" main.py --mode data
"$PY" main.py --mode train   # 2D+2.5D，约 5 分钟（resnet50 × 3 epoch，CPU）
"$PY" main.py --mode infer
"$PY" main.py --mode eval
```

## 五、产物清单

```
split_info/label-RND-0.csv                     # 237 例（train/test）
split_info/{train,val,test}-RND-0.txt          # 2D 3 列 TSV
split_info/{train,val,test}25d-RND-0.txt       # 2.5D 3 列 TSV
dl_models/resnet50/{best_model.pth,viz,Grad-CAM}
dl25d_models/resnet50/{best_model.pth,viz,Grad-CAM}
features/{features,compress_features}.csv       # 2D 深度特征 2049→32 维
features/{features25d,compress_features25d}.csv # 2.5D 深度特征 2049→32 维
results/{Clinical,Radiomics,DL,DL25D,Combined}_cox_predictions_{train,test}.csv
results/metrics.csv                            # C-index 汇总
results/time_dependent_metrics.csv             # 时间依赖 AUC
data/statics.csv                               # 临床基线统计
img/*.svg + img/nomogram.png                   # ROC/DCA/校准 + KM + 列线图
```
