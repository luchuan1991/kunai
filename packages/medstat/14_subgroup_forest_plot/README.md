# 14_subgroup_forest_plot — 亚组分析 + 森林图

对指定亚组变量的每个水平拟合主要暴露（treatment）的 logistic 回归，得到
**OR / 95%CI / p**，并进行 **treatment×subgroup 交互检验**（似然比检验），
最后绘制森林图（OR 对数刻度，含无效线 1.0）。

## 方法

| 模块 | 方法 | 说明 |
|------|------|------|
| `subgroup.py` | `subgroup_analysis()` | 各亚组水平的 OR/CI/p + 交互检验 |
| `subgroup.py` | `interaction_test()` | treatment×subgroup 似然比检验 |
| `forest_plot.py` | `forest_plot()` | matplotlib 森林图（对数刻度） |

## 目录结构

```
14_subgroup_forest_plot/
├── pyproject.toml
├── README.md
├── run_analysis.py
├── data/raw/clinical.csv
├── src/subgroup_forest_plot/
│   ├── __init__.py
│   ├── config.py
│   ├── data_loader.py
│   ├── utils.py
│   ├── subgroup.py
│   └── forest_plot.py
└── output/
    ├── tables/subgroup_results.csv
    └── figures/forest_plot.png
```

## 快速开始

```bash
python run_analysis.py
```

```python
from subgroup_forest_plot import load_data, subgroup_analysis, forest_plot

df = load_data()
res = subgroup_analysis(df, outcome="chemotherapy", treatment="smoke",
                        subgroup_var="degree")
print(res)
forest_plot(res, save_path="forest.png")
```

## 核心函数

| 函数 | 说明 |
|------|------|
| `subgroup.subgroup_analysis()` | 亚组 OR/CI/p + 交互检验 |
| `subgroup.interaction_test()` | treatment×subgroup 似然比检验 |
| `forest_plot.forest_plot()` | 森林图绘制 |
