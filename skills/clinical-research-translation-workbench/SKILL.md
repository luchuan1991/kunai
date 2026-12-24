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

临床实施须走医疗器械软件属性评估 + 伦理审批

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

> 用「clinical-research-translation-workbench」后续研究 → 临床实施 → 知识产权。触发词：研究转化、产品化、专利、SaMD、临床实施。。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
