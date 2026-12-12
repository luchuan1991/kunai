# 分析工作台 · 技术设计与任务分解（ARCH）

> 项目：kunai webapp · 「分析工作台」P0 最小闭环
> 作者：架构师 · 高见远
> 输入：`docs/analysis-workbench-PRD.md`（v0.1 需求基线）
> 面向：工程师 · 寇豆码（实现输入）
> 语言：简体中文
> 范围：CSV/Excel 上传 → 临床统计 8 模块（三线表/逻辑回归/Cox 等）→ 出表格+图 → 下载。**不含** 深度学习/影像组学/知识图谱/ML 主线（P0-4 本期不碰）。

---

## 0. 结论速览（TL;DR）

- **执行模式**：白名单模块入口 + JSON 参数，走**独立 worker 子进程**（复用 `worker_agent.py` 的 stdin→stdout 受控协议），通过 `PYTHONPATH` 注入 `packages/` 直接 import medstat 真实函数；**绝不接受调用方提供的脚本路径/CLI**。
- **复用而非重写**：webapp 侧只写一层**薄适配器**（JSON 参数 → medstat 函数 → 写 xlsx/png 到产物目录），零统计逻辑重写。已实测确认 8 个目标模块的公开函数接口（见 §3.4）。
- **前端零构建**：继续单文件 `static/index.html`，新增 `data-page="workbench"` 三步向导视图，沿用现有 CSS 变量/卡片/按钮/spinner/`api()` 封装，本地 ECharts/Chart.js 离线可用。
- **产物落盘**：`webapp/var/analysis/<task_id>/`，与源码、上传原始数据隔离；支持单文件下载 + zip 打包 + 浏览器内预览。
- **开关**：所有执行经 `ALLOW_SCRIPT_EXECUTION` 门禁，临床环境返回 403。

---

## 1. 实现方案 + 框架选型

### 1.1 核心难点与选型

| 难点 | 方案 | 理由 |
| --- | --- | --- |
| medstat 是「函数库」而非「CLI」 | 薄适配层：JSON → DataFrame → 函数调用 → 写产物 | `run_analysis.py` 是写死路径的 demo，**真实可复用的是 `src/<pkg>/` 里的纯函数**（DataFrame in → DataFrame/Figure out），直接函数调用最干净 |
| 受控执行（不执行任意脚本） | **固定白名单注册表 + worker 子进程** | 复用 `app/execution.py` + `worker_agent.py` 的「白名单入口 + stdin/stdout JSON」范式；子进程隔离重科学依赖（lifelines/statsmodels/matplotlib），web 进程崩溃面可控 |
| 执行开关 | `ALLOW_SCRIPT_EXECUTION` 门禁 | 复用 `app/config.py` 既有开关，临床环境 403 |
| 出图（headless） | worker 环境固定 `MPLBACKEND=Agg` | 复用 `runner._radiomics_env()` 的思路，无 GUI 也能 `savefig` |
| 上传/预览需 pandas | web 进程直接 `import pandas` 读文件 + 类型推断 | 预览是只读操作，不属「执行」，与「受控执行」解耦；pandas 补进 webapp 依赖 |
| 前端三步向导 | 沿用单文件 + `data-page` 机制 | PRD 硬约束：零构建、深色主题、复用设计系统 |

### 1.2 后端新增/复用

- **新增包 `app/analysis/`**：`registry.py`（白名单）、`adapters.py`（适配层）、`worker.py`（受控 worker 入口）、`engine.py`（执行引擎/产物管理）。
- **新增 `app/storage.py`**：上传落盘、类型推断、产物路径安全解析（防目录穿越）。
- **新增路由 `app/api/analysis.py`**：upload / modules / run / tasks / artifacts / zip。
- **复用**：`config.package_paths()`（PYTHONPATH 注入）、`config.ALLOW_SCRIPT_EXECUTION/TIMEOUT/MAX_OUTPUT/MAX_UPLOAD_MB`、`runner._env_with_packages()`（可参考）、`clinical.py` 的 HTTP 状态码风格。

### 1.3 前端新增/复用

- **新增** `data-page="workbench"`：sidebar 导航项 + `<section id="page-workbench">` + `CRUMBS` 项 + 三步向导 JS（上传→配置→结果）。
- **复用**：`api()` 封装、`showToast()`、`esc()`、卡片/按钮/spinner/CSS 变量、本地 `echarts.min.js`（可选，森林图/KM 也可直接用 `<img>` 展示后端产出的 PNG，P0 先走 `<img>` 最稳）。

### 1.4 架构模式

三层：**API 路由（FastAPI）→ 执行引擎（engine，进程内）→ 受控 worker（子进程）→ medstat 适配层**。上传/预览在引擎层同步完成；统计执行下沉到子进程 worker。

---

## 2. 文件清单

| 相对路径（`E:\kunai\webapp\`） | 增/改 | 一句话职责 |
| --- | --- | --- |
| `app/analysis/__init__.py` | 新增 | 包骨架 |
| `app/analysis/registry.py` | 新增 | 8 模块白名单注册表（id → 标签/import 路径/函数名/参数 schema），唯一入口来源 |
| `app/analysis/adapters.py` | 新增 | 薄适配层：`run_table1/run_logistic/...` 8 个函数，JSON 参数 → medstat 调用 → 写 xlsx/png/svg |
| `app/analysis/worker.py` | 新增 | 受控 worker 入口：stdin JSON → 白名单校验 → 调 adapter → stdout JSON 产物清单 |
| `app/analysis/engine.py` | 新增 | 执行引擎：上传预览、运行（403 门禁 + subprocess）、产物清单/预览/下载/zip |
| `app/api/analysis.py` | 新增 | FastAPI 路由：upload/modules/run/tasks/artifacts/zip |
| `app/storage.py` | 新增 | 上传保存、CSV/Excel 读取 + 类型推断、产物路径安全解析、zip 打包 |
| `app/config.py` | 修改 | 新增 `VAR_DIR / ANALYSIS_DIR / UPLOADS_DIR`（支持 `KUNAI_VAR_DIR` 覆盖） |
| `app/main.py` | 修改 | `include_router(analysis_router)` |
| `pyproject.toml` | 修改 | 补 `pandas/openpyxl/numpy/scipy/statsmodels/lifelines/matplotlib/seaborn` 依赖 |
| `static/index.html` | 修改 | 新增工作台导航项 + 视图 + 三步向导 JS |
| `tests/test_analysis.py` | 新增 | upload / modules / run / artifacts / zip 集成测试 |
| `docs/analysis-workbench-ARCH.md` | 新增 | 本文档 |

---

## 3. 数据结构与接口

### 3.1 JSON Schema

#### (1) 上传响应 `POST /api/analysis/upload`（multipart `file`）

```json
{
  "ok": true,
  "dataset_id": "ds_3f2a9c1e8b07",
  "filename": "clinical.csv",
  "rows": 500,
  "columns": 12,
  "columns_meta": [
    {
      "name": "age",
      "dtype": "float64",
      "inferred_type": "numeric",      // numeric | categorical | datetime | unknown
      "missing_count": 0,
      "missing_pct": 0.0,
      "sample": [45, 62, 58]
    }
  ],
  "preview_rows": [ ["45", "男", "..."], ["62", "女", "..."] ]
}
```

- 上传约束：`≤ MAX_UPLOAD_MB`（默认 20MB）、扩展名 `.csv/.xlsx/.xls`；空表/编码失败返回 400 + 可读报错。

#### (2) 运行请求 `POST /api/analysis/run`

```json
{
  "dataset_id": "ds_3f2a9c1e8b07",
  "module": "table1",
  "params": {
    "group_col": "chemotherapy",
    "continuous": ["age", "BMI"],
    "categorical": ["gender", "degree"],
    "test_method": "auto"
  }
}
```

#### (3) 运行响应 / 产物清单（`AnalysisManifest`）

```json
{
  "ok": true,
  "task_id": "ana_9c1e8b07a2d4",
  "status": "completed",               // completed | failed | timeout | disabled
  "module": "table1",
  "elapsed_sec": 2.31,
  "artifacts": [
    {
      "name": "table1.xlsx",
      "type": "table",                  // table | figure | other
      "size": 18432,
      "url": "/api/analysis/artifacts/ana_9c1e8b07a2d4/table1.xlsx",
      "preview": { "columns": ["Variable", "Type", "P-value"], "rows": [["age","Continuous","0.042"]] }
    },
    {
      "name": "km_survival.png",
      "type": "figure",
      "size": 92160,
      "url": "/api/analysis/artifacts/ana_9c1e8b07a2d4/km_survival.png"
    }
  ],
  "stdout": "…截断到 MAX_OUTPUT…",
  "stderr": ""
}
```

#### (4) 模块目录 `GET /api/analysis/modules`

```json
{
  "modules": [
    {
      "id": "table1",
      "label": "三线表 Table 1",
      "icon": "📊",
      "desc": "基线特征表 + 组间差异 P 值",
      "params": [
        {"key":"group_col","label":"分组变量","type":"column","role":"categorical","required":true},
        {"key":"continuous","label":"连续变量","type":"columns","role":"numeric"},
        {"key":"categorical","label":"分类变量","type":"columns","role":"categorical"},
        {"key":"test_method","label":"检验方法","type":"enum","options":["auto","parametric","nonparametric"],"default":"auto"}
      ],
      "outputs": ["table","figure"]
    }
  ]
}
```

### 3.2 Pydantic 模型（后端）

```python
# app/api/analysis.py
class AnalysisRunRequest(BaseModel):
    dataset_id: str
    module: str
    params: dict[str, Any] = Field(default_factory=dict)

class Artifact(BaseModel):
    name: str
    type: Literal["table", "figure", "other"] = "other"
    size: int = 0
    url: str = ""
    preview: dict[str, Any] | None = None

class AnalysisManifest(BaseModel):
    ok: bool
    task_id: str
    status: Literal["completed", "failed", "timeout", "disabled"]
    module: str
    elapsed_sec: float = 0.0
    artifacts: list[Artifact] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
```

### 3.3 白名单注册表（`registry.py`，唯一入口来源）

```python
MODULES: dict[str, dict] = {
  "descriptive": {"label": "描述统计+正态性", "adapter": "run_descriptive", "module": "01_descriptive_normality",
                  "params": [...], "outputs": ["table", "figure"]},
  "table1":      {"label": "三线表 Table 1",   "adapter": "run_table1",     "module": "02_three_line_table",
                  "params": [...], "outputs": ["table", "figure"]},
  "hypothesis":  {"label": "假设检验",           "adapter": "run_hypothesis", "module": "04_hypothesis_testing",
                  "params": [...], "outputs": ["table"]},
  "logistic":    {"label": "逻辑回归 OR",        "adapter": "run_logistic",   "module": "08_logistic_regression",
                  "params": [...], "outputs": ["table", "figure"]},
  "km":          {"label": "KM 生存+Log-rank",  "adapter": "run_km",         "module": "10_survival_analysis",
                  "params": [...], "outputs": ["table", "figure"]},
  "cox":         {"label": "Cox 回归 HR",       "adapter": "run_cox",        "module": "11_cox_confounding",
                  "params": [...], "outputs": ["table"]},
  "psm":         {"label": "PSM 倾向匹配",       "adapter": "run_psm",        "module": "12_propensity_score_matching",
                  "params": [...], "outputs": ["table", "figure"]},
  "subgroup":    {"label": "亚组森林图",         "adapter": "run_subgroup",   "module": "14_subgroup_forest_plot",
                  "params": [...], "outputs": ["table", "figure"]},
}

def resolve(module_id: str) -> dict: ...      # 未命中 → 抛 ValueError（→ 422）
def validate(module_id: str, params: dict) -> dict: ...  # 校验必填列引用
```

> **安全边界**：`module_id` 只能命中 `MODULES` 的固定 key；`adapter` 是写死在 `adapters.py` 里的具名函数，**不做动态 `importlib.import_module` 任意字符串**（`worker.py` 里通过 `getattr(adapters, name)` 取固定函数，name 来自注册表而非调用方）。

### 3.4 白名单适配层函数签名（`adapters.py`）

> 统一约定：`def run_xxx(df: pd.DataFrame, params: dict, out_dir: Path) -> list[dict]`；
> 每个返回值 `{"name", "type", "path"}`，`type ∈ {table, figure}`。
> 表格统一写 `.xlsx`（`df.to_excel(..., index=False)`，依赖 openpyxl）；图写 `.png`（优先）+ 可选 `.svg`（`fig.savefig`）。

```python
def run_table1(df, params, out_dir) -> list[dict]:
    # params: group_col(必), continuous[], categorical[], test_method(auto), show_pvalues(默认 True)
    # medstat: 新版 three_line_table_generator.ThreeLineTableGenerator(data, group_col, continuous, categorical)
    #          .generate_table(show_pvalues=True) -> DataFrame（含 P-value）
    #          写 table1.xlsx；.visualize_distribution(output_dir=out_dir) 产分布图 PNG
    # 产出: table1.xlsx(table) + continuous_distributions.png / categorical_distributions.png(figure)

def run_descriptive(df, params, out_dir) -> list[dict]:
    # params: variables[]（数值列，默认自动取前 10 个数值列）
    # medstat: descriptive_normality.continuous_summary / shapiro_test / generate_baseline_table /
    #          histogram_with_normal_overlay / qq_plot
    # 产出: baseline_table.xlsx + normality_tests.xlsx(table) + histograms.png + qq_plots.png(figure)

def run_hypothesis(df, params, out_dir) -> list[dict]:
    # params: group_col(必), continuous[], categorical[], test_method(auto)
    # medstat: hypothesis_testing.run_all(df, group_col, continuous_cols, categorical_cols)
    # 产出: hypothesis_testing.xlsx(table)

def run_logistic(df, params, out_dir) -> list[dict]:
    # params: outcome(必, 0/1), features[]（协变量，支持分类列自动 get_dummies drop_first）
    # medstat: logistic_regression.univariate_fit(df, outcome, features) / multivariate_fit(...)
    #          logistic_regression.forest_plot(result_df, save_path=...)
    # 产出: univariate.xlsx + multivariate.xlsx(table) + forest_plot.png(figure)

def run_cox(df, params, out_dir) -> list[dict]:
    # params: duration(必), event(必, 0/1), exposure(必), covariates[]
    # medstat: cox_confounding.fit_all(df, duration, event, exposure, covariates) -> HR 对比表
    # 产出: cox_confounding.xlsx(table)   # Nomogram 本期不含（见 §8 待明确）

def run_km(df, params, out_dir) -> list[dict]:
    # params: duration(必), event(必, 0/1), group(必)
    # medstat: survival_analysis.test(df, duration, event, group) -> logrank 表
    #          survival_analysis.median_survival(...) -> 中位生存表
    #          survival_analysis.fit_and_plot(df, duration, event, group) -> Figure
    # 产出: logrank_test.xlsx + median_survival.xlsx(table) + km_survival.png(figure)

def run_psm(df, params, out_dir) -> list[dict]:
    # params: treatment(必), covariates[], caliper(可选), ratio(默认 1)
    # medstat: propensity_score_matching.run_psm(df, treatment, covariates)
    #          -> {"balance": DataFrame, "n_treated": int, "n_control": int}
    # SMD Love 图：包内未导出，adapter 内联 ~30 行 matplotlib 绘制（非统计逻辑，见 §3.4 注）
    # 产出: psm_balance.xlsx(table) + psm_smd_balance.png(figure)

def run_subgroup(df, params, out_dir) -> list[dict]:
    # params: outcome(必, 0/1), treatment(必), subgroup_var(必), covariates[]
    # medstat: subgroup_forest_plot.subgroup_analysis(df, outcome, treatment, subgroup_var, covariates)
    #          -> DataFrame（attrs 含 p_interaction/lr_stat/df_interaction）
    #          subgroup_forest_plot.forest_plot(results, save_path=...)
    # 产出: subgroup_results.xlsx(table) + forest_plot.png(figure)
```

**注（PSM Love 图）**：`propensity_score_matching` 的 `__init__.py` 只导出 `run_psm` 等，SMD 条形图绘制函数写在 `run_analysis.py` 的 `plot_smd` 里未导出。适配层将其**内联复制**（约 30 行 matplotlib 绘图，输入是 `run_psm` 返回的 `balance` 表，纯可视化非统计逻辑），符合「不重写统计」约束。

### 3.5 存储层（`storage.py`）关键签名

```python
def save_upload(upload_file) -> dict:            # 校验大小/扩展名 → 存 var/uploads/ds_<hex>.<ext> → 返回 dataset_id
def dataset_path(dataset_id: str) -> Path:       # 安全解析（仅限 UPLOADS_DIR 内）
def read_dataframe(path: Path) -> pd.DataFrame:  # CSV(编码探测)/Excel 读取
def infer_columns(df) -> list[dict]:             # 列名/dtype/推断类型/缺失统计/前 3 值
def resolve_artifact(task_id: str, name: str) -> Path:  # 仅限 ANALYSIS_DIR/<task_id>/ 内，防穿越
def list_artifacts(task_id: str) -> list[dict]:  # 扫产物目录
def zip_artifacts(task_id: str) -> Path:         # 打包 zip
```

### 3.6 引擎（`engine.py`）关键签名

```python
def upload(upload_file) -> dict
def get_dataset(dataset_id) -> dict
def list_modules() -> dict
def run(dataset_id: str, module: str, params: dict) -> AnalysisManifest   # 403 门禁 + subprocess
def get_manifest(task_id) -> AnalysisManifest
def download_artifact(task_id, name, as_attachment=False) -> Path
def download_zip(task_id) -> Path
```

### 3.7 类图

见 `docs/arch/modules/class-diagram.mermaid`。

---

## 4. 程序调用流程

### 4.1 时序图（上传 → 配置 → 运行 → 下载）

见 `docs/arch/modules/sequence-diagram.mermaid`，要点：

1. **上传**：前端 `POST /upload`（multipart）→ engine 校验大小/扩展名 → storage 落盘 `var/uploads/ds_<hex>` → pandas 读 + 类型推断 → 返回预览 JSON。
2. **取模块**：前端 `GET /modules` → registry 的 8 模块 + 参数 schema → 渲染任务卡片 + 参数面板（列下拉来自上传预览）。
3. **运行**：前端 `POST /run`（dataset_id + module + params）→ engine 先 `_check_enabled()`（关闭→403）→ 生成 `task_id = ana_<hex>` + `out_dir = var/analysis/<task_id>/` → 组装 worker payload → `subprocess.run([SCRIPT_PYTHON, worker.py], stdin=payload, env=package_paths()+MPLBACKEND=Agg)` → worker 白名单校验 → adapter 调 medstat → 写 xlsx/png → stdout 返回产物 JSON → engine 回读预览 → 返回 `AnalysisManifest`。
4. **下载**：前端 `GET /artifacts/{task_id}/{name}`（单文件，`?download=1` 强制附件）或 `GET /tasks/{task_id}/zip`（打包）。

---

## 5. 任务列表（实现顺序）

> 4 个任务，仅 `T02→T01→` 单链依赖，最小线性依赖。每个任务完成即「可验证增量」。

| Task | 名称 | 涉及文件 | 依赖 | 优先级 |
| --- | --- | --- | --- | --- |
| T01 | 后端基础设施：配置 + 存储 + 依赖 | `app/config.py`(改) `app/storage.py`(新) `app/analysis/__init__.py`(新) `pyproject.toml`(改) | — | P0 |
| T02 | 白名单注册表 + medstat 适配层 + 受控 worker | `app/analysis/registry.py`(新) `app/analysis/adapters.py`(新) `app/analysis/worker.py`(新) | T01 | P0 |
| T03 | 执行引擎 + 分析 API 路由 + 注册 | `app/analysis/engine.py`(新) `app/api/analysis.py`(新) `app/main.py`(改) | T02 | P0 |
| T04 | 前端工作台视图 + 端到端联调 + 测试 | `static/index.html`(改) `tests/test_analysis.py`(新) `docs/analysis-workbench-ARCH.md`(新) | T03 | P0 |

**实现顺序说明**：

- **T01**（基础设施）：先在 `config.py` 加 `VAR_DIR/ANALYSIS_DIR/UPLOADS_DIR`（`KUNAI_VAR_DIR` 覆盖）；`storage.py` 实现上传落盘 + 读取 + 类型推断 + 路径安全解析；`pyproject.toml` 补科学依赖。产出「可单测的存储层」。
- **T02**（白名单+适配层，**核心风险点**）：`registry.py` 定死 8 模块入口与参数 schema；`adapters.py` 逐模块对齐 medstat 真实函数签名（见 §3.4）；`worker.py` 实现 stdin→stdout 协议。**建议先写一个最小 `python -c` 冒烟脚本逐个模块跑通 8 个 adapter**，再进 T03。
- **T03**（引擎+API）：`engine.py` 把 T01/T02 串起来（403 门禁 + subprocess + 产物清单）；`api/analysis.py` 暴露 6 个端点；`main.py` 注册。此时后端可被 curl 完整驱动。
- **T04**（前端+联调）：`index.html` 加导航 + 三步向导（上传预览 → 8 卡片 + 参数面板 → 结果表格/图预览 + 下载/zip）；补集成测试。前端依赖 T03 的 API 契约，故排最后。

> 前端为 PRD 硬约束「单文件前端」下的单文件修改（约 +500 行 JS/HTML）；T04 同时覆盖「联调 + 测试」这两个跨文件活动，符合「任务 ≥3 文件」的分组原则。

---

## 6. 依赖包列表

> 复用现有环境为主；medstat 依赖已在其 `packages/medstat/pyproject.toml` 声明。webapp `pyproject.toml` 当前**只有** fastapi/uvicorn/pyyaml/python-multipart，需补齐 worker 与上传预览所需：

```
# 新增（webapp pyproject.toml dependencies，与 medstat 对齐）
pandas>=1.5          # 上传读取 + 类型推断 + 适配层数据框
numpy>=1.23          # 数值（medstat 传递依赖）
openpyxl>=3.1        # xlsx 读写（表格产物 + 预览回读）
scipy>=1.9           # 统计检验
statsmodels>=0.13    # 逻辑回归
lifelines>=0.27      # KM / Cox
matplotlib>=3.6      # 出图（worker 内 Agg 后端）
seaborn>=0.12        # 部分 medstat 模块绘图

# 已存在，无需新增
fastapi / uvicorn / pyyaml / python-multipart
```

**环境评估**：这些包是否已在当前解释器？medstat 目录内已有 `output/` 产物，说明历史上跑通过 demo，**大概率已安装**；但需工程师在 T01 阶段用 `python -c "import pandas, lifelines, statsmodels, openpyxl, matplotlib"` 实测确认，缺失则 `pip install` 补齐。`SCRIPT_PYTHON` 默认回退当前解释器（`config.SCRIPT_PYTHON`），如需专用 env 用 `KUNAI_PYTHON_EXECUTABLE` 指定。

---

## 7. 共享知识（跨文件约定）

1. **ID 格式**：数据集 `ds_<uuid4().hex[:12]>`；任务 `ana_<uuid4().hex[:12]>`。
2. **目录约定**：上传 `var/uploads/`；产物 `var/analysis/<task_id>/`；均相对 `BASE_DIR`，支持 `KUNAI_VAR_DIR` 覆盖（与 `KUNAI_CLINICAL_DB_PATH` 风格一致）。
3. **产物格式**：表格 `.xlsx`（优先）→ 回退 `.csv`；图 `.png`（优先）+ 可选 `.svg`；所有产物写入 `out_dir` 后由 engine 回读生成 `preview`。
4. **安全**：所有路径经 `storage.resolve_artifact/dataset_path` 校验（`resolve()` 前缀校验），**禁止**把调用方提供的文件名/路径直接拼进文件系统；`module_id` 必须命中 `registry.MODULES`，adapter 经 `getattr(adapters, 注册表固定名)` 取函数，**禁止**动态 import 任意字符串。
5. **执行开关**：`engine.run()` 入口 `if not ALLOW_SCRIPT_EXECUTION: raise HTTPException(403)`；`config.yaml` 默认 `false`，研究环境用 `KUNAI_ALLOW_SCRIPT_EXECUTION=1` 显式开启。
6. **worker 协议**：stdin 一条 JSON `{task_id, dataset_path, module, params, out_dir}`；stdout 一条 JSON `{status:"ok", result:{artifacts:[...], stdout, stderr}}` 或 `{status:"error", message:"<TypeName>"}`（错误不回显原始数据引用，对齐 `worker_agent.py`）。
7. **环境变量**：worker 子进程 env 注入 `package_paths()` + `MPLBACKEND=Agg`；`matplotlib.use("Agg")` 在 import medstat 前执行。
8. **错误码约定**：
   - `403` 执行被禁 / 未允许
   - `404` dataset/task/artifact 不存在
   - `422` 未知模块 / 参数非法（列引用不存在 / 类型不符）
   - `400` 上传非法（超大小 / 扩展名 / 空表 / 编码失败）
   - `502` worker 崩溃 / 返回无效 JSON（映射 manifest `status="failed"`）
9. **stdout/stderr 截断**：复用 `MAX_OUTPUT`（8000 字符）截断后返回。
10. **前端**：沿用 `api()` / `showToast()` / `esc()` / CSS 变量 / 深色主题；结果图 P0 用 `<img src=artifact.url>` 直接展示 PNG（最稳），ECharts 仅在需要前端重绘时启用。

---

## 8. 待明确事项（需主理人/用户拍板）

1. **【阻塞·需拍板】Cox Nomogram 映射**：PRD P0-3 写「⑤ Cox 回归 HR+Nomogram（11）」，但 `11_cox_confounding` **只实现 HR 逐步校正表，无 Nomogram**；Nomogram 逻辑在 `13_clinical_prediction_model`（列线图）。**建议**：本期 Cox 模块先交付 HR 对比表（module 11），Nomogram 后置为 P1（module 13 单独接入）或本期直接把 `cox` 的图位留空。
2. **【需确认】置信水平参数**：PRD 提「置信水平」参数，但 medstat 内部 CI 硬编码 95%（`Config.CONFIDENCE_LEVEL`、z=1.96）。**建议**：MVP 固定 95%，前端展示但置灰；参数化需改 medstat，列为 P1。
3. **【需确认】参考组（reference group）**：逻辑回归 `multivariate_fit` 对分类变量 `get_dummies(drop_first=True)`，第一水平为参照，**无法自定义参考组**；Cox 仅接受数值列。**建议**：MVP 不做自定义参考组，前端说明「分类变量首类为参照」；自定义参考组列 P1。
4. **【需确认】上传数据落盘与清理**：`var/uploads/` 会保留原始数据副本。PRD 建议「脱敏提示 + 定期清理」。**建议**：MVP 上传页提示「请使用脱敏数据」；清理策略（7~30 天）P1 实现，本期先不自动删。
5. **【需确认】执行同步 vs 异步**：PRD 推荐 CPU 秒级任务同步返回。本设计按**同步**实现（`engine.run()` 直接等 worker 返回，前端 `await`）；超时复用 `TIMEOUT=300s`。若未来需要异步队列（P1-5），`engine.run` 的产物落盘 + task_id 协议无需变更，仅包装调度层。
6. **【需确认】是否引入 ECharts 前端重绘**：P0 结果图用后端 PNG `<img>` 展示最稳；若需交互式（KM 悬停、森林图缩放）再启 ECharts 重绘，工作量 +1 日，建议 P1。

---

## 附：目标 medstat 模块接口对照（实测确认）

| 白名单 id | medstat 包 | 关键函数（已打开源码确认签名） | 返回 |
| --- | --- | --- | --- |
| table1 | `three_line_table_generator`(新)/`three_line_table`(旧) | `ThreeLineTableGenerator(data, group_col, continuous, categorical).generate_table(show_pvalues=True)` | DataFrame（含 P-value） |
| descriptive | `descriptive_normality` | `continuous_summary(df, cols)` / `shapiro_test(df, cols)` / `generate_baseline_table(df, continuous_cols, categorical_cols, save_path)` / `qq_plot` / `histogram_with_normal_overlay` | DataFrame / 图 |
| hypothesis | `hypothesis_testing` | `run_all(df, group_col, continuous_cols, categorical_cols)` | DataFrame |
| logistic | `logistic_regression` | `univariate_fit(df, outcome, features)` / `multivariate_fit(df, outcome, features)` / `forest_plot(result_df, save_path)` | DataFrame / Figure |
| km | `survival_analysis` | `test(df, duration, event, group)` / `median_survival(...)` / `fit_and_plot(df, duration, event, group)` | DataFrame / Figure |
| cox | `cox_confounding` | `fit_all(df, duration, event, exposure, covariates, model_specs=None)` | DataFrame（model/HR/ci/p） |
| psm | `propensity_score_matching` | `run_psm(df, treatment, covariates, caliper=None, ratio=1)` → dict(balance/n_treated/n_control) | dict |
| subgroup | `subgroup_forest_plot` | `subgroup_analysis(df, outcome, treatment, subgroup_var, covariates)` / `forest_plot(results, save_path)` | DataFrame(attrs 含交互) / Figure |

> 8 个包均可经 `config.package_paths()` 注入后直接 `import`（`02_three_line_table` 经 `MEDSTAT_LIB_DIRS` + `src` 双路径覆盖）。
