# `kg`

知识图谱（kg）：三元组建图、查询、GraphRAG 问诊，零重依赖。| 需求 | 入口 ||------|------|

- 文件数：5，代码行数约 540

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 27 | 知识图谱（kg）：三元组建图、查询、GraphRAG 问诊，零重依赖。| 需求 | 入口 ||------|------| |
| `build.py` | 145 | 建图：从三元组 CSV 或自由文本构建知识图谱。两条路径 |
| `graphrag.py` | 79 | GraphRAG：先在图里找证据，再让大模型基于证据作答。与普通 RAG 的差别 |
| `query.py` | 121 | 图查询：邻居、多跳、路径、子图，以及"这个实体是什么"的速览。设计取向 |
| `store.py` | 168 | 图存储：纯 Python 三元组图，零依赖（不装 networkx / Neo4j 也能用）。为什么不用 networkx |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `build_graph` | 函数 | `build.py` | 从 CSV/DataFrame 建图，返回 Result（``tables["triples"]`` 为入图三元组）。 |
| `extract_triples` | 函数 | `build.py` | 基于词典的规则抽取：同一句内实体共现即建边。 |
| `dictionary_from_csv` | 函数 | `build.py` | 从"名称,类型"两列的 CSV 构造词典。 |
| `export_cypher` | 函数 | `build.py` | 把 graph.jsonl 转成 Cypher 脚本（给 Neo4j 导入）。 |
| `graph_answer` | 函数 | `graphrag.py` | 基于子图作答；没有大模型时退化为"给证据 + 让医生自己判断"。 |
| `as_graph` | 函数 | `query.py` | 允许直接传 jsonl 路径。 |
| `neighbors` | 函数 | `query.py` | — |
| `paths` | 函数 | `query.py` | — |
| `k_hop` | 函数 | `query.py` | — |
| `profile` | 函数 | `query.py` | 实体画像：按关系分组列出所有指向/指出的边。 |
| `query` | 函数 | `query.py` | 统一入口：给 entity + target 查路径；只给 entity 查邻居/多跳。 |
| `Graph` | 类 | `store.py` | 最小可用知识图谱。 |

## 依赖

`pandas`

## 对外导出（`__init__.__all__`）

`Graph`、`build_graph`、`extract_triples`、`dictionary_from_csv`、`RELATION_ALIASES`、`export_cypher`、`neighbors`、`paths`、`k_hop`、`profile`、`query`、`as_graph`、`graph_answer`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
