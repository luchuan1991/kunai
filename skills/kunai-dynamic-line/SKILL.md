---
name: kunai-dynamic-line
description: 动态预测能力线（4 个命令）的选型与避坑：患者—次面板窗口特征、时间验证与滚动重训、动态 AUC 漂移、多定义稳健性、纵向指标与生存联合建模。触发词：动态预测、患者—次、面板数据、窗口特征、滑动窗口、时间验证、时间切分、滚动重训、模型漂移、动态 AUC、模型更新、多定义、定义敏感性、Cohen kappa、泄漏告警、联合模型、两步法、纵向生存联合、landmark、透析低血压、IDH、通路失功、随访预测、上线后还准不准。
category: kunai-line
line: dynamic
version: 1.0.0
disable-model-invocation: false
---

# kunai-dynamic-line — 动态预测能力线

完整子命令与参数：`kunai-std dynamic --help`。不要手抄命令清单，registry 是唯一真相。
registry 登记 4 个能力：`panel`（患者—次面板：窗口特征严格只看过去 + 个体分组概率）、
`eval`（时间验证 + 滚动重训 + 动态 AUC 漂移）、`multi`（多定义稳健性：各定义 AUC + Cohen κ + 泄漏告警）、
`joint`（纵向指标 + 生存联合建模：两步法 + R JM 脚本）。CLI 子命令同名。
注意 registry 对 `panel` 的描述含"个体分组概率"，但当前实现实际产出的是 `feature_list` /
`panel_summary` / `panel_head` 与 `panel.csv`，**没有后验分组概率**；要分组概率走 `stats trajectory`（LCGA）。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std dynamic <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std dynamic --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.dynamic.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 这条线回答的问题

"模型 2024 年训的，2025 年换了一批患者、换了透析机、改了超滤方案，还准不准？"
静态的 7:3 随机划分回答不了。样本单位也从"一人一行"变成"一人一次一行"（患者—次）。

## 决策树

| 场景 | 用什么 | 关键参数 |
|---|---|---|
| 把重复测量长表变成可建模的患者—次表 | `panel` | `--id --time --features --outcome --window`（默认 12）、`--min-history`（默认 1）、`--extra` |
| 模型上线后还准不准 / 要不要定期重训 | `eval` | `--holdout-frac`（默认 0.3）或 `--holdout-units`（最后 N 个时间单位）、`--bins`（默认 6）、`--refit-every` |
| 同一结局有几种定义，结论稳不稳 | `multi` | `--outcomes "定义1=col1,定义2=col2"`、`--primary` |
| 纵向指标（spKt/V、透前血压）随时间变 + 生存结局 | `joint` | `--long --surv --id --time-long --marker --time-surv --event --min-points`（默认 3） |

标准链条：`panel` → `eval` → `multi`（`joint` 独立，走另一套纵向+生存数据）。

## 红线（违反会让结论失效）

1. **窗口特征严格只看过去。** `panel` 的实现是先 `shift(1)` 再 `rolling(window)`；顺序反了就把当次值
   算进窗口，等于用结局预测结局，AUC 会虚高到 0.95 以上（透析 IDH 论文里的常见错误）。
   **不要把当次测量值手工塞回特征列**，也包括"当次血压预测当次低血压"这类同源定义。
2. **动态 AUC 漂移只能用时间验证 + 滚动重训。** `eval` 按时间切（`temporal_split`）：
   早期训练、晚期验证；`--refit-every` 每段只用"截至当时的历史"重训。**不能用随机划分或 K 折** ——
   K 折会把未来的病人打散进训练集，等于让模型偷看未来。
3. **`multi` 的泄漏告警必须处理。** 当某个定义的 AUC 比次优高 >0.15 且事件率 <10% 时，它会警告
   "该结局很可能由某个入模变量直接派生"。这通常是定义与特征重叠，不是模型更好。
   另两条告警同样要处理：AUC 极差 >0.06（结论依赖定义，必须在讨论交代主定义及理由）、
   定义间 κ<0.5（识别的不是同一批事件，不能混着引用"发生率"）。
4. **两步法与 R 联合模型分工要写清。** `joint` 默认做两步法：逐人 OLS 取纵向指标的
   「平均测量值」+「斜率」→ 放进 Cox；同时写出 `joint_check.R`（R `JM` 包）+ `joint_long.csv` / `joint_surv.csv`。
   两步法有衰减偏倚（attenuation）且忽略纵向与生存的相互依赖；审稿人要联合模型时直接跑脚本，
   **不要重做分析，也不要把两种 HR 混着比**（方向应一致，数值可能差 10%–30%）。
5. **`joint` 不用外推到 t=0 的截距，用平均测量值。** 截距与斜率强相关，一起进 Cox 会把 SE 放大到
   不可解释。测量次数 < `min_points` 的人估不出斜率，会被警告，方法学段必须写明怎么处理。
6. **`eval` 的标准化只在训练期估。** 均值/标准差取自训练期，预测时窗口不足的缺失按训练均值填补。
   `multi` 则**不做标准化**，直接用原始设计矩阵拟合 logistic —— 量纲差两个数量级（收缩压 140 vs 超滤率 8）
   时要留意收敛问题。
7. **切分后样本不足会直接报错，不是警告。** `temporal_split` 要求训练 ≥30 行、验证 ≥20 行；
   `by_period` 每段需 ≥5 事件且 ≥5 非事件；`joint` 需 ≥30 例且 ≥10 个事件。别硬跑。

## 数值验证

README §5.8 的七条新线表**未列 dynamic**（该表只覆盖因果/不确定性/纵向/组学/光谱/药物/中医）。
本线的实测依据在 `tests/test_dynamic.py`：

- 窗口特征防泄漏：首行窗口特征为 NaN，第 2 行只看到第 1 次的值，当次值保留但不当特征。
- `temporal_split` 有序：训练期最大时间 < 验证期最小时间。
- `multi_definition` 在"定义由特征直接派生"的数据上确实报出疑似泄漏告警。
- `joint_model` 两步法的 Cox 表变量恰为 {平均测量值, 斜率}。

## 依赖

registry 声明：`panel` 需 `pandas`；`eval` 需 `scipy` + `matplotlib`；`multi`、`joint` 需 `scipy`。
**不依赖 lifelines / statsmodels / sklearn**（logistic 与 Cox 均为本库自实现）。

## 论文类型线索（`docs/PAPER_TYPES.md`）

「动态预测（患者—次/landmark）」列为**可做**，复现路径：患者—次面板（窗口 shift）→ 时间切分 →
固定 vs 滚动重训 → 动态 AUC 漂移 → 多定义稳健性。已标注缺口：**经典 landmark 法的多时点联合建模
未封装为单独函数；联合模型仅两步法 + R JM 脚本**。

对血透通路失功 / IDH 这类研究：窗口统计量是 mean/min/max/sd/slope（近 12 次）+ `_visit_index`（第几次）
+ `_gap`（距上次间隔）；`eval` 的 `--holdout-units` 对应"最后 6 个月作验证集"，
`auc_drift < -0.1` 会提示分布漂移需重训或重新校准。

## 什么时候不该用这条线

- 静态一次性预测（一人一行、要列线图/DCA）→ `stats pred_flow` / `ml` 线。
- 经典 landmark 多时点联合建模 → 未封装，需自写或 R。
- 真正的联合模型（共享随机效应、联合似然）→ 跑 `joint` 生成的 R `JM` 脚本，需本机有 R。
- 时间序列预测（ARIMA/Prophet）→ 外部工具；本库只有 ITS 的因果解释。
- 外部验证需另一中心数据，平台不提供。

## 产出

每次运行落 `runs/<run_id>/`：`tables/` `figures/` `metrics.json` `summary.md`。
`panel` 另把建模表写到 `<run>/panel.csv`（`eval`/`multi` 的 `--data` 直接吃它，窗口列形如 `sbp_mean12`，
不给 `--features` 时会自动识别窗口列）；`eval` 出 `overall`（固定 vs 滚动）、`by_period`、动态 AUC 曲线图；
`multi` 出 `definitions` + `agreement`（κ）；`joint` 出 `cox` + `trajectories` + R 复核脚本。
