# medreport — 医学研究报告导出

同一份 `ReportModel` 分别渲染 **HTML** 与 **Word（.docx）**，用于把一次分析的产物
（表、图、方法学、结论）整理成可投稿/可存档的文档。

## 安装

```bash
pip install -e packages/medreport        # 依赖：pandas、python-docx
```

## 用法

```python
from medreport import assemble_report, render_html, render_docx

model = assemble_report(manifest, out_dir, task_meta, provenance, theme)
html_text = render_html(model)                  # 网页预览
docx_path  = render_docx(model, out_dir / "report.docx")
```

## 设计要点

- **不做 HTML 解析**：docx 直接从 `ReportModel` 组装，避免「网页好看、Word 变形」；
- **可复现**：`manifest` 里带 `run_id`、数据指纹与代码版本，报告末尾自动附引用段；
- **风格统一**：主题复用 `medtools.journal_style`，与出版图配色一致。

## 目录

```
medreport/
├── model.py          # ReportModel / ReportSection / ReportTable / ReportFigure
├── assemble.py       # 从 manifest + 产物目录组装模型
├── render_html.py    # HTML 渲染
└── render_docx.py    # Word 渲染（python-docx）
```
