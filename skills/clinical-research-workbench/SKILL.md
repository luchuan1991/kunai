---
name: clinical-research-workbench
description: 临床研究全流程 13 阶段工作台（临床问题循证→选题→文献检索→精读→设计→课题申请→Protocol→实施→数据清洗→统计→论文→汇报→转化），每阶段产出交接文档并可路由到专项 skill。触发词：临床研究、科研流程、课题设计、标书、Protocol、样本量、统计分析、数据清洗、论文投稿、研究转化。
category: workbench
version: 2.0.0
disable-model-invocation: false
merged_from: clinical-evidence-question-workbench, clinical-research-topic-workbench, clinical-research-literature-search, literature-deep-reading-workbench, clinical-study-design-workbench, clinical-grant-application-workbench, clinical-study-protocol-workbench, clinical-research-implementation-workbench, medical-research-data-cleaning, clinical-research-stats-workbench, clinical-research-manuscript-writing, clinical-research-translation-workbench
merged_at: 2026-11-23
---

# clinical-research-workbench — 临床研究全流程工作台

原 13 个 `clinical-*-workbench` 阶段 skill 已合并为本入口。**先定位阶段，再按该阶段的工作流程与产出物推进**，需要专项能力时路由到对应 skill，避免重复造流程。

## 阶段总览

| # | 阶段 | 交付交接文档 | 专项 skill |
|---|------|--------------|-----------|
| 1 | 临床问题循证 | 临床问题交接.md | — |
| 2 | 研究选题 | 研究选题交接.md | — |
| 3 | 文献检索 | 文献检索交接.md | `literature-search` |
| 4 | 文献精读与知识库 | 文献精读总交接.md + 专题交接×9 | `paper-reading` |
| 5 | 研究设计 | 研究设计交接.md | — |
| 6 | 课题申请 | 课题申请交接.md + 课题申请书_整合稿.md | `research-grants` |
| 7 | 研究方案与启动材料 | 研究方案与启动材料交接.md | — |
| 8 | 合规启动与实施 | 研究实施总交接.md + 驾驶舱.html | — |
| 9 | 医学研究数据清洗 | 清洗后数据 + 质控报告 | — |
| 10 | 统计分析 | 统计分析交接.md | `statistical-review` |
| 11 | 论文写作与投稿返修 | 论文写作/投稿返修交接.md | `scientific-writing`、`reference-verifier`、`humanizer` |
| 12 | 学术汇报 | 学术汇报交接.md + 汇报材料 | `scientific-slides`、`scientific-plotting` |
| 13 | 研究转化 | 研究转化交接.md | —（转化路径由本阶段 SOP 承载） |

**交接机制**：每阶段结束必须落盘一份《XX交接.md》，写清「已确定 / 待确认 / 下一步输入」，下一阶段只读交接文档即可启动，不追忆全部过程。

---

## 阶段 1 临床问题循证

1. 描述临床场景与真实痛点（一句话 + 一段背景）
2. 整合现有知识：指南、综述、机制（`01_整合知识/`）
3. 检索并精读支撑原始文献（`02_原始文献/`）
4. 凝练科学问题 + PICO（`03_科学问题/`）
5. 产出《临床问题交接.md》

**产出**：临床场景一句话 / 科学问题 / 现有方法三条局限 / 为什么是现在。
**红线**：临床问题必须由临床医生最终确认，AI 只做辅助凝练；涉及患者信息须去标识化。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：`kunai-std`（本阶段主要是文献与选题，不跑统计）。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）
八维科研审视、选题量化评分是本工作台的方法论步骤，由模型按本文件执行，**不依赖某个 sol 编号**
（旧版写的 sol87 / sol57 在现行方案库里已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`）。

## 阶段 2 研究选题

1. 审计数据可用性（`01_数据可用性审计/`）
2. 核验科学问题（`02_科学问题核验/`）
3. 明确研究假设与目标效应量（`03_研究假设与目标效应/`）
4. 候选方案生成与筛选（`04_候选方案与筛选/`）
5. 定最终题目 + 检索概念块（`05_最终题目与检索概念块.md`）

**产出**：最终题目 / 研究假设 / 目标效应量 / 数据可用性结论 / 检索概念块。
**红线**：选题需可验证、可转化，拒绝空泛大而全命名。

## 阶段 3 文献检索

1. 确定检索数据库与检索式（`检索式/`）
2. 导出题录（`records/`）
3. 按纳排标准筛选（`screening/`）
4. 下载全文（`pdf_download/`）+ 维护 `PDF获取清单.csv`
5. 产出《文献检索交接.md》

**产出**：数据库 / 检索式 / 命中数 / 纳排标准 / 最终纳入清单。
**红线**：所有引用必须真实可查（PMID/DOI），禁止凭记忆编造。
**工具**：检索式、MeSH、批量下载、BibTeX 走 `literature-search`。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：系统评价 PICOS、文献计量。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

## 阶段 4 文献精读与知识库

1. 建立知识库首页与来源清单（`00_知识库首页.md` / `00_来源清单.md`）
2. 全文索引 + 单篇精读（`01_全文索引/`、`02_单篇精读/`）
3. 跨文献综合 + 写作素材库（`03_跨文献综合/`、`04_写作素材库/`）
4. LLM-Wiki 沉淀可复用知识（`05_LLM-Wiki/`）
5. 产出 9 份专题交接 +《文献精读总交接.md》

**产出**：专题交接×9（研究背景 / 证据空白 / 机制假设 / 人群 / 变量 / 统计样本量 / 实施伦理 / 讨论素材 / 引用索引）。
**红线**：区分事实与推断，引用须绑定来源。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：medllm、medkg；系统评价、知识图谱。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

## 阶段 5 研究设计

1. 研究方案概要（`研究方案概要.md`）
2. 样本量假设与计算记录（`样本量假设与计算记录.md`）
3. 统计分析计划草案（`统计分析计划草案.md`）
4. 变量与数据字典草案（`变量与数据字典草案.csv`）
5. CRF 草案（`CRF草案/`）→《研究设计交接.md》

**产出**：研究类型 / 目标人群 / 纳排标准 / 终点 / 样本量及依据 / SAP 草案。
**红线**：样本量计算须有明确依据，设计须经生物统计师确认。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：中医 RCT 设计、量表信效度。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

## 阶段 6 课题申请

1. 立项依据（临床痛点 → 科学问题 → 现有方法局限 → 本项目创新）
2. 研究内容（临床问题 → 数据 → 算法 → 应用闭环）
3. 技术路线图 + 关键里程碑与风险预案
4. 整合为课题申请书（`课题申请书_整合稿.md`）
5. 产出《课题申请交接.md》

**红线**：标书须过八维审视框架逐条自检（科学问题 / 方法必要性 / 数据可行性 / 概念映射 / 技术创新 / 对照验证 / 临床价值 / 积累量化）。
**工具**：完整写作流程与模板走 `research-grants`；标书七段结构按本文件与 `research-grants` 执行。
（旧版写的「kunai sol86 协作协议与标书七段」中的 sol 编号体系已不存在——方案库现为 19 条英文命名，
见 `kunai-std solutions library`；标书写作是方法论步骤，不对应某条可执行方案。）

## 阶段 7 研究方案与启动材料

1. 方案摘要 + 正式 Protocol（`01_方案摘要.md`、`02_正式Protocol.md`）
2. 访视与测量时间表（`03_访视与测量时间表.md`）
3. CRF 与数据字典（`04_CRF与数据字典/`）
4. 统计分析计划 + 数据管理质控（`05/06`）
5. 安全监测 + 伦理注册 + Protocol 文章（`07/08/09`）→ 交接

**产出**：正式 Protocol + CRF + SAP + 伦理注册材料。
**红线**：涉及真实患者数据须先过伦理审查（IRB）。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：报告规范核对器、AI SaMD 注册路径。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

## 阶段 8 合规启动与实施

1. 启动合规检查（`01_启动合规/`）
2. 研究启动（`02_研究启动/`）
3. 执行监测 + 驾驶舱（`00_研究实施驾驶舱.html`、`03_执行监测/`）
4. 数据管理 + 质控（`04_数据管理/`）
5. 数据冻结（`05_数据冻结/`）→《研究实施总交接.md》

**红线**：真实患者数据须去标识化 + 院内网关 + 伦理审查，禁止外传。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：medtools；临床数据清洗质控、数据集建设。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

## 阶段 9 医学研究数据清洗

1. 五层质控（完整性 / 唯一性 / 一致性 / 有效性 / 时效性）
2. 缺失值三策略（删除 / 插补 / 标记）
3. 异常值 IQR / Winsorize
4. 长宽转换 + 变量字典对齐
5. 产出清洗后数据 + 质控报告

**产出**：质控规则 / 缺失统计 / 异常处理记录 / 变量字典对账。
**红线**：清洗规则须留痕可复现，不得静默删除关键变量。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：medtools；。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

## 阶段 10 统计分析

1. 确定统计方法与 SAP 对齐（`03_分析代码/`）
2. Notebook 分析（`04_Notebook/`）
3. 结果表（`05_结果表/`）
4. 图形（`06_图形/`）→《统计分析交接.md》

**产出**：分析代码路径 / 关键结果表图 / 与 SAP 差异 / 敏感性分析结论。
**红线**：深度学习方案走 2 号机 GPU；结果须由统计师复核。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：`kunai-std` 的 `stats` / `ml` / `causal` / `omics` 线。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）
统计方法选型先看 `kunai-stats-line` 技能，影像组学看 `kunai-radiomics-line`，建模看 `kunai-ml-line`。
方案走 `kunai-std solutions library`（19 条：`tabular_clinical` / `rad_survival` / `mechanism_plus` 等）。
**审查**：p 值、样本量、多重比较的统计报告审查走 `statistical-review`；出图走 `scientific-plotting` / `fig4sci`。

## 阶段 11 论文写作与投稿返修

1. 结构化写作（Abstract 四段式 / Introduction 漏斗式 / Methods 可复现 / Results 数据驱动 / Discussion 三角论证）
2. 循证引用（所有引用绑定 PMID/DOI）
3. 投稿（期刊选择 + 投稿信）
4. 返修（Point-by-point 回复）→ 交接

**红线**：引用须真实可查；成稿须去 AI 痕迹。
**工具**：写作 `scientific-writing`；引用核查 `reference-verifier`；去痕迹 `humanizer`；审稿预演 `paper-reviewer`；回复审稿人 `reviewer-response`。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：论文写作与同行评审、学术出版规范。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

## 阶段 12 学术汇报

1. 叙事结构（五幕剧 + 认知阶梯）
2. 可视化（Nature 风格配色 + 数据墨水比）
3. 汇报材料制作（PPT / 海报）
4. 产出《学术汇报交接.md》

**红线**：图表配色遵循科研规范，避免误导性可视化。
**工具**：`scientific-slides`（PPT）、`scientific-plotting`（图）、`fig4sci`（出版级图）。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：科普讲座叙事、Nature 风格可视化。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

## 阶段 13 研究转化

1. 后续研究规划（`02_后续研究/`）
2. 临床实施路径（`03_临床实施/`）
3. 管理与患者材料（`04_管理与患者材料/`）
4. 合作与传播（`05_合作与传播/`）
5. 知识产权（`06_知识产权/`）→《研究转化交接.md》

**红线**：临床实施须走医疗器械软件属性评估 + 伦理审批。
**kunai 资源**：本阶段不跑统计/建模，属方法论步骤，由模型按本文件执行。涉及的工具：产品化变现、专利框架、AI SaMD 注册。。（旧版写的 sol 编号体系已不存在——方案库现为 19 条英文命名，见 `kunai-std solutions library`。）

---

## 依赖与输入输出

- **依赖**：`kunai_std`（`pip install -e .`）。核心只依赖 numpy / pandas / scipy，
  统计方法是自实现，不依赖 statsmodels / lifelines。阶段 9~10 的影像处理走 `kunai-std radiomics`。
  > 旧版写「依赖 medstat / medml / medradiomics / medtools」——这些包仍在 `packages/` 下，
  > 但核心方法已迁移进 kunai_std，且 medstat 带 statsmodels + lifelines 重依赖链。新工作直接用 `kunai-std`。
- **输入**：临床数据（Excel / CSV / 影像）、研究主题、已有文献
- **输出**：各阶段交接文档 + 分析结果表 + 图 + 报告
- **错误处理**：数据缺失或格式错误时提示补全，不得凭空填补；阶段产出缺交接口时不进入下一阶段

## 全局红线

1. 涉及真实患者数据：去标识化 + 院内网关 + IRB，禁止外传或写入示例代码。
2. 统计与临床结论须由临床医生/统计师终审，AI 只做辅助。
3. 引用必须真实可查（PMID/DOI），不确定的标注「待验证」。
