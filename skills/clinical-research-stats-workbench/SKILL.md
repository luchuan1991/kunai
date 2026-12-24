---
name: clinical-research-stats-workbench
description: 分析代码 → Notebook → 结果表 → 图形。触发词：统计分析、结果表、KM 曲线、森林图、回归、生存分析。
category: workbench
stage: 10
metadata:
  workbench-title: 统计分析
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-research-stats-workbench

## 阶段定位

第 10 阶段「统计分析」。kunai 临床研究全流程工作台。

## 工作流程

1. 确定统计方法与 SAP 对齐（03_分析代码/）
2. Notebook 分析（04_Notebook/）
3. 结果表（05_结果表/）
4. 图形（06_图形/）→ 产出《统计分析交接.md》

## 产出

统计分析交接.md：分析代码路径 / 关键结果表图 / 与 SAP 差异 / 敏感性分析结论

## 关联 kunai 资源

**先看 `kunai-stats-line` 技能的决策树**——本阶段的方法选型与红线都在那里，
本文件只管流程与交接。

- 核心库：`kunai_std`（`pip install -e .`）的 `stats` 线，106 个命令。
  统一入口 `kunai-std stats <子命令>`，清单见 `kunai-std stats --help`。
- 方案库：`kunai-std solutions library` 列 19 条（`rad_clinical_binary` / `tabular_clinical` /
  `mechanism_plus` / `longitudinal_exposure` 等，英文命名，覆盖度 full 10 / partial 6 / blocked 3）。
- 影像组学走 `kunai-std radiomics`，建模走 `kunai-std ml`，出图走 `kunai-std viz`。

## 红线

深度学习方案走 2 号机 GPU；结果须由统计师复核。

统计方法选择上的红线（PSM 均衡性看 SMD 不看 P、Cox 前必做 PH 假设检验、有竞争事件必须
Fine-Gray、亚组差异看交互 P、预测模型必报校准…）见 `kunai-stats-line`，**不要在本文件重复一套**。

## 依赖

`kunai_std` 核心只依赖 numpy / pandas / scipy，**统计方法是自实现**，
不依赖 statsmodels / lifelines（内网装机常被依赖链卡住）。

> 历史包袱：旧版本写的是「依赖 medstat / medml / medradiomics」。这些包仍在 `packages/` 下，
> 但其核心方法**已迁移进 kunai_std**，且 medstat 依赖 statsmodels + lifelines 重依赖链。
> 新工作不要再按旧依赖装包，直接用 `kunai-std`。

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

## 示例

在对话里直接说明目标即可调用，例如：

> 用「clinical-research-stats-workbench」分析代码 → Notebook → 结果表 → 图形。触发词：统计分析、结果表、KM 曲线、…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
