---
name: clinical-grant-application-workbench
description: 立项依据 → 研究内容 → 技术路线 → 标书整合。触发词：课题申请、标书、立项依据、研究内容、技术路线。
category: workbench
stage: 6
metadata:
  workbench-title: 课题申请
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-grant-application-workbench

## 阶段定位

第 6 阶段「课题申请」。kunai 临床研究全流程工作台。

## 工作流程

1. 立项依据（临床痛点 → 科学问题 → 现有方法局限 → 本项目创新）
2. 研究内容（临床问题 → 数据 → 算法 → 应用闭环）
3. 技术路线图 + 关键里程碑与风险预案
4. 整合为课题申请书（课题申请书_整合稿.md）
5. 产出《课题申请交接.md》

## 产出

课题申请交接.md + 课题申请书_整合稿.md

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

标书须过八维审视框架逐条自检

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

> 用「clinical-grant-application-workbench」立项依据 → 研究内容 → 技术路线 → 标书整合。触发词：课题申请、标书、立项依据、研究内…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
