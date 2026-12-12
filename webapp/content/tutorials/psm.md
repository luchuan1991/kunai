# PSM 倾向匹配（psm）

> 倾向评分 + 贪心最近邻匹配，输出匹配前后 SMD 对比表与 Love 图。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`（已含 `treatment` 0/1 列，与 `group` 同源）。
- 处理变量选 `treatment`；协变量选 `age`、`bmi`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| treatment | 处理变量（必填，数值 0/1） | `treatment` |
| covariates | 协变量（必填，数值） | `age`, `bmi` |
| caliper | 卡钳值（可选） | `0.2` |
| ratio | 匹配比例（可选） | `1` |

## 第 3 步 · 运行 & 看结果
- 产物：`psm_balance.xlsx`（匹配前后 SMD）+ `love_plot.png`。
- 解读：匹配后各协变量 SMD 越接近 0 越均衡（通常 <0.1 视为可接受）。
- 常见坑：处理变量必须 0/1；卡钳过小会损失大量样本，过大会匹配质量差。

## 扩展阅读
- 资产库第 23 章「因果推断与孟德尔随机化」
- 课程 `01-clinical-statistics`
