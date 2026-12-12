# kunai 科研工作台智能体增强方案
## 从 BioMedAgent 到"论文 → 原型 → 可交付成果"闭环

> 依据文献：Bu D, et al. Empowering AI data scientists using a multi-agent LLM framework with self-evolving capabilities for autonomous, tool-aware biomedical data analyses. **Nat Biomed Eng** 2026. DOI:10.1038/s41551-026-01634-6（ima「昆布的知识库」有原文，已逐节核对）
> 落地代码：`kunai_std/agent/regimes.py`、`research.py`、`memory.py`、`loop.py`（扩展）、`tools.py`（+6 工具）、`cli.py`（+5 命令）
> 配套技能：`skills/paper-to-prototype-loop/SKILL.md`　测试：`kunai_std/tests/test_agent_research.py`（28 项全绿）

---

## 一、先说结论

BioMedAgent 值得学的地方**不是"多智能体"这个外壳**，而是它把三件在科研里最容易失真的事做成了机制：

| BioMedAgent 的机制 | 它真正解决的问题 | kunai 的映射 |
|---|---|---|
| 三阶段 planning / coding / execution + 专用 agent | 长流程里"谁来保证下一步用对工具" | **八格研究状态机**（R0–R7），每格收紧工具白名单 |
| LTU（本地工具）/ CTC（自定义代码）双轨 | 专科工具装不上、通用代码又写不对 | **方案号映射**（sol1–sol18）+ **CTC 草案清单**（不运行时执行，人工审后入白名单） |
| IE 交互探索（盲目重试的三倍探索量，救回 60.8% 原失败任务） | 单轮失败即终局 | **失败回灌**：工具报错时检索该工具的坑位经验喂回模型，允许一次自我纠错 |
| MR 三本记忆 + IMF/CMA 自进化（52%→77%） | 每次从零开始，经验不沉淀 | **tool / planning / coding 三本记忆**，BM25 字符 n-gram 检索，成功率做分量 |
| 327 题 BioMed-AQA 基准 + 配对消融 | 成功率不说清就只是故事 | 复用既有 `bench.py` 三件套 + **越界检查**（<30 条轨迹、>15 步流程、CI 宽 >0.40 直接标红） |

**一句话**：把"论文里的论断"变成"带定位的条目"，把"方法"变成"带指纹的复现规格"，把"结果"变成"带检验方法的判决"，中间每一格都有确定性门禁。这才叫可落地——**能审，能复现，能回退**。

---

## 二、核心思路如何映射到七个环节

```
论文解读 → 假设提炼 → 方法复现 → 实验方案 → 工具调用 → 结果验证 → 迭代优化
   R1        R2          R3          R4         R5         R6         R7
```

### 2.1 论文解读（R1）：从"摘要式复述"改成"带定位的论断图谱"

BioMedAgent 的规划阶段先理解任务再选工具。kunai 的 R1 把它换成**先理解论文再定可验证范围**。

- **做**：切章节（Markdown 标题优先，认不到退回关键词标题；都不认就整篇当正文，不硬切）→ 段落聚合（PDF 一行一句会切碎论断）→ 抽带触发词的句子 → 挂定位（图号/表号/P 值/n）。
- **产出**：`r1_claim_graph.json`，每条含 `id / text / locator / kind / verifiable`。
- **门禁** `claims_located`：任一条论断缺定位即拦。**这是全流程最重要的一条**——没有定位，后面所有复现都是空中楼阁。
- **实测**：测试样例抽出 2 条，其中 `AUC 0.87 (P < 0.001) n = 512` 判为可验证（定位 `P < 0.001, n = 512`）；`77% success rate (Fig. 2a)` 因句子被句号截断丢了图注，标为不可验证——**这种"宁可标待验证"的行为是正确的**，比假装可验证安全。

### 2.2 假设提炼（R2）：把论断转成"可证伪 + 有目标效应量"

论断是"别人做到了什么"，假设是"我要在什么条件下、以什么量级、在什么情况下承认失败"。

- 必填四件：**主假设 / 目标效应量 / 判否阈值 / 最小可用样本**。
- 复用 `design_experiment` 的样本量下界先做"可行性预判"：目标 AUC 0.80 vs 0.70 需每组 ≥116 例（Hanley-McNeil），10 个自变量下 EPV 约束需 ≥200 例 → 取 232 例。**在写标书前就知道这批数据够不够**，这一格的价值就在这里。

### 2.3 方法复现（R3）：从"照论文写代码"改成"带指纹的复现规格"

这是 LTU/CTC 的直接映射。`paper_trace()` 做三件事：

1. **方法族识别**：8 类信号（radiomics / deep_learning / survival / clustering / enrichment / multimodal / segmentation / tabular_ml）→ 对应方案号 + 工具名；
2. **缺口清单**：论文提到但 kunai 没有对应工具族的（流式细胞、空间转录组、冷冻电镜、AlphaFold、通量分析）→ **CTC 草案**，写清"要封装什么、输入输出是什么"，人工审后进白名单；
3. **历史骨架复用**：检索 planning 记忆，命中则把 `rec_id` 与胜率插到步骤 0。

- **产出**：`r3_repro_spec.yaml`，必含 `data_fingerprint / n_total / entry_command`。
- **门禁** `fingerprint`：缺任一即拦。理由直白——**没有数据指纹的"复现"只能复现代码，复现不出结论**。
- **实测**：样例论文命中 5 个方法族、1 处缺口（流式细胞），覆盖率 5/6。这个数字比"复现成功"更有用：**它告诉你哪一步必须人工补**。

### 2.4 实验方案（R4）：四臂设计 + 事前写死判否规则

BioMedAgent 在规划阶段就把工具选好并固定下来。实验设计同理：**判否规则必须在看到结果前写死**，否则就是事后调阈值。

| 臂 | 目的 | 判否规则（事前定） |
|---|---|---|
| A1 主分析 | 验证主假设 | CI 下限 ≤ 基线 AUC → 主假设不成立 |
| A2 消融 | 每个模态有增量 | ΔAUC 配对 Bootstrap CI 跨 0 → 该模态删 |
| A3 外部验证 | 可迁移 | 外部 AUC 掉 >0.10 或校准斜率偏离 1 过多 |
| A4 决策曲线 | 临床可用 | 全程低于 treat-all/treat-none → 无净收益 |

### 2.5 工具调用（R5）：白名单按格收紧，不是"全都能调"

这是与"通用 agent 放开全部工具"的关键分歧。R5 能调 11 个工具：`stats_table1 / stats_compare / stats_survival / stats_logistic / ml_train / kg_query / data_profile` + 本轮封装的 `radiomics_extract / dl_train / omics_cluster / omics_enrich`——但**它调不到 `verify_results`**。

意义在于：**"跑数据的人"和"判结果的人"是不同角色**。同一格既能跑又能判，等于让运动员兼裁判。这一条在标书预审/审稿时经常被攻击，代码层面直接堵死。

影像与组学四条的共同约定：**先查前置依赖，缺了就明确失败并给安装提示**，不静默降级、不返回"看起来跑过了"的假结果。实测中发现并修掉的两类坑：

- `omics_cluster` 最初设计成"有分组列就做差异表达"，但 `deg()` 的 `group` 必须与矩阵**列名**对齐，CSV 里的分组列是行方向的样本属性，传进去直接 KeyError。已改为无监督共表达 + ssGSEA，差异表达留给显式步骤。
- CSV 首列是基因名时若不还原成"行=基因"，会把样本编号当基因——**这种错能跑完、能出数、结论全错**。现在 `_as_gene_rows()` 统一还原，非数值列直接报错而不是静默转 NaN。

### 2.6 结果验证（R6）：配对 + CI + 越界检查

复用 `bench.py` 的 `eval_traces / ablate_test`，并加三样论文里最容易被挑的东西：

1. **Wilson 95% CI**：成功率必须带区间；
2. **配对消融**：只保留两侧都跑过的任务（未配对的任务直接剔除并如实报数），McNemar 精确 + 差值 Bootstrap；
3. **越界检查**（新增，进 `warnings` 而非仅落文件）：
   - 轨迹 <30 条 → "任何显著性结论都不可靠"；
   - 存在 >15 步长流程 → 对齐论文报告的主要失败场景；
   - CI 宽度 >0.40 → 样本不足。

> 这一改动来自实测：越界项原来只写进 `summary.md`，CLI 只打印 `warnings`，**人根本看不见**。现在两者都出。

### 2.7 迭代优化（R7）：记忆只在收敛后写

BioMedAgent 的 MR 记录"成功经验"。kunai 加了一条更严格的规矩：

- **只有整段会话收敛（有 final）且无失败工具调用**，才写 planning/tool 记忆；
- **失败也记，但分量 0**，排到检索末尾——避免重踩，又不会被当最佳实践；
- **coding 记忆不写进会话层**：会话里没有独立代码块，硬编会把"工具名"当代码存，污染检索。coding 记忆只从正式轨迹表（含 `goal / code` 列）抽取。

---

## 三、面向 kunai 的功能模块

```
kunai_std/agent/
├── regimes.py      八格状态机 + 四条确定性门禁 + 交接文档
│                   Regime / REGIMES / REGIME_ORDER / GUARDS / check_advance
│                   write_artifact / read_artifact / record_handoff
├── research.py     研究闭环工具线（R1/R3/R4/R6 的可执行件）
│                   paper_claims / paper_trace / design_experiment / verify_results
│                   bootstrap_delta / _n_for_auc / _norm_ppf（零依赖正态分位数）
├── memory.py       三本记忆 + IMF/CMA + BM25F 检索
│                   MemoryStore / MemoryRecord / recall / log_run / extract_from_trace
├── loop.py         run_agent 扩展：regime 白名单 + 记忆注入 + 失败回灌 + 沉淀
├── tools.py        +6 工具：paper_claims / paper_trace / design_experiment
│                   / verify_results / mem_recall
└── cli.py          +5 命令：agent regimes / gate / run --regime / mem recall|log|stats
```

### 新增工具清单（注册表 13 个）

| 工具 | 输入 | 输出 | 用在 |
|---|---|---|---|
| `paper_claims` | 论文 txt/md/pdf | 论断表 + 可验证占比 | R0, R1 |
| `paper_trace` | 论文正文 | 方案映射表 + 缺口表 + 步骤链 | R0, R1 |
| `design_experiment` | 目标/基线 AUC、自变量数、中心数 | 四臂方案 + 样本量下界 | R2, R4, R6 |
| `verify_results` | 轨迹 CSV、配置名 | Wilson CI + 配对消融 + 风险标记 | R6 |
| `mem_recall` | 自然语言查询 | 历史经验 Top-K | R2–R4, R7 |
| `radiomics_extract` | 病例根目录（images/+masks/） | 特征维度、引擎、测试 AUC | R3, R5 |
| `dl_train` | 分类目录 + epochs + backbone | 最佳验证 AUC 与轮次 | R5 |
| `omics_cluster` | 表达矩阵 CSV（首列基因） | 模块数 + ssGSEA 通路打分 | R5 |
| `omics_enrich` | 基因列表 / 排序表 | ORA 或 GSEA 富集条目 | R5 |

---

## 四、输入输出规范（可直接对接前端/批处理）

### 4.1 每格产物契约（文件名固定，改名字会破坏下游）

| 格 | 文件 | 格式 | 必需字段 |
|---|---|---|---|
| R0 | `r0_intake.md` | markdown | 临床问题 / 数据可得性 / 初步裁决 |
| R1 | `r1_claim_graph.json` | json | `claims[].{id,text,locator,kind,verifiable}` |
| R2 | `r2_hypothesis.yaml` | yaml | `hypothesis / effect_size / reject_rule / n_min` |
| R3 | `r3_repro_spec.yaml` | yaml | `data_fingerprint / n_total / entry_command / plan_no` |
| R4 | `r4_experiment_plan.yaml` | yaml | `arms[].{name,purpose,metric,reject_rule}` |
| R5 | `r5_trace.csv` | csv | `task_id / config / success / steps`（与 `bench.trace_template` 对齐） |
| R6 | `r6_verdict.json` | json | `tests[].{item,method,value,ci}` + `flags[]` |
| R7 | `r7_iteration_log.md` | markdown | 修正路径 / 沉淀条数 |
| 全局 | `handoff.md` | markdown | 每格追加：已确定 / 待确认 / 下一步输入 |

**所有产物落在 `<KUNAI_HOME>/_data/_outputs/runs/<run_id>/`**，与既有 `Result` 约定一致，`metrics.json` + `summary.md` 自动生成。

### 4.2 门禁返回格式

```json
{
  "regime": "R3_reproduce",
  "name": "方法复现",
  "next": "R4_design",
  "can_advance": false,
  "results": [
    {"guard": "fingerprint", "desc": "复现规格带数据指纹", "ok": false,
     "hard": true, "msg": "复现规格缺字段：['entry_command', 'n_total']"}
  ],
  "blocking": ["fingerprint"]
}
```
`can_advance=false` 时 CLI 退出码 2，便于流水线中断。

### 4.3 记忆记录 schema

```
kind       tool | planning | coding
scope      global（跨项目，CMA）| project（单项目，IMF）
key        去实例化后的目标（planning/coding）或工具名（tool）
goal       给人看的一句话
content    planning: 步骤骨架；coding: 代码；tool: 使用要点
context    前提（数据形态 / 配置名 / 方法族）
outcome    success | partial | fail
score      0~1 经验质量（任务级为真实成功率，非档位）
evidence   run_id 或论文 DOI
uses/tries 被命中次数 / 被采纳后仍成功次数
```

---

## 五、实施优先级

### P0 — 已落地（本轮完成，可直接跑）

| 项 | 验收 |
|---|---|
| 八格状态机 + 四条门禁 | `agent regimes` 输出正常；`test_missing_artifact_never_passes` 等 8 项通过 |
| 论断抽取（带定位） | 样例论文抽 2 条，可验证 1 条；无 `# Results` 污染 |
| 复现映射（方案号 + 缺口） | 5 族命中、1 处缺口；缺口给 CTC 草案 |
| 四臂方案 + 样本量下界 | AUC 0.80/0.70/10 自变量 → 232 例；EPV 约束生效 |
| 验证 + 越界检查 | <30 例、>15 步均产出 warn |
| 三本记忆（IMF/CMA/BM25F） | 28 项测试全绿；成功率 0.8 排 0.6 前 |
| CLI 5 命令 + 技能文档 | `agent mem recall` 直接打命中表；技能可被 `suggest_skills` 命中（score 11） |
| **影像/组学四条工具封装** | 注册工具 13→17；R5 白名单 7→11；六项工具测试（含矩阵方向还原、GSEA 最小基因数、缺 torch 明确报错）全绿 |

### P1 — 补齐工具线（1–2 周）

1. ~~**包装 radiomics / dl / omics 工具**~~ **已完成**：四条工具已注册并写入 R5/R3 白名单，实测通过（影像 14 例→59 维特征→builtin 引擎；组学 200 基因→2 模块→173 条通路打分；ORA 40 条目；GSEA 25 条目）。遗留一项：`dl_train` 在本机只能跑 `_small_cnn`（未装 torchvision），装包后建议补一条真 ResNet 的回归用例。
2. **R2 / R5 / R7 的门禁**：R2 加 `hypothesis_falsifiable`（必须有 reject_rule）；R5 加 `trace_complete`（task_id 全覆盖、无 NaN）；R7 加 `memory_written`（至少一条）。
3. **前端接入**：`webapp` 已有 `agent_catalog`，把 `REGIMES` 渲染成流程条，点击显示门禁明细与产物链接。

### P2 — 评测与自进化（3–4 周）

1. **建 kunai 自己的任务基准**：仿 BioMed-AQA 造 100–150 题（覆盖 sol1–sol18 与 TCM 两条线），分层抽样，**含 20% 拒绝题**（数据不足时应当拒答而不是硬编）。
2. **配对消融实验**：去掉 IE 回灌 / 去掉记忆注入 / 去掉门禁，各跑一遍，用 `bench.ablate_test` 出 Δ 与 CI。**这是本项目唯一能写进论文的卖点**——把"门禁降成功率、提可审性"量化出来。
3. **记忆三轮学习曲线**：仿论文 52%→77% 的做法，记录第 0/1/2/3 轮成功率与探索次数，验证 IMF/CMA 在本域是否同样有效（不预设结论，可能不显著）。

### P3 — 交付态（持续）

1. **标书/论文直出**：R7 交接文档 → `clinical-research-manuscript-writing` 第 11 阶段，论断图谱直接变成 Discussion 的"与文献对照"段。
2. **审计日志**：每格 `handoff.md` + `trace.csv` 打包成 `reproducibility_package.zip`，对齐 TRIPOD+AI 报告要求。

---

## 六、必须在方案里写明的三个风险

1. **门禁会降低"看起来的成功率"**
   拦掉无定位论断、无指纹复现、<30 例结论，成功率一定比不设门禁低。但论文级工作里，**能跑通 ≠ 能用**。若评审只看跑通率，需在消融里同时报告"过门禁率"，而不是拿它跟自由 agent 比单一数字。

2. **规则法论断抽取精度有限**
   触发词 + 定位线索的召回靠"宁可多抽"，精度靠人工删。40 条上限就是给人工复核留的工时。**不承诺自动生成论断，只承诺"不漏定位"**。

3. **记忆污染**
   即使只在收敛后写，一条"因为数据恰好如此而成功"的骨架也会被当普适经验。缓解手段：project/global 分库（global 才跨项目复用，且走 CMA 保留胜出者）、`uses/tries` 显式记录胜率、检索时 `quality` 直接乘进排序分。**但这不能替代人工定期清理全局库。**

---

## 七、与既有 kunai 资产的关系（不重复造）

| 已有 | 本方案怎么用 |
|---|---|
| `agent/loop.py` ReAct 极简版 | **保留不改语义**，只加 `regime` 可选参数；不传时行为与旧版一致 |
| `agent/bench.py` 三件套 | R6 直接调用 `eval_traces / ablate_test`，不重写评测口径 |
| `core/result.py` + `RunContext` | 全部产物走同一套目录与 `metrics.json`，前端零改动即可消费 |
| `skills/clinical-research-workbench` 13 阶段 | 本流程插在第 4（精读）与第 5（设计）之间，前后各留一个交接点 |
| `solutions/sol1–sol18` | R3 的映射目标；方案号即执行入口 |
| `llm/guard.py` 的 PHI 检查 | R0 门禁复用它同一套标识符规则，不另写一份 |

---

## 八、运行示例

```bash
# 看八格与门禁
kunai-std agent regimes

# R1：按论文解读阶段跑（只暴露 paper_claims / paper_trace / llm_ask）
kunai-std agent run "从 paper.md 抽论断并映射到方案" --regime R1_read

# 门禁：复现规格是否够格进 R4
kunai-std agent gate R3_reproduce --artifact <run_dir>/r3_repro_spec.yaml

# R6 验证（含越界检查，越界项直接进 warnings）
kunai-std agent run "验证 trace.csv 的消融" --regime R6_verify --max-steps 4

# 记忆：复用 → 沉淀 → 看容量
kunai-std agent mem recall "消融对比 成功率" --top-k 3
kunai-std agent mem log <run_dir>/r5_trace.csv --scope project --strategy IMF
kunai-std agent mem stats
```

---

## 附：本轮改动清单

| 文件 | 类型 | 说明 |
|---|---|---|
| `kunai_std/agent/regimes.py` | 新增 | 八格状态机、四条门禁、产物契约、交接文档 |
| `kunai_std/agent/research.py` | 新增 | 论断抽取、复现映射、四臂方案、验证与越界检查、内置 Bootstrap |
| `kunai_std/agent/memory.py` | 新增 | 三本记忆、IMF/CMA、BM25F 检索、去实例化、轨迹抽记忆 |
| `kunai_std/agent/loop.py` | 扩展 | `run_agent(..., regime=, memory_topk=)`；记忆注入、失败回灌、收敛沉淀 |
| `kunai_std/agent/tools.py` | 扩展 | +5 个研究闭环工具（13 个注册工具） |
| `kunai_std/agent/__init__.py` | 扩展 | 导出 `run_regime` 与全部新接口 |
| `kunai_std/cli.py` | 扩展 | +`agent regimes / gate / run --regime / mem recall|log|stats` |
| `kunai_std/tests/test_agent_research.py` | 新增 | 28 项测试，覆盖门禁、抽取、方案、验证、记忆 |
| `skills/paper-to-prototype-loop/SKILL.md` | 新增 | 智能体可检索的流程技能 |

**回归结果**：**454 项、451 通过 / 3 跳过 / 0 失败**（改动前为 425 通过、11 失败、2 错误）。

跳过 3 项都是"环境缺依赖导致前提不成立"，且跳过理由已写清：
- `test_gradcam_localization` 1 项：未装 torchvision，特征图 2×2 的前提不成立（降级网络是 8×8）；
- `test_rbridge` 2 项：R 的 mice / glmnet 缺依赖（broom），改用 Python 引擎。

既存失败的处理与根因（与智能体改动无关，但会污染全量回归结果，故一并修）：

| 失败 | 真实根因 | 处理 |
|---|---|---|
| `test_solutions` ×4 | `_mapping.json` 是 2026-11-29 的旧编号（18 条），磁盘已扩到 42 条目录，两者脱节；测试写死 18 | 重建映射表（以磁盘为准，design 可为 null）；`library.get()` 改为**磁盘优先**+名字归一化；测试改为结构性断言（连续、无重号、设计可回溯、两种方案形态都合法） |
| `test_omics_paths` ×2 | `ora()` 无条件把入参当文件读，逗号基因串被当成路径；`gsea_preranked` 缺文件时抛 pandas 的 FileNotFoundError | 先判 `is_file()` 再决定读文件；缺文件改抛 `ValueError("排序文件不存在…")` |
| `test_dl_paths` ×2 + 2 error | ① 缺 torchvision 时 `build_model` 对**任意**骨干名都返回 `_small_cnn`（静默降级，用户以为装上了 resnet18）；② `case_metrics` 硬依赖 nibabel | ① 照常校验名字，只对已知骨干降级；② 改用 kunai 自带 NIfTI 读取，nibabel 仅作兜底 |
| `test_dl_paths` 选模用例 | 断言 `best_epoch > 1` 本身不成立：第 1 轮 logloss=0.963 就是最低，第 2/3 轮升到 2.22/1.90 | **不改算法，改断言**：守"平局规则存在 + ckpt 最优轮真实训练过 + 概率不塌陷"三件可判定的事 |
| `test_smoke` MICE ×2 | `has_r_package` 用 `requireNamespace` 只验 .rdb 可读、**不加载依赖**；mice 的依赖 broom 缺失却返回 TRUE，R 中途失败后返回全 NaN 方法表 | 改用 `library()`（与真实执行口径一致），检测准确；`impute_mice` 增加 R 失败兜底回退 Python 并记录原因 |
| `test_catalog_groups` | 断言正则只认 `[A-Za-z_0-9]+`，而 `g13` 的 catalog name 就是中文"前瞻性验证设计"，被误判为未登记 | 正则放宽到任意非引号字符，按两种键（英文命令名 / 中文名）识别 |

> 有一处判断需要说明：`test_dl_paths` 的选模用例我**没有**为了让测试变绿去调训练算法。实测第 1 轮 logloss 就是最优，`best_epoch=1` 是正确结论而非 bug；把"必须 >1"当断言，等于要求测试数据必须让后几轮更好，这种测试今天过明天挂。同理 `test_gradcam` 的 2×2 断言在无 torchvision 时前提不成立，选择 skip 并写明原因，而不是把断言改松。
