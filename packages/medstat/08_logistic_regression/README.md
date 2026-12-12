# 08_logistic_regression — 逻辑回归分析

单因素 & 多因素逻辑回归，输出 OR（95%CI）、Wald 检验 p 值、森林图。

## 目录结构

```
08_logistic_regression/
├── pyproject.toml
├── README.md
├── .gitignore
├── data/
│   ├── raw/           # 原始数据（只读）
│   └── processed/
├── src/logistic_regression/
│   ├── __init__.py
│   ├── config.py
│   ├── data_loader.py
│   ├── utils.py       # P值、OR格式化
│   ├── univariate.py  # 单因素逻辑回归
│   ├── multivariate.py# 多因素逻辑回归
│   └── forest_plot.py # OR森林图
├── analysis/
│   ├── table1_baseline.qmd
│   └── logistic_results.qmd
├── output/
│   ├── tables/
│   └── figures/
└── tests/
    └── test_utils.py
```

## 核心功能

| 函数 | 说明 |
|------|------|
| `univariate.fit()` | 单因素 OR，筛选 p<0.05 |
| `multivariate.fit()` | 多因素 OR（原始，未调整混杂） |
| `forest_plot.plot()` | OR 森林图 |

> 需要**控制混杂偏倚**请使用 `09_logistic_confounding/`

## 快速开始

```bash
pip install -e ".[dev]"
pytest tests/
```

```python
from logistic_regression.data_loader import load_data
from logistic_regression.univariate import fit as uni_fit
from logistic_regression.multivariate import fit as multi_fit
from logistic_regression.forest_plot import plot

df = load_data("cohort.csv", processed=True)
uni = uni_fit(df, outcome="event", features=["age", "gender", "BMI"])
multi = multi_fit(df, outcome="event", features=uni[uni.p < 0.05].feature.tolist())
plot(multi)
```
