# KM 生存曲线（km）

> Kaplan-Meier 生存曲线 + Log-rank 检验 + 中位生存时间表。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 生存时间 `duration`、事件 `event`（0/1）、分组变量 `group`（可选，不选则整体 KM）。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| duration | 生存时间（必填，数值） | `duration` |
| event | 事件指示（必填，数值） | `event` |
| group | 分组变量（可选，分类） | `group` |

## 第 3 步 · 运行 & 看结果
- 产物：`km_results.xlsx`（中位生存时间 + Log-rank）+ `km_curve.png`。
- 解读：曲线台阶下降越陡风险越高；Log-rank P<0.05 表示组间生存差异显著。
- 常见坑：删失（event=0）必须正确标注，否则会高估生存时间。

## 扩展阅读
- 资产库第 2 章「临床预测模型方法论」
- 课程 `01-clinical-statistics`
