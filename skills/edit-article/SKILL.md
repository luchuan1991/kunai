---
name: edit-article
description: 文章编辑改写（结构调整、清晰度提升、文字精简）。触发词：编辑文章、改写、润色
category: writing
version: 1.0.0
agent_created: true
---


1. First, divide the article into sections based on its headings. Think about the main points you want to make during those sections.

Consider that information is a directed acyclic graph, and that pieces of information can depend on other pieces of information. Make sure that the order of the sections and their contents respects these dependencies.

Confirm the sections with the user.

2. For each section:

2a. Rewrite the section to improve clarity, coherence, and flow. Use maximum 240 characters per paragraph.

## 依赖
依赖: `kunai_std.llm`（只依赖标准库 urllib，对接任何 OpenAI 兼容端点，vLLM-Ascend / Ollama 均可）。旧版写 medllm（LLM API）——该包仍在 `packages/` 下，但 RAG / 提示模板 / JSON 智能体已迁入 kunai_std

## 输入
输入: 论文草稿 / 写作要点

## 输出
输出: 润色或结构化文稿

## 错误处理
错误处理: 语言润色失败时回退原文并标注

## 步骤

按上文流程逐步执行；涉及脚本时使用文中给出的命令与参数。

## 示例

在对话里直接说明目标即可调用，例如：

> 用「edit-article」文章编辑改写（结构调整、清晰度提升、文字精简）。触发词：编辑文章、改写、润色。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
