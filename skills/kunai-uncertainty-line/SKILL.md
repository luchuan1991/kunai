---
name: kunai-uncertainty-line
description: 不确定性量化能力线（4 个命令）的选型与避坑：期望校准误差 ECE/MCE 与可靠性分箱、保形预测集、温度缩放校准、选择性预测风险—覆盖率曲线。触发词：不确定性、校准、校准曲线、可靠性图、ECE、MCE、分箱、过度自信、温度缩放、temperature scaling、保形预测、conformal、预测集、覆盖率保证、预测区间、选择性预测、拒答、风险覆盖率、风险—覆盖率曲线、置信度、概率可信吗、模型说 0.8 准不准。
category: kunai-line
line: uncertainty
version: 1.0.0
disable-model-invocation: false
---

# kunai-uncertainty-line — 不确定性能力线

完整子命令与参数：`kunai-std uncertainty --help`。不要手抄命令清单，registry 是唯一真相。
registry 登记 4 个能力：`ece`（期望校准误差 ECE/MCE + 可靠性分箱）、
`conformal`（保形预测集，有限样本覆盖保证）、`temperature`（温度缩放校准，单参数）、
`risk_coverage`（选择性预测：风险-覆盖率曲线）。

**CLI 只有 `report` 与 `conformal` 两个子命令**（`report` 一次给出 ECE + 保形集 + 风险-覆盖率）。
`ece` / `temperature` / `risk_coverage` 是 registry 能力（Python / 门户入口）；
`temperature` 需要 logits，CLI 不传，**只能 `ks.uncertainty.temperature_scale(logits, y)`**。
模块里还有 `cqr`（回归保形）与 `conformal_pvalue`（单例保形 p 值），未登记为能力、CLI 无入口。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std uncertainty <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std uncertainty --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.uncertainty.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 这条线回答三个问题

1. "模型说 0.8" 是不是"80% 把握"？→ `ece` / `temperature`
2. 单例能不能给出标签集合？→ `conformal`
3. 不敢确定时能不能拒答？→ `risk_coverage`

## 决策树

| 场景 | 用什么 | 备注 |
|---|---|---|
| 概率输出整体准不准 | `ece`（或 CLI `report`） | 按预测概率**分位数等频分箱**，`--bins` 默认 10 |
| 模型明显过度自信，要重新校准 | `temperature`（Python API） | 单参数；`T>1` 过度自信，`T<1` 过度保守 |
| 要给每个患者一个"可能的诊断集合" | `conformal` | 黑箱可用，不需要模型内部信息 |
| 让模型先筛、医生复核剩下的 | `risk_coverage` | 覆盖率 80% 时错误率多少 |
| 连续结局的预测区间 | `cqr`（Python API，未注册） | 对已有上下界做宽度校正 |

## 红线（违反会让结论失效）

1. **保形预测给的是有限样本覆盖保证，不是渐近近似。** `split_conformal` 的阈值分位点用
   `ceil((n+1)(1−α))/n` 做有限样本修正；覆盖率保证依赖"校准集与测试集可交换"。
   **不要用同一份数据既做校准又做预测**——CLI 的 `conformal` 已按 `--test-size`（默认 0.3）
   切成不重叠的两份，覆盖率按测试集报；校准集不足 30 例会直接报错。
   走 Python API 时自己传 `split_conformal(y_cal, prob_cal, prob_test)`，**三个参数不要传同一列**。
2. **ECE 只是分箱估计，箱数会改结果。** 默认 10 箱、按分位数等频切；箱数变了 ECE 就变，
   报告时必须写明箱数与分箱方式。预测值恒定（如全 0.9）会退化成单箱，此时 ECE 会很大（实测 >0.2），
   这是真实信号不是 bug。
3. **只报 ECE 不够，要看分箱表。** `report` 会给 `calibration_bins`（每箱 n、平均预测、实际发生率、gap），
   ECE>0.1 会警告"概率输出系统性偏离，建议先做温度缩放或重校准"。这个警告必须处理。
4. **温度缩放的搜索是有界的。** `log T` 限制在 (−2, 2)，即 T ∈ (0.135, 7.39)；撞边界说明模型严重失准，
   不是"校准好了"。同时报 `nll_before` → `nll_after`，NLL 没降就不能说校准有效。
5. **选择性预测要报完整曲线，不是单点。** `risk_coverage` 按置信度 `max(p, 1−p)` 从高到低接受，
   覆盖率 0.1→1.0 共 20 个点，输出每点的 n、错误率、阈值。`report` 里的 `coverage_at_80` 只是其中一点，
   拿单点去论证"模型可以先筛"是不成立的。
6. **保形预测集不是越大约好。** 要同时报平均集合大小与空集数（`avg_set_size`、`empty_sets`）：
   平均集合明显大于 1（每个患者都给两三个标签）时临床意义有限，空集多说明模型对一部分人完全不敢判。
7. **校准/保形都不能替代外部验证。** 内部校准集上的覆盖率保证，换中心、换时间窗后不成立。

## 数值验证（`tests/test_lines.py`，README §5.8）

- 保形覆盖 0.90±0.03：n=3000、概率均匀 0.05–0.95、α=0.1，实测 `empirical_coverage_cal` 与 0.9 相差 <0.03，
  且 `avg_set_size ≥ 1.0`。
- 温度缩放估出 T≈2：4000×2 logits、真值 T=2，实测 1.5 < T < 2.6。
- 完美校准数据的 ECE < 0.04；恒定 0.9 预测的 ECE > 0.2（退化箱不崩、且能识别失准）。

## 依赖

registry 声明：`ece`、`risk_coverage` 无额外依赖；`conformal` 需 `numpy`；`temperature` 需 `scipy`。
README §5.8：全部只用 numpy/scipy/matplotlib，**不依赖 statsmodels / lifelines / sklearn**。
保形预测不需要任何模型内部信息，纯黑箱可用。

## 什么时候不该用这条线

- 要 P 值、CI、假设检验 → 回 `stats` 线（这里是量化不确定性，不是推断）。
- 要生存结局的校准 / 时间依赖 AUC → `stats surveval`。
- 要决策曲线（净收益）→ `stats dca`；风险-覆盖率回答的是"拒答"，不是"净收益"。
- 要模型开发与验证全流程 → `stats pred_flow` / `ml` 线，本线只做末端的不确定性量化。

## 产出

每次运行落 `runs/<run_id>/`：`tables/` `figures/` `metrics.json` `summary.md`。
`report` 出 `calibration_bins`（可靠性分箱表）、`risk_coverage`（完整曲线表），
`metrics.json` 含 `ece`、`mce`、`conformal_q`、`avg_set_size`、`coverage_at_80`，
给了 logits 时另含 `temperature` 与 `nll_before`/`nll_after`。
