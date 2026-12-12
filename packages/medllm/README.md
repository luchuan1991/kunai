# medllm — 大语言模型模块

> 对应资产库第四十七、五十三、六十三、六十四、七十九、一百零一章。核心是"科研 Agent 的 LLM 工具层"。

## 模块

| 模块 | 功能 | 对应资产库 |
|------|------|-----------|
| `skill_loader.py` | SKILL.md 加载/解析（五要素） | 一百零一 |
| `rag.py` | RAG 检索（向量 + HyDE + Multi-Query） | 四十七/五十六 |
| `prompts.py` | 科研提示词模板（CoT/ToT/审稿/润色） | 六十三/二十二 |
| `semantic_entropy.py` | 语义熵不确定性量化 | 七十九 |
| `finetune.py` | LoRA/QLoRA 微调封装（可选重依赖） | 六十四 |
| `demo.py` | 端到端演示（SKILL.md 加载 + RAG + 提示词） | — |

## 快速开始

```python
from medllm.demo import demo
demo()  # 跑通「SKILL.md 解析 → RAG 检索 → 提示词生成 → 语义熵」
```

## 依赖策略

- 核心（SKILL.md/RAG/提示词/语义熵）：仅 numpy，零重依赖
- `finetune.py`：transformers/peft 可选，未装则提示跳过
