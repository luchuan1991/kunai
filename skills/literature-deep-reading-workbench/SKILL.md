---
name: literature-deep-reading-workbench
description: 单篇精读 → 跨文献综合 → 写作素材库 → 专题交接。触发词：文献精读、知识库、写作素材、证据综合。
category: workbench
stage: 4
metadata:
  workbench-title: 文献精读与知识库
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# literature-deep-reading-workbench

## 阶段定位

第 4 阶段「文献精读与知识库」。kunai 临床研究全流程工作台。

## 工作流程

1. 建立知识库首页与来源清单（00_知识库首页.md / 00_来源清单.md）
2. 全文索引 + 单篇精读（01_全文索引/ 02_单篇精读/）
3. 跨文献综合 + 写作素材库（03_跨文献综合/ 04_写作素材库/）
4. LLM-Wiki 沉淀可复用知识（05_LLM-Wiki/）
5. 产出 9 份专题交接 +《文献精读总交接.md》

## 产出

文献精读总交接.md + 专题交接×9（研究背景/证据空白/机制假设/人群/变量/统计样本量/实施伦理/讨论素材/引用索引）

## 关联 kunai 资源

- 核心库：medllm、medkg
- 方案：sol59 系统评价、sol43 知识图谱

## 红线

区分事实与推断，引用须绑定来源

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

