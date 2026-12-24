---
name: ocr-local
description: 本地 OCR 文字识别。触发词：OCR、文字识别、图片转文字
homepage: https://github.com/naptha/tesseract.js
metadata:
  openclaw:
    emoji: 📝
    requires:
      bins:
      - node
    install:
    - id: npm
      kind: npm
      packages:
      - tesseract.js
      label: Install tesseract.js
disable-model-invocation: true
category: parsing
version: 1.0.0
agent_created: true
---



# OCR - Image Text Recognition (Local)

Extract text from images using Tesseract.js. **100% local run, no API key required.** Supports Chinese and English.

## Quick start

```bash
node {baseDir}/scripts/ocr.js /path/to/image.jpg
node {baseDir}/scripts/ocr.js /path/to/image.png --lang chi_sim
node {baseDir}/scripts/ocr.js /path/to/image.jpg --lang chi_tra+eng
```

## Options

- `--lang <langs>`: Language codes (default: chi_sim+eng)
  - `chi_sim` - Simplified Chinese
  - `chi_tra` - Traditional Chinese  
  - `eng` - English
  - Combine with `+`: `chi_sim+eng`

- `--json`: Output as JSON instead of plain text

## Examples

```bash
# Recognize Chinese screenshot
node {baseDir}/scripts/ocr.js screenshot.png

# Recognize English document
node {baseDir}/scripts/ocr.js document.jpg --lang eng

# Mixed Chinese + English
node {baseDir}/scripts/ocr.js mixed.png --lang chi_sim+eng
```

## Notes

- First run downloads language data (~20MB per language)
- Subsequent runs are cached locally
- Works best with clear, high-contrast images
- For handwritten text, accuracy may vary

## 依赖
依赖: 文档解析工具 / `kunai_std`（旧版写 medtools，其功能已迁入 `kunai_std.radiomics.tools`）

## 输入
输入: PDF / 文档文件

## 输出
输出: 结构化文本 / Markdown

## 错误处理
错误处理: 解析失败时回退 OCR 或提示人工核对

