---
name: kunai-causal-line
description: 因果推断能力线（12 个命令）的选型与避坑：E-value、工具变量 2SLS、IPTW、双重差分、中介效应、孟德尔随机化全套。触发词：因果推断、因果分析、因果效应、E-value、敏感性分析、未测混杂、工具变量、IV、2SLS、弱工具、过度识别、Sargan、内生性、DWH、倾向性评分加权、IPTW、逆概率加权、加权后SMD、有效样本量、ESS、双重差分、DID、中介效应、中介分析、孟德尔随机化、MR、MR-Egger、加权中位数、MVMR、遗传评分、wGS、GWAS汇总统计、等位基因对齐、harmonize。
category: kunai-line
line: causal
version: 1.0.0
disable-model-invocation: false
---

# kunai-causal-line — 因果推断能力线

这条线处理的是"关联能不能当因果讲"：未测混杂的敏感性、外生工具、倾向加权、政策评估、路径拆解、遗传工具。
完整子命令与参数：`kunai-std causal --help`。不要手抄命令清单，registry（`kunai_std/core/registry.py`）是唯一真相。

**先分清它和 stats 线的分工**：已知混杂的校正（多因素回归、PSM 匹配）走 stats 线；本线只在"设计上想办法"时才用。
命令行 `causal` 只挂了 `evalue` / `iv` / `iptw` / `did` / `mediation` / `mr` 六个动作，
`mr_harmonize` / `mr_methods` / `mr_egger` / `mr_wm` / `mr_mvmr` / `mr_onesample` 是 registry 能力，走 Python API。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std causal <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std causal --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.causal.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 选型决策树

| 手里有什么 | 用什么 | 备注 |
|---|---|---|
| 已经算好 RR/OR/HR，只想问"多强的未测混杂能推翻它" | `evalue`（`--measure RR/OR/HR`） | 敏感性分析，不能替代混杂控制 |
| 有外生工具（政策、距离、医生偏好） | `iv` | 三项诊断见红线 |
| 观察性治疗效应 + 一堆混杂，想保留全部样本 | `iptw`（`estimand` ATE/ATT/ATO） | 匹配丢样本时用它 |
| 政策前后 + 有对照地区/科室 | `did`（可 `--cluster`） | 2×2 设计 |
| 想知道"通过什么路径起作用" | `mediation` | 与 stats 线的 `mediation` 是两个函数 |
| SNP 级 GWAS 汇总统计 | `mr`（一条命令跑完三法 + 图） | 首次跑用它 |
| 想逐步控制 MR 的每一步 | `mr_harmonize` → `mr_methods` / `mr_egger` / `mr_wm` | 对齐后再选方法 |
| 多个相关暴露要互相校正（四个血脂指标） | `mr_mvmr` | SNP 数必须明显多于暴露数 |
| 有个体基因型 | `mr_onesample`（加权遗传评分 + logistic） | 论文主分析写法 |

## 红线（违反会直接导致返修或结论错误）

1. **E-value 不是效应量。** 它的含义是"未测混杂与暴露、结局的关联强度各需达到该 RR 才能把观察到的关联解释为零效应"。
   E-value 越小结论越脆弱；置信区间跨过无效值时 `e_value_ci = 1.0`，函数会提示无需讨论。
   `measure` 只能填 RR/OR/HR，OR 用 sqrt 近似、HR 用 VanderWeele 指数近似 —— 是近似换算，别当精确值。
2. **IV 的三项诊断不能只看一个。**
   弱工具（第一阶段 F<10，估计会被放大到荒谬、CI 极宽）、过度识别（Sargan J，**工具数多于内生变量时才能做**，
   只有 1 个工具时必须如实写"无法检验排他性"）、内生性（Durbin-Wu-Hausman，不显著只说明"没有证据支持内生性"，
   不是"证明没有内生"）。
   **注意**：命令行 `causal iv` 走的是轻量 `estimate()`，只给第一阶段 F；要看三项诊断用 registry 入口 `ks.causal.iv_result()`。
3. **IPTW 看加权后 SMD 与有效样本量 ESS，不只看加权后 P 值。** 均衡标准是 SMD<0.1。
   `trim` 默认 0.99（把最大的 1% 权重压到该分位数），不截尾时少数极端权重会主导结果、ESS 掉得很难看；
   正性假设最弱的是 ATO。命令行 `causal iptw` 只给效应 + 前后最大 SMD + ESS；
   权重表、正性诊断（`ps_min`/`ps_max`/`frac_ps_extreme`）与 Love 图要 `ks.causal.iptw_result()`。
   `engine="auto"` 本机有 R 就用 WeightIt + survey::svyglm，没有才回退 Python，结果里会写明用的哪一个 —— **同一篇论文不能混用两种引擎口径**。
4. **MR 必须先 harmonize。** 链翻转、等位基因互换、回文 SNP 用 EAF 定相（EAF 偏离 0.5 超过 0.08 才判方向，否则丢弃）。
   **对不上就丢，绝不静默错向**；`drop_palindromic_ambiguous` 默认 True。`info` 里的 `n_in`/`n_out`/`n_used`/`flipped`/`dropped_palindromic` 要写进方法学段。
   对齐后不足 3 个 SNP 直接报错。
5. **MR-Egger 的 `orient=True`（默认，与 TwoSampleMR 一致）会抵消方向恒定的多效性**，从而低估截距。
   想看原始方向的截距检验传 `orient=False`，**两种取向都报**。
6. **加权中位数容忍至多 50% 无效工具，但 SE 来自 bootstrap**（`n_boot` 默认 1000），不是解析式；
   bootstrap 次数太少时 P 值不稳，别用默认之外的 200 次去报 P。
7. **IVW 要报 Cochran Q 与 I²。** `random=True`（默认）在 Q 显著时自动用随机效应 SE；I² 高说明工具间异质性大，IVW 的假设已被侵蚀。
8. **MVMR 用于多个相关暴露互相校正**，权重是结局 SE 倒数的一阶近似（与 TwoSampleMR 一致），要求 SNP 数明显多于暴露数（`k ≥ p+1`）。
9. **工具强度用 `F_mean`**，`F_mean<10` 报警。F 弱时两样本 MR 的点估计不可信。
10. **DiD 的平行趋势假设无法由数据检验**，要结合事件研究图。文本型的 treat/post 会被自动编码，结果里 `coding` 字段写明 0 代表哪一组，否则符号无从解释。
11. **中介分析假设无未测的 M–Y 混杂**；有效样本 <30 直接报错（建议 ≥100）。间接效应看 Bootstrap CI，不看 Sobel。
    stats 线的 `mediation`（`family=linear/logistic`、`n_boot=1000`、出图）与本线的 `mediation` 是两个函数，别混用。

## 数值验证记录（`tests/`）

- IPTW 把 4.74 的偏倚估计拉回 1.88（真值 2.0）。
- IV 估出 1.50（真值 1.5，第一阶段 F>1000）。
- MR 的 IVW 还原 β=0.11；加权中位数在 40% 无效工具下确实优于 IVW。
- `tests/test_mr.py`（11 项）：半数 SNP 故意互换 + 回文 SNP 的无噪声数据必须精确还原；Egger 截距在有多效性时显著、无多效性时不显著。
- 已按原文复现一篇：Beeghly-Fadiel 等（*Int J Epidemiol* 2020;49:1117–1131，HDL-C 与乳腺癌）。
  两样本 IVW 的 OR 与原文自洽（1.128 vs 1.12）；个体层面 wGS 的点估计可还原，但**原文 CI 宽 3.8 倍**
  （相当于 1.2 万人的信息量而非 18 万），记为"待核实口径"，见 `kunai_std/docs/MR_REPRODUCTION_IJE2020.md`。

## 依赖说明

零重依赖：只用 numpy / pandas / scipy / matplotlib，**不依赖 statsmodels / lifelines / sklearn**。
2SLS、IPTW 的加权最小二乘与稳健（sandwich）SE 都是自己实现的。唯一例外是 `iptw_result(engine="auto")`
在本机有 R + WeightIt + survey 时会走 R，缺 R 时回退 Python 并在结果里写明引擎。

## 什么时候不该用这条线

- 只想控制**已知**混杂做关联 → 回 stats 线（`uni_multivar` / `logistic_adjust` / `cox_reg`）。
- 要匹配设计 → stats 线的 `psm` / `psm_flow`（本线只有加权，没有匹配）。
- 需要断点回归（RDD）、合成控制、g-formula / MSM —— **本线没有这些命令**，不要用 DiD 顶替；MSM 类问题只能走 `longitudinal` 线做关联。
- 只有汇总统计却想做个体层面 MR → 只能做两样本；方向性问题用 `steiger` 做提示（近似式，未考虑 LD 与样本重叠，不能作唯一证据）。

## 产出

每次运行落 `runs/<run_id>/`：`tables/*.csv`（utf-8-sig）、`figures/*.png`（300 dpi）、`metrics.json`（含 seed 与引擎）、`summary.md`。
MR 另有 `tables/methods.csv`（三法对照）、`per_snp.csv`、`leave_one_out.csv`，`figures/{scatter,forest,funnel}.png`，
`metrics.json` 含 F / Q / I² / Egger 截距与对齐审计（`flipped`、`dropped_palindromic`）。**重跑不覆盖旧结果**。
