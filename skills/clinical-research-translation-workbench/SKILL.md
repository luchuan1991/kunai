---
name: clinical-research-translation-workbench
description: 后续研究 → 临床实施 → 知识产权。触发词：研究转化、产品化、专利、SaMD、临床实施。
category: workbench
stage: 13
metadata:
  workbench-title: 研究转化
disable-model-invocation: false
version: 1.0.0
agent_created: true
---

# clinical-research-translation-workbench

## 阶段定位

第 13 阶段「研究转化」。kunai 临床研究全流程工作台。

## 工作流程

1. 后续研究规划（02_后续研究/）
2. 临床实施路径（03_临床实施/）
3. 管理与患者材料（04_管理与患者材料/）
4. 合作与传播（05_合作与传播/）
5. 知识产权（06_知识产权/）→ 产出《研究转化交接.md》

## 产出

研究转化交接.md：后续研究 / 临床实施 / 知识产权

## 关联 kunai 资源

- 核心库：（无直接包依赖）
- 方案：sol81 产品化变现、sol78 专利框架、sol73 AI SaMD 注册

## 红线

临床实施须走医疗器械软件属性评估 + 伦理审批

## 依赖
依赖: medstat / medml / medradiomics

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

