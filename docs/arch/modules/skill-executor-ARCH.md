# Skill 执行器 · 系统架构设计 + 任务分解

> 项目：kunai 医学 AI 平台 · webapp
> 文档类型：系统架构设计（Architecture）+ 实现任务分解
> 版本：v1.1（增量更新：深链定稿 + 覆盖语义改合并覆盖 + 新增文件上传）
> 作者：架构师 · 高见远
> 上游输入：`docs/skill-executor-PRD.md`（v0.1，产品经理 · 许清楚）

---

## 0. 架构核心结论（TL;DR）

- **零大模型、零推理**：webapp 只做「发现 + 选择 + 配置 + 唤起 WorkBuddy」，所有执行能力委托给 WorkBuddy。
- **几乎零新增依赖**：后端主要用 Python 标准库（`pathlib`/`shutil`/`urllib.parse`/`re`），唯一新增 `python-multipart`（FastAPI 解析 multipart 文件上传必需）；前端沿用原生 JS + 现有 ECharts，不引入构建工具。
- **新增 1 个后端模块 + 4 个 API + 前端 1 个执行器弹窗**：
  - `POST /api/skill/execute` —— 生成调用指令（机制 C，核心主线）+ 深链（机制 A）
  - `POST /api/skill/upload` —— 上传材料文件（新增，MVP），指令以【材料文件】携带本机路径
  - `POST /api/skill/install/preflight` —— 安装前同名冲突探测（机制 B）
  - `POST /api/skill/install` —— 一键安装（机制 B，覆盖前二次确认）
- **安装 = 合并覆盖**（`copytree(dirs_exist_ok=True)`，SKILL.md + `agents/`/`references/`/`scripts/`/`static/` 等关联文件整目录并入），只覆盖同名文件、保留旧目录多出文件、不删除、不备份。
- **深链 `workbuddy://` 已确定**：`workbuddy://chat?skill=<名>&prompt=<指令>&source=kunai-webapp`；唤起仍属「尽力而为」，MVP 以「复制指令」为兜底主线。

---

## 1. 实现方案 + 框架选型

### 1.1 核心难点分析

| 难点 | 分析 | 对策 |
| --- | --- | --- |
| 指令生成不可依赖 LLM | webapp 被禁止接任何大模型 | 后端用**确定性字符串模板**拼接 `/技能名 + 诉求 + 上下文`，零推理成本 |
| 一键安装要搬「能力包」全量 | skill 目录普遍含 `agents/`、`references/`、`scripts/`、`static/`、`manifest.yaml`、`README.md` 等关联文件（已实测），仅拷 `SKILL.md` 会让 skill 失效 | 用 `shutil.copytree(dirs_exist_ok=True)` 合并复制，仅排除 `__pycache__`/`.git` 等开发垃圾 |
| 同名冲突不能破坏用户数据 | `~/.workbuddy/skills/` 已装 39 个 skill 且含 WorkBuddy 内部文件（`_archive/`、`*.json`） | preflight 探测 + 二次确认；**合并覆盖**只覆盖同名文件、不删除任何旧文件；**绝不触碰** skills 根目录的 WorkBuddy 内部文件 |
| 材料文件要能让 WorkBuddy 直接读 | 粘贴文本无法承载 PDF/docx/图片等；文件可能较大，塞进指令不现实 | 后端 `POST /api/skill/upload`（multipart）存到 `~/.workbuddy/kunai_uploads/`，指令里以【材料文件】附带**本机绝对路径**，让 WorkBuddy 直接读文件 |
| 路径安全 | `skill_path` 来自前端，存在路径穿越风险 | 严格复用 `skills.py` 的 `[A-Za-z0-9._-]+` 白名单校验 |
| 前端单文件、无构建 | `static/index.html`（1900 行）原生 JS + 内联 CSS，深色主题 | 全部前端改动内联进 `index.html`，复用现有 `.overlay/.modal/.btn/.card/.chip` 类 |

### 1.2 框架与库选型

- **后端**：沿用 **FastAPI**（现有 `app/main.py` 应用工厂 + `app/api/*.py` APIRouter 分组模式），新增一个 router 文件，不引入新框架。
- **数据校验**：沿用 **Pydantic**（FastAPI 自带）定义请求/响应 schema。
- **目录复制（合并覆盖）**：**`shutil.copytree(src, dst, dirs_exist_ok=True)`**，标准库，只覆盖同名文件、保留旧目录多出文件。
- **文件上传**：FastAPI **`UploadFile`** + **`python-multipart`**（解析 multipart form-data），文件落盘用标准库 `shutil.copyfileobj` 流式写入。
- **URL 编码**：**`urllib.parse.quote(s, safe='')`** 后端 / **`encodeURIComponent`** 前端。
- **前端**：**原生 JS**，无 React/Vite；剪贴板用 **`navigator.clipboard.writeText`**（`127.0.0.1` 为安全上下文，可直接用；降级方案见 §7）。

### 1.3 架构模式

保持现有「**APIRouter 分组 + 单文件前端**」结构不变：

```
app/api/skills.py          (已有)  发现/详情
app/api/skill_executor.py  (新增)  执行器：指令生成 + 文件上传 + 安装 + 深链
static/index.html          (已有)  新增执行器弹窗 + 入口按钮 + 交互 JS
```

### 1.4 `workbuddy://` 深链 URL Scheme 设计

**已确定方案（用户拍板）**：

```
workbuddy://chat?skill=<urlenc_skill_name>&prompt=<urlenc_full_command>&source=kunai-webapp
```

| 参数 | 含义 | 取值 | 编码 |
| --- | --- | --- | --- |
| `skill` | 技能名（slug，= 目录名，与 WorkBuddy 内 `/技能名` 触发名一致） | `nature-polishing`、`anndata` 等 | `urllib.parse.quote(s, safe='')` |
| `prompt` | 完整调用指令（= 复制指令内容），预填到 WorkBuddy 输入框 | `/nature-polishing 帮我润色…` | 同上，UTF-8，空格→`%20` |
| `source` | 来源标识（可选） | `kunai-webapp` | 字面量 |

**URL 拼接规则（后端 `build_deep_link`）**：

```python
from urllib.parse import quote
deep_link = f"workbuddy://chat?skill={quote(name, safe='')}&prompt={quote(command, safe='')}&source=kunai-webapp"
```

**关键取舍与降级**：

- `prompt` 携带**完整指令**（含材料文本与【材料文件】路径；文件路径短，通常不会超长）。但材料文本可能很长（URL 过长会被浏览器截断，约 2KB~8KB 上限）——因此：
  - 前端对 `command.length > 1500` 时提示「材料较长，深链仅携带诉求，完整材料请用『复制指令』后粘贴」，并把深链的 `prompt` 降级为 `/{技能名} {诉求}`（不带材料）。
- 深链是「**尽力而为**」的体验增强：前端点「打开 WorkBuddy」执行 `location.href = deep_link`，若无协议处理器（浏览器无响应/报错），回退到「复制指令」引导。**MVP 的可靠主线始终是「复制指令」**。

---

## 2. 文件列表及相对路径

> 相对路径基准 = `E:\kunai\webapp\`

| 文件 | 操作 | 说明 |
| --- | --- | --- |
| `app/api/skill_executor.py` | **新增** | 执行器路由：Pydantic 模型 + `SkillExecutorService` + 4 个 API 端点（execute/upload/install/preflight/install） |
| `app/config.py` | **修改** | 新增 `WORKBUDDY_SKILLS_DIR`、`KUNAI_UPLOADS_DIR`、`MAX_UPLOAD_MB` 常量（均支持环境变量覆盖） |
| `app/main.py` | **修改** | 导入并注册 `skill_executor_router` |
| `static/index.html` | **修改** | ① 列表卡片 + 详情弹窗加「▶ 执行」按钮；② 新增执行器弹窗 HTML；③ 新增交互 JS（生成/复制/深链/**上传**/安装/二次确认/引导/反馈）；④ 少量 `.exec-*` CSS |
| `pyproject.toml` | **修改** | `dependencies` 新增 `python-multipart>=0.0.5` |
| `docs/skill-executor-ARCH.md` | **新增** | 本文档 |
| `docs/arch/modules/skill-executor-sequence.mermaid` | **新增** | 时序图（抽取） |
| `docs/arch/modules/skill-executor-class.mermaid` | **新增** | 类图（抽取） |

**不改动**：`app/api/skills.py`（只 import 其常量与解析规则，不修改）、`config.yaml`（不新增配置项）、`docs/skill-executor-PRD.md`。

---

## 3. 数据结构和接口

### 3.1 类图

```mermaid
classDiagram
    class ExecuteRequest {
        +str skill_path
        +str goal
        +str material = ""
        +list~UploadedFileRef~ files = []
    }
    class UploadedFileRef {
        +str name
        +str local_path
    }
    class ExecuteResponse {
        +str skill_name
        +str skill_path
        +str command
        +str deep_link
        +str template_version
    }
    class UploadResponse {
        +bool ok
        +str filename
        +str local_path
        +int size_bytes
        +str content_type
    }
    class InstallPreflightRequest {
        +str skill_path
    }
    class InstallPreflightResponse {
        +str skill_name
        +str source_dir
        +str target_dir
        +bool exists
        +str action
        +int files_count
        +int total_size_bytes
        +list~str~ top_entries
        +list~str~ existing_entries
        +list~str~ overwritten_entries
        +int existing_size_bytes
    }
    class InstallRequest {
        +str skill_path
        +bool overwrite = false
    }
    class InstallResponse {
        +bool ok
        +str action
        +str skill_name
        +str target_dir
        +int files_copied
        +int overwritten_count
        +int total_size_bytes
    }
    class SkillExecutorService {
        +str skill_path
        +str name
        +Path source_dir
        +Path target_dir
        +__init__(skill_path: str)
        +resolve() None
        +build_command(goal: str, material: str, files: list~UploadedFileRef~) str
        +build_deep_link(command: str, goal: str, material: str, files: list~UploadedFileRef~) str
        +save_upload(upload_file) UploadResponse
        +preflight() InstallPreflightResponse
        +install(overwrite: bool) InstallResponse
    }
    class skills_module {
        <<module app/api/skills.py>>
        +OPENSCIENCE_SKILLS_DIR
        +KUNAI_SKILLS_DIR
        +REPO_ROOT
    }
    class executor_router {
        <<module app/api/skill_executor.py>>
        +POST /api/skill/execute
        +POST /api/skill/upload
        +POST /api/skill/install/preflight
        +POST /api/skill/install
    }

    executor_router --> SkillExecutorService : 调用
    SkillExecutorService --> skills_module : 复用路径常量与解析/校验规则
    executor_router --> ExecuteRequest : 校验
    executor_router --> UploadedFileRef : 校验
    executor_router --> InstallPreflightRequest : 校验
    executor_router --> InstallRequest : 校验
    SkillExecutorService --> ExecuteResponse : 返回
    SkillExecutorService --> UploadResponse : 返回
    SkillExecutorService --> InstallPreflightResponse : 返回
    SkillExecutorService --> InstallResponse : 返回
```

### 3.2 核心数据类（Pydantic / 服务类字段说明）

**`SkillExecutorService` 关键方法语义**：

- `resolve()`：解析 `skill_path` → `(name, source_dir)`，规则**与 `app/api/skills.py` 完全一致**：
  - `skill_path.startswith("kunai/")` → `name = skill_path[6:]`，`source_dir = KUNAI_SKILLS_DIR / name`
  - 否则视为 openscience：`"category/name"`（2 段）→ `OPENSCIENCE_SKILLS_DIR / category / name`；`"category"`（1 段）→ `OPENSCIENCE_SKILLS_DIR / category`
  - 每段均用 `re.fullmatch(r"[A-Za-z0-9._-]+", ...)` 校验，失败抛 400
  - 校验 `source_dir / "SKILL.md"` 存在，否则抛 404
  - **`name` = 目录名（slug）**，作为 `/技能名` 与安装目标目录名；frontmatter 的 `name` 仅用于展示（实测 slug 与 frontmatter name 一致）。
- `build_command(goal, material, files)`：确定性模板拼接（见 §7），`files` 以【材料文件】块附本机绝对路径。
- `build_deep_link(command, goal, material, files)`：按 §1.4 拼接，含 1500 字符长度降级。
- `save_upload(upload_file)`：校验类型/大小 → 清洗文件名 → 流式写入 `KUNAI_UPLOADS_DIR/<唯一前缀>_<清洗名>` → 返回 `UploadResponse`（不落地到 skills 目录）。
- `preflight()`：探测 `target_dir = WORKBUDDY_SKILLS_DIR / name` 是否存在，返回冲突详情与将被覆盖的同名条目 `overwritten_entries`（不落盘）。
- `install(overwrite)`：`overwrite=True` 后 `shutil.copytree(source_dir, target_dir, dirs_exist_ok=True, ignore=...)` **合并覆盖**——只覆盖同名文件、保留旧目录多出文件、不删除、不备份。

### 3.3 API 请求 / 响应 Schema

#### (1) `POST /api/skill/execute` —— 生成调用指令 + 深链

请求：

```json
{
  "skill_path": "kunai/nature-polishing",
  "goal": "帮我润色这段英文摘要，目标期刊风格",
  "material": "（可选）粘贴的摘要正文…",
  "files": [
    { "name": "摘要初稿.docx", "local_path": "C:/Users/xxx/.workbuddy/kunai_uploads/20260816T…_摘要初稿.docx" }
  ]
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `skill_path` | string | 是 | 与 `GET /api/skill/{path}` 相同的 path 格式（`kunai/<name>` 或 `<category>/<name>`） |
| `goal` | string | 是 | 一句话大白话诉求，非空（`strip` 后为空返回 422） |
| `material` | string | 否 | 粘贴的文本/材料，默认 `""` |
| `files` | array | 否 | 已上传文件的引用（来自 `/api/skill/upload` 返回），默认 `[]`；每项 `{name, local_path}` |

响应 `200`：

```json
{
  "skill_name": "nature-polishing",
  "skill_path": "kunai/nature-polishing",
  "command": "/nature-polishing 帮我润色这段英文摘要，目标期刊风格\n\n【任务材料】\n…",
  "deep_link": "workbuddy://chat?skill=nature-polishing&prompt=%2Fnature-polishing%20...&source=kunai-webapp",
  "template_version": "v2"
}
```

错误：`400` 非法路径 / `404` 未找到 skill / `422` goal 为空。

#### (2) `POST /api/skill/upload` —— 上传材料文件（multipart）

请求：`multipart/form-data`，字段 `file`（`UploadFile`）。

| 限制项 | 值 | 说明 |
| --- | --- | --- |
| 允许类型 | `.pdf .doc .docx .txt .md .csv .xls .xlsx .ppt .pptx .png .jpg .jpeg .gif .webp .bmp .tif .tiff` | 常见文档 + 图片，扩展名小写比对；不符返回 `400` |
| 大小上限 | 20MB（`config.MAX_UPLOAD_MB`，默认 20） | 超限返回 `413` |
| 保存位置 | `~/.workbuddy/kunai_uploads/<时间戳>_<短uuid>_<清洗后文件名>` | 唯一前缀避免覆盖/冲突，不污染 skills 目录 |
| 文件名清洗 | `Path(filename).name` 去路径 + 白名单 `[A-Za-z0-9._\-\u4e00-\u9fff]` 外字符替换为 `_` | 杜绝路径穿越与非法字符 |

响应 `200`：

```json
{
  "ok": true,
  "filename": "摘要初稿.docx",
  "local_path": "C:/Users/xxx/.workbuddy/kunai_uploads/20260816T141530_a1b2c3_摘要初稿.docx",
  "size_bytes": 204800,
  "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
}
```

- 后续调用 `execute` 时，把 `{name: filename, local_path: local_path}` 放入 `files` 数组，指令即以【材料文件】附该本机路径。
- 错误：`400` 类型不符 / `413` 超限 / `500` 写盘失败。

#### (3) `POST /api/skill/install/preflight` —— 安装前冲突探测

请求：

```json
{ "skill_path": "kunai/nature-polishing" }
```

响应 `200`：

```json
{
  "skill_name": "nature-polishing",
  "source_dir": "E:/kunai/skills/nature-polishing",
  "target_dir": "C:/Users/xxx/.workbuddy/skills/nature-polishing",
  "exists": true,
  "action": "upgrade",
  "files_count": 12,
  "total_size_bytes": 48000,
  "top_entries": ["SKILL.md", "agents/", "references/", "static/"],
  "existing_entries": ["SKILL.md", "README.md", "agents/"],
  "overwritten_entries": ["SKILL.md", "agents/"],
  "existing_size_bytes": 12000
}
```

- `action`：`"install"`（目标不存在，新建）| `"upgrade"`（目标已存在，合并覆盖升级）。
- `top_entries`：源目录顶层条目（展示「将要安装什么」）。
- `overwritten_entries`：源与目标**同名将被覆盖**的条目（合并覆盖语义下，其余旧文件保留）。
- `existing_entries` / `existing_size_bytes`：仅 `exists=true` 时返回（展示旧目录现状）。

#### (4) `POST /api/skill/install` —— 执行安装

请求：

```json
{ "skill_path": "kunai/nature-polishing", "overwrite": false }
```

响应 `200`：

```json
{
  "ok": true,
  "action": "install",
  "skill_name": "nature-polishing",
  "target_dir": "C:/Users/xxx/.workbuddy/skills/nature-polishing",
  "files_copied": 12,
  "overwritten_count": 0,
  "total_size_bytes": 48000
}
```

- `overwritten_count`：本次被覆盖的同名文件数（新建时为 0）。
- 若目标已存在但 `overwrite=false` → 返回 **`409 Conflict`**，`detail="目标已存在，需二次确认后覆盖"`（服务端强制二次确认，防前端绕过）。
- 错误：`400` 非法路径 / `404` 未找到 / `409` 需确认 / `500` 复制失败（`detail` 给可读原因）。

---

## 4. 程序调用流程

```mermaid
sequenceDiagram
    actor U as 用户(医生/研究生)
    participant FE as 前端(index.html)
    participant API as skill_executor 路由
    participant SV as SkillExecutorService
    participant FS as 本机文件系统(~/.workbuddy/)

    Note over U,FE: ① 进入执行器
    U->>FE: 点「▶ 执行」(卡片 / 详情弹窗)
    FE->>FE: openExecutor(skillPath)
    FE->>API: GET /api/skill/{skill_path} (取 name/description 展示头部)
    API-->>FE: {name, description, icon, ...}

    Note over U,API: ①.5 上传材料文件(可选，新增)
    U->>FE: 在②材料区点「上传文件」选择文件
    FE->>API: POST /api/skill/upload (multipart: file)
    API->>SV: save_upload(file) → 校验类型/大小 → 清洗文件名
    SV->>FS: 流式写入 ~/.workbuddy/kunai_uploads/<唯一名>
    SV-->>API: {filename, local_path, size_bytes}
    API-->>FE: 上传结果
    FE->>FE: 展示文件名+大小+可移除 chip，记入 EXEC.files[]

    Note over U,API: ② 生成调用指令(机制 C，核心主线)
    U->>FE: 填「诉求」+「材料」(+上传文件)→ 点「生成指令」
    FE->>API: POST /api/skill/execute {skill_path, goal, material, files[]}
    API->>SV: build_command(goal, material, files)
    SV-->>API: command = "/技能名 诉求\n\n【任务材料】…\n\n【材料文件】\n- name: path"
    API->>SV: build_deep_link(command, goal, material, files)
    SV-->>API: deep_link = workbuddy://chat?...&prompt=…
    API-->>FE: {command, deep_link, template_version}
    FE->>FE: 渲染结果区(指令代码块 + 复制/深链按钮)
    U->>FE: 点「复制调用指令」
    FE->>FE: navigator.clipboard.writeText(command) → ✅ 已复制

    Note over U,FE: ③ 深链唤起(机制 A，尽力而为)
    U->>FE: 点「打开 WorkBuddy」
    FE->>FE: location.href = deep_link
    alt 本机已注册 workbuddy:// 协议
        FE-->>U: 唤起 WorkBuddy 并预填指令(含材料文件路径)
    else 未注册 / 唤起失败
        FE-->>U: 提示「未检测到 WorkBuddy，请用复制指令」
    end

    Note over U,FS: ④ 一键安装(机制 B)
    U->>FE: 点「一键安装到 WorkBuddy」
    FE->>API: POST /api/skill/install/preflight {skill_path}
    API->>SV: preflight()
    SV->>FS: 检查 target_dir 是否已存在 + 计算同名将被覆盖条目
    FS-->>SV: exists / existing_entries / overwritten_entries
    SV-->>API: InstallPreflightResponse
    API-->>FE: {exists, action, target_dir, overwritten_entries, ...}
    alt 同名冲突(exists=true)
        FE->>U: 弹二次确认：目标路径 + 将被覆盖的同名文件
        U->>FE: 确认覆盖
    end
    FE->>API: POST /api/skill/install {skill_path, overwrite:true}
    API->>SV: install(overwrite)
    SV->>FS: copytree(source_dir → target_dir, dirs_exist_ok=True, 排除 __pycache__/.git)
    Note over SV,FS: 合并覆盖：只覆盖同名文件、保留旧目录多出文件、不删除不备份
    SV-->>API: InstallResponse{ok, action, files_copied, overwritten_count}
    API-->>FE: 安装结果
    FE->>U: ✅ 已安装到 ~/.workbuddy/skills/<name> + 下一步图文引导
```

---

## 5. 任务列表（按实现顺序，含依赖）

> 说明：本项目前端为**单文件**（`static/index.html`），后端核心逻辑集中在**单个新模块**（`app/api/skill_executor.py`）。因此任务按「功能模块/层次」而非「文件数」拆分；T02–T04 均修改同一 `index.html`，但它们不是同一文件的零碎拆分，而是同一文件内三个**有依赖顺序的功能层**（执行器骨架 → 安装流 → 打磨），工程师可按序增量实现并逐层验证。**文件上传能力（新增）按后端/前端分别并入 T01 与 T02**（上传端点与 execute/install 同属 `skill_executor.py`，上传 UI 与材料区同属执行器弹窗），不单列任务。

| Task ID | 任务名 | Source Files | 依赖 | 优先级 |
| --- | --- | --- | --- | --- |
| **T01** | 后端执行器模块（路径解析 + 指令生成 + 文件上传 + 安装服务 + 注册） | `app/config.py`(改)、`app/api/skill_executor.py`(新增)、`app/main.py`(改)、`pyproject.toml`(改) | 无 | P0 |
| **T02** | 前端执行器入口 + 弹窗骨架 + 指令生成/复制/深链 + 文件上传 | `static/index.html`(改) | T01 | P0 |
| **T03** | 前端一键安装流程（preflight 二次确认 + 安装结果反馈） | `static/index.html`(改) | T01、T02 | P0 |
| **T04** | 执行引导 + 状态反馈打磨（下一步引导、统一提示、失败态、边界） | `static/index.html`(改) | T02、T03 | P0 |

### 各任务详细内容

#### T01 后端执行器模块（P0）
- `app/config.py`：新增
  ```python
  WORKBUDDY_SKILLS_DIR = Path(_os.getenv("KUNAI_WORKBUDDY_SKILLS_DIR", "") or (Path.home() / ".workbuddy" / "skills"))
  KUNAI_UPLOADS_DIR = Path(_os.getenv("KUNAI_UPLOADS_DIR", "") or (Path.home() / ".workbuddy" / "kunai_uploads"))
  MAX_UPLOAD_MB = int(_os.getenv("KUNAI_MAX_UPLOAD_MB", "20"))
  ```
- `pyproject.toml`：`dependencies` 追加 `"python-multipart>=0.0.5"`。
- `app/api/skill_executor.py`（新增，全量）：
  - 复用 `from .skills import OPENSCIENCE_SKILLS_DIR, KUNAI_SKILLS_DIR`
  - `SkillExecutorService`（§3.2 全方法实现，含 `save_upload`）
  - 4 个端点 `execute` / `upload` / `install_preflight` / `install`（§3.3）
  - 指令模板 + 深链拼接（§1.4、§7）
- `app/main.py`：`from .api.skill_executor import router as skill_executor_router` + `app.include_router(skill_executor_router)`
- **验收**：`POST /api/skill/execute`、`/upload`、`/install/preflight`、`/install` 四接口可用（curl 可通），路径校验/类型大小校验/409 语义正确。

#### T02 前端执行器入口 + 指令生成/复制/深链 + 文件上传（P0）
- 列表卡片 `renderSkills()` 底部加「▶ 执行」按钮（`event.stopPropagation()` 防止误触卡片详情）。
- 详情弹窗 `openSkill()` 的 `modal-foot` 加「▶ 执行此 Skill」主按钮（携带当前 `path`）。
- 新增执行器弹窗 `executorModal`（四栏：① 诉求输入 ② 材料区【粘贴文本 + 上传文件双入口】③ 唤起按钮 ④ 结果区），复用 `.overlay/.modal/.btn`。
- JS：`openExecutor(skillPath)`（先 `GET /api/skill/{path}` 取描述展示头部）、`closeExecutor()`、`execGenerate()`（调 `execute`，携带 `files[]`）、`execCopy()`（`navigator.clipboard` + 降级）、`execDeepLink()`（`location.href` + 失败回退）、`execUpload(file)`（`FormData` 调 `upload`，成功后渲染文件名+大小+可移除 chip，记入 `EXEC.files[]`）。
- CSS：新增少量 `.exec-*` 样式（深色主题）。
- **验收**：点「执行」→ 填诉求 → 生成指令可见 → 复制有「✅ 已复制」提示；上传文件后展示文件名/大小并可移除；深链点击可尝试唤起（无协议时给出回退提示）。

#### T03 前端一键安装流程（P0）
- JS：`execPreflight()`（调 `install/preflight`）、`execInstall(overwrite)`（调 `install`）。
- 冲突二次确认：`exists=true` 时弹出确认层，展示 `target_dir`、`overwritten_entries`（将被覆盖的同名文件）、`top_entries`，按钮「取消 / 覆盖安装」。
- 安装结果渲染：展示 `target_dir`、`files_copied`、`overwritten_count`、`action`（新建/升级）。
- 409 处理：若后端返回 409（未预检直接装），自动转二次确认。
- **验收**：未装过 → 直接装成功；已装过 → 弹二次确认（显示同名将被覆盖项）→ 确认后合并覆盖成功。

#### T04 执行引导 + 状态反馈打磨（P0）
- P0-5 下一步引导：结果区尾部固定「💡 下一步：打开 WorkBuddy → 粘贴上面指令 / 输入 `/技能名` 即可」图文引导。
- P0-6 统一状态提示：封装 `execToast(type, msg)`（`success`/`error`/`info` 三种态），生成/复制/安装/深链每步调用。
- 失败态可读化：后端 `detail` 原样透出（如「skill 读取失败」「文件类型不支持」「文件超过 20MB」「复制失败：目标目录无写权限」）。
- 边界：`Escape` 关闭弹窗、点击遮罩关闭、重复点击防抖、`material` 超长时深链降级提示。
- **验收**：全链路每步有明确成功/失败提示，失败原因可读，Escape/遮罩可关闭。

### 任务依赖图

```mermaid
graph LR
    T01["T01 后端执行器模块"] --> T02["T02 前端入口+指令/复制/深链"]
    T01 --> T03["T03 前端一键安装流程"]
    T02 --> T03
    T02 --> T04["T04 引导+反馈打磨"]
    T03 --> T04
```

---

## 6. 依赖包列表

**仅新增 1 个（文件上传必需）**：

```
- python-multipart>=0.0.5  —— FastAPI 解析 multipart/form-data（UploadFile/File/Form）的必需依赖；文件上传功能的唯一新增依赖
- 其余后端沿用标准库（pathlib / shutil / urllib.parse / re / typing / uuid / datetime）
- 无新增前端依赖（原生 JS + 现有 ECharts，不引入 React/Vite/构建工具）
- 既有依赖（不变）：fastapi、pydantic、yaml(pyyaml)、uvicorn
```

> 说明：若不引入 `python-multipart`，FastAPI 的 `UploadFile` 无法解析 multipart 请求。它是纯 Python、单用途的轻量依赖，与「不接大模型」边界无冲突。

---

## 7. 共享知识（跨文件约定，工程师必读）

1. **skill 路径解析复用 `app/api/skills.py`**：`skill_executor.py` 直接 `from .skills import OPENSCIENCE_SKILLS_DIR, KUNAI_SKILLS_DIR`，并按同一规则解析 `skill_path`（`kunai/<name>` / `<category>/<name>` / `<category>`），**不要**在 skill_executor.py 里重复定义这两个常量或另写一套解析。
2. **路径安全校验**：所有来自前端的 `skill_path` 分段必须 `re.fullmatch(r"[A-Za-z0-9._-]+", seg)`，失败返回 400，杜绝路径穿越。
3. **指令模板（统一格式，`template_version="v2"`）**：
   ```
   command = f"/{name} {goal.strip()}"
   if material.strip():
       command += f"\n\n【任务材料】\n{material.strip()}"
   if files:
       command += "\n\n【材料文件】\n" + "\n".join(f"- {f.name}: {f.local_path}" for f in files)
   ```
   其中 `name` = skill **目录名（slug）**，不是 frontmatter 的 `name`；`files` 为上传文件的 `{name, local_path}`，指令**只附本机绝对路径**、不嵌入文件内容。
4. **深链 URL 编码规则（已确定）**：scheme 固定 `workbuddy://chat?skill=<名>&prompt=<指令>&source=kunai-webapp`；统一 `urllib.parse.quote(s, safe='')`（后端）/ `encodeURIComponent`（前端），UTF-8，空格→`%20`；长度 > 1500 字符时 `prompt` 降级为不带材料文本（文件路径短，仍保留）。
5. **安装目标目录**：统一用 `config.WORKBUDDY_SKILLS_DIR`（默认 `~/.workbuddy/skills`），不硬编码。
6. **安装复制范围（合并覆盖）**：`shutil.copytree(source_dir, target_dir, dirs_exist_ok=True, ignore=...)`，`ignore` 排除 `__pycache__`、`.git`、`.DS_Store`；**只覆盖同名文件、保留旧目录多出文件、不删除、不备份**（合并覆盖无删除动作、风险低；同名文件内容来自 kunai 源库，可随时重装回滚）。
7. **绝不触碰 WorkBuddy 内部文件**：安装只操作 `~/.workbuddy/skills/<name>/`，**不读写** skills 根目录的 `_archive/`、`.disable_to_model_invocation_migration.json`、`_bm_skillid_migration.json` 等 WorkBuddy 元数据（合并覆盖不涉及任何备份写入）。
8. **API 响应格式**：统一沿用现有 `skills.py` 的「直接返回 dict / 异常用 `HTTPException(detail=中文可读原因)`」风格，不引入 `{code,data,message}` 包裹（与 webapp 现状一致）。
9. **前端剪贴板降级**：优先 `navigator.clipboard.writeText`；失败（非安全上下文/权限拒绝）时降级用临时 `textarea` + `document.execCommand('copy')`，保证「复制指令」兜底永远可用。
10. **执行器弹窗状态**：全局 `EXEC = {path, name, command, deep_link, files: [], ...}` 单一状态对象，T02/T03/T04 共享，避免散落的隐式全局变量。
11. **上传文件保存目录**：统一用 `config.KUNAI_UPLOADS_DIR`（默认 `~/.workbuddy/kunai_uploads/`），**不写入** `~/.workbuddy/skills/`；磁盘文件名 = `{UTC时间戳}_{短uuid8}_{清洗后原文件名}`，保证唯一、防覆盖。
12. **上传类型/大小白名单**：扩展名小写后在 `{pdf,doc,docx,txt,md,csv,xls,xlsx,ppt,pptx,png,jpg,jpeg,gif,webp,bmp,tif,tiff}` 内；大小 ≤ `config.MAX_UPLOAD_MB`（默认 20MB），不符返回 400/413，`detail` 中文可读。
13. **文件名清洗**：`Path(原始名).name` 去掉任何路径分量后，再用 `re.sub(r'[^A-Za-z0-9._\-\u4e00-\u9fff]', '_', name)` 清洗；最终路径只拼 `KUNAI_UPLOADS_DIR` 与清洗名，绝不信任客户端路径。

---

## 8. 待明确事项

### 8.1 本次已拍板（已确定，不再开放）

1. **深链格式**：`workbuddy://chat?skill=<名>&prompt=<指令>&source=kunai-webapp`（见 §1.4）。
2. **覆盖语义**：合并覆盖——`shutil.copytree(dirs_exist_ok=True)` 只覆盖同名文件、保留旧目录多出文件、不删除、不备份（见 §3.2 / §7-6）。
3. **文件上传（MVP 就做）**：`POST /api/skill/upload`（multipart），指令以【材料文件】附本机绝对路径（见 §3.3(2) / §7-11~13）。

### 8.2 仍待明确（附推荐）

1. **`_skillhub_meta.json` 等元数据是否随带**：kunai skill 目录含 `_skillhub_meta.json` 等元数据文件，合并覆盖会一并拷入。推荐**随带**（保持目录完整），但需确认 WorkBuddy 是否可能误读该文件——需与 WorkBuddy 团队确认。
2. **上传文件清理策略**：`~/.workbuddy/kunai_uploads/` 文件 MVP 阶段**不自动清理**（由用户手动删除）。是否需「过期自动清理」或「执行完即删」，建议二期再定。
3. **文件类型/大小上限的最终值**：默认 20MB + 常见文档/图片白名单。医学场景可能涉及 `.nii`/`.dcm` 等影像（体积大、不在白名单），是否需扩展需产品确认（建议 MVP 维持现状，影像类归二期）。

---

*本架构文档为 skill 执行器 MVP 的实现蓝图，可直接指导工程师按 T01→T04 顺序编码。*
