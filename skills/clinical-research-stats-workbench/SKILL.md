---
name: clinical-research-stats-workbench
description: 分析代码 → Notebook → 结果表 → 图形。触发词：统计分析、结果表、KM 曲线、森林图、回归、生存分析。
category: workbench
stage: 10
metadata:
  workbench-title: 统计分析
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-research-stats-workbench

## 阶段定位

第 10 阶段「统计分析」。kunai 临床研究全流程工作台。

## 工作流程

1. 确定统计方法与 SAP 对齐（03_分析代码/）
2. Notebook 分析（04_Notebook/）
3. 结果表（05_结果表/）
4. 图形（06_图形/）→ 产出《统计分析交接.md》

## 产出

统计分析交接.md：分析代码路径 / 关键结果表图 / 与 SAP 差异 / 敏感性分析结论

## 关联 kunai 资源

- 核心库：medstat、medml、medcausal、medbio
- 方案：sol1 传统组学、sol14 生存分析、sol11 组学+DL 融合（sol1~sol39 全覆盖）

## 红线

深度学习方案走 2 号机 GPU；结果须由统计师复核

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

