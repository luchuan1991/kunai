---
name: document-parsing
description: 文档解析（PDF/Word/PPT/Excel/图片 OCR/音频 → Markdown 或结构化文本）。触发词：文档解析、PDF 提取、PDF 转 Markdown、格式转换、OCR、扫描件识别
description_zh: 文档转 Markdown(PDF/Word/PPT/图片OCR/音频转写/网页)
description_en: Convert documents to Markdown (PDF, Word, PPT, images, audio, URLs)
version: 2.0.0
homepage: https://github.com/microsoft/markitdown
allowed-tools: Read,Write,Bash,Glob
metadata:
  clawdbot:
    emoji: 📄
    requires:
      bins:
      - python3
      - pip
      - markitdown
    install:
    - package-manager: pip
      command: pip install 'markitdown[all]'
display_name: markitdown-skill
display_name_en: markitdown-skill
visibility: public
icon: https://codebuddy-platform-1258344699.cos.accelerate.myqcloud.com/public/45edac6b-2078-4678-89f3-6f9800cf5e5f/avatar/skill/au_78915a1e-864.png
category: parsing
agent_created: true
merged_at: 2026-11-23
merged_from: pdf-extract, liteparse, ocr-local
---
# Document Parsing — 文档解析（MarkItDown 主线）

Documentation and utilities for converting documents to Markdown using Microsoft's [MarkItDown](https://github.com/microsoft/markitdown) library.

> **Note:** This skill provides documentation and a batch script. The actual conversion is done by the `markitdown` CLI/library installed via pip.

## When to Use

**Use markitdown for:**
- 📄 Fetching documentation (README, API docs)
- 🌐 Converting web pages to markdown
- 📝 Document analysis (PDFs, Word, PowerPoint)
- 🎬 YouTube transcripts
- 🖼️ Image text extraction (OCR)
- 🎤 Audio transcription

## Quick Start

```bash
# Convert file to markdown
markitdown document.pdf -o output.md

# Convert URL
markitdown https://example.com/docs -o docs.md
```

## Supported Formats

| Format | Features |
|--------|----------|
| PDF | Text extraction, structure |
| Word (.docx) | Headings, lists, tables |
| PowerPoint | Slides, text |
| Excel | Tables, sheets |
| Images | OCR + EXIF metadata |
| Audio | Speech transcription |
| HTML | Structure preservation |
| YouTube | Video transcription |

## Installation

The skill requires Microsoft's `markitdown` CLI:

```bash
pip install 'markitdown[all]'
```

Or install specific formats only:
```bash
pip install 'markitdown[pdf,docx,pptx]'
```

## Common Patterns

### Fetch Documentation
```bash
markitdown https://github.com/user/repo/blob/main/README.md -o readme.md
```

### Convert PDF
```bash
markitdown document.pdf -o document.md
```

### Batch Convert
```bash
# Using included script
python ~/.openclaw/skills/markitdown/scripts/batch_convert.py docs/*.pdf -o markdown/ -v

# Or shell loop
for file in docs/*.pdf; do
  markitdown "$file" -o "${file%.pdf}.md"
done
```

## Python API

```python
from markitdown import MarkItDown

md = MarkItDown()
result = md.convert("document.pdf")
print(result.text_content)
```

## Troubleshooting

### "markitdown not found"
```bash
pip install 'markitdown[all]'
```

### OCR Not Working
```bash
# Ubuntu/Debian
sudo apt-get install tesseract-ocr

# macOS
brew install tesseract
```

## What This Skill Provides

| Component | Source |
|-----------|--------|
| `markitdown` CLI | Microsoft's pip package |
| `markitdown` Python API | Microsoft's pip package |
| `scripts/batch_convert.py` | This skill (utility) |
| Documentation | This skill |

## See Also

- [USAGE-GUIDE.md](references/USAGE-GUIDE.md) - Detailed examples
- [reference.md](references/reference.md) - Full API reference
- [Microsoft MarkItDown](https://github.com/microsoft/markitdown) - Upstream library

## 依赖
依赖: 文档解析工具 / `kunai_std`（旧版写 medtools，其功能已迁入 `kunai_std.radiomics.tools`）

## 输入
输入: PDF / 文档文件

## 输出
输出: 结构化文本 / Markdown

## 错误处理
错误处理: 解析失败时回退 OCR 或提示人工核对


## 子能力路由（已合并的同义 skill）

本 skill 由 4 个功能重叠的 skill 合并而成，原文档完整保留在 `references/legacy/`。按下表取用，不要重复创建新的同义 skill。

| 子能力 | 何时用 | 文档 |
|---|---|---|
| `pdf-extract` | PDF 文本提取 | `references/legacy/pdf-extract/OVERVIEW.md` |
| `liteparse` | 文档解析（PDF/文档转结构化文本） | `references/legacy/liteparse/OVERVIEW.md` |
| `ocr-local` | 本地 OCR 文字识别 | `references/legacy/ocr-local/OVERVIEW.md` |
