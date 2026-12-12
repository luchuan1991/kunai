# 模型评估（ml_evaluate）

> AUC(95%CI) / 灵敏度 / 特异度 / PPV / NPV / F1 等评估指标 + ROC 与校准曲线。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 标签 `label`（0/1）；特征列选 `feature_1` … `feature_8`；算法选 `RandomForest`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| label | 标签列（必填，数值） | `label` |
| features | 特征列（必填，数值） | `feature_1` … `feature_8` |
| model | 算法（必填） | `RandomForest` |

## 第 3 步 · 运行 & 看结果
- 产物：`evaluation_metrics.xlsx` + `roc_curve.png` + `calibration_curve.png`。
- 解读：AUC 综合区分度；校准曲线越贴近对角线预测概率越准。
- 常见坑：评估须在独立测试集上进行；类别不均衡时关注 PR 曲线与 F1。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」
- 课程 `02-machine-learning`
