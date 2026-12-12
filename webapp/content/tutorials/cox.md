# Cox 回归 + 列线图（cox）

> 粗 HR → 校正 HR 的多模型 Cox 回归（HR 森林图）+ 列线图（Nomogram）。生存时间/事件/暴露/协变量均需数值列。

## 第 1 步 · 准备数据
- 载入 `demo_clinical.csv`。
- 生存时间 `duration`、事件 `event`（0/1）、暴露 `age`（数值）、协变量 `bmi`。

## 第 2 步 · 配置参数
| 参数 | 说明 | 示例取值 |
|------|------|----------|
| duration | 生存时间（必填，数值） | `duration` |
| event | 事件指示（必填，数值） | `event` |
| exposure | 暴露变量（必填，数值） | `age` |
| covariates | 协变量（可选，数值） | `bmi` |

## 第 3 步 · 运行 & 看结果
- 产物：`cox_hr.xlsx`（多模型 HR）+ `cox_forest.png` + `nomogram.png`。
- 解读：HR>1 提示风险升高；列线图把各变量打分求和映射到生存概率。
- 常见坑：event 必须是 0/1；暴露/协变量必须数值，分类变量需先 one-hot 或分层。

## 扩展阅读
- 资产库第 54 章「临床预测模型与影像组学进阶技术」
- 课程 `01-clinical-statistics`
