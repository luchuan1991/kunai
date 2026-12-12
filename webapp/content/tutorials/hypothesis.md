# 假设检验（hypothesis）

> 自动选择 t 检验 / Welch t / Mann-Whitney U / ANOVA / Kruskal-Wallis / 卡方 / Fisher 精确检验，输出检验结果表与 P 值条形图。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 分组变量选 `group`；连续变量 `age`、`bmi`；分类变量 `sex`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| group_col | 分组变量（必填） | `group` |
| continuous_cols | 连续变量（可选） | `age`, `bmi` |
| categorical_cols | 分类变量（可选） | `sex` |

## 第 3 步 · 运行 & 看结果
- 产物：`hypothesis_results.xlsx` + `pvalue_bar.png`。
- 解读：根据变量类型自动选方法——连续正态用 t 检验、偏态用 U 检验；分类用卡方（小样本自动 Fisher）。
- 常见坑：分组超过 2 组时自动切换 ANOVA/Kruskal；务必关注多重比较的假阳性。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」
- 课程 `01-clinical-statistics`
