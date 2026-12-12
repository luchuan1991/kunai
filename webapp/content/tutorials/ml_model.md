# 结构化建模（ml_model）

> LR / RandomForest / SVM / XGBoost 多模型训练，输出模型性能对比表 + ROC 曲线 + 预测结果表。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 标签 `label`（0/1）；特征列选 `feature_1` … `feature_8`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| label | 标签列（必填，数值） | `label` |
| features | 特征列（必填，数值） | `feature_1` … `feature_8` |
| models | 算法（多选） | `LR`, `RandomForest` |
| test_size | 测试集比例（可选） | `0.2` |
| random_state | 随机种子（可选） | `0` |

## 第 3 步 · 运行 & 看结果
- 产物：`model_performance.xlsx` + `predictions.xlsx` + `roc_curve.png`。
- 解读：AUC 越高区分度越好；对比多个模型选择性能与可解释性的平衡点。
- 常见坑：小样本慎用复杂模型（易过拟合）；固定 random_state 保证可复现。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」
- 课程 `02-machine-learning`
