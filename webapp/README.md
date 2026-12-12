# kunai · 医学 AI 全栈平台（webapp）

> 面向医学科研的一站式平台门户：**FastAPI 后端 + 专业前端导航 + 隔离研究环境可运行的教学脚本**。
> 门户展示的包 / 方案 / 课程 / 数据集 / 工具全部由后端**实时扫描仓库**生成，与代码库保持一致，杜绝写死数字。

> 临床集成请先阅读 [`../docs/CLINICAL_PLATFORM.md`](../docs/arch/CLINICAL_PLATFORM.md)。教学脚本与临床任务已分层：临床环境默认禁用脚本执行，且不接受原始患者数据。

---

## 功能特性

- **动态平台门户**：核心库（14 包）、端到端方案（39 个）、课程（6 模块）、数据集、工具箱均由后端扫描真实目录，前端只负责渲染。
- **技术资产库（102 章方法论）**：解析 `docs/医学AI通用技术资产库.md`，按主题索引归类为 18 个分类，支持全文搜索与章节详情（含来源标注、条目化方法论、关联平台资源）。
- **知识关联图谱**：方法论分类 ↔ 核心库 ↔ 脚本主线 ↔ 论文方案的关联网络（ECharts 力导向图，可拖拽缩放，点击节点跳转）。
- **六条研究主线**：临床统计 → 机器学习 → 深度学习 → 大语言模型 → 知识图谱 → 端到端方案，每条主线挂载对应教学脚本。
- **脚本在线查看 / 执行**：点击子模块卡片查看脚本源码，一键运行并把 stdout/stderr 实时回显到前端。
- **专业设计系统**：统一色彩令牌 / 排版 / 圆角 / 阴影 / 焦点环，深色主题，导航 SVG 图标，加载骨架屏与空态。
- **后端连接状态灯**：顶栏 / 侧栏实时显示 FastAPI 是否在线。

---

## 目录结构

```
webapp/                       ← 一个可 pip 安装的包：前后端同包，靠"分区"隔离，不物理拆分
├── app/                      ① 服务层（后端）：FastAPI 应用包，pip 包名固定为 app
│   ├── main.py                  应用工厂 + 静态托管 + 健康检查
│   ├── config.py                配置加载 + packages 路径解析（注入 PYTHONPATH）
│   ├── knowledge.py             技术资产库解析器（读 docs/methods/医学AI通用技术资产库.md）
│   ├── runner.py                脚本执行器（列出 / 读取 / 执行）
│   └── api/                     HTTP 路由（40+ 个模块，一域一路由文件）
├── static/                   ② 界面层（前端）：原生 JS，无构建、无框架
│   ├── index.html               页面骨架 + 侧边栏导航
│   ├── assets/                  app.js / core.js / pages*.js / style.css
│   ├── draw/                    科研作图引擎与素材
│   └── tools/                   工具页静态资源与示例数据
├── content/                  ③ 内容层：运行时由后端读取的 md 内容
│   └── tutorials/               教学教程（TUTORIALS_DIR，原 webapp/docs/教程/）
├── scripts/                  ④ 教学脚本（config.yaml 的 scripts_dir 指向此处）
│   ├── 1_clinical_statistics/   (11) 统计
│   ├── 2_machine_learning/      (4)  机器学习
│   ├── 3_deep_learning/         (7)  深度学习
│   ├── 4_llm/                   (5)  大语言模型
│   ├── 5_knowledge_graph/       (1)  知识图谱
│   └── 6_solutions/             (5)  完整方案
├── tests/                    ⑤ 测试：pytest（Python 契约）+ *.js 冒烟（jsdom）
├── var/                      ⑥ 运行产物：上传、任务、缓存、日志（不进版本库）
├── clinical_workloads/       临床任务的受控入口模块（entrypoint 契约，勿移动）
├── config.yaml               配置：端口 / 脚本目录 / packages 路径 / 执行开关
├── pyproject.toml            元数据 + 依赖（版本号单一来源）
├── run.py                    启动入口（python run.py）
├── appWithFront.py           兼容入口（19999 端口，转发到同一 app）
├── gap_console.py            CLI 控制台
├── worker_agent.py           子进程任务代理（按 entrypoint 白名单加载）
├── node_modules/             仅服务 tests/*.js 的 jsdom；主界面无任何 node 依赖
└── 点我运行.bat              Windows 一键启动
```

### 六区职责（为什么这样分）

| 区 | 目录 | 归谁改 | 判定标准 |
|---|---|---|---|
| ① 服务层 | `app/` | 后端 | 会被 FastAPI 导入执行的 .py |
| ② 界面层 | `static/` | 前端 | 浏览器直接加载的 html/js/css |
| ③ 内容层 | `content/` | 内容/教学 | 后端读取渲染的 md，改它不需要重启 |
| ④ 教学脚本 | `scripts/` | 教学 | 被 `runner.py` 当子进程执行的独立脚本 |
| ⑤ 测试 | `tests/` | 全员 | 不被应用导入 |
| ⑥ 产物 | `var/` | 运行时 | 程序生成，可随时清理 |

**为什么不把 app/ 与 static/ 拆成两个物理目录**：`webapp/` 是可 pip 安装的包，
`app.main` 的导入链、40+ 个 `from ..config import` 相对导入、以及
`app.mount("/static", StaticFiles(...))` 的路径解析都绑定在同一包内。
拆开会全部打断，而四端发布（win/mac/linux/web）的差异本来就应该由构建配置表达，
不需要动目录 —— 详见 [`../release/README.md`](../release/README.md)。


---

## 研究台（19 条能力线）

`static/` 里的前端**曾整体缺失**（`config.yaml` 指向 `static`，但目录不存在，`/` 直接 500）。
现已重做为覆盖 `kunai_std` 全部能力线的单页应用，与 OneKey 那类「方案 → 运行详情」的差别是：
左侧按**研究入口**（能力线）组织，右侧永远是「选数据 → 填参数 → 跑 → 看表和图」。

| 页面 | 地址 | 说明 |
|---|---|---|
| 概览 | `#/` | 环境、19 条线入口、最近运行 |
| 能力线 | `#/line/ml` … | 该线全部命令（参数数、依赖、运行按钮） |
| 临床统计 | `#/stats` | Zstats 风格：左侧 11 组方法树（106 个入口）＋右侧表单，**内置示例数据，点开即跑**；R 可用的方法走 R |
| 科研作图 | `#/figures` | 图库（48 模板）→ 上传表 → 映射 2–4 个字段即出图；图注与参数一并给 |
| 微生物生信 | `#/microbiome` | 8 类 32 项：预处理 / 进化树 / 组成 / 多样性 / 网络 / 标志物 / 环境因子 / 群落模型 |
| 肿瘤生信 | `#/tumor` | 5 类 15 项：突变总览 / 突变图谱 / 单基因 / 共现互斥 / 进阶（CNV、Signature…） |
| 单细胞分析 | `#/sc` | 6 类 17 项：流程 / 降维分群 / 组成比较 / 表达标记 / 细胞状态 / 进阶 |
| 转录组分析 | `#/tr` | 5 类 18 项：差异分析 / 富集 / 基因集评分 / 相关互作 / 进阶 |
| 组学分析 | `#/om` | 4 类 16 项：蛋白组 / 代谢组 / 基因组（甲基化）/ 机器学习流程 |
| 运行详情 | `#/run/<entry>` | 数据选择（示例/上传）＋参数表单（必填/进阶）＋日志＋结果＋下载 |
| 研究助手 | `#/assistant` | 给数据和问题，规则推荐候选方法，一键打开并运行（harness） |
| 代码浏览 | `#/code` | 只读浏览 `kunai_std/` 源码（命令在哪实现） |
| 缺口复现 | `#/gaps` | G1–G13，参数表单与 `kunai-std gap` 一致 |
| 运行记录 | `#/jobs` | 全部任务；产物在 `_data/_outputs/runs/` |

### 临床统计（`#/stats`，106 个入口）

左侧按任务分 11 组（基础统计 / 差异检验 / 回归与相关 / 生存分析 / 诊断与预测 /
倾向性评分 / 中介·亚组·趋势 / 降维与聚类 / 纵向与轨迹 / Meta 分析 / 样本量与信效度）。

* **示例数据**：`data/stats/` 下 14 张模拟表（主队列 320×51、重复测量长表、量表条目、
  Meta、竞争风险、率标准化、复杂抽样、计数过程、训练/验证、PSM 匹配后、森林图/三线表结果表、GBD），
  由 `scripts/make_stats_example_data.py` 固定种子生成。打开任一入口，数据与参数已按该方法的
  列语义填好，点「开始运行」即可；换数据时会自动清掉新表里没有的列。
* **R 引擎**：装了 R 且包齐全时，序数 CFA（lavaan）、复杂抽样（survey）、多重插补（mice）、
  竞争风险（cmprsk）、惩罚回归（glmnet）、PSM/MatchIt、rms 列线图与校准、dcurves 决策曲线、
  metafor 的 Meta 等一律走 R；实际引擎写进结果的 `metrics.engine`，没 R 时按方法回退 Python 并注明。
  `rbridge` 会读 Windows 注册表自动定位 Rscript，不必加 PATH。
* **验证**（三层，改动统计代码后建议全跑）：

  ```bash
  pytest tests/test_stats_examples.py -q     # 示例齐全、参数名与列名一致、左树分组无遗漏
  pytest tests/test_stats_numbers.py -q      # 数值守门：31 项指标与 scipy/statsmodels/sklearn/lifelines/R 比对
  pytest tests/test_error_messages.py -q     # 坏输入体检：列名错/整列缺失/单组/共线/小样本的提示是否到位
  pytest tests/test_table_io_parity.py -q    # 读表一致性：编码、列名去空格、缺失记号，选列与跑分析同一套
  python scripts/audit_stats_caps.py         # 全量回归（走真实 HTTP）；服务不便时用
  python scripts/audit_stats_inproc.py       # 进程内版，支持 --part/--of 分段
  ```

详细说明（每个方法用哪张表、修过哪些前后端不一致、数值核对明细）见
`docs/临床统计-示例数据与全量回归.md`。

**侧栏结构**：工作台 13 项 +「组学分析」折叠组（5 个组学模块，默认收起，路由落在组内自动展开，
展开状态记在 `localStorage`）+「按数据类型」7 条能力线。窄窗口（≤900px）整条导航摊平成一行横向滚动，
选中项自动滚入视野。

**能力从哪来**：`python -m kunai_std.cap_dump` 在有 torch 的解释器里导出 185 个命令的签名，
`app/cap_catalog.py` 翻译成中文标签、列名选择器、下拉枚举；带 `cfg` 数据类的重命令
（DL 训练、组学流水线）在 `kunai_std/adapters.py` 里做了扁平包装，参数才能在前端填。

**网格搜索**：ML 页的「网格搜索」按模型展开（只组合该模型支持的超参，避免无效组合），
交叉验证选型后在留出集报告，产出排序表 + 条形图。

**启动**：

```bash
python webapp/run.py                 # 主入口，http://127.0.0.1:8000（需 fastapi/uvicorn）
python webapp/gap_console.py         # 同一应用的另一个端口（8010），便于并行调试
```

Windows 双击：`点我运行.bat`（主入口）/ `启动缺口控制台.bat`（8010）。

**接口**：

| 前缀 | 用途 |
|---|---|
| `/api/caps/{catalog,upload,demo-files,run,jobs,file,zip}` | 任意命令（含参数 schema、数据上传） |
| `/api/gaps/...` | G1–G13（同一套任务表） |
| `/api/harness/{profile,plan}` | 数据画像 + 规则推荐 |
| `/api/code/{tree,file}` | 源码浏览（白名单只读） |
| `/api/microbiome/{status,network,linda}` | SPIEC-EASI-MB 网络 / LinDA 差异丰度（需要 numpy） |

> 「示例数据」下拉现在除了 `_data/demo`、`_data/external`，还会递归列出 `data/` 下的 CSV
> （分组标签「本地数据 · data/」），`data/nhanes/` 这类自己下载合并的表现在选一下就能跑，
> 不必再复制到 `_data/demo`；`_resolve_data` 的允许目录也相应加了 `data/`。

> 上传表的两个坑已修：CSV 一律按 `utf-8-sig` 读（Excel 导出的 BOM 原本会粘在第一列
> 列名上，前端看不见这个字符、列映射却对不上）；`preview` 走 `to_json` 再解析，
> 否则临床表里的 NaN 不是合法 JSON，整个上传接口直接 500。


**边界**：页面只做调度与展示，不复制算法；同一 seed 下与命令行产物逐位一致。
训练在子进程里跑（`KUNAI_GAP_PYTHON` 指定的解释器），所以 webapp 自身可以没有 torch。

---

## 微生物生信（`#/microbiome`）

16S/ITS 这类扩增子数据的常规分析，做成「图库 → 工作台」的同一套交互：选分析、载表、
确认分组、出图或出表。**计算全部在浏览器里完成**，不经过后端的任务队列。

| 文件 | 职责 |
|---|---|
| `static/assets/mb_engine.js` | 纯计算与 SVG 绘图内核（不碰 DOM）：解析 OTU 表、抽平、α/β 多样性、PCoA、PERMANOVA/ANOSIM、LEfSe-like、PLS-DA、Mantel、共现网络、Newick 渲染 |
| `static/assets/mb_catalog.js` | 8 个分类 + 32 个条目的目录：参数、方法学口径、`ready` / `planned` 状态 |
| `static/assets/pages_microbio.js` | 图库页与工作台：数据卡、分组编辑、参数表单、运行分派、结果下载 |

**为什么放前端算**：这些分析是确定性的矩阵运算，几十个样本下 PCoA 与 999 次置换在 0.1–1 s 量级。
放后端要传文件、排队、装 R/Bioconductor（vegan、phyloseq、microeco），链路更长；
放前端则当场出图，SVG 可直接进投稿、CSV 可进附表。后续要做大样本（>500）或系统发育加权时，
再把重活迁到后端，接口形状不用改。

**算得出来的 24 项**（`status: ready`）：OTU 筛选 / 抽平 / 相似度矩阵、矩形与环形进化树（含分组着色）、
物种组成堆叠、丰度等级曲线、花瓣图与核心 OTU 清单、α 多样性表与箱线、β 多样性热图与组内距离、
PCoA（含 PERMANOVA 椭圆版）、ANOSIM、Adonis、共现网络、LEfSe-like、Mantel、物种-环境相关热图、PLS-DA。

**标「需后端」的 8 项**（`status: planned`）：配对连线树、3D PCoA、NMDS、跨组学网络、VPA、距离衰减、
Sloan NCM、NST。每项都写明**缺什么**（untangle 算法 / WebGL 导出 / metaMDS 收敛 / 稀疏相关估计 /
varpart 负 R² 规则 / 地理坐标 / 二项分布拟合 / 零模型抽样）与**现在能拿什么替代**，
不放入口点了必报错。

**分组**：默认从样本名去掉末尾编号推断（`CK1`→`CK`），界面上可点「改分组」直接改，
也可以上传两列的分组表。真实队列的命名很少规整，这一步必须能改，否则用户只能回去改原始表。

**输入约定**：第一列特征 ID，可选第二列分类注释（`Bacteria;Firmicutes;...` 或含 `p__`），其余列样本计数；
横竖两种摆法自动识别（也可勾选「强制转置」）。示例数据是 3 组 × 6 样本 × 72 OTU，
含核心菌、组特有菌与组间梯度三种结构。

**已知取舍**：LEfSe 是 KW + log10 均值比的简化实现（不是官方 LDA 分数），界面与图注均标注
「LEfSe-like」；网络边是 Spearman 关联，不是互作证据。

### 后端方法（`/api/microbiome/*`）

前端两项「先看一眼」的分析在投稿时会被追问，所以留了后端口子。入参就是前端内存里的表
（`{samples, ids, mat, taxa, groups}`），不用再传文件：

| 接口 | 方法 | 实现要点 |
|---|---|---|
| `POST /api/microbiome/network` | SPIEC-EASI-MB | CLR（伪计数 0.5×最小非零）→ 丰度 TopN → 逐特征 L1 邻域选择 → 半样本重抽算稳定性 → 双向 AND 规则成边；权重是双向标准化偏回归系数均值 |
| `POST /api/microbiome/linda` | LinDA | 过滤低丰度 → CLR → 每个分类单元对分组做线性模型（含截距、参照组）→ t 检验 → BH-FDR |
| `GET /api/microbiome/status` | 能力探测 | 返回 numpy 是否可用、方法名与口径说明 |

- 代码在 `app/microbiome_core.py`（纯 numpy，无 statsmodels/sklearn）与 `app/api/microbiome.py`；
  测试在 `tests/test_microbiome_api.py`（7 项：方向、FDR 单调性、网络对称性、坏输入）。
- **不冒充完整 SpiecEasi**：没做 StARS 的 λ 路径搜索，方法名写作「MB + 半样本稳定性筛选」；
  接口回传 `stability`（半样本图两两 Jaccard 均值），< 0.5 时结果里自动附「样本量偏小」的提示。
- 与 R 版 SpiecEasi / LinDA 数值不会逐位一致。内网有 R 的机器上，建议用 R 版复核，
  方法段按实际使用的实现描述；本接口的存在是为了「没有 R 也能出可复现结果」，不是替代品。
- 前端在「计算方法 / 方法」下拉里切换，默认仍走前端（无依赖、秒出）；后端不可用时给出提示与回退。

---

## 肿瘤生信（`#/tumor`）

体细胞突变的常规可视化，输入是 MAF / 长表（每行一个突变）。与微生物模块同构：
图库 → 工作台 → 出图/出表，计算全在浏览器（`tb_engine.js`）。

| 文件 | 职责 |
|---|---|
| `static/assets/tb_engine.js` | 解析 MAF（列名同义词、中文表头）、突变类型归一、TMB、6 类替换谱、共现 Fisher、9 种图 |
| `static/assets/tb_catalog.js` | 5 分类 15 条：9 条 `ready`、6 条 `planned`（CNV / Signature / 克隆演化 / 融合 / 新抗原 / 通路） |
| `static/assets/pages_tumor.js` | 图库页与工作台（数据卡、分组编辑、参数、运行、下载） |

**9 项可算**：基因突变瀑布图（oncoplot）、泳道图、驱动基因频率、TMB、基因突变热图（Jaccard+UPGMA）、
热图泳道图（样本 × 突变类型 + TMB）、突变频谱（6 类）、棒棒糖图、共突变/互斥（Fisher 三角热图）。

**口径写死在界面上**（避免「数字对不上」）：
- TMB = 突变数 / 区间大小，默认 30 Mb（WES 近似），面板测序必须自己改；是否计同义突变要写明；
- 频谱是 **6 类**（以嘧啶为参照做互补归一），不是 96 通道 SBS，后者要三核苷酸上下文 + NMF；
- 共现/互斥的 p 未做多重校正，星号只作筛选；样本 < 30 时格子稀疏；
- 棒棒糖横轴是氨基酸位置，需要 `HGVSp_Short`；没有蛋白注释就不出图，而不是画错坐标。

**示例数据**：3 个亚型 × 15 例、20 个驱动基因（含 TP53/KRAS/PIK3CA 热点）+ 59 个伴随基因，
627 条突变，含 2 例超突变样本（TMB 离群），用于演示瀑布图与 TMB 的排序。

**测试**：`node tests/tb_engine_selftest.js`（25 项：TMB 分母、频谱归一、共现对称、缺列报错、中文表头）。

---

## 单细胞分析（`#/sc`）

**输入是一张「细胞宽表」**，不是 10x 矩阵：每行一个细胞，必需列是细胞 ID、亚群、UMAP1、UMAP2，
样本/分组可选，其余数值列一律当基因表达。

为什么这样定：一个 5000 细胞 × 2000 基因的矩阵转成文本是几十 MB，浏览器解析与内存都吃不消；
而临床上真正要出的图（降维、组成、点图、周期）用「坐标 + 标记基因」表就够。
需要全矩阵的分析明确标「需后端」。

| 文件 | 职责 |
|---|---|
| `static/assets/sc_engine.js` | 解析宽表、组成统计（含卡方）、周期打分、9 种图 + 流程图 |
| `static/assets/sc_catalog.js` | 6 分类 17 条：12 条 `ready`、5 条 `planned` |
| `static/assets/pages_sc.js` | 图库页与工作台（上传、参数含基因选择、运行、下载） |

**12 项可算**：单细胞流程、UMAP 分群（按亚群/样本/分组/基因着色）、分组分面 UMAP、
亚群比例气泡、样本组成堆叠、亚群比例比较（组均值 ± SE + 构成卡方）、基因表达 UMAP、
多基因点图、多行多列小提琴、丰度-表达相关（Spearman）、细胞周期分析、细胞周期比较。

**5 项需后端**：CIBERSORT（要 LM22 + SVR，而且吃的是 bulk）、inferCNV（全矩阵 + 染色体坐标 + HMM）、
自动注释（参考图谱）、KEGG / GO 富集（注释库与背景校正，统一走「组学与富集」页）。

**口径与边界**
- 周期打分是 `AddModuleScore` 的简化版（标记基因均值 − 该细胞全体基因均值），判定规则同 Seurat
  （两者都 ≤0 记 G1，否则取高者）；标记基因不全时结论偏粗，方法段要写明用的是哪些基因。
- 点图颜色是**每个基因跨亚群的 z 分数**（同一列内可比，跨列不可比），点大小是表达比例。
- 比例比较用「亚群 × 分组」列联表的卡方，检验整体构成；逐亚群下结论需要比例回归
  （speckle / propeller）或置换检验。
- 小提琴用 12 个分位点近似密度，够判断单峰/双峰/长尾，不是严格 KDE。

**示例数据**：4 样本 × 2 组、8 个亚群、约 1200 个细胞、46 个基因列；治疗组增殖与 CD8 T 升高、
单核与 CD4 T 下降，组成卡方 p < 0.001。基因表达带 dropout（多数为 0），与真实单细胞一致。

**测试**：`node tests/sc_engine_selftest.js`（含组成归一到 1、卡方自由度、周期总数守恒、
缺坐标列报错、点图遇未知基因报错）。

---

## 转录组分析（`#/tr`）

输入是表达矩阵（第一列基因、其余列样本，建议 log2(TPM+1)），分组从样本名前缀推断、可在工作台改。
一条链跑到底：**差异分析 → 火山/热图 → 富集 → 基因集评分**。

| 文件 | 职责 |
|---|---|
| `static/assets/tr_engine.js` | Welch t + BH、超几何富集、ssGSEA/GSEA、12 种图 |
| `static/assets/tr_catalog.js` | 5 分类 18 条：13 条 `ready`、5 条 `planned` |
| `static/assets/pages_tr.js` | 图库页与工作台（矩阵上传、分组编辑、参数、结果） |

**13 项可算**：差异分析、火山图、多组火山图、差异基因数目、差异气泡、差异基因热图、
富集气泡、富集圈图、富集网络、富集和弦、ssGSEA、GSEA、相关性弦图。

**5 项需后端**：limma（eBayes 收缩）、edgeR/DESeq2（负二项）、WGCNA（TOM 聚类）、GO、DO
（需要完整注释库）。每项写清「为什么前端做不了」和「结果怎么接回来画图」。

**口径（会被审稿人问的地方）**
- 差异分析是 **Welch t + BH**，不是 limma 的 eBayes：小样本下方差收缩更弱，p 值可能略激进；
  方法段必须写检验方式，需要 eBayes 就把 R 的结果表贴回来画图。
- 富集用**内置 10 条通路子集**（KEGG/Reactome 摘录，每条约 14–24 个基因）+ 超几何 + BH。
  适合看方向，不能替代 clusterProfiler 完整库；正式分析请用完整 GMT 或走「组学与富集」。
- GSEA 置换的是基因集（不是样本标签），p 的含义是「随机基因集达到同样 ES 的概率」；
  200 次置换的 p 下限约 0.005。
- ssGSEA 用秩的 0.75 次幂加权，跨样本 z 标准化后只能比相对高低。
- 热图颜色是**行 z 分数**；和弦图右侧基因按通路配额取，保证每条通路都有连线。

**示例数据**：3 组 × 8 样本、618 个基因；TreatA 上调细胞周期与氧化磷酸化、下调细胞因子与抗原加工，
TreatB 上调补体与黏着斑——差异分析、富集、ssGSEA 都能把这几条通路捞回来，便于核对结果方向。

**测试**：`node tests/tr_engine_selftest.js`（差异方向、padj≥p、t 分布解析解、
富集超几何边界、ssGSEA 的 z 均值为 0、GSEA 的 p 下界、只有一组时报警）。

---

## 组学分析（`#/om`）

蛋白组、代谢组、基因组（甲基化）与机器学习流程放在一起，因为前三个**共用同一种输入**：
特征 × 样本的数值矩阵。差别只在阈值含义（log2 强度差 vs Δβ）与出什么图。
「科研作图」页顶部有一条组学入口，把 8 个模块（微生物/肿瘤/单细胞/转录组/蛋白·代谢·基因组/机器学习）串起来。

| 文件 | 职责 |
|---|---|
| `static/assets/om_engine.js` | 矩阵解析、Welch t + BH、PCA/PLS-DA、代谢通路富集、PPI 布局、4 类图 |
| `static/assets/om_catalog.js` | 4 分类 16 条：11 条 `ready`、5 条 `planned` |
| `static/assets/pages_om.js` | 图库页、工作台、数据类型校验、组学入口条（`omicsHubHtml`） |

**11 项可算**：差异蛋白火山图 / 蛋白热图 / 样本 PCA / 蛋白互作网络、代谢物火山图 / PLS-DA /
Z-score 热图 / KEGG 富集、甲基化差异分析（DMP）/ DMP 热图、机器学习流程。

**5 项需后端**：GO 富集、KSEA（需 PhosphoSitePlus 激酶-底物库）、OPLS-DA、染色体密度图、
模型评估（避免与「机器学习」页出现两套 AUC）。

**口径**
- 蛋白/代谢用 log2 尺度算差值；甲基化用 **Δβ（默认 0.1）**，并说明 β 是比例，t 检验属近似。
- PPI 的边**必须由用户提供**（STRING/BioGRID 导出），本页只布局与着色——不把表达相关冒充互作。
- KEGG 富集用内置 8 条代谢通路（真实代谢物名，条目有限），不替代 KEGG 全库。
- 载入数据时要选数据类型；与当前分析不匹配会直接拦住，避免「算出来看着正常但阈值含义错了」。

**顺手修掉的一个跨模块 bug**：从样本名推分组的正则把 `Tumor1` 剥成了 `Tumo`（把末尾的 `r` 当成
重复标记），`HER2` 也会被剥成 `HE`。五个引擎（微生物/肿瘤/单细胞/转录组/组学）统一改成
「只去掉分隔符+可选 rep/r+数字，或纯数字」，并在组学自测里加了回归用例。

**测试**：`node tests/om_engine_selftest.js`（分组推断回归、三种矩阵的差异方向、Δβ 范围、
PCA 解释率、富集命中、互作表解析与坏输入）。

---

## 快速开始

### Windows（推荐：双击，不用配 PATH）

```
webapp\scripts\setup_env.bat     ← 首次：自动找 Python、建 webapp\.venv、装齐依赖
webapp\点我运行.bat              ← 之后：每次启动，起服务并自动开浏览器
webapp\scripts\env_check.bat     ← 出问题时：体检报告（依赖/端口/GPU/目录）
```

`setup_env.bat` 只在 `webapp\.venv` 里装包，不动系统 Python；它按 `py 启动器 → 常见安装路径 →
PATH 里的 python` 的顺序找解释器，并会跳过微软商店那个占位符 `python.exe`（它不是真解释器，
`python -c` 一律失败，这正是「缺少 fastapi」这类误报的常见来源）。

### 命令行

```bash
cd webapp
.venv\Scripts\python run.py            # Windows
# 或 ./.venv/bin/python run.py         # Linux / macOS
```

访问 **http://127.0.0.1:8000/**（用 127.0.0.1，不要用 localhost：部分环境把它解析成 IPv6）。

> ⚠️ 若 8000 端口被旧版进程占用，先结束旧进程再启动，否则新增端点（`/api/overview` 等）会 404。
> `点我运行.bat` 已内置「按端口结束旧监听进程」这一步。

### 关于 torch（缺口线 G1-G13 的硬依赖）

13 条缺口线里 12 条要 torch（只有 G5/G13 是 numpy/scipy）。不装也能起服务、能跑 G5/G13，
其余线在前端点「运行」会得到明确提示而非静默失败。

```bash
# Windows CPU 演示版（约 250MB）
.venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

# 昇腾 NPU：按 requirements-npu.txt 顶部注释的顺序（先 torch CPU wheel，再 torch_npu）
```

> 注意版本对齐：`requirements-npu.txt` 锁 numpy 1.26.4 / matplotlib 3.9.4 是给 Linux NPU
> 生产环境（py3.10/3.11）用的；Windows 本地若用 py3.13，装到的是 numpy 2.x + matplotlib 3.11，
> 仅用于界面与演示，不要拿本地版本号去对照 NPU 服务器。

### 示例数据（教学 / 测试共用资产）

`static/sample/` 下三个文件是「⚡ 从示例数据开始」按钮、17 篇教程、以及 27 个测试用例的公共依赖：

| 文件 | 内容 |
|---|---|
| `demo_clinical.csv` | 200 例 × 17 列，**合成数据**（`id/age/sex/bmi/group/treatment/duration/event/label/feature_1..8`） |
| `demo_formula_herb.csv` | 方剂-中药长表，12 首方 × 64 行，药味取自 medtcm 内置 HERB 库 |
| `manifest.json` | `kunai.sample.v1`：17 任务 → 示例文件 + 推荐默认参数 + 教程 id |

丢失或口径对不上时，一条命令重建（固定种子，结果可复现）：

```bash
.venv\Scripts\python scripts/make_sample_data.py          # 重建
.venv\Scripts\python scripts/make_sample_data.py --check  # 只校验行数/列数/阳性率
```

> 数据全部由脚本生成，**不含任何真实病例或 PHI**。生成逻辑里的系数决定效应量方向，
> 改系数等于改教程截图，改动前先跑一遍 `tests/test_analysis.py` 确认适配器仍能出图。

---

## 配置（config.yaml）

| 字段 | 默认值 | 说明 |
|------|--------|------|
| `app.host` | `127.0.0.1` | 监听地址；生产中由医院反向代理暴露服务 |
| `app.port` | `8000` | 监听端口 |
| `paths.scripts_dir` | `scripts` | 教学脚本目录（相对 webapp 根） |
| `paths.static_dir` | `static` | 前端静态目录 |
| `paths.packages_dir` | `../packages` | 平台核心库（相对 webapp 根） |
| `execution.timeout_seconds` | `300` | 单个脚本执行超时（秒） |
| `execution.max_output_chars` | `8000` | 单次返回的最大输出字符数 |
| `execution.python_executable` | 当前解释器 | 执行教学脚本的解释器（需含 numpy/scipy/sklearn 等科学库） |

---

## 与平台的关系

教学脚本通过 `scripts/_paths.py` 把 `../packages` 加入 `sys.path`，可直接
`from medstat import ...` 复用平台核心库。**临床统计主线 11 个脚本已全部接入 `medstat`（18 模块）**：

| 主线 | 复用的核心库 |
|------|-------------|
| 1_clinical_statistics（11 脚本全量） | `medstat`（描述统计 / 三线表 / 假设检验 / 相关回归 / 逻辑回归 / Cox / 生存 / PSM / 预测模型 / 亚组 / RCS / 阈值 / 中介 / 样本量） |
| 2_machine_learning / 04_interpretability（校准） | `meduncertainty` |
| 4_llm/01、03 | `medllm` |
| 5_knowledge_graph/01_wstmd | `medkg` |
| 6_solutions/sol14 | `medbio` |

其余 ML/DL 脚本待接入 `medml` / `meddl`。详见 `../docs/arch/PACKAGES_MAPPING.md`。

---

## API

### 脚本执行

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/scripts` | 按模块列出教学脚本 |
| GET | `/api/scripts/{id}` | 读取脚本源码 |
| POST | `/api/scripts/{id}/run` | 执行脚本并返回输出（stdout/stderr + 状态） |

### 平台资产扫描（动态反映 E:\kunai 真实结构）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/overview` | 平台关键指标（包数 / 方案数 / backbone / 统计模块 / 课程 / 数据文件） |
| GET | `/api/packages` | 扫描 `packages/` 17 个核心库（名称 / 分类 / 描述 / 模块数 / import 示例） |
| GET | `/api/solutions` | 扫描 `solutions/` 全部方案（编号 / 分类 / 标题 / 标准结构 / 文件数） |
| GET | `/api/solution/{id}` | 返回 sol{id} 方案目录的 README 与标准项目结构 |
| GET | `/api/courses` | 扫描 `courses/` 各课程模块（名称 / 讲文件数 / 简介） |
| GET | `/api/datasets` | 扫描 `data/` 各模态目录的真实文件构成 |
| GET | `/api/tools` | 扫描 `packages/medtools` 各子模块的真实脚本 |
| GET | `/api/skills` | 扫描科研 skill（开源 264 + kunai 自有 96，分类 / name / 描述 / tags / 依赖 / 关联包方案 / 来源） |
| GET | `/api/skill/{path}` | 返回单个 SKILL.md 详情（frontmatter 元数据 + 正文）；kunai 自有走 `kunai/{name}` |
| GET | `/api/clinical-workflow` | 临床研究全流程 13 阶段（阶段名 / skill / 包 / 方案 / 产出 / 交接文档） |
| GET | `/api/radiomics` | 影像组学工作台（六条研究路线 / 三工作台 / 期刊风格 / 计算路由 / CLI） |
| GET | `/api/health` | 健康检查 |

### 临床控制平面（试点基线）

临床端点以 `/api/v1/clinical` 为前缀，必须通过部署环境中的 `KUNAI_CLINICAL_API_KEY` 认证并提供审计主体。它只管理去标识化任务引用与模型元数据，不接收原始病历、影像或自由文本。详见 [`../docs/CLINICAL_PLATFORM.md`](../docs/arch/CLINICAL_PLATFORM.md)。

任务的 `compute_target` 默认为 `cpu_local`，只在设为 `gpu_remote` 时才会 SSH 调度到 2 号机；调用方不能提供远程命令。

### 技术资产库（102 章方法论）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/knowledge/outline` | 分类 + 全部章节元数据（主题索引导航） |
| GET | `/api/knowledge/chapters` | 全部章节元数据列表 |
| GET | `/api/knowledge/chapter/{n}` | 单章详情（标题 / 来源 / 条目 / 正文） |
| GET | `/api/knowledge/search?q=` | 全文关键词搜索（标题 / 来源 / 条目 / 正文） |
| GET | `/api/knowledge/graph` | 关联图谱数据（分类 ↔ 库 / 主线 / 方案类别） |
