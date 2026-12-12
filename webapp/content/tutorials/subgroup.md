# 亚组森林图（subgroup）

> 按亚组分层拟合 treatment 的 logistic OR，含交互检验 P 值，输出亚组 OR 表与森林图（结局/处理需 0/1 数值列）。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 结局 `label`（0/1）、处理/暴露 `treatment`（0/1）、亚组变量 `sex`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| outcome | 结局变量（必填，数值） | `label` |
| treatment | 暴露/治疗变量（必填，数值） | `treatment` |
| subgroup_var | 亚组变量（必填，分类） | `sex` |
| covariates | 协变量（可选，数值） | 留空 |

## 第 3 步 · 运行 & 看结果
- 产物：`subgroup.xlsx`（各亚组 OR）+ `subgroup_forest.png`。
- 解读：各亚组点估计与 95%CI；交互 P<0.05 提示效应在亚组间存在异质性。
- 常见坑：结局与处理都必须是 0/1 数值；亚组变量低基数才便于解读。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」
- 课程 `01-clinical-statistics`
