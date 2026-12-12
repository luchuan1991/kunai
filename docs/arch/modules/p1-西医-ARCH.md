# kunai 体验层 P1 西医两项 · 系统设计 + 有序任务分解

> 作者：架构师 · 高见远
> 日期：2026-08
> 依据：`docs/benchmark-融入方案.md` §3 表格 #5、#6 的「融入方式」列 + 现场核对 `E:\kunai` 现有代码
> 范围：全西医、无数据源 blocker。两项目标：①课题项目管理 + 任务拆解/进度跟踪 ②端到端示例数据 + 教学教程（3 步上手）

---

## 0. 结论先行

1. 两项都落在**「编排/交付体验」层**：kunai 的算法（medstat 18 模块、medml、12 个 analysis 任务、skill 执行器、102 章资产库、6 门课程）已齐备，本期只补「把单个分析任务组织成可跟踪的课题」+「把 12 任务配齐可跑示例与图文教程」两块工程短板。**不重造算法、不引入数据库、不引入重框架。**

2. **零新增第三方依赖**。课题存储沿用本地 `var/projects/<id>/project.json` + 阶段状态 JSON（与现有 `var/analysis/<run_id>/manifest.json` 的 JSON 落盘风格一致）；教程用 Markdown 手写 + 后端极简 md→HTML 转换（纯字符串模板，与 report_service 的「纯模板拼装」哲学一致），前端复用已 vendor 的 ECharts。

3. 三条关键复用线：
   - **#5 课题管理**：状态机**参照** `app/clinical.py` 的 `TASK_TRANSITIONS`（`queued→running→…` 白名单迁移）与 `app/execution.py` 的「登记 spec → dispatch → 回写状态」模式；阶段挂载**复用** `app/analysis_service.run_analysis()`（12 任务，file_id/task_id/params → run_id）+ `app/api/skill_executor.py::SkillExecutorService`（skill 挂载 → 生成 workbuddy 指令/深链，人工执行步骤）；阶段模板**参照** `app/api/clinical_workflow.py` 的 13 阶段「阶段→skill→包/方案」结构。
   - **#6 示例+教程**：示例数据**增强** `static/sample/demo_clinical.csv`（仅补一个 `treatment` 数值列即可覆盖全部 12 任务）；教程**复用** `app/analysis_registry.py` 的 task `desc`/`param_schema`（任务说明与参数口径唯一事实来源）+ 102 章资产库 `docs/医学AI通用技术资产库.md` 条目 + `courses/` 6 课程；前端**复用** `static/index.html` 现有 `kbModal`（章节弹窗）/`wbUseSample()`/`wbStep3Html()` 机制。

4. **合规红线**：课题 `project.json` 只存「去标识化元数据 + file_id/run_id 引用 + 阶段状态」，**不落原始患者数据**；示例数据全部为合成数据（沿用 demo_clinical.csv 的合成列设计，无真实病例），符合课程体系「只用公开/合成数据」铁律。

---

## 1. 实现方案总览（两项各自方案 + 为何复用现有资产）

### #5 课题项目管理 + 任务拆解/进度跟踪

**方案**：新增 `app/projects.py`（ProjectStore：课题实体 + 状态机 + 阶段挂载 + 进度汇总）+ `app/api/projects.py`（REST 路由）+ 前端「课题看板」页。

- **课题实体**（`Project`）字段：`id / name(课题名) / goal(目标) / cohort(队列) / members(成员) / stages(阶段) / status(状态) / outputs(产物引用) / created_at / updated_at`。目标、队列、成员均为轻量描述字段（队列 = 描述 + 样本量 + 数据来源，成员 = 姓名 + 角色 PI/临床/统计）。
- **课题状态机**（`PROJECT_STATUS_FLOW`，白名单迁移，参照 `app/clinical.py` 的 `TASK_TRANSITIONS` 写法）：

  ```
  筹备(preparation) → 数据准备(data_preparation) → 分析中(analyzing) → 撰写(writing) → 完成(completed)
                       ↑___________可回退___________↑___________可回退___________↑
  任一非终态 → 取消(cancelled)；completed / cancelled 为终态（不可再迁）
  ```

- **阶段挂载**（`Stage.mounts`，每个阶段可挂 0..n 个「挂载点」，两种 kind）：
  1. `kind="analysis"`：绑定 `task_id`（来自 `analysis_registry` 12 任务）+ `file_id`（analysis 工作台上传）+ `params`。执行时后端调用 `analysis_service.run_analysis(file_id, task_id, params)` → 得到 `run_id`，把 `run_id`/产物登记回阶段，阶段状态置 `done`。**这复用 12 任务的既有白名单执行链（校验→spec→worker 子进程→manifest），不新建执行通道。**
  2. `kind="skill"`：绑定 `skill_path`（如 `clinical-research-stats-workbench`）。**不**由后端执行，而是复用 `SkillExecutorService.resolve()/build_command()/build_deep_link()` 生成调用指令 + `workbuddy://` 深链，由用户在本机 WorkBuddy 人工完成（科研写作/文献/选题等非算法阶段）。
- **进度跟踪**：项目级进度 = 已完成阶段数 / 总阶段数；阶段级进度 = 已完成挂载数 / 总挂载数；详情页展示每阶段状态徽标 + 关联 run_id 产物（点击跳转现有 `/api/workbench/result/<run_id>`）。
- **存储**：`var/projects/<project_id>/project.json`（单文件即一个课题的完整快照，原子写覆盖）。**不引入 SQLite**——理由：课题是低频、单机、单用户的「轻量元数据」，JSON 文件足够且与现有 `manifest.json/spec.json/provenance.json` 风格统一、可 git 备份、可人工检视；SQLite 仅在「多用户并发 + 事务审计」时才有收益（现有 `app/clinical.py` 已示范 SQLite 用法，若后续要协作/审计可平滑迁移，见 §8）。
- **前端**：新增导航「课题看板」（`data-page="projects"`），列表 + 详情 + 阶段进度条 + 关联任务；**复用现有工作台 UI**（`card/chip/btn/table` 样式类 + `navTo()`/`api()` 助手 + ECharts 进度条可用纯 DOM 进度条即可，无需 ECharts）。

**为何复用**：分析执行链、skill 执行器、13 阶段模板、clinical 状态机四块现成资产拼起来就是课题管理，本期只补「Project/Stage 实体 + JSON 落盘 + 看板 UI」这一层薄胶水。

**验收锚点**：能建一个含 3 个阶段的课题 → 给「统计分析」阶段挂一个 `analysis` 挂载（task_id=logistic + 示例 file_id）并一键跑通 → 阶段变 `done`、进度条推进、能看到 run_id 产物链接；给「选题」阶段挂 `skill` 挂载，点开能生成 workbuddy 指令。

---

### #6 端到端示例数据 + 教学教程（3 步上手）

**方案**：增强示例数据 + 新增「教程服务 + 教程内容 + 前端入口」三件套。

- **示例数据**：**增强 `static/sample/demo_clinical.csv`**——现有 200 行 × 16 列（`id, age, sex, bmi, group, duration, event, label, feature_1..feature_8`）已覆盖 10/12 任务，**仅缺 PSM/subgroup 所需的数值型 `treatment`(0/1) 列**，补一列即可让 **一个文件跑通全部 12 任务**（合成数据，与现有列设计一致）。新增 `static/sample/manifest.json` 把「12 任务 → 示例文件 + 推荐默认参数 + 教程 id」固化下来，供前端「一键载入示例并预填参数」。**不搞 12 个重复 CSV**（12 个文件与现有 demo 高度重复且难维护），用「1 个全量示例 + 每任务推荐参数」达到同等效果（详见 §8 待确认）。

  | task_id | 任务 | 必填参数（registry） | 示例列（增强后 demo_clinical.csv） |
  |---------|------|---------------------|-----------------------------------|
  | descriptive | 描述统计+正态性 | continuous/categorical（可选） | age/bmi + sex/group |
  | table1 | 三线表 | group_col | group |
  | hypothesis | 假设检验 | group_col | group |
  | logistic | 逻辑回归 | outcome(CAT)+features | label + age/bmi/feature_* |
  | cox | Cox+列线图 | duration+event+exposure(NUM) | duration+event+age(暴露) |
  | km | KM 曲线 | duration+event+group | duration+event+group |
  | psm | PSM | treatment(NUM)+covariates(NUM) | **treatment(新增)**+age/bmi |
  | subgroup | 亚组森林图 | outcome(NUM)+treatment(NUM)+subgroup_var(CAT) | label+treatment+sex |
  | ml_feature_select | 特征筛选 | label(NUM)+features(NUM) | label+feature_1..8 |
  | ml_model | 结构化建模 | label+features | label+feature_1..8 |
  | ml_evaluate | 模型评估 | label+features | label+feature_1..8 |
  | ml_interpretability | 可解释性 | label+features | label+feature_1..8 |

- **影像 demo 数据**：**本期不做**。理由：①影像 demo（DICOM/NIfTI）体积大（数百 MB~GB 级），会显著膨胀仓库与 `static/`；②影像组学工作台（`page-radiomics`）已有独立的输入/CLI 通道，与本期「统计+ML 12 任务示例」目标不同；③黄sir 式影像教程需配套 DICOM 去标识化与数据授权。建议 P2 与影像组学工作台联动时再做（见 §8）。
- **教程内容**：`docs/教程/` 下**每个任务一篇**「3 步上手」中文图文教程（`<task_id>.md`）+ 1 个 `README.md` 总览。每篇固定四段：
  1. **第 1 步 · 准备数据**（载入示例 demo_clinical.csv → 如何选列）；
  2. **第 2 步 · 配置参数**（默认参数表，直接摘自 `analysis_registry` 的 `param_schema`）；
  3. **第 3 步 · 运行 & 看结果**（产物说明 + 结果解读 + 常见坑）；
  4. **扩展阅读**（引用 102 章资产库对应章节号 + `courses/` 对应模块，如 descriptive → 资产库第 2 章「临床预测模型方法论」/第 57 章「临床数据清洗」+ 课程 `01-clinical-statistics`）。
- **教程服务**：`app/tutorials.py`（`TutorialService`）读 `docs/教程/<task_id>.md`，合并 `analysis_registry.get_task(task_id)` 的 `label/desc/param_schema` 与 `static/sample/manifest.json` 的推荐参数，输出结构化 JSON + 极简 md→HTML（纯字符串模板，不引入 marked/jinja2）。API `GET /api/tutorials`（列表）+ `GET /api/tutorials/{task_id}`（单篇）。
- **前端入口**：分析工作台「任务选择」步骤（step3）每张任务卡加「📖 教程」「⚡ 载入示例」两个按钮；「载入示例」复用 `wbUseSample()` 逻辑但按 `manifest.json` 预填该任务的默认参数并选中该任务；「教程」弹窗复用 `kbModal`（章节弹窗）样式展示图文。**视频后置**（制作成本高、非代码，本期不产出）。

**教程存放位置：`docs/教程/`（即 `webapp/docs/教程/`，仓库相对路径 `webapp/docs/教程/`）**，不放 `static/guide/`。理由：①教程是**内容资产**，与 102 章资产库同属「知识」定位，放 docs 语义清晰；②`static/` 是纯前端静态资源目录，教程需要后端 `tutorials.py` 解析合并 registry/manifest 后再渲染（有逻辑，非纯静态）；③与现有 `app/api/knowledge.py` 读取 `docs/医学AI通用技术资产库.md` 的「知识从 docs 读、API 渲染」模式一致。

**验收锚点**：工作台任选一个任务，点「载入示例」能一键填好默认参数并跑出结果；点「教程」能看到中文 3 步图文 + 资产库/课程引用；12 个任务各自都能用 `demo_clinical.csv`（增强后）跑通。

---

## 2. 文件列表（新增 / 修改）

> 路径统一以 **kunai 仓库根 `E:\kunai`** 为基准（`webapp/...` 与 `docs/...`/`packages/...` 同级）。

### 2.1 新增

| # | 相对路径 | 职责 |
|---|----------|------|
| 1 | `webapp/app/projects.py` | `ProjectStore`：课题/阶段 JSON 读写 + 状态机校验 + 阶段挂载 + `run_analysis_mount()`（复用 run_analysis）+ 进度汇总 |
| 2 | `webapp/app/api/projects.py` | `/api/projects` CRUD + `/api/projects/{id}/stages` + `.../run` 路由 |
| 3 | `webapp/app/tutorials.py` | `TutorialService`：读 `docs/教程/*.md` + 合并 registry/manifest + 极简 md→HTML |
| 4 | `webapp/app/api/tutorials.py` | `GET /api/tutorials` + `GET /api/tutorials/{task_id}` 路由 |
| 5 | `webapp/static/sample/manifest.json` | 示例清单：12 任务 → 示例文件 + 推荐默认参数 + 教程 id（schema `kunai.sample.v1`） |
| 6 | `webapp/docs/教程/README.md` | 教程总览 + 编号约定 + 3 步上手通用模板 |
| 7 | `webapp/docs/教程/<task_id>.md` × 12 | 每任务一篇「3 步上手」中文图文教程（descriptive/table1/hypothesis/logistic/cox/km/psm/subgroup/ml_feature_select/ml_model/ml_evaluate/ml_interpretability） |

### 2.2 修改

| # | 相对路径 | 改动 |
|---|----------|------|
| 8 | `webapp/app/config.py` | 新增常量 `PROJECTS_DIR = VAR_DIR / "projects"`、`SAMPLE_MANIFEST_FILENAME = "manifest.json"`、`TUTORIALS_DIR = BASE_DIR / "docs" / "教程"` |
| 9 | `webapp/app/main.py` | 注册 `projects`、`tutorials` 两个 router |
| 10 | `webapp/app/api/workbench.py` | 扩展示例端点：`GET /sample/{name}`（按名下载任意示例文件，复用 `/sample` 兼容默认 demo） |
| 11 | `webapp/static/sample/demo_clinical.csv` | 增强：新增 `treatment`(0/1 数值) 列（与 `group` 同源：Treatment→1, Control→0），使 12 任务全可跑 |
| 12 | `webapp/static/index.html` | 前端：新增「课题看板」nav + page + JS（`loadProjects/renderProjects/…`）；工作台任务卡加「📖 教程 / ⚡ 载入示例」入口 + 教程弹窗（复用 kbModal） |

> 说明：`docs/教程/*.md` 逐篇由工程师在 T04 编写（正文从 `analysis_registry` 的 `desc/param_schema` 派生 + 补 3 步操作与结果解读，引用资产库/课程）。

---

## 3. 数据结构与接口

### 3.1 类图（classDiagram）

```mermaid
classDiagram
    class Project {
        +schema str
        +id str
        +name str
        +goal str
        +cohort dict
        +members list
        +status str
        +stages list
        +outputs list
        +created_at str
        +updated_at str
    }
    class Stage {
        +id str
        +name str
        +order int
        +status str
        +mounts list
        +outputs list
        +note str
    }
    class Mount {
        +kind str
        +task_id str
        +file_id str
        +params dict
        +run_id str
        +skill_path str
    }
    class ProjectStore {
        +PROJECT_STATUS_FLOW dict
        +STAGE_STATUS_FLOW dict
        +create(data) dict
        +list() list
        +get(pid) dict
        +update(pid, patch) dict
        +delete(pid) None
        +add_stage(pid, data) dict
        +update_stage(pid, sid, patch) dict
        +run_analysis_mount(pid, sid, mount_index) dict
        +progress(pid) dict
        -_read(pid) dict
        -_write(project) None
        -_transition_project(p, new_status) None
    }
    class TutorialService {
        +list() list
        +get(task_id) dict
        +manifest() dict
        -_load_md(task_id) str
        -_md_to_html(md) str
    }
    class SampleManifest {
        +schema str
        +files list
        +tasks dict
    }
    class AnalysisService {
        +run_analysis(file_id, task_id, params, actor) dict
    }
    class SkillExecutorService {
        +resolve() None
        +build_command(goal, material, files) str
        +build_deep_link(command, goal, material, files) str
    }

    Project "1" *-- "n" Stage : contains
    Stage "1" *-- "n" Mount : contains
    ProjectStore ..> Project : read/write JSON
    ProjectStore ..> AnalysisService : analysis mount 复用 run_analysis
    ProjectStore ..> SkillExecutorService : skill mount 复用 生成指令
    TutorialService ..> SampleManifest : 读取推荐参数
    TutorialService ..> AnalysisService : 读取 registry task meta
```

### 3.2 关键数据结构（schema）

**#5 Project 快照（`var/projects/<project_id>/project.json`，schema `kunai.project.v1`）**：

```json
{
  "schema": "kunai.project.v1",
  "id": "prj_9f2c1e8a4b6d",
  "name": "某肿瘤预后预测模型研究",
  "goal": "构建并验证基于临床+影像特征的 1 年生存预测模型",
  "cohort": {"description": "回顾性队列", "n": 300, "source": "去标识化临床表"},
  "members": [{"name": "张三", "role": "PI"}, {"name": "李四", "role": "统计"}],
  "status": "analyzing",
  "stages": [
    {
      "id": "stg_a1b2c3", "name": "数据准备", "order": 1, "status": "done",
      "mounts": [
        {"kind": "analysis", "task_id": "descriptive", "file_id": "0f1e2d3c", "params": {"continuous_cols": ["age","bmi"], "categorical_cols": ["sex","group"]}, "run_id": "a1b2c3d4"}
      ],
      "outputs": ["var/analysis/a1b2c3d4/..."], "note": ""
    },
    {
      "id": "stg_d4e5f6", "name": "统计分析", "order": 2, "status": "running",
      "mounts": [
        {"kind": "analysis", "task_id": "logistic", "file_id": "0f1e2d3c", "params": {"outcome": "label", "features": ["age","bmi"]}, "run_id": null}
      ]
    },
    {
      "id": "stg_g7h8i9", "name": "论文写作", "order": 3, "status": "pending",
      "mounts": [
        {"kind": "skill", "skill_path": "clinical-research-manuscript-writing"}
      ]
    }
  ],
  "outputs": [],
  "created_at": "2026-08-17T10:00:00Z",
  "updated_at": "2026-08-17T11:00:00Z"
}
```

**状态机常量（`app/projects.py` 顶部，白名单迁移，参照 `app/clinical.py::TASK_TRANSITIONS`）**：

```python
PROJECT_STATUS_FLOW = {
    "preparation":      {"data_preparation", "cancelled"},
    "data_preparation": {"analyzing", "preparation", "cancelled"},
    "analyzing":        {"writing", "data_preparation", "cancelled"},
    "writing":          {"completed", "analyzing", "cancelled"},
    "completed":        set(),
    "cancelled":        set(),
}
STAGE_STATUS_FLOW = {
    "pending": {"running", "skipped"},
    "running": {"done", "failed"},
    "done":    set(),
    "failed":  {"pending"},   # 允许重跑
    "skipped": set(),
}
```

**#5 项目 API（`app/api/projects.py`，前缀 `/api/projects`）**：

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/projects` | 建课题（body：name/goal/cohort/members/stages?）→ 201 返回 project |
| GET | `/api/projects` | 列表（仅摘要：id/name/status/进度/阶段数，不含全量 stages） |
| GET | `/api/projects/{id}` | 详情（含 stages + progress 汇总） |
| PATCH | `/api/projects/{id}` | 更新 name/goal/cohort/members/status（status 走状态机校验） |
| DELETE | `/api/projects/{id}` | 删除课题（仅删 project.json，不删其引用的 analysis 产物） |
| POST | `/api/projects/{id}/stages` | 新增阶段（name/order/mounts） |
| PATCH | `/api/projects/{id}/stages/{stage_id}` | 更新阶段（status/note/mounts，status 走阶段状态机） |
| POST | `/api/projects/{id}/stages/{stage_id}/run` | 运行阶段内某 analysis 挂载（body：`mount_index` 或 `task_id`）→ 返回 manifest |
| GET | `/api/projects/{id}/progress` | 进度汇总（项目进度 + 各阶段状态 + 产物 run_id 列表） |

- `POST .../run` 内部：取挂载点 `{task_id, file_id, params}` → 调 `analysis_service.run_analysis(file_id, task_id, params, actor="project")` → 成功则把 `run_id` 写入该挂载点、阶段 `status="done"`；失败则阶段 `status="failed"` + 记录错误。
- skill 挂载**不经后端执行**，前端对 `kind="skill"` 的挂载点调用现有 `POST /api/skill/execute` 拿 `command`/`deep_link`。

**#6 示例清单（`static/sample/manifest.json`，schema `kunai.sample.v1`）**：

```json
{
  "schema": "kunai.sample.v1",
  "files": [
    {"name": "demo_clinical.csv", "desc": "通用合成临床示例（200 例，覆盖全部 12 任务）", "rows": 200}
  ],
  "tasks": {
    "descriptive": {"sample": "demo_clinical.csv", "tutorial": "descriptive",
      "params": {"continuous_cols": ["age","bmi"], "categorical_cols": ["sex","group"]}},
    "logistic": {"sample": "demo_clinical.csv", "tutorial": "logistic",
      "params": {"outcome": "label", "features": ["age","bmi","feature_1","feature_2"]}}
  }
}
```

**#6 教程 API（`app/api/tutorials.py`，前缀 `/api/tutorials`）**：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/tutorials` | 列表：12 条 `{task_id, label, track, sample, params, summary}` |
| GET | `/api/tutorials/{task_id}` | 单篇：`{task_id, label, desc, html, params, sample, references[]}`（`html` 为极简 md→HTML 结果，`references` 为资产库章节号 + 课程模块） |

**#6 示例下载端点（扩展 `app/api/workbench.py`）**：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/workbench/sample` | 保留：返回 `demo_clinical.csv`（向后兼容现有 `wbUseSample()`） |
| GET | `/api/workbench/sample/{name}` | 新增：按名下载 `static/sample/<name>`（白名单校验，防穿越） |

---

## 4. 程序调用流程（时序图）

```mermaid
sequenceDiagram
    participant U as 用户/前端
    participant PA as ProjectsAPI
    participant PS as ProjectStore
    participant AS as AnalysisService
    participant W as Worker(子进程)
    participant FS as var/projects/<id>/project.json
    participant SE as SkillExecutorService

    Note over U,FS: ① 建课题
    U->>PA: POST /api/projects {name, goal, cohort, members}
    PA->>PS: create(data)
    PS->>FS: 写 project.json (status=preparation)
    PS-->>PA: project
    PA-->>U: 201 project

    Note over U,FS: ② 挂阶段
    U->>PA: POST /api/projects/{id}/stages {name, order, mounts}
    PA->>PS: add_stage(pid, data)
    PS->>FS: 追加 stage (status=pending)
    PS-->>PA: project
    PA-->>U: project

    Note over U,FS: ③ 跑 analysis 挂载 → 更新进度
    U->>PA: POST /api/projects/{id}/stages/{sid}/run {mount_index}
    PA->>PS: run_analysis_mount(pid, sid, idx)
    PS->>AS: run_analysis(file_id, task_id, params, actor="project")
    AS->>W: 子进程 app.analysis_worker(spec.json)
    W-->>AS: manifest.json (artifacts + status)
    AS-->>PS: manifest (run_id)
    PS->>FS: 写回 stage.status=done + mount.run_id + outputs
    PS-->>PA: manifest
    PA-->>U: 结果 + 阶段已推进

    Note over U,FS: ④ skill 挂载（人工步骤，后端不执行）
    U->>SE: POST /api/skill/execute {skill_path, goal, ...}
    SE-->>U: {command, deep_link} → 用户在 WorkBuddy 执行

    Note over U,FS: ⑤ 进度汇总
    U->>PA: GET /api/projects/{id}/progress
    PA->>PS: progress(pid)
    PS-->>PA: {done/total, stages[], runs[]}
    PA-->>U: 看板进度条
```

---

## 5. 有序任务列表（依赖排序，≤5 个）

| Task ID | 任务名 | 源文件（新增/修改，相对仓库根） | 依赖 | 优先级 |
|---------|--------|----------------------------------|------|--------|
| **T01** | 项目基础设施 + 共享约定 | 修改 `webapp/app/config.py`（+PROJECTS_DIR/SAMPLE_MANIFEST_FILENAME/TUTORIALS_DIR）；修改 `webapp/app/main.py`（注册 projects/tutorials router 骨架）；修改 `webapp/static/index.html`（「课题看板」nav + `page-projects` 骨架 + CRUMBS + 教程弹窗骨架）；新增 `webapp/docs/教程/README.md`（教程总览 + 编号约定） | — | P0 |
| **T02** | #5 课题项目管理 + 任务拆解（后端+前端） | 新增 `webapp/app/projects.py`；新增 `webapp/app/api/projects.py`；修改 `webapp/static/index.html`（课题看板列表/详情/阶段进度条/关联 run 渲染 + `run` 交互 + skill 挂载跳 skill_executor） | T01 | P1 |
| **T03** | #6 示例数据扩充 | 修改 `webapp/static/sample/demo_clinical.csv`（+treatment 列）；新增 `webapp/static/sample/manifest.json`（12 任务→示例+默认参数+教程 id）；修改 `webapp/app/api/workbench.py`（+`GET /sample/{name}`） | T01 | P1 |
| **T04** | #6 教学教程（内容+服务+前端入口） | 新增 `webapp/app/tutorials.py`；新增 `webapp/app/api/tutorials.py`；新增 `webapp/docs/教程/<task_id>.md` × 12；修改 `webapp/static/index.html`（任务卡「📖 教程 / ⚡ 载入示例」+ 教程弹窗 + 一键载入预填参数） | T01 | P1 |

> 说明：T02/T03/T04 互相独立（都只依赖 T01），可并行；依赖链最短，避免长串线性阻塞。T04 前端「载入示例」读取 `manifest.json`（T03 产物），如并行开发，T04 可先以任务内联默认参数实现、T03 合入后再切换为读 manifest——**建议 T03 先于 T04 合入**，但非硬依赖。

---

## 6. 依赖包

**结论：本期零新增第三方依赖。**

- 课题存储：stdlib `json/pathlib/uuid/datetime/typing` + 现有 `fastapi/pydantic`（路由层），无 SQLite/数据库。
- 教程 md→HTML：纯 Python 字符串模板（f-string + 正则，约 40 行，处理 `#/##` 标题、`-` 列表、`` ` `` 代码、`|` 表格、`**` 加粗、`>` 引用），**不引入 marked/markdown-it/jinja2**（与 report_service 的「纯模板拼装」哲学一致）。
- 前端图表：进度条用纯 DOM/CSS（无需 ECharts）；如需阶段甘特/雷达可复用已 vendor 的 ECharts（非新增）。
- 示例数据：合成 CSV 生成，无新库（生成脚本可用现有 pandas，非新增）。

---

## 7. 共享知识（跨文件约定）

1. **响应约定**：所有 API 成功返回业务 JSON 含 `ok: true`，失败抛 `HTTPException`（沿用 workbench/advisor 约定）；错误信息中文。
2. **项目状态枚举**（唯一事实来源 `app/projects.py` 顶部常量）：
   - 课题：`preparation / data_preparation / analyzing / writing / completed / cancelled`（迁移见 §3.2 `PROJECT_STATUS_FLOW`）；
   - 阶段：`pending / running / done / failed / skipped`（迁移见 `STAGE_STATUS_FLOW`）。
3. **存储路径约定**：
   - 课题：`var/projects/<project_id>/project.json`（`project_id = "prj_" + uuid4().hex[:12]`；阶段 `id = "stg_" + uuid4().hex[:6]`）；
   - **`var/projects/` 不受 14 天惰性清理影响**（`analysis_artifacts.cleanup_expired()` 只扫 `uploads/` 与 `analysis/`，课题元数据长期保留）；
   - 示例数据：`static/sample/`；教程：`webapp/docs/教程/`（后端 `TUTORIALS_DIR = BASE_DIR/"docs"/"教程"`）。
4. **示例数据命名**：主示例固定 `demo_clinical.csv`；新增示例一律 `<name>.csv`，并在 `static/sample/manifest.json` 的 `files[]` 登记；`manifest.json` 的 `tasks[task_id].sample` 引用文件名、`.params` 为可直接喂给 `/api/workbench/run` 的默认参数、`.tutorial` 为教程 id。
5. **教程编号**：教程文件命名 = `analysis_registry` 的 `task_id`（`descriptive/table1/hypothesis/logistic/cox/km/psm/subgroup/ml_feature_select/ml_model/ml_evaluate/ml_interpretability`）；每篇固定「3 步 + 扩展阅读」四段；`references` 引用格式：`{"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "01-clinical-statistics"}`。
6. **阶段挂载 kind 约定**：`analysis`（绑定 task_id/file_id/params/run_id，后端可执行）与 `skill`（绑定 skill_path，前端走 `/api/skill/execute` 人工执行）；`run_analysis_mount()` 一律 `actor="project"`。
7. **合规红线**：`project.json` 只存去标识化元数据 + `file_id/run_id` 引用，不落原始患者数据；示例数据全部合成，教程/示例严禁真实病例（对齐课程体系铁律）。
8. **路径安全**：`project_id/stage_id/file_id/run_id` 一律复用现有白名单校验（`[A-Za-z0-9_-]`），拒绝目录穿越；`GET /sample/{name}` 对 `name` 做 `Path(name).name` + 白名单 + 落点在 `STATIC_DIR/sample` 内校验。

---

## 8. 任务依赖图

```mermaid
graph TD
    T01[T01 基础设施+共享约定] --> T02[T02 #5 课题项目管理]
    T01 --> T03[T03 #6 示例数据扩充]
    T01 --> T04[T04 #6 教学教程]
    T03 -.建议先于.-> T04
```

---

## 9. 待明确事项（尽量少）

1. **「统计 8 + ML 4 各一个示例 CSV」的字面 vs 本设计**：本设计采用「1 个增强版 `demo_clinical.csv`（补 `treatment` 列）+ `manifest.json` 每任务默认参数」达到「12 任务全可跑通」；若要求**字面 12 个独立 CSV**，则需额外生成 12 个高度重复的文件（维护成本高、收益低）。**建议维持本设计**，请主理人确认。
2. **课题分析挂载引用 file_id 的存活期**：analysis 挂载引用的 `file_id` 指向 `var/uploads/`（受 14 天清理），清理后重跑该阶段会 404。MVP 可接受（课题多为短期连续操作）；若需长期可重跑，建议后续让挂载点支持「改用示例数据文件」或延长 retention。请确认边界。
3. **课题是否需要「成员协作/权限」**：本期 `members` 仅作展示字段（姓名+角色），无登录/多用户/审计。若需多人协作与审计，应迁移到 `app/clinical.py` 的 SQLite 审计模式（§0 已说明迁移路径）。**本期不做**，请确认。
4. **影像 demo 数据**：本期**明确不做**（体积大 + 与影像组学工作台不同通道），后置到 P2 与影像组学工作台联动。请确认。
5. **教程「视频」**：本期仅图文，视频后置（非代码、制作成本高）。请确认。

> 其余（课题不引入数据库/重框架、示例数据合成、教程中文 3 步、零新增依赖）已在主理人指令中锁定，无需再确认。
