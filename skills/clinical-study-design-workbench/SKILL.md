---
name: clinical-study-design-workbench
description: 研究类型 → 样本量 → 统计分析计划草案 → CRF。触发词：研究设计、样本量、统计分析计划、CRF、纳排标准。
category: workbench
stage: 5
metadata:
  workbench-title: 临床研究设计
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-study-design-workbench

## 阶段定位

第 5 阶段「临床研究设计」。kunai 临床研究全流程工作台。

## 工作流程

1. 写研究方案概要（研究方案概要.md）
2. 样本量假设与计算记录（样本量假设与计算记录.md）
3. 统计分析计划草案（统计分析计划草案.md）
4. 变量与数据字典草案（变量与数据字典草案.csv）
5. CRF 草案（CRF草案/）→ 产出《研究设计交接.md》

## 产出

研究设计交接.md：研究类型 / 目标人群 / 纳排标准 / 终点 / 样本量及依据 / SAP 草案

## 关联 kunai 资源

- 核心库：medstat
- 方案：sol62 中医 RCT 设计、sol60 量表信效度

## 红线

样本量计算须有明确依据，设计须经生物统计师确认

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

