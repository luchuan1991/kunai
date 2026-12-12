# 描述统计 + 正态性（descriptive）

> 对连续变量给出描述统计量（正态则 Mean±SD，否则中位数[IQR]）、分类变量频数，并做 Shapiro 正态检验与 QQ 图。

## 第 1 步 · 准备数据
- 工作台点「⚡ 从示例数据开始」载入 `demo_clinical.csv`（200 例 × 17 列）。
- 连续变量选 `age`、`bmi`；分类变量选 `sex`、`group`。
- 本任务对列类型敏感：数值列会被自动判为 numeric，`sex/group` 为 categorical。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| continuous_cols | 连续变量（可选） | `age`, `bmi` |
| categorical_cols | 分类变量（可选） | `sex`, `group` |

## 第 3 步 · 运行 & 看结果
- 产物：`descriptive_summary.xlsx`（描述统计表）+ 分布直方图 / QQ 图（png）。
- 解读：看 Mean±SD 或 Median[IQR] 判断中心与离散；Shapiro P<0.05 提示偏离正态，选择非参方法或对数变换。
- 常见坑：分类列若误放连续变量，会被当作数值统计；缺失值在表中标注为 NaN。

## 扩展阅读
- 资产库第 57 章「临床数据清洗与 R 数据处理范式」
- 资产库第 7 章「数据采集与质控」
- 课程 `01-clinical-statistics`
