# `agent`

智能体（agent）：工具调用循环、技能加载、离线规划。| 需求 | 入口 ||------|------|| 执行一次任务 | :func:`run_agent` |

- 文件数：4，代码行数约 565

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 23 | 智能体（agent）：工具调用循环、技能加载、离线规划。| 需求 | 入口 ||------|------|| 执行一次任务 | :func:`run_agent` | |
| `loop.py` | 183 | 智能体主循环：规划 → 调工具 → 看结果 → 收敛（ReAct 的极简版）。为什么用"JSON 协议"而不是 function calling |
| `skills.py` | 114 | 技能加载：把 kunai 平台 ``skills/`` 下的 SKILL.md 变成智能体可检索的知识。SKILL.md 约定（kunai 平台） |
| `tools.py` | 245 | 工具注册表：把六条能力线的函数包装成"智能体可调用"的工具。一个工具 = 名字 + 说明 + 参数 schema + 可调用对象。 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `AgentState` | 类 | `loop.py` | — |
| `run_agent` | 函数 | `loop.py` | 执行一次智能体会话。 |
| `plan` | 函数 | `loop.py` | 不调模型，只用关键词给出"可能该用哪些工具"的建议（医生的离线助手）。 |
| `skills_root` | 函数 | `skills.py` | 定位技能目录：显式入参 > KUNAI_SKILLS_DIR > $KUNAI_HOME/skills。 |
| `list_skills` | 函数 | `skills.py` | 列出可用技能（名称、分类、描述、路径）。``keyword`` 做名称+描述模糊匹配。 |
| `get_skill` | 函数 | `skills.py` | 按名字取技能全文（截断到 ``max_chars``，避免撑爆上下文）。 |
| `suggest_skills` | 函数 | `skills.py` | 按问题关键词粗排技能（不需要向量库，离线可用）。 |
| `Tool` | 类 | `tools.py` | — |
| `ToolRegistry` | 类 | `tools.py` | — |
| `builtin_registry` | 函数 | `tools.py` | 六线内置工具集（数据用路径传入，便于智能体与命令行共用）。 |
| `tool_signature` | 函数 | `tools.py` | 从函数签名推断 schema（给自定义工具用）。 |

## 依赖

`pandas`

## 对外导出（`__init__.__all__`）

`run_agent`、`plan`、`AgentState`、`Tool`、`ToolRegistry`、`builtin_registry`、`tool_signature`、`list_skills`、`get_skill`、`suggest_skills`、`skills_root`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
