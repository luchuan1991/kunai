# `core`

kunai_std 核心层：配置、结果、IO、设备、校验、能力注册。

- 文件数：12，代码行数约 3119

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 24 | kunai_std 核心层：配置、结果、IO、设备、校验、能力注册。 |
| `citation.py` | 225 | 软件引用：论文里"用什么软件做的统计"该怎么写。为什么需要它 |
| `config.py` | 141 | kunai_std · 统一配置与运行上下文。设计约束（与 kunai 主仓一致） |
| `device.py` | 117 | 设备解析：NPU / CUDA / CPU 三态，一处判断，全库复用。为什么不让各模块自己写 ``torch.cuda.is_available()`` |
| `fonts.py` | 135 | 中英文字体统一：一张图里中文不缺字、英文用出版字体。为什么需要这一层 |
| `i18n.py` | 340 | 图表语言：同一套分析，按投稿目标出中文图或英文图。为什么不是"中英混排字体" |
| `io.py` | 134 | 输入输出与作图风格：把"临床数据"和"期刊图"这两件事固定下来。两条约定 |
| `paper_qa.py` | 888 | 论文类型问答库：把「这个平台能写哪类论文」变成可查的能力索引。为什么需要这一层 |
| `registry.py` | 470 | 能力注册表：六条能力线 → 可调用入口。为什么要有它 |
| `result.py` | 215 | 统一结果对象：任何分析都返回同一个 Result，产物落到同一个 run 目录。为什么必须统一 |
| `theme.py` | 324 | 配色：一个开关控制全库出图的主色序列，语义色单独可换。为什么需要这一层 |
| `validate.py` | 106 | 数据校验与 PHI 扫描：在算法之前把"脏数据"和"隐私风险"拦住。三条规则 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `software_info` | 函数 | `citation.py` | 当前环境下的软件与依赖版本（缓存，避免重复导入）。 |
| `cite_text` | 函数 | `citation.py` | 生成方法学句子。 |
| `bibtex` | 函数 | `citation.py` | BibTeX 条目（``@software``）。 |
| `citation_block` | 函数 | `citation.py` | Markdown 引用块：中文介绍 + 英文 Methods + BibTeX + 使用提醒。 |
| `cite_json` | 函数 | `citation.py` | — |
| `RunContext` | 类 | `config.py` | 一次分析的上下文。传给所有对外函数，保证产物落同一个目录。 |
| `KuaiConfig` | 类 | `config.py` | 全局配置。用 :func:`load` 从环境变量构造，不要直接 new。 |
| `load` | 函数 | `config.py` | 读取（并缓存）全局配置。 |
| `reset` | 函数 | `config.py` | 测试专用：注入自定义配置。 |
| `DeviceInfo` | 类 | `device.py` | — |
| `resolve` | 函数 | `device.py` | 按 ``prefer`` 或环境变量解析设备。显式指定但不可用时**报错**，不静默降级。 |
| `torch_device` | 函数 | `device.py` | 返回 ``torch.device``。仅在真正需要 torch 的 DL 模块里调用。 |
| `report` | 函数 | `device.py` | 给自检脚本/日志用的设备摘要。 |
| `amprec` | 函数 | `device.py` | 混合精度策略：NPU 用 bfloat16（910B 对 bf16 支持最好），CUDA 用 float16。 |
| `available_fonts` | 函数 | `fonts.py` | 按类别列出本机可用的候选字体，供 ``kunai-std doctor`` 与排查用。 |
| `font_stack` | 函数 | `fonts.py` | 返回按「英文优先、中文回退」排列的字体栈（只含本机可用字体）。 |
| `set_font` | 函数 | `fonts.py` | 设置全局字体并返回实际生效的字体栈。 |
| `set_language` | 函数 | `fonts.py` | 只切语言，不动衬线/字号。 |
| `get_language` | 函数 | `fonts.py` | — |
| `L` | 函数 | `fonts.py` | 双语标签：中文环境返回 ``zh``，英文环境返回 ``en``。用法::ax.set_xlabel(L("随访时间（月）", "Follow-up (months)")) |
| `bilingual` | 函数 | `fonts.py` | 中英并排（适合内部汇报图，不需要切换语言）。 |
| `set_column_labels` | 函数 | `i18n.py` | 登记数据列名的英文写法，翻译图表时一并替换。例：``ks.set_column_labels({"收缩压": "SBP", "舒张压": "DBP"})``。 |
| `column_labels` | 函数 | `i18n.py` | — |
| `translate` | 函数 | `i18n.py` | 把一段中文标签翻成英文；已是英文则原样返回。 |
| `has_chinese` | 函数 | `i18n.py` | — |
| `translate_figure` | 函数 | `i18n.py` | 就地翻译整张图的文字，返回仍含中文的残留文本（供提示用户）。覆盖：总标题、各子图标题、轴标签、刻度标签、图例、annotate/文本标注。 |
| `figure_language` | 函数 | `i18n.py` | 粗判一张图是中文还是英文（有汉字即视为中文）。 |
| `read_table` | 函数 | `io.py` | 读 csv/tsv/xlsx，自动处理编码与缺失值记号。 |
| `save_table` | 函数 | `io.py` | — |
| `write_json` | 函数 | `io.py` | — |
| `read_json` | 函数 | `io.py` | — |
| `style` | 函数 | `io.py` | 应用期刊图风格，返回 matplotlib.pyplot。配色由 :mod:`kunai_std.core.theme` 统一管理：``style()`` 会把当前主题写进 |
| `save_fig` | 函数 | `io.py` | — |
| `fmt_p` | 函数 | `io.py` | P 值格式化：<0.001 一律写作 ``<0.001``（期刊通用规范）。 |
| `p_stars` | 函数 | `io.py` | — |
| `ci_text` | 函数 | `io.py` | ``1.23 (0.98–1.55)`` 风格的估计值+置信区间文本。 |
| `PaperType` | 类 | `paper_qa.py` | 一类论文的完整画像。 |
| `match_question` | 函数 | `paper_qa.py` | 把一句自然语言问题路由到论文类型。打分 = 关键词命中（权重 3）× 长度占比 + 问句字面二元组重叠（权重 1）。关键词权重更高，因为"轨迹""竞争风险"这类术语是强信号； |
| `matrix` | 函数 | `paper_qa.py` | 返回论文类型矩阵（pandas.DataFrame，按状态排序）。 |
| `summary` | 函数 | `paper_qa.py` | 给一行统计：可做 / 部分 / 不可做 各多少类。 |
| `to_markdown` | 函数 | `paper_qa.py` | 生成 docs/PAPER_TYPES.md 的正文（文档随代码走，不手写）。 |
| `Capability` | 类 | `registry.py` | — |
| `by_line` | 函数 | `registry.py` | — |
| `find` | 函数 | `registry.py` | — |
| `summary` | 函数 | `registry.py` | 供 ``kunai-std list`` 与门户使用。 |
| `Result` | 类 | `result.py` | 一次分析的完整产出。 |
| `register` | 函数 | `theme.py` | 让某个模块的 ``PALETTE`` 常量跟随主题切换。各绘图模块在文件末尾调用一次即可，``use()`` 时会把新色板写回这些变量， |
| `available` | 函数 | `theme.py` | 可用主题 → 颜色数。 |
| `use` | 函数 | `theme.py` | 切换主题（全局生效，影响之后绘制的图）。 |
| `palette` | 函数 | `theme.py` | 当前序列色。 |
| `colors` | 函数 | `theme.py` | 取 ``n`` 个颜色（超出长度时循环，保证任何分组数都有色可用）。 |
| `color` | 函数 | `theme.py` | 取单个颜色。 |
| `semantic` | 函数 | `theme.py` | 语义色：``up`` / ``down`` / ``neutral`` / ``ref`` / ``grid`` / ``highlight`` / ``na``。 |
| `dark` | 函数 | `theme.py` | 切到深色语义色（PPT/深底展板用），不改序列色。 |
| `current` | 函数 | `theme.py` | 当前主题快照，便于写进报告以便复现。 |
| `apply` | 函数 | `theme.py` | 把当前主题写进 matplotlib rcParams（``style()`` 内部会调用）。设置 ``axes.prop_cycle`` 后，未显式指定颜色的 ``plot/scatter`` 会自 |
| `describe` | 函数 | `theme.py` | 一句话说明当前主题（写进图注或 run 记录）。 |
| `from_cmap` | 函数 | `theme.py` | 取 matplotlib colormap 的前 ``n`` 个颜色。原平台的 ``display.colors`` 可以直接写 ``Set1`` / ``viridis`` / ``gist_yar |
| `from_config` | 函数 | `theme.py` | 按配置里的配色字段切换主题。支持三种来源，写法与原平台的 ``config.yaml`` 对齐::display.colors: Set1                                |
| `save` | 函数 | `theme.py` | 把当前配色写进配置文件（与方案一起存档，换机器出图颜色不变）。 |
| `require_columns` | 函数 | `validate.py` | 缺列立刻失败，并把可用列名回显，减少来回沟通。 |
| `coerce_binary` | 函数 | `validate.py` | 把临床常见的二分类写法统一成 0/1。无法识别时报错而不是静默变 NaN。 |
| `scan_phi` | 函数 | `validate.py` | 扫描可能的直接标识符。返回命中的列名列表；``strict=True`` 时直接抛错。 |
| `drop_incomplete` | 函数 | `validate.py` | 按列删除缺失过多的行；删除后保留率低于 ``min_keep`` 时抛错（数据质量红线）。 |
| `numeric_frame` | 函数 | `validate.py` | 强制转数值；转换后全空或含非法字符的列直接报错（不静默丢列）。 |

## 依赖

`matplotlib`、`numpy`、`pandas`、`torch`

## 对外导出（`__init__.__all__`）

`theme`、`KuaiConfig`、`RunContext`、`load`、`reset`、`DeviceInfo`、`amprec`、`device_report`、`resolve`、`torch_device`、`JOURNAL`、`ci_text`、`fmt_p`、`p_stars`、`read_table`、`save_fig`、`style`、`CAPABILITIES`、`LINES`、`by_line`、`find`、`summary`、`Result`、`coerce_binary`、`drop_incomplete`、`numeric_frame`、`require_columns`、`scan_phi`、`bibtex`、`cite_text`、`citation_block`、`cite_json`、`software_info`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
