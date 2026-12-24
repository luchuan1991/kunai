---
name: kunai-llm-line
description: 大模型能力线的选型与避坑：本地 OpenAI 兼容端点问答、检索增强 RAG、出网与 PHI 双闸、输出评测与配对 Bootstrap、可训练路由。触发词：大模型、LLM、问答、提示词、system prompt、vLLM、Ollama、OpenAI 兼容、检索增强、RAG、向量检索、TF-IDF、引用、出网、隐私、PHI、脱敏、身份证、手机号、住院号、模型评测、ROUGE、BLEU、chrF、字符 F1、配对 Bootstrap、Table 2、幻觉、智能体路由。
category: kunai-line
line: llm
version: 1.0.0
disable-model-invocation: false
---

# kunai-llm-line — 大模型能力线

完整子命令与参数：`kunai-std llm --help`。不要手抄命令清单，registry 是唯一真相。
CLI 只暴露 `ask` / `rag` / `guard` / `health`；`eval`（输出评测）与 `g8_router`（可训练路由）走 Python API。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std llm <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std llm --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.llm.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 决策树

| 场景 | 用什么 | 备注 |
|---|---|---|
| 单次问答 | `ask` | 走环境变量配的端点，零依赖（urllib） |
| 要它答本地文档 | `rag` | 切片 → 检索 → **带引用**作答 |
| 发送前审一遍能不能发 | `guard` | 出网 + PHI 双闸，不通过退出码 2 |
| 评测一批模型输出 | `eval` | 字符F1/ROUGE-L/chrF/BLEU-4 + 配对 Bootstrap，出论文 Table 2 |
| 训一个工具路由 | `g8_router` | 冻结底座 + 门控路由 + 归因 |

先配端点：`KUNAI_LLM_BASE_URL`（如 `http://127.0.0.1:8100/v1`）、`KUNAI_LLM_MODEL`、`KUNAI_LLM_API_KEY`（本地服务通常 `EMPTY`）、`KUNAI_LLM_TIMEOUT`（默认 60 秒）。没配 `BASE_URL` 直接报错，不会假装成功。

## 红线（违反会出医疗事故或让论文结论不成立）

1. **`guard` 是出网与 PHI 双闸，发送前必须过。** 默认只允许内网/本机端点（`10./172.16-31./192.168./127./::1` 与 `.local/.internal/.hospital/.lan`）；主机名判不出归属时**按非本地处理**（保守）。要连公网必须显式设 `KUNAI_LLM_ALLOW_PUBLIC=1`，并在审计日志留痕。
2. **PHI 宁可多报不可漏报。** 身份证 / 手机号 / 住院号 / 姓名标注 / 邮箱 / 床号六类模式命中就拦下并要求 `redact()` 脱敏。`check_outbound` 只检查不拦截（可当体检工具扫历史数据），要门禁用 `assert_safe()`，不安全直接抛 `PermissionError`。
3. **只依赖标准库（urllib），不装 openai SDK。** 医院内网常禁外网 pip，SDK 还多一层版本耦合。任何 OpenAI 兼容端点都能用（vLLM-Ascend / Ollama 均可）。HTTP 400/401/403/404 不重试（配置问题，重试无意义）。
4. **RAG 双后端自动降级，但要在方法里写清用的是哪个。** 有 `/embeddings` 走向量余弦；服务不支持就退到**字符二元组 TF-IDF**（中文免分词、完全离线）。`build()` 返回实际模式（`vector` / `keyword`），`Result` 里也记了 `mode` —— 别混着两种检索模式报同一张表。
5. **回答里的 `[1] [2]` 引用必须逐条能核。** 引用格式是 `[1] 文件名 · 片段前 40 字`，`retrieved` 表里有来源与相似度。给了引用但答案超片段内容 = 幻觉。
6. **`eval` 的配对 Bootstrap 是论文 Table 2 的正确做法。** 必须给 `case`（病例 ID 列），否则同一行在不同模型下被当成不同病例，只能做非配对汇总，CI 会被病例难度方差系统性放宽。配对差值 CI 跨 0 就是"无差异"，不要写成"略优"。
7. **给了 `score`（人工评分列）才算"自动指标能不能替代人工"**，不给就没有这张相关性分析。
8. **评测指标只衡量文字重合，不判断医学正确性。** 字符 F1 高不等于答对；`per_case.csv` 与错例必须逐条看过再写讨论。
9. **`ask` / `rag` 没有自动过 `guard`。** guard 是独立命令，流程上要自己串。

## 数值验证记录

- `guard`：`check_outbound("患者张三 13812345678", "https://api.example.com/v1")` 必须返回 `ok=False` 且 `phi_types` 含「手机号」；`check_outbound("普通文本", "http://127.0.0.1:8100/v1")` 判 `ok=True`；`redact("13812345678")` 结果含 `***`（保留末 2 位便于人工核对）。
- `eval` 的 `pairwise_bootstrap` 默认 `n_boot=2000`、`seed=42`，配对样本 <5 的模型对直接跳过（不做无意义比较）；`结论` 列三态：A优于B / B优于A / 无差异。
- 任务类型自动判断：参考答案取值 ≤10 且平均长度 ≤30 判 `classification`（加算 `correct`），否则 `generation`。

## 依赖说明

| 命令 | 需要 |
|---|---|
| `ask` `guard` | 无（标准库 urllib + re + ipaddress） |
| `rag` | `numpy`、`pandas` |
| `eval` | `numpy`、`pandas` |
| `g8_router` | `torch` |

装不上 torch 也能用前四个；端点本身要另起（vLLM-Ascend / Ollama）。

## 什么时候不该用这条线

- **要知识图谱上的结构化证据** → `kg` 线的 `graphrag`（检索的是关系路径，比文本片段可靠）。
- **要统计推断 / 效应量** → `stats` 线。
- **要训练自己的判别模型** → `ml` / `dl` 线；本线只做调用与评测，不做微调。
- **要自动选命令做分析** → `agent` 线（内置 8 个工具的白名单规划-执行-观察），或 `g8_router` 训路由。

## 产出

`runs/<run_id>/`：`tables/metrics.csv`（Table 2）、`pairwise.csv`（配对比较）、`per_case.csv`、`retrieved.csv`；
`figures/01_metrics` `02_pairwise` `03_heatmap`；`metrics.json`（含 `mode`、seed）；`summary.md`。