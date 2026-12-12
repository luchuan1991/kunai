# `llm`

大模型（llm）：本地端点调用、检索增强、出网与 PHI 双闸、提示词模板。| 需求 | 入口 ||------|------|

- 文件数：6，代码行数约 1030

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 26 | 大模型（llm）：本地端点调用、检索增强、出网与 PHI 双闸、提示词模板。| 需求 | 入口 ||------|------| |
| `evaluate.py` | 430 | 输出评测：文本指标（纯 Python，无 sacrebleu 依赖）+ 配对 Bootstrap + 自动指标与人工评分相关性；出 3 张图 4 张表 |
| `client.py` | 140 | 大模型客户端：只依赖标准库（urllib），对接任何 OpenAI 兼容端点。为什么不用 openai SDK |
| `guard.py` | 103 | 出网与隐私双闸：送给大模型之前先过一遍。医院场景的两条硬约束 |
| `prompts.py` | 101 | 提示词模板：把"临床问法"固化成可复用的 system + user 结构。三条原则 |
| `rag.py` | 217 | 检索增强问答（RAG）：本地文档 → 切片 → 检索 → 带引用作答。两种检索后端，自动降级 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `LLMError` | 类 | `client.py` | 调用失败（网络、鉴权、超时、返回格式异常）。 |
| `LLMClient` | 类 | `client.py` | — |
| `ask` | 函数 | `client.py` | 便捷函数：按环境变量建客户端并提问。 |
| `is_local_endpoint` | 函数 | `guard.py` | 判断端点是否属于内网/本机。返回 (是否本地, 说明)。 |
| `scan_phi` | 函数 | `guard.py` | 扫描直接标识符，返回命中列表（类型 + 位置 + 原文）。 |
| `redact` | 函数 | `guard.py` | 脱敏：保留末 ``keep_tail`` 位便于人工核对，其余用 ``*`` 替换。 |
| `check_outbound` | 函数 | `guard.py` | 发送前检查：端点是否本地 + 是否含 PHI，返回可直接记日志的字典。 |
| `assert_safe` | 函数 | `guard.py` | 门禁版：不安全直接抛错。返回脱敏后的文本（安全时原样返回）。 |
| `render` | 函数 | `prompts.py` | 渲染模板，返回 (system, user)。缺失变量会明确报错，避免静默拼错。 |
| `list_templates` | 函数 | `prompts.py` | — |
| `chunk_text` | 函数 | `rag.py` | 按段落聚合切片，保留重叠，避免句子被切断。 |
| `Document` | 类 | `rag.py` | — |
| `RagPipeline` | 类 | `rag.py` | 把一堆本地文档变成可问答的知识库。 |
| `quick_ask` | 函数 | `rag.py` | 一行代码的 RAG：给问题和文档路径，直接要答案。 |

## 依赖

`numpy`、`pandas`

## 对外导出（`__init__.__all__`）

`LLMClient`、`LLMError`、`ask`、`RagPipeline`、`Document`、`chunk_text`、`quick_ask`、`check_outbound`、`redact`、`assert_safe`、`scan_phi`、`is_local_endpoint`、`render`、`list_templates`、`TEMPLATES`、`PROMPT_VERSION`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
