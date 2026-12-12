# 17_mediation_analysis — 中介分析（Baron-Kenny + Bootstrap）

Baron-Kenny 三步回归进行中介分析，并用 **Bootstrap** 抽样重算间接效应，
得到可复现（固定随机种子）的 2.5%/97.5% 分位置信区间。

## 方法

| 模块 | 方法 | 说明 |
|------|------|------|
| `mediation.py` | `mediation_fit()` | 三回归：outcome~treatment(c)、mediator~treatment(a)、outcome~treatment+mediator(c',b) |
| `mediation.py` | `bootstrap_ci()` | Bootstrap 重抽样，间接效应 2.5%/97.5% 分位 CI |

- 间接效应 = a·b；总效应 = a·b + c'；中介比例 = a·b / (a·b + c')。
- 结局二分类时用 logistic（系数乘积法近似），其余用 OLS。

## 目录结构

```
17_mediation_analysis/
├── pyproject.toml
├── README.md
├── run_analysis.py
├── data/raw/survival_data.csv
├── src/mediation_analysis/
│   ├── __init__.py
│   ├── config.py
│   ├── data_loader.py
│   ├── utils.py
│   └── mediation.py
└── output/
    ├── tables/    # mediation_result.csv / bootstrap_ci.csv
    └── figures/   # indirect_effect_boot.png
```

## 快速开始

```bash
python run_analysis.py
```

```python
from mediation_analysis import load_data, mediation_fit, bootstrap_ci

df = load_data()
res = mediation_fit(df, treatment="Cov_Smk", mediator="InflammatoryIndex",
                    outcome="label")
boot = bootstrap_ci(df, "Cov_Smk", "InflammatoryIndex", "label",
                    n_boot=1000, seed=42)
print(res["indirect"], res["proportion_mediated"])
print(boot["ci_low"], boot["ci_high"])
```

## 核心函数

| 函数 | 说明 |
|------|------|
| `mediation.mediation_fit()` | 三回归中介分析，返回 a/b/c'/间接/直接/总效应/中介比例 |
| `mediation.bootstrap_ci()` | Bootstrap 间接效应置信区间（可复现随机种子） |
