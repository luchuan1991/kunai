# 核心模块总览

kunai 的能力底座是 `packages/` 下的 **17 个标准化 Python 包**。每个包独立 `pyproject.toml`、自带 `README.md` 与可运行 `demo`，核心零重依赖（仅 `numpy`），重依赖（`torch` / `sklearn` / `rdkit` 等）做成可选安装。

## 一图看清分工

```
packages/
├── medstat          临床统计（描述性 / 假设检验 / 生存分析 / 量表信效度）
├── medml            机器学习（影像组学 / 结构化建模 / 可解释 SHAP）
├── meddl            深度学习（CNN / Transformer / U-Net / backbones 模型库）
├── medllm           大语言模型（RAG / Agent / Skill / 语义熵）
├── medkg            知识图谱（本体 / NER / 关系抽取 / GraphRAG）
├── medcausal        因果推断（PSM / 中介 / E-value / 孟德尔随机化 / DiD）
├── meduncertainty   不确定性量化（EDL / 保形预测 / 温度校准）
├── medbio           组学生物信息（差异表达 / ceRNA / WGCNA / LASSO-Cox）
├── meddrug          药物 AI（分子指纹 / QSAR / 网络药理 / 配伍）
├── medspectra       光谱化学计量学（SNV / MSC / CARS / PLSR）
├── medradiomics     影像组学全流程（特征 / 生境 / 建模验证 / 期刊级可视化）
├── medreport        报告导出（同一 ReportModel 渲染 HTML 与 Word）
├── medlongitudinal  纵向时序分析（delta 组学 / 轨迹 / 混合效应 / 时变生存）
├── medtcm           中医领域（HERB 属性库 / 中药统计 / 医案）
├── fig4sci          出版配图（分组柱 / 趋势 / 热图 / 森林图 / 多面板 + 成图自检）
├── fig4sci-rmd      出版配图的 R 后端（Rscript + ggplot2/patchwork 模板 + R 源码预检）
└── medtools         工具集（DICOM / NIfTI / 标注 / 可视化）
```

## 速查表

| 包 | 一句话定位 | 典型场景 | 入口方式 |
|----|-----------|---------|---------|
| `medstat` | 临床统计 | 生存分析、假设检验、量表信效度 | `medstat/10_survival_analysis/run_analysis.py` |
| `medml` | 传统 ML / 影像组学 | CSV / 影像特征建模、多中心分类回归 | `import medml` → `medml.structured`（懒加载） |
| `meddl` | 深度学习 | 图像分类 / 分割 / 检测、backbone 库 | `import meddl` → `meddl.backbones`（懒加载） |
| `medllm` | 大语言模型 | RAG、Agent、SKILL 加载、语义熵 | `from medllm import rag` |
| `medkg` | 知识图谱 | 中医本体、NER、关系抽取、GraphRAG | `from medkg import graphrag` |
| `medcausal` | 因果推断 | DML、因果中介、E-value、MR、DiD | `from medcausal import evalue` |
| `meduncertainty` | 不确定性量化 | EDL、保形预测、温度校准 | `from meduncertainty import conformal` |
| `medbio` | 组学生物信息 | 差异表达、ceRNA、WGCNA、预后签名 | `from medbio import lasso_cox` |
| `meddrug` | 药物 AI | 分子指纹、QSAR、网络药理、十八反十九畏 | `from meddrug import network_pharmacology` |
| `medspectra` | 光谱化学计量学 | NIR 预处理、变量选择、PLSR、CIELab | `from medspectra import plsr` |
| `medradiomics` | 影像组学全流程 | 特征提取、生境分割、建模验证、期刊级可视化 | `from medradiomics import ...` |
| `medreport` | 报告导出 | 一套 ReportModel 同时出 HTML 与 Word | `from medreport import assemble` |
| `medlongitudinal` | 纵向时序分析 | delta 组学、轨迹特征、GEE/混合效应、时变生存 | `import medlongitudinal` |
| `medtcm` | 中医领域 | HERB 属性库、中药统计、关联规则、医案整理 | `from medtcm import ...` |
| `fig4sci` | 出版配图（Python） | 分组柱/趋势/热图/森林图/多面板，PDF·SVG·600dpi；`fig4sci check` 自检 | `fig4sci run VIGIL` / `from fig4sci import make_forest_plot` |
| `fig4sci-rmd` | 出版配图（R 后端） | Rscript 探测、5 个 ggplot2 模板、R 源码预检 | `fig4sci-rmd doctor` / `fig4sci-rmd new forest` |
| `medtools` | 工具集 | DICOM / NIfTI 读写、标注、可视化 | `from medtools.dicom2nii import nii2dcm` |

!!! note "关于 `meddl` / `medml` 的导入"
    两者除可 `import` 的门面外，还承载完整的端到端方案目录（`meddl/end2end_*/`、`medml/structured/`）。
    `import meddl` / `import medml` **不会触发任何重依赖**（torch / sklearn 等）；子模块（如
    `meddl.backbones`、`medml.structured`）在首次访问时按需懒加载。需要运行完整方案时，直接执行其
    `main.py` / `run_analysis.py` 即可。

---

## 分包详解

### `medstat` · 临床统计
18 个纯统计模块，覆盖从描述性统计到高级生存分析的科研全流程。

- **关键模块**：描述性统计与正态性、三线表、定量/组间差异、假设检验、临床试验差异、相关与回归、线性回归（含混杂）、Logistic 回归（含混杂）、**生存分析**（KM / Cox）。
- **适用**：只有 CSV（临床指标 / 量表）的数据，产出可直接放入论文的 KM 曲线、Cox 三线表。
- **优势**：纯 `numpy` / `scipy` 实现，零黑盒，审稿人友好的可复现统计。

### `medml` · 机器学习 / 影像组学
传统机器学习与影像组学流水线，强调特征工程、建模与可解释性。

- **关键模块**：影像组学特征提取（`pyradiomics`）、结构化数据建模、多中心建模、SHAP 特征归因、模型对比。
- **全流程入口**：`kunai_std/ml/workflow.py` → `run_ml_workflow()`，对齐平台「机器学习」向导的四步
  （数据准备 → 三法筛选 → 多模型训练 → 进阶分析），一次调用出 10 张投稿级图
  （韦恩、相关热图、ROC、混淆矩阵、校准、DCA、性能对比、单变量 ROC、三法重要性、SHAP）。
  命令行：`python -m kunai_std.ml.workflow --data x.csv --outcome y --positive 事件类 --export 输出目录`。
- **适用**：CT / MRI + Mask 的传统影像组学；CSV 结构化建模。
- **优势**：把"特征提取 → 建模 → 可解释"串成标准流水线，避免数据泄露。

### `meddl` · 深度学习
含 **backbones 模型库（234 个网络定义）** 的深度学习模块。

- **关键模块**：CNN 分类、U-Net 分割、Transformer、检测、迁移学习、深度特征提取、Grad-CAM 可视化。
- **`meddl.pretrained`（权重大本营桥接）**：把 `pretrain/` 的本地权重与 backbones 架构一键装配
  （`load` / `verify` / `resolve`），离线优先，替代 `load_state_dict_from_url` 运行时联网下载。
- **适用**：2D 图像（舌象 / 病理 / 皮肤）分类分割；3D / 2.5D 医学影像。
- **优势**：backbone 库开箱即用，与 `medtools` 的标注 / 可视化打通。

### `medllm` · 大语言模型
面向医学场景的大模型能力层。

- **关键模块**：RAG 检索增强、Agent 工作流、SKILL 加载、语义熵 / 不确定性、**输出评测**（`kunai_std/llm/evaluate.py`）。
- **评测口径**：字符 F1 / ROUGE-L / chrF / BLEU-4 / 精确匹配 / 长度比，每项带 Bootstrap 95%CI；同批病例做配对重采样给差值区间，有人工评分时另算 Spearman 相关，回答"自动指标能否替代人工"。
- **适用**：电子病历文本 NLP、文献与数据助手、科研 Agent；大模型论文的 Table 2 与配对比较。
- **依赖**：可选安装 `langchain` / `transformers` / `vllm` 等。

### `medkg` · 知识图谱
从非结构化医学文本到结构化知识图谱。

- **关键模块**：中医 / 医学本体构建、命名实体识别（NER）、关系抽取、GraphRAG 多跳推理。
- **适用**：中医证候知识库、文献知识抽取、可解释推理。
- **关联**：与 `medllm` 组合实现"KG + LLM + Agent"智能体（见资产库相关章节）。

### `medcausal` · 因果推断
超越相关，回答"干预效应"。

- **关键模块**：倾向得分匹配（PSM）、因果中介、E-value 敏感度、孟德尔随机化（MR）、交错双重差分（DiD / TWFE / CS）。
- **适用**：观察性研究的因果效应估计、混杂校正、政策 / 干预评估。
- **亮点**：覆盖从基础到进阶（DML / 中介 / E-value / 交错 DiD）。

### `meduncertainty` · 不确定性量化
让模型"知道自己不知道"。

- **关键模块**：证据深度学习（EDL）、保形预测（Conformal Prediction）、温度校准。
- **适用**：临床高风险决策的可信度输出、模型可靠性评估。
- **价值**：直接回应审稿人对"模型可信度"的质疑。

### `medbio` · 组学生物信息
组学驱动的生物学机制挖掘。

- **关键模块**：差异表达、ceRNA 网络、WGCNA、LASSO-Cox 预后签名。
- **适用**：转录组等组学数据 → 差异基因 / 预后签名。
- **关联**：与 `solutions` 中的多组学 / 三模态 MN 方案联动。

### `meddrug` · 药物 AI
从分子到网络的药学研究。

- **关键模块**：分子指纹、QSAR、网络药理学、中药配伍（十八反十九畏）。
- **适用**：候选分子筛选、中药网络药理、处方优化。
- **依赖**：可选安装 `rdkit`。

### `medspectra` · 光谱化学计量学
光谱信号的预处理与建模。

- **关键模块**：SNV / MSC 预处理、CARS 变量选择、PLSR 建模、CIELab 色度。
- **适用**：近红外（NIR）等光谱分析、舌象 / 望诊颜色校正。
- **关联**：支撑血透双光谱舌象干体重等专项方案。

### `medtools` · 工具集
科研工程化的底层工具。

- **关键模块**：DICOM / NIfTI 读写、标注、可视化、去标识化辅助。
- **适用**：医学影像 IO、数据预处理、结果可视化。
- **合规**：内置去标识化辅助，配合 [合规红线](../index.md#compliance)。

---

## 选型建议

<div class="grid cards" markdown>

- :material-chart-line: **只有表格数据**
  
    从 `medstat` 起步，需要可解释建模再上 `medml` + SHAP。

- :material-brain: **有影像数据**
  
    `medml`（组学）或 `meddl`（深度学习），配 `medtools` 做 IO 与可视化。

- :material-sitemap: **多模态 / 组学 / 文本**
  
    组合 `meddl` + `medbio` + `medllm`，并以 `solutions` 中的端到端方案为骨架。

- :material-shield-check: **关心因果与可信**
  
    `medcausal` 做效应估计，`meduncertainty` 做可信度量化。

</div>

> 每个包的具体 API、demo 与参数见其各自 `README.md`（位于 `packages/<pkg>/`）。
