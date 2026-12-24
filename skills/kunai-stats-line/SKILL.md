---
name: kunai-stats-line
description: 临床统计能力线（106 个命令）的选型与避坑：基线表、差异分析、回归、生存、PSM、预测模型评价、Meta、样本量。触发词：统计分析、基线表、Table 1、差异性分析、t 检验、卡方、秩和、回归、单因素多因素、Logistic、Cox、KM 曲线、生存分析、倾向性评分、PSM、亚组分析、森林图、RCS、中介分析、相关分析、样本量、Meta 分析、缺失值、诊断试验、DCA、校准曲线、三线表。
category: kunai-line
line: stats
version: 1.0.0
disable-model-invocation: false
---

# kunai-stats-line — 临床统计能力线

这条线有 106 个命令。**不要凭名字猜该用哪个**，先按下面的决策树定位，再看红线。
完整子命令与参数：`kunai-std stats --help`（不要手抄命令清单，registry 才是唯一真相）。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std stats <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std stats --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.stats.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 先问三个问题

1. **数据长什么样** —— 一行一个受试者？第一行是列名？缺失留空而不是写 `NA`/`无`？
   不确定就先跑 `kunai-std stats describe --data d.csv`，它会报列类型、缺失与正态性。
2. **结局是什么类型** —— 连续 / 二分类 / 生存（time+event）？这决定后面所有方法。
3. **研究设计是什么** —— 观察性（要控混杂）还是随机对照（可比性由设计保证）？

## 选型决策树

### 描述与比较

| 场景 | 用什么 | 别用 |
|---|---|---|
| 论文 Table 1 | `table1` | 不要自己拼 `describe` |
| 多组批量比较 + 要 FDR | `batch`（`--report full`） | `compare` 是简化版，没有 FDR 与导出 |
| 只比定量指标 | `quant` | |
| 数值变量体检 + 正态性 | `describe`（四法并列） | |
| 特定假设检验 | `test`（t/秩和/卡方/Fisher/McNemar/ANOVA） | |
| 前后差值 / 临床试验 | `prepost`、`change` | |

**正态性不是看一眼直方图定的**：`describe` 会给 Shapiro + Lilliefors + D'Agostino + AD 四种结果，
四个不一致时以样本量为准（n>50 时 Shapiro 过于敏感，以 AD/D'Agostino 为主）。

### 回归

| 结局 | 入口 | 备注 |
|---|---|---|
| 连续 | `linear`、`linear_adjust` | `linear_adjust` 出粗/部分/全校正三模型 |
| 二分类 | `logistic`、`logistic_adjust`、`logistic_reg` | `logistic_reg` 覆盖多分类 RRR 与有序 |
| 生存 | `cox_reg`、`cox_adjust`、`survival` | `cox_reg` 是批量单因素+多因素 |
| 不确定用哪个 | **`uni_multivar`** | 一键单因素筛选 + 多因素校正，支持 linear/logistic/cox |

**`uni_multivar` 是默认首选**：它会报 EPV（每变量事件数），EPV<10 直接提示过拟合风险。
`--stepwise` 双向/向前/向后都支持，但**逐步回归的结果不能当作"独立验证"**，审稿人会问。

### 生存

- `km` —— 只画 KM 曲线，带风险表（Number at risk）。缺这张表会被要求返修。
- `survival` —— KM + Log-rank + 一个 Cox（探索用）。
- `cox_reg` —— 批量单因素 + 多因素 + 森林图 + R 复现代码（投稿用）。
- `zph` —— 比例风险假设检验。**Cox 之前必须跑**，PH 不成立时 Cox 的 HR 不可解释，要改用 `cox_tv`（时依系数）或分层 Cox。
- `competing` —— 有竞争事件时（死亡 vs 通路失功）必须用 Fine-Gray，不能把竞争事件当删失。

### 预测模型（完整链条，别跳步）

```
pred_split  →  sets_cmp  →  screen  →  pred_fit  →  pred_val
（拆分）      （可比性）   （筛选）   （建模）    （验证）
```

或一条命令 `pred_flow`（二分类）/ `cox_pred_flow`（生存）。

**关键红线**：
- 训练集与验证集的可比性**看 SMD 不看 P 值**（`sets_cmp` 会给 SMD）。
- `pred_val` 的 AUC 差异用 DeLong 检验，不是比较两个 CI 有没有重叠。
- 校准必须报（`calibration`），只报 AUC 不报校准的预测模型论文会被退回。

### 倾向性评分

- `psm` —— 匹配 + 匹配前后 SMD。**均衡性标准是 SMD<0.1，不是 P>0.05**。
- `psm_flow` —— 全流程，含 PS 密度图、Love 图、匹配后数据导出。
- `psm_reg` / `psm_surv` / `psm_km` —— 匹配后的分析，**不要再回原始数据跑**。
- 匹配后用条件 logistic（配对设计），不是普通 logistic。

### 亚组、剂量反应、中介

- `subgroup` —— 亚组差异是否显著**看交互作用 P，不看各亚组各自的 P**。这是最常见的误读。
- `trend`（RCS）—— 连续暴露与结局的非线性关系，看 `p_nonlinear`，不显著就不能说"曲线关系"。
- `ptrend` —— 等级暴露的 P for trend。
- `mediation` —— 间接效应看 Bootstrap CI，不看 Sobel P（Sobel 在小样本偏保守）。

### 评价与诊断

| 场景 | 入口 |
|---|---|
| 预测概率评价 | `prediction`（ROC/AUC/校准/DCA/约登） |
| 净收益 | `dca`（模型列必须是 0–1 概率） |
| 模型比较 | `nri`、`auc_compare` |
| 诊断试验 | `diagnostic`（DeLong AUC、切点、似然比） |
| 一致性 | `agreement`（Kappa/PABAK/McNemar） |
| 生存模型评价 | `surveval`（C-index/时间依赖 AUC） |
| 内部验证 | `internal_val`（Bootstrap 乐观度校正） |

### 缺失与异常

- `missing` —— 先看缺失模式与是否 MCAR，再决定插补策略。
- `mi` —— MICE 多重插补 + Rubin 合并。**不要直接删缺失行**，除非缺失率极低且确认为 MCAR。
- `outlier` —— 只识别不删除，删不删是研究决策不是算法决策。

### 样本量与 Meta

- `samplesize` —— 9 类设计。观察性研究用它算的是"需要多少事件"，不是"需要多少患者"。
- `meta` —— 固定/随机效应 + I²/Q/τ²。比值型走 log 尺度。网状 Meta 用 `nma`。

### 成稿

- `three_line` —— 把某条 run 的表排成规范三线表（.docx/.html/.csv）。
  用法：`kunai-std stats three_line --from-run <run_id>`，接上一条运行的产物，不要重新上传表。

## 红线（违反会直接导致返修或结论错误）

1. **PSM 均衡性看 SMD<0.1，不看 P 值。** 匹配后样本量变小，P 值自然不显著，这是假象。
2. **Cox 前必须做 PH 假设检验（`zph`）。** PH 不成立时 HR 不可解释。
3. **有竞争事件必须用 Fine-Gray（`competing`），不能当删失处理。**
4. **亚组差异看交互 P，不看各亚组 P。**
5. **EPV<10 时不要硬塞变量。** `uni_multivar` 会提示。
6. **预测模型只报 AUC 不报校准 = 会被退回。**
7. **不要逐步回归后再说"独立验证"。**
8. **训练集做标准化，验证集只 transform。** 编码器只在训练集 fit，这是防泄漏的关键。

## 方法学句模板

跑完任何分析后，`runs/<run_id>/citation.md` 里已有填好 run_id 的中英文方法学句。
也可以 `kunai-std cite` 直接取。

> Data processing and statistical analyses were performed using Python 3.13 along with
> kunai_std v0.1.0. All analysis parameters and random seeds were archived with the
> results (run ID ×××) to ensure reproducibility.

**每次分析都保留 run_id**：审稿人问"参数改过没有"时，`metrics.json` 里有完整参数与随机种子。

## 什么时候不该用这条线

- 需要 R 的高级方法（mice、Fine-Gray、lavaan、lme4 GLMM）→ 走 `radv`/`rmice`/`rfinegray` 等 `r_*` 系列，需要本机有 R。
- 需要复杂深度模型 / 多模态融合 → 走 `ml` / `dl` / `radiomics` 线。
- 需要 R 复核口径差异时 → `kunai-std stats rtable1` 等 R 平行实现可对照。

## 产出与交接

每个命令落到 `runs/<run_id>/`：`tables/*.csv`（utf-8-sig，Excel 直接开不乱码）、
`figures/*.png`（300 dpi）、`metrics.json`（机读，含 seed）、`summary.md`（人读）。
**重跑不覆盖旧结果**，run_id 带时间戳。
