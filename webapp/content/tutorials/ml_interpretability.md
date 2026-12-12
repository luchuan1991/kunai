# 模型可解释性（ml_interpretability）

> 基于 RF/XGB 的 feature_importances_（或 LR 系数绝对值）输出特征重要性图与排序表。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 标签 `label`（0/1）；特征列选 `feature_1` … `feature_8`；算法选 `RandomForest`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| label | 标签列（必填，数值） | `label` |
| features | 特征列（必填，数值） | `feature_1` … `feature_8` |
| model | 算法（必填） | `RandomForest` |
| topn | 展示特征数（可选） | `8` |

## 第 3 步 · 运行 & 看结果
- 产物：`feature_importance.png` + `feature_importance_rank.xlsx`。
- 解读：重要性越高对预测贡献越大；LR 用系数绝对值近似重要性（需先标准化）。
- 常见坑：树模型重要性有偏置（倾向高基数/连续特征），解读需结合领域知识。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」
- 课程 `02-machine-learning`
