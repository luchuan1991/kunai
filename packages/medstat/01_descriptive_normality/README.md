# 01_descriptive_normality — 统计描述与正态性检验

连续变量描述统计（均值±SD / 中位数IQR）、正态性检验（Shapiro-Wilk / K-S）、偏度峰度，
自动判断后续应使用参数或非参数检验。

## 目录结构

```
01_descriptive_normality/
├── pyproject.toml
├── README.md
├── .gitignore
├── data/
│   ├── raw/           # 原始数据（只读）
│   └── processed/
├── src/descriptive_normality/
│   ├── __init__.py
│   ├── config.py
│   ├── data_loader.py
│   ├── utils.py       # P值格式化、图表保存
│   ├── describe.py    # 连续/分类变量描述统计
│   └── normality.py   # Shapiro-Wilk、K-S、Q-Q图
├── analysis/
│   ├── table1_baseline.qmd
│   └── normality_report.qmd
├── output/
│   ├── tables/
│   └── figures/
└── tests/
    └── test_utils.py
```

## 核心功能

| 函数 | 说明 |
|------|------|
| `describe.continuous_summary()` | 均值±SD / 中位数(IQR) |
| `describe.categorical_summary()` | 频数(%) |
| `normality.shapiro_test()` | Shapiro-Wilk 正态性检验（n<50 推荐） |
| `normality.ks_test()` | Kolmogorov-Smirnov 检验（n≥50） |
| `normality.qq_plot()` | Q-Q 图 |
| `normality.auto_suggest()` | 根据检验结果推荐参数/非参数方法 |

## 快速开始

```bash
pip install -e ".[dev]"
pytest tests/
```

```python
from descriptive_normality.data_loader import load_data
from descriptive_normality.describe import continuous_summary
from descriptive_normality.normality import shapiro_test, auto_suggest

df = load_data("cohort.csv", processed=True)
print(continuous_summary(df, cols=["age", "BMI", "WBC"]))
print(auto_suggest(df, cols=["age", "BMI"]))
```
