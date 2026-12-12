# 13_clinical_prediction_model — 临床预测模型

基于 logistic 回归构建临床预测模型，输出 **ROC/AUC、校准曲线、决策曲线分析（DCA）**。
ROC/AUC 为**手写实现**（梯形积分），不依赖 sklearn。

## 方法

| 模块 | 方法 | 说明 |
|------|------|------|
| `roc.py` | 手写 ROC 曲线 | 对每个唯一阈值累加 TP/FP 得 TPR/FPR |
| `roc.py` | 梯形积分 AUC | AUC = ∫ TPR d(FPR) |
| `calibration.py` | 校准曲线 | 预测概率等宽分箱，对比预测均值 vs 实际发生率 |
| `dca.py` | 决策曲线 | 净获益 = TP/n − FP/n·(pt/(1−pt)) |
| `pipeline.py` | 完整流程 | Logit 拟合 → 预测概率 → AUC/校准/DCA |

## 目录结构

```
13_clinical_prediction_model/
├── pyproject.toml
├── README.md
├── run_analysis.py
├── data/raw/clinical.csv
├── src/clinical_prediction_model/
│   ├── __init__.py
│   ├── config.py
│   ├── data_loader.py
│   ├── utils.py
│   ├── roc.py
│   ├── calibration.py
│   ├── dca.py
│   └── pipeline.py
└── output/
    ├── tables/    # coef_table.csv / calibration_table.csv / dca_table.csv
    └── figures/   # roc_curve.png / calibration_curve.png / dca_curve.png
```

## 快速开始

```bash
python run_analysis.py
```

```python
from clinical_prediction_model import load_data, run_pipeline

df = load_data()
res = run_pipeline(df, outcome="chemotherapy",
                   features=["age", "BMI", "gender", "smoke", "drink"])
print(res["auc"])
```

## 核心函数

| 函数 | 说明 |
|------|------|
| `roc.roc_curve()` | 手写 ROC 曲线（返回 fpr/tpr/thresholds） |
| `roc.auc()` | 梯形积分 AUC |
| `calibration.calibration_curve()` | 校准曲线（预测均值 vs 实际发生率） |
| `dca.dca()` | 决策曲线分析（净获益） |
| `pipeline.run_pipeline()` | 完整流程入口 |
