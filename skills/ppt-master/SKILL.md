---
name: ppt-master
description: 叙事五幕剧 → 可视化 → 汇报材料。触发词：学术汇报、PPT、幻灯片、海报、讲座。
category: workbench
stage: 12
metadata:
  workbench-title: 学术汇报
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# ppt-master

## 阶段定位

第 12 阶段「学术汇报」。kunai 临床研究全流程工作台。

## 工作流程

1. 叙事结构（五幕剧 + 认知阶梯）
2. 可视化（Nature 风格配色 + 数据墨水比）
3. 汇报材料制作（PPT / 海报）
4. 产出《学术汇报交接.md》

## 产出

学术汇报交接.md + 汇报材料

## 关联 kunai 资源

- 核心库：（无直接包依赖）
- 方案：现行方案库为 19 条**英文命名**（`kunai-std solutions library`），
  `rad_clinical_binary` / `tabular_clinical` / `mechanism_plus` / `longitudinal_exposure` 等，
  覆盖度 full 10 / partial 6 / blocked 3。旧版写的 sol 编号体系**已不存在**
  （42 条原始方案按研究设计去重合并后改用 Zkey 英文命名）。

## 红线

图表配色遵循科研规范，避免误导性可视化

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

> 用「ppt-master」叙事五幕剧 → 可视化 → 汇报材料。触发词：学术汇报、PPT、幻灯片、海报、讲座。。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
