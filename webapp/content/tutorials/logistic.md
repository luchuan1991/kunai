# 逻辑回归 OR（logistic）

> 单因素 + 多因素逻辑回归，输出 OR(95%CI) 与 P 值表及森林图；分类自变量首类为参照（get_dummies drop_first）。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 结局变量选 `label`（0/1 二分类）；自变量选 `age`、`bmi`、`feature_1`、`feature_2`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| outcome | 结局变量（必填，分类） | `label` |
| features | 自变量（必填） | `age`, `bmi`, `feature_1`, `feature_2` |

## 第 3 步 · 运行 & 看结果
- 产物：`logistic_or.xlsx`（单因素 + 多因素 OR 表）+ `forest_plot.png`。
- 解读：OR>1 为危险因素、<1 为保护因素；森林图横线跨过 1 表示无统计学意义。
- 常见坑：结局必须 0/1；连续变量 OR 解读为「每增加 1 个单位」；分类变量需注意参照组。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」
- 课程 `01-clinical-statistics`
