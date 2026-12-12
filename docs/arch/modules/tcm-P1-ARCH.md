# 中医 P1 系统设计 + 有序任务分解（ARCH）

> 架构师：高见远 ｜ 日期：2026-08-17 ｜ 范围：kunai 中医 P1（中药属性库 + 中药统计 + 思维导图 + 医案批量整理）
> 设计蓝本：`docs/tcm-P1P2-方案.md`（PRD）＋ `docs/tcm-数据源选型.md`（数据源）＋ 现场核对 `packages/medkg|medstat|medml|meddrug` 与 `webapp/app/*`
> 对应需求池：TCM-1 ~ TCM-10（P0/P1 验收标准见 PRD §5）

---

## 0. 一页结论

| 项 | 结论 |
|---|---|
| 新增包 | `packages/medtcm/`（嵌套 `medtcm/medtcm/`，与 medkg 同构），**不重造算法，只接现成库** |
| 复用 | medkg（TCMNER/RelationExtractor/KnowledgeGraph/本体）、medstat 统计思路、webapp 白名单执行（registry+adapter+worker）、ECharts 已 vendor |
| 新增依赖 | 仅 `mlxtend`（Apriori）；`scipy` 已在 webapp `[project.optional-dependencies] stat` 组 + 根 `requirements-cpu.txt`（1.18.0） |
| 数据策略 | HERB 运行时下载 → 落到**仓库外缓存目录**（`~/.kunai/tcm/`，可用 `KUNAI_TCM_DATA_DIR` 覆盖）→ medtcm 读缓存；**缓存 git 忽略**（在用户目录，天然不进仓） |
| 医案路线 | 框架 + 示例（10~30 条，随包提交 JSON）+ 古籍公版兜底 + 用户自有导入；授权医案到位后再灌入 |
| tcm 任务输入形态 | **「方剂-中药」长表**（非任意 CSV），列约定 `formula/herb/paozhi/dose/unit`，与现有 12 任务「任意 CSV 选列」不同 |
| LLM 边界 | 纯规则优先；本期 LLM 不参与核心逻辑 |

---

## 1. 实现方案（Implementation Approach）

### 1.1 核心技术难点与选型

| 难点 | 选型 | 理由 |
|---|---|---|
| HERB 7263 味 × 多字段大体积 | `pandas.read_csv(sep='\t')` + `pickle` 缓存 | HERB「Herb info」为 TSV 表格，下载即结构化；导入后归一化为 `herb.pkl`（快速加载）+ `herb_normalized.tsv`（可审计/兜底） |
| 四气/五味/归经多值拆分 | 纯 `Counter`/pandas `explode` | `Properties`（如「寒,苦」）`Meridians`（如「肝,胃」）按分隔符展开；五味/归经多值正确计数 |
| Apriori 关联规则 | `mlxtend.frequent_patterns.apriori` + `association_rules` | medstat/medml 无现成实现；接现成库（支持度/置信度/lift），非重造 |
| 系统聚类 | `scipy.cluster.hierarchy.linkage` + `dendrogram` | scipy 已在 stat 组；药对共现距离矩阵 → 树状图 |
| 熵聚类 | **简化为共现聚类** | 主理人拍板：对标传承平台但降低实现成本；按药味共现聚成「核心组合」 |
| 中药名标准化 | 表驱动规则（正异名统一 + 炮制拆分 + 去产地） | 对接 HERB 异名表；炮制与正名分字段存 |
| 医案抽取 | 复用 `medkg.TCMNER` + `custom_lexicon` 扩展 | 规则词典法确定性可复现；诚实标注对古籍/未见术语抽取有限 |
| 去标识化 | 正则规则（姓名/身份证/电话/住址/病历号） | 可测、不可逆（占位符替换） |
| 思维导图 | `medkg.KnowledgeGraph` 存证-方-药 + 前端 ECharts `graph`（力导向）/`tree` | ECharts 已 vendor（`static/vendor/echarts.min.js`），graph/tree/radar/pie/bar 均支持 |

### 1.2 架构模式

- **分层**：`medtcm`（领域数据/算法层，纯函数 + 轻服务类）→ `webapp analysis_adapters`（把 medtcm 统一封装为 `adapter(df, params, out_dir) -> list[Artifact]`）→ `analysis_registry`（白名单任务表）→ `analysis_worker`（子进程白名单执行）→ 前端 ECharts 渲染。与现有 12 任务完全同构。
- **医案/思维导图走独立 API**（不进分析工作台 track）：因输入是文本/JSON、输出是交互式 ECharts JSON + Excel，与工作台「CSV 选列→PNG/xlsx 产物」模型不同，单独 `app/api/mindmap.py` + `app/api/cases.py`。
- **数据缓存与仓库分离**：HERB 大体积数据永不进 git，运行时下载到 `~/.kunai/tcm/`，写入 `license_log.tsv`（来源+日期+许可）供审计。

---

## 2. 文件清单（File List）

> 标注 `(新增)` / `(修改)`；相对 `E:\kunai\` 根。medtcm 沿用现有嵌套结构 `packages/<name>/<name>/`。

### 2.1 新增：`packages/medtcm/`

```
packages/medtcm/
├── pyproject.toml                         # 依赖声明（pandas/numpy/scipy/mlxtend/networkx）
├── examples/
│   └── example_cases.json                 # 10~30 条示例医案（手工整理，随包提交，供 T03/T05 共用）
└── medtcm/
    ├── __init__.py                        # 导出全部公共 API
    ├── data_loader.py                     # HERB 下载/导入/缓存/许可日志 + 枚举拆分 (TCM-1)
    ├── normalize.py                       # 四气/五味/归经枚举常量 + 中药名标准化 (TCM-2)
    ├── herb_stats.py                      # 频次/四气/五味/归经/功效聚合 (TCM-3/4/5)
    ├── association.py                     # Apriori 关联规则 + 药对共现网络 (TCM-6)
    ├── cluster.py                         # 系统聚类/共现聚类 + 树状图 (TCM-7)
    ├── mindmap.py                         # 证-方-药网络 + 功效树 + 属性卡数据构建 (TCM-8)
    ├── deidentify.py                      # 医案去标识化 (TCM-10)
    ├── custom_lexicon.py                  # 中药/月经/病性病位/治则/剂量 扩展词典
    └── medical_case.py                    # 医案抽取管线（复用 medkg NER/Relation） (TCM-9)
```

### 2.2 修改：`webapp/`

```
webapp/app/config.py                       # STANDARD_PACKAGES 增加 "medtcm"（使 import medtcm 可用）
webapp/app/analysis_registry.py            # 新增 track="tcm" 5 个任务（TCM-3/4/5/6/7）
webapp/app/analysis_adapters.py            # 新增 5 个 tcm 适配器 run_tcm_*
webapp/app/api/mindmap.py                  # 新增：思维导图 JSON 端点（TCM-8）
webapp/app/api/cases.py                    # 新增：医案批量整理端点（TCM-9/10）
webapp/app/main.py                         # 注册 mindmap/cases 两个 router
webapp/static/index.html                   # 工作台 tcm track 标签 + 思维导图页 + 医案整理页
webapp/.gitignore                          # 放开 static/sample/demo_formula_herb.csv
webapp/static/sample/demo_formula_herb.csv # 新增：tcm track 演示数据（方剂-中药长表）
```

---

## 3. 数据结构与接口（Data Structures & Interfaces）

### 3.1 共享枚举与数据模型（medtcm 内部约定）

| 枚举 | 取值 | 来源 |
|---|---|---|
| 四气 `FOUR_QI` | `寒 热 温 凉 平` | HERB `Properties` 拆分 |
| 五味 `FIVE_FLAVORS` | `酸 苦 甘 辛 咸`（扩展：`淡/涩` → 归入相邻味，见 §8） | HERB `Properties` 拆分 |
| 十二经 `TWELVE_MERIDIANS` | `肝 心 脾 肺 肾 心包 三焦 胆 小肠 胃 大肠 膀胱` | HERB `Meridians` 拆分 |
| 功效分类 | HERB `Therapeutic_*_class` 原文层级 | 直接透传做思维导图树 |

### 3.2 类图（classDiagram）

```mermaid
classDiagram
    direction LR

    class HerbName {
        +str herb
        +str paozhi
        +str raw
    }

    class HerbDatabase {
        +Path cache_dir
        +Path raw_path
        +Path normalized_tsv
        +Path pkl_path
        +Path license_log
        +download_herb(url) Path
        +import_herb(raw_path) DataFrame
        +load_herb(force) DataFrame
        +query_herb(name) dict
        +write_license_log(source, date, license, url)
    }

    class HerbNormalizer {
        +dict alias
        +tuple PAOZHI_MARKS
        +tuple PLACE_PREFIX
        +load_alias_from_herb(herb_df) dict
        +normalize(name) HerbName
        +normalize_many(names) list
    }

    class HerbStats {
        +DataFrame herb_df
        +frequency(df, herb_col) DataFrame
        +property_distribution(df, herb_col) dict
        +effect_distribution(df, herb_col) DataFrame
        +expand_multi_value(series) Counter
    }

    class AssociationMiner {
        +apriori_rules(df, formula_col, herb_col, min_support, min_confidence, metric) tuple
        +cooccurrence_network(df, formula_col, herb_col, top_n) list
        +plot_network(edges, out_path)
    }

    class HerbCluster {
        +cooccurrence_matrix(df, formula_col, herb_col) DataFrame
        +cooccurrence_distance(matrix) DataFrame
        +hierarchical_cluster(dist_df, method) ndarray
        +plot_dendrogram(Z, labels, out_path)
        +cooccurrence_cluster(df, formula_col, herb_col, min_count) DataFrame
    }

    class MindMapBuilder {
        +syndrome_network(kg, herbs) dict
        +efficacy_tree(herb_df, herbs) dict
        +herb_card(name, herb_df) dict
    }

    class Deidentifier {
        +bool keep_demographics
        +deidentify(text) str
        +deidentify_df(df, cols) DataFrame
    }

    class MedicalCaseProcessor {
        +TCMNER ner
        +HerbNormalizer normalizer
        +Deidentifier deidentifier
        +process(text, meta) dict
        +batch(inputs) DataFrame
        +export_excel(df, path) Path
        +build_custom_lexicon(herb_names) dict
    }

    class TCMNER {
        +extract(text) list
    }
    class RelationExtractor {
        +extract(entities) list
    }
    class KnowledgeGraph {
        +add_triples(triples)
        +query_syndrome(s)
    }

    HerbDatabase --> HerbNormalizer : 提供异名表
    HerbNormalizer --> HerbName : 产出
    HerbStats --> HerbDatabase : load_herb
    AssociationMiner --> HerbDatabase : load_herb
    HerbCluster --> HerbDatabase : load_herb
    MindMapBuilder --> HerbDatabase : load_herb
    MindMapBuilder --> KnowledgeGraph : 证-方-药网络
    MedicalCaseProcessor --> TCMNER : 抽取
    MedicalCaseProcessor --> RelationExtractor : 关系
    MedicalCaseProcessor --> HerbNormalizer : 标准化
    MedicalCaseProcessor --> Deidentifier : 脱敏
```

### 3.3 medtcm 核心函数签名

**data_loader.py**
```python
HERB_DOWNLOAD_URL = "http://herb.ac.cn/Download"   # 官网「Herb info」表
HERB_CACHE_DIR = Path(os.getenv("KUNAI_TCM_DATA_DIR") or (Path.home()/".kunai"/"tcm"))

def download_herb(url: str = HERB_DOWNLOAD_URL) -> Path          # -> <cache>/raw/herb_info.tsv
def import_herb(raw_path: Path | None = None) -> pd.DataFrame    # 拆枚举 -> herb.pkl + herb_normalized.tsv
def load_herb(force_reimport: bool = False) -> pd.DataFrame      # 读 pkl，缺失回退 tsv，再缺失报错提示下载
def query_herb(name: str) -> dict                                # {四气, 五味, 归经, 功效, 分类, 异名}
def write_license_log(source: str, date: str, license: str, url: str) -> None
```

**normalize.py**
```python
FOUR_QI = ("寒","热","温","凉","平")
FIVE_FLAVORS = ("酸","苦","甘","辛","咸")
TWELVE_MERIDIANS = ("肝","心","脾","肺","肾","心包","三焦","胆","小肠","胃","大肠","膀胱")

@dataclass
class HerbName:
    herb: str            # 正名（如 酸枣仁）
    paozhi: str = ""     # 炮制（如 炒；无则 ""）
    raw: str = ""        # 原始名（如 炒枣仁）

class HerbNormalizer:
    def __init__(self, alias: dict | None = None, herb_df: pd.DataFrame | None = None)
    def normalize(self, name: str) -> HerbName
    def normalize_many(self, names) -> list[HerbName]
```

**herb_stats.py**
```python
def herb_frequency(df, herb_col, normalizer=None) -> pd.DataFrame            # [herb, count] 降序
def property_distribution(df, herb_col, herb_df, normalizer=None) -> dict    # {four_qi, five_flavor, meridian}
def effect_distribution(df, herb_col, herb_df, normalizer=None) -> pd.DataFrame  # [effect_class, count]
```

**association.py**
```python
def apriori_rules(df, formula_col, herb_col, min_support=0.1, min_confidence=0.5,
                  metric="lift", min_threshold=1.0, normalizer=None)
    -> tuple[pd.DataFrame, pd.DataFrame]        # (frequent_itemsets, rules: support/confidence/lift)
def cooccurrence_network(df, formula_col, herb_col, min_count=2, top_n=100, normalizer=None)
    -> list[tuple[str, str, int]]               # (药A, 药B, 共现次数)
```

**cluster.py**
```python
def cooccurrence_matrix(df, formula_col, herb_col, normalizer=None) -> pd.DataFrame  # 方剂×中药 0/1
def cooccurrence_distance(matrix) -> pd.DataFrame                                      # 距离矩阵
def hierarchical_cluster(dist_df, method="average") -> np.ndarray                      # scipy linkage Z
def plot_dendrogram(Z, labels, out_path, leaf_font_size=9) -> None
def cooccurrence_cluster(df, formula_col, herb_col, min_count=2, normalizer=None)
    -> pd.DataFrame                                    # 熵聚类简化：核心组合 [组合, 成员, 频次]
```

**deidentify.py**
```python
class Deidentifier:
    def __init__(self, keep_demographics: bool = True)   # 保留性别/年龄，删身份字段
    def deidentify(self, text: str) -> str
    def deidentify_df(self, df: pd.DataFrame, cols: list[str]) -> pd.DataFrame
```

**medical_case.py**
```python
CASE_SCHEMA_FIELDS = [ ... ]   # 对齐 数据源选型 §3.2 全部字段

class MedicalCaseProcessor:
    def __init__(self, ner: TCMNER | None = None, normalizer: HerbNormalizer | None = None,
                 deidentifier: Deidentifier | None = None)
    def process(self, text: str, meta: dict | None = None) -> dict   # -> 对齐 schema 的单案 dict
    def batch(self, inputs: list[dict]) -> pd.DataFrame               # -> 结构化表格
    def export_excel(self, df: pd.DataFrame, path: str | Path) -> Path
    def build_custom_lexicon(self, herb_names: list[str]) -> dict     # 对接 HERB 正异名
```

**mindmap.py**
```python
def syndrome_network(kg: KnowledgeGraph, herbs: list[str] | None = None)
    -> dict        # {nodes:[{id,name,category}], links:[{source,target,relation}]}
def efficacy_tree(herb_df: pd.DataFrame, herbs: list[str]) -> dict    # ECharts tree {name,children}
def herb_card(name: str, herb_df: pd.DataFrame) -> dict               # 四气/五味/归经/功效/异名
```

### 3.4 tcm 任务注册 schema（`analysis_registry.py` 追加 5 条）

> 与现有任务同构；`track="tcm"`，`compute="cpu"`，`outputs=[table(xlsx), image(png)]`。
> 输入 df 列约定见 §8「tcm track 输入数据形态」。

```python
# 1) 频次统计
{"id":"tcm_freq","label":"中药频次统计","track":"tcm","compute":"cpu","adapter":"run_tcm_freq",
 "param_schema":[{"key":"herb_col","label":"中药列","kind":"column","dtypes":CAT,"required":True}], ...}
# 2) 四气/五味/归经
{"id":"tcm_property","label":"四气·五味·归经统计","track":"tcm","adapter":"run_tcm_property",
 "param_schema":[{"key":"herb_col",...required True}], ...}
# 3) 功效分类
{"id":"tcm_effect","label":"功效分类统计","track":"tcm","adapter":"run_tcm_effect",
 "param_schema":[{"key":"herb_col",...required True}], ...}
# 4) 关联规则（Apriori）
{"id":"tcm_assoc","label":"关联规则 Apriori","track":"tcm","adapter":"run_tcm_assoc",
 "param_schema":[
   {"key":"formula_col","label":"方剂/处方列","kind":"column","dtypes":CAT,"required":True},
   {"key":"herb_col","label":"中药列","kind":"column","dtypes":CAT,"required":True},
   {"key":"min_support","label":"最小支持度","kind":"number","default":0.1},
   {"key":"min_confidence","label":"最小置信度","kind":"number","default":0.5}], ...}
# 5) 系统聚类
{"id":"tcm_cluster","label":"药对聚类（树状图）","track":"tcm","adapter":"run_tcm_cluster",
 "param_schema":[
   {"key":"formula_col","label":"方剂/处方列","kind":"column","dtypes":CAT,"required":True},
   {"key":"herb_col","label":"中药列","kind":"column","dtypes":CAT,"required":True},
   {"key":"method","label":"聚类方法","kind":"select","options":["single","average","complete","ward"],"default":"average"},
   {"key":"top_n","label":"展示药味数","kind":"number","default":30}], ...}
```

### 3.5 API 端点（新增 router）

**`app/api/mindmap.py`**（prefix `/api/mindmap`）
```
GET  /api/mindmap/network?herbs=...   -> 证-方-药网络 {nodes, links}
GET  /api/mindmap/efficacy-tree       -> 功效分类树 {name, children}
GET  /api/mindmap/herb/{name}         -> 中药属性卡 {四气,五味,归经,功效,异名,分类}
```

**`app/api/cases.py`**（prefix `/api/cases`）
```
POST /api/cases/process               -> multipart 上传 text/.xlsx/.json -> 去标识化+抽取+标准化 -> {run_id, preview_rows, schema_fields}
GET  /api/cases/export/{run_id}       -> 下载对齐 schema 的 Excel
POST /api/cases/deidentify            -> 纯文本脱敏（TCM-10 可测）
```

---

## 4. 程序调用流程（Program Call Flow）

### 4.1 中药统计全链路（下载 HERB → 导入 → 统计 → 图表）

```mermaid
sequenceDiagram
    autonumber
    participant OP as 运维/首次运行
    participant DL as HerbDatabase<br/>(data_loader)
    participant Cache as ~/.kunai/tcm/
    participant AD as Adapter<br/>(run_tcm_property)
    participant ST as HerbStats
    participant WK as analysis_worker
    participant FE as 前端 ECharts

    OP->>DL: download_herb()
    DL->>Cache: 写 raw/herb_info.tsv
    OP->>DL: import_herb()
    DL->>DL: 拆 Properties->四气/五味, Meridians->十二经
    DL->>Cache: 写 herb.pkl + herb_normalized.tsv + license_log.tsv
    Note over Cache: 7263 味枚举化，git 忽略

    FE->>WK: POST /api/workbench/run (task_id=tcm_property, 方剂-中药表)
    WK->>AD: run_tcm_property(df, params, out_dir)
    AD->>DL: load_herb() 读缓存
    AD->>ST: property_distribution(df, herb_col, herb_df)
    ST-->>AD: {four_qi, five_flavor, meridian}
    AD-->>WK: [radar.png, pie.png, bar.png, xlsx]
    WK-->>FE: manifest (产物清单)
    FE->>FE: <img> 渲染雷达/饼/柱图
```

### 4.2 医案批量整理（上传 → 去标识化 → 抽取 → 标准化 → 导出）

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant API as /api/cases/process
    participant MC as MedicalCaseProcessor
    participant DE as Deidentifier
    participant NER as TCMNER<br/>(medkg)
    participant NM as HerbNormalizer
    participant EX as export_excel
    participant FE as 前端

    U->>API: 上传 文本/Excel/JSON
    API->>DE: deidentify(text) 删姓名/身份证/电话/住址
    DE-->>API: 脱敏文本
    API->>MC: process(text, meta)
    MC->>NER: extract(text, custom_lexicon)
    NER-->>MC: [(中药,症状,舌象,脉象,月经,方剂,证型...)]
    MC->>NM: normalize_many(中药名)
    NM-->>MC: [HerbName(herb,paozhi)]
    MC->>MC: 对齐 CASE_SCHEMA_FIELDS
    MC-->>API: schema dict
    API->>EX: export_excel(df) 批量导出
    EX-->>API: xlsx 产物
    API-->>FE: {run_id, preview, download_url}
```

### 4.3 思维导图（证-方-药网络 / 功效树 / 属性卡）

```mermaid
sequenceDiagram
    autonumber
    participant FE as 前端 ECharts
    participant API as /api/mindmap/*
    participant MM as MindMapBuilder
    participant KG as KnowledgeGraph<br/>(medkg)
    participant DB as HerbDatabase

    FE->>API: GET /api/mindmap/network
    API->>MM: syndrome_network(kg, herbs)
    MM->>KG: 读取证-方-药三元组
    KG-->>MM: nodes/links
    MM-->>FE: {nodes, links}
    FE->>FE: ECharts graph 力导向渲染（拖拽/缩放）

    FE->>API: GET /api/mindmap/efficacy-tree
    API->>MM: efficacy_tree(herb_df, herbs)
    MM->>DB: load_herb() 功效分类层级
    MM-->>FE: {name, children}
    FE->>FE: ECharts tree 树状导图

    FE->>API: GET /api/mindmap/herb/{name}
    API->>MM: herb_card(name, herb_df)
    MM-->>FE: 属性卡 dict
    FE->>FE: 属性卡面板（雷达 + 文本）
```

---

## 5. 待明确事项（Anything UNCLEAR）

> 尽量少，均已按主理人 4 个拍板决策处理，以下为可后置的次要点：

1. **HERB 官网下载 URL/列名以实际为准**：`herb.ac.cn/Download` 的「Herb info」表列名（`Properties/Meridians/Function/Therapeutic_*_class`）基于选型报告与公开资料，`data_loader.import_herb` 需在首跑时对真实表头做一次**列名映射/容错**（列名轻微出入不影响枚举拆分，但需核对一次）。
2. **五味「淡/涩」归口**：HERB `Properties` 可能含「淡、涩」，标准五味只有酸苦甘辛咸。默认规则：`淡→甘`、`涩→酸`（可配置），如需严格保留可扩展枚举——建议先按归口处理，不单独成类。
3. **示例医案规模**：TCM-9 验收「至少跑通 10 条示例医案」，`example_cases.json` 按 15~30 条准备（古籍公版 + 公开医案手工整理），具体条数以工程师整理为准。
4. **医案 Excel 半结构化输入**：用户上传 Excel 时列名可能不齐，`batch()` 需「列名模糊映射 → schema 对齐」；本期只支持「整列文本列」或「已按 schema 命名的列」，复杂异构列后置。

---

## 6. 所需依赖包（Required Packages）

```
- mlxtend>=0.23.0（新增，仅 medtcm）：Apriori/association_rules 现成实现，替代自造算法；纯 Python + 依赖 numpy/pandas，与现有 stat 组无冲突
- scipy>=1.18（已在 webapp [project.optional-dependencies].stat + 根 requirements-cpu.txt）：cluster.hierarchy.linkage/dendrogram 系统聚类
- pandas>=2.0、numpy>=1.24、networkx>=3.2（已在 medkg/medstat 既有环境）：聚合/矩阵/共现网络
```

medtcm `pyproject.toml` 依赖声明：
```toml
[project]
name = "medtcm"
dependencies = ["numpy>=1.24", "pandas>=2.0", "networkx>=3.2"]
[project.optional-dependencies]
full = ["scipy>=1.18", "mlxtend>=0.23.0"]
```

> 说明：`mlxtend` 为 P1 唯一新增第三方依赖；版本理由见上（Apriori 现成实现，非重造）。运行时通过 webapp `package_paths()` 挂载 medtcm 后 `import mlxtend` 即可（与 medstat 依赖 scipy 同环境）。

---

## 7. 有序任务列表（Task Decomposition）

> 遵循 PM 建议：**P1-1 → P1-2 → P1-3 串行，P1-4 并行**。共 **5 个任务**，均 ≥3 文件。

| ID | 任务名 | 来源文件（新增/修改） | 依赖 | 优先级 |
|---|---|---|---|---|
| **T01** | 项目基础设施 + HERB 数据层 + 中药名标准化 | `packages/medtcm/pyproject.toml`(新)、`packages/medtcm/medtcm/__init__.py`(新)、`packages/medtcm/medtcm/data_loader.py`(新)、`packages/medtcm/medtcm/normalize.py`(新)、`packages/medtcm/examples/example_cases.json`(新)、`webapp/app/config.py`(改) | — | P0 |
| **T02** | 中药属性统计（频次/四气/五味/归经/功效）+ tcm track 接入 | `packages/medtcm/medtcm/herb_stats.py`(新)、`webapp/app/analysis_registry.py`(改)、`webapp/app/analysis_adapters.py`(改)、`webapp/static/index.html`(改)、`webapp/.gitignore`(改)、`webapp/static/sample/demo_formula_herb.csv`(新) | T01 | P0 |
| **T03** | 关联规则 + 系统聚类（Apriori/聚类） | `packages/medtcm/medtcm/association.py`(新)、`packages/medtcm/medtcm/cluster.py`(新)、`webapp/app/analysis_registry.py`(改)、`webapp/app/analysis_adapters.py`(改) | T02 | P1 |
| **T04** | 思维导图（证-方-药网络 + 功效树 + 属性卡） | `packages/medtcm/medtcm/mindmap.py`(新)、`webapp/app/api/mindmap.py`(新)、`webapp/app/main.py`(改)、`webapp/static/index.html`(改) | T01 | P1 |
| **T05** | 医案批量整理（去标识化 + NER 抽取 + 标准化 + 导出） | `packages/medtcm/medtcm/deidentify.py`(新)、`packages/medtcm/medtcm/custom_lexicon.py`(新)、`packages/medtcm/medtcm/medical_case.py`(新)、`webapp/app/api/cases.py`(新)、`webapp/app/main.py`(改)、`webapp/static/index.html`(改) | T01 | P1 |

### 任务详解

**T01 项目基础设施 + HERB 数据层 + 中药名标准化（P1-1 前半）**
- `data_loader.py`：`download_herb/import_herb/load_herb/query_herb/write_license_log`，HERB TSV → 枚举拆分 → `herb.pkl + herb_normalized.tsv`；缓存目录 `~/.kunai/tcm/`（`KUNAI_TCM_DATA_DIR` 覆盖）。
- `normalize.py`：枚举常量 + `HerbNormalizer.normalize`（正异名统一 + 炮制拆分 + 去产地），对接 HERB 异名表。
- `config.py`：`STANDARD_PACKAGES` 加 `"medtcm"`。
- 验收锚点：TCM-1（导入 ≥7000 味、枚举拆分、按名查询、许可日志）、TCM-2（炒枣仁/炙甘草/川厚朴/元参 四例输出正确）。

**T02 中药属性统计 + tcm track 接入（P1-1 后半，首个可交付）**
- `herb_stats.py`：`herb_frequency/property_distribution/effect_distribution`（多值展开计数）。
- `analysis_registry.py` 追加 `tcm_freq/tcm_property/tcm_effect` 3 任务；`analysis_adapters.py` 追加 3 适配器（选列 → 调 medtcm → matplotlib 落盘 PNG + xlsx）。
- `index.html`：`wbStep3Html()` 的 tracks 加 `['tcm','中医统计']`；`.gitignore` 放开 demo csv。
- 验收锚点：TCM-3（频次降序 + 柱状图，数量与人工一致）、TCM-4（四气/五味/归经饼图+雷达图，多值正确展开）、TCM-5（功效分类柱状/饼图）。

**T03 关联规则 + 系统聚类（P1-2）**
- `association.py`：`apriori_rules`（调 mlxtend）、`cooccurrence_network`（药对共现网络）。
- `cluster.py`：`cooccurrence_distance + hierarchical_cluster`（调 scipy）、`plot_dendrogram`、`cooccurrence_cluster`（熵聚类简化为共现聚类）。
- registry 追加 `tcm_assoc/tcm_cluster` 2 任务 + 2 适配器。
- 验收锚点：TCM-6（可设支持度/置信度、输出 lift/confidence/support、网络图、调阈值结果变化）、TCM-7（可设相关度、核心组合 + 树状图）。

**T04 思维导图（P1-3）**
- `mindmap.py`：`syndrome_network/efficacy_tree/herb_card`。
- `app/api/mindmap.py` + `main.py` 注册 + `index.html` 思维导图页（ECharts graph/tree + 属性卡）。
- 验收锚点：TCM-8（证-方-药网络可交互、功效树按 HERB 层级展开、节点点击出属性卡）。

**T05 医案批量整理（P1-4，并行）**
- `deidentify.py`：`Deidentifier.deidentify`（姓名/身份证/电话/住址/病历号）。
- `custom_lexicon.py` + `medical_case.py`：`MedicalCaseProcessor.process/batch/export_excel`，复用 medkg NER/Relation + 对接 HERB 正异名；`example_cases.json` 15~30 条示例。
- `app/api/cases.py` + `main.py` 注册 + `index.html` 医案整理页（上传 → 预览 → 导出 Excel）。
- 验收锚点：TCM-9（上传文本/Excel/JSON → 对齐 schema Excel、中药名标准化、至少 10 条示例）、TCM-10（含姓名/身份证/电话/住址 → 输出已脱敏、不可逆）。

---

## 8. 共享知识（Shared Knowledge）

> 工程师实现时需跨文件遵循的约定。

1. **四气/五味/归经枚举**：四气 `寒热温凉平`；五味 `酸苦甘辛咸`（`淡→甘`、`涩→酸` 归口，可配置）；十二经 `肝心脾肺肾心包三焦胆小肠胃大肠膀胱`。一律在 `normalize.py` 单点定义，其他模块引用常量，不重复硬编码。
2. **中药名标准化规则（`normalize_herb` 三步，顺序固定）**：①正异名统一（对接 HERB 异名表 + 内置表，如 `元参→玄参`）②炮制拆分（`炒/炙/生/酒/醋/盐/煅/制/姜/蜜/焦/炭` 等前缀剥离到 `paozhi`，如 `炙甘草→(甘草,炙)`）③去产地（`川/广/云/浙/怀/杭/建/潞/苏/亳/岷/北/南` 等前缀剥离，如 `川厚朴→厚朴`）。炮制与正名分字段存，统计按正名聚合。
3. **tcm track 输入数据形态**（与现有 12 任务「任意 CSV 选列」不同）：tcm 任务吃**「方剂-中药」长表**，列约定——`formula`（方剂/处方标识，频次/属性/功效统计可空；关联/聚类必填）、`herb`（中药名，必填）、`paozhi/dose/unit`（可选）。每行 = 一味药的一次出现；关联/聚类按 `formula` 分组构造事务/共现矩阵。adapter 入口即对 `herb` 列跑 `normalize`。
4. **HERB 缓存路径**：默认 `~/.kunai/tcm/`（`raw/herb_info.tsv`、`herb.pkl`、`herb_normalized.tsv`、`license_log.tsv`），环境变量 `KUNAI_TCM_DATA_DIR` 覆盖；**该目录在用户 home，不进 git**。`load_herb` 先读 pkl → 回退 tsv → 缺失抛「请先运行 download+import」。
5. **许可日志**：`license_log.tsv` 列 `source|date|license|url`，每次下载/导入写入一条，供审计（对齐 PRD §6 合规边界）。
6. **白名单执行不携带路径**：adapter 只暴露 `run_tcm_*`，worker 按 `task_id` 反查 `ADAPTERS` 再 `importlib`，请求字段绝不含 module/path/CLI；复用现有 `analysis_worker._resolve_adapter`，**不改执行链路**。
7. **绘图约定**：adapter 强制 `matplotlib.use("Agg")`，PNG 落盘到 `out_dir` 后登记为 `image` Artifact（复用 `_save_current_fig`/`_save_table`/`_save_sheets`）；树状图/网络图由 `cluster.plot_dendrogram` / `association.plot_network` 输出 PNG。
8. **医案 schema 对齐**：字段清单严格对齐 `tcm-数据源选型.md §3.2`，不新增字段；中药存 `中药正名+炮制+剂量+单位` 分列；妇科「月经」字段按科别可选（非妇科空）。
9. **抽取诚实标注**：规则词典法对古籍/未见术语抽取有限，验收以「示例医案可抽取 + 人工可校正」为准，不承诺高 F1；LLM 不参与本期核心逻辑。
10. **产物 manifest**：医案导出走独立 `run_id` 目录，复用 `analysis_artifacts.write_manifest/Artifact` 的结构约定（但不纳入 14 天 uploads/analysis 清理，另存 `var/tcm_cases/`）。

---

## 9. 任务依赖图（Task Dependency Graph）

```mermaid
graph LR
    T01[T01 基础设施 + HERB 数据层 + 标准化] --> T02[T02 中药属性统计 + tcm track]
    T01 --> T04[T04 思维导图]
    T01 --> T05[T05 医案批量整理]
    T02 --> T03[T03 关联规则 + 系统聚类]
```

- **T01 → T02 → T03**：串行（P1-1 → P1-2），统计依赖数据层，关联/聚类依赖统计已接入的 tcm track。
- **T01 → T04**：并行（P1-3 思维导图仅需 HERB 属性 + 示例医案）。
- **T01 → T05**：并行（P1-4 医案整理仅需 normalize/异名表 + medkg）。

---

## 附：验收锚点速查（对照需求池）

| 需求 | 锚点 | 落点 |
|---|---|---|
| TCM-1 | 导入 ≥7000 味、枚举拆分、按名查询、许可日志 | T01 `data_loader` |
| TCM-2 | 炒枣仁/炙甘草/川厚朴/元参 四例 | T01 `normalize` |
| TCM-3 | 频次降序 + 柱状图 | T02 `herb_stats` |
| TCM-4 | 四气/五味/归经饼图+雷达图，多值展开 | T02 `herb_stats` |
| TCM-5 | 功效分类柱状/饼图 | T02 `herb_stats` |
| TCM-6 | Apriori 支持度/置信度 + lift + 网络图 | T03 `association` |
| TCM-7 | 系统聚类 + 树状图 + 核心组合 | T03 `cluster` |
| TCM-8 | 证-方-药网络 + 功效树 + 属性卡 | T04 `mindmap` + ECharts |
| TCM-9 | 医案→schema Excel、标准化、≥10 条示例 | T05 `medical_case` |
| TCM-10 | 脱敏可测、不可逆 | T05 `deidentify` |
