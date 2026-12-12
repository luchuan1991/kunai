# 16_threshold_effect — 阈值效应（分段线性回归）

对连续自变量与连续因变量做 **分段线性回归（piecewise / segmented linear regression）**，
在自变量的 5%~95% 分位区间内遍历候选拐点，选残差平方和（SSE）最小者为拐点，
并用**对数似然比检验**比较单一线性与分段模型。

## 方法

| 模块 | 方法 | 说明 |
|------|------|------|
| `piecewise.py` | `piecewise_fit()` | 遍历候选拐点，SSE 最小；返回拐点、两段斜率、模型 p、LR 检验 |

模型形式：`y = b0 + b1*x + b2*(x - k)_+`，拐点 k 处连续；`(u)_+ = max(0, u)`。

## 目录结构

```
16_threshold_effect/
├── pyproject.toml
├── README.md
├── run_analysis.py
├── data/raw/clinical.csv
├── src/threshold_effect/
│   ├── __init__.py
│   ├── config.py
│   ├── data_loader.py
│   ├── utils.py
│   └── piecewise.py
└── output/
    ├── tables/piecewise_result.csv
    └── figures/piecewise_fit.png
```

## 快速开始

```bash
python run_analysis.py
```

```python
from threshold_effect import load_data, piecewise_fit

df = load_data()
res = piecewise_fit(df, x="BMI", y="age", n_candidates=100)
print(res["breakpoint"], res["slope1"], res["slope2"], res["p_lr"])
```

## 核心函数

| 函数 | 说明 |
|------|------|
| `piecewise.piecewise_fit()` | 分段线性回归找拐点，返回拐点、两段斜率、模型 p、LR 检验 p |
