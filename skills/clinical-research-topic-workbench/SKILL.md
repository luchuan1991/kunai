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
- 方案：sol57 科研选题量化评分

## 红线

选题需可验证、可转化，拒绝空泛大而全命名

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

