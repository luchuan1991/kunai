---
name: deep-research
description: 深度研究（大纲→并行检索→结构化报告）：学术调研、自动科研循环、快速学术查找、竞品与行业分析。触发词：深度研究、深度调研、deep research、调研报告、行业分析、自动科研、学术检索
description_zh: 结构化深度调研工作流，支持大纲生成、并行搜索、报告输出
description_en: 'Structured deep research workflow: outline, parallel search, report
  generation'
version: 2.0.0
homepage: https://github.com/Weizhena/Deep-Research-skills
license: MIT
allowed-tools: Read, Write, Glob, WebSearch, Task, AskUserQuestion
disable-model-invocation: true
category: research
agent_created: true
merged_at: 2026-11-23
merged_from: deep-research-pro, academic-deep-research, academic-research, autoresearch, research-lookup
---
# Deep Research — 结构化深度调研工作流

基于 [Deep-Research-skills](https://github.com/Weizhena/Deep-Research-skills) 项目，提供人机协作的结构化调研能力。

## 核心命令

| 命令 | 说明 |
|------|------|
| `/research <topic>` | 初步调研，生成 outline.yaml + fields.yaml |
| `/research-deep` | 并行深度搜索，逐项收集数据 |
| `/research-report` | 汇总生成 Markdown 报告 |
| `/research-add-items` | 追加调研条目 |
| `/research-add-fields` | 追加调研字段 |

## 工作流程

```
/research "AI Agent 2025"
    ↓ 生成大纲（items + fields）
    ↓ 用户确认/修改
/research-deep
    ↓ 并行 web-search-agent 逐项搜索
    ↓ 结果写入 results/
/research-report
    ↓ 汇总为 report.md
```

## 适用场景

- **学术调研**：论文综述、Benchmark 对比
- **技术选型**：框架评估、工具对比
- **市场调研**：竞品分析、行业趋势
- **尽职调查**：公司研究、投资分析

> 子命令文档统一命名为 `COMMAND.md`（不再使用嵌套 `SKILL.md`，避免被平台识别为独立技能）。

## 目录结构

```
deep-research/
├── research/COMMAND.md          # /research 命令（中文版）
├── research-deep/COMMAND.md     # /research-deep 命令
├── research-report/COMMAND.md   # /research-report 命令
├── research-add-items/COMMAND.md
├── research-add-fields/COMMAND.md
├── research-en/               # 英文版本
│   ├── research/COMMAND.md
│   ├── research-deep/COMMAND.md
│   ├── research-report/COMMAND.md
│   ├── research-add-items/COMMAND.md
│   └── research-add-fields/COMMAND.md
└── agents/                    # 搜索代理
    ├── web-search-agent.md
    └── web-search-modules/    # 搜索策略模块
```

## 输出示例

```
{topic_slug}/
├── outline.yaml    # 调研条目 + 执行配置
├── fields.yaml     # 字段定义
├── results/        # 逐项搜索结果
│   ├── item_1.yaml
│   ├── item_2.yaml
│   └── ...
└── report.md       # 最终报告
```

## 致谢

- 作者：[Weizhena](https://github.com/Weizhena)
- 灵感：RhinoInsight — Improving Deep Research through Control Mechanisms for Model Behavior and Context

## 依赖
依赖: 联网检索 / `kunai_std`（`kunai_std.llm` 只依赖标准库 urllib，对接任何 OpenAI 兼容端点；知识图谱走 `kunai_std.kg`。旧版写 medllm / medkg——这两个包仍在 `packages/` 下，但已迁入 kunai_std）

## 输入
输入: 研究主题或科学问题

## 输出
输出: 研究报告 / 分析结论

## 错误处理
错误处理: 检索失败重试，结果不确定时标注置信度


## 子能力路由（已合并的同义 skill）

本 skill 由 6 个功能重叠的 skill 合并而成，原文档完整保留在 `references/legacy/`。按下表取用，不要重复创建新的同义 skill。

| 子能力 | 何时用 | 文档 |
|---|---|---|
| `deep-research-pro` | 深度研究专业版（强化检索与报告） | `references/legacy/deep-research-pro/OVERVIEW.md` |
| `academic-deep-research` | 深度学术研究（透明方法论、APA 7th 引文、证据分级、双轮检索循环） | `references/legacy/academic-deep-research/OVERVIEW.md` |
| `academic-research` | 学术研究全流程（文献检索→分析→写作） | `references/legacy/academic-research/OVERVIEW.md` |
| `autoresearch` | 自动科研（自主研究循环：检索→实验→分析） | `references/legacy/autoresearch/OVERVIEW.md` |
| `research-lookup` | 学术信息快速查找 | `references/legacy/research-lookup/OVERVIEW.md` |