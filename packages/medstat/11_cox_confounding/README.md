# 11_cox_confounding — Cox 回归控制混杂偏倚

Cox 比例风险回归逐步校正混杂：粗 HR → 校正 HR（aHR），含森林图与列线图。

## 核心功能

| 函数 | 说明 |
|------|------|
| `multivariate.fit_crude()` | 单因素 Cox 粗 HR |
| `multivariate.fit_adjusted()` | 多因素 Cox 校正 HR |
| `multivariate.fit_all()` | 逐步校正模型 1-3 |
| `nomogram.plot_nomogram()` | 简化列线图 |

## 快速开始

```bash
python run_analysis.py
```
