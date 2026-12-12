# kunai 自有科研 Skill（24 个）

本目录是从本机 WorkBuddy（`~/.workbuddy/skills/`）沉淀进 kunai 平台的**科研 skill**，与 `packages/medllm/skills/` 内置的 264 个开源 skill 并列，构成 kunai「科研 Skill」三层体系中的「平台自有」层。

**2026-11-23 两次收敛**：原 89 个 → 合并同义/相近为 33 个 → 按「**写 SCI + 申报课题**」这条主线裁到 **24 个**。

- 合并：功能重复的按「一个功能一个入口」归并，旧文档保留在各自 `references/legacy/<原名>/OVERVIEW.md`，正文末尾「子能力路由」表登记。
- 裁剪：与 SCI 写作、课题申报、kunai 临床研究平台无直接关系的 9 个已移出（见文末「已移除」），备份在 `_archive/skills_removed_20261123/`。
- 合并前完整快照：`_archive/skills_backup_20261123/`。

## 保留的 24 个（7 类）

| 分类 | skill | 覆盖能力 |
|------|-------|---------|
| **深度研究** | `deep-research` | 立项依据前期的领域扫描：大纲→并行检索→结构化报告（吸收 deep-research-pro、academic-deep-research、academic-research、autoresearch、research-lookup） |
| | `research-ideation` | 选题与假设：头脑风暴→科学问题选择→可检验假设→研究脉络图谱（吸收 scientific-brainstorming、hypothesis-generation、conducting-scientific-research、initialize-atlas-graph） |
| | `research-grants` | **课题申报**：立项依据→研究内容→技术路线→申请书整合 + 八维自检（吸收 nature-proposal-writer、临床课题申请阶段） |
| | `statistics-review` | 统计审查：p 值、样本量、多重比较、效应量（SCI 方法学自查） |
| | `research-core` | 共享核心：术语表、期刊格式、伦理合规、一致性检查脚本（被写作/润色类引用） |
| **文献检索** | `literature-search` | PubMed/MeSH 检索式→纳排筛选→元数据与 PDF 批量下载→BibTeX（吸收 PubMed、pubmed-clinical-search、nature-academic-search、nature-downloader） |
| | `web-search` | 百度/必应/DuckDuckGo/Perplexity 多引擎聚合（补充检索） |
| | `citation-management` | 引文格式化、BibTeX/RIS/EndNote、期刊格式核查（吸收 citation-manager、nature-citation） |
| | `paper-reading` | 单篇精读→论文卡片→跨文献综合→写作素材库（吸收 nature-reader、nature-paper-card、文献精读工作台） |
| **论文写作** | `scientific-writing` | **SCI 正文**：结构规划→分段撰写→定稿，含各章节模板与 Data Availability（吸收 academic-writer、academic-paper-assistant、research-paper-writer、nature-writing、edit-article、nature-data） |
| | `literature-review` | 综述全流程：检索→筛选→综合→成稿（吸收 nature-literature-pipeline） |
| | `paper-polishing` | 语言润色与期刊风格适配 |
| | `humanizer` | 去 AI 痕迹改写（投稿前必过） |
| | `reviewer-response` | 审稿意见逐条回复（Point-by-point / rebuttal） |
| | `venue-templates` | 会议/期刊 LaTeX 投稿模板与格式规范 |
| **循证审稿** | `evidence-based-writing-guard` | 真实数据库检索 + 证据绑定 + 五层防幻觉质检（写综述/引言时防编造引用） |
| | `paper-reviewer` | 六关模拟审稿 + 可发表性评分（吸收 peer-review、nature-reviewer、scholar-evaluation） |
| | `reference-verifier` | PMID/DOI/引用逐项真实性核查 |
| **科研图表** | `fig4sci` | SCI 级出版配图（skill + `packages/fig4sci` 可执行包双形态） |
| | `scientific-plotting` | Matplotlib/Seaborn/Plotly 三栈 + 期刊级配色规范（吸收 scientific-visualization、matplotlib、seaborn、plotly） |
| | `scientific-schematics` | 机制图、流程图、神经网络结构图（吸收 dna-visualization、protein-diagram、neural-net-diagram、infographics） |
| | `scientific-slides` | 汇报/答辩 PPT：五幕剧叙事→可视化→成稿，论文转答辩 PPT（吸收 research-ppt-generator、ppt-master、nature-paper2ppt） |
| **文献解析** | `document-parsing` | PDF/Word/PPT/Excel/图片 OCR/音频 → Markdown（吸收 markitdown-skill、pdf-extract、liteparse、ocr-local） |
| **临床研究工作台** | `clinical-research-workbench` | 13 阶段全流程 SOP（临床问题→选题→文献→精读→设计→课题→Protocol→实施→数据清洗→统计→论文→汇报→转化），合并原 10 个 `clinical-*-workbench` 阶段 stub |

## 已移除（9 个，2026-11-23）

判定标准：不产出 SCI 论文要素、也不服务课题申报与 kunai 临床研究流程。

| 已移除 | 原因 |
|--------|------|
| `ml-paper-writing` | CS 顶会（NeurIPS/ICML）写作套路，与医学期刊 IMRaD 规范不同 |
| `paper-2-web` | 论文转网页，属科普传播 |
| `paper-to-patent` | 专利撰写，非论文/标书环节 |
| `hugging-face-paper-publisher` | HF 模型卡片与论文发布，模型工程向 |
| `academic-posters` | 会议海报排版（latex-posters + pptx-posters），非论文/标书 |
| `market-research-reports` | 市场/行业研究报告，商业调研 |
| `scientific-critical-thinking` | 通用批判性思维方法论，不产出可交付物 |
| `experiment-log` | 实验日志记录，不属写作/申报 |
| `write-a-skill` | 元技能（写 SKILL.md），平台维护用而非科研用 |

## 说明

- 每个 skill 均为标准 `SKILL.md` 格式（frontmatter：`name` / `description` / `version` / `license` 等），由 webapp 后端实时扫描，展示在门户「科研 Skill」导航页。
- 合并过的 skill 带 `merged_from` 字段记录来源，`references/legacy/` 下保留原文；子命令文档统一命名为 `COMMAND.md`，避免被递归扫描误识别为独立 skill。
- `disable-model-invocation` 字段表示该 skill 需显式调用（非自动触发）。
- 来源：本机 WorkBuddy 用户级 skill，复制进平台以保持可移植（可随 `git`/`scp` 同步到 2 号机）。

## fig4sci 特殊说明

`fig4sci` 是唯一「skill + 可执行包」双形态的条目（原名 `scientific-figure-making`，上游 figures4papers，CC BY-NC 4.0）：

- skill 侧：`skills/fig4sci/`，给 AI 读的约定与 29 个示例索引；
- 代码侧：`packages/fig4sci/`，把约定实现为可 import 的 API 与 `fig4sci` 命令；
- R 侧：`packages/fig4sci-rmd/`（命令 `fig4sci-rmd`），Rscript + ggplot2/patchwork 模板与 R 源码预检；
- 三者内容一一对应，改动 API / 模板时请同步 `SKILL.md` 的「API 速查」表与 `fig4sci-rmd templates`。
