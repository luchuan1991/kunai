---
name: nature-shared
description: 科研协作共享（共享科研资源与知识）。触发词：科研共享、协作
category: research
version: 1.0.0
agent_created: true
---


# Nature Shared References

Use this package only as a dependency of another installed Nature skill.

- Load the exact referenced file; do not preload the whole package.
- Treat `core/` and `journal-formats/` as shared definitions, not standalone workflows.
- Use `journal-formats/nature.md` only for the flagship journal Nature and
  `core/research-compliance.md` only when its specialist applicability gate is
  triggered.
- Use `journal-formats/nature-machine-intelligence.md` for exact NMI article
  types, limits, initial-submission files, data/code duties and production
  requirements; do not import flagship Nature or Nature Communications limits.
- Return to the requesting skill for task logic, output format, and final QA.

## 依赖
依赖: 联网检索 / `kunai_std`（`kunai_std.llm` 只依赖标准库 urllib，对接任何 OpenAI 兼容端点；知识图谱走 `kunai_std.kg`。旧版写 medllm / medkg——这两个包仍在 `packages/` 下，但已迁入 kunai_std）

## 输入
输入: 研究主题或科学问题

## 输出
输出: 研究报告 / 分析结论

## 错误处理
错误处理: 检索失败重试，结果不确定时标注置信度

## 示例

在对话里直接说明目标即可调用，例如：

> 用「Nature Shared References」科研协作共享（共享科研资源与知识）。触发词：科研共享、协作。

带脚本时按上文命令执行（参数以「使用步骤」为准）。
