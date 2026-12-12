# sol26 跑通报告

> 方案：传统组学 · 2D 深度学习 · (单)多中心 · 生存分析 · 临床
> 时间：2026-08-16
> 结论：**data / train / infer / eval 四阶段全部跑通，无报错**。

## 一、运行结果

| 阶段 | 状态 | 关键输出 |
|------|------|----------|
| data | PASS | `split_info/label-RND-0.csv`：237 例（train 188 / test 49）；DL 划分 train 131 / val 57 / test 49 |
| train | PASS | resnet50 生存模型（3 epoch，lr=1e-3），产出 `best_model.pth` + `BST_{TRAIN,VAL,TEST}_RESULTS.txt` |
| infer | PASS | Grad-CAM 8 张 + 深度特征 237×2048 → PCA 压缩到 32 维 |
| eval | PASS | 4 模型 Cox + C-index(95%CI) + time-dependent ROC/DCA/校准 + Kaplan-Meier |

### C-index 汇总（bootstrap 95% CI）

| 模型 | train | test |
|------|-------|------|
| Clinical | 0.7322 (0.6612–0.7854) | 0.4879 (0.3369–0.6541) |
| Radiomics | 0.5729 (0.4930–0.6463) | 0.4879 (0.3607–0.6208) |
| DL | 0.4734 (0.3994–0.5456) | 0.5545 (0.4003–0.6976) |
| Combined | 0.7408 (0.6715–0.7985) | 0.4606 (0.3189–0.6175) |

**说明**：train 集区分度尚可（Clinical/Combined >0.73），test 集泛化偏弱（0.46–0.55）。根源与 sol14 一致——单中心小样本（test 49 例）+ 组学特征与生存结局关联弱（Uni-Cox 仅 2 个、LASSO 仅剩 1 个特征）+ DL 仅 3 epoch（val C-index≈0.5，属验证性质非正式训练）。属方法/数据固有局限，非运行错误。

## 二、本次修复（去 onekey 化 + 跑通）

### 1. 补齐开源生存 DL 训练模块（zkey_open）
`zkey_algo/survival/` 原为空目录，`train.py` 依赖的 `run_survival` 未开源。新增：
- `zkey_open/zkey_algo/survival/run_survival.py`：基于已开源的 `run_classification` 骨架，实现 Cox 负对数偏似然（Breslow）损失的 2D CNN 生存训练；输出 `BST_{TRAIN,VAL,TEST}_RESULTS.txt`（`fname\trisk\tevent\tduration`）与 `best_model.pth`；CPU/GPU 自适应。
- `zkey_open/zkey_algo/survival/__init__.py`：包入口。
- **风险裁剪**：Cox 损失与预测均 `clamp(risk, -20, 20)`，防止 3 epoch 下输出发散到 1e19。

### 2. 适配 init_from_zkey 加载单输出生存模型
`zkey_open/zkey_algo/custom/components/comp2.py` 的 `init_from_zkey` 从 checkpoint 的 `fc/classifier` 权重自动推断输出维度（生存=1），兼容生存模型的 Grad-CAM 与特征提取。

### 3. 清理 sol26 脚本残留
- `dataset.py`：删除 Jupyter `display()`、重复 Step0、错误 ID 映射；改 `val→test` 统一；分层拆 DL 的 train/val/test，输出 3 列 TSV。
- `train.py` / `eval.py` / `inference.py`：删除 `if __name__` 之后的 Step 残留与 `IPython.display`，改为纯函数 + 入口；`main.py` 显式调用 `xxx.run()`。
- 统一风险分数约定（越大风险越高）：C-index 用 `concordance_index(duration, -risk, event)`，time-dependent AUC 用 `analysis_pred_binary(gt, risk)`。

### 4. 配置与依赖
- `config.yaml`：`data_pattern` → `crop2d`（2D 切片），新增 `survival_file`/`rad_features_file`/`test_file`，`subsets` 对齐实际数据 `[train, test]`。
- 复用预提取 `E:/kunai/data/imaging/CT/rad_features.csv`（237×108）避免慢速重提取。
- 向 `meddl-cpu` venv 安装 `lifelines`（生存分析必需，原缺失）。

## 三、复现命令

```bash
cd "E:/kunai/solutions/sol26.radiomics-2D_deep_learning-single_multi_center-survival_analysis-clinical"
export PYTHONPATH="E:/kunai/zkey_open"
export MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE
PY="C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu/Scripts/python.exe"
"$PY" main.py --mode data
"$PY" main.py --mode train   # 约 2 分钟（resnet50 × 3 epoch，CPU）
"$PY" main.py --mode infer
"$PY" main.py --mode eval
```

## 四、产物清单

```
split_info/label-RND-0.csv                     # 237 例（train/test）
split_info/{train,val,test}-RND-0.txt          # DL 3 列 TSV
dl_models/resnet50/best_model.pth              # 生存模型权重
dl_models/resnet50/viz/BST_*_RESULTS.txt       # DL 风险分数
dl_models/resnet50/Grad-CAM/                   # 8 张 Grad-CAM
features/features.csv                          # 237×2049 深度特征
features/compress_features.csv                 # PCA 32 维
results/{Clinical,Radiomics,DL,Combined}_cox_predictions_{train,test}.csv
results/metrics.csv                            # C-index 汇总
results/time_dependent_metrics.csv             # 时间依赖 AUC
data/statics.csv                               # 临床基线统计
img/*.svg                                      # 20 张（ROC/DCA/校准 + KM）
```

## 五、遗留说明

- **DL 为验证性质**：3 epoch + 小样本，val C-index≈0.5；正式训练需在 2 号机 GPU 上增大 epoch（50 左右）并加入 resnet101/vgg19 对比。
- **未实现**：原方案的 nomogram（需自备 nomo-fusion.csv 的 NomoFusion 步骤）与组学特征饼图/聚类热图（可选可视化），不影响主链路。
