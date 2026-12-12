# sol38 跑通报告（3D 深度学习迁移 + 组学 + 临床 多中心融合，ZkeyWeb 版）

## 结论

sol38（`3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical-ZkeyWeb`）
已完整跑通 **Step0 数据划分 → Step1.1 3D 训练 → Step1.2 DL 特征 → Step3 组学 → Step4 融合 →
Step5 临床 → Step6 汇总/Nomogram** 全流程，产出最终指标 `results/metrics.csv` 与 Nomogram 图。

sol38 是 sol12 的 ZkeyWeb 变体（Step 脚本而非 main.py）。原版 Step 脚本面向私有加密库与
原作者机器路径编写，本次按开源库 `zkey_algo`（`packages/medml`）逐一适配后跑通，全程 CPU。

## 数据与划分

- 数据源：`E:/kunai/data/imaging/CT`（237 例 CT，`images/*.nii.gz` 形状 `(160,160,20)`，`masks/*.nii.gz`）
- 多中心 label `label_multicenter.csv`（train/val）→ 三组划分：train=131 / val=57 / test=49
- 组学特征复用预提取 `rad_features.csv`（237×108），避免慢速重提取

## 关键修复（原版 Step 脚本 → 开源库适配）

| # | 问题 | 修复 |
|---|------|------|
| 1 | config.yaml 硬编码 `C:\Users\zkey\...` 路径 + 第103行非法 YAML（`display.linestyle` 里裸 `--`） | 重写为本地路径 + 合法 YAML，补 `batch_size/init_lr`，`sel_model.Clinic: ExTraTrees`→`ExtraTrees` |
| 2 | Step0 多中心代码鸡生蛋（读不存在的 `split_info/label-RND-0.csv`）+ 硬编码 label 路径 | 新增 `setup_split.py`，从 `label_multicenter.csv` 分层生成三组划分 |
| 3 | Step 脚本是 notebook 导出，含 `display()`/裸表达式 | 新增 `run_step.py` 运行器（注入 `builtins.display`，Agg 后端） |
| 4 | Step1.1 尾部评估段依赖不存在的 `train/Epoch-*.txt` 日志 | 精简为纯训练，开源 `run_classification3d` 直接产出 `results/DTL_*.csv` |
| 5 | Step1.2 用 `comp2.init_from_zkey3d`/`extract3d`（开源版 `NotImplementedError`） | 改写为 `classification3d.eval_classification3d.init_from_zkey3d` + `extract_features` |
| 6 | Step3 引用不存在的 `zkey_algo.custom.Manager` | 移除全部 `zkey_algo('...')` 视频教程调用 |
| 7 | `DataFrame.corr()` 前未排除 `group` 字符串列 → ValueError | Step3/Step4/Step5.2 三处排除 `labels + [group]` |
| 8 | `DataFrame.applymap`（pandas 2.3 弃用） | Step3/Step5.1 改为 `map` |
| 9 | Step5.1 多因素无显著变量 → `clinic_sel.csv` 空特征 | 退化为全部临床特征（对齐 sol12） |
| 10 | Step6.1 依赖 Epoch 日志 | 改写为读取 DTL CSV 生成 `DeepLearning_{model}_{subset}.csv` |
| 11 | Step6.4 `LogisticRegression(penalty='none')`（sklearn1.9 必须 `None`）+ `-0` 占位列 merge 冲突 | `penalty=None` + `r=r[['ID',mn]]` 去 `-0` 列 |

## 最终指标（`results/metrics.csv`）

| Signature | Train AUC | Val AUC | Test AUC | 说明 |
|-----------|-----------|---------|----------|------|
| Clinic | 0.9999 | 0.600 | 0.489 | 临床基线（ExtraTrees 过拟合，仅 8 特征） |
| Radiomics | 0.776 | 0.730 | 0.690 | 传统组学（SVM） |
| DeepLearning | 0.709 | 0.579 | 0.464 | 3D DL（resnet101） |
| **Combined** | **0.796** | **0.645** | **0.707** | Nomogram（临床 + Radiomics + DeepLearning） |

> 注：epoch=3 + 237 例小数据仅作「跑通」验证，AUC 不作最终建模结论；
> 正式建模需在 2 号机 GPU 加 epoch/调参（DeepLearning 目前接近随机）。

## 运行方式（本机 CPU）

```bash
cd "E:/kunai/solutions/sol38.3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical-ZkeyWeb"
export PYTHONPATH="E:/kunai/packages/medml"
PY="C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu/Scripts/python.exe"

"$PY" setup_split.py                              # Step0 数据划分
"$PY" run_step.py "Step1.1. 深度学习模型训练-3D.py"  # 3D 训练（约 27 min）
"$PY" run_step.py "Step1.2. 特征深度学习提取-3D.py"  # DL 特征提取
"$PY" run_step.py "Step3. 传统组学建模.py"          # 组学建模
"$PY" run_step.py "Step4. 传统组学+深度学习建模.py"  # 融合建模
"$PY" run_step.py "Step5.1. 临床基线统计分析.py"     # 临床基线
"$PY" run_step.py "Step5.2. Clinical.py"           # 临床模型
"$PY" run_step.py "Step6.1. 深度学习模型效能评估.py"  # DL 效能
"$PY" run_step.py "Step6.2 算法模型对比.py"          # 算法对比
"$PY" run_step.py "Step6.3 指标-Signature对比.py"    # 指标对比
"$PY" run_step.py "Step6.4 指标汇总-Nomogram.py"     # Nomogram 汇总
```

## 产物

- `dl_models/resnet101/viz/best_model.pth`（+ model_config.json / labels.txt）
- `features/{resnet101_features,dl_features,compress_features,resnet101_compress_features,rad_features}.csv`
- `results/metrics.csv` —— 最终指标（Clinic/Radiomics/DeepLearning/Combined × train/val/test）
- `results/{Clinic,Radiomics,DLR,DTL,DeepLearning}_*.csv`、`Nomo_*.csv` —— 各签名预测
- `img/nomogram.png` + 180 个 SVG（ROC/校准/DCA/Delong/NRI/IDI/混淆矩阵）
- `web/config` —— ZkeyWeb 部署模型文件
- `setup_split.py` / `run_step.py` —— 新增的划分与运行器
