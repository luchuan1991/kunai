---
name: clinical-research-implementation-workbench
description: 启动合规 → 执行监测 → 数据管理 → 数据冻结。触发词：研究实施、数据管理、质控、数据冻结、监查。
category: workbench
stage: 8
metadata:
  workbench-title: 合规启动与研究实施
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-research-implementation-workbench

## 阶段定位

第 8 阶段「合规启动与研究实施」。kunai 临床研究全流程工作台。

## 工作流程

1. 启动合规检查（01_启动合规/）
2. 研究启动（02_研究启动/）
3. 执行监测 + 驾驶舱（00_研究实施驾驶舱.html 03_执行监测/）
4. 数据管理 + 质控（04_数据管理/）
5. 数据冻结（05_数据冻结/）→ 产出《研究实施总交接.md》

## 产出

研究实施总交接.md + 研究实施驾驶舱.html

## 关联 kunai 资源

- 核心库：medtools
- 方案：sol58 临床数据清洗质控、sol61 数据集建设

## 红线

真实患者数据须去标识化 + 院内网关 + 伦理审查，禁止外传

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

