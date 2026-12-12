# 关联规则 Apriori（tcm_assoc）

> Apriori 关联规则（调 mlxtend，可设支持度/置信度），输出药对/药组（lift/confidence/support）与药物共现网络图。

## 第 1 步 · 准备数据
- 载入 `demo_formula_herb.csv`（方剂-中药长表）。
- 方剂/处方列选 `formula`；中药列选 `herb`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| formula_col | 方剂/处方列（必填，分类） | `formula` |
| herb_col | 中药列（必填，分类） | `herb` |
| min_support | 最小支持度 | `0.1` |
| min_confidence | 最小置信度 | `0.5` |

## 第 3 步 · 运行 & 看结果
- 产物：`apriori_rules.xlsx`（frequent_itemsets + rules）+ `herb_network.png`。
- 解读：lift>1 表示正相关、<1 负相关；调高 min_support/min_confidence 结果集缩小。
- 常见坑：事务表按 `formula` 分组构造；药味不足 2 味无法计算关联规则。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」（关联规则）
- 课程 `02-machine-learning`
