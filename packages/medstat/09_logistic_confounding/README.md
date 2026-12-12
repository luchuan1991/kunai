# 09_logistic_confounding — 逻辑回归控制混杂偏倚

逻辑回归逐步校正混杂：粗 OR → 调整 OR（aOR，模型 1-3）。

## 核心功能

| 函数 | 说明 |
|------|------|
| `stepwise_models.fit_all()` | 模型 1（粗 OR）→ 模型 3（全校正 aOR） |

## 快速开始

```bash
python run_analysis.py
```
