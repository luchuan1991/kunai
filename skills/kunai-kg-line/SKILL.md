---
name: kunai-kg-line
description: 知识图谱能力线的选型与避坑：三元组建图、邻居与多跳查询、路径与实体画像、GraphRAG 子图作答、图谱体检、问答评测、Neo4j 导出、GNN 冷启动。触发词：知识图谱、KG、三元组、头实体、关系、尾实体、建图、邻居查询、多跳、k 跳、路径查询、实体画像、子图、GraphRAG、图谱问答、引用行、图谱体检、自环、重复实体、度数分布、碎片化、Neo4j、Cypher、GNN、R-GCN、图谱论文、EM、证据命中率、弃答率。
category: kunai-line
line: kg
version: 1.0.0
disable-model-invocation: false
---

# kunai-kg-line — 知识图谱能力线

完整子命令与参数：`kunai-std kg --help`。不要手抄命令清单，registry 是唯一真相。
CLI 暴露 `build` / `query` / `answer`（= registry 的 `graphrag`）/ `cypher`；`audit`、`qa_eval`、`g4_gnn` 走 Python API。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std kg <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std kg --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.kg.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 决策树

| 场景 | 用什么 | 备注 |
|---|---|---|
| 三元组 CSV → 图 | `build` | 落 `graph.jsonl` 供后续查询复用 |
| 实体有哪些关系 | `query`（只给 `entity`，`hops<=1`） | 邻居，双向 |
| 围绕实体看网络 | `query --hops N` | k 跳 BFS 子图 |
| 两个实体什么关系 | `query --entity A --target B` | 路径，`max_depth=max(hops,2)` |
| 这个实体是什么 | `ks.kg.profile` | 实体画像，按关系分组 |
| 让大模型基于图作答 | `graphrag`（CLI `answer`） | 问句实体匹配 → 子图 → 三元组文本化 → 模板约束作答 |
| 图谱体检 | `audit` | **建图后必须跑** |
| 问答效果评测 | `qa_eval` | EM / 字符F1 / 弃答率 / 证据命中率 + 错例 |
| 要进图数据库 | `ks.kg.export_cypher` | 导出 Neo4j MERGE 脚本 |
| 图上做机器学习 | `g4_gnn` | R-GCN + inductive 切分 + 路径解释 |

只有自由文本时，先用 `ks.kg.extract_triples`（词典 + 同句共现，窗口 60）抽三元组，**必须人工复核**再入图 —— 不要把它当自动抽取的终点。

## 红线（违反会让图谱论文的结果段站不住）

1. **`audit` 建图后必须跑，不能跳。** 它查重复三元组、自环（头=尾）、近重复实体（NFKC 归一化 + 去空白 + 小写后同键的变体）、度数分布、碎片化（只出现一次的实体占比）、关系长尾。输出的「问题清单」带级别与改法，材料直接就是论文 Table 1 与"数据清洗"一段。
2. **近重复实体合并后必须重新建图。** 合并前抽样确认；合并会改变问答结果，不能合完还沿用旧答案。
3. **「只出现一次的实体」占比要报。** 超过 50% 说明图偏碎，多跳查询大多走不通 —— 这时要么补关系要么缩小实体集，不能硬做 3 跳推理。
4. **`graph_answer` 的模板约束作答要求每条都标注引用行。** 流程是问句 → 匹配实体（长词优先，避免短词误命中）→ k 跳子图 → 三元组按 `(i) 头 -关系-> 尾` 编号 → 约束作答。`evidence` 表就是这些编号，答案里的行号必须能回到 `evidence`。
5. **没配大模型时 `graph_answer` 退化为"只给证据"，不要当成答案。** 这时输出的是关系证据列表，结论要医生自己下。
6. **纯 dict 图、零依赖（不装 networkx / Neo4j 也能用）。** 临床图谱几千到几万条三元组，dict 索引足够；需要图数据库时用 `to_cypher()` 导出，Neo4j 侧 MERGE 即可。**不要为了"看起来专业"引入 networkx**。
7. **`qa_eval` 的证据命中率比 EM 更能说明问题。** 答对但证据不对 = 模型在猜。实现会在证据命中率明显低于 EM（差 >0.1）时报警。
8. **弃答率 >20% 要在讨论里分开谈**是"子图检索没召回"还是"提示词过度保守"，两者处理方式完全不同。
9. **题目数 <50 时 EM 的 95%CI 会很宽**，建议 ≥100 题或报区间。字符 F1 只衡量文字重合，不判断医学正确性。
10. **关系同义词会被 `build` 归一**（治疗/用于/适应症/主治证候→主治，包含/含有/药物组成→组成 等）。归一后三元组条数会变，方法里要写明归一前后条数。

## 数值验证记录

- 建图与查询在 `tests/test_smoke.py::test_kg_build_and_query` 上验证：示例 `triples_demo.csv` 入图 >30 条；`四君子汤` 存在且邻居 ≥5 条；`四君子汤 → 脾胃气虚证` 至少 1 条路径；`to_cypher()` 首条以 `MERGE` 开头。
- `audit` 的口径：先数空值再转字符串（`astype(str)` 会把 NaN 变成 `"nan"`，空值就被算成合法实体）；度数按出+入计；自环占比 >1% 定为中等级别；关系类型 >50 类提示长尾。
- `qa_eval` 判分前归一化：NFKC + 小写 + 去空白 + 去标点，全半角/大小写/标点差异不算错。

## 依赖说明

| 命令 | 需要 |
|---|---|
| `build` `query` `graphrag` | `pandas`（图本体是纯 dict，零依赖） |
| `audit` `qa_eval` | `pandas` + `matplotlib`（出度数分布与评测图） |
| `g4_gnn` | `torch` |
| `graphrag` 实际作答 | 还需 `llm` 线的端点配置；没配就只返回证据 |

## 什么时候不该用这条线

- **文本资料问答、不需要结构化因果链** → `llm` 线的 `rag`（检索文本片段）。
- **要统计推断 / 效应量** → `stats` 线。
- **要表格预测建模** → `ml` 线。
- **要真实图数据库的并发查询与权限** → 导出 Cypher 进 Neo4j，本线不提供服务端。

## 产出

`runs/<run_id>/`：`graph.jsonl`（建图产物，后续查询直接 `Graph.load`）、`tables/`（triples / stats / 概览 / 疑似重复实体 / 关系分布 / 问题清单 / 汇总 / 错例）、`figures/`（`graph_shape`、`qa_metrics`）、`metrics.json`、`summary.md`。