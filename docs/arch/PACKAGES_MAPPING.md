# webapp 33 脚本 ↔ packages 核心库映射表

> 用途：把 `webapp/scripts/` 的 33 个 `.py` 脚本接到 `packages/` 核心库时的对照底稿。
> 生成时间：2026-08-14 ｜ 原状为「松耦合」——33 个脚本零 import 核心库，全部用 `np.random` 内联模拟数据。

## 接入进度（2026-08-14 更新）

已完成 **工程标准化**（`app/` 包 + `static/` + `scripts/` + `config.yaml` + `pyproject.toml` + `run.py` + `tests/`，删除 Jupyter 与遗留脚本），并完成 **medstat 18 模块全量补齐 + 临床统计主线 11 脚本全部接入**。

### 临床统计主线（11 个脚本，全部接入 medstat ✅）

| 脚本 | 接入库 | 验证结果 |
|---|---|---|
| 01_descriptive_statistics | `medstat/01 descriptive_normality` | ✅ 描述统计 + 正态性 + Table1 |
| 02_hypothesis_test | `medstat/04 hypothesis_testing` | ✅ t/MWU/卡方/Fisher 自适应 |
| 03_correlation_analysis | `medstat/06 correlation_regression` | ✅ Pearson/Spearman + 多元回归 |
| 04_logistic_regression | `medstat/08 logistic_regression` | ✅ 单/多因素 OR（BMI OR=0.87 p=0.011） |
| 05_cox_regression | `medstat/11 cox_confounding` | ✅ 粗 HR→aHR |
| 06_survival_analysis | `medstat/10 survival_analysis` | ✅ KM + Log-rank |
| 7_亚组分析 | `medstat/14 subgroup_forest_plot` | ✅ 亚组 OR + 森林图 |
| 8_psm倾向性评分匹配 | `medstat/12 propensity_score_matching` | ✅ PS + 最近邻匹配 + SMD |
| 9_中介效应分析 | `medstat/17 mediation_analysis` | ✅ Baron-Kenny + Bootstrap CI |
| 10_阈值效应分析 | `medstat/16 threshold_effect` | ✅ 分段回归找拐点 |
| 11_样本量计算 | `medstat/18 sample_size` | ✅ 6 函数正常 |

### 其余主线

| 脚本 | 接入库 | 验证结果 |
|---|---|---|
| 04_interpretability | `meduncertainty` | ✅ ECE 0.253→0.028 |
| 01_中医bert预训练 | `medllm` | ✅ SKILL/RAG/语义熵 |
| 03_舌象报告生成 | `medllm` | ✅ 检索+辨证提示 |
| 01_wstmd | `medkg` | ✅ NER→建图→多跳推理 |
| sol14 生存分析 | `medbio.lasso_cox` | ✅（注：ISTA 教学版） |

> **变更说明**：8_psm / 9_中介 原接 `medcausal`，因本机 anaconda 环境缺 `_multiprocessing.pyd`（medcausal→sklearn→joblib/loky 硬依赖，导致 `ModuleNotFoundError`），改为接 `medstat/12`、`medstat/17`（纯 statsmodels + 手写实现，无此依赖）。临床统计主线从此**完全走 medstat**，不再依赖 medcausal/sklearn。

> **medstat 现状**：原 13 个空目录已全部补齐为标准 `src/<pkg>/` 结构（03-07、09、11-17），18 个模块 `run_analysis.py` 全部用真实数据（clinical.csv / Quantitative_data.csv / survival_data.csv）跑通。

---

## 一、packages 现状盘点

`packages/` 实际是**两种形态混存**，这是接入前必须认清的前提。

### A. 7 个「真·可 import 库」（标准嵌套包，`__init__.py` 暴露函数）

| 包 | 公开 API（可直接 `from 包 import`） | 领域 |
|---|---|---|
| `medllm` | `SkillLoader`, `SimpleRAG`, `PromptBank`, `semantic_entropy` | 大语言模型 |
| `medkg` | `TCMOntology`, `TCMNER`, `RelationExtractor`, `KnowledgeGraph`, `GraphRAG` | 中医知识图谱 |
| `medbio` | `differential_expression`, `wgcna_modules`, `lasso_cox` | 组学生信 |
| `medcausal` | `propensity_score`, `ipw_estimate`, `smd`, `mediation_analysis`, `evalue`, `mr_ivw`, `mr_egger` | 因果推断 |
| `meddrug` | `morgan_fingerprint`, `maccs_fingerprint`, `tanimoto`, `tanimoto_matrix`, `check_incompatibility`, 十八反/十九畏 | 药物 AI |
| `medspectra` | `snv`, `msc`, `savgol`, `derivative`, `plsr`, `svr_model`, `rpd`, `rmse` | 光谱计量 |
| `meduncertainty` | `edl_predict`, `edl_uncertainty`, `conformal_prediction`, `temperature_scaling`, `expected_calibration_error` | 不确定性量化 |

### B. 4 个「脚本集 / 半成品」（无 `__init__.py`，**不能直接 import**）

| 目录 | 真实形态 | 覆盖范围 |
|---|---|---|
| `medstat` | **18 个模块**，脚本式 `run_analysis.py`/`main()`；仅 `02_three_line_table.generate_table1()` 与 `18_sample_size_calculation/sample_size.py`（6 个纯函数）可直接 import。README 描述的标准 `src/` 结构尚未落地 | 临床统计全流程 |
| `medml` | **空壳**——只有 `config.yaml`/`README`/`requirements`，无 `.py` 代码 | 机器学习（缺代码） |
| `meddl` | `end2end_*` argparse 训练流水线（`--mode data/train/eval/infer`）+ `feature_extraction_*` + `image_detection`/`image_segmentation` | 深度学习 |
| `medtools` | 中文脚本集（标注/DICOM/ComBat/分割），**依赖 `zkey_algo`**（位于根目录 `zkey_envs/`） | 影像工具 |

**结论**：packages 里真正「拿来即用」的是 7 个标准包；覆盖 webapp 统计/深度学习需求最多的 `medstat`、`meddl` 反而是脚本式，需要薄封装。

---

## 二、33 脚本 → packages 映射总表

图例：✅ 可直接 import ｜ 🔶 需薄封装（脚本式抽函数 / argparse 入口） ｜ ❌ 无对应（需新建）

### 1. 临床统计（11 个）

| webapp 脚本 | 功能 | packages 对应 | 状态 |
|---|---|---|---|
| 01_descriptive_statistics | 描述统计+正态性+三线表 | `medstat/01` + `medstat/02.generate_table1()` | 🔶（table1 函数可直接 import） |
| 02_hypothesis_test | t/MWU/卡方自适应 | `medstat/03` + `medstat/04` | 🔶 |
| 03_correlation_analysis | 相关+线性回归+RCS | `medstat/06` + `medstat/15` | 🔶 |
| 04_logistic_regression | 单/多因素 Logistic+森林图 | `medstat/08` + `medstat/09` | 🔶 |
| 05_cox_regression | Cox+PH 检验 | `medstat/11` | 🔶 |
| 06_survival_analysis | KM+Log-rank | `medstat/10` | 🔶 |
| 7_亚组分析 | 亚组森林图 | `medstat/14` | 🔶 |
| 8_psm倾向性评分匹配 | PSM | `medcausal.propensity_score/ipw_estimate/smd` ｜ 兜底 `medstat/12` | ✅ |
| 9_中介效应分析 | 中介分析 | `medcausal.mediation_analysis` ｜ 兜底 `medstat/17` | ✅ |
| 10_阈值效应分析 | 阈值效应 | `medstat/16` | 🔶 |
| 11_样本量计算 | 样本量 | `medstat.sample_size`（6 函数） | ✅ |

### 2. 机器学习（4 个）

| webapp 脚本 | 功能 | packages 对应 | 状态 |
|---|---|---|---|
| 01_radiomics_feature_extraction | PyRadiomics 特征提取 | `medml` 空壳 → 参考 `meddl/feature_extraction_2d` | ❌ |
| 02_feature_selection | ICC/LASSO/XGBoost 筛选 | `medstat/13`（预测模型，部分） | 🔶 |
| 03_structured_modeling | 5 模型+5 折 CV+ROC | `medml/structured` 仅 config，无代码 | ❌ |
| 04_interpretability | SHAP+Nomogram+校准 | `meduncertainty.temperature_scaling/ECE`（校准部分）；SHAP/Nomogram 无封装 | 🔶 |

### 3. 深度学习（7 个）

| webapp 脚本 | 功能 | packages 对应 | 状态 |
|---|---|---|---|
| 01_2d_classification | ResNet-50 迁移学习 | `meddl/end2end_binary` | 🔶（argparse 训练入口） |
| 02_3d_classification | 3D CNN | `meddl/end2end_binary/train_standard_3d` | 🔶 |
| 03_unet_nnunet分割 | 医学图像分割 | `meddl/image_segmentation` | 🔶 |
| 04_yolo目标检测 | 目标检测 | `meddl/image_detection` | 🔶 |
| 05_扩散模型生成 | 图像生成 | 无（meddl 无生成模块） | ❌ |
| 06_多模态融合 | 图像+临床融合 | `meddl/feature_extraction_2d`+`_text` 组合，无独立融合模块 | ❌ |
| 07_grad-cam可解释性 | CAM 可视化 | 无专门 CAM 封装 | ❌ |

### 4. 大语言模型（5 个）

| webapp 脚本 | 功能 | packages 对应 | 状态 |
|---|---|---|---|
| 01_中医bert预训练 | BERT 微调 | `medllm.finetune`（LoRA，重依赖可选） | ✅ |
| 02_text_feature_extraction | BERT 特征提取 | `medllm` 无专门接口；`SimpleRAG` 有 embedding 能力 | 🔶 |
| 03_舌象报告生成 | 文本生成 | `medllm.PromptBank` + `SimpleRAG` | ✅ |
| 04_证候文本分类 | 文本分类 | `medllm` 无分类器封装 | 🔶 |
| 05_多模态融合建模 | 图文融合 | 无 | ❌ |

### 5. 知识图谱（1 个）

| webapp 脚本 | 功能 | packages 对应 | 状态 |
|---|---|---|---|
| 01_wstmd | KG 嵌入+弱监督检测 | `medkg`（TCMOntology/TCMNER/RelationExtractor/KnowledgeGraph/GraphRAG）覆盖 KG 侧；弱监督检测网络需自建 | 🔶 |

### 6. 完整方案（5 个）

| webapp 脚本 | 功能 | packages 对应 | 状态 |
|---|---|---|---|
| sol01 传统组学-单中心-临床 | 组学+临床建模 | `medstat/13` + `medml`(空) | 🔶 |
| sol05 深度学习-迁移-多中心 | DL 迁移多中心 | `meddl/end2end_binary` | 🔶 |
| sol11 组学+DL融合-临床 | 特征融合 | `meddl/feature_extraction_*` | 🔶 |
| sol14 传统组学-生存分析 | 生存预测 | `medbio.lasso_cox` + `medstat/10`/`11` | ✅ |
| sol33 文本+临床-单多中心 | NLP+临床联合 | `medllm` + `medstat` | 🔶 |

---

## 三、汇总与改造建议

### 数量分布

| 状态 | 数量 | 构成 |
|---|---|---|
| ✅ 可直接 import | **8** | 8_psm、9_中介、11_样本量（medcausal/medstat 函数库）、4_llm 的 01/03（medllm）、sol14（medbio）等 |
| 🔶 需薄封装 | **17** | 统计类大部分（medstat 脚本式）、DL 类（meddl argparse）、5_kg 等 |
| ❌ 无对应需新建 | **8** | 扩散生成、Grad-CAM、多模态融合、medml 覆盖的机器学习 4 个、舌象报告部分 |

### 三层接入策略（按成本从低到高）

1. **先接 7 个标准包（零改造成本）**：`medcausal`、`medbio`、`medllm`、`medkg`、`meduncertainty`、`meddrug`、`medspectra` 已是标准库，webapp 脚本加 `sys.path` 或 `pip install -e packages/<name>` 即可 `import`，把内联 `np.random` 换成真实数据加载函数。命中 8 个脚本。

2. **再薄封装 medstat（功能最全、覆盖最广）**：`medstat` 18 个模块正好覆盖统计类 11 个脚本的全部需求，但需把每个 `run_analysis.py` 的 `main()` 抽成可传参函数（或按 README 补建 `src/` 结构）。这一步做完，统计类 11 个脚本全部打通。

3. **meddl 走 CLI 包装、medml 需补代码**：`meddl` 已是 argparse 流水线，webapp 的 DL 脚本可改成「生成 config.yaml → 调 `main.py --mode train`」；`medml` 是空壳，机器学习 4 个脚本在 packages 里无对应实现，需新建或从 `solutions/` 反哺。

### 两个必须注意的坑

- **`medtools` 依赖 `zkey_algo`**，而 `packages/` 下已无 `zkey_algo`（在根目录 `zkey_envs/`）。接 medtools 前需确认该依赖环境。
- **README 已过时**：根 README 写的是 `zkey_algo/zkey_core/zkey_toolkit/zkey_comp`，实际 packages 已是 `medstat/medml/meddl/medllm/medkg/medtools` + 5 个新增包（medbio/medcausal/meddrug/medspectra/meduncertainty）。建议同步更新 README。
