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
- 方案：sol86 协作协议与标书七段

## 红线

标书须过八维审视框架逐条自检

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

