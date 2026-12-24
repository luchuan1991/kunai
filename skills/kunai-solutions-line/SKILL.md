---
name: kunai-solutions-line
description: 方案编排能力线（5 个命令）的选型与避坑：方案模板、按模板生成 Analysis plan、方案体检、逐步执行与断点续跑、运行汇总与 Methods 骨架。触发词：方案、Analysis plan、分析计划、预定义分析、方案模板、断点续跑、续跑、方案体检、Methods 骨架、论文流水线、一键跑完、模板、sol、方案库、复现路径。
category: kunai-line
line: solutions
version: 1.0.0
disable-model-invocation: false
---

# kunai-solutions-line — 方案编排能力线

**这条线是出论文最省事的入口。** 完整子命令与参数：`kunai-std solutions --help`。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std solutions <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std solutions --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.solutions.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 为什么优先用它

论文流程散在 notebook 里时，跑到第 4 步报错，前 3 步的产物与参数往往已经说不清。
方案层把它写成 JSON 规格：**逐步执行、断点续跑、每步留痕**。

评审要"预定义分析"时，给的是这份方案文件，而不是回忆里的一套流程。

## 五步流程

```
方案模板 → 方案编排 → 体检 → 执行 → 汇总
（选模板）  （填列名）  （挑错） （跑）  （出 Methods）
```

| 入口 | 做什么 |
|---|---|
| `方案模板` | 5 个覆盖常见研究设计的可执行模板（预测/生存/影像组学/调参） |
| `方案编排` | 按模板生成方案规格（`*.solution.json`，即论文的 Analysis plan） |
| `体检` | 执行前挑错：列名、调用路径、依赖、缺校准与 DCA、未划分先筛选 |
| `执行` | 逐步执行：每步留痕、失败可续跑，已成功步骤默认跳过 |
| `汇总` | 运行汇总：步骤状态、产物清单、Methods 骨架（**不含结果数字**） |

## 方案库（19 条设计）

除通用模板，内置 42 条原始方案按研究设计去重为 19 条：

```bash
kunai-std solutions library                      # 19 条（含 merged_from 与覆盖度）
kunai-std solutions library --task survival      # 按任务过滤
kunai-std solutions recipe --solution sol14      # 用原编号反查执行路径
kunai-std solutions code  --solution rad_survival
kunai-std solutions run   --solution rad_survival --data d.csv --center-col center
```

覆盖度 **full 10 / partial 6 / blocked 3**。`build()` 只收能跑的步骤，需要 torch / WSI /
商业权重的步骤进 `meta.skipped` 并逐条写明原因。

**单/多中心不是两条方案**，而是同一条的 `centers` 参数（`center_col` 留空即单中心）。

## 三条硬规则

1. **一步一状态** — `state.json` 记 pending/running/success/failed
2. **续跑不重算** — `--resume` 跳过已成功步
3. **失败有上下文** — traceback 进 `logs/<step>.log`

步骤只声明调哪个函数、传什么参数，**算法仍在各能力线里**，方案层不会长成第二套实现。

## 红线

1. **续跑最容易被误解的地方**：跳过的是"成功过"的步骤。改了上游参数却不 `force`，
   下游用的仍是旧产物 —— 改参数后要么 `force=True` 全重跑，要么确认下游确实该复用旧结果。
2. **`体检` 重点不在语法，而在"评审会问但方案里没写"的东西**：预测模型没有校准与 DCA、
   生存分析没有 PH 假设、变量名和实际表对不上。**跑之前先体检**，别等跑完才发现漏了校准。
3. **Methods 骨架不含任何结果数字**。它只陈述"用了什么方法、按什么顺序"，
   数字必须从产物里取 —— 否则换数据后句子不会跟着变。
4. **`blocked` 的方案不要硬跑**（如 ZkeyNet、全切片病理），核心步骤没有开源实现。
5. **`partial` 的方案要看 `meta.skipped`**，跳过的步骤原因要写进方法学段。

## 什么时候不该用这条线

- 探索性分析、还在试方法 → 直接用各能力线的单命令，别一上来就写方案。
- 需要复杂模型/多模态融合 → 走主仓 `medradiomics` / `meddl`，用本库的 `Result` 串起来。
- 方案库 19 条都不匹配 → 用 `compose` 的通用模板自行拼装，或直接调单命令。

## 产出

`runs/<run_id>/` + 方案状态文件 `state.json` + `logs/<step>.log`。
`汇总` 出的 Methods 骨架可直接放进论文方法学段，但**必须人工核对方法名与顺序**。
