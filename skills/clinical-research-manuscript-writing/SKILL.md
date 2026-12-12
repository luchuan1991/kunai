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
- 方案：sol79 论文写作与同行评审、sol83 学术出版规范

## 红线

引用须真实可查；去 AI 痕迹（humanizer）

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

