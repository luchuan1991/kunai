---
name: clinical-study-protocol-workbench
description: 正式 Protocol → CRF → SAP → 伦理注册。触发词：Protocol、研究方案、CRF、数据字典、伦理注册、访视时间表。
category: workbench
stage: 7
metadata:
  workbench-title: 研究方案与启动材料
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-study-protocol-workbench

## 阶段定位

第 7 阶段「研究方案与启动材料」。kunai 临床研究全流程工作台。

## 工作流程

1. 方案摘要 + 正式 Protocol（01_方案摘要.md 02_正式Protocol.md）
2. 访视与测量时间表（03_访视与测量时间表.md）
3. CRF 与数据字典（04_CRF与数据字典/）
4. 统计分析计划 + 数据管理质控（05/06）
5. 安全监测 + 伦理注册 + Protocol 文章（07/08/09）→ 交接

## 产出

研究方案与启动材料交接.md + 正式 Protocol + CRF + SAP + 伦理注册材料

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

涉及真实患者数据须先过伦理审查（IRB）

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

> 用「clinical-study-protocol-workbench」正式 Protocol → CRF → SAP → 伦理注册。触发词：Protocol、研究…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
