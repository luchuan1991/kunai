---
name: clinical-evidence-question-workbench
description: 把临床痛点转化为一句话科学问题，梳理现有方法的三条具体局限，明确为什么是现在。触发词：临床问题、科学问题、PICO、立项依据、研究背景。
category: workbench
stage: 1
metadata:
  workbench-title: 临床问题循证
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-evidence-question-workbench

## 阶段定位

第 1 阶段「临床问题循证」。kunai 临床研究全流程工作台。

## 工作流程

1. 描述临床场景与真实痛点（一句话 + 一段背景）
2. 整合现有知识：指南、综述、机制（01_整合知识/）
3. 检索并精读支撑原始文献（02_原始文献/）
4. 凝练科学问题 + PICO（03_科学问题/）
5. 产出《临床问题交接.md》

## 产出

临床问题交接.md：临床场景一句话 / 科学问题 / 现有方法三条局限 / 为什么是现在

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

临床问题必须由临床医生最终确认，AI 只做辅助凝练；涉及患者信息须去标识化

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

> 用「clinical-evidence-question-workbench」把临床痛点转化为一句话科学问题，梳理现有方法的三条具体局限，明确为什么是现在。触发词：临床问…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
