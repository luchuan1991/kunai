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

- 核心库：`kunai_std`（影像与数据处理走 `kunai-std radiomics`；旧版写 medtools，其功能已迁入 `kunai_std.radiomics.tools`）
- 方案：现行方案库为 19 条**英文命名**（`kunai-std solutions library`），
  `rad_clinical_binary` / `tabular_clinical` / `mechanism_plus` / `longitudinal_exposure` 等，
  覆盖度 full 10 / partial 6 / blocked 3。旧版写的 sol 编号体系**已不存在**
  （42 条原始方案按研究设计去重合并后改用 Zkey 英文命名）。

## 红线

真实患者数据须去标识化 + 院内网关 + 伦理审查，禁止外传

## 依赖

`kunai_std`（`pip install -e .`）。核心只依赖 numpy / pandas / scipy，
统计与影像组学方法均为自实现，不依赖 statsmodels / lifelines / SimpleITK
（内置特征引擎覆盖 firstorder/shape/glcm 共 59 维；论文级全量特征才需装 pyradiomics）。

> 旧版写「依赖 medstat / medml / medradiomics」——这些包仍在 `packages/` 下，
> 但核心方法已迁移进 kunai_std，且带重依赖链。新工作直接用 `kunai-std`。

## 输入
输入: 临床数据（Excel / CSV / 影像）

## 输出
输出: 分析结果表 + 图 + 报告

## 错误处理
错误处理: 数据缺失或格式错误时提示补全

## 示例

在对话里直接说明目标即可调用，例如：

> 用「clinical-research-implementation-workbench」启动合规 → 执行监测 → 数据管理 → 数据冻结。触发词：研究实施、数据管理、质控、数据冻…。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
