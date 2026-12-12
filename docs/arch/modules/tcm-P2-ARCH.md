# 中医 P2 系统设计 + 有序任务分解（ARCH）

> 架构师：高见远 ｜ 日期：2026-08-17 ｜ 范围：kunai 中医 P2（辨证论治辅助 + 知识图谱问答）
> 设计蓝本：`docs/tcm-P1P2-方案.md` §4/§5（TCM-11/TCM-12）＋ `docs/tcm-数据源选型.md`（SymMap 证候-症状、HERB 药性）＋ `docs/tcm-P1-ARCH.md`（P1 已交付 medtcm 结构）
> 现场核对：`packages/medkg|meddrug|medllm|medtcm` 与 `webapp/app/api/mindmap.py|cases.py`、`webapp/app/config.py|main.py`
> 对应需求池：**TCM-11（辨证论治辅助）、TCM-12（知识图谱问答）**

---

## 0. 一页结论

| 项 | 结论 |
|---|---|
| **新增模块** | `medtcm/syndrome.py`（辨证打分 + 证据链 + 用药审查）、`medtcm/qa.py`（图谱问答）、`medtcm/knowledge.py`（共享 KG 构建器）、`medtcm/syndrome_rules.py`（内置证候规则表） |
| **修改** | `medkg/medkg/ontology.py`（扩实体/关系）、`medtcm/medtcm/__init__.py`、`webapp/app/main.py`、`webapp/static/index.html` |
| **零新增依赖** | 复用 `medkg`（ontology/KnowledgeGraph/GraphRAG/TCMNER）+ `meddrug.check_incompatibility`（十八反十九畏）+ `medllm.SimpleRAG` + `medtcm`（P1 数据层）；**不引入任何新三方包** |
| **辨证核心** | 症状→证型覆盖度打分（舌/脉加权）+ 可追溯证据链（命中症状→`证-症`关系→证型→`证-方`→方剂→`方-药`→药→`药-性味/归经/功效`）+ 配伍/剂量审查 |
| **问答核心** | 规则意图解析（5 类）→ `GraphRAG.multi_hop/reason` 图谱多跳 + `SimpleRAG.search` 文档检索 → 答案 + 证据路径；LLM 生成可选 |
| **LLM 边界** | 纯规则/知识图谱优先，**LLM 不参与核心辨证/问答生成**（避免幻觉），仅保留 `GraphRAG.format_for_llm` 作为可选事实锚点出口 |
| **诚实边界** | 规则/图谱法对复杂兼证、开放域症状能力有限；验收以「示例证候可辨证 + 证据链可追溯」为准，**不承诺临床级准确率** |

**三层架构落点（对照 PRD §4.1）**：

| 层 | P2 实现 | 复用 |
|---|---|---|
| **知识层** | `ontology.py` 扩展 + `knowledge.py` 灌图（证候规则表 + 示例医案 + HERB 药性） | medkg ontology / KnowledgeGraph / medtcm data_loader |
| **规则层** | `syndrome_rules.py`（证候→症状/方剂规则表）+ `syndrome.py`（打分 + 剂量预警）+ `meddrug`（十八反十九畏） | meddrug 直接复用 |
| **应用层** | `app/api/syndrome.py` + `app/api/qa.py` + 前端辨证页/问答页 | webapp 独立 API 模式（对齐 mindmap/cases） |

---

## 1. 实现方案（Implementation Approach）

### 1.1 核心技术难点与选型

| 难点 | 选型 | 理由 |
|---|---|---|
| 本体扩展（补月经/病性/病位/功效/四气/五味/归经/炮制） | `medkg.TCMOntology._DOMAIN_EXT` 新增 `"tcm_p2"` 域 | 不改动 P1 的 `general/gynecology/nephrology` 三域，零回归；P2 模块显式 `TCMOntology("tcm_p2")` |
| 证候-症状/证候-方剂关联数据来源 | **内置轻量规则表**（`syndrome_rules.py`，约 20 证候，源自 20 条示例医案 + 教材共识）**+ 可选 SymMap** | SymMap 为 CC0 可自由使用，但作为 P2 后置增强；MVP 以内置规则表保证「开箱即用、确定性、可复现」 |
| 辨证打分（症状→证型匹配、归一化、排序、阈值） | 加权覆盖度（recall）打分，纯规则 | 见 §3.2；舌/脉加权 1.5 体现其辨证关键信号地位；归一化到 [0,1] 便于阈值/排序 |
| 可追溯解释（证据链） | 证据链 = 命中的 `(证型, 关系, 症状)` 三元组 + `证-方→方-药→药-性味/归经/功效` 链式下钻 | 直接复用 `KnowledgeGraph.query_neighbors` + `GraphRAG.reason`；每步附「用了哪条关系」，可追溯 |
| 用药审查 | `meddrug.check_incompatibility(herbs)` + 内置剂量常用量粗表 | 十八反十九畏全表 + 别名归一已内置，直接复用；剂量预警为粗参考，非药典权威 |
| 问答意图解析（无 LLM） | `TCMNER.extract` 找实体 + 关键词规则定关系 + 实体类型组合定多跳 | 确定性、可复现；覆盖证-方-药-归经/功效 5 类 + 证-症 + 多跳 |
| 文档检索 | `medllm.SimpleRAG.search`（词袋字符 bigram 向量） | 零重依赖，已交付；语料由示例医案/规则表/HERB 功效文本拼接 |
| 共享 KG（避免 mindmap 与 P2 各建一套图） | 新增 `medtcm/knowledge.py:build_tcm_knowledge_graph()` 统一构建 | 抽取/合并 `mindmap._build_demo_kg` 逻辑，mindmap + syndrome + qa 三处共享同一 KG，不重复造图 |

### 1.2 架构模式

- **领域层（纯函数 + 轻服务类）**：`medtcm/knowledge.py`（KG 构建）、`syndrome.py`（辨证 + 审查）、`qa.py`（问答）——全部纯规则/图谱，不接 LLM、不落库、可单测。
- **接口层（FastAPI 独立 router）**：`app/api/syndrome.py`、`app/api/qa.py`——对齐 P1 的 `mindmap.py`/`cases.py` 独立 API 模式（不进 analysis 工作台 track，因为输入是四诊 JSON / 自然语言，输出是交互式 JSON，非「CSV→PNG/xlsx 产物」模型）。
- **注入模式**：API 层用 `config.package_paths()` 注入 `sys.path` 后 `from medtcm import ...`（与 mindmap/cases 完全同源）。
- **单例缓存**：KG/HerbDataFrame/RAG 语料为进程级懒加载单例（模块级 `lru_cache` 或 `_build` 惰性），避免每次请求重建图。

---

## 2. 文件清单（File List）

> 标注 `(新增)` / `(修改)`；相对 `E:\kunai\` 根。沿用现有嵌套结构 `packages/<name>/<name>/`。

### 2.1 新增：`packages/medtcm/medtcm/`

```
packages/medtcm/medtcm/syndrome_rules.py   # (新增) 内置证候-症状/舌/脉 + 证-方 轻量规则表 + 剂量常用量粗表（数据模块）
packages/medtcm/medtcm/knowledge.py        # (新增) 共享 KG 构建器 build_tcm_knowledge_graph()：规则表 + 示例医案 + HERB 药性 灌图
packages/medtcm/medtcm/syndrome.py         # (新增) 辨证论治：SyndromeDifferentiator（打分/排序/阈值/证据链）+ 配伍/剂量审查
packages/medtcm/medtcm/qa.py               # (新增) 知识图谱问答：TCMQA（意图解析 5 类 + 图谱多跳 + RAG 检索 + 证据拼接）
```

### 2.2 新增：`webapp/app/api/`

```
webapp/app/api/syndrome.py                 # (新增) 辨证论治 API（POST /differentiate、POST /review、GET /meta）
webapp/app/api/qa.py                       # (新增) 知识图谱问答 API（POST /ask）
```

### 2.3 修改：现有文件

```
packages/medkg/medkg/ontology.py           # (修改) _DOMAIN_EXT 新增 "tcm_p2" 域：8 实体 + 4 关系（不触碰 P1 三域）
packages/medtcm/medtcm/__init__.py         # (修改) 导出 syndrome/qa/knowledge/syndrome_rules 公共 API
packages/medtcm/medtcm/mindmap.py          # (修改,可选) _build_demo_kg 改为复用 knowledge.build_tcm_knowledge_graph（去重，行为不变）
webapp/app/main.py                         # (修改) 注册 syndrome/qa 两个 router
webapp/static/index.html                   # (修改) 新增「辨证论治」页 +「知识图谱问答」页（复用 ECharts/既有样式）
```

> 说明：前端为单文件 `static/index.html`（P1 同款做法，非组件化），辨证页 + 问答页以标签/区块形式并入现有导航。

---

## 3. 数据结构与接口（Data Structures & Interfaces）

### 3.1 本体扩展（medkg.TCMOntology）

在 `ontology.py` 的 `_DOMAIN_EXT` 新增 `"tcm_p2"` 域（**不动现有三域**）：

```python
"tcm_p2": {
    "entities": ["月经", "病性", "病位", "功效", "四气", "五味", "归经", "炮制"],
    "relations": ["药-功效", "药-性味", "药-归经", "证-方"],
}
```

> 关系字符串以 KG 实际存储为准（`KnowledgeGraph` 为 soft-schema，`query_syndrome` 已用 `证-舌象`/`证-脉象`，`RelationExtractor` 已用 `方-症`）。P2 实际灌入的关系全集为：
> `证-症 / 证-舌象 / 证-脉象 / 证-方 / 方-药 / 药-性味 / 药-归经 / 药-功效`。

### 3.2 证候规则表格式（`syndrome_rules.py`，内置 + 可选 SymMap）

```python
# 内置轻量规则表（源自 example_cases.json 20 条 + 教材共识，人工整理）
SYNDROME_RULES: list[dict] = [
  {
    "syndrome": "肝郁气滞",
    "symptoms":  ["胁肋胀痛", "情志抑郁", "善太息", "乳房胀痛", "月经先后不定期"],
    "tongue":    ["苔薄白"],
    "pulse":     ["脉弦"],
    "formulas": [
      {"name": "逍遥散", "principle": "疏肝解郁，理气止痛",
       "herbs": ["柴胡", "白芍", "当归", "茯苓", "白术", "薄荷", "香附", "甘草"]},
    ],
  },
  # ... 约 20 证候：肾阳虚、肾阳虚兼血瘀、脾虚湿盛、心脾两虚、痰湿阻肺、肝郁气滞、
  # 肝肾阴虚、寒凝血瘀、风热犯肺、心血瘀阻、食积停滞、阴虚内热、湿热下注、痰湿中阻、
  # 阴虚肠燥、肝胆湿热、血热妄行、痰热壅肺、脾胃虚寒、少阳证 ...
]

# 剂量常用量粗表（g；粗参考，非药典权威，仅做超量/低量预警）
DOSE_RANGES: dict[str, tuple[float, float]] = {
  "甘草": (2, 10), "附子": (3, 15), "柴胡": (3, 10), "半夏": (3, 9),
  "大黄": (3, 15), "吴茱萸": (1, 5), "麻黄": (2, 10), "细辛": (1, 3), ...
}
```

> **数据来源与存储形态（证候-症状 / 证候-方剂）**：
> - **主：内置规则表**（`syndrome_rules.py` 提交进仓，确定性、可复现、开箱即用）。
> - **可选：SymMap**（CC0）——若后续要扩充证候覆盖面，新增 `data_loader` 中 `load_symmap_syndrome()` 下载 SMHB/SMSY 关联文件，运行时 merge 进 `SYNDROME_RULES`；**P2 排期为后置增强，不进核心验收**。

### 3.3 辨证打分算法（核心，规则式）

**输入**：`symptoms / tongue / pulse` 三个字符串列表（四诊信息，可部分为空）。

对每个候选证型 S（`kg` 中 `entity_types=="证型"` 的节点）：

```
matched_sym   = {x ∈ input.symptoms | x ∈ neighbors(S, "证-症")}
matched_tong  = {x ∈ input.tongue   | x ∈ neighbors(S, "证-舌象")}
matched_pul   = {x ∈ input.pulse    | x ∈ neighbors(S, "证-脉象")}

raw(S)   = W_SYM·|matched_sym| + W_TONG·|matched_tong| + W_PUL·|matched_pul|
total(S) = W_SYM·|S.sym| + W_TONG·|S.tongue| + W_PUL·|S.pulse|      # 该证型期望的全部症状/舌/脉

score(S) = raw(S) / total(S)   ∈ [0, 1]   # 加权覆盖度（recall）
```

- **权重**：`W_SYM = 1.0`、`W_TONG = 1.5`、`W_PUL = 1.5`（舌/脉是辨证关键信号，默认加权；可配置）。
- **归一化**：除以该证型期望总权（覆盖度），使不同证型（症状数不同）可比。
- **排序**：`score` 降序；同分按 `命中条目数 = |matched_sym|+|matched_tong|+|matched_pul|` 降序。
- **阈值/裁剪**：仅当「至少命中 1 条证据」才产出候选；`MIN_SCORE=0.0`（软阈值，可配 `min_score`）；`TOP_K=5`（可配）。
- **未命中兜底**：无候选时返回空列表 + 提示「未匹配到证候，请补充/规范四诊信息（症状/舌象/脉象术语）」。

**症状匹配**：MVP 用**精确串匹配**（输入术语需与规则表/图谱一致，前端提供常用症状候选下拉辅助规范输入）；预留「子串包含」模糊匹配开关（默认关闭，保持确定性）。

### 3.4 证据链 schema（核心，可追溯）

```python
@dataclass
class EvidenceItem:
    subject: str       # 证型（如 肝郁气滞）
    relation: str      # 证-症 / 证-舌象 / 证-脉象（命中来源）
    object: str        # 命中的症状/舌象/脉象

@dataclass
class HerbRef:
    name: str
    four_qi: list[str]
    five_flavor: list[str]
    meridians: list[str]
    functions: list[str]

@dataclass
class FormulaRef:
    name: str
    principle: str                 # 治则治法（来自规则表）
    via: str                       # "证-方"
    herbs: list[HerbRef]           # 每味药含四气/五味/归经/功效（下钻自 HERB）

@dataclass
class HerbReview:
    incompatibilities: list[tuple[str, str, str]]  # (药A,药B,规则类型) — meddrug 十八反/十九畏
    dose_alerts: list[dict]                        # {herb, dose, unit, alert}
    safe: bool

@dataclass
class SyndromeCandidate:
    syndrome: str
    score: float                    # [0,1]
    matched: list[EvidenceItem]     # 命中证据（症状/舌/脉）
    evidence_triples: list[tuple[str, str, str]]   # 图谱三元组证据
    formulas: list[FormulaRef]      # 证-方→方-药→药-性味/归经/功效 链式依据
    review: HerbReview | None       # 对首方组成的配伍/剂量审查
```

**证据链生成规则**（回答「为什么推荐该证型/该方」）：
1. **命中依据**：`matched` + `evidence_triples`（`(证型, 证-症, 命中症状)` 等）——说明哪些四诊信息命中、走的是哪条关系。
2. **方药依据**：`证-方` → `方剂`（附 `principle` 治则）→ `方-药` → 每味中药 → `药-性味`/`药-归经`/`药-功效` 下钻到 HERB 属性，构成完整「症状→证型→方剂→药→药性」可下钻链条。
3. **审查依据**：`review` 复用 `meddrug.check_incompatibility` + `check_dose`，命中即附在对应方剂下。

### 3.5 类图（classDiagram）

```mermaid
classDiagram
    direction LR

    class TCMOntology {
        +List entities
        +List relations
        +is_valid_entity(label) bool
        +is_valid_relation(rel) bool
    }

    class KnowledgeGraph {
        +MultiDiGraph graph
        +dict _entities
        +add_triple(s, rel, o)
        +add_triples(triples, entity_types)
        +query_neighbors(node, relation) List
        +query_path(start, end, max_depth) List
        +query_syndrome(syndrome) dict
        +to_cypher() str
    }

    class GraphRAG {
        +KnowledgeGraph kg
        +reason(start, end, max_depth) dict
        +multi_hop(node, relations) List
        +format_for_llm(result) str
    }

    class TCMNER {
        +extract(text) List
    }

    class SimpleRAG {
        +search(query, top_k) List
        +multi_query_search(queries, top_k) List
    }

    class KnowledgeBuilder {
        +build_tcm_knowledge_graph(herb_df, include_herb_props) tuple
        +build_document_corpus(kg, herb_df) List
    }

    class SyndromeDifferentiator {
        +KnowledgeGraph kg
        +float w_sym
        +float w_tongue
        +float w_pulse
        +float min_score
        +int top_k
        +differentiate(symptoms, tongue, pulse) List~SyndromeCandidate~
        +review_formula(herbs) HerbReview
        +check_dose(herb, dose, unit) dict
    }

    class TCMQA {
        +KnowledgeGraph kg
        +SimpleRAG rag
        +ask(question, top_k) dict
        +parse_intent(question) tuple
        +graph_answer(intent, focus) dict
    }

    class HerbDatabase {
        +load_herb(force) DataFrame
    }

    class check_incompatibility {
        <<function>>
        +check_incompatibility(herbs) List
        +is_safe(herbs) bool
    }

    KnowledgeBuilder --> KnowledgeGraph : 构建
    KnowledgeBuilder --> TCMOntology : 引用 schema
    KnowledgeBuilder --> HerbDatabase : load_herb 药性
    SyndromeDifferentiator --> KnowledgeGraph : query_neighbors/query_path
    SyndromeDifferentiator --> check_incompatibility : 十八反/十九畏
    TCMQA --> GraphRAG : multi_hop/reason
    TCMQA --> TCMNER : 意图实体抽取
    TCMQA --> SimpleRAG : 文档检索
```

### 3.6 核心函数签名

**knowledge.py**
```python
def build_tcm_knowledge_graph(herb_df: pd.DataFrame | None = None,
                              include_herb_props: bool = True) -> tuple[KnowledgeGraph, dict[str, str]]:
    """规则表 + 示例医案 + HERB 药性 灌图；返回 (kg, entity_types)。"""
def build_document_corpus(kg: KnowledgeGraph, herb_df: pd.DataFrame | None = None) -> list[str]:
    """把证-方-药 + 药-功效 拼成 RAG 文档片段。"""
def load_rules() -> list[dict]                      # syndrome_rules.SYNDROME_RULES
```

**syndrome.py**
```python
def differentiate(symptoms=None, tongue=None, pulse=None, *,
                  kg=None, herb_df=None, top_k=5, min_score=0.0,
                  w_sym=1.0, w_tongue=1.5, w_pulse=1.5) -> list[SyndromeCandidate]
def review_formula(herbs: list[dict], *, kg=None, herb_df=None) -> HerbReview
    # herbs: [{"name":"甘草","dose":"10","unit":"g",...}, ...]  正名（炮制剥离后）
def check_dose(herb: str, dose: str, unit: str) -> dict | None   # 超量/低量预警

class SyndromeDifferentiator:
    def __init__(self, kg=None, herb_df=None, w_sym=1.0, w_tongue=1.5, w_pulse=1.5,
                 min_score=0.0, top_k=5)
    def differentiate(self, symptoms=None, tongue=None, pulse=None) -> list[SyndromeCandidate]
    def review_formula(self, herbs: list[dict]) -> HerbReview
```

**qa.py**
```python
QUERY_TYPES = ("证→方", "方→药", "药→归经", "药→功效", "药→性味", "证→症", "多跳")

def ask(question: str, *, kg=None, herb_df=None, top_k=5) -> dict
    # -> {question, intent, focus, answer, evidence:{graph_paths, triples, documents}}

class TCMQA:
    def __init__(self, kg=None, herb_df=None, rag=None)
    def ask(self, question: str, top_k: int = 5) -> dict
    def parse_intent(self, question: str) -> tuple[str, str]      # (intent, focus_entity)
    def graph_answer(self, intent: str, focus: str) -> dict        # {answer, paths, triples}
    def doc_search(self, question: str, top_k: int) -> list[tuple[str, float]]
```

### 3.7 API 端点（新增 router）

**`app/api/syndrome.py`**（prefix `/api/syndrome`）
```
POST /api/syndrome/differentiate
  body: { "symptoms": ["胁肋胀痛","善太息"], "tongue": ["苔薄白"], "pulse": ["脉弦"],
          "top_k": 5, "min_score": 0.0 }
  -> { "ok": true, "weights": {...}, "candidates": [SyndromeCandidate...], "total": n }

POST /api/syndrome/review
  body: { "herbs": [{"name":"甘草","dose":"10","unit":"g"}, ...] }
  -> { "ok": true, "incompatibilities": [...], "dose_alerts": [...], "safe": bool }

GET  /api/syndrome/meta
  -> { "ok": true, "syndrome_count": n, "weights": {...}, "min_score": 0.0, "top_k": 5 }
```

**`app/api/qa.py`**（prefix `/api/qa`）
```
POST /api/qa/ask
  body: { "question": "肝郁气滞常用哪些方剂？", "top_k": 5 }
  -> { "ok": true, "intent": "证→方", "focus": "肝郁气滞",
       "answer": "逍遥散、...", "evidence": { "graph_paths": [...], "triples": [...],
       "documents": [{"text": "...", "score": 0.8}] } }
```

---

## 4. 程序调用流程（Program Call Flow）

### 4.1 辨证论治（四诊输入 → 候选证型 + 证据链 + 审查）

```mermaid
sequenceDiagram
    autonumber
    participant FE as 前端辨证页
    participant API as /api/syndrome/differentiate
    participant SD as SyndromeDifferentiator
    participant KB as KnowledgeBuilder<br/>(knowledge)
    participant KG as KnowledgeGraph<br/>(medkg)
    participant HD as HerbDatabase<br/>(HERB 药性)
    participant MC as check_incompatibility<br/>(meddrug)

    FE->>API: POST {symptoms, tongue, pulse}
    API->>SD: differentiate(symptoms, tongue, pulse)
    SD->>KB: build_tcm_knowledge_graph()（进程级缓存）
    KB->>HD: load_herb() 读 HERB 药性缓存
    KB->>KG: 规则表 + 示例医案 + 药性 灌三元组
    KB-->>SD: (kg, entity_types)
    loop 每个候选证型 S
        SD->>KG: query_neighbors(S, "证-症"/"证-舌象"/"证-脉象")
        KG-->>SD: S 关联症状/舌/脉
        SD->>SD: 计算 weighted coverage 得分
    end
    SD->>SD: 排序 + 阈值裁剪（top_k/min_score）
    loop 每个候选证型（前 top_k）
        SD->>KG: query_neighbors(S, "证-方") -> 方剂
        SD->>KG: query_neighbors(方, "方-药") -> 中药
        SD->>KG: query_neighbors(药, "药-性味/归经/功效") -> 药性下钻
        SD->>MC: check_incompatibility(药名列表) + check_dose
    end
    SD-->>API: [SyndromeCandidate{score, matched, evidence_triples, formulas, review}]
    API-->>FE: {candidates}
    FE->>FE: 渲染候选证型 + 可下钻证据链 + 配伍/剂量告警
```

### 4.2 知识图谱问答（自然语言 → 答案 + 证据路径）

```mermaid
sequenceDiagram
    autonumber
    participant FE as 前端问答页
    participant API as /api/qa/ask
    participant QA as TCMQA
    participant NER as TCMNER<br/>(medkg)
    participant GR as GraphRAG<br/>(medkg)
    participant RAG as SimpleRAG<br/>(medllm)
    participant KB as KnowledgeBuilder

    FE->>API: POST {question}
    API->>QA: ask(question, top_k)
    QA->>NER: extract(question) 抽取 证型/方剂/中药 实体
    NER-->>QA: [(实体, 类型)]
    QA->>QA: parse_intent：关键词 + 实体类型 -> (intent, focus)
    QA->>KB: build_tcm_knowledge_graph()（缓存）
    KB-->>QA: (kg, entity_types)
    QA->>GR: multi_hop(focus, [关系]) 或 reason(focus, end)
    GR-->>QA: 图谱路径 + 证据三元组
    QA->>RAG: search(question, top_k) 文档检索
    RAG-->>QA: [(文档片段, 相似度)]
    QA->>QA: 组装 answer + evidence{graph_paths, triples, documents}
    QA-->>API: {intent, focus, answer, evidence}
    API-->>FE: 渲染答案 + 图谱证据路径 + 文档来源
```

---

## 5. 待明确事项（Anything UNCLEAR，已最小化）

1. **证候规则表覆盖范围**：内置规则表约 20 证候（对齐 20 条示例医案），属「示例级」覆盖；SymMap 扩展为后置。**验收以示例证候可辨证为准**，不承诺覆盖全部中医证候（诚实边界）。
2. **症状术语规范**：打分用精确串匹配，输入需用标准术语（前端提供下拉候选辅助）。「子串模糊匹配」默认关闭，是否开启由主理人后置决定。
3. **剂量预警为粗参考**：内置 `DOSE_RANGES` 约 20 味药常用量区间，非药典法定剂量，仅作「超量/低量」提示，不作为临床裁决。
4. **LLM 生成**：首期图谱路径 + 文档片段直出；`GraphRAG.format_for_llm` 预留为事实锚点出口，若后续接 LLM 需另评估临床数据安全（对齐 PRD §7 #4）。
5. **炮制在配伍审查中的口径**：审查前对药名做 `HerbNormalizer` 炮制剥离（炙甘草→甘草）后交 `meddrug`，与 P1「正名聚合、炮制保留」口径一致。

---

## 6. 所需依赖包（Required Packages）

```
（零新增）—— 全部复用既有包：
- medkg        : TCMOntology / KnowledgeGraph / GraphRAG / TCMNER / RelationExtractor
- meddrug      : check_incompatibility / is_safe（十八反十九畏全表 + 别名归一）
- medllm       : SimpleRAG.search / multi_query_search（词袋向量检索）
- medtcm(P1)   : data_loader.load_herb / normalize.HerbNormalizer / mindmap（示例医案）
- pandas/numpy : 既有环境（data_loader 已依赖）
```

> P2 不新增任何第三方包、不新增 `mlxtend/scipy` 之外的东西（P1 已引入的也不在本期新增之列）。

---

## 7. 有序任务列表（Task Decomposition）

> 共 **3 个任务**，T02/T03 并行依赖 T01；每个任务 ≥3 文件。

| ID | 任务名 | 来源文件（新增/修改） | 依赖 | 优先级 |
|---|---|---|---|---|
| **T01** | 知识层：本体扩展 + 证候规则表 + 共享 KG 构建器 | `packages/medkg/medkg/ontology.py`(改)、`packages/medtcm/medtcm/syndrome_rules.py`(新)、`packages/medtcm/medtcm/knowledge.py`(新)、`packages/medtcm/medtcm/__init__.py`(改)、`packages/medtcm/medtcm/mindmap.py`(改,可选去重) | — | P0 |
| **T02** | 辨证论治：打分 + 证据链 + 用药审查 + API + 辨证页 | `packages/medtcm/medtcm/syndrome.py`(新)、`webapp/app/api/syndrome.py`(新)、`webapp/app/main.py`(改)、`webapp/static/index.html`(改) | T01 | P0 |
| **T03** | 知识图谱问答：意图解析 + 多跳 + RAG + API + 问答页 | `packages/medtcm/medtcm/qa.py`(新)、`webapp/app/api/qa.py`(新)、`webapp/app/main.py`(改)、`webapp/static/index.html`(改) | T01 | P0 |

### 任务详解

**T01 知识层（P0）**
- `ontology.py`：`_DOMAIN_EXT` 加 `"tcm_p2"` 域（8 实体 + 4 关系），不改 P1 三域。
- `syndrome_rules.py`：内置约 20 证候的 `SYNDROME_RULES`（症状/舌/脉 + 方剂组成/治则）+ `DOSE_RANGES` 粗表；数据源自 `example_cases.json` + 教材共识，手工整理。
- `knowledge.py`：`build_tcm_knowledge_graph()`（规则表 + 示例医案 + HERB 药性 灌图，产出 `(kg, entity_types)`）+ `build_document_corpus()`。
- `__init__.py` 导出；`mindmap.py` 的 `_build_demo_kg` 改为复用 `build_tcm_knowledge_graph`（行为不变，去重）。
- 验收锚点：`TCMOntology("tcm_p2")` 实体/关系齐全；`build_tcm_knowledge_graph()` 建图含 证-症/证-舌象/证-脉象/证-方/方-药/药-性味/药-归经/药-功效 八类边；`kg.stats` 节点/边数 > 0。

**T02 辨证论治（P0）**
- `syndrome.py`：`differentiate()`（加权覆盖度打分 + 排序 + 阈值 + 证据链生成）+ `review_formula()`（复用 `meddrug` + `check_dose`）。
- `app/api/syndrome.py`：`POST /differentiate`、`POST /review`、`GET /meta`（Pydantic 入参校验，对齐 advisor.py 风格）。
- `main.py` 注册 + `index.html` 辨证页（四诊输入 → 候选证型卡 + 可下钻证据链 + 配伍/剂量告警）。
- 验收锚点：**TCM-11**——输入四诊→输出候选证型 + 可追溯解释路径（命中症状→证型→方药依据）；用药审查命中十八反十九畏（复用 meddrug）；剂量异常预警。

**T03 知识图谱问答（P0）**
- `qa.py`：`parse_intent()`（TCMNER 找实体 + 关键词规则定 5 类关系意图 + 实体组合定多跳）+ `graph_answer()`（`GraphRAG.multi_hop/reason`）+ `doc_search()`（`SimpleRAG.search`）+ `ask()` 组装。
- `app/api/qa.py`：`POST /ask`。
- `main.py` 注册 + `index.html` 问答页（问题输入 → 答案 + 图谱证据路径 + 文档来源）。
- 验收锚点：**TCM-12**——自然语言→答案 + 证据路径；至少覆盖 证-方-药-归经/功效 5 类查询。

---

## 8. 共享知识（Shared Knowledge）

1. **关系字符串约定**（跨 `knowledge/syndrome/qa` 统一，禁止各写各的）：`证-症`、`证-舌象`、`证-脉象`、`证-方`（证型→方剂）、`方-药`（方剂→中药）、`药-性味`（中药→四气/五味，靠 `entity_types` 区分）、`药-归经`（中药→归经）、`药-功效`（中药→功效）。
2. **实体类型键**：`证型/症状/舌象/脉象/方剂/中药/四气/五味/归经/功效/病性/病位/月经/炮制/治则`；`entity_types` 随 `KnowledgeGraph.add_triples(..., entity_types=...)` 注入（`kg._entities`）。
3. **辨证权重与阈值**：`W_SYM=1.0 / W_TONG=1.5 / W_PUL=1.5`、`MIN_SCORE=0.0`、`TOP_K=5`——单点定义在 `syndrome.py` 常量，API/前端只读不硬编码。
4. **证据链固定结构**：`SyndromeCandidate{ syndrome, score, matched[], evidence_triples[], formulas[], review }`；`FormulaRef` 内嵌 `HerbRef`（四气/五味/归经/功效）；`HerbReview{ incompatibilities[], dose_alerts[], safe }`。前端按此 schema 渲染。
5. **配伍审查口径**：药名先经 `HerbNormalizer.normalize(...).herb` 剥离炮制（炙甘草→甘草）再交 `meddrug.check_incompatibility`；`check_dose` 仅在 `unit in {"g","克"}` 时比较 `DOSE_RANGES`。
6. **剂量预警边界**：`DOSE_RANGES` 为粗参考、非药典；无记录或非克单位则静默跳过（不误报）。
7. **KG/HerbDataFrame/RAG 语料进程级缓存**：用模块级惰性单例（`functools.lru_cache` 或 `_build` 惰性），避免每次请求重建；`build_tcm_knowledge_graph` 无网络、无落库。
8. **LLM 边界**：核心辨证/问答**纯规则 + 图谱**；`medllm` 仅作 `SimpleRAG` 文档检索（词袋向量，非生成模型）；`GraphRAG.format_for_llm` 保留为可选事实锚点出口，默认不调用。
9. **API 注入模式**：`app/api/syndrome.py`、`qa.py` 均复制 `mindmap.py` 的 `for _p in package_paths(): sys.path.insert(...)` 后再 `from medtcm import ...`；Pydantic 请求体 + `{ok:true,...}` 响应，对齐 advisor/knowledge 风格。
10. **诚实标注**：规则/图谱法对复杂兼证、开放域/未见症状能力有限；验收以「示例证候可辨证 + 证据链可追溯 + 5 类问答」为准，**不承诺临床级准确率**，前端需展示「仅供科研/教学参考，不构成诊疗建议」提示。

---

## 9. 任务依赖图（Task Dependency Graph）

```mermaid
graph LR
    T01[T01 知识层：本体扩展 + 规则表 + 共享KG] --> T02[T02 辨证论治 + API + 辨证页]
    T01 --> T03[T03 知识图谱问答 + API + 问答页]
```

- **T01 → T02 / T03**：T02、T03 均依赖 T01 的 `knowledge.build_tcm_knowledge_graph` 与 `syndrome_rules`；T02 与 T03 相互独立，可并行。
- 全部 P0，无外部数据授权阻塞（规则表 + 示例医案 + HERB 兜底样本开箱即用）。

---

## 附：验收锚点速查（对照需求池）

| 需求 | 锚点 | 落点 |
|---|---|---|
| TCM-11 | 四诊→候选证型 + 可追溯解释路径；十八反十九畏命中；剂量预警 | T02 `syndrome.py` + `app/api/syndrome.py` |
| TCM-12 | 自然语言→答案 + 证据路径；覆盖证-方-药-归经/功效 5 类 | T03 `qa.py` + `app/api/qa.py` |
