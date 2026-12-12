# packages · kunai 核心模块总索引

> kunai 的能力底座：**17 个标准化 Python 包**，覆盖医学科研全链路。
> 每个包遵循统一规范——独立 `pyproject.toml` + `README.md` + 可运行 `demo`，并以可编辑方式纳入 uv workspace。

## 设计约定（全平台统一）

1. **可导入优先**：每个包都是可 `import` 的命名空间。`meddl` / `medml` 因承载端到端方案，额外提供
   **懒加载门面**——`import meddl` / `import medml` 不触发任何重依赖（torch / sklearn 等），子模块在
   首次访问时按需加载。
2. **构建后端统一**：全部使用 `hatchling`，与根 `pyproject.toml` 的 `[tool.uv.workspace]` 对齐。
3. **重依赖可选化**：核心仅需 `numpy`；`torch` / `sklearn` / `rdkit` 等做成 `optional-dependencies`
   （如 `meddrug[full]`、`medspectra[full]`），按需安装。
4. **wheel 瘦身**：统一排除 `data` / `outputs` / `__pycache__` 等噪声目录，避免大文件进包。
5. **代码规范统一**：`[tool.ruff] line-length = 100`，与根配置一致。

## 包速查表

| 包 | 一句话定位 | 关键模块 | 典型入口 | 重依赖（可选/默认） |
|----|-----------|---------|----------|-------------------|
| `medstat` | 临床统计 | 描述性 / 假设检验 / 生存分析 / 三线表 / 样本量（18 模块） | `medstat/10_survival_analysis/run_analysis.py` | pandas / scipy / statsmodels / lifelines |
| `medml` | 机器学习 / 影像组学 | 多中心分类 / 回归 / 生存、SHAP 可解释 | `medml.structured`（懒加载） | torch / sklearn / pyradiomics / shap |
| `meddl` | 深度学习 | backbones 模型库 + 端到端方案（分类/分割/检测/多模态） | `meddl.backbones`（懒加载） | torch / monai / timm |
| `medllm` | 大语言模型 | RAG / Agent / SKILL 加载 / 语义熵 / LoRA | `from medllm import rag` | transformers / torch / sentence-transformers |
| `medkg` | 知识图谱 | 本体 / NER / 关系抽取 / GraphRAG | `from medkg import graphrag` | networkx / py2neo |
| `medcausal` | 因果推断 | PSM / DML / 中介 / E-value / 孟德尔随机化 | `from medcausal import evalue` | statsmodels / sklearn |
| `meduncertainty` | 不确定性量化 | EDL / 保形预测 / 温度校准 | `from meduncertainty import conformal` | numpy / scikit-learn |
| `medbio` | 组学生物信息 | 差异表达 / ceRNA / WGCNA / LASSO-Cox | `from medbio import lasso_cox` | scipy / scikit-learn |
| `meddrug` | 药物 AI | 分子指纹 / QSAR / 网络药理 / 中西药配伍 | `from meddrug import network_pharm` | `meddrug[full]`：rdkit / networkx |
| `medspectra` | 光谱化学计量学 | SNV / MSC / CARS / PLSR / CIELab | `from medspectra import plsr` | `medspectra[full]`：sklearn / scipy |
| `medradiomics` | 影像组学全流程 | 特征提取 / 生境 / 病理与报告 / 建模验证 / 期刊级可视化 | `medradiomics/pipeline/run_pipeline.py`（CLI） | pyradiomics / monai / lifelines |
| `medreport` | 报告导出 | 一套 `ReportModel` 分别渲染 HTML 与 Word | `from medreport import render_html, render_docx` | python-docx / pandas |
| `medlongitudinal` | 纵向时序分析 | delta 组学 / 轨迹特征 / 混合效应与 GEE / 时变生存 / 联合模型 | `from medlongitudinal import time_varying_cox, gee` | statsmodels / lifelines / torch（可选） |
| `medtcm` | 中医领域 | HERB 属性库 / 中药频次与关联规则 / 共现网络 / 证候 / 医案脱敏 | `from medtcm import HerbDatabase, apriori_rules` | networkx / pandas |
| `fig4sci` | 出版配图 | 分组柱 / 趋势 / 热图 / 森林图 / 多面板 + 源码预检与 PDF 字号审计 | `fig4sci run VIGIL`、`from fig4sci import make_forest_plot` | matplotlib / scipy / seaborn |
| `fig4sci-rmd` | 出版配图的 R 后端 | Rscript 探测 / ggplot2·patchwork 五模板 / R 源码预检 / 产物收集 | `fig4sci-rmd doctor`、`fig4sci-rmd new forest` | 系统 R（≥4.2）+ ggplot2 / patchwork |
| `medtools` | 工具集 | DICOM/NIfTI / 标注 / 预处理 / 可视化 | `from medtools.batch_correction import combat` | pydicom / nibabel / SimpleITK |

> `meddl` 与 `medml` 除门面外，还包含完整的端到端方案目录（如 `meddl/end2end_*/`、
> `medml/structured/`），这些按脚本运行（见各自 `README.md` 与 `main.py`），不强制 `import`。

## 安装方式

```bash
# 方式一：安装整个 workspace（推荐，根目录）
cd kunai
uv sync                      # 所有包以可编辑方式链接

# 方式二：仅安装单个包（最小化依赖）
cd packages/medstat
uv pip install -e .          # 核心功能
uv pip install -e ".[dev]"   # 含开发依赖（pytest / ruff / black）

# 方式三：可选重依赖
uv pip install -e "meddrug[full]"
```

## 导入验证（无需重依赖即可 import 门面）

```python
import meddl, medml
print(meddl.__version__, medml.__version__)   # 0.1.0 0.1.0，不触发 torch
```

## 目录结构

```
packages/
├── medstat/            # 临床统计（18 个标准模块，各自 run_analysis.py）
├── medml/              # 机器学习 / 影像组学（structured/ 方案 + 懒加载门面）
├── meddl/              # 深度学习（backbones/ + 端到端方案 + 懒加载门面）
├── medllm/            # 大语言模型
├── medkg/             # 知识图谱
├── medcausal/         # 因果推断
├── meduncertainty/    # 不确定性量化
├── medbio/            # 组学生物信息
├── meddrug/           # 药物 AI
├── medspectra/        # 光谱化学计量学
└── medtools/          # 工具集
```

每个包的详细 API、demo 与参数见其各自 `README.md`（位于 `packages/<pkg>/`）。
平台级文档见仓库 `docs/`（MkDocs 站点，含 [核心模块总览](https://github.com/)）。
