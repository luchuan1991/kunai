# 文档地图

**唯一入口**。全部文档按用途归入六个类目，位置即类目，找文档先看目录名。

> 站点首页是 [`index.md`](index.md)，也是 mkdocs 的封面页。

## 六类分工

| 类目 | 目录 | 回答什么问题 | 什么时候看 |
|---|---|---|---|
| **上手** | [`user/`](user/index.md) | 怎么装、怎么跑、怎么学 | 第一次接触、教学备课 |
| **架构** | [`arch/`](arch/index.md) | 代码为什么这样分层、模块边界在哪 | 改代码前、接手维护 |
| **方法学** | [`methods/`](methods/index.md) | 这个临床问题该用什么分析、怎么写进 Methods | 设计课题、写论文 |
| **验收** | [`acceptance/`](acceptance/index.md) | 哪些能力已验证、验证到什么程度 | 交付前、投标与申报 |
| **运维** | [`ops/`](ops/index.md) | 怎么部署、怎么排障、算力怎么接 | 装机器、上线、故障 |
| **交付** | [`delivery/`](delivery/index.md) | 对外交付物：方案、报告、论文复现 | 给甲方/评审/期刊 |

## 上手 `user/`

| 文档 | 什么时候看 |
|---|---|
| [`../README.md`](../README.md) | 第一次接触：装什么、怎么跑（30 秒上手） |
| [`user/quickstart.md`](user/quickstart.md) | 直接跑一个例子 |
| [`user/courses.md`](user/courses.md) | 课程体系与配套数据集 |
| [`../医生快速上手卡.md`](../医生快速上手卡.md) | 一页纸速查，适合打印贴在工位 |

## 架构 `arch/`

| 文档 | 内容 |
|---|---|
| [`../ARCHITECTURE.md`](../ARCHITECTURE.md) | 分层、三条不变量、数据流、安全边界 |
| [`arch/modules.md`](arch/modules.md) | 各算法包的职责与依赖 |
| [`arch/中医药统一支撑能力.md`](arch/中医药统一支撑能力.md) | 八域 × 37 场景、模型槽位、数据治理、成果论文链路 |
| [`arch/科研工作台-数据到论文.md`](arch/科研工作台-数据到论文.md) | 首页工作流：数据画像 → 双链路推荐 → 思维链路 |
| [`arch/血液透析知识增强.md`](arch/血液透析知识增强.md) | 透析知识库：本体、数据要求、权限、异常、选题到初稿 |
| [`arch/skills.md`](arch/skills.md) | Skill 定义与调用方式 |
| [`arch/CLINICAL_PLATFORM.md`](arch/CLINICAL_PLATFORM.md) | 平台形态与功能边界 |
| [`arch/数据接入与模块衔接规范.md`](arch/数据接入与模块衔接规范.md) | 数据放哪、模块怎么串 |
| [`arch/影像组学平台组件与方案安排.md`](arch/影像组学平台组件与方案安排.md) | 影像组学组件拆分 |
| [`arch/前后端分离与代码保护方案.md`](arch/前后端分离与代码保护方案.md) | 本地后端 + 瘦前端；四层保护 |
| [`arch/重构说明.md`](arch/重构说明.md) | 2026-11 重构的取舍与结果 |
| [`arch/MIGRATION_FROM_KUNAI.md`](arch/MIGRATION_FROM_KUNAI.md) | 从旧仓迁移的对照表 |
| [`arch/refactor/`](arch/refactor/01-PRD-临床AI平台.md) | PRD 与分阶段实施方案 |
| [`arch/modules/`](arch/modules/) | 各模块的 PRD / ARCH / DELIVERY 三件套与架构图源码 |

## 方法学 `methods/`

| 文档 | 内容 |
|---|---|
| [`methods/医学AI通用技术资产库.md`](methods/医学AI通用技术资产库.md) | 方法目录（sol1–46），扩模块先看这里 |
| [`methods/论文类型与功能清单.md`](methods/论文类型与功能清单.md) | 什么设计需要哪些分析 |
| [`methods/solutions.md`](methods/solutions.md) | 40+ 条研究方案清单 |
| [`methods/证候无金标测量.md`](methods/证候无金标测量.md) | 无金标下的证候测量：一致性四指标、潜类别、错分校正 |
| [`methods/临床研究全流程工作台.md`](methods/临床研究全流程工作台.md) | 从选题到投稿的全链路 SOP |
| [`methods/循证写作防幻觉技术指南.md`](methods/循证写作防幻觉技术指南.md) | LLM 写医学内容的约束与人工终审 |
| [`methods/paper_kunai_tool_framework.md`](methods/paper_kunai_tool_framework.md) | 工具的方法学表述（可改写进 Methods） |
| [`methods/期刊可视化与结果图规范.md`](methods/期刊可视化与结果图规范.md) | 栏宽、字号、dpi、配色 |
| [`methods/figure工作台_配图方案与ChatGPT提示词.md`](methods/figure工作台_配图方案与ChatGPT提示词.md) | 示意图生成思路 |
| [`methods/图标库_Codex生成规范.md`](methods/图标库_Codex生成规范.md) | 图标生成与命名 |
| [`methods/methodology/`](methods/methodology/index.md) | 专题模板：选题八维、专利交底、审稿回复、报告规范、合作协议 |

## 验收 `acceptance/`

| 文档 | 内容 |
|---|---|
| [`acceptance/科研平台验收总览_20261127.md`](acceptance/科研平台验收总览_20261127.md) | 验收结论（总） |
| [`acceptance/科研工具全量验收_20261127.md`](acceptance/科研工具全量验收_20261127.md) | 工具逐项验收 |
| [`acceptance/科研工具真实数据复核_20261127.md`](acceptance/科研工具真实数据复核_20261127.md) | 真实数据复核 |
| [`acceptance/R引擎启用验收_20261127.md`](acceptance/R引擎启用验收_20261127.md) | R 侧引擎验收 |
| [`acceptance/assets/`](acceptance/assets/) | 验收证据：审计日志、数字核对表、界面截图 |

## 运维 `ops/`

| 文档 | 内容 |
|---|---|
| [`ops/维护说明.md`](ops/维护说明.md) | 接手维护：改哪里、别踩什么 |
| [`ops/deploy_remote_gpu.md`](ops/deploy_remote_gpu.md) | 远端 GPU 部署（含权重传输） |
| [`ops/NPU_Linux复现手册.md`](ops/NPU_Linux复现手册.md) | 华为昇腾 NPU 部署 |
| [`ops/算力转售与云端代理规划.md`](ops/算力转售与云端代理规划.md) | 算力商业模式与平台 API 调研 |

## 交付 `delivery/`

| 目录 | 内容 |
|---|---|
| [`delivery/deliverables/`](delivery/deliverables/) | 实施方案、实施报告、产品策略、模块交付记录 |
| [`delivery/papers/`](delivery/papers/) | 论文复现材料 |

---

找不到？按下面的方式定位：

```bash
rg "关键词" docs/ -l                       # 全文检索
rg -l "关键词" docs/methods/                # 只在方法学里找
```

类目归属有疑问时，看该目录下的 `index.md`——它写明了这个类目的收录标准。
