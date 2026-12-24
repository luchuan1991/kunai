---
name: literature-deep-reading-workbench
description: 单篇精读 → 跨文献综合 → 写作素材库 → 专题交接。触发词：文献精读、知识库、写作素材、证据综合。
category: workbench
stage: 4
metadata:
  workbench-title: 文献精读与知识库
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# literature-deep-reading-workbench

## 阶段定位

第 4 阶段「文献精读与知识库」。kunai 临床研究全流程工作台。

## 工作流程

1. 建立知识库首页与来源清单（00_知识库首页.md / 00_来源清单.md）
2. 全文索引 + 单篇精读（01_全文索引/ 02_单篇精读/）
3. 跨文献综合 + 写作素材库（03_跨文献综合/ 04_写作素材库/）
4. LLM-Wiki 沉淀可复用知识（05_LLM-Wiki/）
5. 产出 9 份专题交接 +《文献精读总交接.md》

## 产出

文献精读总交接.md + 专题交接×9（研究背景/证据空白/机制假设/人群/变量/统计样本量/实施伦理/讨论素材/引用索引）

## 关联 kunai 资源

- 核心库：`kunai_std` 的 `llm` / `kg` 线（`kunai-std llm ask|rag|guard`、`kunai-std kg build|query|answer|cypher`；选型见 `kunai-llm-line` / `kunai-kg-line` 技能）
- 方案：现行方案库为 19 条**英文命名**（`kunai-std solutions library`），
  `rad_clinical_binary` / `tabular_clinical` / `mechanism_plus` / `longitudinal_exposure` 等，
  覆盖度 full 10 / partial 6 / blocked 3。旧版写的 sol 编号体系**已不存在**
  （42 条原始方案按研究设计去重合并后改用 Zkey 英文命名）。
  `rad_clinical_binary` / `tabular_clinical` / `mechanism_plus` / `longitudinal_exposure` 等，
  覆盖度 full 10 / partial 6 / blocked 3。旧版写的 sol 编号体系**已不存在**
  （42 条原始方案按研究设计去重合并后改用 Zkey 英文命名）。
  `rad_clinical_binary` / `tabular_clinical` / `mechanism_plus` / `longitudinal_exposure` 等，
  覆盖度 full 10 / partial 6 / blocked 3。旧版写的 sol 编号体系**已不存在**
  （42 条原始方案按研究设计去重合并后改用 Zkey 英文命名）。

## 红线

区分事实与推断，引用须绑定来源

## 依赖
依赖: `kunai_std`（`pip install -e .`）。核心只依赖 numpy / pandas / scipy，
统计与影像方法均为自实现，不依赖 statsmodels / lifelines / SimpleITK。
（旧版写「medstat / medml / medradiomics」——这些包仍在 `packages/` 下，
但核心方法已迁移进 kunai_std，且带重依赖链。新工作直接用 `kunai-std`。）

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

## 示例

在对话里直接说明目标即可调用，例如：

> 用「literature-deep-reading-workbench」单篇精读 → 跨文献综合 → 写作素材库 → 专题交接。触发词：文献精读、知识库、写作素材、…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
