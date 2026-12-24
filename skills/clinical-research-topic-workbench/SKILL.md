---
name: clinical-research-topic-workbench
description: 数据可用性审计 → 研究假设 → 候选方案筛选 → 最终题目。触发词：选题、研究题目、研究假设、效应量、可行性。
category: workbench
stage: 2
metadata:
  workbench-title: 临床研究选题
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-research-topic-workbench

## 阶段定位

第 2 阶段「临床研究选题」。kunai 临床研究全流程工作台。

## 工作流程

1. 审计数据可用性（01_数据可用性审计/）
2. 核验科学问题（02_科学问题核验/）
3. 明确研究假设与目标效应量（03_研究假设与目标效应/）
4. 候选方案生成与筛选（04_候选方案与筛选/）
5. 定最终题目 + 检索概念块（05_最终题目与检索概念块.md）

## 产出

研究选题交接.md：最终题目 / 研究假设 / 目标效应量 / 数据可用性结论 / 检索概念块

## 关联 kunai 资源

- 核心库：（无直接包依赖）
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

选题需可验证、可转化，拒绝空泛大而全命名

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

> 用「clinical-research-topic-workbench」数据可用性审计 → 研究假设 → 候选方案筛选 → 最终题目。触发词：选题、研究题目、研究假…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
