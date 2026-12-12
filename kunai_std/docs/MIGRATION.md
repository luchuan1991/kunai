# 平台功能迁移对照

> 源：`D:/OnekeyPlatform/onekey_comp`（组件库）+ `D:/OnekeyPlatform/onekey_web`（Web 控制台）
> 目标：`kunai_std`
> 盘点脚本：`python kunai_std/tools/feature_scan.py` → `docs/feature_inventory.json`

## 0. 先说结论

| 资产 | 数量 | 直替/等价 | 新增实现 | 不迁移 |
|---|---:|---:|---:|---:|
| 组件笔记本 | 96 | — | — | — |
| 组件函数符号 | 108 | 74 | 22 | 12 |
| 方案（论文流水线） | 41（421 步） | — | 5 个可执行模板覆盖 | 检测/生成类 6 条 |
| Web 接口 | 29 | 17 | 12 | 0 |
| 后端 Python 文件 | 99（98 个 Pyarmor 加密，1 个明文） | — | — | — |

**关键事实**：`onekey_web` 的 98 个 `.py` 全部被 Pyarmor 8.5.8 加密，源码不可读。
接口是按**前端 bundle 里的真实契约**（`/api/...`、请求字段）重建的，不是猜的；
`onekey_comp` 的 notebook 是明文，但依赖 `onekey_algo`（不在本机），因此按**代码里实际调用的 108 个符号**
逐个重建，而不是照抄单元格。

### 许可边界（必须遵守）

`onekey_comp/LICENSE` 是 **GPL-2.0**，而本库是 **Apache-2.0**。GPL-2.0 代码**不能**复制进
Apache-2.0 项目——两者不兼容。所以本次迁移的做法是：

- **只参考"功能是什么"**（notebook 的方法名、参数、产物形态），**不复制"代码怎么写"**
- 算法本体一律走本库已有实现（统计/Cox/组学），或按公开文献重写（SMOTE、DeLong、
  KernelSHAP、生境熵、TF-IDF），不抄对方源码
- 接口契约来自**前端 bundle 的路径字符串**（属于接口事实，不构成代码复制）

如果后续要批量搬运原平台的 notebook 内容，必须先解决许可问题（取得授权或整包 GPL 化），
否则不要动。

---

## 1. 组件符号对照（108 条）

处置口径：

- **直替**：同名同义，换 import 即可
- **等价**：能力等价、参数或返回形态不同（表内给出替代写法）
- **新增**：本次在 kunai_std 内新写的实现
- **不迁**：写死路径、调试脚手架、需外部权重/服务，明确说明原因

### 1.1 传统组学与筛选（`custom.components.comp1`）

| 原符号 | kunai_std 落点 | 处置 |
|---|---|---|
| `draw_matrix` | `stats.viz.corr_heatmap` | 直替 |
| `normalize_df` | `ml.features.TabularEncoder`（训练集 fit、验证集 transform） | 等价 |
| `select_feature` | `radiomics.selection.select_features`（ICC→方差→相关→单变量→Lasso） | 直替 |
| `icc_filter_features` | `radiomics.icc_filter` | 直替 |
| `compress_df_feature` | `stats.pca_analysis`（取前 k 主成分 + 载荷） | 等价 |
| `analysis_features` | `stats.describe_data` + `ml.explain_model` | 等价 |
| `smote_resample` | `ml.smote`（少数类识别、类别列沿用父样本） | **新增** |
| `merge_results` | `ml.metrics_table`（多模型一行一个，直接进 Table 2） | **新增** |
| `plot_DCA` | `stats.prediction_model`（含 DCA） | 等价 |
| `draw_calibration` | `stats.calibration_binary` | 直替 |
| `draw_roc` / `draw_roc_per_class` | `stats.roc_delong` / `ml.metrics_table`（按类循环） | 等价 |
| `plot_HR` | `stats.forest_plot`（Cox 森林图） | 等价 |
| `plot_feature_importance` | `ml.feature_importance` / `ml.explain_model` | 直替 |
| `plot_learning_curve` | `ml.learning_curve`（含过拟合判读） | **新增** |
| `plot_cv_roc_from_files` | `ml.cv_roc`（多模型折外 ROC 叠加） | **新增** |
| `variable_analysis` | `stats.uni_multivar` / `stats.univariate_screen` | 直替 |
| `get_binary_gt` / `get_binary_prediction` | `df[col].eq(正类).astype(int)` + `ml.evaluate_binary` | 等价 |
| `human_boost` | `ml.metrics_table` + `stats.auc_compare_table`（人机同批、配对检验） | 等价 |
| `get_colors_from_config` | `core.io.style()`（Okabe-Ito 统一配色） | 等价 |

### 1.2 结构化建模与深度特征（`custom.components.comp2` / `datasets`）

| 原符号 | kunai_std 落点 | 处置 |
|---|---|---|
| `extract` / `extract3d` | `dl.extract_features`（2D/3D，出 CSV 供融合） | 直替 |
| `init_from_model` / `init_from_onekey` / `init_from_onekey3d` | `dl.load_pretrained` | 等价 |
| `print_feature_hook` / `reg_hook_on_module` | `dl.gradcam` 内部钩子 | 不迁（调试脚手架，未暴露为 API） |
| `show_cam_on_image` | `dl.gradcam` | 直替 |
| `target_layer_mapping` | `dl.gradcam` 的层名解析 | 等价 |
| `split_dataset` / `split_dataset4sol` | `ml.split_cohort`（随机/按中心/按时间） | 直替 |
| `default_loader` | `dl.ImageFolderDataset` / `dl.make_loader` | 直替 |

### 1.3 评价指标（`custom.components.metrics` / `delong`）

| 原符号 | kunai_std 落点 | 处置 |
|---|---|---|
| `analysis_pred_binary` | `ml.metric_summary`（AUC+Bootstrap CI、SEN/SPE/PPV/NPV、Brier） | **新增** |
| `calc_sens_spec` | `ml.evaluate.metrics`（取 sensitivity/specificity） | 等价 |
| `calc_value_95ci` | `stats.describe_data`（均值 95%CI，n<30 用 t） | 等价 |
| `IDI` / `NRI` | `stats.nri_idi`（含 Bootstrap CI） | 直替 |
| `calc_95_CI` | `stats.roc_delong`（DeLong 区间） | 直替 |
| `delong_roc_test` | `stats.compare_auc_paired` + `stats.auc_compare_table`（多模型 + BH 校正） | 直替 + **新增** |

### 1.4 统计与生存（`custom.components.stats` / `survival`）

| 原符号 | kunai_std 落点 | 处置 |
|---|---|---|
| `clinic_stats` | `stats.table1` | 直替 |
| `clinic_stats_pluralism` | `stats.batch_compare` | 直替 |
| `get_x_y_survival` | `stats.survival_analysis`（内部整形） | 等价 |
| `lasso_cox_cv` | `stats.penalized_regression(family="cox")` | 直替 |
| `plot_HR` | `stats.forest_plot` | 等价 |

### 1.5 生境与解释（`custom.components.habitat` / `viz`）

| 原符号 | kunai_std 落点 | 处置 |
|---|---|---|
| `habitat_viz` / `habitat_viz2D` | `radiomics.habitat_partition` + `stats.viz` | 等价 |
| `cal_unsupervised_ITHscore` | `radiomics.ith_score`（熵+Simpson+强度离散度） | **新增** |
| `shap_clf.get_explainer` / `get_shap_value` / `transformer_shap.shap_viz` | `ml.shap_values` + `ml.shap_summary`（线性精确解，黑盒蒙特卡洛） | **新增** |

### 1.6 文本（`text.series_desc` / `utils.key2`）

| 原符号 | kunai_std 落点 | 处置 |
|---|---|---|
| `cut_words` | `ml.tokenize_zh`（字符 n-gram，零词典） | **新增** |
| `key2tfidf` | `ml.tfidf_features` / `ml.add_text_features` | **新增** |

### 1.7 工具与脚手架（`Manager` / `OnekeyDS` / `utils`）

| 原符号 | kunai_std 落点 | 处置 |
|---|---|---|
| `onekey_show` | `kunai-std list` | 不迁（内网无视频，改由能力清单承担） |
| `OnekeyDS.ct/.mr/.survival/.grade/.phy_bio/.ct_features/.Metabonomics` | CLI `--data` / `--root` 显式传路径 | 不迁（写死路径是迁移障碍本身） |
| `get_param_in_cwd` | CLI 参数 / 方案 `spec.vars` | 不迁（隐式读 cwd 不可复现） |
| `init_CN` | `core.io.style()` | 直替 |
| `print_join_info` | `stats.merge_datasets`（匹配率/丢行/重复 ID） | 直替 |
| `MultiProcess` | 命令行批处理 + 各函数内部向量化 | 不迁（并行策略属调用方） |
| `construct_param_grid` | `ml.param_grid` | **新增** |
| `*_covert2voc` / `clf_covert2rec` | — | 不迁（检测框格式转换，本库不做目标检测） |

### 1.8 训练入口（`classification` / `segmentation` / `survival` 等 `main`）

| 原入口 | kunai_std 落点 | 处置 |
|---|---|---|
| `classification.run_classification` / `classification3d` | `dl.train_image_classifier` | 直替 |
| `survival.run_survival` / `survival3d` / `structure_dnn.run_structure_survival` | `radiomics.train_survival` + `stats.survival_prediction` | 等价 |
| `regression.run_regression` | `stats.ols` / `ml.train_classifier(task="regression")` | 等价 |
| `segmentation.run_segmentation` / `eval_segmentation` | `dl.train_segmenter` / `dl.segment_folder` / `dl.case_metrics` | 直替 |
| `segmentation3D.*` | `dl.train_segmenter`（2D 逐层拼 3D） | 等价 |
| `detection.*` | — | 不迁（目标检测流水线，需 torch + 标注格式） |
| `end2end.run_OnekeyNet` / `structure_dnn.run_structure_OnekeyNet` | — | 不迁（专有网络结构，无源码与权重） |
| `fusion.MultiTransformer.run_model` | `ml.fuse_views`（多视图自适应加权） | 等价（不含 Transformer 端到端） |
| `mietb.*`（6 个：seg/patch2predict/super_res/lung/us/abdominal/dental） | `dl.segmentation` + 自备权重 | 不迁（预训练权重随商业发行包，不在本机） |

> **不迁 ≠ 功能消失**：`mietb` 的 6 个模型是"特定器官的预训练分割器"，本库给的是
> 通用 2D U-Net 训练/推理链路（`dl seg-train` / `seg-predict`），用自己的数据训一版即可；
> 差的是"开箱即用的权重"，不是能力。

---

## 2. Web 接口对照（29 → 17 条 REST）

原接口按"方案 / 阶段 / 步骤 / 调参 / 配置 / 工具"六组组织，且路径是动词式
（`/solution/stage/run`）。新接口按资源式重排，语义一一对应：

| 原接口 | 新接口 | 说明 |
|---|---|---|
| `/solList`、`/solutions` | `GET /api/solutions` | 方案列表 |
| `/solutions/save` | `POST /api/solutions/save` | 新建/覆盖 |
| `/solution/stage/stepList` | `GET /api/solutions/{id}/steps` | 步骤清单 + 最近状态 |
| `/solution/stage/run` | `POST /api/solutions/{id}/run` | 跑全部或指定若干步 |
| `/solution/step/run` | `POST /api/solutions/{id}/steps/{step}/run` | 跑单步（`force` 重跑） |
| `/solution/stage/rerun` | 同上 + `{"force": true}` | 重跑即带 force |
| `/solution/stage/stop`、`/solution/step/stop` | `POST /api/runs/{run_id}/stop` | 当前步骤结束后停止 |
| `/solution/step/runtime/logs` | `GET /api/runs/{run_id}/logs` | 可按 `step` 过滤、`tail` 截断 |
| `/solution/step/runtime/files` | `GET /api/runs/{run_id}/files` | 产物清单 |
| `/solution/step/runtime/content` | `GET /api/runs/{run_id}/content?path=` | 读产物（限运行目录内） |
| `/solution/file/content` | 同上 | 合并 |
| `/config/params`、`/config/save`、`/config/save/handle` | `GET/POST /api/config` | 全局配置 |
| `/tools`、`/toolList`、`/tools/runLogLines` | `GET /api/capabilities` | 改为能力注册表自动生成 |
| `/tune/*`（generate/start/pause/resume/items/record/params/save/delete/item/retry 共 11 个） | `ml.grid_search` / `ml.random_search`（Python 与方案步骤两层） | **未做异步调参队列**：单机场景同步搜索即可，CV 全表落盘可追溯 |
| `/experiment-detail`、`/experiment-tune`、`/tool-detail` | 前端页面，非接口 | 不迁（本次只迁后端能力） |

**没迁的 11 个调参接口**是唯一的功能缺口：原平台是把调参做成"批量任务队列 + 暂停/续跑"。
本库给的是同步搜索（`grid_search` 全表落盘、`random_search` 覆盖大空间），
真需要"跑一夜、早上看结果"时，用 `solutions` 把搜索包成一步 + 后台服务轮询即可，
但**队列持久化、任务优先级、失败重试**这三件事没有对应实现。

---

## 3. 方案：42 条原方案 → 19 条唯一设计

### 3.1 为什么去重

原平台 41 条、kunai 主仓 40 条，按 sol 编号合并后并集 **42 条**（sol24 只在主仓，
sol41/42 只在原平台）。其中相当一部分是"同一设计换中心数"：

| 原方案 | 实际差异 | 合并为 |
|---|---|---|
| sol1 单中心 / sol2 多中心+调参 | 中心数、是否调参 | `rad_clinical_binary` |
| sol3 多中心瘤内瘤周 / sol18 单多中心瘤内瘤周任意对比 | 中心数、对比方式 | `rad_intratumor_peritumor` |
| sol4 多模态融合 / sol7 模态对比 / sol10 配准+模态对比 | 是否配准、是否对比 | `rad_multimodal_fusion` |
| sol9 / sol17 大生境 / sol21 区域对比 | 区域粒度 | `rad_habitat` |
| sol5 深度 CV / sol29 2D 深度二分类 | 是否交叉验证 | `deep2d_binary` |
| sol8/11/12/15/25/36/37/38（2D/2.5D/3D/多通道/勾画前端/ZkeyWeb） | 深度分支维度与前端 | `deep_radiomics_fusion` |
| sol26/27/39（组学+2D/2.5D/3D 深度，生存） | 深度维度 | `deep_radiomics_survival` |
| sol6/16/23/30/31/41（弱监督/有监督/MIL/多序列） | 监督方式与聚合 | `pathology_weakly_supervised` |
| sol28/34/40（ZkeyNet / Ultra） | 网络规模 | `zkeynet` |

**单中心不是一条独立方案，而是多中心方案的参数。** 每条设计用 `centers` 声明支持范围，
执行时用 `center_col` 切换：

```python
# 单中心（默认）：随机划分训练/测试
spec = library.build("rad_clinical_binary", data="d.csv", outcome="y", features=[...])

# 多中心：按中心留出外部验证集
spec = library.build("rad_clinical_binary", data="d.csv", outcome="y",
                     features=[...], center_col="center")
```

给了 `center_col` 而没给 `test_center` 时，自动取数据里字母序最后一个中心做验证集，
并在 `meta.multi_center.note` 里写明用了哪个——`train_classifier` 要求两者配对，
只给一个会直接报错，这个坑已在 `build()` 里堵住。

### 3.2 19 条设计（英文命名，Zkey 系列）

每条设计另有一个可单独编辑的文件：`kunai_std/solutions/plans/<id>.plan.json`，索引见 `solutions/plans/README.md`（`kunai-std solutions export` 可重新生成）。

| id | name | task | centres | merged from | coverage |
|---|---|---|---|---|---|
| `rad_clinical_binary` | Radiomics + Clinical (Binary) | binary | single/multi | sol1, sol2 | full |
| `rad_intratumor_peritumor` | Intratumoral + Peritumoral Radiomics | binary | single/multi | sol3, sol18 | full |
| `rad_multimodal_fusion` | Multimodal Radiomics Fusion | binary | single/multi | sol4, sol7, sol10 | full |
| `rad_delta` | Radiomics Delta (Pre vs Post) | binary | single/multi | sol13 | full |
| `rad_survival` | Radiomics + Clinical (Survival) | survival | single/multi | sol14 | full |
| `rad_multiclass` | Radiomics + Clinical (Multiclass) | multiclass | single/multi | sol20 | full |
| `rad_habitat` | Habitat / Sub-region Analysis | binary | single/multi | sol9, sol17, sol21 | full |
| `rad_segmentation` | Automatic Segmentation | binary | n/a | sol22 | partial |
| `deep2d_binary` | Deep Learning 2D (Binary) | binary | single/multi | sol5, sol29 | partial |
| `deep_radiomics_fusion` | Deep + Radiomics Fusion | binary | single/multi | sol8, 11, 12, 15, 25, 36, 37, 38 | partial |
| `deep_radiomics_survival` | Radiomics + Deep Learning (Survival) | survival | single/multi | sol26, 27, 39 | partial |
| `deep_radiomics_multiclass` | Deep + Radiomics (Multiclass) | multiclass | single/multi | sol35 | partial |
| `pathology_weakly_supervised` | Pathology Weakly Supervised (incl. MIL) | binary | single/multi | sol6, 16, 23, 30, 31, 41 | blocked |
| `pathology_supervised_multiclass` | Pathology Fully Supervised (Multiclass) | multiclass | single/multi | sol19 | blocked |
| `tabular_clinical` | Structured Clinical Data (Transformer) | binary | single/multi | sol32 | full |
| `text_clinical` | Clinical Text + Tabular | binary | single/multi | sol33 | full |
| `zkeynet` | ZkeyNet / ZkeyNet Ultra (Proprietary) | binary | single/multi | sol28, 34, 40 | blocked |
| `mechanism_plus` | Mechanism Plus (Omics / Pathway) | mechanism | n/a | sol42 | partial |
| `longitudinal_exposure` | Environmental Exposure Trajectory | longitudinal | single/multi | sol24 | full |

合计：**full 10 / partial 6 / blocked 3**；17 条支持多中心（即也支持单中心）。
42 条原方案各归入恰好一条设计，`merged_from` 保留可追溯性。

### 3.3 怎么查、怎么跑

```bash
kunai-std solutions library                        # 19 条一览（含 merged_from 与覆盖度）
kunai-std solutions library --task survival        # 只看生存类
kunai-std solutions recipe --solution sol14        # 用原编号反查执行路径
kunai-std solutions code  --solution rad_survival  # 生成可复制代码
kunai-std solutions build --solution rad_survival --data d.csv --out plan.json
kunai-std solutions run   --solution rad_survival --data d.csv --center-col center
```

`library.build()` 只收能跑的步骤；需要 torch / WSI / 商业权重的步骤进 `meta.skipped`，
逐条写明原因。跑出来的结果不会让人误以为整条方案都验证过。

## 4. 怎么用（三条入口）

```bash
# 1) 命令行：看模板 → 生成方案 → 执行 → 看状态
kunai-std solutions list
kunai-std solutions build --template tabular_binary --data 数据.csv \
    --outcome 结局 --features 年龄,CRP --out 我的方案.json
kunai-std solutions run --plan 我的方案.json --workdir 结果
kunai-std solutions status --plan 我的方案.json --workdir 结果

# 2) 本地服务（默认只监听本机）
kunai-std serve --port 8848 --data server_data
curl http://127.0.0.1:8848/api/health
curl http://127.0.0.1:8848/api/capabilities

# 3) Python：能力线直接调
python - <<'PY'
import kunai_std as ks
from kunai_std.solutions import catalog, SolutionRunner
spec = catalog.build("tabular_binary", data="数据.csv", outcome="结局", features=["年龄","CRP"])
print(SolutionRunner(spec, workdir="结果").run_all()["success"])
PY
```

---

## 5. 验证记录（本机，2026-11-22）

| 项目 | 验证方式 | 结果 |
|---|---|---|
| 方案执行 | `tabular_binary` 4 步全跑 | 4/4 success，产物落 `runs/<run_id>/` |
| 断点续跑 | 同一方案重跑 | 4 步全部 skipped，不重复计算 |
| 依赖失败阻断 | 故意用不存在的列 | 失败步 failed，下游未执行 |
| 服务生命周期 | save → run → 轮询 → logs/files/content | 状态 pending→running→success，产物可读 |
| 路径穿越 | `content?path=../../config.json` | 403 拒绝 |
| SMOTE | 30:90 不平衡 → ratio 1.0 | 阳性率 0.50，类别列无新水平 |
| PR 曲线 | 平均精度 | 0.792（积分方向修正后为正） |
| 学习曲线 | 160 例，3 点 | 训练/验证间隙 0.005–0.015 |
| 网格搜索 | 3 组参数 × 3 折 | 全表落盘，最优组标注 |
| SHAP | 线性模型概率重构 | 最大偏差 3.9e-16 |
| ITH | 球体 + 单侧强化 | 熵 0.97、Simpson 0.65、score 0.77（0–1 内） |
| AUC 两两检验 | 3 模型 3 组比较 | ΔAUC/Z/P/q 齐全，q≥P |

---

## 6. 已知边界（必须知道）

1. **内置组学引擎只有 59 维**（firstorder/shape/glcm）。要 GLRLM/GLSZM/小波，装
   `pyradiomics==3.1.0 + SimpleITK`，或换 `--engine pyradiomics`。
2. **深度学习本机未验证**（无 torch）：代码路径与形状约定有测试，但训练/推理未实跑。
   服务器首次运行请用 3–5 例、2 个 epoch 试。
3. **服务无鉴权**，默认只听 `127.0.0.1`。涉及患者数据时不要直接开 `0.0.0.0`。
4. **调参队列未实现**（原平台有批量暂停/续跑）。单机同步搜索够用，大规模搜索需自行加队列。
5. **MIET 6 个预训练分割器与 2 个 OnekeyNet 未迁**：缺权重与结构源码，不是封装问题。

## 7. Sol42（机制+）逐条处置

`comp9-Solutions/Sol42. 机制+` 是全库唯一带**可读源码**的方案（1486 行 `bioexpression.py`
+ 1143 行 `plot_distribution.py` + 3 个 notebook），所以单独列一节核对。

| 原文件 / 函数 | 原功能 | kunai_std 落点 | 处置 |
|---|---|---|---|
| `bioexpression.de_fit` | 校正批次/年龄/性别的差异表达（逐基因 OLS） | `omics.de_adjusted` | **重写**（独立实现，向量化 + BH） |
| `bioexpression.standard` / `pca` | 标准化与 PCA | `omics.logcpm` / `omics.sample_pca` | **重写** |
| `bioexpression.hypergeom` | 上尾超几何 | `omics.ora`（已有） | 复用 |
| `bioexpression.running` | GSEA running enrichment score | `omics.gsea_preranked`（已有） | 复用 |
| `bioexpression.py` 36 幅图 + 七板块 + 四段解读 + HTML | 表达谱探索报告 | `omics.explore_report` + `omics.interpretation` | **重写**（10 图 / 七板块齐全） |
| `plot_distribution.py`（6 函数） | 带注释条与连续色条的整合热图 | `viz.annotated_heatmap` | **重写** |
| `Step Aux3`（61 cells） | 结构化数据建模：归一化→相关→筛选→Lasso→多模型→DCA/混淆矩阵 | `ml.train_classifier` / `stats.uni_multivar` / `stats.prediction_model` / `ml.smote` | 前几轮已覆盖 |
| `notebook_gallery` / `write_report` | 把图与解读拼成 HTML 报告 | `explore_report` 写 `report.html`；`omics_report` | 等价替代 |
| `Chart` / `Axes` / `save` / `tab` | 自研绘图框架（自建 SVG canvas） | `core.io.style()` + `Result.add_figure` | 不迁（脚手架，无功能价值） |

### 7.1 数值验证（本机实测）

| 校验项 | 方法 | 结果 |
|---|---|---|
| OLS 与 t 检验口径一致 | 不校正协变量时比较 logFC | 最大绝对差 **1.6e-14**，P 值秩相关 1.000 |
| 协变量校正确实生效 | 校正 batch/age/sex 前后比较 | logFC 相关 0.996，**30.8%** 基因变化 >20% |
| 混杂拒绝 | 让分组与批次完全重叠 | 正确抛「设计矩阵秩亏」 |
| 报告完整性 | 7 板块 × 四段解读 | `report.html` 19 KB，七板块文本齐全 |
| 信号检出 | 植入 10 个上调 2 倍的基因 | top-20 差异基因命中 ≥8 |

### 7.2 与原实现的差异（不是缩水，是有意取舍）

| 项 | 原实现 | 本库 | 原因 |
|---|---|---|---|
| 图数量 | 36 幅 | 10 幅（七板块各 1–2 幅） | 原图多为同一数据的不同视角；保留"读者必须看的那几张" |
| 生物学解读 | 针对 demo 数据写死的结论 | 模板化生成 + 明确标注需验证 | 自动生成的机制结论若无依据即为编造 |
| 报告形式 | 自研 canvas 拼 HTML | matplotlib 出图 + 简洁 HTML | 不引入第二套绘图栈 |
| 富集库 | 随方案带一个 demo GMT | 内置 KEGG/GO/Reactome/Hallmark + 任意 GMT | 覆盖更广，离线可用 |
