# Tier 1 · 临床统计（无代码基础 → 统计出图）

> 模块定位：医学 AI 的地基。所有深度学习/多模态模型的「金标准对照」与「增量价值」都建立在统计之上。
> 对应平台资产：`medstat`（18 个统计模块）、`medcausal`（基础）、课程 M1、方案 sol14/sol40/sol57 等。

本层示例**只用合成数据**，重点是把「审稿人关心的统计图表」跑通：三线表、KM 曲线、Cox、预测模型评估、PSM。

## 示例清单

| 示例 | 主题 | 核心产出 | 平台映射 |
|------|------|---------|---------|
| [`ex01_descriptive_three_line_table`](ex01_descriptive_three_line_table/) | 描述统计 + 规范 Table 1 | `table1.csv` | medstat `01`/`02` |
| [`ex02_survival_km_cox`](ex02_survival_km_cox/) | KM 曲线 + Log-rank + Cox | `km_curve.png` | medstat `10`/`11` |
| [`ex03_clinical_prediction_model`](ex03_clinical_prediction_model/) | ROC / 校准 / DCA | `prediction_eval.png` | medstat `08`/`13` |
| [`ex04_psm_evalue`](ex04_psm_evalue/) | PSM + E-value | `love_plot.png` | medcausal / medstat `12` |

## 运行方式
```bash
cd ex01_descriptive_three_line_table
python run.py
```
每个示例在自身目录下生成 `output/`，图表与中间结果写入其中，终端打印精炼报告。

## 依赖
`numpy pandas scipy scikit-learn statsmodels matplotlib`（本层无需 torch）。
