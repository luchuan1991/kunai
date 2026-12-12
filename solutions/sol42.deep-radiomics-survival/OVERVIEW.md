# sol39 跑通报告（radiomics + 3D 深度学习 + 生存分析 + 单多中心 + 临床）

> 方案目录：`solutions/sol39.radiomics-3D_deep_learning-single_multi_center-survival_analysis-clinical`
> 运行环境：本机 CPU（`meddl-cpu` venv，torch 2.13+cpu + monai 1.6 + lifelines 0.30 + nibabel 5.4 + 补装 IPython）
> 运行方式：`PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg python "Step*.py"`

## 一、结论

sol39 全链路 Step0~Step6.2 已在本机 CPU 跑通，产出完整（组学特征、3D DL 模型、DLRadiomics 融合、Clinical/Combined 模型、C-index、时间依赖 ROC/AUC/DCA/校准、Nomogram、Grad-CAM）。

**演示数据**（60 例合成 CT，肿瘤半径与生存强相关）的 C-index 结果：

| 模型 | train | val | test |
|------|-------|-----|------|
| Clinical | 0.667 | 0.643 | 0.800 |
| Radiomics | 0.965 | 0.964 | 0.967 |
| DL | 0.970 | 0.946 | 0.933 |
| Combined | 0.955 | 0.964 | 0.967 |

3D ShuffleNet 3 epoch val_cindex=0.9511（CPU 约 1.5 分钟）。演示数据仅用于验证链路，无临床意义；正式建模去 2 号机 GPU。

## 二、补齐的开源库（packages/medml/zkey_algo）

| 组件 | 内容 |
|------|------|
| `survival3d/run_survival3d.py` | 3D 生存训练引擎（复用 classification3d.build_model(num_classes=1) + Cox 负对数偏似然），输出 `BST_{TRAIN,VAL}_RESULTS.txt` + `best_model.pth` |
| 顶层 `ZkeyDS` | 占位对象（`.ct` 属性），对齐 Step1.1/2.1 的 `okds.ct` 判断 |
| `comp2.init_from_zkey3d` | 读 viz/model_config.json 反推结构 + 加载权重 + monai transformer |
| `comp2.extract3d` | 3D 特征提取（(B,C,H,W,D)→(B,C,D,H,W) + 样本 ID 设置） |
| `metrics.get_time_dependent_gt` | 支持 DataFrame 风格（Step6.2） |
| `survival.uni_cox` | 补 `topk` / `return_info`（Step1.1 单返回、Step3.2 双返回） |
| `survival.lasso_cox_cv` | 兼容 `(X, y)` 位置参数签名，返回 Series |
| `survival.get_x_y_survival` | 补 `val_outcome` 参数 |
| `metrics.calc_value_95ci` | 兼容 `calc_value_95ci(cindex, sample_num=n)` 返回 (low, high) |

## 三、Step 脚本修复

1. **Step1.1 / Step2.1**：`corr()` 前排除 `[event_col, duration_col, 'ID', 'group']` 字符串列。
2. **Step3.1**：连续变量判断改用 map2numerical 后的 `data`（原用未映射的 `test_data`，`sum(str)` 报错）。
3. **Step3.2**：多因素无显著变量时退化为单因素显著变量（避免 Clinical 签名空）；`uni_cox` 加 `return_info=True`。
4. **Step4.1**：DL 风险分数取负（`DL=-DL`，统一为「越大=生存越久」，与 Clinical/Radiomics/Combined 的 expectation 对齐）；KM 分组 `DL<=mean` 为 High Risk。
5. **Step1.5**：`target_layer_mapping`（开源版是函数非 dict）改为自动找末 conv 层；限制 `samples[:3]`（全量 60×48 层循环会 native crash）。

## 四、关键数据格式约定（可复用）

- **clinical.csv 的 ID 必须带 `.nii.gz` 后缀**（Step3.1 对 clinical 的 ID 不做 map，而 label_file 的 ID 会 map 成 `.nii.gz`）。
- **`val-RND-0.txt` 必须含 `group != train`（val + test）**，否则 DL 只覆盖 val，Step4.1 inner merge 后 test 丢失（报 "No admissable pairs"）。
- **DL risk 方向**：survival3d 输出「risk 越大=危险」，但 Step5.1 期望「越大=生存越久」，需在 Step4.1 `get_dl` 取负统一。

## 五、产物清单

- `features/`（31 文件）：组学特征、DL 特征（compress_features.csv 32 维）、各模型 Cox 特征。
- `results/`（23 文件）：各模型 predictions、`metrics.csv`（C-index 汇总）、`time_dependent_metrics.csv`（时间依赖 AUC）、`joinit_info.csv`。
- `img/`（36 文件）：ROC/DCA/Calibration/KM（3/5 年 × 3 cohort）、`nomogram.png`。
- `dl_models/ShuffleNet/`：`best_model.pth`、`viz/BST_{TRAIN,VAL}_RESULTS.txt`、`Grad-CAM/`（144 张切片热力图）。
- 合成数据 `demo_data/`（images/masks/crop3d + clinical.csv + survival.csv），造数据脚本 `_archive/sol39_make_data.py`。

## 六、后续建议

1. **正式建模**：替换 demo_data 为真实多中心生存数据（3D nii.gz + clinical.csv），去 2 号机 GPU 训练（`model_name`/`epoch` 调大，迁移学习 resnet 用 lr=1e-3）。
2. 真实数据的组学特征若需 pyradiomics 完整 1000+ 特征，用 `custom_settings/exampleCT.yaml` 配置 + `ConventionalRadiomics(param_file=...)`。
3. Step0 数据划分脚本仍是 notebook 风格 + 硬编码，正式用建议用 `_archive/sol39_make_data.py` 的 split 逻辑重写为独立脚本。
