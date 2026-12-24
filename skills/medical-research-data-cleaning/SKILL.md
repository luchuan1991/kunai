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

- 核心库：`kunai_std`（影像与数据处理走 `kunai-std radiomics`；旧版写 medtools，其功能已迁入 `kunai_std.radiomics.tools`）
- 方案：现行方案库为 19 条**英文命名**（`kunai-std solutions library`），
  `rad_clinical_binary` / `tabular_clinical` / `mechanism_plus` / `longitudinal_exposure` 等，
  覆盖度 full 10 / partial 6 / blocked 3。旧版写的 sol 编号体系**已不存在**
  （42 条原始方案按研究设计去重合并后改用 Zkey 英文命名）。

## 红线

清洗规则须留痕可复现，不得静默删除关键变量

## 依赖
依赖: `kunai_std`（`pip install -e .`）。核心只依赖 numpy / pandas / scipy。（旧版写 medstat / medml / medradiomics——这些包仍在 `packages/` 下，但核心方法已迁移进 kunai_std，且带重依赖链。新工作直接用 `kunai-std`。）

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

## 示例

在对话里直接说明目标即可调用，例如：

> 用「medical-research-data-cleaning」五层质控 → 缺失值 → 异常值 → 长宽转换。触发词：数据清洗、质控、缺失值、异常值、数据…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
