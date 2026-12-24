---
name: clinical-research-manuscript-writing
description: 结构化写作 → 循证引用 → 投稿 → Point-by-point 返修。触发词：论文写作、投稿、返修、审稿回复、润色。
category: workbench
stage: 11
metadata:
  workbench-title: 论文写作与投稿返修
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-research-manuscript-writing

## 阶段定位

第 11 阶段「论文写作与投稿返修」。kunai 临床研究全流程工作台。

## 工作流程

1. 结构化写作（Abstract 四段式 / Introduction 漏斗式 / Methods 可复现 / Results 数据驱动 / Discussion 三角论证）
2. 循证引用（所有引用绑定 PMID/DOI）
3. 投稿（期刊选择 + 投稿信）
4. 返修（Point-by-point 回复）→ 交接

## 产出

论文写作交接.md / 投稿返修交接.md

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

引用须真实可查；去 AI 痕迹（humanizer）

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

> 用「clinical-research-manuscript-writing」结构化写作 → 循证引用 → 投稿 → Point-by-point 返修。触发词：论文写作…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
