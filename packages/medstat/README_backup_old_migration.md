# 传统临床统计学模块（已整合）

> 传统临床统计分析方法（描述性统计、假设检验、回归分析）现已整合至 2_machine_learning 模块

---

## 原始目录结构（已废弃）

```
1_clinical_statistics/
├── descriptive_statistics/    # 描述性统计分析
│   ├── src/
│   ├── data/
│   ├── output/
│   └── analysis/
├── logistic_regression/       # 逻辑回归
│   ├── src/
│   └── ...
├── cox_regression/           # Cox回归
│   ├── src/
│   └── ...
├── feature_selection/        # 特征选择
├── model_evaluation/         # 模型评估
├── human_ai_comparison/      # 人机对比
├── mediation_analysis/       # 中介分析
└── data_preprocessing/       # 数据预处理
```

---

## 功能整合位置

### 1. 描述性统计
- **原始位置**: `1_clinical_statistics/descriptive_statistics/src/descriptive_stats.py`
- **整合后位置**: 
  - `2_machine_learning/structured/multicenter_classification/src/data/descriptive_stats.py`
  - `2_machine_learning/structured/multicenter_regression/src/data/descriptive_stats.py`
  - `2_machine_learning/structured/multicenter_survival/src/data/descriptive_stats.py`
  - `2_machine_learning/imaging/multicenter_classification/src/data/descriptive_stats.py`
  - `2_machine_learning/imaging/multicenter_regression/src/data/descriptive_stats.py`
  - `2_machine_learning/imaging/multicenter_survival/src/data/descriptive_stats.py`

### 2. 逻辑回归
- **原始位置**: `1_clinical_statistics/logistic_regression/src/logistic_regression.py`
- **整合后位置**:
  - `2_machine_learning/structured/multicenter_classification/src/models/logistic_regression.py`
  - `2_machine_learning/structured/multicenter_regression/src/models/logistic_regression.py`
  - `2_machine_learning/structured/multicenter_survival/src/models/logistic_regression.py`

### 3. Cox回归
- **原始位置**: `1_clinical_statistics/cox_regression/src/cox_regression.py`
- **整合后位置**:
  - `2_machine_learning/structured/multicenter_survival/src/models/cox_regression.py`
  - `2_machine_learning/imaging/multicenter_survival/src/models/cox_regression.py`

### 4. 特征选择与单变量分析
- **原始位置**: `1_clinical_statistics/feature_selection/src/univariate_analysis.py`
- **整合后位置**: 所有6个分类的 `src/data/` 目录

### 5. 统计检验
- **原始位置**: `1_clinical_statistics/model_evaluation/src/statistical_tests.py`
- **整合后位置**: 所有6个分类的 `src/visualization/` 目录

---

## 使用方式

传统临床统计方法现已作为基础分析工具，与机器学习、深度学习方法统一集成在 `2_machine_learning` 模块中。用户可根据具体需求选择：

- **传统统计方法**: 适用于小样本、可解释性要求高的场景
- **传统机器学习**: 适用于中等样本量的标准建模
- **深度学习**: 适用于大数据量的复杂模式识别

## 当前状态

该目录（`1_clinical_statistics`）已废弃，所有功能已完整迁移至 `2_machine_learning` 模块。请直接使用 `2_machine_learning` 模块进行所有分析任务。