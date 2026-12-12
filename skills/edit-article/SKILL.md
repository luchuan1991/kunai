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
依赖: medllm（LLM API）

## 输入
输入: 论文草稿 / 写作要点

## 输出
输出: 润色或结构化文稿

## 错误处理
错误处理: 语言润色失败时回退原文并标注

