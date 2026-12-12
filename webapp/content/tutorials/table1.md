# 三线表 Table1（table1）

> 按分组变量生成规范三线表（Table 1），自动做正态检验选 Mean±SD 或中位数[IQR]，并给出组间 P 值与分组分布图。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 分组变量选 `group`（Treatment / Control 两组）；连续变量 `age`、`bmi`；分类变量 `sex`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| group_col | 分组变量（必填） | `group` |
| continuous_cols | 连续变量（可选） | `age`, `bmi` |
| categorical_cols | 分类变量（可选） | `sex` |

## 第 3 步 · 运行 & 看结果
- 产物：`table1.xlsx`（规范三线表）+ 分组分布图（png）。
- 解读：基线表用于展示组间可比性；P<0.05 提示该基线特征组间不均衡，后续分析需考虑校正。
- 常见坑：分组变量需为低基数分类（≤10 类）；组数不是 2 也能出表但 P 值口径为多组比较。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」
- 课程 `01-clinical-statistics`
