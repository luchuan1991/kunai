# 临床统计模块

> 面向医学SCI论文的临床统计工具集，按标准临床统计分析流程分类，每个方法独立为标准工程项目结构。

---

## 目录结构

```
1_clinical_statistics/
├── 01_descriptive_normality/      # 统计描述与正态性检验
├── 02_three_line_table/           # 一键生成规范三线表（单文件工具）
├── 03_quantitative_difference/    # 定量资料批量差异性分析
├── 04_hypothesis_testing/         # 基本假设检验方法
├── 05_clinical_trial_difference/  # 临床试验差值分析（CFB、ANCOVA）
├── 06_correlation_regression/     # 相关与线性回归方法
├── 07_linear_regression_confounding/ # 线性回归控制混杂偏倚
├── 08_logistic_regression/        # 逻辑回归分析
├── 09_logistic_confounding/       # 逻辑回归控制混杂偏倚
├── 10_survival_analysis/          # 生存分析（KM曲线+Log-rank）
├── 11_cox_confounding/            # Cox回归控制混杂偏倚
├── 12_propensity_score_matching/  # 倾向性得分匹配方法（PSM）
├── 13_clinical_prediction_model/  # 临床预测模型（ROC、DCA、校准曲线）
├── 14_subgroup_forest_plot/       # 亚组分析与森林图
├── 15_linear_trend_rcs/           # 线性趋势分析与RCS曲线
├── 16_threshold_effect/           # 阈值效应分析
├── 17_mediation_analysis/         # 中介分析
└── 18_sample_size_calculation/    # 样本量计算（单文件工具）
```

---

## 每个模块的标准结构

```
module/
├── pyproject.toml           # 依赖管理（pip install -e .）
├── README.md
├── .gitignore
├── data/
│   ├── raw/                 # 原始数据（只读，不提交）
│   └── processed/           # 清洗后数据
├── src/<module_name>/       # 核心代码（可 import 使用）
│   ├── __init__.py
│   ├── config.py            # 路径与参数（数据路径改这里）
│   ├── data_loader.py       # 数据加载
│   ├── utils.py             # P值格式化、图表保存等工具
│   └── *.py                 # 核心分析模块
├── analysis/                # Quarto 报告源文件
│   └── *.qmd
├── output/
│   ├── tables/              # 统计表（.xlsx, .rtf）
│   └── figures/             # 图表（.png, .svg）
└── tests/
    └── test_utils.py
```

> **单文件工具**（`02_three_line_table`、`18_sample_size_calculation`）：
> 一个 `.py` 文件 + 数据源即可运行，无需安装项目结构。

---

## 快速选择

### 统计描述类

| 任务 | 模块 | 核心入口 |
|------|------|---------|
| 连续变量描述统计 + 正态性检验 | `01_descriptive_normality/` | `describe.py`, `normality.py` |
| 自动生成三线表（Table 1） | `02_three_line_table/` | `three_line_table.py`（单文件） |

### 差异性分析类

| 任务 | 模块 | 核心入口 |
|------|------|---------|
| 定量变量批量两组/多组比较 | `03_quantitative_difference/` | `batch.run_all()` |
| t检验、χ²、Fisher、ANOVA、Kruskal | `04_hypothesis_testing/` | `parametric.py`, `nonparametric.py`, `categorical.py` |
| RCT前后差值分析（CFB + ANCOVA） | `05_clinical_trial_difference/` | `cfb.py`, `ancova.py` |

### 回归分析类

| 任务 | 模块 | 核心入口 |
|------|------|---------|
| Pearson/Spearman相关 + 简单/多元线性回归 | `06_correlation_regression/` | `correlation.py`, `multiple_lr.py` |
| 多元线性回归控制混杂（模型1-3） | `07_linear_regression_confounding/` | `stepwise_models.fit_all()` |
| 单/多因素逻辑回归（原始OR） | `08_logistic_regression/` | `univariate.py`, `multivariate.py` |
| 逻辑回归控制混杂（粗OR→aOR） | `09_logistic_confounding/` | `stepwise_models.fit_all()` |

### 生存分析类

| 任务 | 模块 | 核心入口 |
|------|------|---------|
| KM生存曲线 + Log-rank检验 | `10_survival_analysis/` | `km.fit_and_plot()`, `logrank.test()` |
| Cox回归控制混杂（aHR + Nomogram） | `11_cox_confounding/` | `multivariate.py`, `nomogram.py` |

### 高级方法类

| 任务 | 模块 | 核心入口 |
|------|------|---------|
| 倾向性得分匹配（PSM）控制混杂 | `12_propensity_score_matching/` | `matching.nearest_neighbor()`, `balance.love_plot()` |
| 临床预测模型（ROC/AUC/DCA/校准曲线） | `13_clinical_prediction_model/` | `roc.py`, `dca.py`, `calibration.py` |
| 亚组分析 + 森林图（含交互检验） | `14_subgroup_forest_plot/` | `subgroup.run()`, `forest_plot.plot()` |
| 线性趋势检验（P for trend）+ RCS曲线 | `15_linear_trend_rcs/` | `trend_test.test()`, `rcs.fit()` |
| 阈值效应分析（折线回归找拐点） | `16_threshold_effect/` | `piecewise.fit()`, `plot.threshold_plot()` |
| 中介分析（Bootstrap IE/DE/TE） | `17_mediation_analysis/` | `mediation.fit()`, `mediation.bootstrap_ci()` |
| 样本量计算 | `18_sample_size_calculation/` | `sample_size.py`（单文件） |

---

## 快速安装与运行

```bash
# 以 08_logistic_regression 为例
cd 1_clinical_statistics/08_logistic_regression
pip install -e ".[dev]"

# 修改数据路径
vim src/logistic_regression/config.py

# 运行分析
python -c "
from logistic_regression.data_loader import load_data
from logistic_regression.univariate import fit as uni_fit
df = load_data('cohort.csv', processed=True)
result = uni_fit(df, outcome='outcome', features=['age', 'gender', 'BMI'])
print(result)
"

# 运行测试
pytest tests/
```

---

## 纯统计特性

本模块**不含任何机器学习框架依赖**，所有功能均基于基础统计包实现：

- pandas, numpy: 数据处理
- scipy.stats: 统计检验
- statsmodels: 回归分析
- matplotlib/seaborn: 数据可视化

所有算法均使用经典的统计方法实现，不依赖任何 zkey_algo 或其他 ML 框架。

---

## 典型分析流程

### 观察性研究（横断面/队列）
```
01 描述统计 + 正态性检验
  ↓
02 生成 Table 1（三线表）
  ↓
08/09 逻辑回归（粗OR → aOR 控制混杂）
  ↓
12 PSM 验证（若需平衡基线）
  ↓
14 亚组分析 + 森林图
  ↓
15/16 RCS曲线 + 阈值效应（若暴露为连续变量）
```

### RCT临床试验
```
01 描述统计 + 正态性检验
  ↓
02 Table 1 均衡性
  ↓
04/05 假设检验 + CFB差值分析（ANCOVA）
  ↓
10 生存曲线（若有生存终点）
  ↓
13 预测模型评估
```

### 预后研究（生存分析）
```
01 + 02 描述统计 + Table 1
  ↓
10 KM曲线 + Log-rank
  ↓
11 Cox回归控制混杂（aHR + Nomogram）
  ↓
13 预测模型（C-index、校准曲线、DCA）
  ↓
14 亚组分析
```
