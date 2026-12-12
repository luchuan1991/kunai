# `solutions`

方案编排（solutions）：把论文流水线写成声明式规格，逐步执行、断点续跑、留痕。| 需求 | 入口 ||------|------|

- 文件数：5，代码行数约 1255

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 24 | 方案编排（solutions）：把论文流水线写成声明式规格，逐步执行、断点续跑、留痕。| 需求 | 入口 ||------|------| |
| `catalog.py` | 172 | 内置方案目录：把常见研究设计做成"填列名就能跑"的模板。设计取舍 |
| `library.py` | 608 | Solution library: 19 unique study designs distilled from 42 original plans (sol1–42). |
| `runner.py` | 261 | 方案执行器：按步骤跑、断点续跑、每步留痕。三条硬规则 |
| `spec.py` | 190 | 方案编排：把一条论文流水线写成可校验、可续跑、可复现的声明式规格。为什么需要"方案"这一层 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `list_templates` | 函数 | `catalog.py` | 列出模板：id / 名称 / 任务类型 / 步骤数 / 说明。 |
| `build` | 函数 | `catalog.py` | 按模板生成方案对象，并用给定变量覆盖默认 ``vars``。 |
| `save_templates` | 函数 | `catalog.py` | 把全部模板落成 JSON，方便在编辑器里改造后再加载。 |
| `Step` | 类 | `library.py` | One step of a recipe. ``exec=False`` means it needs arrays / GPU, not just a CSV. |
| `load_solutions` | 函数 | `library.py` | 19 unique designs. |
| `load_original` | 函数 | `library.py` | 42 original plans (provenance ledger). |
| `get` | 函数 | `library.py` | Look up a design by new directory number (``sol9``), design id, or original plan. |
| `list_solutions` | 函数 | `library.py` | Table of the 19 designs, filterable by task / coverage / recipe / modality / centres. |
| `coverage_summary` | 函数 | `library.py` | How much of this library a clinician can run unaided (full coverage rate). |
| `recipe` | 函数 | `library.py` | Execution path of one design: step, function, input, runnable, reason. |
| `build` | 函数 | `library.py` | Turn a design into an executable spec (only ``exec=True`` steps). |
| `code` | 函数 | `library.py` | Copy-pasteable snippet; steps that need arrays/GPU appear as TODO comments. |
| `save_spec` | 函数 | `library.py` | Write the executable spec to disk so it can be edited by hand. |
| `export_plans` | 函数 | `library.py` | Materialise the 19 designs as one file each, plus an index ``README.md``. |
| `SolutionRunner` | 类 | `runner.py` | 执行一条 :class:`SolutionSpec`。 |
| `StepSpec` | 类 | `spec.py` | 一个步骤：调用某个函数，参数可引用变量。 |
| `SolutionSpec` | 类 | `spec.py` | 一条完整方案。``steps`` 的顺序即默认执行顺序（也支持依赖拓扑序）。 |

## 依赖

`pandas`

## 对外导出（`__init__.__all__`）

`SolutionSpec`、`StepSpec`、`SolutionRunner`、`catalog`、`library`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
