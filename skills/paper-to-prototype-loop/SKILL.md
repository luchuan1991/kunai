---
name: paper-to-prototype-loop
description: 论文→可跑原型→可交付成果的闭环：八格研究流程（入组裁决→论文解读→假设提炼→方法复现→实验方案→工具执行→结果验证→迭代沉淀），每格带确定性门禁与交接文档。触发词：论文复现、论文到原型、智能体科研、regime、研究闭环、方法复现、消融设计、结果验证、记忆复用。
category: workbench
version: 1.0.0
disable-model-invocation: false
source: BioMedAgent (Nat Biomed Eng 2026, DOI 10.1038/s41551-026-01634-6)
---

# paper-to-prototype-loop — 论文到原型验证闭环

把"读一篇论文 → 跑通它的方法 → 得到能写进自己论文的结果"这段最容易断的地方，
拆成八格可检查、可回退、可复用的流程。**每格只做一件事，产物是下一格的输入，门禁不过不许往下走。**

## 为什么不是"让智能体自由发挥"

自由 agent 在科研场景有两个致命问题：一是不复现（同一份数据两次跑结论不同），
二是不可审（说不出论断来自论文哪一页）。所以本流程把三样东西做成确定性代码：

1. **工具白名单按格收紧**——R3 阶段根本调不到 `verify_results`，避免"边跑边改判据"；
2. **门禁是规则不是模型**——`no_phi`、`fingerprint`、`claims_located`、`stats_method`
   四条守卫不调大模型，同一份产物永远同一结论；
3. **记忆只在收敛后写**——半截流程不进库，避免下次复用错误经验。

## 八格一览

| 格 | 名称 | 做什么 | 产物 | 门禁 | 下一步 |
|---|---|---|---|---|---|
| R0 | 入组与裁决 | 收 PDF/数据/临床问题，判可做性 | `r0_intake.md` | `no_phi` | R1 |
| R1 | 论文解读 | 抽论断，每条挂原文定位 | `r1_claim_graph.json` | `claims_located` | R2 |
| R2 | 假设提炼 | 论断→可证伪假设 + 目标效应量 | `r2_hypothesis.yaml` | — | R3 |
| R3 | 方法复现 | 复现规格：指纹/纳排/方案号/入口命令 | `r3_repro_spec.yaml` | `fingerprint` | R4 |
| R4 | 实验方案 | 主分析+消融+外部验证+样本量 | `r4_experiment_plan.yaml` | — | R5 |
| R5 | 工具执行 | 跑统计/影像组学/组学/建模（11 个工具），产出轨迹表 | `r5_trace.csv` | — | R6 |
| R6 | 结果验证 | 成功率 CI + 配对消融 + 越界检查 | `r6_verdict.json` | `stats_method` | R7 |
| R7 | 迭代与沉淀 | 记修正路径，抽三本记忆 | `r7_iteration_log.md` | — | 交接 |

## 工具清单（注册表 34 个，按格白名单）

白名单是**代码级硬约束**（`kunai_std/agent/regimes.py` 的 `Regime.tools`）：
未声明的工具在那一格调不动，同时它决定 system prompt 里只塞哪些工具。
改白名单要改 `regimes.py`，只改本文档不生效。

| 阶段 | 可用工具 |
|---|---|
| R0 入组 | `paper_claims` `paper_trace` `data_profile` `llm_ask` |
| R1 解读 | `paper_claims` `paper_trace` `llm_ask` |
| R2 假设 | `llm_ask` `design_experiment` `mem_recall` |
| R3 复现 | `data_profile` `ml_train` `mem_recall` `llm_ask` `radiomics_extract` |
| R4 方案 | `design_experiment` `ml_train` `mem_recall` `llm_ask` |
| R5 执行 | `data_profile` `stats_table1` `stats_compare` `stats_survival` `stats_logistic` `stats_describe` `stats_batch` `stats_uni_multivar` `stats_cox` `stats_km` `stats_psm` `stats_subgroup` `stats_rcs` `stats_mediation` `stats_corr` `stats_ols` `stats_three_line` `stats_sample_size` `stats_meta` `stats_missing` `stats_diagnostic` `stats_dca` `ml_train` `kg_query` `radiomics_extract` `dl_train` `omics_cluster` `omics_enrich` |
| R6 验证 | `ml_train` `verify_results` `design_experiment` `llm_ask` |
| R7 沉淀 | `llm_ask` `mem_recall` |

**R5 里没有 `verify_results`**：跑数据与判结果是两个角色，同一格兼裁判会在审稿时被攻击。
补统计工具时也别把 `verify_results` 挪进 R5。

### R5 的统计工具是 2026-12 补齐的

原先 R5 只有 4 个统计工具（`stats_table1` `stats_compare` `stats_survival` `stats_logistic`），
模型遇到"做个单因素多因素回归""PSM 匹配""亚组分析"这类论文高频需求只能干看着。
现在补到 21 个统计入口，覆盖论文方法学段的大多数操作。

选型上仍然建议：**先看 `kunai-stats-line` 技能的决策树**再挑工具，
22 个工具全塞进 prompt 并不意味着模型该随机挑一个。

## 命令

```bash
kunai-std agent regimes                                  # 看八格与门禁
kunai-std agent run "从这篇论文抽论断 paper.md" --regime R1_read
kunai-std agent gate R3_reproduce --artifact <run>/r3_repro_spec.yaml
kunai-std agent mem recall "消融对比 成功率"              # 复用历史经验
kunai-std agent mem log trace.csv --scope project --strategy IMF
kunai-std agent mem stats
```

Python 侧：

```python
import kunai_std as ks
from kunai_std.agent import research, regimes

run = ks.core.config.load().new_run("血透通路-论文复现")
claims = research.paper_claims("paper.md", run=run)      # R1
regimes.write_artifact(run, "R1_read", {"claims": [...]}) # 落盘供门禁检查
regimes.check_advance("R1_read", {"artifact": str(p)})    # 门禁
trace = research.paper_trace("paper.md", run=run)          # R3 映射
plan = research.design_experiment(0.80, 0.70, 10, 3)       # R4
verdict = research.verify_results("trace.csv", baseline="full", variant="no_plan")  # R6
regimes.record_handoff(run, "R1_read", note="人工备注")
```

## 三本记忆（越用越快）

| 记忆 | 存什么 | 何时用 | 更新策略 |
|---|---|---|---|
| `tool` | 工具有效前提、常见错误 | 工具调用失败时自动回灌 | project 走 IMF，global 走 CMA |
| `planning` | 去实例化的步骤骨架 | 开工规划前 | project IMF |
| `coding` | 目标→代码键值对（按目标描述匹配） | 重复写同类分析代码 | global CMA |

检索是 **字符 n-gram BM25F**（纯标准库，零下载，确定性），排序分 = 检索分 × 经验质量 × 复用加成。
经验质量就是那次任务的真实成功率，所以 90% 成功的流程一定排在 60% 的前面。

## 红线

- **论断必须带定位**（页码/图号/P 值/样本量）。没有定位的论断不得进入复现清单。
- **复现规格必须带数据指纹**。"同一份数据"是复现的前提，没有指纹的复现在方法学上不成立。
- **统计检验必须标方法**（检验名/单双侧/校正方式），否则该结论标"待验证"。
- **样本量是下界不是目标**：`design_experiment` 给的是统计下界，实际入组要叠加 EPV 约束与脱落率上调。
- **不把 P<0.05 当有效**：只看配对消融的 ΔAUC CI 是否跨 0，以及外部验证掉点。
- 涉及真实患者数据必须去标识化并在 IRB 范围内使用；`no_phi` 守卫只挡显式标识符，不替你做伦理审查。

## 关联 kunai 资源

- 工具实现：`kunai_std/agent/research.py`（论断抽取/复现映射/方案/验证）、
  `kunai_std/agent/regimes.py`（八格与门禁）、`kunai_std/agent/memory.py`（三本记忆）
- 评测三件套：`kunai_std/agent/bench.py`（任务集体检 / 轨迹评测 / 配对消融）
- 方案库：`kunai-std solutions library` 列 19 条（英文命名，如 `rad_clinical_binary` /
  `tabular_clinical` / `mechanism_plus`；旧版的 sol1…sol18 编号体系已不存在，
  42 条原始方案按研究设计去重合并后改用 Zkey 命名）
- 前序阶段：`clinical-research-workbench` 第 3–5 阶段（文献检索/精读/设计）
- 后序阶段：`clinical-research-manuscript-writing` 第 11 阶段（论文写作）

## 已知边界

- `paper_claims` 对 PDF 依赖 `pymupdf`；未装时明确报缺，不拿 OCR 假装读到。
- 论断抽取是规则法，召回率靠"宁可多抽"保，**精度靠人工删**——40 条上限就是为人工复核留的工时。
- `paper_trace` 的方法族映射表（`SOLAR_MAP`）覆盖 8 类主流方法；表外方法走"缺口"清单，需人工写 CTC 草案。
- `verify_results` 的越界检查只查三类（成功率越界、样本 <30、流程 >15 步），不替代统计师复核。
- `dl_train` 需 torch；无 torchvision 时降级为内置 `_small_cnn`（**只有已知骨干名才降级**，写错名字会明确报错）。
- `omics_cluster` 输入 CSV 首列须为基因名；矩阵方向由 `_as_gene_rows` 还原，含非数值列直接报错。
- `omics_enrich` 的 GSEA 至少 100 个排序基因（少于 100 时置换零分布不稳，会明确拒绝）。
- `radiomics_extract` 的临床表 ID 列名只认 `ID/id/患者编号/病例号`。

## 示例

在对话里直接说明目标即可调用，例如：

> 用「paper-to-prototype-loop — 论文到原型验证闭环」论文→可跑原型→可交付成果的闭环：八格研究流程（入组裁决→论文解读→假设提炼→方法复现→实验…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
