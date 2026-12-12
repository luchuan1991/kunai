---
name: medical-research-data-cleaning
description: 五层质控 → 缺失值 → 异常值 → 长宽转换。触发词：数据清洗、质控、缺失值、异常值、数据预处理。
category: workbench
stage: 9
metadata:
  workbench-title: 医学研究数据清洗
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# medical-research-data-cleaning

## 阶段定位

第 9 阶段「医学研究数据清洗」。kunai 临床研究全流程工作台。

## 工作流程

1. 五层质控（完整性/唯一性/一致性/有效性/时效性）
2. 缺失值三策略（删除/插补/标记）
3. 异常值 IQR / Winsorize
4. 长宽转换 + 变量字典对齐
5. 产出清洗后数据 + 质控报告

## 产出

清洗后数据 + 质控报告（质控规则 / 缺失统计 / 异常处理记录）

## 关联 kunai 资源

- 核心库：medtools
- 方案：sol58 临床数据清洗质控

## 红线

清洗规则须留痕可复现，不得静默删除关键变量

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

