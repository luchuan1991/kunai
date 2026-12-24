---
name: clinical-research-literature-search
description: 检索式构建 → 纳排标准 → 文献筛选 → PDF 获取。触发词：文献检索、检索式、纳排标准、系统检索、PubMed。
category: workbench
stage: 3
metadata:
  workbench-title: 文献检索
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-research-literature-search

## 阶段定位

第 3 阶段「文献检索」。kunai 临床研究全流程工作台。

## 工作流程

1. 确定检索数据库与检索式（检索式/）
2. 导出题录（records/）
3. 按纳排标准筛选（screening/）
4. 下载全文（pdf_download/）+ 维护 PDF 获取清单.csv
5. 产出《文献检索交接.md》

## 产出

文献检索交接.md：数据库 / 检索式 / 命中数 / 纳排标准 / 最终纳入清单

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

所有引用必须真实可查（PMID/DOI），禁止凭记忆编造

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

> 用「clinical-research-literature-search」检索式构建 → 纳排标准 → 文献筛选 → PDF 获取。触发词：文献检索、检索式、纳排标准…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
