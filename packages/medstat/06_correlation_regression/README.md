# 06_correlation_regression — 相关 + 线性回归

提供相关分析（Pearson / Spearman）与线性回归（一元 / 多元 OLS）。

## 目录结构

```
06_correlation_regression/
├── pyproject.toml
├── README.md
├── run_analysis.py              # 演示入口
├── data/raw/Quantitative_data.csv
└── src/correlation_regression/
    ├── __init__.py
    ├── config.py                # 路径与阈值
    ├── data_loader.py           # 数据加载
    ├── utils.py                 # p 值/CI 格式化、表格保存
    ├── correlation.py           # Pearson / Spearman / 相关矩阵
    └── multiple_lr.py           # 一元 / 多元线性回归
```

## 快速开始

```bash
python run_analysis.py
```

```python
from correlation_regression import pearson, spearman, correlation_matrix
from correlation_regression import simple_lr, multiple_lr, load_data

df = load_data()

r, p = pearson(df["Exp_VD"], df["InflammatoryIndex"])
rho, p = spearman(df["Exp_VD"], df["InflammatoryIndex"])

mat = correlation_matrix(df, ["Exp_VD", "Cov_Age", "InflammatoryIndex"])

s = simple_lr(df, x="Exp_VD", y="InflammatoryIndex")   # dict: beta/se/p/r2/intercept
m = multiple_lr(df, y="InflammatoryIndex", xs=["Exp_VD", "Cov_Age", "Cov_Smk"])
```

## 核心函数

| 函数 | 返回 | 说明 |
|------|------|------|
| `pearson(x, y)` | `(r, p)` | Pearson 相关 |
| `spearman(x, y)` | `(rho, p)` | Spearman 秩相关 |
| `correlation_matrix(df, cols, method)` | `DataFrame` | 下三角相关矩阵（r 与 p 组合） |
| `simple_lr(df, x, y)` | `dict` | 一元 OLS（beta/se/p/r2/intercept） |
| `multiple_lr(df, y, xs)` | `DataFrame` | 多元 OLS 系数表（beta/se/p/CI） |
