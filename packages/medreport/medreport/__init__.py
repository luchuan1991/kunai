"""medreport — 医学研究报告导出（HTML / Word 期刊风格）。

同一份 ``ReportModel`` 分别渲染 HTML 与 docx（不做 HTML 解析）。纯确定性组装，
复用 ``medtools/journal_style`` 主题；docx 渲染仅依赖 python-docx。

用法：

    from medreport import assemble_report, render_html, render_docx

    model = assemble_report(manifest, out_dir, task_meta, provenance, theme)
    html_text = render_html(model)
    docx_path = render_docx(model, out_dir / "report.docx")
"""

from .assemble import (
    DEFAULT_PALETTE_ID,
    DEFAULT_STYLE_ID,
    ReportAssembler,
    assemble_report,
    resolve_theme,
)
from .model import ReportFigure, ReportModel, ReportSection, ReportTable
from .render_docx import DocxRenderer, render_docx
from .render_html import HtmlRenderer, render_html

__all__ = [
    "DEFAULT_PALETTE_ID",
    "DEFAULT_STYLE_ID",
    "DocxRenderer",
    "HtmlRenderer",
    "ReportAssembler",
    "ReportFigure",
    "ReportModel",
    "ReportSection",
    "ReportTable",
    "assemble_report",
    "render_docx",
    "render_html",
    "resolve_theme",
]
