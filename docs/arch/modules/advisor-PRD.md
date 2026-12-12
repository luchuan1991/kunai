# 数据驱动的智能研究顾问 — 增量 PRD

> 本文为「kunai 分析工作台」的**增量**需求，只描述新增的「智能研究顾问」能力，不重复已交付的上传 / 选任务 / 跑任务 / 出图表 / 下载等功能。

## 0. 项目信息

- **Language**：中文
- **技术栈**：后端 Python / FastAPI（复用现有 `app/` 结构）；前端单文件 `static/index.html` + 原生 JS + 本地 vendor，零构建（不引入 React/Vite）
- **项目名**：`kunai-advisor`（增量模块）
- **原始需求复述**：用户上传数据到 WorkBuddy 后，告知用户应该一步一步怎么用 kunai，推荐最好的研究方法、可能的好产品；缺东西时告诉用户还要准备什么。
- **已拍板决策（不偏离）**：
  1. 推荐范围 = 12 个分析任务 + sol1–39 论文级方案 + 6 门课程 + 12 个核心库（完整方案）。
     > 注（2026-11-18）：`packages/` 现有 **17** 个包；此处「12 个核心库」是拍板时的推荐范围，
     > **不随包数量自动扩张**。新增的 `medlongitudinal` / `medreport` / `fig4sci` / `fig4sci-rmd`
     > 需评审后单独决定是否纳入推荐表（映射见 `webapp/app/advisor.py`）。
  2. 形态 = 「推荐报告 + 可执行」：上传后立即生成推荐研究路线（推荐方法 + 建议步骤顺序 + 缺口清单）；12 任务可点击执行，sol 方案/课程/库为「查看/参考」链接。

---

## 1. 产品目标与验收标准

### 产品目标（一句话）
上传 CSV/Excel 后，**离线、确定性**地推断数据画像，据此推荐最佳研究类型与「可执行步骤链 + 缺口清单」，让用户在不动脑的情况下知道「下一步该跑哪个任务、还缺什么材料」。

### 验收标准（可测）
1. 上传任意合法表格后，自动产出「推荐报告」，含 ≥1 条研究类型推荐、≥1 步步骤清单、≥0 条缺口清单。
2. 有 `duration + event` 列的表格 → 「生存分析」进入推荐且置信度最高；有二分类 `label` → 「临床预测建模 / ML 建模」进入推荐且置信度最高（可用固定样例断言）。
3. 推荐报告中每个「可执行步骤」可点击，点击后跳转到分析配置向导，且参数已按数据画像预填（如 `group_col` / `outcome` / `duration` / `event` / `label` / `features`），可一键运行对应 12 任务。
4. 纯表格（无影像/文本引用列）→ 影像/病理/文本类研究类型以「参考」呈现，并带「还需上传 XX」缺口提示；不出现「可直接执行」的误导。
5. 同一文件两次请求返回的推荐结果**完全一致**（纯规则、无随机、无 LLM）。

---

## 2. 用户故事

- **As a 临床研究者**，我上传一份含生存时间、事件、分组的随访表，**So that** 顾问立刻告诉我「先跑三线表 → 单因素 → Cox + 列线图 → KM 曲线」，并且每步点一下就能跑，不用我纠结用哪个模块。
- **As a 想做影像组学的新手**，我上传的只是一张临床表格，**So that** 顾问提示我「想做影像组学还缺 DICOM/nii 影像 + 肿瘤 mask」，并给我 sol1–3 等方案作为参考，避免我误以为表格就能跑组学。

---

## 3. 需求池

### P0（最小闭环，本期必做）

| # | 需求 | 说明 |
|---|------|------|
| R1 | **数据画像特征集** | 见 §4.1 表；在 `inspect_file` 结果之上派生，不改动既有返回结构，新增 `build_profile(file_id)` 派生函数 |
| R2 | **研究类型分类体系** | 见 §4.2 表；10 个主研究类型 + 2 个「仅库/参考」类型 |
| R3 | **推荐规则引擎** | 见 §4.3；纯规则、确定性、加权置信度、可解释（每条推荐附带命中的规则原因） |
| R4 | **步骤编排** | 见 §4.4；每条选中路线输出「有序步骤链」，每步绑定 task_id（可执行）或 sol_id（参考） |
| R5 | **缺口分析规则** | 见 §4.5；研究类型「输入要求」不满足时产出缺口提示，含全局缺口（样本量/缺失率） |
| R6 | **推荐报告 API** | 新增 `POST /api/advisor/recommend`，入参 `{file_id}`，出参见 §6；纯读、不落库 |
| R7 | **推荐报告视图** | 前端「上传/预览」后插入「推荐报告」视图，含研究类型卡片 + 步骤清单（可点击）+ 缺口清单 + 「跳过推荐，手动选择」 |
| R8 | **步骤→向导参数预填** | 点击推荐步骤跳转分析配置，按画像预填 `param_schema` 各 key（§4.6） |
| R9 | **sol 方案研究类型归类** | 见 §4.7；用 slug/README 标题关键词自动归类 + 人工标注兜底 |

### P1（增强，本期可延后）

| # | 需求 | 说明 |
|---|------|------|
| R10 | 推荐理由可视化 | 每条推荐卡片展开显示「命中规则 + 命中特征」（如 `has_duration=yes, has_event=yes → +0.9`） |
| R11 | 手动校正画像 | 用户可在推荐页手动指定「结局列/时间列/事件列」，画像修正后重算推荐 |
| R12 | 推荐报告导出 | 导出 Markdown/PDF 推荐报告 |
| R13 | 研究类型手动勾选 | 用户可勾选「我想做影像组学/病理」等兴趣，顾问补充对应参考路线与缺口 |
| R14 | 样本量/功效预提示 | 结合 `medstat.sample_size` 给出最小样本量参考（仍离线） |

### P2（nice-to-have）

| # | 需求 | 说明 |
|---|------|------|
| R15 | 更智能的语义理解 | 在不引入外部 LLM 的前提下，用本地规则/词表扩充列名语义识别覆盖面 |
| R16 | 推荐历史 | 本地记录最近推荐（localStorage），供回看 |

---

## 4. 核心规则体系（本次 PRD 的灵魂）

> 以下 5 张规则表供架构师/工程师直接落地为 `app/advisor.py` 数据表与判定逻辑。所有推荐对象必须真实存在（已核实：12 任务 / sol1–39 / 12 库 / 6 课程）。

### 4.1 数据画像特征集 `build_profile(file_id)`

输入：`analysis_service.inspect_file` 返回的 `columns[]`（name/dtype/n_unique/missing/missing_pct/sample）与 `rows`。
输出：`profile` 对象（下表字段）。dtype 取值 `numeric/date/categorical` 沿用现有 `_infer_dtype`。

| 特征键 | 含义 | 判定方法（确定性） |
|---|---|---|
| `rows` | 样本量 n | `len(df)` |
| `n_cols` | 总列数 | `len(columns)` |
| `n_numeric` | 连续变量数 | `dtype==numeric 且 n_unique > 10` |
| `n_categorical` | 分类变量数 | `dtype==categorical` 或（`numeric 且 2<=n_unique<=10`） |
| `has_group` | 有分组变量 | 存在 `categorical` 列，或 `2<=n_unique<=10` 的数值列 |
| `has_binary_label` | 有二分类结局 | 存在列 `n_unique==2`（值域为 0/1 或两类） |
| `has_multiclass_label` | 有多分类结局 | 存在列 `3<=n_unique<=15` 且非 ID/连续 |
| `has_numeric_outcome` | 有数值结局候选 | 存在数值列（可作回归/标签） |
| `has_duration` | 有生存时间列 | 列名命中【时间词表】且 `dtype==numeric` |
| `has_event` | 有事件指示列 | 列名命中【事件词表】且 `n_unique==2`（0/1） |
| `has_exposure` | 有暴露/处理列 | 列名命中【暴露词表】且低基数（`2<=n_unique<=10`） |
| `has_id` | 有患者 ID 列 | 列名命中【ID 词表】 |
| `has_date` | 有日期列 | `dtype==date` |
| `has_text_col` | 有文本列 | `categorical` 且 `n_unique > rows*0.5`，或 `sample` 含长文本 |
| `has_image_ref` | 有影像引用列 | 列名命中【影像词表】（image/mask/roi/dicom/nii/wsi/he/影像/掩膜/病理/切片） |
| `has_report_ref` | 有报告引用列 | 列名命中【报告词表】（report/报告/text/文本/病历/医嘱） |
| `has_genomic_ref` | 有组学引用列 | 列名命中【组学词表】（gene/基因/蛋白/expression/突变/mutation） |
| `missing_ratio` | 总体缺失率 | `mean(missing_pct)/100` |
| `n_missing_cols` | 有缺失的列数 | `count(missing>0)` |
| `small_sample` | 是否小样本 | `rows < 100` |
| `tiny_sample` | 是否极小样本 | `rows < 30` |
| `modality` | 数据模态 | 恒为 `"tabular"`（上传仅 CSV/Excel）→ 影像/病理/文本类一律走「参考+缺口」 |

**列名词表（确定性，中英混排，可扩充）**：
- 时间词表：`duration, time, surv, follow, followup, os, dfs, pfs, rfs, month, day, 时间, 生存, 随访, 月, 随访时间`
- 事件词表：`event, status, cens, censor, death, dead, recur, outcome, 事件, 结局, 死亡, 复发, 删失`
- 暴露词表：`treatment, treat, exposure, arm, group, group_id, 处理, 暴露, 干预, 分组`
- ID 词表：`id, patient_id, pid, case_id, 编号, 序号, 患者, 病例`
- 影像词表：`image, img, mask, roi, dicom, nii, nifti, wsi, he, slide, 影像, 掩膜, 病理, 切片, 图像`
- 报告词表：`report, text, note, history, 报告, 文本, 病历, 医嘱, 描述`
- 组学词表：`gene, gene_expr, protein, mutation, expr, 基因, 蛋白, 表达, 突变`

### 4.2 研究类型分类体系

> 10 个主研究类型；「知识图谱 / 因果推断」无直接 sol、无 12 任务，列为「仅库/参考」类型，不参与自动排序，仅在兴趣勾选或缺口扩展时出现。

| code | 研究类型 | 触发特征（简） | 推荐任务(12) | 推荐 sol 方案号 | 推荐核心库 | 推荐课程 | 可执行/参考 |
|---|---|---|---|---|---|---|---|
| `descriptive` | 临床描述统计 | 恒真（baseline） | `descriptive`, `table1`, `hypothesis` | — | medstat | 01-clinical-statistics | 可执行 |
| `clinical-modeling` | 临床预测建模（回归/列线图） | 二分类/数值结局 + 自变量 | `logistic`, `subgroup`, `psm` | — | medstat | 01-clinical-statistics | 可执行 |
| `survival` | 生存分析 | duration + event | `km`, `cox` | 14, 26, 27, 39 | medstat, medbio | 01-clinical-statistics | 可执行 |
| `ml-tabular` | 机器学习建模（表格） | 数值 label + ≥2 数值特征 | `ml_feature_select`, `ml_model`, `ml_evaluate`, `ml_interpretability` | 15（树模型可解释，参考） | medml | 02-machine-learning | 可执行 |
| `radiomics` | 传统影像组学 | 影像引用列 / 兴趣 | —（12 任务不跑影像） | 1, 2, 3, 4, 7, 10, 13, 18, 20 | medradiomics, medml | 02-machine-learning | 参考 |
| `deep-learning` | 深度学习（影像） | 影像引用列 / 兴趣 | — | 5, 8, 11, 12, 25, 28, 29, 34, 35, 37, 38 | meddl | 03-deep-learning | 参考 |
| `pathology` | 病理组学（HE/WSI） | 影像引用列（HE/病理）/ 兴趣 | — | 6, 16, 19, 23, 30, 31 | medradiomics, meddl | 03-deep-learning | 参考 |
| `segmentation` | 影像分割 | 影像引用列（mask/标注）/ 兴趣 | — | 22, 36 | meddl, medtools | 03-deep-learning | 参考 |
| `text-nlp` | 文本/报告 NLP | 报告引用列 / 文本列 / 兴趣 | — | 33 | medllm | 04-multimodal-llm | 参考 |
| `multimodal` | 多模态融合 | 多类引用列同时命中 / 兴趣 | — | 4, 7, 10, 11, 12, 15, 16, 19, 25, 28, 31, 32, 36, 37, 38 | medradiomics, meddl, medllm | 03, 04 | 参考 |
| `knowledge-graph` | 知识图谱 | 仅兴趣勾选 | — | — | medkg | 04-multimodal-llm | 仅库/参考 |
| `causal` | 因果推断 | 仅兴趣勾选 / 有处理列 | —（`psm` 已覆盖部分） | —（对应数字孪生路线） | medcausal | 01, 02 | 仅库/参考 |

**说明**：
- 「可执行」= 有 12 任务中的真实 task 可跑；「参考」= 仅 sol 方案/课程/库链接 + 缺口提示。
- sol 14/26/27/39 为「组学+生存」，在 `survival` 与 `radiomics` 交叉出现；sol 36 在 `segmentation` 与 `deep-learning` 交叉。
- 影像组学「论文级方案路线」可复用 `radiomics.py` 的 6 条 ROUTES 作为「完整方案路线」推荐（SURV-RAD → sol1/2/3 等），见 §4.4。

### 4.3 推荐规则引擎

**模型**：对每个研究类型累加置信度分数 `score`，初始 0；命中一条规则 `+= 权重`。排序输出，`score >= 0.5` 进推荐列表（最多展示 3 条主推荐，其余折叠）；`0 < score < 0.5` 进「扩展/参考」。

```
score = defaultdict(float)

# --- baseline（永远可用） ---
score['descriptive'] += 0.5

# --- 生存分析（最高优先级信号） ---
if has_duration and has_event: score['survival'] += 0.9
elif has_duration:             score['survival'] += 0.4      # 缺 event → 缺口

# --- 临床预测建模 ---
if has_binary_label:           score['clinical-modeling'] += 0.8
if has_numeric_outcome:        score['clinical-modeling'] += 0.3
if has_exposure:               score['clinical-modeling'] += 0.3   # 触发 subgroup/psm 提示

# --- 机器学习建模（表格） ---
if has_binary_label and n_numeric >= 2:   score['ml-tabular'] += 0.6
if has_multiclass_label:                  score['ml-tabular'] += 0.7

# --- 只有分组、无结局 → 强化描述统计主线 ---
if has_group and not (has_binary_label or has_multiclass_label or has_numeric_outcome):
    score['descriptive'] += 0.5

# --- 影像/病理/文本/多模态（参考 + 缺口，不进入可执行排序） ---
if has_image_ref:   score['radiomics'] += 0.6; score['deep-learning'] += 0.4; score['segmentation'] += 0.4
if has_report_ref or has_text_col: score['text-nlp'] += 0.6
if has_image_ref and (has_report_ref or has_genomic_ref): score['multimodal'] += 0.5
```

**输出排序规则**：
1. 「可执行」类型（`descriptive/clinical-modeling/survival/ml-tabular`）按 score 降序排在最前；
2. 「参考」类型（radiomics/deep-learning/pathology/segmentation/text-nlp/multimodal）排在「扩展路线」区，各自带缺口；
3. 每条推荐附带 `reasons[]`（命中的规则中文描述 + 命中特征），满足「可解释」。

### 4.4 步骤编排

对每条选中路线输出「有序步骤链」，每步绑定 `task_id`（可执行，跳向导并预填）或 `sol_id`（参考，跳方案详情页）。步骤链模板如下：

**`clinical-modeling` 路线**（有结局）：
1. `descriptive` 描述统计 → 2. `table1` 三线表（若 `has_group`） → 3. `hypothesis` 单因素检验 → 4. `logistic` 单因素+多因素 OR → 5. `subgroup` 亚组森林图（若 `has_exposure`） → 6. 下载结果。

**`survival` 路线**（有 duration+event）：
1. `descriptive` → 2. `table1` → 3. `km` KM 曲线 + Log-rank → 4. `cox` Cox + 列线图 → 5. 下载。

**`ml-tabular` 路线**（有数值 label）：
1. `ml_feature_select` 特征筛选 → 2. `ml_model` 建模 → 3. `ml_evaluate` 评估 → 4. `ml_interpretability` 可解释性 → 5. 下载。

**`descriptive` 路线**（仅分组无结局）：
1. `descriptive` → 2. `table1` 三线表 → 3. `hypothesis` 假设检验 → 4. 下载。

**影像/病理/文本等「参考」路线**（步骤不可执行，绑定 sol/课程/库 + 缺口）：
- `radiomics`：sol1（单中心）→ sol2（多中心）→ sol3（瘤内瘤周）；或复用 `radiomics.py` ROUTES `SURV-RAD`（sol1/2/3，CPU）。
- `deep-learning`：sol5（迁移）→ sol11/12（融合，GPU）；`SURV-FUSION`（sol5/11/12，2 号机 GPU）。
- `pathology`：sol16/19/30/31；`SURV-HE`（GPU）。
- `text-nlp`：sol33；`SURV-RPT`（GPU）。
- 步骤对象结构：`{order, kind: 'task'|'sol'|'course'|'package', id, label, action, param_hint}`。

### 4.5 缺口分析规则

每个研究类型有「输入要求」；不满足 → 产出 `gap{type, severity, message}`。`severity` 分 `blocker`（不补就无法做）与 `warning`（可做但需谨慎）。

| 研究类型 | 输入要求 | 缺口提示（severity） |
|---|---|---|
| `survival` | duration + event 列 | 缺 event → 「缺事件指示列（0/1），请补充 event/status 列」；缺 duration → 同理（blocker） |
| `clinical-modeling` | 结局列 + ≥1 自变量 | 「缺二分类结局列，请补充 0/1 结局标签」（blocker） |
| `ml-tabular` | 数值 label + ≥2 数值特征 | 「缺数值标签列」/「数值特征列不足 2 个」（blocker） |
| `radiomics` | 影像 + mask | 「你仅上传了表格，还需上传 DICOM/nii 影像 + 肿瘤 mask」（blocker） |
| `deep-learning` | 影像 + mask + GPU | 「还需影像+mask；且需走 2 号机 GPU（RTX 4090）」（blocker） |
| `pathology` | HE WSI | 「还需上传 HE 全切片（WSI）」（blocker） |
| `segmentation` | 影像 + 标注 mask | 「还需影像 + 标注 mask」（blocker） |
| `text-nlp` | 报告/病历文本 | 「还需上传影像报告 / 病历文本」（blocker） |
| `multimodal` | ≥2 模态 | 「还需补充第二/第三模态数据（影像/病理/基因/文本）」（blocker） |
| 全局 | 样本量 | `tiny_sample`(n<30) → 「样本量极小，仅建议描述统计」；`small_sample`(n<100) → 「样本量偏小，多因素/Cox 需谨慎」（warning） |
| 全局 | 缺失率 | `missing_ratio > 0.3` → 「缺失率偏高，建议先做缺失处理/插补」（warning） |

### 4.6 步骤 → 向导参数预填

点击推荐步骤跳分析配置向导时，按画像自动预填 `param_schema` 各 key（列名取自画像识别的真实列名）：

| task | 预填规则 |
|---|---|
| `descriptive` | `continuous_cols` = 全部连续列；`categorical_cols` = 全部分类列 |
| `table1` / `hypothesis` | `group_col` = 命中的分组/暴露列；其余同 descriptive |
| `logistic` | `outcome` = 二分类结局列；`features` = 其余连续列（剔除 ID/时间/事件） |
| `km` | `duration` = 时间列；`event` = 事件列；`group` = 分组列 |
| `cox` | `duration` / `event` 同上；`exposure` = 暴露列；`covariates` = 其余连续列 |
| `subgroup` | `outcome` = 二分类结局；`treatment` = 暴露列；`subgroup_var` = 分组列 |
| `psm` | `treatment` = 处理列；`covariates` = 其余连续列 |
| `ml_feature_select` / `ml_model` / `ml_evaluate` / `ml_interpretability` | `label` = 数值标签列；`features` = 其余数值列 |

> 预填非强制：用户进入向导后仍可手动改列（复用现有三步向导的参数配置，不改旧逻辑）。

### 4.7 sol 方案「研究类型」归类（给工程师）

无需逐条人工穷举；用 **目录 slug 关键词 + README 标题关键词** 自动归类，少量人工标注兜底。建议映射关键词：

| 关键词（slug/README 命中） | 研究类型 |
|---|---|
| `radiomics` / 组学 / 影像组学 | `radiomics` |
| `deep_transfer_learning` / `3D` / `2D` / `2.5D` / `ZkeyNet` / 深度学习 | `deep-learning` |
| `habitat` / 生境 | `radiomics`（生境子类，可独立标注） |
| `pathology` / 病理 / HE / WSI / weakly_supervised | `pathology` |
| `auto_segmentation` / 分割 / mask | `segmentation` |
| `text` / 报告 / NLP | `text-nlp` |
| `multiomics` / `multimodal` / `fusion` / 多模态 / 融合 | `multimodal` |
| `structured_data` / `Transformer` / temporal | `multimodal`（结构化时序） |
| `survival` / 生存 / 预后 / Cox | 附标签 `survival`（叠加到 radiomics/deep-learning） |

**默认映射参考（已据真实 slug 核实，可被 README 标题关键词覆盖）**：

| 研究类型 | sol 编号 |
|---|---|
| radiomics | 1, 2, 3, 4, 7, 10, 13, 14, 18, 20, 26, 27, 39 |
| deep-learning | 5, 8, 11, 12, 15, 25, 28, 29, 34, 35, 37, 38 |
| habitat（生境） | 9, 17, 21 |
| pathology | 6, 16, 19, 23, 30, 31 |
| segmentation | 22, 36 |
| text-nlp | 33 |
| multimodal | 4, 7, 10, 11, 12, 15, 16, 19, 25, 28, 31, 32, 36, 37, 38 |
| survival（交叉） | 14, 26, 27, 39 |

---

## 5. UI 稿

在现有三步向导（数据上传 → 分析配置 → 结果）的 **「上传/预览」之后、「分析配置」之前** 插入「推荐报告」视图（作为 `WB.step` 的中间态，或新增 `WB.step === 2` 拆为「推荐」+「配置」两屏）。

**布局（自上而下）**：

```
┌ 上传文件卡片（file_id · 文件名 · 行数 · 列数 · 数据画像摘要 chips）        ┐
├ 推荐研究路线（按置信度排序的卡片列表）                                       ┤
│  ┌ 卡片：生存分析  ★置信度 0.9                                              │
│  │  命中：检测到生存时间列 + 事件列                                          │
│  │  步骤：1 描述统计 → 2 三线表 → 3 KM 曲线 → 4 Cox+列线图  [每步可点]       │
│  │  缺口：（无）                                                             │
│  └────────────────────────────────────────────────────────────              │
│  ┌ 卡片：临床预测建模 ★0.8  …                                               │
│  └ …                                                                        │
├ 扩展路线 / 参考（影像组学 · 深度学习 · 病理 · 文本 NLP · 多模态）             │
│  每条含 sol 方案号 + 核心库 + 课程链接 + 缺口提示（「还需上传 DICOM+nii+mask」）│
├ 缺口清单（合并展示：blocker 红色 · warning 黄色）                             │
├ [跳过推荐，手动选择任务]  [导出报告(P1)]                                      │
└──────────────────────────────────────────────────────────────────────────┘
```

**交互**：
- 点击「可执行步骤」→ `wbGo` 跳分析配置向导，`WB.task` + `WB.params` 预填（§4.6），用户确认后运行。
- 点击 sol 方案号 → 打开 `data-page="solutions"` 对应方案详情（复用现有 `/api/solution/{id}`）；点击核心库/课程 → 跳对应导航页。
- 「跳过推荐」→ 直接进原分析配置（保持旧流程完全可用，顾问为可选增强，不破坏既有体验）。

---

## 6. 推荐报告 API 契约（摘要）

`POST /api/advisor/recommend`  body `{file_id: string}`，纯读、确定性、不落库。

```jsonc
{
  "ok": true,
  "profile": { /* §4.1 全部特征键 */ },
  "recommendations": [
    {
      "type": "survival", "label": "生存分析",
      "confidence": 0.9, "executable": true,
      "reasons": ["检测到生存时间列 + 事件列"],
      "steps": [
        {"order": 1, "kind": "task", "id": "descriptive", "label": "描述统计", "param_hint": {"continuous_cols": ["age","..."]}},
        {"order": 4, "kind": "task", "id": "cox", "label": "Cox+列线图", "param_hint": {"duration":"os_month","event":"event", "...": "..."}}
      ],
      "solutions": [{"id": 14, "title": "..."}],
      "packages": ["medstat", "medbio"],
      "courses": ["01-clinical-statistics"],
      "gaps": []
    }
  ],
  "gaps": [
    {"type": "sample_size", "severity": "warning", "message": "样本量偏小，多因素/Cox 需谨慎"}
  ]
}
```

- 新模块：`app/advisor.py`（规则引擎 + 5 张表，纯 Python，无 LLM、无随机、离线）；新路由：`app/api/advisor.py`（`prefix="/api/advisor"`）。
- 复用：`analysis_registry.list_tasks()`（12 任务）、`platform` 的 solutions/courses/packages 扫描结果、`radiomics.ROUTES`（论文级路线）。

---

## 7. 待确认问题（少而关键）

1. **推荐上限与排序**：主推荐展示 3 条是否合适？「参考/扩展」类型是否需要默认展开，还是折叠？（影响首屏信息密度）
2. **置信度阈值**：§4.3 中 `score >= 0.5` 进主推荐、`0.5` 以下进参考，这个阈值是否要按用户反馈调？（可在 P1 用真实样例标定）
3. **画像手动校正**（R11）是否纳入本期 P0？它直接影响「识别错列」时的可用性，建议 P1 但希望确认优先级。
4. **sol 归类的人工标注范围**：slug 关键词自动归类预计可覆盖绝大多数，剩余无法判定的方案是「人工在 README 顶部加一行标签」还是「默认归入 multimodal 兜底」？（倾向后者 + 少量人工标注）
