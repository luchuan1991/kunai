# kunai 体验层 P0 四项融入 · 系统设计 + 有序任务分解

> 作者：架构师 · 高见远
> 日期：2026-08
> 依据：`docs/benchmark-融入方案.md` §3 表格 #1–#4 的「融入方式」列 + 现场核对 `E:\kunai` 现有代码
> 范围：全西医工程增量，复用现有资产，不重造算法。四项目标：①一键环境自检+自动更新 ②数据画像可视化 ③分析可追溯复现+数据流图 ④报告导出（HTML→Word 期刊风格）

---

## 0. 结论先行

1. 四项目标都落在**体验/编排层**：kunai 的算法/统计/图表主题资产已齐备，本期只补「部署可信 + 结果可复现 + 报告可交付」三块工程短板。
2. **最小新增依赖 = 1 个**（`python-docx`，纯 Python，仅依赖 lxml）。HTML 报告用**纯字符串模板拼装**（零新依赖，不用 jinja2），Word 用 `python-docx` 从同一份结构化报告模型直接产出。PDF 后置。
3. 三条关键复用线：
   - #1 复用 `medradiomics/application/runtime_compat.py`（DLL/SQLite 运行时兼容检查）+ `bootstrap.py` 的「项目结构校验」模式；
   - #2 复用 `app/advisor.py` 的画像逻辑（在其之上补图）+ `medstat/01_descriptive_normality` 的统计口径（Shapiro/skew/kurtosis）；
   - #3/#4 复用 `app/analysis_artifacts.py` 的 `manifest.json`/`spec.json`（参数+产物清单已在）+ `medradiomics/pipeline/core/precomputed_provenance.py`（SHA-256 数据指纹先例）+ `result_report.py`（报告策展先例）+ `medtools/journal_style`（图表主题）。
4. **provenance 合规**：快照只存「数据指纹(hash) + 参数 + 方法/库版本 + 产物清单」到本地 `var/analysis/<run_id>/provenance.json`，**不存原始患者数据**（与 CLINICAL_PLATFORM 去标识化对齐）；快照排除原始数据字节，仅保存列名/shape/单向 hash。

---

## 1. 实现方案总览（4 项各自方案 + 为何复用现有资产）

### #1 一键环境自检 + 自动更新

**方案**：新增后端服务 `app/env_check.py` + 终端入口 `scripts/env_check.bat` + 前端「环境体检」面板 + 自动更新 `scripts/update.bat`。
- 检测项（只检测+提示，**不自动装依赖**）：
  | 类别 | 检测项 | 数据来源 |
  |------|--------|----------|
  | Python | 版本 ≥3.10、解释器路径 | `sys.version_info` / `sys.executable` |
  | 核心依赖 | fastapi/uvicorn/pandas/numpy/openpyxl/XlsxWriter | `importlib.metadata.version`（对照 `pyproject.toml` 声明的版本下限） |
  | 可选依赖组 | stat(scipy)/ml(sklearn/xgboost)/dl(torch)/llm(transformers) 是否已装 | 逐个 `importlib.util.find_spec` |
  | GPU | `torch.cuda.is_available()` / `nvidia-smi` 是否存在 | 环境探测 |
  | 端口 | `8000` 是否被占用（`socket.bind` 探测） | `app.config.PORT` |
  | 数据目录 | `var/` `packages/` `scripts/` `static/` 是否存在/可写、`config.yaml` 是否可解析 | `app.config` 常量 |
  | 运行时兼容 | Windows DLL/SQLite 预载 | **复用 `medradiomics.runtime_compat.prepare_windows_runtime()`** |
  | 执行开关 | `ALLOW_SCRIPT_EXECUTION` 状态（临床环境应为 false） | `app.config` |
- 输出「环境体检报告」形态：① 终端人类可读清单（`python -m app.env_check --console`）；② 结构化 JSON（`GET /api/env/check`）；③ 前端健康面板（ECharts 非必需，纯 DOM 卡片 + 红黄绿状态点）。
- **自动更新 = `git pull` + 依赖比对提示（不自动装）**：`update.bat` 依次执行 `git pull` → 用 `env_check` 的依赖比对结果打印「缺 N 项 / 版本落后 M 项」并给出 `pip install ...` 建议命令，等待用户确认。

**为何复用**：`runtime_compat` 已解决 Windows conda 拷贝环境的 DLL/SQLite 兼容（正是自检的难点）；`bootstrap.validate_project_layout` 提供了「项目结构完整性校验」范式，`env_check` 将其泛化到 webapp 全平台。**不重写依赖安装逻辑**——安装一律交用户。

**验收锚点**：缺依赖/缺目录/端口占用三种场景下，终端与前端都能给出具体项 + 建议命令，且不触发任何自动安装。

---

### #2 数据画像可视化（缺失值热图 + 各列分布直方图 + 类别平衡）

**方案**：新增 `app/profiling.py`（有 `pandas` 访问权，从 `file_id` 读 DataFrame 计算图表数据）+ 新增 API `GET /api/advisor/profile_charts/{file_id}` + 前端 ECharts 渲染（已本地 vendor）。
- **架构关键点**：`app/advisor.py` 刻意保持「纯规则、不 import 重模块（无 pandas）」契约，只消费 `columns[]/rows` 元数据。因此**图表数据计算必须落在新模块 `profiling.py`**，由 API 层先 `analysis_service._load_df` 再调用，`advisor.build_profile` 保持不动（只在其返回的 `profile` 旁新增 `charts` 字段由 API 拼装）。
- 三张图的数据：
  - **缺失值热图**：`columns × missing_pct`（单行热条）或 `columns × rows` 采样缺失矩阵（>500 列时降采样）；数据 = `{columns, missing_pct, missing, rows}`。
  - **分布直方图**：每个数值列分箱（`numpy.histogram`，自动 bins）+ 描述统计 `{mean, std, skew, kurtosis, shapiro_p}`——**复用 `medstat/01_descriptive_normality` 的统计口径**（Shapiro-Wilk 正态检验、偏度/峰度，`scipy.stats`，属于 pyproject `stat` 可选组），但**不 import 该教学脚本本身**（它带自己的 I/O），只复用公式与阈值约定。
  - **类别平衡**：每个分类列 `value_counts` → `[{value, count}]`，饼图/柱状图；类别 >12 时只取 Top12 + Other。
- 前端复用现有 `index.html` 的 ECharts 全局实例模式（`echarts.init` + 单例缓存 + `setOption`）。

**为何复用**：advisor 的列类型识别（`_infer_dtype`/`_is_numeric_col`/`_is_categorical_col`）是画像图表的分类依据，直接沿用，不重造「哪些是数值/分类列」的判断。

**验收锚点**：上传 `demo_clinical.csv` 后，画像页能看到缺失热图、每个数值列直方图（含正态性 P 值）、分类列类别构成；空列/全缺失列不崩。

---

### #3 分析可追溯复现 + 数据流图

**方案**：新增 `app/provenance.py`，在每次 `run_analysis` 成功后固化 provenance 快照到 **`var/analysis/<run_id>/provenance.json`**（与 `manifest.json`/`spec.json` 同目录，复用现有 14 天清理，不新增目录/清理逻辑）。
- **数据指纹怎么算**（单向、去标识化）：
  1. `file_sha256 = sha256(上传文件原始字节)`（复用 `medradiomics.precomputed_provenance.sha256_file` 的分块 SHA-256 模式）；
  2. `fingerprint = sha256(json.dumps({"columns": [列名], "dtypes": [列类型], "shape": [rows, cols], "file_sha256": ...}, sort_keys=True))`。
  - 只存**列名 + shape + hash**，绝不存单元格值 / 原始字节，满足 CLINICAL_PLATFORM 去标识化。
- **快照 schema（`kunai.analysis.provenance.v1`）**：`run_id / task_id / task_label / created_at / actor / input{file_id, filename, sha256, rows, columns, fingerprint} / method{adapter, params} / runtime{python, libs{...}} / artifacts[{name, kind, sha256, size}] / status`。
  - `runtime.libs` 用 `importlib.metadata.version`（best-effort）采集 pandas/numpy/scipy/sklearn 等版本。
  - `artifacts` 在 `manifest.json` 产物清单基础上，为每个产物补 `sha256`（可复现校验）。
- **数据流图**：新增 `GET /api/workbench/provenance/{run_id}`（返回完整快照）与 `GET /api/workbench/provenance/{run_id}/graph`（返回 `{nodes, links}`）。
  - 后端 `build_flow_graph(provenance)` 生成「输入文件 → 任务/方法 → 参数 → 各产物」节点与边——**参照 `app/knowledge.py::_build_graph`**（同样的 `add_node/add_link` 模式）。
  - 前端**参照 `static/index.html::renderGraph`** 的 ECharts 力导向（`type:'graph', layout:'force', force:{repulsion:440, edgeLength:[70,190]}`），节点按 `kind` 配色，点击产物节点跳转下载。
- **复用先例**：`medradiomics/pipeline/core/precomputed_provenance.py` 已是「SHA-256 数据指纹 + sidecar 绑定资产」的成熟实现，本设计的指纹算法与产物 hash 直接沿用其思想（但**不 import** 其影像侧专用依赖，独立轻量实现）。

**验收锚点**：跑一次 `logistic` 后，`var/analysis/<run_id>/provenance.json` 含参数+数据指纹+库版本+产物 hash；前端数据流图可拖拽，能点击查看每个节点；重跑同一数据产生相同指纹。

---

### #4 报告导出（HTML → Word，期刊风格）

**方案**：新增核心库 `packages/medreport/`（纯 Python）+ 编排层 `app/report_service.py`。
- **管道**：`manifest.json + 分析产物(表格+图) + 结论模板 → ReportModel → HTML / Word`。
  1. `ReportAssembler.assemble(manifest, out_dir, task_meta, provenance)`：读 `manifest.json` 的 `artifacts[]`，按 `kind`（`image`/`table`）分类，从 `analysis_registry` 取任务 label/desc，从 provenance 取方法/版本；用**模板字符串**拼出「结论」（**不引入 LLM**，纯确定性拼装，见 §7 共享知识）。
  2. `HtmlRenderer.render(model, theme)`：纯 Python 字符串模板拼 HTML（标题/方法/结果图/结果表/结论/复现信息六段），内嵌图片 base64 或相对引用，CSS 变量取自 journal_style 主题。
  3. `DocxRenderer.render(model, theme, path)`：用 **`python-docx`** 把同一 `ReportModel` 直接产 `.docx`（标题层级/正文/原生表格/内嵌图片），**不走 HTML 解析**（HTML→docx 的可靠解析需 pandoc 或 htmldocx，成本更高，见 §6/§9）。
- **期刊风格复用**：`medtools/journal_style` 的 `style_by_id`/`palette_by_id` 提供 `styleId/paletteId/colors/profile`（字体栈/字号/配色）——HTML 映射为 CSS 变量与 `<style>`，docx 映射为 `python-docx` 的字体/颜色/表样式。**复用 `clinical_report`（大字清晰）/`radiology_series` 作为报告默认主题**，用户可切换。
- **复用先例**：`medradiomics/pipeline/core/result_report.py` 的「图/表中文编号 + 导读 + best-effort 不抛异常」策展范式；本期报告模块**泛化**它（不绑定影像侧硬编码图目录），从 `manifest.artifacts` 动态组装。
- 产物写回 `var/analysis/<run_id>/report.html` 与 `report.docx`，登记进 `manifest.artifacts`（`kind="report"`），下载走现有 `/api/workbench/artifact/<run_id>/<name>`。

**验收锚点**：跑完任一分析任务后，点「导出报告」得到可在浏览器打开的 `report.html` 与可编辑的 `report.docx`，含表格+图+结论+复现信息；不装 matlab/pandoc/LLM 依赖即可产出。

---

## 2. 文件列表（新增 / 修改）

> 路径统一以 **kunai 仓库根 `E:\kunai`** 为基准（`webapp/...` 与 `packages/...` 同级）。

### 2.1 新增

| # | 相对路径 | 职责 |
|---|----------|------|
| 1 | `webapp/app/env_check.py` | 环境自检服务：检测项清单 + `run_env_check()` → 体检报告 dict；复用 `runtime_compat` |
| 2 | `webapp/app/api/env.py` | `GET /api/env/check` 路由（供前端面板） |
| 3 | `webapp/scripts/env_check.bat` | 终端一键自检入口：`python -m app.env_check --console` |
| 4 | `webapp/scripts/update.bat` | `git pull` + 依赖比对提示（不自动装） |
| 5 | `webapp/app/profiling.py` | 画像图表数据：`build_chart_data(df, columns, rows)` → 缺失热图/直方图/类别平衡 |
| 6 | `webapp/app/provenance.py` | `data_fingerprint()` + `build_provenance()` + `build_flow_graph()` |
| 7 | `webapp/app/report_service.py` | 报告编排：读 manifest → 调 medreport → 写 report.html/docx → 更新 manifest |
| 8 | `packages/medreport/medreport/__init__.py` | 包入口，导出 `assemble/render_html/render_docx` |
| 9 | `packages/medreport/medreport/model.py` | `ReportModel`/`ReportSection`/`ReportTable`/`ReportFigure` 数据类 |
| 10 | `packages/medreport/medreport/assemble.py` | `ReportAssembler`：manifest+产物+结论模板 → ReportModel |
| 11 | `packages/medreport/medreport/render_html.py` | `HtmlRenderer`：ReportModel → HTML 字符串（纯模板） |
| 12 | `packages/medreport/medreport/render_docx.py` | `DocxRenderer`：ReportModel → .docx（python-docx） |
| 13 | `packages/medreport/pyproject.toml` | medreport 包元数据（可选，与 webapp pyproject 解耦） |

### 2.2 修改

| # | 相对路径 | 改动 |
|---|----------|------|
| 14 | `webapp/pyproject.toml` | 新增依赖 `python-docx>=1.1.0`（**本期唯一新增第三方依赖**） |
| 15 | `webapp/app/config.py` | ① `package_paths()` 追加 `packages/medreport`、`packages/medtools`（供 import journal_style）② 新增 `PROVENANCE_FILENAME`/`REPORT_*` 常量 |
| 16 | `webapp/app/analysis_service.py` | `run_analysis` 成功后挂钩 `build_provenance()` 写快照 |
| 17 | `webapp/app/analysis_worker.py` | 成功后补充产物 sha256（供 provenance 用）；或由 service 层统一补 |
| 18 | `webapp/app/analysis_artifacts.py` | `_META_NAMES` 加入 `provenance.json`（不参与 zip/下载）；`infer_kind` 识别 `.docx` |
| 19 | `webapp/app/api/advisor.py` | 新增 `GET /api/advisor/profile_charts/{file_id}` |
| 20 | `webapp/app/api/workbench.py` | 新增 `GET /provenance/{run_id}`、`GET /provenance/{run_id}/graph`、`POST /report/{run_id}` |
| 21 | `webapp/app/main.py` | 注册 `env` router |
| 22 | `webapp/static/index.html` | 前端：环境自检面板 + 画像图表区 + 数据流图区 + 报告下载按钮（ECharts 已 vendor） |

---

## 3. 数据结构与接口

### 3.1 类图（classDiagram）

```mermaid
classDiagram
    class EnvChecker {
        +run_env_check() dict
        -_check_python() EnvCheckItem
        -_check_deps() EnvCheckItem
        -_check_gpu() EnvCheckItem
        -_check_port() EnvCheckItem
        -_check_dirs() EnvCheckItem
        -_check_runtime_compat() EnvCheckItem
    }
    class EnvCheckItem {
        +name str
        +status str
        +detail str
        +suggestion str
    }
    class EnvReport {
        +ok bool
        +items list[EnvCheckItem]
        +summary dict
    }

    class ProfilingService {
        +build_chart_data(df, columns, rows) dict
        -_missing_heatmap(df) dict
        -_histograms(df, numeric_cols) list
        -_category_balance(df, categorical_cols) list
    }

    class ProvenanceBuilder {
        +data_fingerprint(path, df) str
        +build_provenance(spec, manifest, df_meta) dict
        +build_flow_graph(provenance) dict
    }
    class ProvenanceSnapshot {
        +schema str
        +run_id str
        +task_id str
        +input dict
        +method dict
        +runtime dict
        +artifacts list
        +status str
    }

    class ReportAssembler {
        +assemble(manifest, out_dir, task_meta, provenance, theme) ReportModel
        -_sections_from_artifacts(artifacts) list
        -_conclusion(task_id, metrics) str
    }
    class ReportModel {
        +title str
        +meta dict
        +sections list[ReportSection]
        +theme dict
    }
    class ReportSection {
        +kind str
        +heading str
        +paragraphs list
        +tables list[ReportTable]
        +figures list[ReportFigure]
    }
    class ReportTable {
        +name str
        +columns list
        +rows list[list]
    }
    class ReportFigure {
        +name str
        +path str
        +caption str
    }
    class HtmlRenderer {
        +render(model) str
    }
    class DocxRenderer {
        +render(model, path) str
    }
    class ReportService {
        +generate_report(run_id) dict
    }

    EnvChecker --> EnvCheckItem
    EnvChecker --> EnvReport
    ProvenanceBuilder --> ProvenanceSnapshot
    ReportAssembler --> ReportModel
    ReportModel --> ReportSection
    ReportSection --> ReportTable
    ReportSection --> ReportFigure
    HtmlRenderer --> ReportModel
    DocxRenderer --> ReportModel
    ReportService --> ReportAssembler
    ReportService --> HtmlRenderer
    ReportService --> DocxRenderer
    ReportService --> ProvenanceSnapshot
```

### 3.2 关键数据结构（新增字段 / schema）

**#2 画像可视化新增字段**（`GET /api/advisor/profile_charts/{file_id}` 返回）：

```json
{
  "ok": true, "file_id": "…", "rows": 300,
  "missing_heatmap": {
    "columns": ["age", "group", "…"],
    "missing_pct": [0.0, 12.5, "…"],
    "missing": [0, 38, "…"]
  },
  "histograms": [
    {
      "column": "age", "dtype": "numeric",
      "bins": [20, 30, 40, 50, 60, 70, 80],
      "counts": [12, 45, 88, 92, 40, 18],
      "stats": {"mean": 52.1, "std": 12.3, "skew": 0.11, "kurtosis": -0.4, "shapiro_p": 0.42}
    }
  ],
  "category_balance": [
    {"column": "group", "total": 300, "counts": [{"value": "Treatment", "count": 150}, {"value": "Control", "count": 150}]}
  ]
}
```

**#3 provenance 快照 schema（`kunai.analysis.provenance.v1`）**：

```json
{
  "schema": "kunai.analysis.provenance.v1",
  "run_id": "a1b2c3d4e5f6",
  "task_id": "logistic",
  "task_label": "逻辑回归 OR",
  "created_at": "2026-08-17T10:00:00Z",
  "actor": "local",
  "input": {
    "file_id": "0f1e2d3c4b5a",
    "filename": "demo_clinical.csv",
    "sha256": "<64-hex>",
    "rows": 300,
    "columns": ["age", "group", "outcome", "…"],
    "fingerprint": "<sha256(columns+shape+file_sha256)>"
  },
  "method": {"adapter": "run_logistic", "params": {"outcome": "outcome", "features": ["age"]}},
  "runtime": {"python": "3.13.12", "libs": {"pandas": "2.2.0", "numpy": "1.26.0", "scipy": "1.11.0"}},
  "artifacts": [{"name": "roc_curve.png", "kind": "image", "sha256": "<64-hex>", "size": 48213}],
  "status": "completed"
}
```

**#3 数据流图 API**（参照 `app/knowledge.py::_build_graph`）：

```
GET /api/workbench/provenance/{run_id}/graph
→ {"nodes": [{"id":"input","name":"demo_clinical.csv","category":"input"},
             {"id":"task","name":"逻辑回归 OR","category":"task"},
             {"id":"param:outcome","name":"outcome=outcome","category":"param"},
             {"id":"artifact:roc_curve.png","name":"ROC曲线","category":"artifact","url":"…"}],
   "links": [{"source":"input","target":"task"},
             {"source":"task","target":"param:outcome"},
             {"source":"task","target":"artifact:roc_curve.png"}]}
```

**#4 报告生成接口**：

```
POST /api/workbench/report/{run_id}
body: {"style": "clinical_report", "palette": "rpt_word_report"}   # 可选，默认 clinical_report
→ {"ok": true, "run_id": "…",
   "artifacts": [
     {"name":"report.html","kind":"report","url":"/api/workbench/artifact/<run_id>/report.html"},
     {"name":"report.docx","kind":"report","url":"/api/workbench/artifact/<run_id>/report.docx"}
   ]}
```

---

## 4. 程序调用流程（时序图）

```mermaid
sequenceDiagram
    participant U as 用户/前端
    participant API as WorkbenchAPI
    participant SVC as AnalysisService
    participant W as Worker(子进程)
    participant P as ProvenanceBuilder
    participant RS as ReportService
    participant MR as medreport

    U->>API: POST /api/workbench/run {file_id, task_id, params}
    API->>SVC: run_analysis(...)
    SVC->>W: 子进程 app.analysis_worker(spec.json)
    W->>W: adapter(df, params, out_dir) → 产物
    W->>SVC: manifest.json (artifacts + status)
    SVC->>P: build_provenance(spec, manifest, df_meta)
    P-->>SVC: 写 var/analysis/<run_id>/provenance.json
    SVC-->>API: manifest (+ provenance 引用)
    API-->>U: 结果

    U->>API: GET /api/workbench/provenance/<run_id>/graph
    API->>P: build_flow_graph(provenance)
    P-->>API: {nodes, links}
    API-->>U: ECharts 力导向渲染（复用 renderGraph）

    U->>API: POST /api/workbench/report/<run_id>
    API->>RS: generate_report(run_id)
    RS->>RS: 读 manifest.json + 产物 + provenance + registry
    RS->>MR: assemble(...) → ReportModel
    MR->>MR: HtmlRenderer → report.html
    MR->>MR: DocxRenderer → report.docx
    RS->>RS: 更新 manifest.artifacts
    RS-->>API: {html_url, docx_url}
    API-->>U: 报告链接

    U->>API: GET /api/workbench/artifact/<run_id>/report.docx
    API-->>U: FileResponse 下载
```

---

## 5. 有序任务列表（按依赖排序，≤5 个）

| Task ID | 任务名 | 源文件（新增/修改，相对仓库根） | 依赖 | 优先级 |
|---------|--------|----------------------------------|------|--------|
| **T01** | 项目基础设施 + 共享约定 | 修改 `webapp/pyproject.toml`（+python-docx）；修改 `webapp/app/config.py`（包路径 + 常量）；新增 `packages/medreport/pyproject.toml`；修改 `webapp/static/index.html`（nav/面板骨架 + 引入约定） | — | P0 |
| **T02** | #1 环境自检 + 自动更新 | 新增 `webapp/app/env_check.py`、`webapp/app/api/env.py`、`webapp/scripts/env_check.bat`、`webapp/scripts/update.bat`；修改 `webapp/app/main.py`（注册 env router）；修改 `webapp/static/index.html`（环境体检面板） | T01 | P0 |
| **T03** | #2 数据画像可视化 | 新增 `webapp/app/profiling.py`；修改 `webapp/app/api/advisor.py`（+profile_charts）；修改 `webapp/static/index.html`（画像图表区） | T01 | P0 |
| **T04** | #3 分析可追溯复现 + 数据流图 | 新增 `webapp/app/provenance.py`；修改 `webapp/app/analysis_service.py`、`webapp/app/analysis_worker.py`、`webapp/app/analysis_artifacts.py`（`_META_NAMES`）；修改 `webapp/app/api/workbench.py`（+provenance 端点）；修改 `webapp/static/index.html`（数据流图区） | T01 | P0 |
| **T05** | #4 报告导出（HTML→Word） | 新增 `packages/medreport/medreport/{__init__,model,assemble,render_html,render_docx}.py`；新增 `webapp/app/report_service.py`；修改 `webapp/app/api/workbench.py`（+report 端点）；修改 `webapp/static/index.html`（报告下载） | T04 | P0 |

> 说明：T02/T03/T04 互相独立（都只依赖 T01），可并行；T05 依赖 T04（报告嵌入 provenance 复现信息）。依赖链最短，避免长串线性阻塞。

---

## 6. 依赖包

**结论：本期唯一新增第三方依赖 = `python-docx`。**（已核实 `webapp/pyproject.toml` 当前无 jinja2 / docx / reportlab）

```
- python-docx>=1.1.0   # Word 报告导出（纯 Python，仅依赖 lxml）
```

- **HTML 报告**：用**纯 Python 字符串模板**（f-string + 辅助函数），**不引入 jinja2**（报告结构固定，模板引擎收益低）。
- **Word 报告**：`python-docx` 直接从 `ReportModel` 生成 `.docx`（不做 HTML→docx 解析）。理由：可靠的 HTML→docx 解析需 pandoc（外部二进制，非 pip 依赖）或 htmldocx（封装 python-docx、仅支持 HTML 子集），两者成本更高；直接 model→docx 更稳、可测、可精确套用 journal_style 字号/配色。
- **PDF 后置**（本期不新增 reportlab/weasyprint）：`python-docx` 产出的 `.docx` 可用 Word/浏览器导出 PDF 兜底，后续再决定是否加 PDF 渲染。
- #2 直方图正态统计复用 `scipy`（属 pyproject 已有 `stat` 可选组，**非新增**）；前端图全部 ECharts（已本地 vendor，非新增）。

---

## 7. 共享知识（跨文件约定）

1. **响应约定**：所有 API 成功返回业务 JSON 含 `ok: true`，失败抛 `HTTPException`（沿用现有 workbench/advisor 约定）；错误信息中文。
2. **#2 画像图表产物命名**（前端 ECharts 容器 id 与后端字段一一对应，不落盘）：
   - 容器 `profileHeatmap` / `profileHistograms` / `profileBalance`；
   - 图表数据字段固定 `missing_heatmap` / `histograms[]` / `category_balance[]`（见 §3.2）。
3. **#3 provenance 文件命名 / 存储路径**：
   - 路径：`var/analysis/<run_id>/provenance.json`（与 `manifest.json`/`spec.json` 同目录，复用 14 天清理）；
   - 文件名常量：`PROVENANCE_FILENAME = "provenance.json"`；
   - `analysis_artifacts._META_NAMES` 必须包含 `provenance.json`（不参与 zip/产物下载，防路径外泄）；
   - schema 常量：`kunai.analysis.provenance.v1`。
4. **#4 报告模板结构**（`ReportModel` 固定六段）：
   1. 标题/元信息（task label、run_id、created_at、elapsed）
   2. 方法（task + params，来自 `manifest.params` + `analysis_registry`）
   3. 结果图（`manifest.artifacts` 中 `kind="image"`，中文编号「图01_…」）
   4. 结果表（`kind="table"` 的 `.csv/.xlsx` 渲染为原生表，编号「表01_…」）
   5. 结论（纯模板拼装，无 LLM：`"本次 <task_label> 分析完成，样本量 N=<rows>，共产出 <M> 张图、<K> 张表。"`，任务特定指标从结果表抽取 AUC/OR/P 值等）
   6. 复现信息（provenance 的 fingerprint + 库版本 + 产物 hash）
5. **报告产物命名**：`report.html` / `report.docx`，落 `var/analysis/<run_id>/`，登记 `kind="report"`，复用 `/api/workbench/artifact/<run_id>/<name>` 下载。
6. **期刊风格映射**：HTML CSS 变量与 docx 样式均取自 `journal_style.style_by_id/palette_by_id` 的 `profile`（`fontFamily/baseFontSize/titleSize/colors/...`）；默认主题 `clinical_report` + `rpt_word_report` 调色板。
7. **合规红线**：provenance / 报告均**不落原始患者数据**（仅列名/shape/单向 hash）；报告若含结果表，只含统计汇总，不含逐样本原始转储（沿用 result_report 的「只收汇总表」原则）。

---

## 8. 任务依赖图

```mermaid
graph TD
    T01[T01 基础设施+共享约定] --> T02[T02 #1 环境自检+更新]
    T01 --> T03[T03 #2 画像可视化]
    T01 --> T04[T04 #3 可追溯+流图]
    T04 --> T05[T05 #4 报告导出]
```

---

## 9. 待明确事项（尽量少）

1. **「HTML→Word」的语义**：本设计采用「同一 `ReportModel` 分别渲染 HTML 与 docx」而非「解析 HTML 生成 docx」。若需求字面要求「HTML 解析→docx」，则需追加 `htmldocx`（封装 python-docx）或 pandoc（外部二进制）——**建议维持本设计的 model→双渲染方案**（更稳、可精确套期刊样式）。请主理人确认。
2. **报告默认期刊主题**：默认 `clinical_report`（大字清晰）还是 `radiology_series`（投稿规范）？建议默认 `clinical_report`，投稿可选切换。请确认。
3. **报告是否纳入「结论自动生成」的深度**：本期纯模板拼装（确定性、可复现），是否后续接 medllm 本地 RAG 生成更丰富的讨论段？本期**不接**（合规+确定性优先），请确认。
4. **数据流图是否需展示「多任务串联」**（如 descriptive→logistic 链路）：本期只做「单次运行的输入→任务→参数→产物」，跨任务串联留待 P1 课题管理。请确认边界。

> 其余（报告格式优先级 HTML→Word、环境自检只检测不装、provenance 不存原始数据）已在主理人拍板决策中锁定，无需再确认。
