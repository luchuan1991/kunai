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

- 核心库：`kunai_std`（`kunai-std stats --help` 列 106 个命令；选型与红线见 `kunai-stats-line` 技能）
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

样本量计算须有明确依据，设计须经生物统计师确认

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

> 用「clinical-study-design-workbench」研究类型 → 样本量 → 统计分析计划草案 → CRF。触发词：研究设计、样本量、统计分析计…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
