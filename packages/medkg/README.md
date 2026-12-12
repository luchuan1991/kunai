# medkg — 知识图谱模块

> 对应资产库第四、四十、八十六、九十八章。把中医病案/文献文本变成结构化知识图谱。

## 模块

| 模块 | 功能 | 对应资产库 |
|------|------|-----------|
| `ontology.py` | 中医领域本体建模（实体/关系 Schema） | 八十六（本体七步法） |
| `ner.py` | 中医命名实体识别（规则+词典） | 八十六（NER 方案） |
| `relation_extraction.py` | 关系抽取（规则+共现） | 八十六（RE） |
| `kg_build.py` | 三元组构建 + NetworkX 图 | 四十（数据库整合） |
| `graphrag.py` | GraphRAG 多跳检索 + 路径推理 | 八十六（KG-guided LLM） |
| `demo.py` | 端到端演示（病案→KG→检索） | — |

## 快速开始

```python
from medkg.demo import demo
demo()  # 跑通「病案文本 → NER → 关系抽取 → 建图 → 多跳检索」
```

## 依赖

networkx（图）、纯 Python 规则（NER/RE 无需 LLM，可后续接 Qwen/BERT 增强）
