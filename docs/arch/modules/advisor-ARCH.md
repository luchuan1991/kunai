# 智能研究顾问 — 增量系统设计

> 本文为「kunai 分析工作台」的**增量**设计文档，只描述新增「智能研究顾问」能力。
> 设计依据：`docs/advisor-PRD.md`（增量 PRD，§4 五张规则表 / §6 API 契约 / §4.7 sol 归类）。
> 本设计**纯规则、确定性、离线、无 LLM、零新增依赖**。

---

## 1. 实现方案

### 1.1 核心结论

| 维度 | 决策 | 理由 |
|---|---|---|
| 引擎形态 | **纯 Python 函数**（`app/advisor.py`），输入 `columns/rows` 输出 JSON | 可单测、确定性、无副作用 |
| 为什么不用 LLM | 验收要求「同一文件两次请求结果完全一致」，LLM 有随机性/网络依赖/成本 | PRD §1 验收 #5 |
| 为什么不用 DB | 推荐为纯读、不落库（PRD §6）；画像从已上传文件即时派生即可 | 无持久化需求 |
| 为什么不用队列 | 无重计算（毫秒级规则遍历），无需异步 | 避免过度设计 |
| 为什么零新增依赖 | 复用已有 `pandas`（`analysis_service` 已用）+ stdlib | PRD 技术栈「零构建」 |

### 1.2 复用清单（不重复造轮子）

| 复用对象 | 来源 | 用途 |
|---|---|---|
| `inspect_file(file_id)` | `app/analysis_service.py` | 产出 `columns[]`(name/dtype/n_unique/missing/missing_pct/sample) + `rows`，画像在此之上派生 |
| `list_tasks()` | `app/analysis_registry.py` | 12 任务（id/label/track/param_schema），步骤编排 + 预填要映射到这些 task_id |
| `COURSE_META` / `PACKAGE_META` | `app/api/platform.py` | 推荐里课程/核心库的标题（medstat/medml/meddl/medllm/medradiomics…） |
| `SOLUTIONS_DIR` / `_solution_title` / `_read_text` | `app/api/platform.py` | sol 目录 slug + README 标题，供 sol 归类器落地 |
| `radiomics.ROUTES` | `app/api/radiomics.py` | 影像/病理/文本「论文级路线」（SURV-RAD/SURV-FUSION/SURV-HE/SURV-RPT）作为参考步骤 |

### 1.3 分层与模块划分

```
app/advisor.py          —— 规则引擎核心（纯函数 + 5 张数据表）
  ├─ 词表 LEXICON（7 类中英列名）
  ├─ 研究类型表 RESEARCH_TYPES（10 主类型 + 2 仅库/参考）
  ├─ sol 默认映射 SOL_DEFAULT_MAP + sol 归类关键词 SOL_RULES
  ├─ 步骤模板 STEP_TEMPLATES + 缺口规则 GAP_RULES
  └─ 纯函数：build_profile / score_types / build_steps / build_gaps / classify_sol / recommend
app/api/advisor.py      —— 薄路由层，POST /api/advisor/recommend（调 inspect_file + recommend）
static/index.html       —— 前端视图扩展（插入「推荐报告」步骤）
tests/test_advisor.py   —— 单元测试 + 固定样例断言
```

**关键点**：`advisor.py` **不 import** `analysis_service` 等重模块，只 import 纯数据/工具（`platform` 的常量与标题提取函数）。规则函数全部是「输入 profile → 输出 JSON」的纯函数，QA 可用固定样例断言。

---

## 2. 文件列表

### 2.1 新增文件

| 相对路径 | 职责 |
|---|---|
| `app/advisor.py` | 规则引擎核心：数据画像、研究类型表、评分引擎、步骤编排、缺口分析、sol 归类器、`recommend()` 编排函数 |
| `app/api/advisor.py` | FastAPI 路由 `POST /api/advisor/recommend`（body `{file_id, overrides?}`） |
| `tests/test_advisor.py` | 单元测试：画像 / 评分 / 步骤 / 缺口 / sol 归类 + API 冒烟 + 固定样例断言 |
| `docs/advisor-ARCH.md` | 本文档 |
| `docs/arch/modules/advisor-class-diagram.mermaid` | 类图（数据结构与函数签名） |
| `docs/arch/modules/advisor-sequence-diagram.mermaid` | 时序图（上传→画像→推荐→点击步骤→预填→运行） |

### 2.2 修改文件

| 相对路径 | 修改点 |
|---|---|
| `app/main.py` | `from .api.advisor import router as advisor_router` + `app.include_router(advisor_router)` |
| `static/index.html` | 在「上传/预览」后插入「推荐报告」步骤（详见 §4.6 与任务 T04） |

---

## 3. 数据结构与接口

### 3.1 数据模型（JSON schema）

所有对象以 **dict/TypedDict** 形式传递（不强制 dataclass，保持零依赖与 JSON 直出）。

#### Profile（数据画像，§4.1 特征键 + 派生列名）

```python
Profile = {
    # ---- §4.1 布尔/统计特征（20 项）----
    "rows": int,               # 样本量 n
    "n_cols": int,             # 总列数
    "n_numeric": int,          # dtype==numeric 且 n_unique>10
    "n_categorical": int,      # dtype==categorical 或 (numeric 且 2<=n_unique<=10)
    "has_group": bool,         # 有分组变量
    "has_binary_label": bool,  # 存在 n_unique==2（非 id/group）
    "has_multiclass_label": bool,  # 3<=n_unique<=15 且非 id/连续
    "has_numeric_outcome": bool,   # 有数值列可作回归/标签
    "has_duration": bool,      # 时间词表命中 且 numeric
    "has_event": bool,         # 事件词表命中 且 n_unique==2
    "has_exposure": bool,      # 暴露词表命中 且 2<=n_unique<=10
    "has_id": bool,            # ID 词表命中
    "has_date": bool,          # dtype==date
    "has_text_col": bool,      # categorical 且 n_unique>rows*0.5，或 sample 含长文本
    "has_image_ref": bool,     # 影像词表命中
    "has_report_ref": bool,    # 报告词表命中
    "has_genomic_ref": bool,   # 组学词表命中
    "missing_ratio": float,    # mean(missing_pct)/100
    "n_missing_cols": int,     # count(missing>0)
    "small_sample": bool,      # rows<100
    "tiny_sample": bool,       # rows<30
    "modality": str,           # 恒 "tabular"
    # ---- 派生列名（§4.6 预填用，覆盖自动识别结果）----
    "identified": IdentifiedColumns,
}
```

#### IdentifiedColumns（`detect_columns` 输出，供预填与 overrides 覆盖）

```python
IdentifiedColumns = {
    "duration_col": str | None,
    "event_col": str | None,
    "outcome_col": str | None,   # 二分类/多分类结局列（logistic/subgroup 的 outcome）
    "label_col": str | None,     # ML 数值标签列（ml_* 的 label）
    "group_col": str | None,     # 分组列（table1/hypothesis/km 的 group）
    "exposure_col": str | None,  # 暴露/处理列（cox/subgroup/psm）
    "id_col": str | None,
    "numeric_cols": list[str],   # 连续变量（n_unique>10）
    "categorical_cols": list[str],
    "feature_cols": list[str],   # numeric_cols 剔除 id/duration/event/label（logistic/cox 的自变量）
}
```

#### Step（步骤链元素，§4.4）

```python
Step = {
    "order": int,                 # 1..N
    "kind": "task" | "sol" | "course" | "package",
    "id": str | int,              # task_id / sol_id / course code / package name
    "label": str,                 # 中文展示名
    "action": "run" | "view",     # task→run(跳向导预填)；sol/course/package→view(查看链接)
    "param_hint": dict,           # 仅 kind=="task" 且 action=="run" 时非空（§4.6 预填）
}
```

#### Gap（缺口，§4.5）

```python
Gap = {
    "type": str,            # 缺口类型：missing_event/missing_duration/.../sample_size/missing_ratio
    "severity": "blocker" | "warning",
    "message": str,         # 中文提示
}
```

#### Recommendation（单条推荐）

```python
Recommendation = {
    "type": str,            # 研究类型 code（§4.2）
    "label": str,           # 中文名（生存分析…）
    "confidence": float,    # score（累加权重）
    "executable": bool,     # 是否可执行（12 任务）
    "reasons": list[str],   # 命中的规则中文描述
    "steps": list[Step],
    "solutions": list[dict],# [{"id":14,"title":"..."}]
    "packages": list[str],  # ["medstat","medbio"]
    "courses": list[str],   # ["01-clinical-statistics"]
    "gaps": list[Gap],
}
```

### 3.2 服务层：`Advisor` 纯函数（可单测）

实现为 `app/advisor.py` 模块级纯函数（无类实例、无状态、无 I/O，除 sol 目录懒加载外）：

```python
# ---- 常量/数据表 ----
LEXICON: dict[str, list[str]]        # 7 类中英列名词表（§4.1）
RESEARCH_TYPES: list[dict]           # 10 主类型 + 2 仅库/参考（§4.2）
SOL_DEFAULT_MAP: dict[str, list[int]]# 研究类型 → sol 编号（§4.7 兜底）
SOL_RULES: list[tuple[str, list[str]]]  # (type, 关键词[]) 有序，用于 slug/标题归类
STEP_TEMPLATES: dict[str, list]      # 可执行类型 → 步骤链（§4.4）
GAP_RULES: dict[str, dict]           # 类型 → 输入要求 + 缺口文案（§4.5）

# ---- 纯函数签名 ----
def _norm(name: str) -> str: ...                          # 列名归一化（lower + 去空白）
def _match(name: str, keywords: list[str]) -> bool: ...   # 子串命中（大小写不敏感）
def detect_columns(columns: list[dict], rows: int) -> dict: ...  # → IdentifiedColumns
def build_profile(columns: list[dict], rows: int, overrides: dict | None = None) -> dict: ...  # → Profile
def score_types(profile: dict) -> tuple[dict[str, float], dict[str, list[str]]]: ...  # (scores, reasons)
def build_steps(code: str, profile: dict) -> list[dict]: ...  # → list[Step]
def build_gaps(code: str, profile: dict) -> list[dict]: ...   # → list[Gap]
def global_gaps(profile: dict) -> list[dict]: ...             # 样本量/缺失率全局缺口
def classify_sol(slug: str, readme_title: str) -> list[str]: ...  # 确定性 sol 归类
def load_sol_catalog() -> dict[int, dict]: ...                # 懒加载 + 进程内缓存 {id:{slug,title,types}}
def sols_for_type(code: str) -> list[dict]: ...               # → [{"id","title"}]
def recommend(columns: list[dict], rows: int, overrides: dict | None = None) -> dict: ...
```

**`overrides` 字段语义（拍板决策 #3）**：

```python
overrides = {"outcome": "col_a", "duration": "col_b", "event": "col_c", "group": "col_d"}
# 四个字段均可选；传入即覆盖 build_profile 自动识别的对应列，并联动修正布尔特征：
#   outcome  → identified.outcome_col = 该列；若该列 n_unique==2 → has_binary_label=True
#   duration → identified.duration_col = 该列；has_duration=True
#   event    → identified.event_col  = 该列；has_event=True
#   group    → identified.group_col  = 该列；has_group=True
```

### 3.3 sol 归类器（确定性算法，§4.7）

**输入**：`slug`（目录名，如 `sol14.radiomics-single_multi_center-survival_analysis-clinical`）+ `readme_title`（README 首行标题，`/api/solutions` 现返回的中文 title）。

**算法（严格优先级，可单测）**：

```
classify_sol(slug, readme_title):
  1. 归一化 slug（lowercase，按 . - _ 切分为词元），拼接成一段文本
  2. 按 SOL_RULES 有序遍历（pathology → segmentation → text-nlp → radiomics → deep-learning → multimodal → survival）
     - 命中关键词 → 追加该 type 到 tags[]（多标签，可同时命中多个）
  3. 若 tags 为空，对 readme_title 重复步骤 2（标题中文关键词：组学/影像组学/生境/病理/分割/报告/NLP/多模态/融合/生存/预后/深度学习）
  4. 若 tags 仍为空，查 SOL_DEFAULT_MAP（§4.7 默认映射表，反向：sol 号 → 类型）
  5. 若仍为空 → 兜底 `["multimodal"]`
  6. 去重、保序返回 tags（保证确定性与可解释性）
```

**关键词表 `SOL_RULES`（有序，命中即加标签，多标签叠加）**：

| 顺序 | type | 关键词（slug/标题） |
|---|---|---|
| 1 | `pathology` | pathology / 病理 / HE / WSI / weakly_supervised |
| 2 | `segmentation` | auto_segmentation / segmentation / 分割 / mask |
| 3 | `text-nlp` | text / 报告 / NLP |
| 4 | `radiomics` | radiomics / habitat / 组学 / 影像组学 / 生境 |
| 5 | `deep-learning` | deep_transfer_learning / deep_learning / ZkeyNet / 2D / 2.5D / 3D / 深度学习 |
| 6 | `multimodal` | multiomics / multimodal / fusion / structured_data / transformer / 多模态 / 融合 |
| 7 | `survival` | survival / 生存 / 预后 / Cox |

**默认映射表 `SOL_DEFAULT_MAP`**（§4.7 兜底，与 PRD 逐字一致）：

```python
SOL_DEFAULT_MAP = {
    "radiomics":     [1,2,3,4,7,9,10,13,14,17,18,20,21,26,27,39],  # habitat(9/17/21) 本期并入 radiomics
    "deep-learning": [5,8,11,12,15,25,28,29,34,35,37,38],
    "pathology":     [6,16,19,23,30,31],
    "segmentation":  [22,36],
    "text-nlp":      [33],
    "multimodal":    [4,7,10,11,12,15,16,19,25,28,31,32,36,37,38],
    "survival":      [14,26,27,39],  # 交叉标签
}
```

> 注意：研究类型体系（§4.2）没有独立的 `habitat` 类型，生境（9/17/21）并入 `radiomics`。交叉 sol（14/26/27/39 同时 survival + radiomics）在 `tags` 中多标签，因此 `sols_for_type("survival")` 与 `sols_for_type("radiomics")` 都能命中它们。

**落地方式（已拍板：内部维护映射 + 启动懒加载）**：
- `load_sol_catalog()` 首调时扫描 `SOLUTIONS_DIR` 下 `sol\d+.*` 目录，读取 `slug` + README 标题，跑 `classify_sol`，结果缓存到模块级 `_SOL_CATALOG`。
- **不新增** `/api/advisor/sol-types` 端点（保持 API 最小面）。推荐响应里 `solutions` 直接返回 `{id,title}`，前端只做展示跳转。
- 不改 packages/solutions 的 README。

### 3.4 类图

```mermaid
classDiagram
    class Profile {
        +int rows
        +int n_cols
        +int n_numeric
        +int n_categorical
        +bool has_group
        +bool has_binary_label
        +bool has_multiclass_label
        +bool has_numeric_outcome
        +bool has_duration
        +bool has_event
        +bool has_exposure
        +bool has_id
        +bool has_date
        +bool has_text_col
        +bool has_image_ref
        +bool has_report_ref
        +bool has_genomic_ref
        +float missing_ratio
        +int n_missing_cols
        +bool small_sample
        +bool tiny_sample
        +str modality
        +IdentifiedColumns identified
    }
    class IdentifiedColumns {
        +str duration_col
        +str event_col
        +str outcome_col
        +str label_col
        +str group_col
        +str exposure_col
        +str id_col
        +list numeric_cols
        +list categorical_cols
        +list feature_cols
    }
    class Step {
        +int order
        +str kind
        +str id
        +str label
        +str action
        +dict param_hint
    }
    class Gap {
        +str type
        +str severity
        +str message
    }
    class Recommendation {
        +str type
        +str label
        +float confidence
        +bool executable
        +list reasons
        +list steps
        +list solutions
        +list packages
        +list courses
        +list gaps
    }
    class SolCatalogEntry {
        +int id
        +str slug
        +str title
        +list types
    }
    class Advisor {
        +detect_columns(columns, rows) IdentifiedColumns
        +build_profile(columns, rows, overrides) Profile
        +score_types(profile) tuple
        +build_steps(code, profile) list~Step~
        +build_gaps(code, profile) list~Gap~
        +global_gaps(profile) list~Gap~
        +classify_sol(slug, readme_title) list~str~
        +load_sol_catalog() dict~int,SolCatalogEntry~
        +sols_for_type(code) list
        +recommend(columns, rows, overrides) dict
    }
    Profile --> IdentifiedColumns : 包含
    Recommendation --> Step : 包含
    Recommendation --> Gap : 包含
    Recommendation --> SolCatalogEntry : solutions
    Advisor --> Profile : 构建
    Advisor --> Recommendation : 构建
    Advisor --> SolCatalogEntry : 归类
```

---

## 4. 程序调用流程

### 4.1 时序图（上传 → 画像 → 推荐 → 点击步骤 → 预填 → 运行）

```mermaid
sequenceDiagram
    participant U as 用户/浏览器
    participant FE as static/index.html
    participant WB as /api/workbench
    participant AD as /api/advisor
    participant EN as app.advisor
    participant PF as app.api.platform
    participant SOL as solutions/

    U->>FE: 选择文件上传
    FE->>WB: POST /api/workbench/upload
    WB->>WB: inspect_file → columns/rows
    WB-->>FE: file_id + columns + preview_rows

    FE->>AD: POST /api/advisor/recommend {file_id, overrides?}
    AD->>WB: inspect_file(file_id) → columns/rows
    AD->>EN: recommend(columns, rows, overrides)
    EN->>EN: build_profile → profile
    EN->>EN: score_types(profile) → (scores, reasons)
    EN->>EN: build_steps / build_gaps / global_gaps
    EN->>SOL: load_sol_catalog() 懒加载扫描 slug+README
    EN->>PF: COURSE_META / PACKAGE_META
    EN-->>AD: {profile, recommendations, references, gaps}
    AD-->>FE: 推荐报告 JSON

    FE->>FE: 渲染推荐卡片 + 缺口 + 画像校正下拉
    U->>FE: 点击可执行步骤 / 改画像下拉触发重算
    FE->>FE: wbStepClick → WB.task + WB.params=param_hint
    FE->>FE: wbGo(3) 配置向导预填

    U->>FE: 点击运行
    FE->>WB: POST /api/workbench/run {file_id, task_id, params}
    WB-->>FE: RunResult
```

### 4.2 关键流程说明

1. **上传**：复用现有 `/api/workbench/upload`（`save_upload` + `inspect_file`），不改。
2. **推荐**：前端进入「推荐报告」步骤后调 `POST /api/advisor/recommend`；后端 `inspect_file` 取 `columns/rows`，交给纯函数 `recommend()`。**纯读、不落库**。
3. **画像校正（P0 轻量版）**：前端 4 个下拉（结局/时间/事件/分组）改动后，把 `overrides` 传回 `recommend` 重算；后端 `build_profile` 用 overrides 覆盖 `detect_columns` 结果。
4. **点击步骤**：`kind=="task"` 的步骤点击 → 前端 `wbStepClick(task_id, param_hint)` 设置 `WB.task` + `WB.params`，跳转配置向导（原 step 2）并预填；`kind=="sol"/"course"/"package"` → `navTo('solutions'/'courses'/'packages')` 查看。
5. **运行**：复用 `/api/workbench/run`，不改。

---

## 5. 有序任务列表

> 4 个任务，按依赖排序；粒度「每任务一个模块/层次」，工程师可逐个执行。
> T03（测试）与 T04（前端）在 T02 完成后可并行。

| 任务 | 名称 | 产出文件 | 依赖 | 优先级 |
|---|---|---|---|---|
| **T01** | 后端规则引擎核心 | `app/advisor.py` | 无 | P0 |
| **T02** | 推荐 API + 路由注册 | `app/api/advisor.py`、`app/main.py` | T01 | P0 |
| **T03** | 单元测试 + 验收样例 | `tests/test_advisor.py` | T01、T02 | P0 |
| **T04** | 前端推荐报告视图 | `static/index.html` | T02 | P0 |

### T01 后端规则引擎核心（`app/advisor.py`）

**范围**：一次性实现 §3 全部数据表与纯函数。

- `LEXICON` 7 类词表（§4.1 逐字落地）
- `RESEARCH_TYPES` 12 类型（§4.2 逐字落地：10 主类型 + knowledge-graph/causal 仅库参考）
- `SOL_DEFAULT_MAP` + `SOL_RULES`（§4.7）
- `STEP_TEMPLATES`（§4.4 四条可执行链 + 参考链）
- `GAP_RULES`（§4.5）
- `detect_columns` / `build_profile` / `score_types`（含 reasons）/ `build_steps` / `build_gaps` / `global_gaps` / `classify_sol` / `load_sol_catalog` / `sols_for_type` / `recommend`

**验收锚点**（供 T03 断言）：
- `build_profile` 对 demo_clinical.csv 的 columns（含 `duration`+`event`+`label`+`group`+`feature_1..8`）→ `has_duration=True and has_event=True and has_binary_label=True`
- `score_types` 对「duration+event」画像 → `survival` 置信度最高（0.9）
- `score_types` 对「二分类 label」画像 → `clinical-modeling` 命中（0.8）

### T02 推荐 API + 路由注册

**范围**：
- `app/api/advisor.py`：`RecommendRequest(BaseModel)`（`file_id: str`、`overrides: dict = {}`），`POST /advisor/recommend` → `inspect_file` → `recommend()` → 组装 `{ok, file_id, profile, recommendations, references, gaps}`
- `app/main.py`：import + `include_router`

**响应结构**（在 §6 基础上新增 `references`，见 §7 共享知识）：

```jsonc
{
  "ok": true, "file_id": "...",
  "profile": {...},
  "recommendations": [ /* score>=0.5 可执行，≤3 条，confidence 降序 */ ],
  "references":     [ /* 参考类型 score>0，executable:false，默认折叠 */ ],
  "gaps":           [ /* 全局缺口 */ ]
}
```

### T03 单元测试 + 验收样例（`tests/test_advisor.py`）

**范围**（QA 与工程师共用）：
- 固定画像样例断言（纯函数，无需起服务器）：
  - duration+event → survival 置信度最高
  - 二分类 label → clinical-modeling 命中
  - 纯表格（无影像/文本引用列）→ radiomics/pathology/text-nlp 归 `references` 且带 blocker 缺口
- API 冒烟：`_upload()` 后 `POST /api/advisor/recommend`，断言 `ok`、`recommendations` 非空、`profile.rows==200`、确定性（两次结果一致）
- sol 归类：`classify_sol("sol14.radiomics-...-survival_analysis-clinical", ...)` 断言含 `radiomics` 与 `survival` 两标签
- `build_steps` / `build_gaps` / `global_gaps` 结构断言

### T04 前端推荐报告视图（`static/index.html`）

**范围**（见 §4.6 细节）：
- `WB` 状态加 `advisor` 对象
- 步骤条改为 4 步：`['数据上传','推荐报告','分析配置','结果']`
- 新增 `wbStep2Html()`（推荐报告），原配置/结果视图后移为 step3/step4
- 上传成功后进入推荐步骤并 `loadAdvisor()`
- 画像校正 4 下拉 + `overrides` 重算
- 步骤点击预填（`wbStepClick`）、「跳过推荐」保持旧流程

---

## 6. 依赖包

**零新增**。仅使用：
- `stdlib`（re / pathlib / functools 缓存）
- `pandas`（已存在于 `pyproject.toml`，`analysis_service.py` 已使用）
- `fastapi` / `pydantic`（路由层，已存在）

---

## 7. 共享知识（跨文件约定）

1. **置信度阈值**：`score >= 0.5` 进 `recommendations`（主推荐，≤3 条）；`0 < score < 0.5` 进 `references`（扩展/参考，默认折叠）。
2. **reasons 中文文案**（前端与测试对齐，一字不差）：
   - survival 0.9：`检测到生存时间列 + 事件列`
   - survival 0.4：`仅检测到生存时间列，缺事件指示列`
   - clinical-modeling 二分类：`检测到二分类结局列`
   - clinical-modeling 数值：`检测到数值结局列`
   - clinical-modeling 暴露：`检测到暴露/处理列（触发亚组/PSM）`
   - ml-tabular 二分类：`二分类标签 + ≥2 数值特征`
   - ml-tabular 多分类：`多分类标签`
   - descriptive baseline：`基础描述统计（恒可用）`
   - descriptive 强化：`仅检测到分组变量、无明确结局，建议先做描述统计`
   - radiomics：`检测到影像引用列`
   - deep-learning：`检测到影像引用列（深度学习）`
   - segmentation：`检测到影像/mask 引用列`
   - text-nlp：`检测到报告/文本列`
   - multimodal：`同时命中影像 + 报告/组学引用列`
3. **kind 枚举**：`task | sol | course | package`；**action 枚举**：`run | view`。
4. **overrides 字段**：`{outcome, duration, event, group}` 四键均可选，覆盖自动识别；传入后重算画像与推荐。
5. **列名匹配**：`_norm` 统一 lower + 去空白，`_match` 子串命中（中英混排）。
6. **sol 归类缓存**：`load_sol_catalog()` 进程内懒加载 + 缓存，启动不预扫描；因 solutions/ 不常变，进程生命周期内不失效。
7. **响应双数组**：`recommendations`（可执行主推荐）+ `references`（参考/扩展），两者元素 schema 一致，用 `executable` 区分；前端折叠 `references`。
8. **确定性**：全程无 random、无 LLM、无时间戳依赖；同一 `columns/rows/overrides` 必得同一结果。
9. **不破坏旧流程**：「跳过推荐」直接进配置向导，旧三步向导逻辑（上传→配置→结果）仅重编号（step 2→3、3→4），其余不动。

---

## 8. 待明确事项（少而关键）

1. **sol24 归类**：`sol24.environmental_exposure-trajectory-spatiotemporal-association` 未出现在 §4.7 默认映射表，slug 也无命中关键词 → 落 multimodal 兜底。是否应归 `causal`（时序/暴露关联）待 PM 确认；**不阻塞本期**（仅影响该 sol 的参考归类展示）。
2. **ML `label_col` 识别启发式**：纯表格无列名提示时，`label_col` 优先取二分类结局列，否则取最后一个连续数值列。建议 P1 用真实样例标定；本期满足 demo_clinical.csv（含 `label` 列）即可。
3. **响应体 `references` 数组**：本文默认 `recommendations` + `references` 双数组（贴合 §4.3/§5 折叠交互）。若需严格贴合 §6 单数组，可并入 `recommendations` 用 `executable:false` 区分，二选一即可，前端仅需读 `executable`。
