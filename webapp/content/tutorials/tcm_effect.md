# 功效分类统计（tcm_effect）

> 按 HERB 功效分类分组计数，输出功效分类柱状图/饼图与降序表。

## 第 1 步 · 准备数据
- 载入 `demo_formula_herb.csv`（方剂-中药长表）。
- 中药列选 `herb`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| herb_col | 中药列（必填，分类） | `herb` |

## 第 3 步 · 运行 & 看结果
- 产物：`effect_distribution.xlsx`（effect_class/count 降序）+ `effect_bar.png` + `effect_pie.png`。
- 解读：分类来自 HERB `Therapeutic_*_class` 原文层级；一味药一个功效大类计 1 次。
- 常见坑：不同数据源的功效分类层级可能不一致，当前按 HERB 分类透传。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」（分组计数/占比）
- 课程 `01-clinical-statistics`
