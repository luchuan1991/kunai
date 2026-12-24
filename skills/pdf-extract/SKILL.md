---
name: pdf-extract
description: PDF 文本提取。触发词：PDF 提取、PDF 解析、pdf extract
metadata:
  openclaw:
    emoji: 📄
    requires:
      bins:
      - pdftotext
    install:
    - id: dnf
      kind: dnf
      package: poppler-utils
      bins:
      - pdftotext
      label: Install via dnf
disable-model-invocation: true
category: parsing
version: 1.0.0
agent_created: true
---



# PDF Extract

Extract text from PDF files for LLM processing. Uses `pdftotext` from the poppler-utils package to convert PDF documents into plain text.

## Commands

```bash
# Extract all text from a PDF
pdf-extract "document.pdf"

# Extract text from specific pages
pdf-extract "document.pdf" --pages 1-5
```

## Install

```bash
sudo dnf install poppler-utils
```

## 依赖
依赖: 文档解析工具 / `kunai_std`（旧版写 medtools，其功能已迁入 `kunai_std.radiomics.tools`）

## 输入
输入: PDF / 文档文件

## 输出
输出: 结构化文本 / Markdown

## 错误处理
错误处理: 解析失败时回退 OCR 或提示人工核对

## 步骤

按上文流程逐步执行；涉及脚本时使用文中给出的命令与参数。

## 示例

在对话里直接说明目标即可调用，例如：

> 用「PDF Extract」PDF 文本提取。触发词：PDF 提取、PDF 解析、pdf extract。

本技能为提示词型，无需脚本；把材料与目标说清楚即可。
