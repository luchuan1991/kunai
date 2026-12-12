# 15_linear_trend_rcs — 趋势检验 + 限制性立方样条

对连续暴露与二分类结局做 **线性趋势检验（P for trend）**，并用手写 **限制性立方样条（RCS）**
基函数拟合 logistic，考察剂量-反应关系的非线性。

## 方法

| 模块 | 方法 | 说明 |
|------|------|------|
| `trend_test.py` | 线性趋势检验 | 暴露分位数分组，用组中位数做 logistic，Wald 检验 |
| `rcs.py` | RCS 基函数 | 手写 Harrell 节点样条基（3 节点取 10/50/90 百分位） |
| `rcs.py` | RCS 拟合 | logistic + 似然比检验（总 p / 非线性 p） |

## 目录结构

```
15_linear_trend_rcs/
├── pyproject.toml
├── README.md
├── run_analysis.py
├── data/raw/clinical.csv
├── src/linear_trend_rcs/
│   ├── __init__.py
│   ├── config.py
│   ├── data_loader.py
│   ├── utils.py
│   ├── trend_test.py
│   └── rcs.py
└── output/
    ├── tables/    # trend_test_age.csv / rcs_bmi.csv
    └── figures/   # rcs_bmi.png
```

## 快速开始

```bash
python run_analysis.py
```

```python
from linear_trend_rcs import load_data, trend_test, rcs_fit

df = load_data()
trend = trend_test(df, exposure="age", outcome="chemotherapy")
rcs = rcs_fit(df, exposure="BMI", outcome="chemotherapy", n_knots=3)
print(trend["p_trend"], rcs["p_overall"], rcs["p_nonlinear"])
```

## 核心函数

| 函数 | 说明 |
|------|------|
| `trend_test.trend_test()` | 线性趋势检验，返回 P for trend + 各类别 OR 表 |
| `rcs.rcs_basis()` | 手写 RCS 基函数 |
| `rcs.rcs_fit()` | RCS logistic 拟合，返回节点、系数、总 p / 非线性 p |
