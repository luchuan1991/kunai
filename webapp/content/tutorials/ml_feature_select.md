# 特征筛选（ml_feature_select）

> LASSO 最优 alpha + 相关性去冗余 + 单变量 P 值分析，输出筛选结果表与特征重要性图。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 标签 `label`（0/1）；特征列选 `feature_1` … `feature_8`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| label | 标签列（必填，数值） | `label` |
| features | 特征列（必填，数值） | `feature_1` … `feature_8` |
| topn | 保留特征数（可选） | `10` |
| threshold | 相关系数阈值（可选） | `0.9` |

## 第 3 步 · 运行 & 看结果
- 产物：`feature_selection.xlsx` + `feature_importance.png`。
- 解读：LASSO 把不重要的系数压缩为 0；相关系数超阈值的一对会去冗余保留其一。
- 常见坑：特征需数值化；类别特征应先编码；样本量小会导致 LASSO 不稳定。

## 扩展阅读
- 资产库第 25 章「标准化代码库工程」
- 课程 `02-machine-learning`
